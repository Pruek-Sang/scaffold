"""Real recorded column identity must survive the existing export adapter."""
from copy import deepcopy
from hashlib import sha256
import math
import json
from pathlib import Path
import uuid

import pytest
import ezdxf

from app.services.architecture_snapshot import load_architecture_geometry_snapshot
from app.services.exports import _geometry_payload_from_loaded_rows
from app.services.generators.base import DXFCompositionInput
from app.services.generators.cad_package_contract import _structural_contract
from app.services.generators.discipline_dxf_package import _draw_structural_preliminary
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.drawing_set_model import (
    _canonical_composition_payload, _build_source_map, _validate_site_roof_and_footings,
    drawing_set_semantic_hash,
)
from tests.helpers.cad_symbols import symbol_parts


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_floor_plate_actual_new_run_20261106.json"


def test_actual_frozen_column_identity_and_dimensions_survive_plain_geometry_export():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "7a676f078ed115277affd6f4994dda1d80f5139e174bae2a2e654915ef044d43"
    spec = json.loads(raw)
    before = deepcopy(spec)
    source = spec["architecture_geometry"]
    restored = load_architecture_geometry_snapshot(spec, **{
        key: uuid.UUID(source[key]) for key in ("project_id", "spec_id", "design_run_id")})
    assert restored is not None
    payload = _geometry_payload_from_loaded_rows([], spec, restored.ancillary_geometry)
    expected = {row["id"]: row for row in source["ancillary_geometry"]["columns"]}
    assert len(expected) == len(payload["columns"]) == 4
    assert {row.get("id") for row in payload["columns"]} == set(expected), "COLUMN_ID_DROPPED_BY_EXPORT"
    for column in payload["columns"]:
        original = expected[column["id"]]
        for key in ("id", "floor_id", "column_label", "x_m", "y_m",
                    "section_width_m", "section_depth_m", "height_m"):
            assert column[key] == original[key], (original["id"], key)
        assert column["source_status"] == original["status"]
        assert column["source_ref"]["source_id"] == original["id"]
        assert column["source_ref"]["source_spec_id"] == source["spec_id"]
    assert spec == before and FIXTURE.read_bytes() == raw


def actual_composition():
    raw = FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "7a676f078ed115277affd6f4994dda1d80f5139e174bae2a2e654915ef044d43"
    source = json.loads(raw)["architecture_geometry"]
    payload = {
        "building_id": source["project_id"], "profile": "simple_house", "floor_count": len(source["floors"]),
        "source_status": "preliminary", "stair_shaft": None, "riser_zones": [],
        "floors": [{"floor_id": f["id"], "floor_number": f["floor_number"],
                    "level_z_mm": f["level_z_m"]*1000, "footprint": []} for f in source["floors"]],
        "columns": [{"id": c["id"], "floor_id": c["floor_id"], "column_label": c["column_label"],
                     "x_mm": c["x_m"]*1000, "y_mm": c["y_m"]*1000,
                     "width_mm": c["section_width_m"]*1000, "depth_mm": c["section_depth_m"]*1000,
                     "height_mm": c["height_m"]*1000, "source_status": c["status"],
                     "source_ref": {"source_id": c["id"], "source_spec_id": source["spec_id"]}}
                    for c in source["ancillary_geometry"]["columns"]],
        "footings": {"footings": [{"id": f["id"], "column_id": f["column_id"],
                    "wall_segment_id": f["wall_segment_id"], "x_mm": f["x_m"]*1000,
                    "y_mm": f["y_m"]*1000, "width_mm": f["width_m"]*1000,
                    "length_mm": f["length_m"]*1000, "depth_mm": f["depth_m"]*1000,
                    "source_status": f["status"]} for f in source["ancillary_geometry"]["footings"]]},
    }
    return DXFCompositionInput.from_dict(payload)


def source_issues(composition):
    issues = []
    _validate_site_roof_and_footings(composition, set(), issues)
    return issues


