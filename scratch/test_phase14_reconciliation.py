"""Regression checks for the local Phase 1–4 correction."""
import io
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4

import openpyxl
import pytest

from app.services.calculators.orchestrator import _calc_hvac
from app.services.design_runs import _pending_electrical, _rating_mismatch
from app.services.generators.estimate_scope import additional_vat, included_amount, pending_electrical
from app.services.generators.thai_boq_forms import add_thai_boq_forms, PR4, PR5, HOUSE
from app.services.generators.xlsx_formula_cache import cache_formula_results
from app.services.runtime_spec import _unwrap_section
from app.services.opening_register import classify_openings, opening_marks, opening_schedule_type
from src.ai.nlp.conversation_state import create_initial_state
from src.ai.nlp.spec_compiler import SpecCompiler
from src.ai.rag.brief_contract import map_brief_text


def brief(*turns):
    state = create_initial_state(uuid4())
    for text in ("บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 60 ตารางวา หันหน้าทิศตะวันออก", *turns):
        state.merge_turn(map_brief_text(text))
    return state, SpecCompiler([]).compile(state.merged_mapping, {})


def test_reversible_choices():
    state, spec = brief("ติดแอร์ห้องนอนและห้องรับแขก", "ไม่ติดแอร์")
    assert "solar_target_load" in state.unresolved
    assert _unwrap_section(spec["hvac"])["ac_target_rooms"] == []
    state, spec = brief("ไม่ติดแอร์", "ไม่ติดโซลาร์")
    assert "solar_target_load" not in state.unresolved
    assert _unwrap_section(spec["solar"])["intent"] == "none"
    assert _calc_hvac({"hvac": _unwrap_section(spec["hvac"]),
                       "rooms": [{"id":"r", "type":"bedroom","area_m2":16}]})["ac_rooms"] == []
    _, spec = brief("ไม่ติดแอร์", "ติดแอร์เฉพาะห้องนอน", "ไฟฟ้า 3 เฟส", "ไฟฟ้า 1 เฟส")
    assert _unwrap_section(spec["hvac"])["ac_target_rooms"] == ["bedroom"]
    assert _unwrap_section(spec["electrical"])["phases"] == 1
    _, spec = brief("หลังคาโมเดิร์นซ่อนหลังคา", "หลังคาทรงจั่ว")
    roof = _unwrap_section(spec["roof"])
    assert roof["type"] == "gable_roof" and not roof.get("parapet")
    state, spec = brief("หลังคาปั้นหยา โรงรถหลังคาแบน")
    assert _unwrap_section(spec["roof"])["type"] == "hip_roof"
    assert "carport_roof_style" in state.unresolved
    state, _ = brief("โรงรถหลังคาแบน", "ยกเลิกหลังคาโรงรถแบน")
    assert "carport_roof_style" not in state.unresolved


def test_wet_room_and_opening_identity():
    base = {"opening_type":"door","opening_subtype":"single_swing","width_m":0.9,"height_m":2.05}
    rows = classify_openings([base,dict(base, connects_to_room_id="b")], [{"id":"b","type":"bathroom"}])
    keys = list(map(opening_schedule_type, rows))
    assert opening_marks(keys) == opening_marks(keys[::-1])
    assert len(opening_marks(keys)) == 2 and not keys[0].wet_room and keys[1].wet_room
    assert opening_schedule_type(dict(base, width_mm=900)) == keys[0]


def test_individual_rating_after_cache():
    snapshot = {"catalog_presentation":{"data":{"btu":12000}}}
    assert not _rating_mismatch({"required_rating":{"btu":12000}}, snapshot)
    assert _rating_mismatch({"required_rating":{"btu":9000}}, snapshot)
    assert _rating_mismatch({"required_rating":{"power_w":180}}, snapshot)
    with pytest.raises(ValueError):
        _pending_electrical({"discipline":"electrical"}, "ไม่ทราบแหล่งปริมาณ")
    held = _pending_electrical({"discipline":"electrical","quantity_evidence_id":"q1"}, "รอราคา")
    assert "unit_price_thb" not in held and held["price_status"] == "UNPRICED"
    assert len(pending_electrical({"preliminary_boq_parameter_register":[held]})) == 1


