"""B14B: furniture of real size, clear of doors, columns and the way through a room, and the origin of plot data."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely import union_all
from shapely.geometry import box

from app.services.generators.arch_furniture_layout import build_room_furniture_layout
from app.services.generators.floor_plan_references import car_space, furniture_problems, furniture_sizes
from app.services.generators.site_setting_out_sheet import site_source_rows


def _room(role, width, depth, doors=(), windows=(), columns=(), x=2.0, y=3.0):
    return build_room_furniture_layout(
        room_id="r", room_type=role, x_m=x, y_m=y, width_m=width, depth_m=depth, door_sweeps_m=doors,
        low_window_clearances_m=windows, columns_m=columns)


def _box(piece):
    return box(piece.x_m, piece.y_m, piece.x_m + piece.width_m, piece.y_m + piece.depth_m)


def _row(piece):
    return dict(vars(piece))


# A 0.90 m door in the middle of the front wall, with a square metre of floor kept free.
DOOR = box(3.55, 2.9, 4.45, 3.95)


def test_bed_has_a_real_size_and_its_head_against_a_wall():
    pieces = _room("bedroom", 4.0, 4.0, [DOOR])
    bed, = [p for p in pieces if p.category == "bed"]
    assert sorted((bed.width_m, bed.depth_m)) == [1.8, 2.0]
    head, = [p for p in pieces if p.category == "headboard"]
    # The room outline runs on wall centres: 75 mm of wall and 25 mm of air.
    gaps = [head.x_m - 2.0, 6.0 - head.x_m - head.width_m, head.y_m - 3.0, 7.0 - head.y_m - head.depth_m]
    assert min(gaps) == pytest.approx(0.1)
    assert sum(p.category == "nightstand" for p in pieces) == 2
    assert not any(_box(p).intersects(DOOR) for p in pieces)


def test_bed_becomes_smaller_before_a_person_is_shut_out():
    # 2.4 m between wall centres leaves 2.25 m of floor: 1.5 m of bed and 0.6 m on one side.
    bed, = [p for p in _room("bedroom", 2.4, 4.0, [box(2.1, 2.9, 3.0, 3.8)]) if p.category == "bed"]
    assert sorted((bed.width_m, bed.depth_m)) == [1.5, 2.0]
    assert _room("bedroom", 2.0, 2.0) == []


@pytest.mark.parametrize("role", ["bedroom", "living_room", "dining_room"])
def test_every_door_stays_joined_for_a_person_of_800_mm(role):
    doors = [DOOR, box(3.55, 6.05, 4.45, 7.1), box(1.9, 4.5, 2.9, 5.4)]
    pieces = _room(role, 4.0, 4.0, doors)
    assert pieces
    floor = box(2.075, 3.075, 5.925, 6.925).difference(union_all([_box(p) for p in pieces])).buffer(-0.399)
    parts = [part for part in getattr(floor, "geoms", [floor]) if all(part.intersects(door) for door in doors)]
    assert parts


def test_sofa_stands_clear_of_a_column():
    free, = [p for p in _room("living_room", 4.0, 4.0, [DOOR]) if p.category == "sofa"]
    assert sorted((free.width_m, free.depth_m)) == [0.85, 2.1]
    middle = _box(free).centroid
    column = box(middle.x - 0.125, middle.y - 0.125, middle.x + 0.125, middle.y + 0.125)
    pieces = _room("living_room", 4.0, 4.0, [DOOR], columns=[column])
    assert any(p.category == "sofa" for p in pieces) and not any(_box(p).intersects(column) for p in pieces)


def test_mirrored_room_mirrors_its_furniture():
    # The door stands off the middle, so no two places are equal.
    left = _room("bedroom", 4.0, 3.5, [box(2.2, 2.9, 3.1, 3.95)], x=2.0)
    right = _room("bedroom", 4.0, 3.5, [box(-3.1, 2.9, -2.2, 3.95)], x=-6.0)
    want = sorted((round(-p.x_m - p.width_m, 2), round(p.y_m, 2), p.category) for p in left)
    assert sorted((round(p.x_m, 2), round(p.y_m, 2), p.category) for p in right) == want


def test_plan_names_sizes_small_rooms_and_columns_inside_furniture():
    living = SimpleNamespace(room_id="r", room_type="living_room", name="Living Room")
    chair = {"room_id": "r", "category": "sofa", "name": "Armchair", "x_m": 1.0, "y_m": 1.0, "width_m": 0.85, "depth_m": 0.85}
    assert furniture_sizes([chair]) == "เครื่องเรือนขนาดสมมติ (ม.): เก้าอี้เดี่ยว 0.85×0.85"
    assert furniture_problems([living], [chair]) == ["ตรวจ: Living Room วางโซฟา 1.50 ม. ไม่ได้โดยไม่ขวางทาง"]
    sofa = {**chair, "name": "Sofa", "width_m": 2.1}
    assert furniture_problems([living], [sofa], [("C-B2", box(900, 900, 1100, 1100))]) == [
        "ตรวจ: Sofa ในแบบ 3 มิติซ้อนเสา C-B2"]
    assert furniture_problems([living], [sofa]) == [] and furniture_sizes([]) is None


def test_space_beside_the_cars():
    bay = SimpleNamespace(room_id="p", room_type="parking", x=0.0, y=0.0, width=5.8, length=5.8)
    wall = {"start_x_mm": 5800.0, "start_y_mm": 0.0, "end_x_mm": 5800.0, "end_y_mm": 5800.0, "thickness_mm": 150.0}
    # 5.80 less two cars leaves 2.20 in three equal parts, less half a wall on one side.
    assert car_space([bay], [wall], []) == "รถสมมติ 1.80×4.70 ม. ห่างผนังหรือเสา 0.66 ม. ระหว่างรถ 0.73 ม."
    assert car_space([SimpleNamespace(**{**vars(bay), "room_type": "kitchen"})], [wall], []) is None


def test_plot_data_names_its_origin_and_never_invents_a_survey():
    site = SimpleNamespace(road_frontages=[{"road_width_m": 6.0, "source_status": "derived_preliminary"}])
    spec = {"site": {"plot_width_m": {"value": 16, "source": "user"}, "plot_depth_m": {"value": 22, "source": "engineer"},
                     "front_orientation": {"value": "south", "source": "system_default"}, "north_direction": 15}}
    rows = {name: (value, origin) for name, value, origin in site_source_rows(spec, site, [0, 0, 16000, 22000])}
    assert rows["แนวเขต"] == ("16.00 × 22.00 ม.", "ผู้ใช้กรอก / วิศวกรระบุ")
    assert rows["ทิศหน้าบ้าน"] == ("ใต้", "ค่าร่าง")
    assert rows["มุมทิศเหนือ"] == ("15°", "รับค่าแล้ว ยังไม่ใช้หมุนแบบ")
    assert rows["ถนนหน้าแปลง"] == ("6.00 ม.", "ค่าสมมติ")
    assert rows["ระดับดินจริง"] == ("–", "ยังไม่มีผลรังวัด")
    # The Run fills in a side when the Brief names none. The sheet shows that side and calls it assumed.
    assumed = {name: (value, origin) for name, value, origin in site_source_rows(
        {"orientation": "south"}, site, [0, 0, 16000, 22000])}
    assert assumed["ทิศหน้าบ้าน"] == ("ใต้", "ค่าสมมติ") and assumed["มุมทิศเหนือ"][0] == "–"
    # A Run may keep the side as a record, or under another name that page 1 already reads.
    for spec, origin in (({"orientation": {"value": "south", "source": "system_default"}}, "ค่าสมมติ"),
                         ({"site": {"orientation": "South-facing"}}, "ค่าสมมติ"),
                         ({"brief": {"orientation": {"value": "south", "source": "user"}}}, "ผู้ใช้กรอก")):
        rows = {name: (value, told) for name, value, told in site_source_rows(spec, site, [0, 0, 16000, 22000])}
        assert rows["ทิศหน้าบ้าน"] == ("ใต้", origin)
    empty = {name: value for name, value, _ in site_source_rows({}, SimpleNamespace(road_frontages=[]), [0, 0, 1, 1])}
    assert [name for name, value in empty.items() if value == "–"] == [
        "ทิศหน้าบ้าน", "มุมทิศเหนือ", "ถนนหน้าแปลง", "หมุดเขตและพิกัด", "ระดับดินจริง", "แผนที่และภาพถ่าย"]
