"""B13B: next-sheet index, ceiling codes and view arrows of the floor plan, and the set-out of each door on A-11."""

from types import SimpleNamespace

import pymupdf
import pytest
from openpyxl import Workbook

from app.services.generators.base import DXFSectionLineInput
from app.services.generators.floor_finish_codes import floor_code, floor_code_note, floor_code_rows, floor_code_sheet
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.floor_plan_references import index_entries, room_ceilings, section_view
from app.services.generators.opening_detail_sheets import set_out_text
from tests.helpers.floor_plan_marks import badge_gaps_mm
from tests.unit.test_opening_details import _house, _rows
from tests.unit.test_phase28i_ceiling_finish_source import _source


@pytest.mark.parametrize(("start", "end", "words", "look"), [
    ((0, 0), (10, 0), "looking_north", (0, 1)),
    ((0, 0), (10, 0), "looking_south", (0, -1)),
    ((5, 0), (5, 10), "looking_east", (1, 0)),
    ((5, 0), (5, 10), "looking_west", (-1, 0)),
    ((5, 0), (5, 10), "", (-1, 0)),
])
def test_section_arrow_points_the_way_the_section_is_viewed(start, end, words, look):
    assert section_view(start, end, words) == pytest.approx(look)


def test_index_names_only_sheets_the_floor_needs():
    bath, bed = SimpleNamespace(room_type="bathroom"), SimpleNamespace(room_type="bedroom")
    assert index_entries(["A-A", "B-B"], [bath, bed], stairs=True, elevations=True) == [
        "รูปตัด A-A: A6 แผ่น 1", "รูปตัด B-B: A6 แผ่น 2", "รูปด้าน: A2 แผ่นตามเลข",
        "ระยะตั้งบาน บันได: A-11", "ขยายห้องน้ำ: PIPE-LAYOUT"]
    assert index_entries([], [bed], stairs=False, elevations=False) == ["ระยะตั้งบาน: A-11"]


@pytest.mark.parametrize(("sections", "expected"), [
    (["B-B", "A-A"], ["รูปตัด A-A: A6 แผ่น 1", "รูปตัด B-B: A6 แผ่น 2"]),
    (["C-C", "A-A", "B-B"], [
        "รูปตัด A-A: A6 แผ่น 1", "รูปตัด B-B: A6 แผ่น 2", "รูปตัด C-C: A6 แผ่น 3",
    ]),
    (["C-C", "A-A"], ["รูปตัด A-A: A6 แผ่น 1", "รูปตัด C-C: A6 แผ่น 2"]),
], ids=["reversed", "three-sections", "non-contiguous"])
def test_index_numbers_sections_in_a6_order_after_room_swap(sections, expected):
    original = sections.copy()
    assert index_entries(sections, [], stairs=False, elevations=False) == [*expected, "ระยะตั้งบาน: A-11"]
    assert sections == original


def test_section_pages_follow_a6_when_the_run_holds_the_cuts_in_another_order():
    assert index_entries(["B-B", "C-C", "A-A"], [], stairs=False, elevations=False)[:3] == [
        "รูปตัด A-A: A6 แผ่น 1", "รูปตัด B-B: A6 แผ่น 2", "รูปตัด C-C: A6 แผ่น 3"]


def test_ceiling_code_matches_the_register_of_e3():
    source = _source()
    rooms = [room for floor in source.dxf_composition.floors for room in floor.rooms]
    key = str(rooms[0]["id"])
    assert set(room_ceilings(source).values()) == {"CF1 2.70"}
    source.spec_json["preliminary_ceiling_parameter_register"] = [
        {"room_id": key, "catalog_source": {"environment": "interior_humid"}}]
    assert room_ceilings(source)[key] == "CF1-M 2.70"
    rooms[0]["ceiling_finish"] = None
    assert room_ceilings(source)[key] == "ไม่มีข้อมูล"
    for room in rooms:
        room["ceiling_finish"] = None
    assert room_ceilings(source) == {}


@pytest.mark.asyncio
async def test_plan_prints_ceilings_and_the_index():
    source = _source()
    source.dxf_composition.section_lines = [DXFSectionLineInput(
        section_id="A-A", start_x_mm=-1000, start_y_mm=1500, end_x_mm=20000, end_y_mm=1500,
        view_direction="looking_north")]
    result = await FloorPlanPDFGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        for page, record in zip(pdf, result.metadata["setting_out"], strict=True):
            text = " ".join(page.get_text().split())
            assert "CF1 2.70" in text and "รูปตัด A-A: A6 แผ่น 1" in record["sheet_index"]
            assert all(line in text for line in record["sheet_index"] + record["notes"])