def test_actual_column_handoff_roundtrips_and_proves_actual_footing_containment():
    composition = actual_composition()
    before = deepcopy(composition)
    assert source_issues(composition) == [], "AVAILABLE_COLUMN_GEOMETRY_REPORTED_MISSING"
    payload = _canonical_composition_payload(composition)
    assert _canonical_composition_payload(DXFCompositionInput.from_dict(payload)) == payload
    entries = [e for e in _build_source_map(payload, {})["entries"] if e["entity_type"] == "structural_column"]
    assert {e["entity_id"] for e in entries} == {str(c.id) for c in composition.columns}
    assert len(entries) == 4
    assert composition == before
    for f in composition.footings.footings:
        c, = [c for c in composition.columns if str(c.id) == str(f["column_id"])]
        assert f["x_mm"] <= c.x_mm-c.width_mm/2 < c.x_mm+c.width_mm/2 <= f["x_mm"]+f["width_mm"]
        assert f["y_mm"] <= c.y_mm-c.depth_mm/2 < c.y_mm+c.depth_mm/2 <= f["y_mm"]+f["length_mm"]


@pytest.mark.parametrize("defect,code", [
    ("duplicate", "duplicate_column_id"), ("coordinate", "invalid_column_coordinate"),
    ("dimension", "invalid_column_dimension"), ("floor", "column_floor_missing"),
    ("reference", "footing_column_missing"), ("disjoint", "footing_column_not_contained"),
])
def test_actual_column_corruptions_are_entity_specific_failures(defect, code):
    composition = actual_composition()
    column = composition.columns[0]
    if defect == "duplicate":
        composition.columns.append(deepcopy(column))
    elif defect == "coordinate":
        column.x_mm = float("nan")
    elif defect == "dimension":
        column.width_mm = 0
    elif defect == "floor":
        column.floor_id = composition.building_id
    elif defect == "reference":
        composition.footings.footings[0]["column_id"] = str(composition.building_id)
    else:
        column.x_mm += 10000
    failures = [i for i in source_issues(composition) if i.severity == "error"]
    assert code in {i.code for i in failures}, (defect, failures)
    assert all(i.entity_id and i.source_path.startswith("dxf_composition.") for i in failures)


def test_legacy_absent_column_source_keeps_gap_and_unchanged_canonical_shape():
    composition = actual_composition()
    composition.columns.clear()
    assert "columns" not in _canonical_composition_payload(composition)
    issues = source_issues(composition)
    assert [i.code for i in issues] == ["column_intersection_needs_source_geometry"]*4
    assert all(i.severity == "warning" for i in issues)


def test_empty_additive_column_transport_keeps_legacy_hash_but_real_geometry_is_hashed():
    actual = _canonical_composition_payload(actual_composition())
    def semantic(payload):
        return drawing_set_semantic_hash(schema="scaffold.drawing_set_model/1",
            source_status="derived_preliminary", composition=payload)
    absent = deepcopy(actual)
    absent.pop("columns")
    empty = deepcopy(absent)
    empty["columns"] = []
    assert semantic(absent) == semantic(empty), "EMPTY_COLUMN_TRANSPORT_CHANGED_LEGACY_HASH"
    assert semantic(actual) != semantic(absent)
    moved = deepcopy(actual)
    moved["columns"][0]["x_mm"] += 1
    assert semantic(moved) != semantic(actual), "REAL_COLUMN_GEOMETRY_IGNORED_BY_HASH"