@pytest.mark.parametrize("house", ["T1","T2","T3","T4","T5","T6"])
def test_archived_rates_do_not_get_taxed_twice(house):
    rows = json.loads(Path(__file__).with_name("phase14_tax_basis.json").read_text(encoding="utf8"))
    disciplines = dict(ARCH="architecture",CONC="civil",ELEC="electrical",DW="door_window",SAN="sanitary")
    items = []
    for key, section, kind, qty, unit, rate, total, basis in rows:
        if key != house or rate is None:
            continue
        items.append(dict(section=kind,description="รายการทดสอบ",discipline=disciplines[section],
                          quantity=qty,unit=unit,unit_price_thb=rate,total_price_thb=total,
                          price_snapshot={"source_meta":{"vat_basis":basis}}))
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    detail = [x for x in items if x["discipline"]=="electrical"]
    caches = add_thai_boq_forms(wb,title="ตรวจฐานภาษี",
        header=dict(project_name="ทดสอบ", project_code=house, generated_at="2026-12-12"),
        items=detail,all_items=items,rooms={},measured=[],whole_house=False)
    def check(group, book, cache, sheet):
        buf = io.BytesIO()
        book.save(buf)
        data = cache_formula_results(buf.getvalue(),cache)
        read = openpyxl.load_workbook(io.BytesIO(data),data_only=True)
        amounts = {r[1]:r[4] for r in read[sheet].values}
        included = sum(Decimal(str(x["total_price_thb"])) for x in group
                       if x["price_snapshot"]["source_meta"]["vat_basis"]=="VAT_INCLUDED")
        total = sum(Decimal(str(x["total_price_thb"])) for x in group)
        vat = ((total-included)*Decimal("0.07")).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
        assert amounts["ภาษีมูลค่าเพิ่ม (VAT)"] == float(vat)
        assert additional_vat(total,included_amount(group)) == float(vat)
        assert amounts["ยอดที่รวมภาษีแล้วก่อนคูณตัวคูณ"] == float(included)
        for tab, cells in cache.items():
            for ref,val in cells.items():
                assert read[tab][ref].value == pytest.approx(val,abs=0.00001,rel=0)
        read.close()
    check(detail,wb,caches,PR5)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    caches = add_thai_boq_forms(wb,title="ตรวจฐานภาษี",
        header=dict(project_name="ทดสอบ",project_code=house,generated_at="2026-12-12"),
        items=[x for x in items if x["discipline"]=="architecture"],all_items=items,
        rooms={},measured=[],whole_house=True)
    check(items,wb,caches,HOUSE)

def test_pipe_measurements_are_not_purchasing_quantities():
    from app.services.generators.boq_generator import _route_sheet
    book = openpyxl.Workbook()
    book.active.title = "metadata"
    pipe = dict(system="drain",floor=1,material="PVC",diameter_mm=50,slope="1:100",length_m=2.1)
    xy = dict(pipe,segment_id="a",length_basis="plan_projection_only")
    xyz = dict(pipe,segment_id="b",length_basis="source_xyz_centerline")
    _route_sheet(book,dict(model_hash="local", rows=[xy,xyz]))
    stream = io.BytesIO()
    book.save(stream)
    sheet = openpyxl.load_workbook(io.BytesIO(stream.getvalue()))["แนวท่อรอตรวจ"]
    assert (sheet["F5"].value, sheet["G5"].value) == (2.1,None)
    assert (sheet["F6"].value, sheet["G6"].value) == (None,2.1)
    assert "ไม่รวมในราคา" in sheet["A1"].value
    with pytest.raises(ValueError):
        _route_sheet(book,dict(model_hash="local", rows=[xy,xy]))


def test_ceiling_register_has_reference_and_material_name():
    import pymupdf
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A3, landscape
    from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
    out = io.BytesIO()
    size = landscape(A3)
    page = Canvas(out, pagesize=size)
    page.drawString(40,40,"E3")
    LightingRCPGenerator()._draw_ceiling_material_register(
        page,size,{"CLG-KNAUF-CONCEALED-STD-9":"CF1"}, "LOCAL-QA-0001")
    page.save()
    with pymupdf.open(stream=out.getvalue(),filetype="pdf") as pdf:
        text = pdf[-1].get_text()
        assert len(pdf) == 2 and "REF" in text and "CF1" in text
        assert "CLG-KNAUF" not in text and "ยิปซัม" in text


def test_only_pending_electrical_export():
    import asyncio
    from app.services.generators.boq_generator import BOQGenerator
    from app.services.generators.base import GeneratorInput
    row = dict(discipline="electrical",quantity_evidence_id="circuit.1",section="branch_protection",
               quantity=1,unit="each",description="อุปกรณ์ป้องกัน RCBO 30mA วงจร C-01")
    record = _pending_electrical(row,"รอราคา")
    data = GeneratorInput(project_id=uuid4(),project_name="ตรวจเอกสาร",project_code="QA",
                          design_run_id=uuid4(),spec_version=1,spec_id=uuid4(),export_id=uuid4(),
                          spec_json={"preliminary_boq_parameter_register":[record]},
                          calc_results={}, rooms=[],boq_items=[])
    result = asyncio.run(BOQGenerator("BOQ-ELEC").generate(data))
    wb = openpyxl.load_workbook(io.BytesIO(result.content),data_only=True)
    assert wb["BOQ-ELEC"].sheet_state == "hidden"
    cells = list(wb[PR4].values)
    line = next(r for r in cells if "RCBO" in str(r[1]))
    assert line[2] == 1 and "รอ" in line[9] and line[8] == 0
    assert not any("MCB" in str(r) for r in cells)
