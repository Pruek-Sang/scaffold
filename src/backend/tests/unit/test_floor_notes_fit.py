"""Read back the complete FLR-SETTING-OUT notes in the original A3 sheet space."""

import io

import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.services.calculators.preliminary_ceiling_catalog import ceiling_target_fields
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator, _ceiling_note
from tests.unit.test_floor_plan_setting_out import _muji

NOTES = (
    "เดินได้หลังวางเครื่องเรือน แคบสุด 0.35 ม. ข้างShower zone L01-SHR-01",
    "ตรวจ: Living Room วางโซฟา 1.50 ม. ไม่ได้โดยไม่ขวางทาง",
    "รถสมมติ 1.80×4.70 ม. ห่างผนังหรือเสา 0.48 ม.",
    "ตรวจ: เสา C-C2 ลอยใน Dining Room ห่างผนัง 125 มม.",
    "พื้นชั้นนี้ +0.500 ม. ห้องน้ำยังไม่กำหนดระดับลด",
    "พื้น FL1 แห้ง FL2 ใช้น้ำ FL3 รถ ยังไม่เลือกวัสดุ",
    "ขั้นทางเข้าอ่านจากแบบ 3 มิติ ราคาดูงบทั้งหลัง",
)


def test_ceiling_note_compares_each_room_with_its_lowest_finish():
    finish = {"height_above_floor_mm": 2700, "beam_drops": [
        {"height_above_floor_mm": 2601}, {"height_above_floor_mm": 2501},
    ]}
    living = {"room_id": "L", "room_type": "living_room", "target_m": 2.7,
              **ceiling_target_fields(finish, 2.7)}
    upper = {"room_id": "B", "room_type": "bedroom", "target_m": 2.8,
             **ceiling_target_fields({"height_above_floor_mm": 2800}, 2.8)}
    parking = {"room_id": "P", "room_type": "parking", "target_m": 3, "modeled_height_m": 3}
    assert living["status"] == "MODELED_BELOW_TARGET" and living["minimum_finish_height_m"] == 2.501
    assert upper["status"] == "MODELED_TARGET_REACHED"
    assert _ceiling_note([living, parking, upper], {"L", "P"}) == "ฝ้าหลัก 2.70 ม. เป้า 2.70 ม. ใต้คาน 2.501 ม. ต่ำกว่าเป้า"
    assert _ceiling_note([living, upper], {"B"}) == "ฝ้าหลัก 2.80 ม. เป้า 2.80 ม."
    assert _ceiling_note([parking], {"P"}) is None
    assert ceiling_target_fields(finish, 2.5)["status"] == "MODELED_TARGET_REACHED"
    assert ceiling_target_fields(None, 2.7)["status"] == "NEEDS_EVIDENCE"
    assert ceiling_target_fields(finish, None)["status"] == "NEEDS_EVIDENCE"
    incomplete = {**finish, "beam_drops": [{"height_above_floor_mm": None}]}
    assert ceiling_target_fields(incomplete, 2.7)["status"] == "NEEDS_EVIDENCE"
    assert _ceiling_note([{**upper, "target_m": float("nan")}], {"B"}) == "ฝ้าหลัก 2.80 ม."
    assert _ceiling_note([{**upper, "modeled_height_m": True}], {"B"}) is None


@pytest.mark.parametrize(("extra_count", "table_edge_mm"), [(0, 189.57), (7, 198.46)])
def test_wrapped_walk_and_entry_fit_the_measured_muji_sheet(extra_count, table_edge_mm):
    # Last rule before and after recovering two 12.6 pt wraps on the left sheets.
    # Leave the 6 pt table gap, 34 mm index and the tip label of the north arrow.
    stream = io.BytesIO()
    page = canvas.Canvas(stream, pagesize=(420 * mm, 297 * mm))
    notes = [*NOTES, *(f"ตรวจเพิ่มเติมข้อ {i} ระยะทางเดินและระดับพื้นร่าง" for i in range(extra_count))]
    FloorPlanPDFGenerator._draw_floor_notes(
        page, notes, [],
        panel=(242 * mm, 51 * mm, 338 * mm, (297 - table_edge_mm) * mm - 6),
        below_plan=(16 * mm, 29 * mm, 236 * mm, 45 * mm),
        beside_scale=(115 * mm, 14 * mm, 236 * mm, 29 * mm),
        font_size=10.5,
    )
    page.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        assert len(pdf) == 1
        sheet = pdf[0]
        text = " ".join(sheet.get_text().split())
        for note in notes:
            assert note in text, note
        assert text.count("•") == len(notes)
        boxes = []
        for block in sheet.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    assert span["size"] >= 10.0
                    rect = pymupdf.Rect(span["bbox"])
                    assert any(zone.contains(rect) for zone in (
                        pymupdf.Rect(241.99 * mm, table_edge_mm * mm + 6.0, 338.01 * mm, 246 * mm),
                        pymupdf.Rect(15.99 * mm, 252 * mm, 236.01 * mm, 268 * mm),
                        pymupdf.Rect(114.99 * mm, 268 * mm, 236.01 * mm, 283 * mm),
                    )), span
                    assert not any(rect.intersects(previous) for previous in boxes)
                    boxes.append(rect)
        assert any(rect.x0 < 240 * mm for rect in boxes) == bool(extra_count)


