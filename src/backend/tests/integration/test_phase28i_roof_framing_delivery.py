"""Real new-run geometric framing proposal and downloaded CAD, no core mocks."""
import json
import math
import uuid
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
from zipfile import ZipFile

import ezdxf
import pytest
from app.models.bim_core import ProjectSpec
from app.models.geometry_runtime import RoofPlane
from app.services.calculators.roof_framing_draft import read_roof_framing_basis
from app.services.exports import ExportService, _build_generator_input
from app.services.generators.cad_truth_gate import verify_cad_package_truth
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from tests.helpers.report_rcp_cad import data, markers
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec,
    _run_design,
    canonical_standard_profile,
)

__all__ = ["canonical_standard_profile"]

pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures("auto_apply_migrations",
    "canonical_standard_profile", "async_client", "auth_headers_fixture", "project_factory")]


async def _declare_calibration_heads(session, spec):
    """Declare four analytical supports, independently of the roof solution and candidate.

    The delivery control uses a 3 m head from the project datum. The wall-contact
    materializer otherwise supplies 3.20 m wall-height placeholders. Never adjust
    the real producer, the roof, or the clearance to fit this test assembly.
    """
    from decimal import Decimal

    from app.models.geometry_runtime import StructuralColumn

    columns = (await session.scalars(select(StructuralColumn).where(
        StructuralColumn.project_id == spec.project_id,
        StructuralColumn.source_spec_id == spec.id,
        StructuralColumn.design_run_id.is_(None),
    ))).all()
    assert {row.column_label for row in columns} == {"C-A1", "C-A2", "C-B1", "C-B2"}
    assert len(columns) == 4
    for row in columns:
        assert row.source == "ai" and row.status == "preliminary"
        assert row.properties["source_rule"] == "brief_materialization.foundation_column_from_grid"
        row.height_m = Decimal("3.000")
        row.properties = {**row.properties, "source_rule": "explicit_analytical_head_calibration"}


def _analytical_gravity_profile():
    return {
        "basis_ref": "Analytical API gravity case", "material_basis_ref": "Analytical material",
        "restraint_basis_ref": "Fixed analytical supports", "section_basis_ref": "Analytical solid section",
        "elastic_modulus_mpa": 10000., "poisson_ratio": .3, "unit_weight_kn_m3": 5.,
        "torsion_m4": 1e-6, "projected_dead_kn_m2": .5, "projected_live_kn_m2": 1.,
        "restraints": dict.fromkeys(("DX", "DY", "DZ", "RX", "RY", "RZ"), True),
        "combinations": {"G": {"SELF_WEIGHT": 1., "COVERING_DEAD": 1., "ROOF_LIVE": 1.}},
    }


async def test_new_run_does_not_silently_ignore_project_wind_without_framing(request):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I explicit project wind")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "one floor house 2 bedrooms 1 bathroom land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        assert spec is not None
        spec.spec_json = {**spec.spec_json, "roof": {
            **(spec.spec_json.get("roof") or {}), "project_wind": {
                "schema": "scaffold.roof_project_wind_submission/1",
                "roof_id": "test-roof",
                "geometry_sha256": "a"*64,
                "declaration": {},
                "service_combinations": {},
            },
        }}
        await session.commit()
    response = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                 headers=headers, json={"spec_id": brief["spec_id"]})
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "NEEDS_ENGINEER_INPUT"
    assert "one project declaration and a design-first assembly search required" in detail["message"]


