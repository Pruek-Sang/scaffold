"""Authorized new-run floor source must reach quantities and CAD without mocks."""
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import uuid
from zipfile import ZipFile

import pytest
import ezdxf
from shapely.geometry import Polygon
from shapely import union_all
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.geometry_runtime import WallSegment
from app.models.run_results import DesignRun
from app.services.exports import ExportService, _build_generator_input
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _generate_export, _run_design,
    canonical_standard_profile as canonical_standard_profile,
)


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client",
    "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize("source_kind", ["spec_row", "import_on_zero_axis"])
async def test_actual_grade_beam_source_freezes_into_boq_and_c4(request, tmp_path, source_kind):
    """Use a supplied test geometry row to prove transport, without sizing a beam."""
    from decimal import Decimal
    import re

    import openpyxl
    import pymupdf
    from sqlalchemy import select

    from app.models.bim_core import Floor
    from app.models.geometry_runtime import GradeBeamORM, StructuralColumn
    from app.services.generators.geometry_materializer import materialize_all

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I grade-beam source readback")
    brief = await _create_brief_spec(client, headers, project["id"])
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    width, depth = Decimal("0.25"), Decimal("0.35")
    async with factory() as db:
        floor = (await db.scalars(select(Floor).where(Floor.project_id == project_id, Floor.floor_number == 1))).one()
        columns = (await db.scalars(select(StructuralColumn).where(
            StructuralColumn.project_id == project_id, StructuralColumn.floor_id == floor.id,
        ).order_by(StructuralColumn.x_m, StructuralColumn.y_m))).all()
        start, end = columns[:2]
        coordinates = {
            "start_x_m": start.x_m, "start_y_m": start.y_m,
            "end_x_m": end.x_m, "end_y_m": end.y_m,
        }
        if source_kind == "import_on_zero_axis":
            coordinates["start_x_m"] = coordinates["end_x_m"] = Decimal("0")
            valid = {**coordinates, "width_m": width, "depth_m": depth, "material": "reinforced_concrete"}
            report = await materialize_all(
                db,
                project_id=project_id,
                design_run_id=None,
                floor_id_map={key: floor.id for key in ("grade_beams", "stair_shafts", "riser_zones", "route_vertices")},
                full_payload={"grade_beams": [
                    valid,
                    {**valid, "end_y_m": valid["start_y_m"]},
                    {**valid, "end_x_m": None},
                    {**valid, "start_x_m": "NaN"},
                    {**valid, "start_y_m": "unknown"},
                ]},
                source_spec_id=spec_id,
            )
            assert report.table_counts == {"grade_beams": 1}
            assert report.warnings == [
                "grade_beams[1]: coincident endpoints, skipping",
                "grade_beams[2]: missing or invalid coords ['end_x_m'], skipping",
                "grade_beams[3]: missing or invalid coords ['start_x_m'], skipping",
                "grade_beams[4]: missing or invalid coords ['start_y_m'], skipping",
            ]
            supplied = (await db.scalars(select(GradeBeamORM).where(GradeBeamORM.project_id == project_id))).one()
            assert supplied.source_spec_id == spec_id
        else:
            supplied = GradeBeamORM(
                project_id=project_id, floor_id=floor.id, source_spec_id=spec_id,
                **coordinates, width_m=width, depth_m=depth, material="reinforced_concrete",
                status="preliminary", source="engineer", properties={"scope": "local takeoff fixture"},
            )
            db.add(supplied)
        await db.commit()
    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    geometry = run["input_snapshot"]["architecture_geometry"]
    beam, = geometry["ancillary_geometry"]["grade_beams"]
    assert beam["id"] == str(supplied.id)
    assert (beam["width_m"], beam["depth_m"]) == (float(width), float(depth))
    assert {key: beam[key] for key in coordinates} == {key: float(value) for key, value in coordinates.items()}
    span = math.hypot(float(coordinates["end_x_m"] - coordinates["start_x_m"]),
                      float(coordinates["end_y_m"] - coordinates["start_y_m"]))
    assert span > 0

    async with factory() as db:
        editable = await db.get(GradeBeamORM, supplied.id)
        assert editable is not None
        editable.width_m = Decimal("0.45")
        await db.commit()

    concrete = await _generate_export(client, headers, run["id"], "BOQ-CONC")
    c4 = await _generate_export(client, headers, run["id"], "C4")
    takeoff = concrete["metadata"]["concrete_geometry_takeoff"]
    component, = [row for row in takeoff["rows"] if row["source_table"] == "bim.grade_beams"]
    assert component["source_id"] == beam["id"]
    assert component["dimensions_m"] == pytest.approx({"length_m": span, "width_m": float(width), "depth_m": float(depth)})
    assert component["quantity_m3"] == pytest.approx(span * float(width * depth), abs=5e-7)
    assert not any("Grade beam" in message for message in takeoff["missing_sources"])
    with io.BytesIO(concrete["content"]) as workbook_input:
        workbook = openpyxl.load_workbook(workbook_input, data_only=True)
        line, = [row for row in workbook["BOQ-CONC"].iter_rows(values_only=True) if row[1] == component["description"]]
        assert (line[4], line[5], line[6], line[7], line[8]) == (component["quantity_m3"], "m3", None, None, "UNPRICED")
        workbook.close()

    assert c4["metadata"]["source_data_contract"]["required_sources"]["grade_beams"] == 1
    with pymupdf.open(stream=c4["content"], filetype="pdf") as pdf:
        page = pdf[0]
        scale_label = re.search(r"SCALE\s+1:(\d+)", page.get_text(), re.IGNORECASE)
        assert scale_label, page.get_text()
        points_per_m = 1000 * 72 / 25.4 / int(scale_label[1])
        strokes = [item[1:] for drawing in page.get_drawings()
                   if drawing["color"] == pytest.approx((.3, .3, .5), abs=1e-5)
                   for item in drawing["items"] if item[0] == "l"]
        assert len(strokes) == 2
        assert all(pair[0].distance_to(pair[1]) / points_per_m == pytest.approx(span, abs=0.001) for pair in strokes)
        plot_width_m = strokes[0][0].distance_to(strokes[1][0]) / points_per_m
        assert plot_width_m == pytest.approx(float(width), abs=0.001)
    (tmp_path / "BOQ-CONC.xlsx").write_bytes(concrete["content"])
    (tmp_path / "C4.pdf").write_bytes(c4["content"])
    (tmp_path / "grade-beam-readback.json").write_text(json.dumps({
        "scope": "LOCAL_SUPPLIED_TEST_GEOMETRY",
        "source_kind": source_kind,
        "coordinates_m": {key: beam[key] for key in coordinates},
        "design_run_id": run["id"], "source_id": beam["id"], "takeoff": component,
        "c4_plot_width_m": plot_width_m, "boq_sha256": concrete["sha256"], "c4_sha256": c4["sha256"],
    }, indent=2), encoding="utf-8")


