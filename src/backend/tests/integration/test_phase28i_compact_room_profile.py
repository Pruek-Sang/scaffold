"""Enclosed and compact room profiles through real Brief/Run/source rows."""
import json
import math
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.bim_core import Assumption, Room
from app.services.calculators.room_program import ROOM_DIMENSIONS_M
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _revise_spec, _run_design, _generate_export,
    canonical_standard_profile as canonical_standard_profile,
)
from tests.integration.test_phase28i_site_validation import VALID_BRIEF, scene
from tests.helpers.room_program_source_readback import read_room_source_quantities, verify_disclosed_room_profile

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize("fixed_parking", [False, True], ids=["enclosed-default", "compact-fixed-parking"])
async def test_original_brief_discloses_room_profile_and_recalculates(request, tmp_path, fixed_parking):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I COMPACT ORIGINAL50")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=VALID_BRIEF)
    spec_id = brief["spec_id"]
    if fixed_parking:
        # A dimensioned brief keeps the bay at the original size and routes the
        # remaining, unowned room dimensions through the compact fallback.
        revised = await _revise_spec(client, headers, project["id"], spec_id, {
            "program.room_dimensions": {"PARK-01": {"width_m": 3., "length_m": 5.5}},
        })
        assert revised["id"] != spec_id
        spec_id = revised["id"]
    run, calculations, boq = await _run_design(client, headers, project["id"], spec_id)
    engine = request.getfixturevalue("test_engine")
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        assumptions = list((await session.execute(select(Assumption).where(
            Assumption.project_spec_id == uuid.UUID(spec_id)))) .scalars())
        rooms = list((await session.execute(select(Room).where(Room.project_id == uuid.UUID(project["id"])))) .scalars())
    disclosures = {row.field_path: row.assumption_text for row in assumptions}
    (tmp_path / "actual-source.json").write_text(json.dumps({"run": run, "calculations": calculations,
        "boq": boq, "disclosures": disclosures}, indent=2), encoding="utf-8")
    frozen = run["input_snapshot"].get("source_assumptions", [])
    assert {row["field_path"]: row["assumption_text"] for row in frozen} == disclosures, "CP4 source assumptions lost at immutable Run snapshot"
    response = await client.get(f"/api/v1/projects/{project['id']}/specs/{spec_id}/assumptions?limit=100", headers=headers)
    assert response.status_code == 200
    assert {row["field_path"]: row["assumption_text"] for row in response.json()["items"]} == disclosures
    architecture = run["input_snapshot"]["architecture_geometry"]
    assert architecture["spec_id"] == spec_id
    if fixed_parking:
        from app.models.bim_core import ProjectSpec
        async with async_sessionmaker(engine, expire_on_commit=False)() as diagnostic:
            program = (await diagnostic.get(ProjectSpec, uuid.UUID(spec_id))).spec_json["program"]
        assert len(architecture["rooms"]) == 11, {
            "dimensions": program.get("room_dimensions"), "target": program.get("target_house_area_m2"),
            "disclosure": disclosures["program.room_profile"], "rooms":len(architecture["rooms"])}
        dimension_rule = verify_disclosed_room_profile(architecture, disclosures)
        assert "infeasible" in disclosures["program.room_profile"]
        assert len(rooms) == len(architecture["rooms"]) == 11
    else:
        dimension_rule = "SCAFFOLD-ENCLOSED-STOREYS/1"
        assert disclosures["program.room_profile"].startswith(
            f"Selected residential_preliminary: {dimension_rule} CP-SAT (")
        assert len(rooms) == len(architecture["rooms"]) == 13
        floors = {row["id"]: row["floor_number"] for row in architecture["floors"]}
        assert {(row["room_code"], row["room_type"], floors[row["floor_id"]])
                for row in architecture["rooms"] if row["room_code"] in {"LND-02", "HALL-02-CROSS"}} == {
            ("LND-02", "foyer", 2), ("HALL-02-CROSS", "hallway", 2)}
    quantities = read_room_source_quantities(architecture)
    (tmp_path / "room-source-quantities.json").write_text(json.dumps(quantities, indent=2), encoding="utf-8")
    assert [(r.width_m, r.length_m) for r in rooms if r.room_type == "parking"] == [(Decimal("3.00"), Decimal("5.50"))]
    assert sum(room.room_type == "bedroom" for room in rooms) == 3
    assert sum(room.room_type == "bathroom" for room in rooms) == 2
    for room in rooms:
        if room.room_type == "parking":
            continue
        text = disclosures[f"program.rooms.{room.room_code}.dimensions"]
        assert dimension_rule in text and "engineer review" in text
        assert f"{float(room.width_m)}m x {float(room.length_m)}m" in text
        measured = room.width_m * room.length_m
        assert room.area_sqm == (measured if fixed_parking else measured.quantize(Decimal("0.01")))
    site = architecture["ancillary_geometry"]["site_boundary_vertices"]
    assert max(row["x_m"] for row in site) == 10. and max(row["y_m"] for row in site) == 20.
    assert site[0]["properties"]["setback_rules"] == {"front_m": 3., "rear_m": 2., "left_m": 2., "right_m": 2.}
    by_id = {str(row.id): row for row in rooms}
    assert set(by_id) == set(quantities["room_areas_m2"])
    for row in architecture["rooms"]:
        persisted = by_id[row["id"]]
        assert row["width_m"] == float(persisted.width_m) and row["length_m"] == float(persisted.length_m)
    for wall in architecture["walls"]:
        half = wall["thickness_m"]/2
        assert min(wall["start_x_m"], wall["end_x_m"])-half >= 2.-1e-8
        assert max(wall["start_x_m"], wall["end_x_m"])+half <= 8.+1e-8
        assert min(wall["start_y_m"], wall["end_y_m"])-half >= 3.-1e-8
        assert max(wall["start_y_m"], wall["end_y_m"])+half <= 18.+1e-8
    from tests.helpers.report_site_footprint import verify_pdf_coverage
    import pymupdf
    generated = await _generate_export(client, headers, run["id"], "X3")
    (tmp_path / "compact-X3.pdf").write_bytes(generated["content"])
    coverage = verify_pdf_coverage(generated["content"], architecture)
    assert math.isclose(coverage["projected_room_area_m2"], float(quantities["ground_room_area_m2"]), rel_tol=0., abs_tol=1e-8)
    with pymupdf.open(stream=generated["content"], filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
    assert all(value in text for value in ("Front Setback 3m", "Rear Setback 2m", "Left Setback 2m", "Right Setback 2m"))
    calculated = {row["room_id"]: row for row in calculations["architecture"]["rooms"]}
    assert set(calculated) == set(by_id)
    for identity, row in by_id.items():
        assert (calculated[identity]["width_m"], calculated[identity]["length_m"], calculated[identity]["area_m2"]) == (
            float(row.width_m), float(row.length_m), float(row.area_sqm))
    assert calculations["architecture"]["room_inventory_scope"] == "all_floors"
    expected_total = Decimal(quantities["room_inventory_area_m2"]).quantize(Decimal("0.01"))
    assert Decimal(str(calculations["architecture"]["gfa_m2"])) == expected_total
    assert Decimal(str(calculations["architecture"]["total_nua_m2"])) == expected_total
    changed = dict(disclosures)
    changed["program.room_profile"] = "Selected invented_profile: original infeasible"
    with pytest.raises(AssertionError, match="ROOM_PROFILE_UNAPPROVED"):
        verify_disclosed_room_profile(architecture, changed)


@pytest.mark.parametrize("lock", ["explicit_dimensions", "verified_room", "engineer_wall"])
async def test_compact_fallback_never_overwrites_locked_source(request, tmp_path, lock):
    client, headers = request.getfixturevalue("async_client"), request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"P28I COMPACT LOCK {lock}")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"],
        content=VALID_BRIEF.replace("50 sq.wah width 10 m", "55 sq.wah width 11 m"))
    engine = request.getfixturevalue("test_engine")
    edits = {"site.land_area_sqw": 50., "site.plot_width_m": 10.}
    if lock == "explicit_dimensions":
        edits["program.room_dimensions"] = {key: {"width_m": size[0], "length_m": size[1]}
            for key, size in ROOM_DIMENSIONS_M.items()}
    else:
        from app.models.geometry_runtime import WallSegment
        model = Room if lock == "verified_room" else WallSegment
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            row = (await session.execute(select(model).where(model.project_id == uuid.UUID(project["id"])).limit(1))).scalar_one()
            if lock == "verified_room":
                row.status = "verified"
            else:
                row.source = "engineer"
            await session.commit()
    before = await scene(engine, project["id"])
    response = await client.post(f"/api/v1/projects/{project['id']}/specs/{brief['spec_id']}/revise",
        headers=headers, json={"edits": edits})
    after = await scene(engine, project["id"])
    (tmp_path / "locked-revision.json").write_text(json.dumps({"status": response.status_code,
        "body": response.json(), "before": before, "after": after}, indent=2), encoding="utf-8")
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "NEEDS_CLARIFICATION"
    assert before == after, "CP3 compact fallback mutated locked geometry or previous spec"
