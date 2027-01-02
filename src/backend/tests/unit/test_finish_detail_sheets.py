"""Independent readback for room finish plans and elevations in the A-11 attachment."""
import io
from types import SimpleNamespace

import pymupdf
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.finish_detail_sheets import draw_finish_sheets, finish_register
from app.services.generators.general_requirements_sheet import (
    ASSUMED, DRAWN, NOTES, OPEN, draw_requirement_sheets, requirement_sections,
)


def _geometry():
    g = {"rooms": [], "boundaries": [], "walls": [], "openings": [], "floors": [{"floor_number": 1, "id": "f"}]}
    for k, y in enumerate((0, 3)):
        room = {"id": str(k), "floor_id": "f", "room_type": "kitchen", "room_code": f"K-{k}"}
        g["rooms"].append(room)
        ring = [(0, y), (4, y), (4, y + 3), (0, y + 3)]
        for i, (x0, y0) in enumerate(ring):
            x1, y1 = ring[(i + 1) % 4]
            g["boundaries"].insert(0, {"room_id": room["id"], "vertex_order": i, "x_m": x0, "y_m": y0})
            g["walls"].insert(0, {"room_id": room["id"], "id": f"{k}-{i}", "height_m": 3.2, "thickness_m": .15,
                                  "segment_order": i, "start_x_m": x0, "start_y_m": y0, "end_x_m": x1, "end_y_m": y1})
    g["openings"] = [
        {"id": "door", "wall_segment_id": "0-2", "position_along_wall_m": .4, "width_m": .9,
         "height_m": 2.1, "connects_to_room_id": "1"},
        {"id": "port", "wall_segment_id": "1-1", "position_along_wall_m": .8, "width_m": 1.2,
         "sill_height_m": .9, "height_m": 1.2, "opening_subtype": "fixed_circular_infill"},
    ]
    return g


def test_no_grid_from_use_code_or_unrecognised_material():
    for choices in ({}, {"FL2": "FL2"}, {"FL2": "FLOOR-OTHER"}):
        rows = finish_register(_geometry(), {"architecture": {"floor_material_by_use": choices}}, [])
        assert len(rows) == 2 and all(row["module"] is None and row["use"] == "FL2" for row in rows)
    assert not finish_register({}, {}, [])


def test_material_grid_and_two_sides_of_the_same_opening_are_bound_to_a11_pages():
    spec = {"architecture": {"floor_material_by_use": {"FL2": "FLOOR-PORCELAIN-12X24-R10"}}}
    rows = finish_register(_geometry(), spec, [{"id": "door", "number": "D101"}, {"id": "port", "number": "W110"}])
    assert rows[0]["module"] == (304.8, 609.6)
    assert rows[0]["faces"][2]["cuts"][0]["x"] == 400
    assert rows[1]["faces"][0]["cuts"][0]["x"] == 2700
    assert rows[1]["faces"][1]["cuts"][0]["circular"]
    buf = io.BytesIO()
    size = landscape(A3)
    c = Canvas(buf, pagesize=size)
    c.drawString(20, 20, "Existing sheet")
    pages = draw_finish_sheets(c, size, "ref", rows, project_name="Test", project_code="T", first_page=2)
    c.save()
    assert [p["page"] for p in pages] == [2, 3, 4]
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        assert len(doc) == 4
        assert "FLOOR-PORCELAIN-12X24-R10" in doc[1].get_text()
        for p in (doc[2], doc[3]):
            assert "D101" in p.get_text() and "Engineering HOLD" in p.get_text()
        assert "W110" in doc[3].get_text()
        assert any(sum(item[0] == "c" for item in path["items"]) == 4 for path in doc[3].get_drawings())