@pytest.mark.parametrize(
    ("invalid_clearance", "physical_drainage", "invalid_slope", "with_gravity"),
    [(False, False, False, False), (True, False, False, False), (False, True, False, False),
     (False, True, True, False), (False, False, False, True)],
    ids=["geometry", "infeasible_clearance", "physical_drainage", "infeasible_slope", "gravity"],
)
async def test_actual_new_run_proposes_and_downloads_source_bound_framing(
    request, tmp_path, invalid_clearance, physical_drainage, invalid_slope, with_gravity,
):
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I automatic roof framing geometry")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "one floor house 2 bedrooms 1 bathroom land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    profile = {"schema": "scaffold.roof_framing_draft_input/1", "profile_id": "ANALYTIC-DELIVERY-GEOMETRY",
               "profile_version": "1", "basis_ref": "Analytic delivery calibration, not a project-safe design",
               "max_frame_spacing_mm": 3000., "max_purlin_spacing_mm": 1500., "roof_clearance_mm": 50.,
               "seed_section": {"kind": "solid_rectangle", "width_mm": 100., "depth_mm": 100., "material": "ANALYTIC-TIMBER",
                                "basis_ref": "Unapproved candidate for source/output calibration"}}
    if with_gravity:
        profile["gravity_analysis"] = _analytical_gravity_profile()
    if invalid_clearance:
        profile["roof_clearance_mm"] = 10000.
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        roof = (await session.scalars(select(RoofPlane).where(RoofPlane.project_id == uuid.UUID(project["id"])))).one()
        original_properties = deepcopy(roof.properties)
        roof_id = roof.id
        from tests.helpers.report_roof_drainage import analytic_fascia_fixings, analytic_overflow, explicit_plan_layout

        drainage = explicit_plan_layout({"id": roof_id, "properties": original_properties})
        outlets = {row["id"].removeprefix("DP-"): [row["position_mm"], row["diameter_mm"]]
                   for row in drainage["outlets"]}
        selection = {"schema": "scaffold.roof_eave_drainage_draft/1", "outlets": outlets,
                     "hydraulics": {"rainfall_intensity_mm_h": 120., "runoff_coeff": .75,
                                    "basis_ref": "Analytic delivery calibration only",
                                    "outlet_capacities": [{"outlet_id": row["id"], "capacity_lpm": 1.,
                                                           "capacity_ref": "Analytic rate, not a product rating"}
                                                          for row in drainage["outlets"]]}}
        if physical_drainage:
            conveyance = {key: [] for key in (
                "gutter_ratings", "runs", "outlet_links", "receiver_ratings",
                "gutter_grades", "vertical_drops", "run_paths", "receiver_points",
            )}
            outlet_z = original_properties["solved_geometry"]["eave_elevation_mm"] - 50
            for index, (gutter, outlet) in enumerate(zip(drainage["gutters"], drainage["outlets"], strict=True), 1):
                drop, lateral, receiver = f"DROP-{index}", f"LATERAL-{index}", f"RECEIVER-{index}"
                x, y = outlet["position_mm"]
                connection = [x + 500, y, 190]
                rating = {"capacity_lpm": 100, "capacity_ref": "Analytic control rating"}
                conveyance["gutter_ratings"].append({"id": gutter["id"], **rating})
                conveyance["runs"].extend((
                    {"id": drop, "next_run_id": lateral, **rating},
                    {"id": lateral, "receiver_ref": receiver, **rating},
                ))
                conveyance["outlet_links"].append({"outlet_id": outlet["id"], "run_id": drop})
                conveyance["receiver_ratings"].append({"id": receiver, **rating})
                conveyance["gutter_grades"].append({
                    "id": gutter["id"], "outlet_id": outlet["id"], "minimum_slope": 0.003,
                    "endpoint_z_mm": [outlet_z + 0.005 * math.dist(*gutter["points_mm"]), outlet_z],
                    "basis_ref": "Analytic gutter grade",
                })
                conveyance["vertical_drops"].append({
                    "outlet_id": outlet["id"], "run_id": drop, "bottom_z_mm": 200,
                    "basis_ref": "Analytic lower connection",
                })
                conveyance["run_paths"].extend((
                    {"id": drop, "points_mm": [[x, y, outlet_z], [x, y, 200]]},
                    {"id": lateral, "points_mm": [[x, y, 200], connection],
                     "minimum_slope": 0.03 if invalid_slope else 0.01,
                     "minimum_slope_basis_ref": "Analytic route control"},
                ))
                conveyance["receiver_points"].append({"id": receiver, "point_mm": connection})
            conveyance["gutter_fixings"] = analytic_fascia_fixings(drainage, original_properties["edge_trim"])
            overflow_routes, overflow_receivers = analytic_overflow(drainage, conveyance)
            overflow_receivers[0]["capacity_lpm"] = .5
            conveyance.update(overflow_routes=overflow_routes, overflow_receivers=overflow_receivers)
            selection["hydraulics"]["conveyance"] = conveyance
        spec.spec_json = {**spec.spec_json, "roof": {**(spec.spec_json.get("roof") or {}),
            "framing_draft": profile, "eave_drainage_draft": {str(roof_id): selection}}}
        await session.commit()
        if not any((invalid_clearance, invalid_slope, physical_drainage, with_gravity)):
            # Keep the original unmodified source as a negative API control.
            blocked = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                        headers=headers, json={"spec_id": brief["spec_id"]})
            assert blocked.status_code == 409
            detail = blocked.json()["detail"]
            assert detail["code"] == "NEEDS_ENGINEER_INPUT"
            assert "available 34.973 mm, required 150.000 mm" in detail["message"]
            assert "shortfall 115.027 mm" in detail["message"]
        await _declare_calibration_heads(session, spec)
        await session.commit()
    if invalid_clearance or invalid_slope:
        rejected = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                     headers=headers, json={"spec_id": brief["spec_id"]})
        assert rejected.status_code == 409, rejected.text
        assert rejected.json()["detail"]["code"] == "NEEDS_ENGINEER_INPUT"
        message = rejected.json()["detail"]["message"]
        if invalid_clearance:
            assert "ROOF_FRAMING_DRAFT" in message and "clearance" in message
        else:
            assert "roof drainage draft" in message
            assert "LATERAL-1 has a segment below its declared minimum slope" in message
        async with factory() as session:
            parent = await session.get(RoofPlane, roof_id)
            assert parent.properties == original_properties
        return
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    geometry = run["input_snapshot"]["architecture_geometry"]
    assert {column["height_m"] for column in geometry["ancillary_geometry"]["columns"]} == {3.0}
    assert "roof_framing_draft_basis" in geometry, "NEW_RUN_DID_NOT_PROPOSE_REQUESTED_ROOF_FRAMING"
    basis = read_roof_framing_basis(geometry)
    assert basis["declaration"] == profile and basis["capacity_approval"] is False
    (quantity,) = basis["roofs"]
    assert 35 < quantity["member_count"] <= 256
    assert quantity["bearing_count"] == 4
    assert calculations["architecture"]["roof_framing_draft_basis"] == basis
    assert calculations["architecture"]["warnings"] == [row["statement"] for row in basis["roofs"]]
    frozen, = geometry["ancillary_geometry"]["roof_planes"]
    layout = frozen["properties"]["drainage_layout"]
    assert layout["source_status"] == "derived_preliminary"
    assert layout["outlets"] == drainage["outlets"]
    assert layout["gutters"] == drainage["gutters"]
    hydraulic = frozen["properties"]["drainage_hydraulics"]
    assert hydraulic["rainfall_intensity_mm_h"] == 120.
    assert hydraulic.get("conveyance") == selection["hydraulics"].get("conveyance")
    assert "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" in frozen["properties"]["gaps"]
    rows = frozen["properties"]["structure_layout"]["members"]
    assert quantity["member_count"] == len(rows)
    assert quantity["total_length_m"] == pytest.approx(math.fsum(math.dist(*r["axis_mm"]) for r in rows)/1000)
    assert quantity["candidate_volume_m3"] == pytest.approx(quantity["total_length_m"]*.01)
    assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in frozen["properties"]["gaps"]
    async with factory() as session:
        parent = await session.get(RoofPlane, roof_id)
        assert parent.properties == original_properties
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
    assert source.dxf_composition.roof.planes[0]["properties"]["structure_layout"] == frozen["properties"]["structure_layout"]
    generated = await client.post(f"/api/v1/design-runs/{run['id']}/exports/FLR-PLAN-DXF", headers=headers)
    assert generated.status_code == 200, generated.text
    downloaded = await client.get(f"/api/v1/exports/{generated.json()['id']}/download", headers=headers)
    assert downloaded.status_code == 200, downloaded.text
    (tmp_path/"cad.zip").write_bytes(downloaded.content)
    truth = verify_cad_package_truth(downloaded.content)
    assert truth["verdict"] == "PASS", truth["errors"]
    fixing_lines = []
    overflow_lines = []
    with ZipFile(BytesIO(downloaded.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]["structure_layout"] == frozen["properties"]["structure_layout"]
        tributaries, = calculations["architecture"]["roof_projected_tributaries"]
        solved = delivered["properties"]["solved_geometry"]
        if with_gravity:
            captured = calculations["architecture"]["roof_gravity_analysis"][str(roof_id)]
            assert delivered["properties"]["frame_analysis"] == frozen["properties"]["frame_analysis"]
            assert delivered["properties"]["frame_analysis_report"] == captured
            force_z = solved["plan_area_m2"] * 1.5 + quantity["candidate_volume_m3"] * 5.
            assert captured["equilibrium"]["G"]["applied_force_kn"] == pytest.approx([0., 0., -force_z])
            assert captured["equilibrium"]["G"]["residual_force_kn"] == pytest.approx([0., 0., 0.], abs=1e-8)
            assert captured["capacity_approval"] is False
        assert tributaries["roof_plane_id"] == delivered["id"]
        assert tributaries["roof_geometry_sha256"] == solved["geometry_sha256"]
        assert tributaries["structure_layout_sha256"] == basis["roofs"][0]["structure_layout_sha256"]
        assert sum(row["projected_area_m2"] for row in tributaries["members"]) == pytest.approx(solved["plan_area_m2"])
        assert {row["member_id"] for row in tributaries["members"]} == {
            row["id"] for row in delivered["properties"]["structure_layout"]["members"]
            if row["role"] in {"purlin", "eave_beam"}
        }
        assert delivered["properties"]["structure_bearings"] == frozen["properties"]["structure_bearings"]
        assert delivered["properties"]["drainage_layout"] == layout
        assert delivered["properties"]["drainage_hydraulics"] == hydraulic
        assert manifest["design_run_id"] == run["id"]
        if physical_drainage:
            scorecard_ref = manifest["sheet_scorecards"]
            scorecard_bytes = archive.read(scorecard_ref["proof"])
            assert sha256(scorecard_bytes).hexdigest() == scorecard_ref["sha256"]
            scorecards = json.loads(scorecard_bytes)["scorecards"]
            roof_score, = [card for card in scorecards if card["layout_name"] == "ROOF-PLAN"]
            checked_routes, = [item for item in roof_score["criteria"]
                               if item["name"] == "ridge_and_hip_geometry"]
            assert checked_routes["pass"] is True
            plane_evidence = checked_routes["evidence"]["planes"][str(roof_id)]
            hydraulic_evidence = dict(calculations["architecture"]["roof_hydraulic_evidence"][str(roof_id)])
            fixings = hydraulic_evidence.pop("fascia_fixings")
            overflow = hydraulic_evidence.pop("overflow")
            assert len(overflow) == len(layout["gutters"])
            for route, receiver, outlet in zip(overflow_routes, overflow_receivers, hydraulic["outlet_capacities"], strict=True):
                item, = [row for row in overflow if row["gutter_id"] == route["gutter_id"]]
                actual_outlet, = [row for row in layout["outlets"] if row["id"] == outlet["outlet_id"]]
                assert actual_outlet["gutter_id"] == item["gutter_id"]
                assert item["receiver_id"] == receiver["id"]
                assert item["points_mm"] == route["points_mm"]
                assert item["available_head_mm"] == pytest.approx(40.)
                assert item["capacity_lpm"] == receiver["capacity_lpm"]
                sufficient = receiver["capacity_lpm"] > 1.
                assert item["passes"] is sufficient
                overflow_lines.append(
                    f"OVERFLOW {item['gutter_id']} | {item['design_flow_lpm']:.6g}/{item['capacity_lpm']:.6g} L/min"
                    f" | {'SUFFICIENT' if sufficient else 'SHORTFALL'}"
                )
            assert hydraulic_evidence == {
                "scope": "declared_connected_hydraulics",
                "roof_geometry_sha256": hydraulic["roof_geometry_sha256"],
                "layout_sha256": hydraulic["layout_sha256"],
                "missing": {},
                "shortfalls": {"outlets": sorted(row["id"] for row in layout["outlets"]),
                               "overflow": [overflow_routes[0]["gutter_id"]]},
                "passes": False,
            }
            declared_fixings = {item["id"]: item for item in conveyance["gutter_fixings"]}
            assert {item["gutter_id"] for item in fixings} == declared_fixings.keys()
            for item in fixings:
                source_fixing = declared_fixings[item["gutter_id"]]
                assert item["fascia_id"] == source_fixing["fascia_id"]
                assert item["fascia_checksum"] == delivered["properties"]["edge_trim"]["checksum"]
                assert len(item["stations_mm"]) == len(source_fixing["points_mm"])
                assert item["observed_end_mm"] == pytest.approx(100.)
                fixing_lines.append(
                    f"FIX {item['gutter_id']} / {item['fascia_id']} | {len(item['stations_mm'])} BRACKETS"
                    f" | SPAN {item['observed_spacing_mm']:.6g}/500 mm | END 100/150 mm"
                )
            evidence = plane_evidence["conveyance_checks"]
            assert evidence["run_slope_checks"] == {
                route["id"]: {
                    "minimum_slope": route["minimum_slope"],
                    "lowest_segment_slope": 0.02,
                    "basis_ref": route["minimum_slope_basis_ref"],
                }
                for route in conveyance["run_paths"] if route["id"].startswith("LATERAL-")
            }
        doc = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
        capacity_note, = [entity for entity in doc.modelspace()
                          if {"ROOF_OUTLET_CAPACITY", "cad_sheet_id=A-301"} <= markers(entity)]
        expected_capacity_lines = [
            line for line in capacity_note.plain_text(split=True) if "RATED 1 L/min | SHORTFALL" in line
        ]
        assert len(expected_capacity_lines) == len(layout["outlets"])
        if physical_drainage:
            from ezdxf import bbox

            viewport, = [entity for entity in doc.layout("A-301").query("VIEWPORT")
                         if entity.dxf.id > 1 and entity.dxf.status > 0]
            model_per_paper = viewport.dxf.view_height / viewport.dxf.height
            assert model_per_paper == pytest.approx(150)
            assert capacity_note.dxf.char_height / model_per_paper == pytest.approx(3)
            roof_ink = [entity for entity in doc.modelspace()
                        if entity is not capacity_note and "cad_sheet_id=A-301" in markers(entity)]
            note_bounds = bbox.extents([capacity_note], fast=False)
            roof_bounds = bbox.extents(roof_ink, fast=False)
            assert note_bounds.extmin.x - roof_bounds.extmax.x >= 2.999 * model_per_paper
            center = viewport.dxf.view_center_point
            half_width = viewport.dxf.width * model_per_paper / 2
            half_height = viewport.dxf.view_height / 2
            assert center.x - half_width <= note_bounds.extmin.x <= note_bounds.extmax.x <= center.x + half_width
            assert center.y - half_height <= note_bounds.extmin.y <= note_bounds.extmax.y <= center.y + half_height
            note_lines = capacity_note.plain_text(split=True)
            assert len(note_lines) == 18 + len(fixing_lines) + len(overflow_lines)
            assert all(note_lines.count(line) == 1 for line in fixing_lines + overflow_lines)
            for route in conveyance["run_paths"]:
                if route["id"].startswith("LATERAL-"):
                    length = math.dist(*route["points_mm"])
                    assert note_lines.count(f"PATH {route['id']} | LENGTH {length:.9g} mm | Z 200 TO 190 mm") == 1
        drain_rows = [entity for entity in doc.modelspace()
                      if {"ROOF_DOWNSPOUT", "cad_sheet_id=A-301"} <= markers(entity)]
        assert len(drain_rows) == len(layout["outlets"])
        assert {data(entity)["drainage_item_id"]: entity.dxf.radius * 2 for entity in drain_rows} == {
            row["id"]: row["diameter_mm"] for row in layout["outlets"]
        }
        lines = [entity for entity in doc.modelspace() if {"ROOF_MEMBER_AXIS", "cad_sheet_id=A-301"} <= markers(entity)]
        assert {data(entity)["roof_member_id"] for entity in lines} == {row["id"] for row in rows}
        expected = {row["id"]: tuple(tuple(p[:2]) for p in row["axis_mm"]) for row in rows}
        contract = json.loads(archive.read(manifest["cad_package_contract"]["proofs"]["package_contract"]))
        bearing = contract["coordinate_system"]["building_rotation_deg"]
        angle = math.radians(-bearing)
        actual = {data(entity)["roof_member_id"]: ((entity.dxf.start.x, entity.dxf.start.y),
                                                  (entity.dxf.end.x, entity.dxf.end.y)) for entity in lines}
        assert actual.keys() == expected.keys()
        for entity in lines:
            assert data(entity)["coordinate_frame"] == "WCS"
            assert float(data(entity)["wcs_rotation_deg"]) == bearing
        for identity, source_axis in expected.items():
            transformed = [(x*math.cos(angle)-y*math.sin(angle), x*math.sin(angle)+y*math.cos(angle))
                           for x, y in source_axis]
            # DXF's WCS rotation has finite float representation, not changed source coordinates.
            for observed, wanted in zip(actual[identity], transformed, strict=True):
                assert observed == pytest.approx(wanted, abs=1e-6)
    import fitz
    from tests.helpers.report_roof_drainage import verify_pdf_drainage

    generated_pdf = await client.post(f"/api/v1/design-runs/{run['id']}/exports/A7", headers=headers)
    assert generated_pdf.status_code == 200, generated_pdf.text
    downloaded_pdf = await client.get(f"/api/v1/exports/{generated_pdf.json()['id']}/download", headers=headers)
    assert downloaded_pdf.status_code == 200, downloaded_pdf.text
    plotted = verify_pdf_drainage(downloaded_pdf.content, delivered)
    assert plotted["scale"] > 0
    pdf_path = tmp_path / "roof-plan.pdf"
    pdf_path.write_bytes(downloaded_pdf.content)
    with fitz.open(pdf_path) as document:
        text = "\n".join(page.get_text() for page in document)
        readable_check_lines = expected_capacity_lines + fixing_lines + overflow_lines
        assert all(text.splitlines().count(line) == 1 for line in readable_check_lines)
        for route in hydraulic.get("conveyance", {}).get("run_paths", []):
            if route["id"].startswith("LATERAL-"):
                length = math.dist(*route["points_mm"])
                assert text.splitlines().count(
                    f"PATH {route['id']} | LENGTH {length:.9g} mm | Z 200 TO 190 mm"
                ) == 1
        assert "ROOF DRAINAGE NEEDS ENGINEER INPUT" in text
        assert f"FRAMING GEOMETRY: {len(rows)} MEMBERS / {quantity['bearing_count']} COLUMN-HEAD BEARINGS" in text
        assert "PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED" in text
        assert "ROOF STRUCTURE NEEDS ENGINEER INPUT" in text
        for page in document:
            spans = [span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
                     for span in line["spans"]]
            for span in spans:
                if span["text"] not in readable_check_lines:
                    continue
                bounds = fitz.Rect(span["bbox"])
                assert page.rect.contains(bounds) and span["size"] >= 2.499 * 72 / 25.4
                assert all((bounds & fitz.Rect(other["bbox"])).get_area() <= .1
                           for other in spans if other is not span)

@pytest.mark.parametrize("with_transfer", [False, True], ids=["direct", "transfer"])
async def test_new_run_recovers_after_explicit_upper_roof_bearings_are_supplied(request, with_transfer, tmp_path):
    from app.models.bim_core import Floor, Project
    from app.models.geometry_runtime import StructuralColumn
    from app.models.run_results import BOQItem, CalcResult, DesignArtifact, DesignRun
    from app.services.brief_materialization import _ensure_roof_plane

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I missing upper roof bearings")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        owner = await session.get(Project, project_id)
        spec = await session.get(ProjectSpec, spec_id)
        assert owner is not None and spec is not None
        upper = (await session.scalars(select(Floor).where(
            Floor.project_id == project_id, Floor.floor_number == 2))).one()
        columns = (await session.scalars(select(StructuralColumn).where(
            StructuralColumn.project_id == project_id))).all()
        assert columns and all(column.floor_id != upper.id for column in columns)
        lower_by_label = {column.column_label: str(column.id) for column in columns}

        spec.spec_json = {**spec.spec_json, "roof": {
            "type": {"value": "gable_roof", "source": "user"},
            "footprint_mm": {"value": [[2500, 3500], [8000, 3500], [8000, 9000], [2500, 9000]],
                             "source": "user"},
            "slope": {"value": 25, "source": "user"},
            "overhang_m": {"value": 0, "source": "user"},
            "framing_draft": {
                "schema": "scaffold.roof_framing_draft_input/1", "profile_id": "UPPER-SUPPORT-CONTROL",
                "profile_version": "1", "basis_ref": "Upper-floor rejection control",
                "max_frame_spacing_mm": 3000, "max_purlin_spacing_mm": 1500, "roof_clearance_mm": 50,
                "seed_section": {"kind": "solid_rectangle", "width_mm": 100, "depth_mm": 100,
                                 "material": "ANALYTIC-TIMBER", "basis_ref": "Unapproved control section"},
            },
        }}
        await _ensure_roof_plane(session, owner, spec, 2, None, top_floor=upper)
        roof = (await session.scalars(select(RoofPlane).where(
            RoofPlane.project_id == project_id))).one()
        assert roof.floor_id == upper.id
        roof_id, original_properties = roof.id, deepcopy(roof.properties)
        run_ids = select(DesignRun.id).where(DesignRun.project_id == project_id)
        original_run_ids = set((await session.scalars(run_ids)).all())
        await session.commit()

    rejected = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                 headers=headers, json={"spec_id": brief["spec_id"]})
    assert rejected.status_code == 409, rejected.text
    detail = rejected.json()["detail"]
    assert detail["code"] == "NEEDS_ENGINEER_INPUT"
    assert "actual owning-floor column heads required" in detail["message"]
    assert str(upper.id) in detail["message"]
    assert "upper net floor covers 0 of 4 preceding-storey column footprints" in detail["message"]
    async with factory() as session:
        current_run_ids = set((await session.scalars(run_ids)).all())
        assert original_run_ids <= current_run_ids
        failed_id, = current_run_ids - original_run_ids
        failed = await session.get(DesignRun, failed_id)
        assert failed is not None and failed.status == "failed"
        assert failed.finished_at is not None
        assert detail["message"] in failed.result_summary["error"]
        for model in (CalcResult, BOQItem, DesignArtifact):
            assert await session.scalar(select(model.id).where(model.design_run_id == failed_id).limit(1)) is None
        assert (await session.get(RoofPlane, roof_id)).properties == original_properties

    upper_column_ids = set()
    async with factory() as session:
        for index, (x, y) in enumerate(((3, 4), (7.5, 4), (3, 8.5), (7.5, 8.5)), start=1):
            column_id = uuid.uuid4()
            upper_column_ids.add(str(column_id))
            session.add(StructuralColumn(
                id=column_id, project_id=project_id, floor_id=upper.id,
                x_m=x, y_m=y, column_label=f"UPPER-{index}",
                section_width_m=0.2, section_depth_m=0.2, height_m=2.5,
                section_type="rectangular", material="reinforced_concrete",
                source_spec_id=spec_id, source="user", status="preliminary",
                properties={"basis": "Explicit upper-storey geometry control"},
            ))
        await session.commit()

    async with factory() as session:
        declared = await session.get(StructuralColumn, column_id)
        declared.properties = {**declared.properties, "roof_transfer_support": {
            "lower_column_ids": [lower_by_label["C-A2"], lower_by_label["C-B1"]],
            "width_m": 0.3, "depth_m": 0.2, "basis_ref": "Out-of-floor transfer control",
        }}
        await session.commit()
    rejected_transfer = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                          headers=headers, json={"spec_id": brief["spec_id"]})
    assert rejected_transfer.status_code == 409, rejected_transfer.text
    transfer_detail = rejected_transfer.json()["detail"]
    assert transfer_detail["code"] == "NEEDS_ENGINEER_INPUT"
    assert "Roof transfer width and full span must fit the verified upper net floor" in transfer_detail["message"]
    async with factory() as session:
        attempted_ids = set((await session.scalars(run_ids)).all())
        rejected_id, = attempted_ids - original_run_ids - {failed_id}
        assert (await session.get(DesignRun, rejected_id)).status == "failed"
        assert await session.scalar(
            select(DesignArtifact.id).where(DesignArtifact.design_run_id == rejected_id)
        ) is None
        declared = await session.get(StructuralColumn, column_id)
        declared.properties = {"basis": "Explicit upper-storey geometry control"}
        if with_transfer:
            declared = (await session.scalars(select(StructuralColumn).where(
                StructuralColumn.floor_id == upper.id, StructuralColumn.column_label == "UPPER-1"))).one()
            transfer_upper_id = str(declared.id)
            ground = (await session.scalars(select(Floor).where(
                Floor.project_id == project_id, Floor.floor_number == 1))).one()
            depth = 0.2
            height = float(upper.z_top_m - upper.slab_thickness_m - ground.level_z_m) - depth
            anchor_ids = []
            for index, offset in enumerate((-0.3, 0.3)):
                anchor_id = uuid.uuid4()
                anchor_ids.append(str(anchor_id))
                session.add(StructuralColumn(
                    id=anchor_id, project_id=project_id, floor_id=ground.id,
                    column_label=f"TRANSFER-SUPPORT-{index}", x_m=float(declared.x_m) + offset,
                    y_m=declared.y_m, section_width_m=0.2, section_depth_m=0.2,
                    height_m=height, section_type="rectangular", material="reinforced_concrete",
                    source_spec_id=spec_id, source="user", status="preliminary",
                    properties={"basis": "Analytic transfer download control"},
                ))
            declared.properties = {**declared.properties, "roof_transfer_support": {
                "lower_column_ids": anchor_ids, "width_m": 0.35, "depth_m": depth,
                "basis_ref": "Analytic transfer download control",
                "load_path": {"model": "pin_roller_with_torsion_at_first_support",
                              "basis_ref": "Analytical two-end restraints",
                              "beam_unit_weight_kn_m3": 25., "column_unit_weight_kn_m3": 25.},
            }}
            active_spec = await session.get(ProjectSpec, spec_id)
            roof_source = active_spec.spec_json["roof"]
            active_spec.spec_json = {**active_spec.spec_json, "roof": {**roof_source, "framing_draft": {
                **roof_source["framing_draft"], "gravity_analysis": _analytical_gravity_profile(),
            }}}
        await session.commit()

    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    assert run["id"] != str(failed_id)
    geometry = run["input_snapshot"]["architecture_geometry"]
    basis = read_roof_framing_basis(geometry)
    assert basis is not None and basis["capacity_approval"] is False
    upper_basis, = basis["roofs"]
    assert upper_basis["support_floor_id"] == str(upper.id)
    assert upper_basis["bearing_count"] == 4
    frozen, = geometry["ancillary_geometry"]["roof_planes"]
    assert {row["column_id"] for row in frozen["properties"]["structure_bearings"]["bearings"]} == upper_column_ids
    assert calculations["architecture"]["roof_framing_draft_basis"] == basis
    generated = await client.post(f"/api/v1/design-runs/{run['id']}/exports/FLR-PLAN-DXF", headers=headers)
    assert generated.status_code == 200, generated.text
    downloaded = await client.get(f"/api/v1/exports/{generated.json()['id']}/download", headers=headers)
    assert downloaded.status_code == 200, downloaded.text
    cad_path = tmp_path / "upper-roof-cad.zip"
    cad_path.write_bytes(downloaded.content)
    with ZipFile(cad_path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]["structure_bearings"] == frozen["properties"]["structure_bearings"]
        if with_transfer:
            transfer, = upper_basis["transfer_geometry"]
            assert transfer["upper_column_id"] == transfer_upper_id
            assert transfer["lower_column_ids"] == anchor_ids
            assert delivered["source_ref"]["transfer_geometry"] == [transfer]
            demand, = calculations["architecture"]["roof_transfer_demands"][str(frozen["id"])]
            frame_report = delivered["properties"]["frame_analysis_report"]
            assert frame_report == calculations["architecture"]["roof_gravity_analysis"][str(frozen["id"])]
            assert demand["frame_source_sha256"] == frame_report["source_sha256"]
            assert frame_report["bearing_nodes"][demand["bearing_id"]]["column_id"] == transfer_upper_id
            contact_z = frame_report["bearing_contact_demands"][demand["bearing_id"]]["combinations"]["G"]["force_kn"][2]
            assert demand["beam_self_weight_kn"] == pytest.approx(.6 * .35 * .2 * 25)
            assert demand["upper_column_self_weight_kn"] == pytest.approx(2.5 * .2 * .2 * 25)
            result = demand["combinations"]["G"]
            transmitted_z = math.fsum(row["force_kn"][2] for row in result["lower_column_demands"].values())
            assert transmitted_z == pytest.approx(contact_z - demand["beam_self_weight_kn"] - demand["upper_column_self_weight_kn"])
            assert result["residual_moment_knm"] == pytest.approx([0., 0., 0.], abs=1e-8)
            assert set(result["lower_column_demands"]) == set(anchor_ids)
        members = frozen["properties"]["structure_layout"]["members"]
        drawing = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
        delivered_member_ids = {
            data(entity)["roof_member_id"] for entity in drawing.modelspace()
            if {"ROOF_MEMBER_AXIS", "cad_sheet_id=A-301"} <= markers(entity)
        }
        assert delivered_member_ids == {member["id"] for member in members}

    import fitz

    generated_pdf = await client.post(f"/api/v1/design-runs/{run['id']}/exports/A7", headers=headers)
    assert generated_pdf.status_code == 200, generated_pdf.text
    downloaded_pdf = await client.get(f"/api/v1/exports/{generated_pdf.json()['id']}/download", headers=headers)
    assert downloaded_pdf.status_code == 200, downloaded_pdf.text
    expected_notes = {
        f"FRAMING GEOMETRY: {len(delivered_member_ids)} MEMBERS / {len(upper_column_ids)} COLUMN-HEAD BEARINGS",
        "PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED",
        "ROOF STRUCTURE NEEDS ENGINEER INPUT",
    }
    observed_notes = []
    pdf_path = tmp_path / "upper-roof-A7.pdf"
    pdf_path.write_bytes(downloaded_pdf.content)
    with fitz.open(pdf_path) as document:
        for page in document:
            spans = [span for block in page.get_text("dict")["blocks"]
                     for line in block.get("lines", []) for span in line["spans"]]
            for span in spans:
                if span["text"] not in expected_notes:
                    continue
                observed_notes.append(span["text"])
                bounds = fitz.Rect(span["bbox"])
                assert page.rect.contains(bounds)
                assert span["size"] >= 2.499 * 72 / 25.4
                assert all((bounds & fitz.Rect(other["bbox"])).get_area() <= 0.1
                           for other in spans if other is not span)
    assert sorted(observed_notes) == sorted(expected_notes)
    async with factory() as session:
        assert (await session.get(DesignRun, failed_id)).status == "failed"