def rendered_actual_footings(rotation=0):
    composition = actual_composition()
    payload = _canonical_composition_payload(composition)
    contract = _structural_contract(payload, {"warnings": []})
    assert contract is not None
    sheet, = [s for s in contract.sheets if s.sheet_id == "S-101"]
    document = ezdxf.new("R2018")
    document.appids.new(APPID_SCAFFOLD)
    _draw_structural_preliminary(document, document.modelspace(), sheet=sheet,
        drawing_set_payload={"composition": payload}, building_rotation_deg=rotation)
    entities = {}
    for entity in document.modelspace():
        tags = [str(t.value) for t in entity.get_xdata(APPID_SCAFFOLD)]
        identity = next((t.split("=", 1)[1] for t in tags if t.startswith("footing_id=")), None)
        if identity:
            entities[tags[0], identity] = entity
    return composition, entities


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_actual_footing_ink_and_truth_share_wcs_without_changing_source(rotation):
    from app.services.generators.cad_truth_gate import _verify_structural_footings
    composition, entities = rendered_actual_footings(rotation)
    source = _canonical_composition_payload(composition)
    document = next(iter(entities.values())).doc
    checks, errors = [], []
    _verify_structural_footings(document=document, file_name="S-STRUCTURAL-PRELIM.dxf",
        composition=source, building_rotation_deg=rotation, tolerance_mm=1e-6, checks=checks, errors=errors)
    assert errors == []
    assert len(checks) == 9 and all(c["pass"] for c in checks)
    angle = math.radians(-rotation)
    for f in composition.footings.footings:
        center = (f["x_mm"]+f["width_mm"]/2, f["y_mm"]+f["length_mm"]/2)
        expected = (center[0]*math.cos(angle)-center[1]*math.sin(angle),
                    center[0]*math.sin(angle)+center[1]*math.cos(angle))
        assert tuple(entities["STRUCTURAL_FOOTING_LABEL", str(f["id"])].dxf.insert)[:2] == pytest.approx(expected)
    assert _canonical_composition_payload(composition) == source


@pytest.mark.parametrize("defect", ["missing", "duplicate", "open", "bulge", "crossing", "label"])
def test_actual_footing_truth_rejects_corrupted_ink(defect):
    from app.services.generators.cad_truth_gate import _verify_structural_footings
    composition, entities = rendered_actual_footings()
    f = composition.footings.footings[0]
    symbol = entities["STRUCTURAL_FOOTING_SOURCE", str(f["id"])]
    document = symbol.doc
    contour, = symbol.block().query("LWPOLYLINE")
    if defect == "missing":
        document.modelspace().delete_entity(symbol)
    elif defect == "duplicate":
        document.modelspace().add_entity(symbol.copy())
    elif defect == "open":
        contour.closed = False
    elif defect == "bulge":
        points = list(contour.get_points("xyb"))
        points[0] = (*points[0][:2], 1)
        contour.set_points(points, format="xyb")
    elif defect == "crossing":
        points = list(contour.get_points("xy"))
        contour.set_points([points[i] for i in (0, 2, 1, 3)], format="xy")
    else:
        entities["STRUCTURAL_FOOTING_LABEL", str(f["id"])].dxf.insert = (f["x_mm"], f["y_mm"])
    checks, errors = [], []
    _verify_structural_footings(document=document, file_name="S-STRUCTURAL-PRELIM.dxf",
        composition=_canonical_composition_payload(composition), building_rotation_deg=0,
        tolerance_mm=1e-6, checks=checks, errors=errors)
    assert errors, (defect, checks)
    assert any(not c["pass"] and (str(f["id"]) in c["check"] or c["check"].endswith("identity")) for c in checks)


def test_actual_structural_dxf_uses_source_corner_not_a_second_center_offset():
    composition, entities = rendered_actual_footings()
    contours = {identity:e for (kind, identity),e in entities.items() if kind == "STRUCTURAL_FOOTING_SOURCE"}
    assert len(contours) == 4
    assert set(contours) == {str(f["id"]) for f in composition.footings.footings}
    for footing in composition.footings.footings:
        symbol = contours[str(footing["id"])]
        assert symbol.dxftype() == "INSERT" and symbol.get_attrib_text("ITEM_ID") == str(footing["id"])
        entity, = [part for part in symbol_parts([symbol]) if part.dxftype() == "LWPOLYLINE"]
        assert entity.closed
        x, y, w, length = (footing[k] for k in ("x_mm", "y_mm", "width_mm", "length_mm"))
        expected = ((x,y), (x+w,y), (x+w,y+length), (x,y+length))
        actual = tuple(value for point in entity.get_points("xy") for value in point)
        assert actual == pytest.approx(tuple(value for point in expected for value in point), abs=1e-9), (
            "FOUNDATION_SOURCE_CORNER_SHIFTED", footing["id"], actual, expected)


