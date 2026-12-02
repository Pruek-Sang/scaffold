"""Explicit UNIT finish sources, real CAD/PDF bytes and independent geometry checks."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import asdict
from io import BytesIO, StringIO
import json
import zipfile

import ezdxf
from pypdf import PdfReader
import pytest
from shapely.geometry import LineString, Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_set_model import build_drawing_set_model
from app.services.generators.cad_package_contract import build_cad_package_contract
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
from tests.generators.test_batch_b_source_dims import _make_input
from tests.helpers.declared_trace_sources import declared_placement_hash, declared_trace_id, real_trace_export


def _source(*, grid: bool = False):
    data = _make_input()
    for floor in data.dxf_composition.floors:
        for room in floor.rooms:
            room["ceiling_finish"] = {
                "schema": "scaffold.ceiling_finish/1",
                "finish_id": str(declared_trace_id("finish-source", room["id"])),
                "room_id": room["id"], "floor_id": str(floor.floor_id),
                "height_above_floor_mm": 2700., "material_ref": "UNIT-GYPSUM-PAINTED",
                "pattern": ({"kind": "rectangular_grid", "module_x_mm": 600., "module_y_mm": 1200.,
                             "origin_mm": [125., 175.], "rotation_deg": 0.} if grid else {"kind": "plain"}),
                "source_status": "explicit_design_input",
                "source_ref": {"source_id": str(data.spec_id), "source_path": "architecture.ceiling_finishes"},
            }
    data.spec_json["architecture"] = {"ceiling_finishes": deepcopy([
        room["ceiling_finish"] for floor in data.dxf_composition.floors for room in floor.rooms])}
    placement_hash = declared_placement_hash(data.dxf_composition)
    for device in data.dxf_composition.devices:
        device.source_ref["source_model_hash"] = placement_hash
    return data


def _tags(entity):
    return dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if isinstance(tag.value, str) and "=" in tag.value)


def test_boq_takes_declared_ceiling_area_less_voids_without_pricing_it():
    import openpyxl

    from app.services.generators.boq_generator import generate_arch_boq

    data = _source()
    floor = data.dxf_composition.floors[0]
    room = floor.rooms[0]
    finish = room["ceiling_finish"]
    room["boundary_vertices"] = [(0., 0.), (4_000., 0.), (4_000., 3_000.), (0., 3_000.)]
    finish["voids_mm"] = [[(500., 500.), (1500., 500.), (1500., 1000.), (500., 1000.)]]
    for other_floor in data.dxf_composition.floors:
        for other_room in other_floor.rooms:
            if other_room is not room:
                other_room.pop("ceiling_finish")
    declared_rows = data.spec_json["architecture"]["ceiling_finishes"]
    declared_rows[:] = [deepcopy(finish)]
    data.boq_items = [{
        "description": "Floor finish", "discipline": "architecture", "section": "floor_finish",
        "quantity": 12., "unit": "m2", "unit_price_thb": 10., "total_price_thb": 120.,
        "source_table": "bim.rooms", "source_id": room["id"],
        "price_snapshot": {"price_source_status": "VERIFIED", "unit_price": 10.},
    }]

    result = asyncio.run(generate_arch_boq(data))
    evidence = result.metadata["architectural_finish_takeoff"]
    measured, = [row for row in evidence["rows"] if row["kind"] == "Ceiling finish"]
    book = openpyxl.load_workbook(BytesIO(result.content), data_only=True)
    visible, = [row for row in book["BOQ-ARCH"].iter_rows(values_only=True) if row[10] == finish["finish_id"]]
    assert visible[2:9] == (floor.floor_number, "UNIT-GYPSUM-PAINTED", 11.5, "m2", None, None, "UNPRICED")
    hidden = [json.loads(row[1]) for row in book["metadata"].iter_rows(values_only=True)
              if row[0] == "architectural_finish_takeoff_row"]
    assert next(row for row in hidden if row["source_id"] == finish["finish_id"]) == json.loads(json.dumps(measured))
    assert measured["spec_id"] == str(data.spec_id)
    assert any("no declared finish" in finding for finding in evidence["findings"])
    assert result.metadata["grand_total_thb"] == 120.

    room["boundary_vertices"] = []
    with_missing_boundary = asyncio.run(generate_arch_boq(data)).metadata["architectural_finish_takeoff"]
    assert not [row for row in with_missing_boundary["rows"] if row["kind"] == "Ceiling finish"]
    assert any("requires a sourced room boundary" in finding for finding in with_missing_boundary["findings"])


def _floor_doc(data):
    with zipfile.ZipFile(BytesIO(real_trace_export(data))) as archive:
        return ezdxf.read(StringIO(archive.read("dxf/floor-1.dxf").decode("utf-8")))


def test_supplied_plain_finish_is_drawn_with_its_real_material_height_and_lineage():
    data = _source()
    before = asdict(data)
    doc = _floor_doc(data)
    rows = [entity for entity in doc.modelspace()
            if entity.has_xdata("SCAFFOLD") and "RCP_FINISH" in [t.value for t in entity.get_xdata("SCAFFOLD")]]
    expected = {room["id"]: room["ceiling_finish"] for room in data.dxf_composition.floors[0].rooms}
    assert { _tags(row)["room_id"] for row in rows } == set(expected), "RCP_FINISH_SOURCE_NOT_RENDERED"
    for row in rows:
        tags = _tags(row)
        finish = expected[tags["room_id"]]
        assert tags["finish_id"] == finish["finish_id"]
        assert float(tags["height_above_floor_mm"]) == 2700.
        text = row.plain_text() if row.dxftype() == "MTEXT" else row.dxf.text
        assert "UNIT-GYPSUM-PAINTED" in text and "2.70" in text
        assert tags["source_id"] == str(data.spec_id)
    assert not any(entity.dxftype() == "LINE" and entity.has_xdata("SCAFFOLD")
                   and "RCP_GRID" in [tag.value for tag in entity.get_xdata("SCAFFOLD")]
                   for entity in doc.modelspace())
    assert asdict(data) == before


def test_primary_rcp_material_rows_are_actual_readable_paper_ink_inside_the_declared_band():
    from ezdxf import bbox

    data = _source()
    with zipfile.ZipFile(BytesIO(real_trace_export(data))) as archive:
        document = ezdxf.read(StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
        contract = json.loads(archive.read("proofs/cad_package_contract.json"))
    electrical = next(row for row in contract["files"] if row["discipline"] == "electrical")
    for floor in data.dxf_composition.floors:
        sheet_id = f"E-1{floor.floor_number:02d}"
        sheet = next(row for row in electrical["sheets"] if row["sheet_id"] == sheet_id)
        layout = document.layout(sheet_id)
        viewport = next(row for row in layout.query("VIEWPORT") if row.dxf.id > 1)
        notes = [row for row in layout if row.has_xdata("SCAFFOLD")
                 and "RCP_FINISH" in [t.value for t in row.get_xdata("SCAFFOLD")]]
        assert {_tags(row)["room_id"] for row in notes} == {room["id"] for room in floor.rooms}
        bottom = viewport.dxf.center.y - viewport.dxf.height / 2
        band = sheet["viewport_policy"]["bottom_annotation_band_height_mm"]
        envelopes = []
        for row in notes:
            assert row.dxf.char_height == 2.5
            assert "UNIT-GYPSUM-PAINTED" in row.plain_text() and "2.70" in row.plain_text()
            bounds = bbox.extents((row,))
            assert bottom-band+1. <= bounds.extmin.y < bounds.extmax.y <= bottom-2.
            envelopes.append((bounds.extmin.y, bounds.extmax.y))
        for index, a in enumerate(envelopes):
            for b in envelopes[index+1:]:
                assert a[1] <= b[0] or b[1] <= a[0]


def test_explicit_grid_has_exact_source_spacing_and_is_clipped_to_its_room():
    data = _source(grid=True)
    doc = _floor_doc(data)
    room = data.dxf_composition.floors[0].rooms[0]
    grids = [entity for entity in doc.modelspace() if entity.dxftype() == "LINE" and entity.has_xdata("SCAFFOLD")
             and "RCP_GRID" in [t.value for t in entity.get_xdata("SCAFFOLD")]
             and _tags(entity).get("room_id") == room["id"]]
    assert grids, "RCP_EXPLICIT_GRID_NOT_DRAWN"
    outline = next(entity for entity in doc.modelspace() if entity.dxftype() == "LWPOLYLINE"
                   and entity.has_xdata("SCAFFOLD") and _tags(entity).get("room_id") == room["id"]
                   and _tags(entity).get("sheet_layout") == "RCP-F1")
    polygon = Polygon(outline.get_points("xy"))
    ox, oy = polygon.bounds[:2]
    xs, ys = set(), set()
    for entity in grids:
        a, b = tuple(entity.dxf.start)[:2], tuple(entity.dxf.end)[:2]
        assert polygon.covers(LineString((a, b)))
        if abs(a[0] - b[0]) < 1e-6:
            xs.add(round(a[0] - ox, 6))
        else:
            assert abs(a[1] - b[1]) < 1e-6
            ys.add(round(a[1] - oy, 6))
    assert sorted(xs) == [125. + 600. * k for k in range(7)]
    assert sorted(ys) == [175. + 1200. * k for k in range(5)]


@pytest.mark.parametrize("field,value", [
    ("height_above_floor_mm", 0.), ("height_above_floor_mm", float("nan")),
    ("height_above_floor_mm", True), ("room_id", "foreign-room"),
    ("floor_id", "foreign-floor"), ("schema", "unknown/9"),
    ("material_ref", ""), ("source_status", "needs_data"),
    ("source_ref", {}), ("pattern", {"kind": "rectangular_grid", "module_x_mm": 0.}),
    ("pattern", {"kind": "guessed"}),
])
def test_invalid_supplied_finish_is_rejected_at_the_drawing_source_boundary(field, value):
    data = _source()
    data.dxf_composition.floors[0].rooms[0]["ceiling_finish"][field] = value
    data.spec_json["architecture"]["ceiling_finishes"][0][field] = deepcopy(value)
    with pytest.raises(ValueError, match="CEILING_FINISH"):
        build_drawing_set_model(data)


def test_finish_roundtrip_preserves_actual_values_and_changes_semantic_hash():
    data = _source()
    replay = GeneratorInput.from_dict(json.loads(json.dumps(asdict(data), default=str)))
    assert asdict(replay) == asdict(data)
    original = build_drawing_set_model(data).model_hash
    changed = deepcopy(data)
    changed.dxf_composition.floors[0].rooms[0]["ceiling_finish"]["height_above_floor_mm"] = 2600.
    changed.spec_json["architecture"]["ceiling_finishes"][0]["height_above_floor_mm"] = 2600.
    assert build_drawing_set_model(changed).model_hash != original


def _pdf_source():
    data = _source()
    rooms, vertices = [], []
    for floor in data.dxf_composition.floors:
        for room in floor.rooms:
            rooms.append({**deepcopy(room), "floor_number": floor.floor_number, "floor_id": str(floor.floor_id)})
            x, y = room["x"], room["y"]
            vertices.extend({"room_id": room["id"], "vertex_order": i, "x_m": a, "y_m": b}
                            for i, (a, b) in enumerate(((x, y), (x+room["width_m"], y),
                                                      (x+room["width_m"], y+room["length_m"]), (x, y+room["length_m"]))))
    data.rooms = rooms
    data.spec_json["room_boundary_vertices"] = vertices
    return data


@pytest.mark.parametrize("field,value", [("material_ref", "CONFLICTING-MATERIAL"),
                                         ("height_above_floor_mm", 2600.), (None, None)])
def test_pdf_rejects_room_finish_override_of_frozen_composition(field, value):
    data = _pdf_source()
    before = deepcopy(data.dxf_composition.floors[0].rooms[0]["ceiling_finish"])
    if field is None:
        data.rooms[0]["ceiling_finish"] = None
    else:
        data.rooms[0]["ceiling_finish"][field] = value
    assert data.dxf_composition.floors[0].rooms[0]["ceiling_finish"] == before
    with pytest.raises(ValueError, match="RCP_ROOM_FINISH_CONFLICT"):
        asyncio.run(LightingRCPGenerator().generate(data))


@pytest.mark.parametrize("inherit", [False, True])
def test_pdf_uses_the_same_per_room_finish_not_the_blanket_missing_source_note(inherit):
    data = _pdf_source()
    if inherit:
        for room in data.rooms:
            room.pop("ceiling_finish")
    result = asyncio.run(LightingRCPGenerator().generate(data))
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(result.content)).pages)
    assert "UNIT-GYPSUM-PAINTED" in text and "2.70" in text, "PDF_CEILING_FINISH_SOURCE_NOT_DRAWN"
    assert "CEILING FINISH / GRID NOT SPECIFIED" not in text
    from tests.unit.test_lighting_rcp_source_parity import _assert_readable_pdf

    _assert_readable_pdf(result.content)


@pytest.mark.parametrize("corruption", ["missing", "changed", "foreign_spec", "duplicate"])
def test_composition_finish_cannot_claim_a_missing_or_different_frozen_spec_source(corruption):
    data = _source()
    rows = data.spec_json["architecture"]["ceiling_finishes"]
    if corruption == "missing":
        data.spec_json.pop("architecture")
    elif corruption == "changed":
        rows[0]["material_ref"] = "DIFFERENT-SNAPSHOT-MATERIAL"
    elif corruption == "duplicate":
        rows.append(deepcopy(rows[0]))
    else:
        for row in rows:
            row["source_ref"]["source_id"] = str(declared_trace_id("foreign", "spec"))
    with pytest.raises(ValueError, match="CEILING_FINISH"):
        build_drawing_set_model(data)


def test_mixed_floor_finish_gap_is_not_removed_for_the_unresolved_floor():
    data = _source()
    for room in data.dxf_composition.floors[1].rooms:
        room.pop("ceiling_finish")
    data.spec_json["architecture"]["ceiling_finishes"] = [
        row for row in data.spec_json["architecture"]["ceiling_finishes"]
        if row["floor_id"] == str(data.dxf_composition.floors[0].floor_id)]
    electrical = next(row for row in build_cad_package_contract(build_drawing_set_model(data)).files
                      if row.discipline == "electrical")
    sheets = {row.sheet_id: row for row in electrical.sheets}
    assert "CEILING_FINISH_SOURCE_GAP" not in sheets["E-101"].gap_codes
    assert "CEILING_FINISH_SOURCE_GAP" in sheets["E-102"].gap_codes
    assert "CEILING_FINISH_SOURCE_GAP" in sheets["E-000"].gap_codes
    assert electrical.final_status == "NEEDS_ENGINEER_INPUT"


@pytest.mark.parametrize("angle", [0., 37., 90., 180.])
def test_grid_transform_and_void_are_source_owned_not_hatch_over_the_void(angle):
    from app.services.generators.ceiling_finish_model import read_ceiling_finish, finish_grid_segments
    from shapely import affinity

    data = _source(grid=True)
    floor = data.dxf_composition.floors[0]
    room = floor.rooms[0]
    row = room["ceiling_finish"]
    row["pattern"]["rotation_deg"] = angle
    row["voids_mm"] = [[[1000., 1000.], [1800., 1000.], [1800., 2000.], [1000., 2000.]]]
    finish = read_ceiling_finish(room, floor.floor_id, spec_id=data.spec_id)
    polygon = Polygon(((0., 0.), (4000., 0.), (4000., 5000.), (0., 5000.)), holes=row["voids_mm"])
    segments = finish_grid_segments(finish, list(polygon.exterior.coords))
    assert len(segments) >= 8
    for start, end in segments:
        line = LineString((start, end))
        assert line.difference(polygon).length < 1e-6
        local = affinity.rotate(line, -angle, origin=(125., 175.))
        a, b = local.coords
        if abs(a[0] - b[0]) < 1e-6:
            assert (a[0]-125.)/600. == pytest.approx(round((a[0]-125.)/600.), abs=1e-8)
        else:
            assert abs(a[1]-b[1]) < 1e-6
            assert (a[1]-175.)/1200. == pytest.approx(round((a[1]-175.)/1200.), abs=1e-8)


def test_export_mapper_binds_only_the_selected_frozen_spec_finish_without_input_mutation():
    from types import SimpleNamespace
    from app.services.exports import _map_dxf_composition

    data = _source()
    rooms = [{**room, "floor_number": floor.floor_number, "floor_id": floor.floor_id,
              "source_spec_id": data.spec_id, "floor_source_spec_id": data.spec_id}
             for floor in data.dxf_composition.floors for room in floor.rooms]
    for room in rooms:
        room.pop("ceiling_finish")
    snapshot = deepcopy(data.spec_json)
    run = SimpleNamespace(id=data.design_run_id, project_id=data.project_id,
                          spec_id=data.spec_id, input_snapshot=snapshot)
    before = deepcopy((rooms, snapshot))
    composition = _map_dxf_composition(run, SimpleNamespace(id=data.project_id), rooms, {}, snapshot)
    actual = [room["ceiling_finish"] for floor in composition.floors for room in floor.rooms]
    assert actual == snapshot["architecture"]["ceiling_finishes"]
    assert (rooms, snapshot) == before


def test_absent_finish_retains_real_gap_instead_of_inventing_a_unit_fixture_material():
    from app.services.generators.cad_quality import verify_dxf_zip_quality

    data = _source()
    baseline = verify_dxf_zip_quality(real_trace_export(data))
    base_check = next(row for row in baseline["checks"] if row["check"] == "drawing_sheet_scorecard_local_contract")
    base_details = {row["layout_name"]: row for row in base_check["failed_sheet_details"]}
    roof_layouts = {f"ELEV-{direction}" for direction in ("SOUTH", "NORTH", "WEST", "EAST")} | {"ROOF-PLAN"}
    assert baseline["local_verdict"] == "FAIL" and set(base_check["failed_sheets"]) == roof_layouts
    for layout, detail in base_details.items():
        assert {row["name"] for row in detail["failed_criteria"]} == {
            "no_unresolved_source_markers", "drainage_system" if layout == "ROOF-PLAN" else "source_openings"}
    data.spec_json.pop("architecture")
    for floor in data.dxf_composition.floors:
        for room in floor.rooms:
            room.pop("ceiling_finish")
    content = real_trace_export(data)
    report = verify_dxf_zip_quality(content)
    assert report["local_verdict"] == "FAIL"
    check = next(row for row in report["checks"] if row["check"] == "drawing_sheet_scorecard_local_contract")
    ceilings = {f"RCP-F{floor.floor_number}" for floor in data.dxf_composition.floors}
    assert set(check["failed_sheets"]) == roof_layouts | ceilings
    assert len(check["failed_sheets"]) == len(roof_layouts) + len(ceilings)
    details = {row["layout_name"]: row for row in check["failed_sheet_details"]}
    for layout in ceilings:
        assert details[layout]["source_status"] == "needs_data"
        assert set(details[layout]["hard_failures"]) == {
            "unresolved_source_status:needs_data", "unresolved_entity_source_status"}
    for layout in roof_layouts:
        for field in ("source_status", "hard_failures"):
            assert details[layout][field] == base_details[layout][field]
        assert {row["name"] for row in details[layout]["failed_criteria"]} == {
            row["name"] for row in base_details[layout]["failed_criteria"]}
    with zipfile.ZipFile(BytesIO(content)) as archive:
        for floor in data.dxf_composition.floors:
            document = ezdxf.read(StringIO(archive.read(f"dxf/floor-{floor.floor_number}.dxf").decode("utf-8")))
            for entity in document.modelspace():
                assert not entity.has_xdata("SCAFFOLD") or not any(t.value == "RCP_FINISH" for t in entity.get_xdata("SCAFFOLD"))
                if entity.dxftype() in {"TEXT", "MTEXT"}:
                    assert "UNIT-GYPSUM-PAINTED" not in entity.plain_text()


def test_device_inventory_without_room_source_cannot_resolve_the_finish_gap():
    from app.services.generators.cad_package_contract import _electrical_contract

    contract = _electrical_contract({"devices": [{"id": "device-1", "device_type": "light",
                                                  "floor_number": 1, "circuit_id": "L1"}]}, (1,))
    assert {gap.code for gap in contract.gaps} == {"CEILING_FINISH_SOURCE_GAP"}
    assert contract.final_status == "NEEDS_ENGINEER_INPUT"


def test_flat_ceiling_cannot_be_above_its_actual_declared_host_walls():
    data = _source()
    data.dxf_composition.floors[0].rooms[0]["ceiling_finish"]["height_above_floor_mm"] = 4000.
    data.spec_json["architecture"]["ceiling_finishes"][0]["height_above_floor_mm"] = 4000.
    with pytest.raises(ValueError, match="CEILING_FINISH.*HEIGHT"):
        build_drawing_set_model(data)


def test_finish_source_path_must_point_to_the_actual_frozen_finish_array():
    data = _source()
    for row in (data.dxf_composition.floors[0].rooms[0]["ceiling_finish"],
                data.spec_json["architecture"]["ceiling_finishes"][0]):
        row["source_ref"]["source_path"] = "unrelated.description"
    with pytest.raises(ValueError, match="CEILING_FINISH.*SOURCE"):
        build_drawing_set_model(data)


@pytest.mark.parametrize("mutation", [None, "material", "height", "missing", "duplicate",
                                      "hidden", "outside_band", "small_text", "wrong_room"])
def test_serialized_finish_schedule_truth_rejects_printed_mutations(mutation):
    from app.services.generators.cad_truth_gate import build_discipline_cad_truth_report

    with zipfile.ZipFile(BytesIO(real_trace_export(_source()))) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
    document = ezdxf.read(StringIO(bundle["E-ELECTRICAL.dxf"].decode("utf-8")))
    layout = document.layout("E-101")
    row = next(entity for entity in layout if entity.has_xdata("SCAFFOLD")
               and "RCP_FINISH" in [t.value for t in entity.get_xdata("SCAFFOLD")])
    if mutation == "material":
        row.text = row.text.replace("UNIT-GYPSUM-PAINTED", "WRONG-MATERIAL")
    elif mutation == "height":
        row.text = row.text.replace("2.70", "2.60")
    elif mutation == "missing":
        layout.delete_entity(row)
    elif mutation == "duplicate":
        layout.add_entity(row.copy())
    elif mutation == "hidden":
        row.dxf.invisible = 1
    elif mutation == "outside_band":
        row.dxf.insert = (10000., 10000., 0.)
    elif mutation == "small_text":
        row.dxf.char_height = .1
    elif mutation == "wrong_room":
        row.set_xdata("SCAFFOLD", [(tag.code, "room_id=unknown" if str(tag.value).startswith("room_id=")
                                   else tag.value) for tag in row.get_xdata("SCAFFOLD")])
    output = StringIO()
    document.write(output)
    bundle["E-ELECTRICAL.dxf"] = output.getvalue().encode("utf-8")
    manifest = json.loads(bundle["manifest.json"])
    report = build_discipline_cad_truth_report(manifest, bundle)
    checks = [check for check in report["checks"]
              if check["check"] == "E-ELECTRICAL.dxf:ceiling_finish_schedule:E-101"]
    assert len(checks) == 1, "MISSING_SERIALIZED_FINISH_SCHEDULE_TRUTH_GATE"
    assert checks[0]["pass"] is (mutation is None), checks[0]
    if mutation is not None:
        assert report["verdict"] == "FAIL"