def _requirement_house():
    route = {"route_type": "drainage", "material": "PVC", "source_route_id": "DRAIN-01"}
    return SimpleNamespace(
        dxf_composition=SimpleNamespace(routes=[
            SimpleNamespace(**route, diameter_mm=50.0, slope_percent=2.0),
            SimpleNamespace(**route, diameter_mm=100.0, slope_percent=1.0)]),
        spec_json={"architecture_geometry": _geometry(), "wall_type": {"value": "brick_plaster"},
                   # A general default that no drawing uses. It must not reach the sheet.
                   "electrical": {"wire.size_main": {"value": 987}},
                   "boq_budget": {"items": [{"ref": "DRAIN-01", "code": "SAN-PVC-2", "name": "pipe", "basis": "-",
                                             "source": "Thai Pipe PVC 2in Class 8.5"}]}},
        calc_results={"civil": {"civil_v2": {
            "profile": {"materials": {"concrete_grade_ksc": 240, "fc_mpa": 23.536, "main_rebar_grade": "SD40",
                                      "fy_main_mpa": 390, "tie_rebar_grade": "SR24", "fy_tie_mpa": 235},
                        "covers_mm": {"slab": 25, "footing_earth": 75},
                        "soil": {"allowable_bearing_kpa": 50, "soil_test_required": True}},
            "foundations": [{"pile_count": 2, "pile_safe_load_kn": 152.2}, {"pile_count": 3, "pile_safe_load_kn": 152.2}]}},
            "boq": {"items": [{"quantity_evidence_id": "boq.floor_finish.0",
                               "description": "วัสดุปูพื้น FL2 · กระเบื้องพอร์ซเลน 12x24 นิ้ว กันลื่น R10"}]}})


def test_general_requirements_take_the_run_values_and_leave_unknown_ones_open():
    sections = requirement_sections(_requirement_house(), [{"code": "D01", "spec_th": "บานไม้"}, {"code": "D02", "spec_th": "บานไม้"}])
    rows = {r[0]: r[1:3] for s in sections for r in s["rows"]}
    assert rows["ระยะหุ้ม ฐานรากที่หล่อติดดิน"] == ("75 มม.", ASSUMED)
    assert rows["เสาเข็ม"][0].startswith("5 ต้น รับน้ำหนักต้นละ 152.2 kN")
    assert rows["พื้น FL2"] == ("กระเบื้องพอร์ซเลน 12x24 นิ้ว กันลื่น R10", ASSUMED)
    assert rows["บาน D01, D02"] == ("บานไม้", ASSUMED)
    assert rows["ท่อน้ำทิ้งและโสโครก"] == ("PVC DN 50, 100 มม. ความลาด 1, 2%", DRAWN)
    assert rows["ชั้นคุณภาพท่อ"] == ("แบบยังไม่กำหนด BOQ เทียบราคาจาก PVC Class 8.5", OPEN)
    # Nothing was calculated for these, so the sheet says so instead of printing a usual value.
    assert rows["งานไฟฟ้า"][1] == rows["ทดสอบแรงดันและรั่วซึม"][1] == rows["ส่วนผสม ทดสอบ บ่ม และถอดแบบ"][1] == OPEN
    assert "987" not in str(sections) and "มอก." not in str(sections) and "ACI" not in str(sections)
    empty = SimpleNamespace(dxf_composition=None, spec_json={}, calc_results={})
    assert requirement_sections(empty, []) == []


def test_every_requirement_is_printed_once_at_the_same_size_across_pages():
    long = "ข้อความยาวที่ไม่มีเว้นวรรคเลยเพื่อทดสอบการขึ้นบรรทัดใหม่ในคอลัมน์" * 2
    sections = [{"title": f"{n} หมวด", "rows": [(f"เรื่อง {n}-{i}", long if i % 9 == 0 else f"ค่า {n}-{i}", ASSUMED, "REBAR-SCHEDULE, C4")
                                                  for i in range(60)]} for n in (1, 2)]
    buf, size = io.BytesIO(), landscape(A3)
    c = Canvas(buf, pagesize=size)
    c.drawString(20, 20, "Existing sheet")
    pages = draw_requirement_sheets(c, size, "ref", sections, first_page=2, project_name="Test", project_code="T")
    c.save()
    assert [r["item"] for p in pages for r in p["rows"]] == [r[0] for s in sections for r in s["rows"]]
    with pymupdf.open(stream=buf.getvalue(), filetype="pdf") as doc:
        assert [p["page"] for p in pages] == list(range(2, len(doc) + 1)) and len(pages) > 1
        text = {p["page"]: "".join(doc[p["page"] - 1].get_text().split()) for p in pages}
        for p in pages:
            assert all("".join(r[key].split()) in text[p["page"]] for r in p["rows"] for key in ("item", "text"))
            assert f"A-11/{p['page']}" in text[p["page"]]
        assert all(sum("".join(note.split()) in t for t in text.values()) == 1 for note in NOTES)