def test_actual_structural_label_anchor_uses_the_true_source_footing_center():
    composition, entities = rendered_actual_footings()
    for footing in composition.footings.footings:
        label = entities["STRUCTURAL_FOOTING_LABEL", str(footing["id"])]
        expected = (footing["x_mm"]+footing["width_mm"]/2, footing["y_mm"]+footing["length_mm"]/2)
        assert tuple(label.dxf.insert)[:2] == pytest.approx(expected, abs=1e-9), (
            "FOUNDATION_LABEL_NOT_AT_SOURCE_CENTER", footing["id"])


def test_civil_v2_structural_ink_uses_frozen_ifc_coordinates_and_detects_moved_column():
    from app.services.generators.cad_quality import _drawing_source_target_errors
    from app.services.generators.cad_truth_gate import _verify_structural_footings
    from app.services.generators.discipline_dxf_package import _draw_member_details, _draw_structural_v2
    from app.services.generators.drawing_set_model import _build_source_map, _structural_v2_source
    from tests.unit.civil.test_civil_v2_documents_readback import _make_v2_input

    source, civil = _make_v2_input()
    v2 = _structural_v2_source(source)
    assert v2 is not None
    composition = {"structural_v2": v2}
    source_composition = {**composition, "floors": [], "source_status": "preliminary"}
    entries = _build_source_map(source_composition, {})["entries"]
    model = {"composition": source_composition}
    assert not _drawing_source_target_errors(model, entries)
    wrong_identity = [{**entries[0], "entity_id": "another-footing"}, *entries[1:]]
    assert any("expected" in error for error in _drawing_source_target_errors(model, wrong_identity))
    contract = _structural_contract(composition, {"warnings": []})
    assert contract is not None
    document = ezdxf.new("R2018")
    document.appids.new(APPID_SCAFFOLD)
    for sheet in contract.sheets[1:]:
        if sheet.model_kind == "civil_v2_detail":
            _draw_member_details(document, document.modelspace(), sheet, v2)
        else:
            assert sheet.model_kind in {"foundation_preliminary", "civil_v2_beam_plan"}
            _draw_structural_v2(document, document.modelspace(), sheet=sheet, source=v2)
    assert len(document.modelspace().query('INSERT[layer=="S-FOOT"]')) == len(civil["foundations"])
    assert not document.modelspace().query('LWPOLYLINE[layer=="S-FOOT"]')
    # Detail drawings reuse the member layers but are not additional WCS members.
    def plan_members(layer_prefix, marker):
        members = []
        for entity in document.modelspace().query("LWPOLYLINE INSERT"):
            if not entity.dxf.layer.startswith(layer_prefix):
                continue
            source = entity.get_xdata(APPID_SCAFFOLD)[0].value
            if source == "RC_DETAIL_SOURCE":
                continue
            assert source == marker
            members.append(entity)
        return members

    all_columns = plan_members("S-COLS", "STRUCTURAL_COLUMN_SOURCE")
    columns = [entity for entity in all_columns if entity.dxf.layer == "S-COLS"]
    assert len(columns) == civil["framing"]["column_count_floor1"]
    upper_columns = [entity for entity in all_columns if entity.dxf.layer == "S-COLS-F2"]
    assert len(all_columns) == civil["framing"]["column_count_total"]
    assert len(upper_columns) == civil["framing"]["column_count_total"] - len(columns)
    assert len(upper_columns) > 0
    for column in all_columns:
        # The printed column mark is part of the symbol, so a moved or turned column keeps it.
        tag, (x, y, _) = column.get_attrib("TAG"), column.dxf.insert
        assert tag.dxf.text and not tag.is_invisible and sum(not a.is_invisible for a in column.attribs) == 1
        assert tag.dxf.align_point.x < x and tag.dxf.align_point.y < y
        before = tag.dxf.align_point - column.dxf.insert
        moved = column.copy()
        moved.translate(500., 250., 0.)
        assert (moved.get_attrib("TAG").dxf.align_point - moved.dxf.insert).isclose(before)
    beams = plan_members("S-BEAM", "STRUCTURAL_BEAM_SOURCE")
    assert len(beams) == civil["framing"]["beam_count"]
    beam_rows = {row["code"]: row for row in v2["beams"] if row["floor_number"] != v2["ground_floor"]}
    for label in document.modelspace().query('TEXT[layer=="S-ANNO-F2"]'):
        beam = beam_rows.get(label.dxf.text)
        if beam is not None and beam["start_x_mm"] == beam["end_x_mm"]:
            assert label.dxf.insert.x > beam["start_x_mm"] + beam["width_mm"] / 2

    def readback_errors():
        checks, errors = [], []
        _verify_structural_footings(document=document, file_name=contract.file_name,
            composition=composition, building_rotation_deg=90, tolerance_mm=0.1,
            checks=checks, errors=errors)
        return errors

    assert not document.audit().errors
    assert not readback_errors()
    upper_columns[0].translate(10.0, 0.0, 0.0)
    assert any("Civil V2 columns member" in error for error in readback_errors())