@pytest.mark.asyncio
async def test_a_section_badge_keeps_clear_of_the_grid_bubbles():
    for offset in (-200, 0, 200, 600):  # A cut near a grid line used to print its badge on the bubble.
        source = _source()
        source.dxf_composition.section_lines = [DXFSectionLineInput(
            section_id="A-A", start_x_mm=-1000, start_y_mm=1500, end_x_mm=20000, end_y_mm=1500,
            view_direction="looking_north")]
        ancillary = source.spec_json.setdefault("architecture_geometry", {}).setdefault("ancillary_geometry", {})
        ancillary["structural_grids_v2"] = [
            {"axis_direction": "Y", "axis_label": label, "position_m": y}
            for label, y in (("1", 0.0), ("2", (1500 + offset) / 1000), ("3", 3.0))]
        result = await FloorPlanPDFGenerator().generate(source)
        with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
            for page in pdf:
                bubbles, badges, gap = badge_gaps_mm(page)
                assert (bubbles, badges) == (3, 2) and gap >= 1.0, (offset, bubbles, badges, gap)


def test_set_out_is_the_nearer_jamb_from_a_wall_centreline():
    geometry = _house()
    # The 0.9 m door stands 1.0 m from the wall at the left and 2.1 m from the one at the right.
    door = _rows(geometry)["door"]
    assert door["set_out"] == {"offset_mm": 1000, "from_mm": (0.0, 3000.0), "to_mm": (1000.0, 3000.0), "side": "left"}
    assert set_out_text(door) == "ซ้าย 1000"
    geometry["openings"][0]["position_along_wall_m"] = 2.9
    moved = _rows(geometry)["door"]
    assert moved["set_out"]["offset_mm"] == 200 and set_out_text(moved) == "ขวา 200"


def test_set_out_reads_the_same_from_a_wall_drawn_the_other_way():
    geometry = _house()
    wall = next(row for row in geometry["walls"] if row["id"] == "hall-0")
    wall.update(start_x_m=wall["end_x_m"], end_x_m=wall["start_x_m"])
    geometry["openings"][0]["position_along_wall_m"] = 2.1
    place = _rows(geometry)["door"]["set_out"]
    assert (place["offset_mm"], place["side"], place["to_mm"]) == (1000, "left", (1000.0, 3000.0))


def test_floor_codes_follow_the_use_of_the_room():
    assert [floor_code(kind) for kind in ("bedroom", "Kitchen", "bathroom", "utility_room", "parking", "terrace", "", None)] == [
        "FL1", "FL2", "FL2", "FL2", "FL3", "FL4", None, None]
    assert floor_code_note(["parking", "bedroom", "bathroom"]) == "พื้น FL1 แห้ง FL2 ใช้น้ำ FL3 รถ ยังไม่เลือกวัสดุ"
    assert floor_code_note([None, ""]) is None


def test_floor_code_sheet_lists_each_room_once_with_the_billed_area():
    rooms = [{"id": "b", "name": "Bathroom 1", "room_type": "bathroom", "floor_number": 1},
             {"id": "a", "name": "Bedroom 1", "room_type": "bedroom", "floor_number": 1},
             {"id": "c", "name": "Store", "floor_number": 2}]
    items = [{"section": "floor_finish", "quantity_trace": {"a": 12.13}},
             {"section": "floor_finish", "quantity_trace": {"b": 4.06}},
             {"section": "ceiling_finish", "quantity_trace": {"a": 99}}]
    rows = floor_code_rows(rooms, items)
    assert [(row["room_id"], row["code"], row["boq_m2"]) for row in rows] == [
        ("a", "FL1", 12.13), ("b", "FL2", 4.06), ("c", None, None)]
    book = Workbook()
    floor_code_sheet(book, rows, {"a": "ห้องนอน 1 (ชั้น 1)"})
    values = list(book["รหัสพื้นรายห้อง"].iter_rows(min_row=3, values_only=True))
    assert values[0][:4] == (1, "ห้องนอน 1 (ชั้น 1)", "FL1", 12.13) and "กันลื่น" in values[1][4]
    # A room of unknown use keeps its row and asks for the use instead of getting a code.
    assert values[2] == (3, "Store", "–", "–", "ชนิดการใช้ห้อง")
    assert values[-2:] == [("", "ห้องแห้งในบ้าน", "FL1", 12.13, 1), ("", "ห้องที่ใช้น้ำ", "FL2", 4.06, 1)]
