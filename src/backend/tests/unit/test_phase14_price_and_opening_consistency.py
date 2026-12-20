"""Cross-check saved spreadsheet cells, source opening IDs and actual CAD schedule rows."""
import io
from uuid import uuid4

import openpyxl
import pytest

from app.services.calculators.orchestrator import HouseCalculationResult, _calc_boq
from app.services.generators.base import GeneratorInput
from app.services.generators.boq_generator import BOQGenerator
from app.services.generators.discipline_dxf_package import _opening_schedule_rows
from app.services.generators.estimate_scope import additional_vat, included_amount, pending_finishes
from app.services.generators.thai_boq_forms import HOUSE, PR4, PR5, add_thai_boq_forms
from app.services.generators.xlsx_formula_cache import cache_formula_results


@pytest.mark.parametrize("areas", [(187.9, 0.0015), (0.0005, 201.416), (201.416, 0.0005)])
def test_wall_finish_rounds_exact_decimal_total_once(areas):
    rows = [{"net_area_m2": a, "floor_number": 1, "face": "Room side"} for a in areas]
    result = pending_finishes({"rows": rows}, None, {})
    assert len(result) == 1
    assert result[0]["quantity"] == (187.902 if max(areas) < 200 else 201.417)


@pytest.mark.parametrize("basis", ["VAT_INCLUDED", "inc_vat_7", " Inc_Vat_7 "])
def test_mixed_inclusive_tax_in_both_printed_summaries(basis):
    def row(value, tax):
        return dict(
            description="รายการทดสอบ", discipline="architecture", section="floor_finish",
            quantity=1, unit="m2", unit_price_thb=value, total_price_thb=value,
            price_snapshot={"source_meta": {"vat_basis": tax}},
        )
    items = [row(107, basis), row(100, "VAT_EXCLUDED")]
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    cache = add_thai_boq_forms(
        wb, title="ตรวจภาษี", items=items, all_items=items, rooms={}, measured=[],
        header=dict(project_name="ทดสอบ", project_code="T", generated_at="2026-12-12"),
        whole_house=True,
    )
    buf = io.BytesIO()
    wb.save(buf)
    content = cache_formula_results(buf.getvalue(), cache)
    values = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    formulas = openpyxl.load_workbook(io.BytesIO(content), data_only=False)
    for sheet in (PR5, HOUSE):
        cells = {r[1].value: r[4] for r in values[sheet].rows}
        vat = cells["ภาษีมูลค่าเพิ่ม (VAT)"]
        assert vat.value == 7
        assert "-ROUND(" in formulas[sheet][vat.coordinate].value
        assert cells["ยอดที่รวมภาษีแล้วก่อนคูณตัวคูณ"].value == 107
    assert additional_vat(207, included_amount(items)) == 7


def test_print_order_and_locations_do_not_depend_on_db_or_uuid_order():
    def render(reverse):
        rooms = {"z": "ห้องอเนกประสงค์ (ชั้น 1)", "a": "โถงเชื่อม (ชั้น 2)"}
        trace = dict.fromkeys(reversed(rooms) if reverse else rooms, 1)
        items = [
            dict(description=name, discipline="architecture", section=section, quantity=2,
                 unit="m2", unit_price_thb=price, total_price_thb=2 * price,
                 quantity_trace=trace, price_snapshot={"source_meta": {"vat_basis": "VAT_EXCLUDED"}})
            for name, section, price in [
                ("Wall", "masonry", 100), ("Floor B", "floor_finish", 120),
                ("Floor A", "floor_finish", 110),
            ]
        ]
        if reverse:
            items.reverse()
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        cache = add_thai_boq_forms(
            wb, title="ตรวจรายการ", items=items, all_items=items, rooms=rooms, measured=[],
            header=dict(project_name="ทดสอบ", project_code="T", generated_at="2026-12-12"),
            whole_house=True,
        )
        buf = io.BytesIO()
        wb.save(buf)
        content = cache_formula_results(buf.getvalue(), cache)
        values = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
        rows = [r for r in values[PR4].values if type(r[0]) is int]
        assert len(rows) == 3 and sum(r[8] for r in rows) == 660
        assert all(all(name in row[1] for name in rooms.values()) for row in rows)
        return [list(values[sheet].values) for sheet in (PR4, PR5, HOUSE)]

    assert render(False) == render(True)


def test_equal_totals_keep_their_rate_split_and_pending_reason_in_order():
    def render(reverse):
        row = dict(description="Floor", discipline="architecture", section="floor_finish",
                   quantity=2, unit="m2", unit_price_thb=100, total_price_thb=200)
        items = [
            dict(row, price_snapshot={"source_meta": {
                "material_thb": material, "labor_thb": 100 - material, "supplier": "Source",
                "source_url": "https://example.org/" + ref,
            }})
            for material, ref in [(80, "b"), (75, "a"), (80, "a")]
        ]
        measured = [dict(row, unpriced=True, unit_price_thb=None, total_price_thb=0, finding=reason)
                    for reason in ("B", "A")]
        if reverse:
            items.reverse()
            measured.reverse()
        book = openpyxl.Workbook()
        values = add_thai_boq_forms(
            book, title="Test", items=items, all_items=items, rooms={}, measured=measured,
            header=dict(project_name="Test", project_code="T", generated_at="2026-12-12"),
            whole_house=True,
        )
        rows = [r for r in book[PR4].rows if type(r[0].value) is int]
        assert len(rows) == 5
        amounts = [values[PR4][r[8].coordinate] for r in rows]
        assert sum(a for a in amounts if a != "รอราคา") == 600 and amounts.count("รอราคา") == 2
        assert sum(r[4].value is None and r[6].value is None for r in rows) == 2
        return [[(cell.value, cell.hyperlink.target if cell.hyperlink else None)
                 for cell in row] for row in rows], values

    assert render(False) == render(True)


