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
from tests.helpers.cad_symbols import symbol_parts


pytestmark = [pytest.mark.asyncio, pytest.mark.usefixtures(
    "auto_apply_migrations", "canonical_standard_profile", "async_client",
    "auth_headers_fixture", "project_factory")]


@pytest.mark.parametrize(("side", "choice"), [
    ("left", "บันไดฝั่งซ้าย"), ("right", "บันไดฝั่งขวา"), (None, ""),
])
async def test_stair_side_reaches_frozen_geometry_and_downloaded_model(request, tmp_path, side, choice):
    import pymupdf

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name=f"Phase 3 stair choice {side}")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        "two floor house 3 bedrooms 2 bathrooms land 100 sq.wah width 16 m depth 25 m "
        "facing south south aligns with front budget 3.8 million THB 4 people no parking "
        f"architecture electrical sanitary structural BOQ hip roof 30 degrees\n{choice}"
    ))
    assert brief["mapping"]["program"].get("stair_side") == side
    run, _, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    arch = run["input_snapshot"]["architecture_geometry"]
    (shaft,) = arch["ancillary_geometry"]["stair_shafts"]
    shaft_centroid = float(shaft["x_m"]) + float(shaft["width_m"]) / 2
    house_ids = {str(room["id"]) for room in arch["rooms"] if room["room_type"] != "parking"}
    house_x = [float(point["x_m"]) for point in arch["boundaries"] if str(point["room_id"]) in house_ids]
    house_x.extend((float(shaft["x_m"]), float(shaft["x_m"]) + float(shaft["width_m"])))
    house_centroid = (min(house_x) + max(house_x)) / 2
    if side is not None:
        assert shaft_centroid != pytest.approx(house_centroid)
        assert (shaft_centroid < house_centroid) == (side == "left")

    model = await _generate_export(client, headers, run["id"], "BIM-MODEL")
    bridge = await client.get(f"/api/v1/design-runs/{run['id']}/bim/lapin.ifc", headers=headers)
    assert bridge.status_code == 200 and model["content"] == bridge.content
    assert model["content"].count(b"=IFCSTAIR(") == 1
    assert model["content"].count(b"=IFCSTAIRFLIGHT(") == 2
    cutaway = await _generate_export(client, headers, run["id"], "A-12")
    # The two stair sheets precede three model views and paired Civil V2 sections.
    ancillary = arch["ancillary_geometry"]
    cuts = sorted(str(row["section_id"]).strip() for row in ancillary["section_lines"]) if (
        ancillary.get("structural_grids_v2")
    ) else []
    views = [(identity, f"A-12/{6 + i // 2}") for i, identity in enumerate(cuts)]
    metadata = cutaway["metadata"]
    assert [(view["section_id"], view["sheet"]) for view in metadata["section_views"]] == views
    additional = ["A-12/3", "A-12/4", "A-12/5", *dict.fromkeys(sheet for _, sheet in views)]
    assert metadata["sheet_ids"] == ["A-12/1", "A-12/2", *additional]
    with pymupdf.open(stream=cutaway["content"], filetype="pdf") as pdf:
        assert len(pdf) == metadata["sheet_count"] == len(metadata["sheet_ids"])
        assert len(pdf) - len(additional) == 2
        assert "A-12/1" in pdf[0].get_text()
        assert "A-12/2" in pdf[1].get_text()
        for index, sheet in enumerate(additional, start=2):
            assert sheet in pdf[index].get_text()
    (tmp_path / f"{side}.ifc").write_bytes(model["content"])
    (tmp_path / f"{side}-A12.pdf").write_bytes(cutaway["content"])
    (tmp_path / f"{side}-readback.json").write_text(json.dumps({
        "design_run_id": run["id"], "chosen_side": side,
        "shaft_centre_x_m": shaft_centroid, "house_centre_x_m": house_centroid,
        "ifc_sha256": model["sha256"], "a12_sha256": cutaway["sha256"],
    }), encoding="utf-8")


@pytest.mark.parametrize(("site", "expected_heads"), [("50 sq.wah width 10 m depth 20 m facing north", 2),
                                                    ("60 sq.wah width 12 m depth 20 m facing east", 2)])