async def test_actual_ceiling_finish_spec_survives_new_run_and_reaches_boq_and_e3(request, tmp_path):
    """Freeze a supplied room finish before generating the two documents."""
    import openpyxl
    import pymupdf
    from sqlalchemy import select

    from app.models.bim_core import ProjectSpec, Room

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I ceiling finish source readback")
    brief = await _create_brief_spec(client, headers, project["id"])
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as db:
        room = (await db.scalars(select(Room).where(
            Room.project_id == project_id, Room.name == "Living Room",
        ))).one()
        spec = await db.get(ProjectSpec, spec_id)
        assert spec is not None
        finish = {
            "schema": "scaffold.ceiling_finish/1",
            "finish_id": str(uuid.uuid4()),
            "room_id": str(room.id),
            "floor_id": str(room.floor_id),
            "height_above_floor_mm": 2450,
            "material_ref": "GYPSUM-PAINTED-TEST",
            "source_status": "explicit_design_input",
            "source_ref": {"source_id": str(spec_id), "source_path": "architecture.ceiling_finishes[0]"},
            "pattern": {"kind": "plain"},
        }
        spec.spec_json = {
            **spec.spec_json,
            "architecture": {**spec.spec_json.get("architecture", {}), "ceiling_finishes": [finish]},
        }
        await db.commit()

    run, _calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    snapshot = run["input_snapshot"]
    assert snapshot.get("architecture", {}).get("ceiling_finishes") == [finish]

    async with factory() as db:
        spec = await db.get(ProjectSpec, spec_id)
        assert spec is not None
        spec.spec_json = {
            **spec.spec_json,
            "architecture": {**spec.spec_json["architecture"], "ceiling_finishes": [
                {**finish, "height_above_floor_mm": 2350, "material_ref": "EDITED-LATER"},
            ]},
        }
        await db.commit()

    boq = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    roof_lighting = await _generate_export(client, headers, run["id"], "E3")
    measured, = [
        row for row in boq["metadata"]["architectural_finish_takeoff"]["rows"] if row["kind"] == "Ceiling finish"
    ]
    boundary = Polygon(measured["boundary_mm"])
    assert boundary.is_valid and boundary.area > 0
    assert measured["area_m2"] == pytest.approx(boundary.area / 1_000_000)
    assert (measured["source_id"], measured["room_id"], measured["floor_id"], measured["spec_id"]) == (
        finish["finish_id"], finish["room_id"], finish["floor_id"], str(spec_id),
    )
    assert measured["material_ref"] == finish["material_ref"]
    with io.BytesIO(boq["content"]) as stream:
        workbook = openpyxl.load_workbook(stream, data_only=True)
        visible, = [
            row for row in workbook["BOQ-ARCH"].iter_rows(values_only=True)
            if row[10] == finish["finish_id"]
        ]
        assert visible[3:9] == (
            finish["material_ref"], pytest.approx(measured["area_m2"]), "m2", None, None, "UNPRICED",
        )
        workbook.close()

    with pymupdf.open(stream=roof_lighting["content"], filetype="pdf") as pdf:
        printed = "\n".join(page.get_text() for page in pdf)
    assert "CLG 2.45m" in printed and finish["material_ref"] in printed
    assert "EDITED-LATER" not in printed and "CLG 2.35m" not in printed
    (tmp_path / "BOQ-ARCH.xlsx").write_bytes(boq["content"])
    (tmp_path / "E3.pdf").write_bytes(roof_lighting["content"])
    (tmp_path / "ceiling-finish-readback.json").write_text(json.dumps({
        "scope": "LOCAL_SUPPLIED_CEILING_FINISH_TEST",
        "design_run_id": run["id"], "spec_id": str(spec_id), "finish": finish,
        "quantity": measured, "boq_sha256": boq["sha256"], "e3_sha256": roof_lighting["sha256"],
    }, indent=2), encoding="utf-8")


