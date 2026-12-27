"""Prospective real DB/API source placement and rejected-revision rollback."""
import json
import math
from pathlib import Path

import pytest

from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _run_design, _generate_export,
    canonical_standard_profile as canonical_standard_profile,
)
from tests.integration.test_phase28i_site_validation import VALID_BRIEF, scene
from app.services.calculators.room_program import ROOM_DIMENSIONS_M
from tests.helpers.room_program_source_readback import read_room_source_quantities


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]
FEASIBLE_BRIEF = VALID_BRIEF.replace("50 sq.wah width 10 m", "55 sq.wah width 11 m")


@pytest.mark.parametrize("check", ["walls", "roof", "rollback", "artifacts"])
async def test_actual_site_bounded_layout_source(request, tmp_path: Path, check):
    await _check_site_layout(request, tmp_path, check, with_dxf=False)


async def test_downloaded_site_layout_dxf_power(request, tmp_path: Path):
    """Optional power-sheet readback alongside the X3 PDF of this same design Run."""
    await _check_site_layout(request, tmp_path, "artifacts", with_dxf=True)


async def _check_site_layout(request, tmp_path: Path, check: str, *, with_dxf: bool):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I SITE BOUNDS {check}")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    # A separate positive input, not a rewrite of the original50sqwah scenario.
    # Actual compiled setbacks are2m per side, not the fallback1.5m.
    brief = await _create_brief_spec(client, headers, project["id"], content=FEASIBLE_BRIEF)
    if check == "rollback":
        engine = request.getfixturevalue("test_engine")
        before = await scene(engine, project["id"])
        response = await client.post(f"/api/v1/projects/{project['id']}/specs/{brief['spec_id']}/revise",
            headers=headers, json={"edits": {"site.front_setback_m": 7., "program.room_dimensions": {
                key: {"width_m": size[0], "length_m": size[1]} for key, size in ROOM_DIMENSIONS_M.items()}}})
        after = await scene(engine, project["id"])
        (tmp_path / "revision.json").write_text(json.dumps({"before": before, "after": after,
            "status": response.status_code, "body": response.json()}, indent=2), encoding="utf-8")
        assert response.status_code == 422, "SB3_7M_PROGRAM_AREA_CANNOT_FIT_BUT_REVISION_SUCCEEDED"
        detail = response.json()["detail"]
        assert detail["code"] == "NEEDS_CLARIFICATION" and detail["field_path"].startswith("site")
        assert detail["values"]["front_m"] == 7.
        assert detail["values"]["usable_width_m"] == 6.85 and detail["values"]["usable_depth_m"] == 10.85
        assert before == after, "SB3_REJECTED_SITE_LAYOUT_MUTATED_NINE_SOURCE_TABLES"
        return
    run, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    (tmp_path / "actual-source.json").write_text(json.dumps({"run": run, "calculations": calculations}, indent=2), encoding="utf-8")
    architecture = run["input_snapshot"]["architecture_geometry"]
    ancillary = architecture["ancillary_geometry"]
    site = ancillary["site_boundary_vertices"]
    rules = site[0]["properties"]["setback_rules"]
    assert rules == {"front_m": 3., "rear_m": 2., "left_m": 2., "right_m": 2.}
    assert len(architecture["rooms"]) == 13
    assert sum(row["room_type"] == "bedroom" for row in architecture["rooms"]) == 3
    assert sum(row["room_type"] == "bathroom" for row in architecture["rooms"]) == 2
    if check == "walls":
        from dataclasses import asdict
        from app.services.generators.geometry_loader import load_geometry_from_db
        from sqlalchemy.ext.asyncio import async_sessionmaker
        async with async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)() as session:
            direct = await load_geometry_from_db(project_id=project["id"], design_run_id=run["id"], db_session=session)
        assert asdict(direct.setback_rules) == rules, "SB5_DIRECT_DB_SETBACK_RULES_DIVERGE_FROM_RUN"
        violations = []
        for wall in architecture["walls"]:
            half = wall["thickness_m"]/2
            bbox = (min(wall["start_x_m"], wall["end_x_m"])-half,
                min(wall["start_y_m"], wall["end_y_m"])-half,
                max(wall["start_x_m"], wall["end_x_m"])+half,
                max(wall["start_y_m"], wall["end_y_m"])+half)
            if not (bbox[0] >= 2.-1e-6 and bbox[1] >= 3.-1e-6 and bbox[2] <= 9.+1e-6 and bbox[3] <= 18.+1e-6):
                violations.append({"id": wall["id"], "actual_wall_faces_m": bbox})
        assert violations == [], f"SB2_FULL_WALL_FACES_OUTSIDE_SOURCE_SETBACKS: {violations}"
        for shaft in ancillary["stair_shafts"]:
            assert 2. <= shaft["x_m"] and 3. <= shaft["y_m"]
            assert shaft["x_m"]+shaft["width_m"] <= 9. and shaft["y_m"]+shaft["length_m"] <= 18.
    else:
        roof = ancillary["roof_plane_boundary_vertices"]
        assert roof
        violations = [point for point in roof if not (0. <= point["x_m"] <= 11. and 0. <= point["y_m"] <= 20.)]
        assert violations == [], f"SB2_ROOF_SOURCE_OUTSIDE_ACTUAL_LOT: {violations}"
    if check == "artifacts":
        from dataclasses import asdict
        import uuid
        from sqlalchemy.ext.asyncio import async_sessionmaker
        from app.services.exports import ExportService, _build_generator_input
        from tests.helpers.report_site_footprint import verify_pdf_coverage

        engine = request.getfixturevalue("test_engine")
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), indent=2, default=str), encoding="utf-8")
        pdf = await _generate_export(client, headers, run["id"], "X3")
        (tmp_path / "actual-X3.pdf").write_bytes(pdf["content"])
        coverage = verify_pdf_coverage(pdf["content"], architecture)
        (tmp_path / "coverage.json").write_text(json.dumps(coverage, indent=2), encoding="utf-8")
        quantities = read_room_source_quantities(architecture)
        assert math.isclose(coverage["projected_room_area_m2"], float(quantities["ground_room_area_m2"]), rel_tol=0., abs_tol=1e-10)
        (tmp_path / "room-source-quantities.json").write_text(json.dumps(quantities, indent=2), encoding="utf-8")
        import pymupdf
        with pymupdf.open(stream=pdf["content"], filetype="pdf") as document:
            text = "\n".join(page.get_text() for page in document)
        for side, key in (("Front", "front_m"), ("Rear", "rear_m"), ("Left", "left_m"), ("Right", "right_m")):
            expected = f"{side} Setback {rules[key]:.0f}m"
            assert expected in text, f"SB5_X3_SETBACK_NOT_SOURCE_VALUE: expected {expected}; actual {text}"
        if not with_dxf:
            return
        from app.services.generators.cad_truth_gate import verify_cad_package_truth
        from tests.helpers.report_power_export import verify_downloaded_power_sheets

        response = await client.post(f"/api/v1/design-runs/{run['id']}/exports/FLR-PLAN-DXF", headers=headers)
        (tmp_path / "generate-response.json").write_text(json.dumps({"status": response.status_code,
            "body": response.json()}, indent=2), encoding="utf-8")
        assert response.status_code == 200, response.text
        export_id = response.json()["id"]
        downloaded = await client.get(f"/api/v1/exports/{export_id}/download", headers=headers)
        assert downloaded.status_code == 200
        (tmp_path / "actual-package.zip").write_bytes(downloaded.content)
        truth = verify_cad_package_truth(downloaded.content)
        assert truth["verdict"] == "PASS" and truth["errors"] == []
        sheets = verify_downloaded_power_sheets(downloaded.content, source, export_id)
        (tmp_path / "power-sheets.json").write_text(json.dumps(sheets, indent=2), encoding="utf-8")
        assert all(row["critical_failures"] == {} for row in sheets), {
            row["sheet_id"]: row["critical_failures"] for row in sheets if row["critical_failures"]}