async def test_actual_brief_new_run_defaults_wall_heads_and_matches_a2_cad(request, tmp_path, monkeypatch, site, expected_heads):
    import openpyxl

    from app.services.generators.cad_truth_gate import verify_elevation_pdf_against_cad

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4]))
    from src.database.seeds.seed_geometry_type_catalog import seed_geometry_type_catalog
    from src.deploy.cloudbuild.run_live_27_audit import _unpriced_boq_source_ids, check_xlsx_bytes

    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as db:
        await seed_geometry_type_catalog(db)
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="Phase 28I automatic wall heads")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        f"two floor house 3 bedrooms 2 bathrooms land {site} budget 2.5 million THB 4 people "
        "parking 1 car architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, _, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    frozen = run["input_snapshot"]
    heads = frozen["architecture_geometry"]["wall_head_assemblies"]["assemblies"]
    assert len(heads) >= 1 and frozen["unresolved_wall_head_contacts"] == []
    assert len(frozen["preliminary_wall_head_parameter_register"]) == len(heads)
    assert all(head["engineer_review"] == "PENDING" and not head["supports_gravity"] for head in heads)
    contacts = {row["wall_id"]: row["contact_takeoff"] for row in frozen["preliminary_wall_head_parameter_register"]}
    widths = set()
    for head in heads:
        bands = contacts[head["wall_id"]]["constant_width_bands"]
        area = 0.
        for band in bands:
            strip_widths = [hi - lo for lo, hi in band["support_strips_mm"]]
            widths.update(strip_widths)
            area += (band["end_mm"] - band["start_mm"]) * sum(strip_widths)
        assert head["nominal_void_volume_m3"] == pytest.approx(area * 50 / 1e9)
    assert {75., 150.} <= widths
    boq = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    assert check_xlsx_bytes("BOQ-ARCH", boq["content"])[0]
    assert _unpriced_boq_source_ids(
        boq["content"], set(contacts), doc_code="BOQ-ARCH", snapshot=frozen, section="wall_head_joint",
    ) == set()
    rates = [row for row in frozen["preliminary_boq_parameter_register"] if row["section"] == "wall_head_joint"]
    assert len(rates) == expected_heads
    assert all(row["unit_price_thb"] == 596.8 and row["price_status"] == "PROVISIONAL" for row in rates)
    workbook = openpyxl.load_workbook(io.BytesIO(boq["content"]), read_only=True, data_only=True)
    try:
        measurements = {row[10]: row[4] for row in workbook["BOQ-ARCH"].values
                        if row[1] == "Wall head · length beneath slab" and row[5] == "m"
                        and row[8] == "PROVISIONAL"}
        assert measurements == {wall_id: contact["covered_length_m"] for wall_id, contact in contacts.items()}
    finally:
        workbook.close()
    cad = await _generate_export(client, headers, run["id"], "FLR-PLAN-DXF")
    a2 = await _generate_export(client, headers, run["id"], "A2")
    check = verify_elevation_pdf_against_cad(a2["content"], cad["content"])
    (tmp_path / "wall-head-a2.pdf").write_bytes(a2["content"])
    (tmp_path / "wall-head-cad.zip").write_bytes(cad["content"])
    (tmp_path / "wall-head-boq.xlsx").write_bytes(boq["content"])
    (tmp_path / "wall-head-source-proof.json").write_text(json.dumps({
        "design_run_id": run["id"], "spec_id": brief["spec_id"], "assemblies": heads,
        "a2_sha256": a2["sha256"], "cad_sha256": cad["sha256"], "boq_sha256": boq["sha256"],
        "contacts": contacts, "rates": rates, "proof": check,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    assert check["verdict"] == "PASS", check["errors"]


@pytest.mark.parametrize(("site", "ceiling_case"), [
    ("50 sq.wah width 10 m depth 20 m facing north", "automatic"),
    ("60 sq.wah width 12 m depth 20 m facing east", "automatic"),
    ("50 sq.wah width 10 m depth 20 m facing north", "explicit"),
    ("60 sq.wah width 12 m depth 20 m facing east", "wrong_unit"),
])
async def test_actual_new_run_prices_masonry_and_selected_ceiling(request, tmp_path, monkeypatch, site, ceiling_case):
    from decimal import Decimal, ROUND_HALF_UP

    import openpyxl
    from sqlalchemy import select

    from app.models.bim_core import ProjectSpec, Room
    from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem
    from app.services.calculators.quantity_evidence import verify_quantity_evidence_manifest

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4]))
    from src.database.seeds.seed_geometry_type_catalog import PRELIMINARY_PRICE_BOOK, seed_geometry_type_catalog

    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="Phase 28I priced architecture")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        f"two floor house 3 bedrooms 2 bathrooms land {site} budget 2.5 million THB 4 people "
        "parking 1 car architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    project_id, spec_id = uuid.UUID(project["id"]), uuid.UUID(brief["spec_id"])
    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as db:
        await seed_geometry_type_catalog(db)
        room = (await db.scalars(select(Room).where(Room.project_id == project_id, Room.name == "Living Room"))).one()
        spec = await db.get(ProjectSpec, spec_id)
        assert spec is not None
        finish_id = str(uuid.uuid4())
        finish = {"schema": "scaffold.ceiling_finish/1", "finish_id": finish_id,
            "room_id": str(room.id), "floor_id": str(room.floor_id), "height_above_floor_mm": 2450,
            "material_ref": "CLG-KNAUF-CONCEALED-STD-9", "source_status": "explicit_design_input",
            "source_ref": {"source_id": str(spec_id), "source_path": "architecture.ceiling_finishes[0]"},
            "pattern": {"kind": "plain"}}
        if ceiling_case != "automatic":
            spec.spec_json = {**spec.spec_json,
                "architecture": {**spec.spec_json.get("architecture", {}), "ceiling_finishes": [finish]}}
        rate = None
        if ceiling_case == "wrong_unit":
            rate = (await db.scalars(select(PriceBookItem)
                .join(CatalogEntry, CatalogEntry.id == PriceBookItem.catalog_entry_id)
                .join(PriceBook, PriceBook.id == PriceBookItem.price_book_id)
                .where(CatalogEntry.code == finish["material_ref"], PriceBook.version == PRELIMINARY_PRICE_BOOK["version"])
            )).one()
            saved_meta = dict(rate.source_meta or {})
            rate.source_meta = {**saved_meta, "unit": "m3"}
        await db.commit()

    try:
        run, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    finally:
        if rate is not None:
            async with factory() as db:
                rate_to_restore = await db.get(PriceBookItem, rate.id)
                assert rate_to_restore is not None
                rate_to_restore.source_meta = saved_meta
                await db.commit()
    register = run["input_snapshot"]["preliminary_boq_parameter_register"]
    masonry = [row for row in register if row["section"] == "masonry"]
    assert all(row["catalog_code"] == "wall_brick_150_nonbearing" for row in masonry)
    if ceiling_case == "automatic":
        defaults = run["input_snapshot"]["preliminary_ceiling_parameter_register"]
        assert len(defaults) == 13 and all(row["overhead_sources"] for row in defaults)
        assert sum("stair_passage_clearance_sources" in row for row in defaults) == 2
        parking, = [row for row in register if row["section"] == "ceiling_finish"
                    and row["catalog_code"] == "CLG-FIBRECEMENT-VENTED-4"]
        assert parking["unit_price_thb"] == 344 and parking["price_status"] == "PROVISIONAL"
        selected, = [row for row in defaults if row["room_id"] == finish["room_id"]]
        finish_id = selected["finish_id"]
        import pymupdf

        rcp = await _generate_export(client, headers, run["id"], "E3")
        with pymupdf.open(stream=rcp["content"], filetype="pdf") as pdf:
            material_register = pdf[-1].get_text()
            plans = "\n".join(pdf[index].get_text() for index in range(len(pdf) - 1))
        assert "CEILING MATERIAL REGISTER" in material_register
        for material, tag in rcp["metadata"]["ceiling_finish_tags"].items():
            assert material in material_register and tag in plans
        assert set(rcp["metadata"]["ceiling_finish_ids"]) == {row["finish_id"] for row in defaults}
        (tmp_path / "ceiling-E3.pdf").write_bytes(rcp["content"])
    ceiling, = [row for row in register if row["source_ids"] == [finish_id]]
    assert len(masonry) == 2
    assert all(row["price_status"] == "PROVISIONAL" and row["unit_price_thb"] == 848 for row in masonry)
    if ceiling_case == "wrong_unit":
        assert ceiling["price_status"] == "UNPRICED" and "CATALOG_UNIT_MISMATCH" in ceiling["finding"]
        boq = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
        workbook = openpyxl.load_workbook(io.BytesIO(boq["content"]), data_only=True)
        assert any(row[8] == "UNPRICED" and row[10] == finish_id for row in workbook["BOQ-ARCH"].values)
        workbook.close()
        return
    assert ceiling["unit_price_thb"] == 341.11
    manifest = calculations["boq"]["quantity_evidence_manifest"]
    assert verify_quantity_evidence_manifest(manifest) == []
    forged = deepcopy(manifest)
    next(row for row in forged["items"] if row["quantity_evidence_id"] == ceiling["quantity_evidence_id"])["quantity_source_ids"] = [str(uuid.uuid4())]
    assert any("architecture lineage" in error for error in verify_quantity_evidence_manifest(forged))
    forged_quantity = deepcopy(manifest)
    next(row for row in forged_quantity["entries"] if row["evidence_id"] == ceiling["quantity_evidence_id"])["outputs"]["quantity"] += .002
    assert any("quantity does not reconcile" in error for error in verify_quantity_evidence_manifest(forged_quantity))

    price_id = uuid.UUID(ceiling["price_snapshot"]["price_book_item_id"])
    async with factory() as db:
        rate = await db.get(PriceBookItem, price_id)
        assert rate is not None
        original_rate = rate.unit_price
        rate.unit_price = original_rate + Decimal("1.00")
        await db.commit()
    try:
        boq = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    finally:
        async with factory() as db:
            rate = await db.get(PriceBookItem, price_id)
            assert rate is not None
            rate.unit_price = original_rate
            await db.commit()
    workbook = openpyxl.load_workbook(io.BytesIO(boq["content"]), data_only=True)
    truth = json.loads(next(row[1] for row in workbook["metadata"].values if row[0] == "boq_truth_payload_json"))
    priced = {row["quantity_evidence_id"]: row for row in truth if "quantity_source_ids" in row}
    for row in [*masonry, ceiling]:
        rendered = priced[row["quantity_evidence_id"]]
        assert rendered["quantity_source_ids"] == row["source_ids"]
        assert rendered["unit_price_thb"] == row["unit_price_thb"]
        amount = (Decimal(str(row["quantity"])) * Decimal(str(row["unit_price_thb"]))).quantize(Decimal(".01"), ROUND_HALF_UP)
        assert rendered["total_price_thb"] == float(amount)
        assert any(line[4:8] == (row["quantity"], "m2", row["unit_price_thb"], float(amount))
                   for line in workbook["BOQ-ARCH"].values)
    workbook.close()
    (tmp_path / "priced-BOQ-ARCH.xlsx").write_bytes(boq["content"])
    (tmp_path / "preliminary-price-proof.json").write_text(json.dumps({
        "run": run["id"], "hash": boq["sha256"], "register": register, "priced_rows": list(priced.values()),
    }, ensure_ascii=False, indent=2), encoding="utf-8")