def _sources():
    rooms = [{"id": "dry", "room_type": "bedroom", "area_m2": 12},
             {"id": "wet", "room_type": "bathroom", "area_m2": 4}]
    door = dict(opening_type="door", opening_subtype="single_swing", room_id="dry",
                width_m=0.9, height_m=2, width_mm=900, height_mm=2000, sill_height_mm=0)
    openings = [dict(door, id="d1"), dict(door, id="d2", connects_to_room_id="wet"),
                dict(door, id="p1", opening_type="opening", opening_subtype="cased_opening")]
    return rooms, openings


def test_a601_preserves_instance_and_wet_type():
    rooms, openings = _sources()
    floor = {"floor_number": 1, "openings": openings, "rooms": rooms}
    rows, markers = _opening_schedule_rows({"composition": {"floors": [floor]}})
    assert len(rows) == len(markers) == 3
    for idx, mark in enumerate(("D01", "D02")):
        assert mark in rows[idx]
        assert f"opening_id=d{idx+1}" in markers[idx]
        assert f"type_mark={mark}" in markers[idx]
    assert not any(str(m).startswith("type_mark=") for m in markers[2])


def test_unconfirmed_wet_door_never_uses_generic_price():
    rooms, openings = _sources()
    items = _calc_boq({"rooms": rooms, "openings": openings}, HouseCalculationResult())["items"]
    dry, wet = [item for item in items if item["discipline"] == "door_window"]
    assert dry["catalog_code"] == "ARCH-DOOR-GENERIC" and not dry.get("pricing_hold")
    assert wet["catalog_code"] != dry["catalog_code"] and wet["pricing_hold"]
    assert wet["quantity_source_ids"] == ["d2"] and wet["quantity"] == 1
    assert "D02" in wet["description"]


@pytest.mark.parametrize("reverse", [False, True])
def test_shared_wet_door_trace_does_not_depend_on_wall_owner(reverse):
    rooms, openings = _sources()
    wet = openings[1]
    if reverse:
        wet["room_id"], wet["connects_to_room_id"] = "wet", "dry"
    before = dict(wet)
    items = _calc_boq({"rooms": rooms, "openings": openings}, HouseCalculationResult())["items"]
    dry_row, wet_row = [row for row in items if row["discipline"] == "door_window"]
    assert dry_row["quantity_trace"] == {"dry": 1.0}
    assert wet_row["quantity_trace"] == {"wet": 1.0}
    assert wet_row["quantity_source_ids"] == ["d2"] and wet_row["quantity"] == 1
    assert wet_row["pricing_hold"] and wet == before


def test_shared_wet_door_group_counts_once_and_preserves_ambiguous_host():
    rooms, openings = _sources()
    rooms.append({"id": "wc2", "type": "wc", "area_m2": 4})
    door = openings[1]
    cases = [
        door,
        dict(door, id="other", connects_to_room_id="wc2"),
        dict(door, id="both", room_id="wc2"),
        dict(door, id="unknown", wet_room=True, connects_to_room_id="unresolved"),
    ]
    items = _calc_boq({"rooms": rooms, "openings": cases}, HouseCalculationResult())["items"]
    row, = [item for item in items if item["discipline"] == "door_window"]
    assert row["quantity_trace"] == {"wet": 1.0, "wc2": 2.0, "dry": 1.0}
    assert row["quantity"] == sum(row["quantity_trace"].values()) == 4
    assert row["quantity_source_ids"] == ["both", "d2", "other", "unknown"]
    assert row["pricing_hold"]


async def test_pending_door_export_keeps_quantity_and_excludes_price():
    item = dict(discipline="door_window", kind="door", section="doors",
                quantity=2, unit="each", description="D02 Door ห้องน้ำ 900x2000 mm",
                price_status="UNPRICED", quantity_evidence_id="boq.door_window.door.002",
                finding="รอยืนยันราคาบานกันชื้น", source_ids=["d2", "d3"])
    data = GeneratorInput(
        project_id=uuid4(), project_name="ตรวจเอกสาร", project_code="QA", design_run_id=uuid4(),
        spec_version=1, spec_id=uuid4(), export_id=uuid4(), rooms=[], boq_items=[], calc_results={},
        spec_json={"preliminary_boq_parameter_register": [item]},
    )
    result = await BOQGenerator("BOQ-DW").generate(data)
    wb = openpyxl.load_workbook(io.BytesIO(result.content), data_only=True)
    lines = [r for r in wb[PR4].values if isinstance(r[0], int)]
    assert len(lines) == 1
    line = lines[0]
    assert "D02" in line[1] and "บานกันชื้น" in line[1]
    assert line[2] == 2 and "รอ" in line[9] and line[8] == "รอราคา"
    assert line[4] is None and line[6] is None