async def test_explicit_fifty_sqw_dimensions_require_clarification_without_changing_sources(request, tmp_path):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I ORIGINAL50 NO SILENT RESIZE")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    engine = request.getfixturevalue("test_engine")
    brief = await _create_brief_spec(client, headers, project["id"], content=FEASIBLE_BRIEF)
    before = await scene(engine, project["id"])
    response = await client.post(f"/api/v1/projects/{project['id']}/specs/{brief['spec_id']}/revise", headers=headers,
        json={"edits": {"site.land_area_sqw": 50., "site.plot_width_m": 10., "program.room_dimensions": {
            key: {"width_m": size[0], "length_m": size[1]} for key, size in ROOM_DIMENSIONS_M.items()}}})
    after = await scene(engine, project["id"])
    (tmp_path / "original50-clarification.json").write_text(json.dumps({"before": before, "after": after,
        "status": response.status_code, "body": response.json()}, indent=2), encoding="utf-8")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "NEEDS_CLARIFICATION" and detail["field_path"] == "site.layout"
    assert {key: detail["values"][key] for key in ("lot_width_m", "lot_depth_m", "left_m", "right_m",
        "usable_width_m", "usable_depth_m")} == {"lot_width_m": 10., "lot_depth_m": 20., "left_m": 2.,
            "right_m": 2., "usable_width_m": 5.85, "usable_depth_m": 14.85}
    assert before == after, "Original unbuildable profile published partial/mutated engineering source"
