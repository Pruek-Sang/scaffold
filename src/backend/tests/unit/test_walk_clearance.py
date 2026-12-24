"""B14A: clear way through furnished rooms, measured on two rooms of 3 x 3 m side by side."""

from __future__ import annotations

import pytest
from shapely.geometry import Polygon, box

from app.services.calculators.walk_clearance import walk_clearance
from app.services.generators.arch_furniture_layout import build_room_furniture_layout
from app.services.generators.floor_plan_references import furniture_gaps, walk_note


def _wall(key: str, a: tuple[float, float], b: tuple[float, float]) -> dict:
    return {"id": key, "floor_id": "f1", "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0], "end_y_m": b[1],
            "thickness_m": 0.1}


def _door(key: str, wall: str, at: float, width: float, subtype: str = "single_swing") -> dict:
    return {"id": key, "wall_segment_id": wall, "opening_type": "door", "opening_subtype": subtype,
            "position_along_wall_m": at, "width_m": width}


def _house(far_type: str = "bedroom") -> dict:
    """The entry is 1.0 m wide in the left wall. A door of 0.9 m leads on to the second room."""
    rings = {"a": [(0, 0), (3, 0), (3, 3), (0, 3)], "b": [(3, 0), (6, 0), (6, 3), (3, 3)]}
    return {
        "floors": [{"id": "f1", "floor_number": 1}],
        "rooms": [{"id": "a", "name": "Hall", "room_type": "hallway", "floor_id": "f1"},
                  {"id": "b", "name": "Far", "room_type": far_type, "floor_id": "f1"}],
        "boundaries": [{"room_id": key, "vertex_order": i, "x_m": x, "y_m": y}
                       for key, ring in rings.items() for i, (x, y) in enumerate(ring)],
        "walls": [_wall("left", (0, 0), (0, 3)), _wall("middle", (3, 0), (3, 3)), _wall("right", (6, 0), (6, 3)),
                  _wall("bottom", (0, 0), (6, 0)), _wall("top", (0, 3), (6, 3))],
        "openings": [_door("entry", "left", 1.0, 1.0, "entry_single_swing"), _door("inner", "middle", 1.0, 0.9)],
        "ancillary_geometry": {},
    }


def _piece(category: str, x: float, y: float, width: float, depth: float) -> dict:
    return {"floor_id": "f1", "category": category, "name": category, "x_m": x, "y_m": y, "width_m": width,
            "depth_m": depth, "shape": "rect"}


def _widths(house: dict, *pieces: dict) -> dict[str, int]:
    return {row["room_id"]: row["clear_mm"] for row in walk_clearance(house, pieces)[1]}


def test_empty_rooms_are_as_wide_as_their_doors():
    assert _widths(_house()) == {"a": 1000, "b": 900}


def test_table_leaves_the_gap_to_the_wall():
    # Table top edge at 2.25 m and wall face at 2.95 m.
    rows = {row["room_id"]: row for row in walk_clearance(_house(), [_piece("dining_table", 1.0, 0.0, 1.0, 2.25)])[1]}
    assert (rows["a"]["clear_mm"], rows["b"]["clear_mm"]) == (1000, 700)
    assert {point[1] for point in rows["b"]["gap_mm"]} == {2250, 2950}
    assert set(rows["b"]["between"]) == {"ผนัง", "โต๊ะอาหาร"}
    assert walk_note(list(rows.values())) == "เดินได้หลังวางเครื่องเรือน แคบสุด 0.70 ม. ข้างโต๊ะอาหาร"
    assert [gap["room_id"] for gap in furniture_gaps(list(rows.values()))] == ["b"]


def test_blocked_room_is_named_and_flat_items_do_not_block():
    wall_to_wall = (1.0, 0.0, 1.0, 3.0)
    rows = walk_clearance(_house(), [_piece("sofa", *wall_to_wall)])[1]
    assert {row["room_id"]: row["clear_mm"] for row in rows} == {"a": 1000, "b": 0}
    assert walk_note(rows) == "ตรวจ: วางเครื่องเรือนแล้วเข้าไม่ถึง Far"
    assert _widths(_house(), _piece("shower_tray", *wall_to_wall)) == {"a": 1000, "b": 900}


def test_shower_zone_of_a_frozen_run_is_open_floor_and_the_toilet_is_not():
    def fixture(name: str, height: float, y: float, depth: float) -> dict:
        return {**_piece("sanitary_fixture", 1.0, y, 0.5, depth), "name": name, "height_m": height}

    zone = fixture("Shower zone L01-SHR-01", 0.01, 0.0, 3.0)
    assert _widths(_house(), zone) == {"a": 1000, "b": 900}
    # Toilet edge at 2.20 m and wall face at 2.95 m.
    rows = walk_clearance(_house(), [zone, fixture("Water closet L01-WC-01", 0.73, 0.0, 2.2)])[1]
    assert {row["room_id"]: row["clear_mm"] for row in rows} == {"a": 1000, "b": 750}
    assert walk_note(rows) == "เดินได้หลังวางเครื่องเรือน แคบสุด 0.75 ม. ข้างโถส้วม L01-WC-01"


def test_carport_is_crossed_but_not_listed_and_no_entry_gives_no_result():
    assert _widths(_house("parking")) == {"a": 1000}
    house = _house()
    house["openings"][0]["opening_subtype"] = "single_swing"
    assert walk_clearance(house, []) == {}
    assert walk_note([]) is None


@pytest.mark.parametrize(("width", "cars"), [(3.3, 1), (5.8, 2)])
def test_carport_shows_cars_of_an_ordinary_size(width, cars):
    pieces = build_room_furniture_layout(
        room_id="p", room_type="parking", x_m=2.0, y_m=3.0, width_m=width, depth_m=5.8)
    boxes = [box(p.x_m, p.y_m, p.x_m + p.width_m, p.y_m + p.depth_m) for p in pieces]
    assert len(boxes) == cars and all((p.width_m, p.depth_m) == (1.8, 4.7) for p in pieces)
    bay: Polygon = box(2.0, 3.0, 2.0 + width, 8.8)
    assert all(bay.contains(shape) for shape in boxes)
    if cars == 2:
        # Round the two stored origins independently, not the gap between them.
        gap = (width - 2 * 1.8) / 3
        left_x = round(2.0 + gap, 4)
        right_x = round(2.0 + width - gap - 1.8, 4)
        assert sorted(p.x_m for p in pieces) == [left_x, right_x]
        assert boxes[0].distance(boxes[1]) == pytest.approx(right_x - (left_x + 1.8))