async def test_new_run_brief_budget_and_east_site_match_exported_documents(request, tmp_path):
    import openpyxl
    from pypdf import PdfReader

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I east 240 m2 document audit")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 60 sq.wah width 12 m depth 20 m "
        "facing east budget 2.5 million THB 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    snapshot = run["input_snapshot"]
    (tmp_path / "snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    for field, value in (("budget_thb", 2500000.0), ("land_area_sqw", 60.0), ("orientation", "east")):
        assert snapshot[field]["value"] == value
        assert snapshot[field]["provenance"]["source"] == "user"

    circuits = calculations["electrical"]["circuits"]
    rcd = calculations["rcd_compliance"]
    assert rcd["circuits_checked"] == len(circuits)
    assert [row["circuit_id"] for row in rcd["circuit_checks"]] == [row["circuit_id"] for row in circuits]
    assert rcd["compliance"]["compliant"] is True
    protected = [row for row in circuits if row["requires_rcd"]]
    assert any(row["type"] == "lighting" for row in protected)
    assert all(row["rcd_type"] == "RCBO 30mA" for row in protected)
    earthing = calculations["earthing"]
    electrode = earthing["single_rod_resistance"]
    electrode_label = f"{electrode['rod_diameter_m'] * 1000:g} mm x {electrode['rod_length_m']:g} m"
    system = earthing["system_check"]["system_type"]
    target = earthing["rod_count"]["target_ohm"]

    receipt = {"project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"]}
    for code, expected in (
        ("OWNER-SUMMARY", ("2,500,000.00 THB", "Lot Area: 60 sq.w. (240.00 m²)", "East")),
        ("X3", ("Lot Width: 12.0m", "Lot Depth: 20.0m")),
        ("X2", (f"{len(circuits)} circuits assessed / 0 findings", f"{system} / modeled",
                f"design target ≤ {target:g} ohm")),
        ("SLD", (f"System: {system}", f"EARTH <= {target:g} ohm", electrode_label,
                 *(f"{row['circuit_id']} {row['rcd_type']} {row['breaker_a']:g}A" for row in protected))),
    ):
        artifact = await _generate_export(client, headers, run["id"], code)
        (tmp_path / f"{code}.pdf").write_bytes(artifact["content"])
        text = " ".join(
            " ".join((page.extract_text() or "").split())
            for page in PdfReader(io.BytesIO(artifact["content"])).pages
        )
        for printed in expected:
            assert printed in text, (code, printed)
        receipt[code] = {key: artifact[key] for key in ("export_id", "sha256")}

    roof_plan = await _generate_export(client, headers, run["id"], "A7")
    architecture_boq = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    takeoff = architecture_boq["metadata"]["architectural_finish_takeoff"]
    roof, = [row for row in takeoff["rows"] if row["kind"] == "Roof covering"]
    assert any("no declared finish" in finding for finding in takeoff["findings"])
    assert not [row for row in takeoff["rows"] if row["kind"] == "Ceiling finish"]
    roof_sources = snapshot["architecture_geometry"]["ancillary_geometry"]["roof_planes"]
    source, = [row for row in roof_sources if row["id"] == roof["source_id"]]
    model = source["properties"]["solved_geometry"]
    assert roof["geometry_sha256"] == model["geometry_sha256"]
    assert roof["material_ref"] == source["material"]
    assert roof["area_m2"] == pytest.approx(sum(face["surface_area_m2"] for face in model["faces"]))
    roof_text = " ".join(" ".join((page.extract_text() or "").split())
                         for page in PdfReader(io.BytesIO(roof_plan["content"])).pages)
    assert f"ROOF AREA {roof['area_m2']:.2f}m2" in roof_text
    workbook = openpyxl.load_workbook(io.BytesIO(architecture_boq["content"]), data_only=True)
    roof_line, = [row for row in workbook["BOQ-ARCH"].iter_rows(values_only=True)
                  if row[10] == roof["source_id"] and row[1].startswith("Roof covering")]
    assert roof_line[3] == roof["material_ref"]
    assert roof_line[4] == pytest.approx(roof["area_m2"])
    assert roof_line[5:9] == ("m2", None, None, "UNPRICED")
    for code, artifact in (("A7", roof_plan), ("BOQ-ARCH", architecture_boq)):
        extension = "pdf" if code == "A7" else "xlsx"
        (tmp_path / f"{code}.{extension}").write_bytes(artifact["content"])
        receipt[code] = {key: artifact[key] for key in ("export_id", "sha256")}
    (tmp_path / "export-readback.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")