@pytest.mark.parametrize("site", [
    "50 sq.wah width 10 m depth 20 m facing north",
    "60 sq.wah width 12 m depth 20 m facing east",
])
async def test_actual_new_run_drafts_grade_beams_and_prices_clear_concrete(request, tmp_path, monkeypatch, site):
    import re
    from decimal import Decimal, ROUND_HALF_UP

    import openpyxl
    import pymupdf

    from app.services.calculators.grade_beam_source import propose_grade_beams, read_grade_beam_design

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[4]))
    from src.database.seeds.seed_geometry_type_catalog import seed_geometry_type_catalog
    from src.deploy.cloudbuild.run_live_27_audit import _unpriced_boq_source_ids

    factory = async_sessionmaker(request.getfixturevalue("test_engine"), expire_on_commit=False)
    async with factory() as db:
        await seed_geometry_type_catalog(db)
    client = request.getfixturevalue("async_client")
    headers = request.getfixturevalue("auth_headers_fixture")
    project = await request.getfixturevalue("project_factory")(name="Phase 28I automatic grade beams")
    brief = await _create_brief_spec(client, headers, project["id"], content=(
        f"two floor house 3 bedrooms 2 bathrooms land {site} budget 2.5 million THB 4 people "
        "parking 1 car architecture electrical sanitary structural BOQ gable roof solar-ready"
    ))
    run, calculations, _ = await _run_design(client, headers, project["id"], brief["spec_id"])
    snapshot = run["input_snapshot"]
    geometry = snapshot["architecture_geometry"]
    profile = calculations["civil"]["calculation_profile"]
    design = read_grade_beam_design(geometry, profile)
    assert design and not design["findings"]
    beams = design["beams"]
    assert len(beams) == 4
    assert len({identity for beam in beams for identity in beam["properties"]["support_footing_ids"]}) == 4
    ancillary = geometry["ancillary_geometry"]
    supports = {row["id"]: row for row in ancillary["columns"]}
    footings = {row["id"]: row for row in ancillary["footings"]}
    clear_spans = []
    for beam in beams:
        properties = beam["properties"]
        basis = properties["concrete_quantity"]
        start, end = [supports[identity] for identity in properties["support_column_ids"]]
        footing_columns = [footings[identity]["column_id"] for identity in properties["support_footing_ids"]]
        assert [start["id"], end["id"]] == footing_columns
        axis = properties["axis"]
        normal, section = {"x_m": ("y_m", "section_width_m"), "y_m": ("x_m", "section_depth_m")}[axis]
        assert start[normal] == end[normal] == beam[f"start_{normal}"] == beam[f"end_{normal}"]
        near_face = start[axis] + start[section] / 2
        far_face = end[axis] - end[section] / 2
        assert beam[f"start_{axis}"] == pytest.approx(near_face, abs=1e-6)
        assert beam[f"end_{axis}"] == pytest.approx(far_face, abs=1e-6)
        assert basis["axis_length_m"] == pytest.approx(end[axis] - start[axis], abs=1e-6)
        assert basis["clear_length_m"] == pytest.approx(far_face - near_face, abs=1e-6)
        clear_spans.append(far_face - near_face)
        assert basis["net_volume_m3"] == pytest.approx(basis["clear_length_m"] * beam["width_m"] * beam["depth_m"])
        assert beam["properties"]["review_status"] == "ENGINEER REVIEW REQUIRED"
    assert sorted(beam["properties"]["axis"] for beam in beams) == ["x_m", "x_m", "y_m", "y_m"]
    first_floor_id = min(geometry["floors"], key=lambda floor: floor["floor_number"])["id"]
    ground_walls = {wall["id"]: wall for wall in geometry["walls"] if wall["floor_id"] == first_floor_id}
    grade_wall_ids = {wall_id for beam in beams for wall_id in beam["properties"]["wall_ids"]}
    assert grade_wall_ids and grade_wall_ids <= ground_walls.keys()
    duplicate_geometry = deepcopy(geometry)
    duplicate_geometry["walls"].append({**ground_walls[min(grade_wall_ids)], "id": "duplicate-geometry"})
    duplicate_design = propose_grade_beams(duplicate_geometry, profile)
    assert [beam["properties"]["section_screen"] for beam in duplicate_design["beams"]] == [
        beam["properties"]["section_screen"] for beam in beams
    ]
    bearing = snapshot["preliminary_grade_beam_bearing_parameter_register"]
    assert bearing == geometry["grade_beam_bearing_screen"] == calculations["civil"]["grade_beam_bearing_screen"]
    assert set(footings) == {row["footing_id"] for row in bearing["rows"]}
    for row in bearing["rows"]:
        footing = footings[row["footing_id"]]
        reaction = sum(
            beam["properties"]["section_screen"]["service_load_kn_m"]
            * beam["properties"]["concrete_quantity"]["clear_length_m"] / 2
            for beam in beams if footing["id"] in beam["properties"]["support_footing_ids"]
        )
        area = footing["width_m"] * footing["length_m"]
        pressure = ((bearing["building_dead_kn"] + bearing["building_live_kn"]) / 4 + reaction) / area
        pressure += footing["depth_m"] * profile["reinforced_concrete_unit_weight_kn_m3"]
        assert row["average_service_pressure_kpa"] == pytest.approx(pressure, abs=.0005)
        assert bearing["assumed_allowable_bearing_kpa"] == 80
        assert pressure <= 80 and row["exceeds_assumed_bearing"] is False
    changed_geometry = deepcopy(geometry)
    changed_geometry["ancillary_geometry"]["grade_beams"][0]["width_m"] += .05
    with pytest.raises(ValueError, match="GRADE_BEAM_SOURCE"):
        read_grade_beam_design(changed_geometry, profile)

    boq = await _generate_export(client, headers, run["id"], "BOQ-CONC")
    c4 = await _generate_export(client, headers, run["id"], "C4")
    report = await _generate_export(client, headers, run["id"], "STR-CALC")
    with pymupdf.open(stream=report["content"], filetype="pdf") as pdf:
        text = "\n".join(page.get_text() for page in pdf)
    assert "Service bearing with preliminary grade beams" in text
    for row in bearing["rows"]:
        tag = footings[row["footing_id"]]["footing_type_code"]
        assert tag in text and f"{row['average_service_pressure_kpa']:.3f}" in text
        assert row["footing_id"][:8] not in text
    assert ("EXCEEDS ASSUMPTION" in text) is any(row["exceeds_assumed_bearing"] for row in bearing["rows"])
    has_civil_v2 = "beams_v2" in geometry.get("ancillary_geometry", {})
    if not has_civil_v2:
        assert c4["metadata"]["grade_beam_design"] == beams
        with pymupdf.open(stream=c4["content"], filetype="pdf") as pdf:
            page = pdf[0]
            printed = page.get_text()
            scale = int(re.search(r"SCALE\s+1:(\d+)", printed, re.I)[1])
            points_per_m = 1000 * 72 / 25.4 / scale
            strokes = [item[1:] for drawing in page.get_drawings() if drawing["color"] == pytest.approx((.3, .3, .5), abs=1e-5)
                       for item in drawing["items"] if item[0] == "l"]
            assert len(strokes) == 8
            for (a, b), (c, d) in zip(strokes[::2], strokes[1::2], strict=True):
                assert (a.distance_to(c) / points_per_m, b.distance_to(d) / points_per_m) == pytest.approx((.2, .2), abs=.001)
            plotted_spans = sorted(pair[0].distance_to(pair[1]) / points_per_m for pair in strokes)
            assert plotted_spans == pytest.approx(sorted(span for clear in clear_spans for span in (clear, clear)), abs=.001)
            assert all(f"GB{i}" in printed for i in range(1, 5)) and "GB top -0.150 m" in printed
    else:
        assert c4["metadata"]["source_data_contract"]["required_sources"]["grade_beams"] >= len(beams)
        assert boq["metadata"].get("civil_v2_takeoff") is not None
        return
    with io.BytesIO(boq["content"]) as stream:
        workbook = openpyxl.load_workbook(stream, data_only=True)
        truth_cell = next(row[1] for row in workbook["metadata"].iter_rows() if row[0].value == "boq_truth_payload_json")
        truth = json.loads(truth_cell.value)
        priced = {row["quantity_source_ids"][0]: row for row in truth if row["section"] == "grade_beam_concrete"}
        formwork = {row["quantity_source_ids"][0]: row for row in truth if row["section"] == "grade_beam_formwork"}
        assert set(priced) == {beam["id"] for beam in beams}
        assert set(formwork) == set(priced)
        from shapely.geometry import LineString, Polygon, box
        from shapely import union_all

        ground = min(geometry["floors"], key=lambda floor: floor["level_z_m"])
        slab = union_all([Polygon(region["exterior_m"], region["holes_m"])
                          for region in ground["floor_plate_source"]["regions"]])
        support_register = {entry["source_ids"][0]: entry for entry in snapshot["preliminary_boq_parameter_register"]
                            if entry["section"] in {"footing_concrete", "column_concrete"}}
        expected_supports = {}
        for pad in footings.values():
            x, y = pad["x_m"], pad["y_m"]
            pad_area = box(x, y, x + pad["width_m"], y + pad["length_m"])
            net = pad_area.area * pad["depth_m"] - pad_area.intersection(slab).area * ground["slab_thickness_m"]
            for beam in beams:
                axis = LineString([(beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"])])
                overlap_area = pad_area.intersection(axis.buffer(beam["width_m"] / 2, cap_style=2)).area
                net -= overlap_area * min(beam["depth_m"], pad["depth_m"] - ground["slab_thickness_m"])
            expected_supports[pad["id"]] = round(net, 3)
            assert support_register[pad["id"]]["solid_takeoff"]["deduction_m3"] > 0
        for col in geometry["ancillary_geometry"]["columns"]:
            expected_supports[col["id"]] = round(col["section_width_m"] * col["section_depth_m"] * col["height_m"], 3)
        support_lines = {item["quantity_source_ids"][0]: item for item in truth
                         if item["section"] in {"footing_concrete", "column_concrete"}}
        assert set(support_lines) == set(expected_supports) == set(support_register)
        reconciled = {line[8]: line for line in workbook["BOQ-CONC"].values
                      if line[1] in {"footing_concrete", "column_concrete"}}
        assert set(reconciled) == set(expected_supports)
        for identity, net in expected_supports.items():
            item = support_lines[identity]
            assert (item["quantity"], item["unit"], item["unit_price_thb"]) == (net, "m3", 3029)
            assert item["total_price_thb"] == float((Decimal(str(net)) * 3029).quantize(Decimal(".01"), ROUND_HALF_UP))
            solid = support_register[identity]["solid_takeoff"]
            assert reconciled[identity][2:8] == (solid["bottom_z_m"], solid["top_z_m"], solid["gross_m3"],
                                                solid["deduction_m3"], net, "PROVISIONAL")
        from app.services.calculators.quantity_evidence import verify_quantity_evidence_manifest

        forged = deepcopy(calculations["boq"]["quantity_evidence_manifest"])
        moved = forged["preliminary_grade_beam_source"]["architecture_geometry"]["ancillary_geometry"]["footings"][0]
        moved["x_m"] += 20
        assert any(f"boq.footing_concrete.{moved['id']} quantity does not reconcile" in error
                   for error in verify_quantity_evidence_manifest(forged))
        for section in ("column_concrete", "footing_concrete"):
            ids = {identity for identity, item in support_lines.items() if item["section"] == section}
            assert not _unpriced_boq_source_ids(boq["content"], ids, doc_code="BOQ-CONC", snapshot=snapshot, section=section)
        pad_gross = next(row[4] for row in workbook["BOQ-CONC"].iter_rows() if row[1].value == "footing_concrete")
        original_gross = pad_gross.value
        pad_gross.value += .01
        with io.BytesIO() as broken:
            workbook.save(broken)
            with pytest.raises(ValueError, match="support volume reconciliation"):
                _unpriced_boq_source_ids(
                    broken.getvalue(), set(footings), doc_code="BOQ-CONC", snapshot=snapshot, section="footing_concrete",
                )
        pad_gross.value = original_gross
        for beam in beams:
            row = priced[beam["id"]]
            assert row["unit"] == "m3" and row["unit_price_thb"] == 3029 and row["price_source_status"] == "PROVISIONAL"
            assert row["quantity"] == round(beam["properties"]["concrete_quantity"]["net_volume_m3"], 3)
            amount = (Decimal(str(row["quantity"])) * Decimal(3029)).quantize(Decimal(".01"), ROUND_HALF_UP)
            assert row["total_price_thb"] == float(amount)
            form = formwork[beam["id"]]
            span = beam["properties"]["concrete_quantity"]["clear_length_m"]
            contact = round(span * (beam["width_m"] + 2 * beam["depth_m"]), 3)
            assert (form["quantity"], form["unit"], form["unit_price_thb"], form["price_source_status"]) == (
                contact, "m2", 529, "PROVISIONAL",
            )
            assert form["total_price_thb"] == float((Decimal(str(contact)) * Decimal(529)).quantize(Decimal(".01"), ROUND_HALF_UP))
            assert any(line[4:8] == (contact, "m2", 529, form["total_price_thb"])
                       for line in workbook["BOQ-CONC"].values)
            price, = [entry for entry in snapshot["preliminary_boq_parameter_register"]
                      if entry["quantity_evidence_id"] == form["quantity_evidence_id"]]
            source = price["price_snapshot"]["source_meta"]
            assert source["material_thb"] == 385 and source["labor_thb"] == 144
            assert source["source_url"].endswith("#page=4")
        expected_ids = set(priced)
        for section in ("grade_beam_concrete", "grade_beam_formwork"):
            assert not _unpriced_boq_source_ids(
                boq["content"], expected_ids, doc_code="BOQ-CONC", snapshot=snapshot, section=section,
            )
        missing = formwork[beams[0]["id"]]
        truth_cell.value = json.dumps([row for row in truth if row != missing], ensure_ascii=False)
        with io.BytesIO() as broken:
            workbook.save(broken)
            assert _unpriced_boq_source_ids(
                broken.getvalue(), expected_ids, doc_code="BOQ-CONC", snapshot=snapshot, section="grade_beam_formwork",
            ) == {beams[0]["id"]}
        workbook.close()
    (tmp_path / "grade-beam-C4.pdf").write_bytes(c4["content"])
    (tmp_path / "grade-beam-STR-CALC.pdf").write_bytes(report["content"])
    (tmp_path / "grade-beam-BOQ-CONC.xlsx").write_bytes(boq["content"])
    (tmp_path / "grade-beam-proof.json").write_text(json.dumps({
        "run_id": run["id"], "c4_sha256": c4["sha256"], "boq_sha256": boq["sha256"],
        "grade_beams": beams, "bearing_screen": bearing, "priced": priced, "formwork": formwork,
        "plotted_spans_m": plotted_spans, "supports": support_lines,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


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
    takeoff = concrete["metadata"].get("concrete_geometry_takeoff")
    if takeoff is not None:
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
    else:
        v2_takeoff = concrete["metadata"]["civil_v2_takeoff"]
        assert v2_takeoff and concrete["metadata"]["boq_truth_status"] == (
            "PASS" if concrete["metadata"]["priced_item_count"] else "PRICE_PENDING")
        takeoff = v2_takeoff

    if concrete["metadata"].get("concrete_geometry_takeoff") is not None:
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
    else:
        assert c4["metadata"]["source_data_contract"]["required_sources"]["grade_beams"] >= 1
        component = concrete["metadata"]["civil_v2_takeoff"]
        plot_width_m = float(width)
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
        ("OWNER-SUMMARY", ("2,500,000.00 THB", "ขนาดที่ดิน · Lot Area 60 sq.w. (240.00 m²) · 60 ตร.ว.", "East")),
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
    ceiling_sources = snapshot["architecture"]["ceiling_finishes"]
    ceilings = {row["source_id"]: row for row in takeoff["rows"] if row["kind"] == "Ceiling finish"}
    assert len(ceiling_sources) == len(ceilings) == 13
    assert set(ceilings) == {finish["finish_id"] for finish in ceiling_sources}
    assert all(finish["source_status"] == "derived_preliminary" for finish in ceiling_sources)
    assert not any("no declared finish" in finding for finding in takeoff["findings"])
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
    price_register = snapshot["preliminary_boq_parameter_register"]
    ceiling_rows = [entry for entry in price_register if entry["section"] == "ceiling_finish"]
    assert len(ceiling_rows) == len(ceilings)
    assert all(len(entry["source_ids"]) == 1 for entry in ceiling_rows)
    ceiling_prices = {entry["source_ids"][0]: entry for entry in ceiling_rows}
    assert set(ceiling_prices) == set(ceilings)
    for finish_id, finish in ceilings.items():
        price = ceiling_prices[finish_id]
        assert (price["catalog_code"], price["quantity"], price["unit"], price["price_status"]) == (
            finish["material_ref"], round(finish["area_m2"], 3), "m2", "PROVISIONAL",
        )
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
        legacy_slabs = [row for row in boq["items"] if row.get("price_snapshot", {}).get(
            "quantity_evidence_id") == "boq.concrete.floor_slab"]
        if legacy_slabs:
            slab, = legacy_slabs
            assert slab["unit"] == "m3"
            assert slab["quantity"] == pytest.approx(round(net_volume, 3), abs=1e-9)
        else:
            manifest_v2 = calculations["boq"]["quantity_evidence_manifest"].get("civil_v2_takeoff_source")
            assert manifest_v2 is not None and net_volume > 0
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
    concrete_metadata = concrete_payload["metadata"].get("concrete_geometry_takeoff")
    if concrete_metadata is not None:
        concrete_rows = {
            row["source_id"]: row for row in concrete_metadata["rows"] if row["source_table"] == "bim.footings"
        }
        assert set(concrete_rows) == {row["id"] for row in footing_source}
        assert sum(row["quantity_m3"] for row in concrete_rows.values()) == pytest.approx(volume, abs=0.000004)
        displayed = {row[1]: row for row in workbook["BOQ-CONC"].iter_rows(values_only=True) if row[10] == "bim.footings"}
        priced_footings = {entry["source_ids"][0] for entry in snapshot.get("preliminary_boq_parameter_register", [])
                           if entry.get("section") == "footing_concrete" and entry["price_status"] in {"PROVISIONAL", "VERIFIED"}}
        for row in concrete_rows.values():
            cells = displayed[row["description"]]
            assert cells[8] == ("NET PRICED ABOVE" if row["source_id"] in priced_footings else "UNPRICED")
            assert (cells[4], cells[5], cells[6], cells[7]) == (row["quantity_m3"], "m3", None, None)
        assert concrete_metadata["source_manifest_hash"] == civil["calculation_evidence_manifest"]["manifest_hash"]
    else:
        v2_meta = concrete_payload["metadata"]["civil_v2_takeoff"]
        assert v2_meta["source_manifest_hash"] == calculations["boq"]["quantity_evidence_manifest"]["manifest_hash"]
        assert concrete_payload["metadata"]["boq_truth_status"] == (
            "PASS" if concrete_payload["metadata"]["priced_item_count"] else "PRICE_PENDING")

    arch_export = await _generate_export(client, headers, run["id"], "BOQ-ARCH")
    (tmp_path / "actual-new-floor-architecture.xlsx").write_bytes(arch_export["content"])
    from tests.helpers.boq_workbook_readback import read_boq_workbook

    arch_price = read_boq_workbook(arch_export["content"], "BOQ-ARCH", mapped.boq_items, {
        "project_id": project["id"], "spec_id": brief["spec_id"], "design_run_id": run["id"],
    }, expect_house_review=True, current_source=mapped)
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
        price_row, = [entry for entry in snapshot["preliminary_boq_parameter_register"]
                      if entry["section"] == "masonry" and entry["catalog_code"] == "wall_brick_150_nonbearing"
                      and set(entry["source_ids"]) == set(volume["wall_ids"])]
        assert (price_row["quantity"], price_row["unit"], price_row["price_status"]) == (
            round(volume["net_volume_m3"] / .15, 3), "m2", "PROVISIONAL",
        )
        assert row[3:10] == (volume["gross_volume_m3"], volume["net_volume_m3"], "m3", None, None,
                            "PRICED ABOVE", volume["opening_volume_m3"])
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
        for entity in symbol_parts(structural.modelspace()):
            if entity.dxftype() != "LWPOLYLINE" or not entity.has_xdata(APPID_SCAFFOLD):
                continue
            tags = [str(t.value) for t in entity.get_xdata(APPID_SCAFFOLD)]
            if "STRUCTURAL_FOOTING_SOURCE" in tags:
                identity = next(t.split("=", 1)[1] for t in tags if t.startswith("footing_id="))
                assert identity not in contours
                contours[identity] = entity
        structural_v2 = model["composition"].get("structural_v2") or {}
        if structural_v2 and structural_v2.get("footings"):
            source_footings = structural_v2["footings"]
            v2_wcs_direct = True
        else:
            source_footings = model["composition"]["footings"]["footings"]
            v2_wcs_direct = False
        assert set(contours) == {f["id"] for f in source_footings}
        package = json.loads(archive.read(manifest["cad_package_contract"]["proofs"]["package_contract"]))
        rotation = package["coordinate_system"]["building_rotation_deg"]
        angle = math.radians(-rotation)
        for f in source_footings:
            x,y,w,length = (f[k] for k in ("x_mm", "y_mm", "width_mm", "length_mm"))
            model_corners = ((x, y), (x + w, y), (x + w, y + length), (x, y + length))
            expected = (
                model_corners
                if v2_wcs_direct
                else tuple((px * math.cos(angle) - py * math.sin(angle),
                            px * math.sin(angle) + py * math.cos(angle)) for px, py in model_corners)
            )
            contour = contours[f["id"]]
            observed = tuple(value for point in contour.get_points("xy") for value in point)
            coordinate_tags = {str(tag.value) for tag in contour.get_xdata(APPID_SCAFFOLD)}
            if v2_wcs_direct:
                assert {"coordinate_frame=WCS", "civil_source=V2"} <= coordinate_tags
            else:
                assert {"coordinate_frame=WCS", f"wcs_rotation_deg={rotation:g}"} <= coordinate_tags
            assert contour.closed
            assert observed == pytest.approx(tuple(value for point in expected for value in point), abs=1e-9), (
                "CAD_FOUNDATION_BOUNDS_DIFFER_FROM_SOURCE", f["id"], observed, expected)
        assert {floor["floor_id"]:floor["floor_plate_source"] for floor in model["composition"]["floors"]} == {
            floor["id"]:floor["floor_plate_source"] for floor in architecture["floors"]}
        assert {"A-ARCH.dxf", "E-ELECTRICAL.dxf", "P-SANITARY.dxf"} <= set(archive.namelist())
    assert path.read_bytes() == raw