@pytest.mark.asyncio
async def test_floor_generator_preserves_every_record_note_and_index(monkeypatch):
    source = _muji()
    original = FloorPlanPDFGenerator._plan_outside
    added = [f"ข้อ {number} ตรวจระยะช่องเปิดและทางเดินตามแบบ" for number in range(1, 10)]

    def busy_floor(*args, **kwargs):
        outside = original(*args, **kwargs)
        outside.notes.extend([*added, NOTES[-1]])
        return outside

    monkeypatch.setattr(FloorPlanPDFGenerator, "_plan_outside", staticmethod(busy_floor))
    result = await FloorPlanPDFGenerator().generate(source)
    record, = result.metadata["setting_out"]
    assert record["notes"][-10:] == [*added, NOTES[-1]]
    assert result.metadata["drawing_scales"] == [75]
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert len(pdf) == 1
        text = " ".join(pdf[0].get_text().split())
        for note in record["notes"] + record["sheet_index"]:
            assert note in text, note
        assert "ROOM AREA" in text and "OPENING SCHEDULE" in text and "W07" in text


def test_ground_living_room_aims_higher_and_leaves_other_rooms_alone():
    from app.services.hip_preliminary import living_target

    house = {"floors": [{"id": "G", "floor_number": 1}, {"id": "U", "floor_number": 2}],
             "rooms": [{"floor_id": "G", "room_type": "living_room"}, {"floor_id": "U", "room_type": "bedroom"}]}
    assert living_target(house, {"living_room": 2.70, "bedroom": 2.70}) == {"living_room": 2.80}
    assert living_target(house, {}) == {"living_room": 2.80}
    assert living_target(house, {"living_room": 2.90}) == {}
    house["rooms"].append({"floor_id": "U", "room_type": "living_room"})
    assert living_target(house, {"living_room": 2.70}) == {}


def test_no_space_cannot_silently_drop_a_record_note():
    empty = (0.0, 0.0, 96 * mm, 0.0)
    with pytest.raises(ValueError, match="FLR-SETTING-OUT"):
        FloorPlanPDFGenerator._draw_floor_notes(
            canvas.Canvas(io.BytesIO()), NOTES, [], panel=empty, below_plan=empty, beside_scale=empty, font_size=10.5,
        )