def test_designed_roof_beams_have_a_separate_visible_plan_and_survive_dxf_readback(tmp_path):
    from types import SimpleNamespace

    from app.services.generators.cad_quality import _drawing_source_target_errors
    from app.services.generators.cad_truth_gate import _verify_structural_footings, _xdata_mapping
    from app.services.generators.discipline_dxf_package import _draw_structural_v2
    from app.services.generators.drawing_set_model import _structural_v2_source
    from tests.unit.test_roof_support_register import _houses

    for name, spec in _houses():
        ancillary = spec["architecture_geometry"]["ancillary_geometry"]
        rings = ancillary["roof_structure_v2"]["ring_beams"]
        data = SimpleNamespace(spec_json=spec, calc_results={})
        source = _structural_v2_source(data)
        expected = {f"roof_structure_v2:{r['code']}": r for r in rings}
        assert expected and len(expected) == len(rings)
        assert len(source["beams"]) == len(ancillary["beams_v2"])
        assert {r["beam_id"] for r in source["ring_beams"]} == set(expected)
        composition = {"structural_v2": source, "source_status": "preliminary", "floors": []}
        entries = _build_source_map(composition, {})["entries"]
        assert {r["entity_id"] for r in entries if r["entity_type"] == "roof_ring_beam"} == set(expected)
        assert not _drawing_source_target_errors({"composition": composition}, entries)
        contract = _structural_contract(composition, {"warnings": []})
        document = ezdxf.new("R2018")
        document.appids.new(APPID_SCAFFOLD)
        for sheet in contract.sheets[1:]:
            _draw_structural_v2(document, document.modelspace(), sheet=sheet, source=source)
        path = tmp_path / f"{name}.dxf"
        document.saveas(path)
        document = ezdxf.readfile(path)
        assert not document.audit().errors
        outlines = document.modelspace().query('LWPOLYLINE[layer=="S-BEAM-ROOF"]')
        labels = [e for e in document.modelspace().query('TEXT[layer=="S-ANNO-ROOF"]')
                  if "beam_id" in _xdata_mapping(e)]
        assert len(labels) == len(outlines) == len(rings)
        for item in outlines:
            tags = _xdata_mapping(item)
            ring = expected[tags["beam_id"]]
            assert tags["cad_sheet_id"] == "S-110"
            assert float(tags["top_z_mm"]) == ring["top_mm"]
            assert float(tags["depth_mm"]) == ring["design"]["depth_mm"]
            a, b, c, d = item.get_points("xy")
            for p, q, end in ((a, d, "start_mm"), (b, c, "end_mm")):
                assert math.dist(p, q) == pytest.approx(ring["design"]["width_mm"])
                assert tuple((i + j) / 2 for i, j in zip(p, q, strict=True)) == pytest.approx(ring[end])

        def errors():
            failed = []
            _verify_structural_footings(document=document, file_name=contract.file_name,
                composition=composition, building_rotation_deg=0, tolerance_mm=0.1, checks=[], errors=failed)
            return failed

        assert not errors()
        original = labels[0].dxf.text
        labels[0].dxf.text = "RB-WRONG"
        assert any("ring_beams member" in e for e in errors())
        labels[0].dxf.text = original
        outlines[0].translate(10, 0, 0)
        assert any("ring_beams member" in e for e in errors())

        rings.append(rings[0])
        with pytest.raises(ValueError, match="duplicate roof ring"):
            _structural_v2_source(data)
        del ancillary["roof_structure_v2"]
        legacy = _structural_v2_source(data)
        assert "ring_beams" not in legacy
        assert all(s.sheet_id != "S-110" for s in _structural_contract(
            {"structural_v2": legacy}, {"warnings": []}).sheets)