async def test_new_run_wall_tops_follow_actual_slab_and_preserve_disclosed_source(request, tmp_path):
    """Real Brief/DB capture;not a manufactured geometry/calculator response."""
    from shapely.geometry import LineString

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I NEW wall slab datum")
    (tmp_path / "owned-project.json").write_text(json.dumps({"project_id": project["id"]}), encoding="utf-8")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 10 m depth 20 m "
        "facing north north aligns with front budget 2.5 million 4 people parking 1 car "
        "architecture electrical sanitary structural BOQ gable roof solar-ready"))
    run, calculations, _boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    snapshot = run["input_snapshot"]
    (tmp_path / "snapshot.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    geometry = snapshot["architecture_geometry"]
    floors = sorted(geometry["floors"], key=lambda row: row["level_z_m"])
    assert len(floors) == 2
    lower, upper = floors
    region = union_all([Polygon(row["exterior_m"], row["holes_m"])
                        for row in upper["floor_plate_source"]["regions"]])
    target = upper["level_z_m"]-upper["slab_thickness_m"]-lower["level_z_m"]
    candidates = []
    for wall in geometry["walls"]:
        if wall["floor_id"] != lower["id"]:
            continue
        line = LineString([(wall["start_x_m"], wall["start_y_m"]),
                           (wall["end_x_m"], wall["end_y_m"])])
        strip = line.buffer(wall["thickness_m"]/2, cap_style=2)
        if region.buffer(1e-9).covers(strip):
            candidates.append(wall)
    assert candidates, "NEW_RUN_WALL_DATUM_COVERAGE_EMPTY"
    mismatches = [{"wall_id": wall["id"], "actual_m": wall["height_m"], "expected_m": target}
                  for wall in candidates if abs(wall["height_m"]-target) > 1e-9]
    assert mismatches == [], ("NEW_RUN_WALL_DATUM_MISMATCH", mismatches)
    assert snapshot["wall_datum_policy"] == "SCAFFOLD-NEW-RUN-PRELIMINARY-WALL-DATUM/1"
    disclosure = snapshot["derived_wall_datum"]
    assert disclosure["review_status"] == "needs_engineer_review"
    assert disclosure["statement"] in run["result_summary"]["warnings"]
    assert disclosure["changes"] and set(row["wall_id"] for row in disclosure["changes"]) >= {w["id"] for w in candidates}
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        saved = await session.get(DesignRun, uuid.UUID(run["id"]))
        assert saved is not None and disclosure["statement"] in saved.assumptions
        source = _build_generator_input(*await ExportService()._load_generation_data(session, uuid.UUID(run["id"])))
        for row in disclosure["changes"]:
            editable = await session.get(WallSegment, uuid.UUID(row["wall_id"]))
            assert editable is not None and editable.design_run_id is None
            assert float(editable.height_m) == row["before_height_m"], "WALL_DATUM_MUTATED_EDITABLE_SOURCE"
    (tmp_path / "source-input.json").write_text(json.dumps(asdict(source), default=str), encoding="utf-8")
    (tmp_path / "source-readback.json").write_text(json.dumps({"run": run, "calculations": calculations}, default=str), encoding="utf-8")
    transported = {str(wall["id"]): wall for floor in source.dxf_composition.floors for wall in floor.wall_segments}
    for wall in candidates:
        assert transported[wall["id"]]["height_mm"] == pytest.approx(wall["height_m"]*1000., abs=1e-9)
    assert calculations["architecture"]["wall_datum_basis"] == disclosure


async def test_new_real_run_freezes_floor_regions_and_recalculates_slab_quantity(request, tmp_path):
    path = Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    recorded = json.loads(raw)
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="P28I authorized NEW floor source")
    brief = await _create_brief_spec(client, headers, project["id"], content=recorded["prompt"])
    run, calculations, boq = await _run_design(client, headers, project["id"], brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as session:
        saved = await session.get(DesignRun, uuid.UUID(run["id"]))
        assert saved is not None
        snapshot = deepcopy(saved.input_snapshot)
        (tmp_path / "actual-new-run-floor-source.json").write_text(
            json.dumps(snapshot, indent=2), encoding="utf-8")
        architecture = snapshot["architecture_geometry"]
        wall_basis = snapshot["derived_wall_datum"]
        assert wall_basis == architecture["wall_datum_basis"] == calculations["architecture"]["wall_datum_basis"]
        assert wall_basis["changes"]
        assert wall_basis["statement"] in saved.assumptions
        assert wall_basis["statement"] in run["result_summary"]["warnings"]
        assert wall_basis["review_status"] == "needs_engineer_review"
        assert architecture["project_id"] == project["id"]
        assert architecture["spec_id"] == brief["spec_id"]
        assert architecture["design_run_id"] == run["id"]
        assert len(architecture["floors"]) == 2
        missing = [f["floor_number"] for f in architecture["floors"]
                   if not isinstance(f.get("floor_plate_source"), dict)]
        assert missing == [], f"FLOOR_PLATE_SOURCE_MISSING: actual NEW run {run['id']}, floors={missing}"
        assert snapshot["floor_plate_policy"] == "SCAFFOLD-NEW-RUN-PRELIMINARY-FLOOR/1"
        disclosures = snapshot["derived_floor_assumptions"]
        assert len(disclosures) == len(architecture["floors"])
        for disclosure in disclosures:
            owner, = [floor for floor in architecture["floors"] if floor["id"] == disclosure["floor_id"]]
            assert disclosure["source_rule"] == snapshot["floor_plate_policy"]
            assert disclosure["profile_sha256"] == owner["floor_plate_source"]["profile_sha256"]
            assert disclosure["net_area_m2"] == owner["floor_plate_source"]["net_area_m2"]
            assert disclosure["statement"] in saved.assumptions
            assert disclosure["statement"] in run["result_summary"]["warnings"]
            assert "engineer review" in disclosure["statement"]
        net_volume = 0.0
        for floor in architecture["floors"]:
            profile = floor["floor_plate_source"]
            assert profile["schema"] == "scaffold.floor_plate/1"
            assert profile["source_status"] == "derived_preliminary"
            assert profile["review_status"] == "needs_engineer_review"
            assert profile["floor_id"] == floor["id"]
            assert profile["source_room_ids"] == sorted(
                r["id"] for r in architecture["rooms"] if r["floor_id"] == floor["id"])
            polygons = [Polygon(r["exterior_m"], r["holes_m"]) for r in profile["regions"]]
            assert polygons and all(p.is_valid and p.area > 0 for p in polygons)
            geometry = union_all(polygons)
            assert geometry.area == pytest.approx(profile["net_area_m2"], abs=1e-9)
            assert sum(p.area for p in polygons) == pytest.approx(geometry.area, abs=1e-9)
            net_volume += geometry.area * floor["slab_thickness_m"]
            for shaft in architecture["ancillary_geometry"]["stair_shafts"]:
                if floor["floor_number"] != shaft["top_floor_number"]:
                    continue
                void = shaft["properties"]["stair_geometry"]["upper_void_vertices_mm"]
                opening = Polygon([(v[0]/1000, v[1]/1000) for v in void])
                assert geometry.intersection(opening).area <= 1e-9, "FLOOR_PLATE_UPPER_STAIR_VOID_FILLED"
        slab, = [row for row in boq["items"] if row.get("price_snapshot", {}).get(
            "quantity_evidence_id") == "boq.concrete.floor_slab"]
        assert slab["unit"] == "m3"
        assert slab["quantity"] == pytest.approx(round(net_volume, 3), abs=1e-9)
        civil = calculations["civil"]
        stair_sources = {s["id"]: s for s in architecture["ancillary_geometry"]["stair_shafts"]}
        stair_circuits = {c["circuit_id"]: c for c in calculations["electrical"]["circuits"]
                          if c["source_ref"].get("stair_shaft_id")}
        assert len(stair_circuits) == len(stair_sources) == 1
        for c in stair_circuits.values():
            shaft = stair_sources[c["source_ref"]["stair_shaft_id"]]
            assert c["name"] == f"Stair Lighting {shaft['shaft_label']}"
            assert c["stair_lighting_group"]["stair_label"] == shaft["shaft_label"]
            assert c["source_ref"]["stair_geometry_sha256"] == shaft["properties"]["stair_geometry"]["geometry_sha256"]
        footing_source = architecture["ancillary_geometry"]["footings"]
        support_ids = sorted({f["column_id"] for f in footing_source})
        foundation_errors = []
        if civil["column_basis"]["column_count"] != len(support_ids):
            foundation_errors.append({"error": "SUPPORT_COUNT", "source": len(support_ids),
                                      "civil": civil["column_basis"]["column_count"]})
        for f in footing_source:
            if f["bearing_capacity_kpa"] != civil["footing"]["soil_bearing_kpa"]:
                foundation_errors.append({"error": "BEARING_SOURCE", "id": f["id"],
                    "source": f["bearing_capacity_kpa"], "civil": civil["footing"]["soil_bearing_kpa"]})
            if f["width_m"]*f["length_m"] < civil["footing"]["required_area_m2"]:
                foundation_errors.append({"error": "FOOTING_AREA", "id": f["id"],
                    "source": f["width_m"]*f["length_m"], "required": civil["footing"]["required_area_m2"]})
        assert foundation_errors == [], ("NEW_RUN_FOUNDATION_SOURCE_NOT_COORDINATED", foundation_errors)
        assert snapshot["foundation_policy"] == "SCAFFOLD-NEW-RUN-PRELIMINARY-FOUNDATION/1"
        assert civil["column_basis"]["source_column_ids"] == support_ids
        assert civil["floor_slab_self_weight_kn"] == pytest.approx(
            round(net_volume * civil["calculation_profile"]["reinforced_concrete_unit_weight_kn_m3"], 3), abs=1e-9)
        assert civil["calculation_evidence_manifest"]["entries"][0]["formula_id"] == "scaffold.structural.preliminary-gravity-loads/3"
        disclosure = snapshot["derived_foundation_assumption"]
        assert disclosure["source_rule"] == snapshot["foundation_policy"]
        assert disclosure["statement"] in saved.assumptions
        assert disclosure["statement"] in run["result_summary"]["warnings"]
        assert disclosure["review_status"] == "needs_engineer_review"
        volume = sum(f["width_m"]*f["length_m"]*f["depth_m"] for f in footing_source)
        assert civil["foundation_concrete_volume_m3"] == pytest.approx(round(volume, 6), abs=1e-9)
        assert disclosure["concrete_volume_m3"] == pytest.approx(round(volume, 6), abs=1e-9)
        assert {r["footing_id"] for r in disclosure["rows"]} == {f["id"] for f in footing_source}
        for row in disclosure["rows"]:
            f, = [f for f in footing_source if f["id"] == row["footing_id"]]
            assert row["after"] == {key: f[key] for key in row["after"]}
            assert row["before"] == f["properties"]["previous_geometry"]
        assert calculations["architecture"]["rooms"]
        loaded = await ExportService()._load_generation_data(session, uuid.UUID(run["id"]))
        mapped = _build_generator_input(*loaded)
        (tmp_path / "actual-new-floor-generator-input.json").write_text(
            json.dumps(asdict(mapped), indent=2, default=str), encoding="utf-8")
        assert mapped.dxf_composition is not None
        source_columns = {row["id"]: row for row in architecture["ancillary_geometry"]["columns"]}
        column_payload = asdict(mapped.dxf_composition).get("columns", [])
        assert {str(row["id"]) for row in column_payload} == set(source_columns), (
            "CAD_COLUMN_SOURCE_TRANSPORT_MISSING", sorted(source_columns), column_payload)
        assert len(column_payload) == len(source_columns)
        for column in column_payload:
            original = source_columns[str(column["id"])]
            assert str(column["floor_id"]) == original["floor_id"]
            for target, source in (("x_mm", "x_m"), ("y_mm", "y_m"),
                                   ("width_mm", "section_width_m"),
                                   ("depth_mm", "section_depth_m"), ("height_mm", "height_m")):
                assert column[target] == pytest.approx(original[source]*1000, abs=1e-9)
            assert column["source_status"] == original["status"]
            assert column["source_ref"]["source_id"] == original["id"]
            assert column["source_ref"]["source_spec_id"] == brief["spec_id"]
        for floor in mapped.dxf_composition.floors:
            original, = [r for r in architecture["floors"] if r["id"] == str(floor.floor_id)]
            assert floor.floor_plate_source == original["floor_plate_source"]
        assert saved.input_snapshot == snapshot
    import openpyxl

    concrete_export = await client.post(
        f"/api/v1/design-runs/{run['id']}/exports/BOQ-CONC", headers=headers
    )
    assert concrete_export.status_code == 200, concrete_export.text
    concrete_payload = concrete_export.json()
    concrete_download = await client.get(
        f"/api/v1/exports/{concrete_payload['id']}/download", headers=headers
    )
    assert concrete_download.status_code == 200, concrete_download.text
    (tmp_path / "actual-new-floor-concrete.xlsx").write_bytes(concrete_download.content)
    workbook = openpyxl.load_workbook(io.BytesIO(concrete_download.content), data_only=True)
    concrete_metadata = concrete_payload["metadata"]["concrete_geometry_takeoff"]
    concrete_rows = {
        row["source_id"]: row for row in concrete_metadata["rows"] if row["source_table"] == "bim.footings"
    }
    assert set(concrete_rows) == {row["id"] for row in footing_source}
    assert sum(row["quantity_m3"] for row in concrete_rows.values()) == pytest.approx(volume, abs=0.000004)
    displayed = {row[1]: row for row in workbook["BOQ-CONC"].iter_rows(values_only=True) if row[8] == "UNPRICED"}
    for row in concrete_rows.values():
        cells = displayed[row["description"]]
        assert (cells[4], cells[5], cells[6], cells[7]) == (row["quantity_m3"], "m3", None, None)
    assert concrete_metadata["source_manifest_hash"] == civil["calculation_evidence_manifest"]["manifest_hash"]

    arch_export = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    (tmp_path / "actual-new-floor-architecture.xlsx").write_bytes(arch_export["content"])
    from tests.helpers.boq_workbook_readback import read_boq_workbook

    arch_price = read_boq_workbook(arch_export["content"], "BOQ-ARCH", mapped.boq_items, {
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
    })
    assert arch_price["rows"] > 0
    faces = arch_export["metadata"]["wall_surface_takeoff"]
    surface_rows = {(r["wall_id"], r["face"]): r for r in faces["rows"]}
    source_walls = {wall["id"]: wall for wall in architecture["walls"]}
    expected_face_ids = {(wall_id, "Room side") for wall_id in source_walls}
    expected_face_ids.update((wall_id, "Exterior side") for wall_id, wall in source_walls.items() if wall["is_exterior"])
    assert set(surface_rows) == expected_face_ids and len(faces["rows"]) == len(expected_face_ids)
    assert not faces["unbound_opening_ids"]
    arch_book = openpyxl.load_workbook(io.BytesIO(arch_export["content"]), data_only=True)
    saved_separations = [json.loads(row[1]) for row in arch_book["metadata"].iter_rows(values_only=True)
                         if row[0] == "wall_surface_takeoff_separate_wall_link"]
    assert saved_separations == faces["separate_wall_links"]
    volumes = {item["floor_id"]: item for item in faces["wall_assembly_volumes"]}
    assert set(volumes) == {wall["floor_id"] for wall in source_walls.values()}
    rendered_volumes = [row for row in arch_book["BOQ-ARCH"].iter_rows(values_only=True)
                        if row[1] == "Modeled wall assembly"]
    assert len(rendered_volumes) == len(volumes)
    for row in rendered_volumes:
        volume = volumes[row[10]]
        assert row[3:10] == (volume["gross_volume_m3"], volume["net_volume_m3"], "m3", None, None,
                            "UNPRICED", volume["opening_volume_m3"])
        assert set(volume["wall_ids"]) == {identity for identity, wall in source_walls.items()
                                           if wall["floor_id"] == row[10]}
        assert volume["net_volume_m3"] == pytest.approx(
            volume["gross_volume_m3"] - volume["opening_volume_m3"], abs=2e-6)
    lines = [r for r in arch_book["BOQ-ARCH"].iter_rows(values_only=True) if r[3] in {"Room side", "Exterior side"}]
    assert len(lines) == len(surface_rows)
    for line in lines:
        source_row = surface_rows[line[10], line[3]]
        assert (line[4], line[8]) == (source_row["net_area_m2"], source_row["price_status"])
        assert line[6] is None and line[7] is None
        source_wall = source_walls[line[10]]
        assert source_row["gross_area_m2"] == pytest.approx(
            math.hypot(source_wall["end_x_m"] - source_wall["start_x_m"],
                       source_wall["end_y_m"] - source_wall["start_y_m"]) * source_wall["height_m"],
            abs=5e-7,
        )
    neighbours = {w.get("adjacent_wall_segment_id") for w in source_walls.values()}
    measured_openings = 0
    for wall_id, wall in source_walls.items():
        if wall_id in neighbours or wall.get("adjacent_wall_segment_id"):
            continue
        hosted = [o for o in architecture["openings"] if o["wall_segment_id"] == wall_id]
        if not hosted:
            continue
        measured_openings += len(hosted)
        row = surface_rows[wall_id, "Room side"]
        assert row["opening_ids"] == sorted(o["id"] for o in hosted)
        assert row["opening_area_m2"] == pytest.approx(sum(o["width_m"] * o["height_m"] for o in hosted), abs=5e-7)
        assert row["net_area_m2"] == pytest.approx(row["gross_area_m2"] - row["opening_area_m2"], abs=1e-6)
    assert measured_openings > 0
    (tmp_path / "actual-new-floor-architecture-readback.json").write_text(json.dumps({
        "design_run_id": run["id"], "export_id": arch_export["export_id"], "sha256": arch_export["sha256"],
        "price_readback": arch_price, "wall_surface_takeoff": faces,
    }, indent=2), encoding="utf-8")

    generated = await client.post(f"/api/v1/design-runs/{run['id']}/exports/FLR-PLAN-DXF", headers=headers)
    (tmp_path / "actual-floor-export-response.json").write_text(json.dumps({
        "status": generated.status_code, "body": generated.json()}, indent=2), encoding="utf-8")
    assert generated.status_code == 200, generated.text
    export = generated.json()
    downloaded = await client.get(f"/api/v1/exports/{export['id']}/download", headers=headers)
    assert downloaded.status_code == 200, downloaded.text
    content = downloaded.content
    (tmp_path / "actual-new-floor-package.zip").write_bytes(content)
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    truth = verify_cad_package_truth(content)
    (tmp_path / "actual-new-floor-independent-truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    assert truth["verdict"] == "PASS", truth["errors"]
    with ZipFile(io.BytesIO(content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["design_run_id"] == run["id"]
        assert manifest["export_id"] == export["id"]
        model = json.loads(archive.read(manifest["drawing_set"]["proofs"]["model"]))
        delivered_walls = {str(w["id"]): w for floor in model["composition"]["floors"] for w in floor["wall_segments"]}
        assert set(delivered_walls) == {w["id"] for w in architecture["walls"]}
        for original in architecture["walls"]:
            delivered = delivered_walls[original["id"]]
            for target, key in (("height_mm", "height_m"), ("thickness_mm", "thickness_m"),
                                ("start_x_mm", "start_x_m"), ("start_y_mm", "start_y_m"),
                                ("end_x_mm", "end_x_m"), ("end_y_mm", "end_y_m")):
                assert delivered[target] == pytest.approx(original[key]*1000., abs=1e-9), (
                    "CAD_WALL_DATUM_SOURCE_DRIFT", original["id"], target)
        for row in wall_basis["changes"]:
            wall = delivered_walls[row["wall_id"]]
            length = ((wall["end_x_mm"]-wall["start_x_mm"])**2+
                      (wall["end_y_mm"]-wall["start_y_mm"])**2)**.5/1000.
            assert row["gross_side_area_after_m2"] == pytest.approx(length*wall["height_mm"]/1000., abs=1e-9)
        topology = json.loads(archive.read("proofs/electrical_topology_model.json"))
        electrical = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8-sig")))
        for identity, original in stair_circuits.items():
            delivered, = [c for c in topology["circuits"] if c["circuit_id"] == identity]
            assert delivered["description"] == original["name"]
            assert delivered["source_ref"]["stair_shaft_id"] == original["source_ref"]["stair_shaft_id"]
            descriptions = []
            for text in electrical.modelspace().query("MTEXT"):
                if not text.has_xdata("SCAFFOLD"):
                    continue
                tags = dict(str(t.value).split("=",1) for t in text.get_xdata("SCAFFOLD")
                            if t.code == 1000 and "=" in str(t.value))
                if tags.get("circuit_id") == identity and tags.get("schedule_field", "").endswith("description"):
                    assert tags["cad_sheet_id"].startswith("E-602")
                    assert tags["display_truncated"] == "false"
                    descriptions.append(" ".join(text.plain_text().split()))
            assert descriptions == [original["name"]], ("STAIR_SCHEDULE_SOURCE_NAME_MISMATCH", identity, descriptions)
        exported_columns = {row["id"]: row for row in model["composition"]["columns"]}
        assert set(exported_columns) == set(source_columns)
        assert len(model["composition"]["columns"]) == len(source_columns)
        for identity, column in exported_columns.items():
            original = source_columns[identity]
            assert column["floor_id"] == original["floor_id"]
            assert column["x_mm"] == pytest.approx(original["x_m"]*1000, abs=1e-9)
            assert column["y_mm"] == pytest.approx(original["y_m"]*1000, abs=1e-9)
            assert column["source_status"] == original["status"]
            assert column["source_ref"]["source_id"] == identity
        entries = [e for e in model["source_map"]["entries"] if e["entity_type"] == "structural_column"]
        assert {e["entity_id"] for e in entries} == set(source_columns)
        assert len(entries) == len(source_columns)
        assert not [w for w in model["validation"]["warnings"]
                    if w["code"] == "column_intersection_needs_source_geometry"]
        from app.services.generators.drawing_conventions import APPID_SCAFFOLD
        structural = ezdxf.read(io.StringIO(archive.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8")))
        contours = {}
        for entity in structural.modelspace().query("LWPOLYLINE"):
            if not entity.has_xdata(APPID_SCAFFOLD):
                continue
            tags = [str(t.value) for t in entity.get_xdata(APPID_SCAFFOLD)]
            if "STRUCTURAL_FOOTING_SOURCE" in tags:
                identity = next(t.split("=", 1)[1] for t in tags if t.startswith("footing_id="))
                assert identity not in contours
                contours[identity] = entity
        source_footings = model["composition"]["footings"]["footings"]
        assert set(contours) == {f["id"] for f in source_footings}
        package = json.loads(archive.read(manifest["cad_package_contract"]["proofs"]["package_contract"]))
        rotation = package["coordinate_system"]["building_rotation_deg"]
        angle = math.radians(-rotation)
        for f in source_footings:
            x,y,w,length = (f[k] for k in ("x_mm", "y_mm", "width_mm", "length_mm"))
            model_corners = ((x, y), (x + w, y), (x + w, y + length), (x, y + length))
            expected = tuple((px * math.cos(angle) - py * math.sin(angle),
                              px * math.sin(angle) + py * math.cos(angle)) for px, py in model_corners)
            contour = contours[f["id"]]
            observed = tuple(value for point in contour.get_points("xy") for value in point)
            coordinate_tags = {str(tag.value) for tag in contour.get_xdata(APPID_SCAFFOLD)}
            assert {"coordinate_frame=WCS", f"wcs_rotation_deg={rotation:g}"} <= coordinate_tags
            assert contour.closed
            assert observed == pytest.approx(tuple(value for point in expected for value in point), abs=1e-9), (
                "CAD_FOUNDATION_BOUNDS_DIFFER_FROM_SOURCE", f["id"], observed, expected)
        assert {floor["floor_id"]:floor["floor_plate_source"] for floor in model["composition"]["floors"]} == {
            floor["id"]:floor["floor_plate_source"] for floor in architecture["floors"]}
        assert {"A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf"} <= set(archive.namelist())
    assert path.read_bytes() == raw