@pytest.mark.parametrize("column_notes", [0, 2], ids=["clear", "columns"])
def test_muji_legend_keeps_the_final_field_check_at_print_size(column_notes):
    # Measured free bands below the two MUJI schedules, plan and beside the scale.
    notes = [
        "เดินได้หลังวางเครื่องเรือน แคบสุด 0.90 ม. ที่ช่องผนังหรือประตู",
        NOTES[1], NOTES[2], "พื้นชั้นนี้ +0.500 ม. ระดับลดห้องน้ำดูแบบขยาย PIPE-LAYOUT",
        "พื้น FL1 แห้ง FL2 ใช้น้ำ FL3 รถ ดูวัสดุใน BOQ-ARCH", NOTES[-1],
        # Larger columns add these two, and reading order alone leaves no row for the last legend items.
        *("ตรวจ: Kitchen Counter ในแบบ 3 มิติซ้อนเสา C-B3", "ตรวจ: Basin L01-LAV-01 ในแบบ 3 มิติซ้อนเสา C-C3")[:column_notes],
    ]
    extra = [
        "เส้นทึบหนา: ผนัง", "เส้นประเทา: ขอบเขตพื้นที่เปิดโล่งไม่มีผนังกั้น",
        "สี่เหลี่ยมทึบ: เสาโครงสร้าง", "เลขมี mm วัดกึ่งกลางผนัง", "เลขรอบนอกไม่มีหน่วย: มม. ถึงแนวเสาและขอบช่อง",
        "เครื่องเรือนขนาดสมมติ (ม.): เตียง 1.80×2.00 เก้าอี้เดี่ยว 0.85×0.85 โต๊ะอาหาร 0.90×1.50",
        "SL ระดับชั้นอ้างอิง (ม.) ไม่รวมพื้นลด", "ฝ้าหลัก 2.80 ม. เป้า 2.80 ม. ใต้คาน 2.645 ม. ต่ำกว่าเป้า",
        "ที่จอดรถ · เป้าฝ้า 2.80 ม. · ช่องเปิดต่ำสุด 2.80 ม.", "ตรวจสอบแนวเสา ระยะร่น และระดับพื้นก่อนเริ่มก่อสร้าง",
    ]
    stream = io.BytesIO()
    page = canvas.Canvas(stream, pagesize=(420 * mm, 297 * mm))
    unprinted = FloorPlanPDFGenerator._draw_floor_notes(
        page, notes, extra, panel=(685.99, 144.57, 958.11, 260.73),
        below_plan=(45.36, 82.21, 668.97, 121.89), beside_scale=(324.65, 39.69, 668.97, 82.20),
        font_size=10.5,
    )
    page.save()
    assert unprinted == []
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        text = " ".join(pdf[0].get_text().split())
        for note in notes + extra:
            assert text.count(note) == 1, note
        spans = [s for b in pdf[0].get_text("dict")["blocks"] for line in b.get("lines", ()) for s in line["spans"]]
        assert all(s["size"] >= 10 for s in spans)
        boxes = [pymupdf.Rect(s["bbox"]) for s in spans]
        assert not any(rect.intersects(other) for i, rect in enumerate(boxes) for other in boxes[:i])
        bands = [pymupdf.Rect(x0, 297 * mm - y1, x1, 297 * mm - y0) + (-.1, -.1, .1, .1) for x0, y0, x1, y1 in (
            (685.99, 144.57, 958.11, 260.73), (45.36, 82.21, 668.97, 121.89), (324.65, 39.69, 668.97, 82.20))]
        assert all(any(band.contains(rect) for band in bands) for rect in boxes)


def test_a_full_sheet_names_what_it_cannot_print_and_never_drops_a_required_note():
    page = canvas.Canvas(io.BytesIO(), pagesize=(420 * mm, 297 * mm))
    bands = {"panel": (685.99, 144.57, 958.11, 260.73), "below_plan": (45.36, 82.21, 668.97, 121.89),
             "beside_scale": (324.65, 39.69, 668.97, 82.20), "font_size": 10.5}
    notes = [f"{i:02d} ตรวจระยะช่องเปิดและทางเดินตามแบบก่อนเริ่มงาน" for i in range(40)]
    unprinted = FloorPlanPDFGenerator._draw_floor_notes(page, notes[:4], notes[4:], **bands)
    assert unprinted and set(unprinted) < set(notes[4:])
    with pytest.raises(ValueError, match="of 40 notes fit"):
        FloorPlanPDFGenerator._draw_floor_notes(page, notes, [], **bands)


def test_schedule_references_must_belong_to_the_room_and_run():
    from tests.helpers.run_consistency import _plan_schedule_rows

    drawn = {"A": {"floor": 1, "name": "Kitchen", "area_m2": 4.73},
             "B": {"floor": 1, "name": "Bathroom 1", "area_m2": 3.87}}
    geometry = {"floors": [{"floor_number": 1, "level_z_m": .5}],
                "walls": [{"room_id": "A", "wall_type_code": "wall_brick_150_nonbearing"}]}
    register = {"model_hash": "m", "wet_room_details": {
        "B": {"design_run_id": "run", "room_id": "B", "floor_number": 1, "model_hash": "m",
              "source_ref": "P04", "slab_drop_mm": 80, "layers": [{"material": "tile", "thickness_mm": 20}]},
    }}

    def read(refs, run="run"):
        return _plan_schedule_rows(drawn, geometry, {"floor_number": 1, "schedule_references": refs}, register, run)

    valid = {"A": ["SL +0.500", "W150"], "B": ["FFL +0.440"]}
    assert read(valid) == {("Kitchen · SL +0.500 · W150", "4.73"): 1, ("Bathroom 1 · FFL +0.440", "3.87"): 1}
    with pytest.raises(AssertionError):
        read(valid, "different-run")
    for refs in ({"B": ["W150"]}, {"A": ["SL +0.501"]}, {"C": ["W100"]}, {"A": ["W150", "W150"]},
                 {"B": ["SL +0.500"]}, {"A": ["unexpected"]}):
        with pytest.raises(AssertionError):
            read(refs)