def test_retained_actual_wrong_footing_package_is_rejected_by_structural_truth():
    from app.services.generators.cad_truth_gate import verify_cad_package_truth
    path = FIXTURE.parent / "phase28i_floor_plate_api_expanded_20261106.zip"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == "086865e437b4cacde1e598cdaf825f0b69ded7c04bc510ed07c7c64e4ae05e14"
    verdict = verify_cad_package_truth(raw)
    checks = [c for c in verdict["checks"] if ":structural_footing_contour:" in c["check"]]
    assert len(checks) == 4, "STRUCTURAL_SPATIAL_TRUTH_CHECKS_MISSING"
    assert all(not c["pass"] for c in checks), checks
    assert all(c["evidence"]["maximum_corner_error_mm"] == pytest.approx(600) for c in checks)
    assert verdict["verdict"] == "FAIL"
    assert path.read_bytes() == raw


def actual_civil_source():
    from app.schemas.runtime_house_spec import RuntimeHouseSpec
    from app.services.calculators.orchestrator import HouseCalculationResult, _calc_civil
    recorded = json.loads(FIXTURE.read_bytes())
    from app.services.calculators.floor_plate_source import derive_floor_plate_sources
    profiles = {row["floor_id"]: row for row in derive_floor_plate_sources(recorded["architecture_geometry"])}
    for floor in recorded["architecture_geometry"]["floors"]:
        floor["floor_plate_source"] = profiles[floor["id"]]
    generator = json.loads((FIXTURE.parent / "phase28i_floor_plate_actual_generator_input_20261106.json").read_bytes())
    spec = RuntimeHouseSpec.model_validate(recorded).to_calculator_payload()
    spec["architecture_geometry"] = deepcopy(recorded["architecture_geometry"])
    spec["foundation_policy"] = "SCAFFOLD-NEW-RUN-PRELIMINARY-FOUNDATION/1"
    upstream = HouseCalculationResult()
    for name in ("sanitary", "solar", "hvac"):
        setattr(upstream, name, deepcopy(generator["calc_results"][name]))
    return recorded, spec, upstream, _calc_civil(spec, upstream)


def test_authorized_actual_source_uses_foundation_supports_not_room_estimate():
    recorded, spec, upstream, civil = actual_civil_source()
    source = spec["architecture_geometry"]["ancillary_geometry"]
    support_ids = sorted({row["column_id"] for row in source["footings"]})
    assert len(support_ids) == 4
    assert civil["column_basis"]["column_count"] == len(support_ids), (
        "FOUNDATION_COUNT_DISAGREES_WITH_ACTUAL_SUPPORTS", civil["column_basis"], support_ids)
    assert civil["column_basis"]["source_column_ids"] == support_ids
    assert civil["column_basis"]["method"] == "unique_foundation_support_columns"
    load = civil["load_combinations"]["strength_dead_live_kn"]
    assert civil["column_basis"]["load_per_column_kn"] == pytest.approx(round(load/len(support_ids), 3), abs=0.001)