@pytest.mark.parametrize("face_setback_mm", [0., 10.], ids=["legacy", "fitted"])
async def test_actual_new_run_freezes_weld_geometry_and_downloads_recomputed_checks(request, tmp_path, face_setback_mm):
    """Actual API source changes affect the new run and retain the earlier snapshot."""
    import numpy as np
    import pymupdf

    from app.models.run_results import DesignRun

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I source-bound weld calibration")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "one floor house 2 bedrooms 1 bathroom land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    profile = {
        "schema": "scaffold.roof_framing_draft_input/1", "profile_id": "API-ANALYTICAL-RHS", "profile_version": "1",
        "basis_ref": "Independent API source calibration", "max_frame_spacing_mm": 3000.,
        "max_purlin_spacing_mm": 1500., "roof_clearance_mm": 50.,
        "seed_section": {
            "kind": "rectangular_hollow_catalog", "width_mm": 100., "depth_mm": 100., "material": "S355",
            "basis_ref": "Steel for Life Blue Book HFSHS UK v18, 100x100x6.3 dimensions and properties",
            "profile_id": "HFSHS-100x100x6.3", "area_m2": .00232, "iy_m4": 3.36e-6, "iz_m4": 3.36e-6, "j_m4": 5.34e-6,
        },
        "gravity_analysis": {
            **_analytical_gravity_profile(), "elastic_modulus_mpa": 210000.,
            "unit_weight_kn_m3": 18.2*9.80665/1000/.00232,
            "torsion_m4": 5.34e-6, "material_basis_ref": "SCI P362 4.1.2.6; HFSHS UK v18 mass 18.2 kg/m",
        },
    }
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        parent = (await session.scalars(select(RoofPlane).where(RoofPlane.project_id == uuid.UUID(project["id"])))).one()
        parent_id, parent_properties = parent.id, deepcopy(parent.properties)
        await _declare_calibration_heads(session, spec)
        spec.spec_json = {**spec.spec_json, "roof": {**(spec.spec_json.get("roof") or {}), "framing_draft": profile}}
        await session.commit()
    first, first_calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    first_snapshot = deepcopy(first["input_snapshot"])
    roof, = first_snapshot["architecture_geometry"]["ancillary_geometry"]["roof_planes"]
    props = roof["properties"]
    report = first_calculations["architecture"]["roof_gravity_analysis"][roof["id"]]
    nodes = {node["id"]: node for node in report["nodes"]}
    support_nodes = {row["node_id"] for row in report["bearing_nodes"].values()}
    node_id, connection_end = max(
        ((node, end) for node, ends in report["member_on_joint_global_actions"].items()
         if node in support_nodes for end in ends),
        key=lambda item: math.hypot(*item[1]["combinations"]["G"][3:]),
    )
    member, = [m for m in props["structure_layout"]["members"] if m["id"] == connection_end["member_id"]]
    origin = np.array(nodes[node_id]["point_mm"])
    toward = np.array(nodes[connection_end["toward_node"]]["point_mm"])
    normal = (toward-origin)/np.linalg.norm(toward-origin)
    result, = [m for m in report["members"] if m["member_id"] == member["id"]]
    depth = np.array(result["section_depth_global"])
    width = np.cross(normal, depth)
    weld = {
        "schema": "scaffold.roof_connection_fillet_welds/1", "profile_id": "HFSHS-100x100x6.3", "material": "S355",
        "basis_ref": "Analytical full-size flat-face welds; SCI P362 8.3.3", "material_basis_ref": "Analytical strength",
        "wall_thickness_mm": 6.3, "outer_corner_radius_mm": 9.45, "throat_mm": 4.,
        "weaker_part_fu_mpa": 470., "beta_w": .9, "gamma_m2": 1.25, "full_size_at_ends": True,
        "segments_mm": [
            {"id": f"W{index}", "points_mm": [
                (origin + face_setback_mm*normal + side*50*width + v*20*depth).tolist() for v in (-1, 1)]}
            for index, side in enumerate((-1, 1), 1)
        ],
    }
    detail = {"member_id": member["id"], "point_mm": origin.tolist(), "toward_mm": toward.tolist(),
              "detail_ref": "Analytical RHS end plate", "rating_ref": "Analytical weld-only case", "fillet_weld_group": weld}
    profile["gravity_analysis"]["connection_end_details"] = [detail]
    profile["bearing_geometry"] = "horizontal_eave_bottom_overlap"
    profile["gravity_analysis"]["section_fit_by_roof"] = {
        roof["id"]: {"schema": "scaffold.roof_member_section_fit/1",
                     "basis_ref": "Analytical untrimmed body interference calibration",
                     "cuts": {row["id"]: {"start_mm": 0., "end_mm": 0.}
                              for row in props["structure_layout"]["members"]}},
    }
    matching_end = "start" if member["axis_mm"][0] == origin.tolist() else "end"
    if face_setback_mm:
        fit = profile["gravity_analysis"]["section_fit_by_roof"][roof["id"]]
        fit["schema"] = "scaffold.roof_member_section_fit/2"
        fit["cuts"][member["id"]][matching_end+"_mm"] = face_setback_mm
    assert member["axis_mm"][0 if matching_end == "start" else 1] == origin.tolist()
    profile["gravity_analysis"]["bending_end_releases_by_roof"] = {
        roof["id"]: [{"member_id": member["id"], "end": matching_end, "point_mm": origin.tolist(),
                      "axes": ["local_y"], "detail_ref": "Analytical single-axis bending release",
                      "rotation_capacity": {
                          "basis_ref": "Analytical rotation shortfall calibration",
                          "positive_limits_rad": {"local_y": .002},
                          "negative_limits_rad": {"local_y": .002},
                      }}],
    }
    axes = ("fx_kn", "fy_kn", "fz_kn", "mx_knm", "my_knm", "mz_knm")
    profile["gravity_analysis"]["contact_envelopes_by_column"] = {
        binding["column_id"]: {
            "schema": "scaffold.roof_bearing_contact_envelope/1",
            "column_id": binding["column_id"],
            "detail_ref": "Analytical seat for "+binding["column_id"],
            "basis_ref": "Analytical calibration, declared signed interaction",
            "positive_limits": dict.fromkeys(axes, 100.),
            "negative_limits": {**dict.fromkeys(axes, 100.), "fz_kn": 1.},
        }
        for binding in report["bearing_nodes"].values()
    }
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        spec.spec_json = {**spec.spec_json, "roof": {**spec.spec_json["roof"], "framing_draft": profile}}
        await session.commit()
    second, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    assert second["id"] != first["id"]
    geometry = second["input_snapshot"]["architecture_geometry"]
    basis = read_roof_framing_basis(geometry)
    assert basis["declaration"] == profile
    frozen, = geometry["ancillary_geometry"]["roof_planes"]
    assert frozen["properties"]["frame_analysis"]["connection_end_details"] == [detail]
    captured = calculations["architecture"]["roof_gravity_analysis"][frozen["id"]]
    quantity, = basis["roofs"]
    length_m = math.fsum(math.dist(*row["axis_mm"]) for row in frozen["properties"]["structure_layout"]["members"])/1000
    assert quantity["candidate_volume_m3"] == pytest.approx(length_m*.00232)
    expected_weight_kn = length_m*18.2*9.80665/1000
    roof_area_m2 = frozen["properties"]["solved_geometry"]["plan_area_m2"]
    assert captured["equilibrium"]["G"]["applied_force_kn"] == pytest.approx(
        [0., 0., -(roof_area_m2*1.5+expected_weight_kn)])
    for row in captured["members"]:
        assert row["section"]["area_m2"] == pytest.approx(.00232)
        assert row["section"]["iy_m4"] == row["section"]["iz_m4"] == pytest.approx(3.36e-6)
        assert row["section"]["j_m4"] == pytest.approx(5.34e-6)
    checked = [end["connection_end_check"] for ends in captured["member_on_joint_global_actions"].values()
               for end in ends if "connection_end_check" in end]
    weld_check, = checked
    weld_report = weld_check["fillet_weld_report"]
    if face_setback_mm:
        fitted = captured["fitted_joints"]
        assert not fitted["preliminary_source_complete"]
        assert len(fitted["unrated_nodes"]) == len(captured["nodes"])
        assert fitted["unrated_bearings"] == []
        face, = [end for end in fitted["nodes"][node_id]["ends"] if end["member_id"] == member["id"]]
        assert face["face_mm"] == pytest.approx(origin + face_setback_mm*normal)
        assert weld_report["centroid_mm"] == pytest.approx(face["face_mm"])
    else:
        assert "fitted_joints" not in captured
    assert weld_report["area_mm2"] == pytest.approx(320.)
    assert all(row["length_mm"] == pytest.approx(40.) for row in weld_report["effective_welds"])
    assert not weld_report["combinations"]["G"]["passes"], "Short calibration welds must retain their shortfall"
    from app.services.calculators.roof_connection_welds import CONNECTION_NOTE_MARKER, connection_note_lines

    expected_notes = connection_note_lines(captured)
    assert "SHORTFALL" in expected_notes[1]
    assert sum(row["status"] == "missing_detail" for row in captured["connection_end_coverage"]) > 0
    assert captured["capacity_approval"] is False
    release = captured["bending_end_release_checks"][member["id"]][matching_end]
    assert release["point_mm"] == origin.tolist()
    assert release["local_moment_knm_by_combination"]["G"]["local_y"] == pytest.approx(0., abs=1e-8)
    rotation = release["rotation_capacity_check"]["combinations"]["G"]
    local_y = rotation["axes"]["local_y"]
    assert local_y["joint_rad"] == pytest.approx(0., abs=1e-12)
    assert abs(local_y["relative_rad"]) > .002
    assert local_y["utilization"] == pytest.approx(abs(local_y["relative_rad"])/.002)
    assert not rotation["passes"]
    assert expected_notes[-3] == f"JOINT ROTATION {abs(local_y['relative_rad'])*1000:.6g} / 2 MRAD | SHORTFALL"
    section_fit = captured["section_fit_check"]
    assert not section_fit["passes"]
    assert len(section_fit["cut_body_lengths_mm"]) == len(captured["members"])
    assert expected_notes[-2] == f"MEMBER ENVELOPES | {len(section_fit['overlap_pairs'])} OVERLAPPING PAIRS"
    assert all(row["minimum_axis_overlap_mm"] > 0 for row in section_fit["overlap_pairs"])
    assert first_calculations["architecture"]["roof_gravity_analysis"][roof["id"]]["joint_model"] != captured["joint_model"]
    final_bearings = frozen["properties"]["structure_bearings"]
    assert final_bearings["schema"] == "scaffold.roof_structure_bearings/2"
    assert props["structure_bearings"]["schema"] == "scaffold.roof_structure_bearings/1"
    final_roles = {row["id"]: row["role"] for row in frozen["properties"]["structure_layout"]["members"]}
    assert all(final_roles[row["member_id"]] == "eave_beam" for row in final_bearings["bearings"])
    assert all(row["seat_footprint"]["gross_overlap_mm2"] > 0. for row in final_bearings["bearings"])
    minimum_seat = min(row["seat_footprint"]["gross_overlap_mm2"] for row in final_bearings["bearings"])
    assert expected_notes[-1] == f"EAVE SEATS 4 | MIN GROSS OVERLAP {minimum_seat:.6g} MM2"
    for bearing_id, contact in captured["bearing_contact_demands"].items():
        binding = captured["bearing_nodes"][bearing_id]
        check = contact["contact_envelope_check"]
        assert check["column_id"] == binding["column_id"]
        demand = contact["combinations"]["G"]
        expected = math.fsum(
            abs(value)/(1. if key == "fz_kn" and value < 0 else 100.)
            for key, value in zip(axes, (*demand["force_kn"], *demand["moment_knm"]), strict=True))
        assert check["combinations"]["G"]["utilization"] == pytest.approx(expected)
    assert any(not row["contact_envelope_check"]["combinations"]["G"]["passes"]
               for row in captured["bearing_contact_demands"].values())
    async with factory() as session:
        saved_first = await session.get(DesignRun, uuid.UUID(first["id"]))
        assert saved_first.input_snapshot == first_snapshot
        saved_parent = await session.get(RoofPlane, parent_id)
        assert saved_parent.properties == parent_properties
    for code, filename in (("FLR-PLAN-DXF", "cad.zip"), ("A7", "roof-plan.pdf")):
        generated = await client.post(f"/api/v1/design-runs/{second['id']}/exports/{code}", headers=headers)
        assert generated.status_code == 200, generated.text
        downloaded = await client.get(f"/api/v1/exports/{generated.json()['id']}/download", headers=headers)
        assert downloaded.status_code == 200, downloaded.text
        (tmp_path/filename).write_bytes(downloaded.content)
    with ZipFile(tmp_path/"cad.zip") as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]["frame_analysis_report"] == captured
        assert delivered["properties"]["frame_analysis"]["connection_end_details"] == [detail]
        from app.services.generators.drawing_sheet_scorecard import _read_roof_edge_source

        bundle = {name: archive.read(name) for name in archive.namelist()}
        source, errors = _read_roof_edge_source(manifest, bundle)
        assert source is not None and not errors, errors
        assert source[frozen["id"]]["_frame_report"] == captured
        assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in delivered["properties"]["gaps"]
        drawing = ezdxf.read(StringIO(archive.read("A-ARCH.dxf").decode("utf-8-sig")))
        note, = [entity for entity in drawing.modelspace() if CONNECTION_NOTE_MARKER in markers(entity)]
        assert tuple(note.plain_text(split=True)) == expected_notes
    with pymupdf.open(tmp_path/"roof-plan.pdf") as document:
        text = "\n".join(page.get_text() for page in document)
        assert "SHORTFALL" in document[0].get_text()
        assert "ROOF STRUCTURE NEEDS ENGINEER INPUT" in text
        assert "PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED" in text
        assert all(text.splitlines().count(line) == 1 for line in expected_notes)
        for page in document:
            page.get_pixmap()


