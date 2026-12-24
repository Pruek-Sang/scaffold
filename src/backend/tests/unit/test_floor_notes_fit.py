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
    "ผิวพื้นทุกห้องเป็นรายการเดียวใน BOQ ยังไม่เลือกวัสดุ",
    "ขั้นทางเข้าอ่านจากแบบ 3 มิติ ยังไม่มีใน BOQ",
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