def test_actual_new_foundation_copy_recalculates_volume_and_keeps_legacy_evidence():
    from app.services.calculators.foundation_source import align_preliminary_foundations
    from app.services.calculators.structural_document import resolve_structural_document_source, verify_structural_evidence_manifest
    recorded, spec, upstream, civil = actual_civil_source()
    old = deepcopy(recorded)
    geometry, disclosure = align_preliminary_foundations(recorded["architecture_geometry"], civil, spec["foundation_policy"])
    assert recorded == old and geometry != old["architecture_geometry"]
    snapshot = {**deepcopy(recorded), "architecture_geometry": geometry, "foundation_policy": spec["foundation_policy"]}
    civil["foundation_concrete_volume_m3"] = disclosure["concrete_volume_m3"]
    resolved = resolve_structural_document_source(civil, snapshot)
    manifest = resolved["calculation_evidence_manifest"]
    assert manifest["entries"][0]["formula_id"].endswith("/3")
    assert verify_structural_evidence_manifest(manifest) == []
    source_columns = {c["id"]: c for c in geometry["ancillary_geometry"]["columns"]}
    volume = 0
    for f in geometry["ancillary_geometry"]["footings"]:
        c = source_columns[f["column_id"]]
        assert f["x_m"]+f["width_m"]/2 == pytest.approx(c["x_m"], abs=1e-9)
        assert f["y_m"]+f["length_m"]/2 == pytest.approx(c["y_m"], abs=1e-9)
        assert f["width_m"]*f["length_m"] >= civil["footing"]["required_area_exact_m2"]
        assert f["width_m"]*f["length_m"] >= civil["footing"]["required_area_m2"]
        assert f["bearing_capacity_kpa"] == civil["footing"]["soil_bearing_kpa"]
        assert f["status"] == "preliminary" and f["properties"]["review_status"] == "needs_engineer_review"
        volume += f["width_m"]*f["length_m"]*f["depth_m"]
    assert resolved["foundation_concrete_volume_m3"] == pytest.approx(round(volume, 6), abs=1e-9)
    from app.services.calculators.structural_document import concrete_component_takeoff

    lineage = {key: geometry[key] for key in ("project_id", "spec_id", "design_run_id")}
    takeoff = concrete_component_takeoff(resolved, lineage=lineage)
    assert takeoff is not None
    footing_rows = [row for row in takeoff["rows"] if row["source_table"] == "bim.footings"]
    assert len(footing_rows) == 4 and sum(row["quantity_m3"] for row in footing_rows) == pytest.approx(volume, abs=0.000003)
    generator = json.loads((FIXTURE.parent / "phase28i_floor_plate_actual_generator_input_20261106.json").read_bytes())
    legacy = generator["calc_results"]["civil"]["calculation_evidence_manifest"]
    assert legacy["entries"][0]["formula_id"].endswith("/2")
    assert verify_structural_evidence_manifest(legacy) == []
    assert recorded == old


@pytest.mark.asyncio
async def test_concrete_boq_reads_unpriced_components_from_the_same_run():
    from dataclasses import replace
    from io import BytesIO

    import openpyxl

    from app.services.generators.base import GeneratorInput
    from app.services.generators.boq_generator import BOQGenerator

    source = GeneratorInput.from_dict(json.loads(
        (FIXTURE.parent / "phase28i_floor_plate_actual_generator_input_20261106.json").read_bytes()
    ))
    manifest = source.calc_results["civil"]["calculation_evidence_manifest"]
    geometry = manifest["entries"][0]["inputs"]["architecture_geometry"]
    generator = BOQGenerator("BOQ-CONC")
    legacy = await generator.generate(replace(source, calc_results={**source.calc_results, "civil": {}}))
    workbook_result = await generator.generate(source)
    wb = openpyxl.load_workbook(BytesIO(workbook_result.content), data_only=True)
    sheet = wb["BOQ-CONC"]
    geometry_rows = workbook_result.metadata["concrete_geometry_takeoff"]["rows"]
    assert workbook_result.metadata["grand_total_thb"] == legacy.metadata["grand_total_thb"]
    assert workbook_result.metadata["boq_truth_hash"] == legacy.metadata["boq_truth_hash"]
    expected_footings = {
        row["id"]: row["width_m"] * row["length_m"] * row["depth_m"]
        for row in geometry["ancillary_geometry"]["footings"]
    }
    footings = [row for row in geometry_rows if row["source_table"] == "bim.footings"]
    assert len(footings) == len(expected_footings) == 4
    assert all(row["quantity_m3"] == pytest.approx(expected_footings[row["source_id"]], abs=0.0000005)
               for row in footings)
    assert sum(row["quantity_m3"] for row in footings) == pytest.approx(sum(expected_footings.values()), abs=0.000003)
    displayed = {row[1]: row for row in sheet.iter_rows(values_only=True) if row[8] == "UNPRICED"}
    for row in geometry_rows:
        cells = displayed[row["description"]]
        assert cells[4] == row["quantity_m3"] and cells[5] == "m3"
        assert cells[6] is None and cells[7] is None and cells[10] == row["source_table"]
    archived_ids = {
        json.loads(row[1])["source_id"] for row in wb["metadata"].iter_rows(values_only=True)
        if row[0] == "concrete_geometry_takeoff_component"
    }
    assert archived_ids == {row["source_id"] for row in geometry_rows}
    assert len({row["source_id"] for row in geometry_rows if row["source_table"] == "bim.columns"}) == 4

    wrong_run = replace(source, design_run_id=uuid.uuid4())
    with pytest.raises(ValueError, match="takeoff design_run_id differs"):
        await generator.generate(wrong_run)