async def test_actual_new_run_selects_member_candidate_and_downloads_unchanged_source(request, tmp_path):
    import pymupdf

    from app.models.run_results import DesignRun
    from app.models.geometry_runtime import StructuralColumn
    from tests.helpers.roof_member_search import member_search_declaration

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I bounded roof member search")
    (tmp_path/"owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "one floor house 2 bedrooms 1 bathroom land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    declaration = member_search_declaration()
    too_deep = deepcopy(next(p for p in declaration["candidate_profiles"] if p["profile_id"] == "RHS-PUBLISHED"))
    too_deep["profile_id"] = "RHS-TOO-DEEP-FOR-ACTUAL-CLEARANCE"
    # Rotate the published principal axes together with the actual section.
    # The original 200 mm vertical orientation remains an infeasible control.
    for candidate in declaration["candidate_profiles"]:
        section, gravity = candidate["seed_section"], candidate["gravity_analysis"]
        section["width_mm"], section["depth_mm"] = section["depth_mm"], section["width_mm"]
        section["iy_m4"], section["iz_m4"] = section["iz_m4"], section["iy_m4"]
        bending = gravity["section_bending_rating"]
        for values in (bending, bending["reduced_moment_row"]):
            values["local_y_knm"], values["local_z_knm"] = values["local_z_knm"], values["local_y_knm"]
        stability = gravity["rhs_member_stability_basis"]
        stability["local_y_buckling_moment_knm"], stability["local_z_buckling_moment_knm"] = (
            stability["local_z_buckling_moment_knm"], stability["local_y_buckling_moment_knm"])
        axes = gravity["axial_compression_rating"]["axes"]
        axes["local_y"], axes["local_z"] = axes["local_z"], axes["local_y"]
    declaration["candidate_profiles"].append(too_deep)
    seed, = [p for p in declaration["candidate_profiles"] if p["profile_id"] == "RHS-PUBLISHED"]
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        parent = (await session.scalars(select(RoofPlane).where(RoofPlane.project_id == uuid.UUID(project["id"])))).one()
        parent_id, parent_properties = parent.id, deepcopy(parent.properties)
        await _declare_calibration_heads(session, spec)
        spec.spec_json = {**spec.spec_json, "roof": {**(spec.spec_json.get("roof") or {}), "framing_draft": seed}}
        await session.commit()
    first, _, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    first_snapshot = deepcopy(first["input_snapshot"])
    async with factory() as session:
        spec = await session.get(ProjectSpec, uuid.UUID(brief["spec_id"]))
        spec.spec_json = {**spec.spec_json, "roof": {**spec.spec_json["roof"], "framing_draft": declaration}}
        await session.commit()
    exhausted = await client.post(f"/api/v1/projects/{project['id']}/design-runs",
                                  headers=headers, json={"spec_id": brief["spec_id"]})
    assert exhausted.status_code == 409, exhausted.text[:1000]
    diagnostic = exhausted.json()["detail"]["message"]
    assert "candidate_search.exhausted" in diagnostic
    assert "member_displacement_shortfall" in diagnostic and "member_resistance_shortfall" in diagnostic
    # The original four supports really leave a long span. Add explicit real
    # ground-column geometry to the editable calibration source before retrying.
    # The failed model and the first frozen run retain their original inventory.
    columns = first_snapshot["architecture_geometry"]["ancillary_geometry"]["columns"]
    xs, ys = sorted({c["x_m"] for c in columns}), sorted({c["y_m"] for c in columns})
    assert len(xs) == len(ys) == 2
    along_y = ys[-1]-ys[0] > xs[-1]-xs[0]
    long_values, short_values = (ys, xs) if along_y else (xs, ys)
    new_positions = [(long_values[0]+(long_values[-1]-long_values[0])*part/3, side)
                     for part in (1, 2) for side in short_values]
    async with factory() as session:
        prototype = await session.get(StructuralColumn, uuid.UUID(columns[0]["id"]))
        for index, (along, across) in enumerate(new_positions, 1):
            x, y = (across, along) if along_y else (along, across)
            session.add(StructuralColumn(
                project_id=prototype.project_id, floor_id=prototype.floor_id,
                column_label=f"SEARCH-CALIBRATION-{index}", x_m=x, y_m=y,
                section_width_m=prototype.section_width_m, section_depth_m=prototype.section_depth_m,
                height_m=prototype.height_m, source_spec_id=uuid.UUID(brief["spec_id"]),
                properties={"source_rule": "explicit_member_search_calibration_support"},
                source="ai", status="preliminary"))
        await session.commit()
    second, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    assert second["id"] != first["id"]
    geometry = second["input_snapshot"]["architecture_geometry"]
    basis = read_roof_framing_basis(geometry)
    search = basis["candidate_search"]
    assert search["declaration"] == declaration and search["selected_profile_id"] == "RHS-PUBLISHED"
    expected_seed = deepcopy(seed)
    expected_seed["gravity_analysis"]["combination_ordering"] = "lexicographic"
    assert basis["declaration"] == expected_seed and basis["capacity_approval"] is False
    assert calculations["architecture"]["roof_framing_draft_basis"] == basis
    assert any("Member search selected RHS-PUBLISHED" in text for text in calculations["architecture"]["warnings"])
    outcomes = {row["profile_id"]: row for row in search["outcomes"]}
    assert outcomes["ANALYTICAL-LIGHT-SHORTFALL"]["status"] == "rejected"
    assert outcomes["ANALYTICAL-HEAVY"]["status"] == "within_declared_member_bounds"
    assert outcomes[too_deep["profile_id"]]["status"] == "rejected"
    assert "clearance" in outcomes[too_deep["profile_id"]]["diagnostic"]
    frozen, = geometry["ancillary_geometry"]["roof_planes"]
    assert len(frozen["properties"]["structure_bearings"]["bearings"]) == 8
    captured = calculations["architecture"]["roof_gravity_analysis"][frozen["id"]]
    length = math.fsum(math.dist(*m["axis_mm"]) for m in frozen["properties"]["structure_layout"]["members"])/1000
    weight = length*28.1*9.80665/1000
    area = frozen["properties"]["solved_geometry"]["plan_area_m2"]
    assert search["selected_self_weight_kn"] == pytest.approx(weight)
    assert captured["equilibrium"]["G"]["applied_force_kn"] == pytest.approx([0., 0., -(1.5*area+weight)])
    async with factory() as session:
        assert (await session.get(DesignRun, uuid.UUID(first["id"]))).input_snapshot == first_snapshot
        assert (await session.get(RoofPlane, parent_id)).properties == parent_properties
    for code, filename in (("FLR-PLAN-DXF", "cad.zip"), ("A7", "roof-plan.pdf")):
        generated = await client.post(f"/api/v1/design-runs/{second['id']}/exports/{code}", headers=headers)
        assert generated.status_code == 200, generated.text
        downloaded = await client.get(f"/api/v1/exports/{generated.json()['id']}/download", headers=headers)
        assert downloaded.status_code == 200, downloaded.text
        (tmp_path/filename).write_bytes(downloaded.content)
    with ZipFile(tmp_path/"cad.zip") as archive:
        manifest = json.loads(archive.read("manifest.json"))
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered, = model["composition"]["roof"]["planes"]
        assert delivered["properties"]["frame_analysis_report"] == captured
        assert delivered["properties"]["structure_layout"]["catalog_section"] == seed["seed_section"]
        from app.services.generators.roof_member_search_proof import BINDING, PROOF_MEMBER, check_member_search_bundle, member_search_digest

        bundle = {name: archive.read(name) for name in archive.namelist()}
        assert delivered["properties"][BINDING] == member_search_digest(search)
        assert check_member_search_bundle(manifest, bundle, model["composition"]) == search
        proof = json.loads(bundle[PROOF_MEMBER])
        assert proof["architecture_snapshot"] == geometry
        assert proof["lineage"] == model["lineage"]
        assert proof["architecture_snapshot"]["ancillary_geometry"]["columns"] == geometry["ancillary_geometry"]["columns"]
        altered = deepcopy(bundle)
        proof["architecture_snapshot"]["roof_framing_draft_basis"]["candidate_search"]["selected_profile_id"] = "ANALYTICAL-HEAVY"
        altered[PROOF_MEMBER] = json.dumps(proof).encode()
        changed_manifest = deepcopy(manifest)
        changed_manifest["roof_member_search"]["sha256"] = sha256(altered[PROOF_MEMBER]).hexdigest()
        with pytest.raises(ValueError, match="frozen framing differs"):
            check_member_search_bundle(changed_manifest, altered, model["composition"])
        assert "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT" in delivered["properties"]["gaps"]
        for name in archive.namelist():
            if name.lower().endswith(".dxf"):
                drawing = ezdxf.read(StringIO(archive.read(name).decode("utf-8-sig")))
                audit = drawing.audit()
                assert not audit.errors and not audit.fixes
    with pymupdf.open(tmp_path/"roof-plan.pdf") as document:
        text = "\n".join(page.get_text() for page in document)
        assert "ROOF STRUCTURE NEEDS ENGINEER INPUT" in text
        assert "PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED" in text
        for page in document:
            page.get_pixmap()
    (tmp_path/"search-readback.json").write_text(json.dumps(search, indent=2), encoding="utf-8")


async def test_foundation_refresh_does_not_use_upper_roof_columns(request):
    from app.models.bim_core import Floor, Project
    from app.models.geometry_runtime import Footing, StructuralColumn
    from app.services.brief_materialization import _ensure_foundation_sources

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I level-scoped foundation source")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof"))
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        owner = await session.get(Project, project_id)
        spec = await session.get(ProjectSpec, spec_id)
        assert owner is not None and spec is not None
        ground, upper = (await session.scalars(select(Floor).where(
            Floor.project_id == project_id).order_by(Floor.floor_number))).all()
        original = (await session.scalars(select(StructuralColumn).where(
            StructuralColumn.project_id == project_id, StructuralColumn.floor_id == ground.id,
            StructuralColumn.column_label == "C-A1"))).one()
        original.column_label = "RETIRED-C-A1"
        upper_column = StructuralColumn(
            project_id=project_id, floor_id=upper.id, column_label="C-A1", x_m=5, y_m=6,
            section_width_m=0.2, section_depth_m=0.2, height_m=2.5,
            properties={"source_rule": "explicit_upper_support_geometry"},
            source_spec_id=spec_id, source="ai", status="preliminary",
        )
        session.add(upper_column)
        await session.flush()

        await _ensure_foundation_sources(session, owner, spec, None)
        await session.flush()
        labels = select(StructuralColumn).where(
            StructuralColumn.project_id == project_id, StructuralColumn.column_label == "C-A1")
        scoped_columns = (await session.scalars(labels)).all()
        assert {column.floor_id for column in scoped_columns} == {ground.id, upper.id}
        assert (upper_column.floor_id, float(upper_column.x_m), float(upper_column.y_m)) == (upper.id, 5, 6)
        assert await session.scalar(select(Footing.id).where(Footing.column_id == upper_column.id)) is None
        ground_column, = [column for column in scoped_columns if column.floor_id == ground.id]
        assert await session.scalar(select(Footing.id).where(Footing.column_id == ground_column.id)) is not None
