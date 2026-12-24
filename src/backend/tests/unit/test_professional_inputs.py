"""Received values keep their unit, place and source, and reach only the drawing of their own room."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.services import professional_inputs as inputs
from app.services.generators.wet_room_details import detail_for, drain_fall, floor_notes, floor_section

SOURCE = {"document": "แบบห้องน้ำทดสอบ", "page": "2", "revision": "A", "issued_by": "ผู้ออกแบบทดสอบ",
          "issued_on": "2026-12-24", "basis": "DESIGN"}


def _wet(**values):
    units = {"slab_drop_mm": "มม.", "grate_level_m": "ม."}
    base = {"slab_drop_mm": 50, "layer1_material": "ปูนปรับระดับ", "layer1_mm": 30, "layer2_material": "กันซึม",
            "layer2_mm": 2, "layer3_material": "กระเบื้อง", "layer3_mm": 8, "waterproof_layer": "2", "grate_level_m": -.03}
    rows = {key: value for key, value in {**base, **values}.items() if value is not None}
    return {"code": "P04", "target": {"floor_number": 1, "room_code": "BATH-01"}, "source": dict(SOURCE), "values": {
        key: {"value": value, **({"unit": units.get(key, "มม.")} if key.endswith(("_mm", "_m")) else {})}
        for key, value in rows.items()}}


def _bind(record, *, code="BATH-01", floor=1, drains=1):
    room = SimpleNamespace(id="room-1", room_code=code)
    fixtures = [{"room_id": "room-1", "floor_number": floor, "kind": "water_closet", "fixture_id": "wc"},
                *({"room_id": "room-1", "floor_number": floor, "kind": "floor_drain", "fixture_id": f"fd{n}"}
                  for n in range(drains))]
    return inputs.wet_room_records(inputs.checked({"records": [record]}), [room], fixtures, run_id="run", model_hash="m")


def test_all_26_groups_are_asked_with_units_and_none_is_answered_for_the_owner():
    groups = inputs.overview(None)
    assert len({g["code"] for g in groups}) == 26 and {g["status"] for g in groups} == {"MISSING"}
    assert all(g["provider"] and g["fields"] for g in groups)
    for group in groups:
        keys = [f["key"] for f in group["fields"]]
        assert len(keys) == len(set(keys))
        assert all(f["low"] < f["high"] for f in group["fields"] if "unit" in f)
    # Only the wet rooms reach a drawing. Every other group must say that it does not.
    assert [g["code"] for g in groups if g["used_by"]] == ["P04"]


def test_received_wet_room_levels_reach_the_sheet_of_their_own_room():
    details = _bind(_wet())
    detail = detail_for({"model_hash": "m", "wet_room_details": details}, "run", "room-1", 1)
    assert floor_section(0., detail)["concrete_m"] == pytest.approx(-.05)
    assert floor_section(0., detail)["finish_m"] == pytest.approx(-.01)
    room = {"level_m": 0., "detail": detail}
    notes = " ".join(floor_notes(room))
    assert "กันซึม 2" in notes and "รอระบบกันซึม" not in notes
    assert "+1.00%" in drain_fall(room, {"fixture_id": "fd0", "x_m": 2., "y_m": 0.}, (0., 0.))
    assert detail["source_ref"].startswith("แบบห้องน้ำทดสอบ · หน้า 2 · ฉบับ A")
    assert detail_for({"model_hash": "other", "wet_room_details": details}, "run", "room-1", 1) == {"unbound": True}


def test_a_value_never_moves_to_another_room_or_an_ambiguous_drain():
    assert _bind(_wet(), code="BATH-02") == {}
    assert _bind(_wet(), floor=2) == {}
    assert "grate_z_m" not in _bind(_wet(), drains=2)["room-1"]
    partial = _bind(_wet(slab_drop_mm=None))["room-1"]
    assert "slab_drop_mm" not in partial
    assert floor_section(0., partial)["finish_m"] is None


def test_missing_answers_stay_named_and_a_reason_closes_a_group():
    register = inputs.checked({"records": [
        _wet(grate_level_m=None),
        {"code": "G02", "target": {"mark": "ทั้งหลัง"}, "source": SOURCE, "not_applicable": "ใช้ฐานแผ่"}]})
    found = {g["code"]: g for g in inputs.overview(register)}
    assert found["P04"]["status"] == "PARTIAL"
    assert "ระดับผิวตะแกรงเทียบ ±0.00 ของแบบ" in found["P04"]["records"][0]["missing"]
    assert found["G02"]["status"] == "NOT_APPLICABLE" and found["G01"]["status"] == "MISSING"
    assert inputs.checked(register) == register


@pytest.mark.parametrize("path, value, message", [
    (("values", "slab_drop_mm", "unit"), "ม.", "หน่วย มม."),
    (("values", "slab_drop_mm", "value"), "50", "ตัวเลข"),
    (("values", "slab_drop_mm", "value"), True, "ตัวเลข"),
    (("values", "slab_drop_mm", "value"), float("nan"), "ตัวเลข"),
    (("values", "slab_drop_mm", "value"), -1, "ระหว่าง"),
    (("values", "slab_drop_mm", "value"), 5000, "ระหว่าง"),
    (("values", "waterproof_layer", "value"), "9", "รายการ"),
    (("values", "waterproof_layer", "value"), "4", "กันซึม"),
    (("values", "layer2_mm", "value"), None, "ทั้งวัสดุและความหนา"),
    (("values", "unknown"), {"value": 1}, "ไม่รู้จัก"),
    (("source", "document"), " ", "ต้องกรอก"),
    (("source", "issued_by"), None, "ต้องกรอก"),
    (("source", "issued_on"), "24/12/2569", "วันที่"),
    (("source", "basis"), "APPROVED", "ที่มา"),
    (("target", "room_code"), "", "ต้องกรอก"),
    (("target", "floor_number"), None, "ห้องและชั้น"),
    (("not_applicable",), "ไม่ใช้", "อย่างใดอย่างหนึ่ง"),
    (("code",), "X99", "ไม่รู้จักรหัส"),
], ids=["unit", "text_number", "boolean", "nan", "negative", "too_large", "choice", "waterproof_without_layer",
        "layer_without_thickness", "unknown_field", "document", "issuer", "date", "basis", "room", "floor",
        "value_and_reason", "code"])
def test_a_wrong_unit_range_place_or_source_is_refused(path, value, message):
    record = deepcopy(_wet())
    target = record
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(inputs.InputError, match=message) as refused:
        inputs.checked({"records": [record]})
    assert refused.value.detail["field_path"].startswith("professional_inputs.records.0")


def test_one_place_has_one_answer():
    with pytest.raises(inputs.InputError, match="ซ้ำ"):
        inputs.checked({"records": [_wet(), _wet(slab_drop_mm=80)]})