@pytest.mark.parametrize("protection", ["user", "engineer", "confirmed", "verified", "locked", "is_locked", "geometry_locked", "run_owned", "catalog"])
def test_actual_protected_foundation_is_never_silently_resized(protection):
    from app.services.calculators.foundation_source import align_preliminary_foundations
    recorded, spec, upstream, civil = actual_civil_source()
    geometry = recorded["architecture_geometry"]
    footing = geometry["ancillary_geometry"]["footings"][0]
    if protection in ("user", "engineer"):
        footing["source"] = protection
    elif protection in ("confirmed", "verified"):
        footing["status"] = protection
    elif protection in ("locked", "is_locked", "geometry_locked"):
        footing["properties"][protection] = True
    elif protection == "catalog":
        footing["catalog_ref"] = "selected-source-catalog"
    else:
        footing["design_run_id"] = geometry["design_run_id"]
    before = deepcopy(geometry)
    with pytest.raises(ValueError, match=f"{footing['id']}.*protected bearing"):
        align_preliminary_foundations(geometry, civil, spec["foundation_policy"])
    assert geometry == before


@pytest.mark.parametrize("field", ["volume", "area"])
def test_new_foundation_evidence_rejects_small_real_quantity_disagreement(field):
    from app.services.calculators.foundation_source import align_preliminary_foundations
    from app.services.calculators.structural_document import resolve_structural_document_source, StructuralCalculationEvidenceError
    recorded, spec, upstream, civil = actual_civil_source()
    geometry, disclosure = align_preliminary_foundations(recorded["architecture_geometry"], civil, spec["foundation_policy"])
    snapshot = {**recorded, "architecture_geometry": geometry, "foundation_policy": spec["foundation_policy"]}
    civil["foundation_concrete_volume_m3"] = disclosure["concrete_volume_m3"]
    if field == "volume":
        civil["foundation_concrete_volume_m3"] += 0.001
    else:
        civil["footing"]["required_area_exact_m2"] += 0.001
    with pytest.raises(StructuralCalculationEvidenceError, match="foundation precision"):
        resolve_structural_document_source(civil, snapshot)


@pytest.mark.parametrize("field", ["volume", "area"])
def test_new_foundation_manifest_precision_cannot_be_hidden_by_rehashing(field):
    from app.services.calculators.foundation_source import align_preliminary_foundations
    from app.services.calculators.structural_document import resolve_structural_document_source, verify_structural_evidence_manifest
    from app.services.calculators.evidence_contract import finalize_evidence_manifest
    recorded, spec, upstream, civil = actual_civil_source()
    geometry, disclosure = align_preliminary_foundations(recorded["architecture_geometry"], civil, spec["foundation_policy"])
    snapshot = {**recorded, "architecture_geometry": geometry, "foundation_policy": spec["foundation_policy"]}
    civil["foundation_concrete_volume_m3"] = disclosure["concrete_volume_m3"]
    manifest = resolve_structural_document_source(civil, snapshot)["calculation_evidence_manifest"]
    if field == "volume":
        manifest["entries"][0]["outputs"]["foundation_concrete_volume_m3"] += 0.001
    else:
        manifest["entries"][0]["outputs"]["footing"]["required_area_exact_m2"] += 0.001
    rehashed = finalize_evidence_manifest(manifest)
    errors = verify_structural_evidence_manifest(rehashed)
    assert any("foundation precision" in error for error in errors), errors
