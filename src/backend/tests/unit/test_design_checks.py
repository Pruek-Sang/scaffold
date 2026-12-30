"""Usability measurements that must hold for a house of any size, position or name."""
from __future__ import annotations

from typing import Any

import pytest
from shapely.geometry import box

from app.services.calculators.design_checks import CHECKS, design_checks


def _house(*, hall: float = 1.2, leaf: float = 0.9, x0: float = 0.0, direction: str = "inward", target: float = 2.7,
           strip: float = 2600.0, kind: str = "hallway") -> dict[str, Any]:
    """A room above a hall. The door between them stands in the shared wall."""
    def wall(key: str, a: tuple[float, float], b: tuple[float, float]) -> dict[str, Any]:
        return {"id": key, "floor_id": "f", "start_x_m": x0 + a[0], "start_y_m": a[1], "end_x_m": x0 + b[0], "end_y_m": b[1],
                "thickness_m": 0.15, "height_m": 3.0}

    rings = {"hall": [(0, 0), (6, 0), (6, hall), (0, hall)], "room": [(0, hall), (6, hall), (6, hall + 4), (0, hall + 4)]}
    return {
        "floors": [{"id": "f", "floor_number": 1, "level_z_m": 0.0}],
        "rooms": [{"id": "hall", "name": "Passage", "room_type": kind, "floor_id": "f"},
                  {"id": "room", "name": "Sitting", "room_type": "living_room", "floor_id": "f"}],
        "boundaries": [{"room_id": k, "vertex_order": i, "x_m": x0 + x, "y_m": y} for k, ring in rings.items()
                       for i, (x, y) in enumerate(ring)],
        "walls": [wall("south", (0, 0), (6, 0)), wall("shared", (0, hall), (6, hall)), wall("north", (0, hall + 4), (6, hall + 4)),
                  wall("west", (0, 0), (0, hall + 4)), wall("east", (6, 0), (6, hall + 4))],
        "openings": [{"id": "door", "wall_segment_id": "shared", "opening_type": "door", "opening_subtype": "single_swing",
                      "position_along_wall_m": 2.0, "width_m": leaf, "height_m": 2.1, "sill_height_m": 0.0, "room_id": "room",
                      "connects_to_room_id": "hall", "swing_side": "left", "swing_direction": direction}],
        "ancillary_geometry": {},
        "_finishes": [{"room_id": "room", "height_above_floor_mm": 2700.0, "beam_drops": [
            {"drop_id": "d", "beam_code": "B1", "height_above_floor_mm": strip,
             "polygon_mm": [[1000, 2000], [2000, 2000], [2000, 2300], [1000, 2300]]}]}],
        "_targets": [{"room_id": "room", "target_m": target}],
    }


def _rows(house: dict[str, Any], code: str, **more: Any) -> list[dict[str, Any]]:
    result = design_checks(house, finishes=house["_finishes"], targets=house["_targets"], **more)
    assert [c["code"] for c in result["checks"]] == list(CHECKS)
    return next(c["rows"] for c in result["checks"] if c["code"] == code)


@pytest.mark.parametrize(("hall", "leaf", "x0"), [(1.2, 0.9, 0.0), (1.5, 0.8, 7.0), (1.35, 1.0, -3.0)], ids=["a", "b", "c"])
def test_open_leaf_leaves_the_measured_passage(hall: float, leaf: float, x0: float) -> None:
    found = [row for way in ("inward", "outward")
             for row in _rows(_house(hall=hall, leaf=leaf, x0=x0, direction=way), "DOOR_LEAF_PASSAGE")]
    # Only the swing toward the hall takes room from the way through.
    row, = found
    assert row["value"] == pytest.approx(1000 * (hall - leaf) - 75, abs=0.1)
    assert (row["limit"], row["limit_basis"], row["status"]) == (1000.0, "OWNER_DRAFT", "OUTSIDE_LIMIT")
    assert row["element_ids"] == ["door", "hall"] and "Sitting" in row["place"]
    assert f"เมื่อปิด {1000 * hall - 150:.0f} มม." in row["note"]
    assert row["note"].count("ไม่พบชนในข้อมูล") == 2
    fixtures = [{"kind": "shower", "room_id": "room", "body_m": [x0, hall + 0.2, x0 + 6, hall + 0.4]}]
    blocked, = [r for way in ("inward", "outward")
                for r in _rows(_house(hall=hall, leaf=leaf, x0=x0, direction=way),
                               "DOOR_LEAF_PASSAGE", fixtures=fixtures)]
    assert blocked["note"].count("ฝักบัว") == 2 and blocked["value"] == row["value"]
    # A return counter overlaps only the hinge on the first end of this wall.
    counter = {"kind": "kitchen_sink", "room_id": "room", "body_m": [x0, hall + 2, x0 + 1, hall + 3],
               "counters_m": {"side": [x0 + 2, hall + 0.65, x0 + 2.05, hall + 2]}}
    kitchen, = [r for way in ("inward", "outward")
                for r in _rows(_house(hall=hall, leaf=leaf, x0=x0, direction=way),
                               "DOOR_LEAF_PASSAGE", fixtures=[counter])]
    assert "ซ้าย เคาน์เตอร์" in kitchen["note"] and "ขวา ไม่พบชน" in kitchen["note"]
    clipped, = [r for way in ("inward", "outward")
                for r in _rows(_house(hall=0.8, leaf=1.0, direction=way), "DOOR_LEAF_PASSAGE")]
    assert clipped["value"] == 0


def test_a_wide_hall_or_an_ordinary_room_is_not_reported() -> None:
    for house in ({"hall": 2.2}, {"kind": "kitchen"}):
        assert not [r for way in ("inward", "outward") for r in _rows(_house(direction=way, **house), "DOOR_LEAF_PASSAGE")]


@pytest.mark.parametrize(("away", "expected"), [(0.0, None), (0.125, 125.0), (0.4, 400.0), (1.3, None)])
def test_only_a_slit_beside_a_column_is_reported(away: float, expected: float | None) -> None:
    house = _house()
    house["ancillary_geometry"] = {"columns_v2": [{
        "column_label": "C1", "floor_number": 1, "x_m": 0.075 + away + 0.1, "y_m": 3.2, "section_width_m": 0.2,
        "section_depth_m": 0.2}]}
    rows = _rows(house, "COLUMN_WALL_GAP")
    assert [row["value"] for row in rows] == ([] if expected is None else [pytest.approx(expected, abs=0.1)])
    # Nobody gave a limit for this gap, so the row asks for one instead of passing or failing.
    assert all(row["status"] == "NEEDS_LIMIT" and row["limit"] is None for row in rows)


def test_each_ceiling_strip_is_compared_with_its_own_room_target() -> None:
    row, = _rows(_house(strip=2501.0), "CLEAR_HEIGHT")
    assert (row["value"], row["limit"], row["limit_basis"]) == (2501.0, 2700.0, "ROOM_TARGET") and "B1" in row["place"]
    assert _rows(_house(target=2.5), "CLEAR_HEIGHT") == []
    house = _house()
    house["_targets"] = []
    assert [r["status"] for r in _rows(house, "CLEAR_HEIGHT")] == ["NEEDS_LIMIT"]


def test_a_beam_through_the_board_is_reported_until_a_box_covers_it() -> None:
    house = _house(strip=2500.0, target=2.4)
    beam = {"beam_code": "B2-01", "floor_number": 2, "start_x_m": 1.5, "end_x_m": 1.5, "width_m": 0.2, "depth_m": 0.45, "top_z_m": 3.0}
    crossing = {**beam, "id": "crossing", "start_y_m": 1.2, "end_y_m": 5.2}
    in_wall = {**beam, "id": "in-wall", "beam_code": "B2-02", "start_x_m": 0.0, "end_x_m": 6.0, "start_y_m": 5.2, "end_y_m": 5.2,
               "width_m": 0.15}
    house["ancillary_geometry"] = {"beams": [crossing, in_wall]}
    # The room meets its own target of 2.40 m, yet its 2.70 m board cannot pass a beam at 2.55 m.
    row, = _rows(house, "CLEAR_HEIGHT")
    assert (row["value"], row["limit"], row["status"], row["element_ids"]) == (2550.0, 2700.0, "OUTSIDE_LIMIT", ["room", "B2-01"])
    house["_finishes"][0]["beam_drops"][0]["polygon_mm"] = [[1350, 1200], [1650, 1200], [1650, 5200], [1350, 5200]]
    assert _rows(house, "CLEAR_HEIGHT") == []


def test_doors_are_counted_where_the_sofa_has_no_place() -> None:
    row, = _rows(_house(), "DOORS_AND_FURNITURE", furniture=[])
    assert row["value"] == 1 and row["element_ids"] == ["room", "door"]
    sofa = {"floor_id": "f", "room_id": "room", "category": "sofa", "name": "Sofa", "width_m": 1.8, "depth_m": 0.8,
            "x_m": 1.0, "y_m": 3.0}
    assert _rows(_house(), "DOORS_AND_FURNITURE", furniture=[sofa]) == []


@pytest.mark.parametrize(("ground", "stepped", "expected"), [(-150.0, set(), 150.0), (-150.0, {"back"}, None), (0.0, set(), None)],
                         ids=["no-steps", "steps", "level"])
def test_a_service_door_above_the_ground_needs_steps(ground: float, stepped: set[str], expected: float | None) -> None:
    house = _house()
    house["walls"][2]["is_exterior"] = True
    house["openings"].append({**house["openings"][0], "id": "back", "wall_segment_id": "north", "connects_to_room_id": None})
    rows = _rows(house, "OUTSIDE_DOOR_LEVEL", outside={"ground_mm": ground, "stepped": stepped})
    assert [(r["element_ids"], r["value"]) for r in rows] == ([] if expected is None else [(["back"], expected)])


@pytest.mark.parametrize(("kind", "sill", "count"), [("parking", 0.0, 1), ("terrace", 0.0, 1), ("terrace", 0.05, 0), ("hallway", 0.0, 0)],
                         ids=["parking", "terrace", "sill", "indoors"])
def test_a_flush_door_to_an_open_room_is_named(kind: str, sill: float, count: int) -> None:
    house = _house(kind=kind)
    house["openings"][0]["sill_height_m"] = sill
    rows = _rows(house, "OUTSIDE_DOOR_LEVEL")
    assert len(rows) == count and all("Sitting" in r["place"] and r["status"] == "NEEDS_LIMIT" for r in rows)


def test_the_drive_slope_is_read_and_missing_inputs_are_not_a_pass() -> None:
    drive = {"opening_id": "car", "x_mm": [0, 3000], "y_mm": [0, 4000], "rise_mm": 400.0, "length_mm": 4000.0, "slope_percent": 10.0}
    row, = _rows(_house(), "DRIVE_SLOPE", drives=[drive])
    assert (row["value"], row["unit"], row["status"]) == (10.0, "%", "NEEDS_LIMIT")
    assert "12.00 ตร.ม. ราคาดูแผ่นงบประมาณทั้งหลัง" in row["note"]
    assert _rows(_house(), "DRIVE_SLOPE", drives=[{**drive, "rise_mm": 0.0, "slope_percent": 0.0}]) == []
    counts = {c["code"]: c["measured"] for c in design_checks(_house())["checks"]}
    assert counts["DRIVE_SLOPE"] is None and counts["DOORS_AND_FURNITURE"] is None


def test_footings_that_share_ground_or_leave_the_plot_are_reported() -> None:
    def pad(code: str, x: float, y: float) -> dict[str, Any]:
        return {"code": code, "center_m": [x, y], "width_m": 2.0, "length_m": 2.0}

    plot = box(0, 0, 10_000, 10_000)
    assert _rows(_house(), "FOOTING_PLACE", footings=[pad("A", 1, 1), pad("B", 3, 1)], plot=plot) == []
    shared, = _rows(_house(), "FOOTING_PLACE", footings=[pad("A", 2, 2), pad("B", 3.7, 2)], plot=plot)
    assert (shared["element_ids"], shared["value"], shared["status"]) == (["A", "B"], 300.0, "OUTSIDE_LIMIT")
    over, = _rows(_house(), "FOOTING_PLACE", footings=[pad("A", 0.85, 5)], plot=plot)
    assert (over["element_ids"], over["value"]) == (["A"], 150.0)
    counts = {c["code"]: c["measured"] for c in design_checks(_house())["checks"]}
    assert counts["FOOTING_PLACE"] is None


def test_roof_check_distinguishes_terrace_curb_from_wall_and_lintel() -> None:
    wall = {"id": "edge", "floor_number": 1, "start_m": [0, 0], "end_m": [4, 0], "z_bottom_m": 3.2,
            "height_m": 3.1, "thickness_m": 0.15, "is_exterior": True}
    opening = {"host_wall_id": "edge", "opening_type": "opening", "opening_subtype": "terrace_open_side",
               "position_along_wall_m": 0.12, "width_m": 3.76, "sill_m": 0.2, "height_m": 2.9}
    roof = [{"vertices_wcs_m": [[-1, -1, 6], [5, -1, 6], [5, 1, 6], [-1, 1, 6]], "normal": [0, 0, 1]}]

    def clashes(op: dict[str, Any]) -> list[dict[str, Any]]:
        return _rows(_house(), "WALL_THROUGH_ROOF", roof=roof, bodies=[wall], body_openings=[op])

    assert clashes(opening) == []
    # The same opening on another host cannot erase this wall.
    assert clashes({**opening, "host_wall_id": "other"})[0]["value"] == 300.0
    # A lintel below the roof remains solid even when the side returns are low.
    assert clashes({**opening, "height_m": 2.4})[0]["value"] == 300.0


def test_roof_check_measures_the_outer_face_of_a_short_solid_return() -> None:
    wall = {"id": "return", "floor_number": 1, "start_m": [0, 0], "end_m": [4, 0], "z_bottom_m": 0,
            "height_m": 3.0, "thickness_m": 0.2}
    op = {"host_wall_id": "return", "opening_type": "opening", "position_along_wall_m": 0,
          "width_m": 3.97, "sill_m": 0, "height_m": 3.0}
    # A 30 mm strip remains. The axis clears the roof by 29 mm, but its outer face overlaps by 21 mm.
    roof = [{"vertices_wcs_m": [[0, -1, 2.529], [5, -1, 2.529], [5, 1, 3.529], [0, 1, 3.529]],
             "normal": [0, -0.5, 1]}]
    row, = _rows(_house(), "WALL_THROUGH_ROOF", roof=roof, bodies=[wall], body_openings=[op])
    assert row["value"] == 21.0 and row["at_mm"][1] == -100
    assert 3970 <= row["at_mm"][0] <= 4000


def test_a_wall_head_above_the_roof_underside_is_reported() -> None:
    def wall(y: float, height: float) -> dict[str, Any]:
        return {"id": f"w{y}", "floor_number": 1, "start_m": [0, y], "end_m": [4, y], "z_bottom_m": 0.0, "height_m": height,
                "is_exterior": True}

    # Rises from 3.0 m at y=-1 to 3.5 m at y=4. It ends on the centre line of the taller wall there.
    roof = [{"vertices_wcs_m": [[-1, -1, 3.0], [5, -1, 3.0], [5, 4, 3.5], [-1, 4, 3.5]], "normal": [0, -0.1, 1]}]
    row, = _rows(_house(), "WALL_THROUGH_ROOF", roof=roof, bodies=[wall(0, 3.3), wall(2, 3.3), wall(4, 6.0)])
    assert (row["element_ids"], row["value"], row["status"]) == (["w0"], 200.0, "OUTSIDE_LIMIT")
    counts = {c["code"]: c["measured"] for c in design_checks(_house())["checks"]}
    assert counts["WALL_THROUGH_ROOF"] is None and counts["GABLE_WALL_TYPE"] is None
    # The triangle that closes a gable is measured, and its material stays an open question.
    gable = {"id": "gable-1-e2", "floor_number": 1, "start_m": [4.0, 0.0], "end_m": [4.0, 6.0], "length_m": 6.0,
             "z_bottom_m": 3.0, "max_height_m": 1.5, "profile_sz_m": [[0.0, 0.0], [6.0, 0.0], [3.0, 1.5]]}
    row, = _rows(_house(), "GABLE_WALL_TYPE", roof=roof, gables=[gable])
    assert (row["value"], row["unit"], row["at_mm"], row["status"]) == (4.5, "ตร.ม.", [4000, 3000], "NEEDS_LIMIT")


def test_bathroom_outlets_are_listed_with_their_level_and_the_shower_distance() -> None:
    def outlet(key: str, room: str, x: float, **more: Any) -> dict[str, Any]:
        return {"id": key, "label": f"R-{key}", "type": "receptacle", "room_id": room, "x_m": x, "y_m": 0.5,
                "mounting_height_m": 0.3, **more}

    house = _house(kind="bathroom")
    shower = {"room_id": "hall", "kind": "shower", "body_m": [4.0, 0.0, 5.0, 1.0]}
    devices = [outlet("a", "hall", 3.2), outlet("b", "room", 3.2), outlet("s", "hall", 1.0, type="switch")]
    row, = _rows(house, "WET_ROOM_OUTLET", devices=devices, fixtures=[shower])
    assert (row["place"], row["value"], row["status"], row["element_ids"]) == (
        "Passage · R-a", 300.0, "NEEDS_LIMIT", ["a"])
    assert row["note"].endswith("800 มม.")
    row, = _rows(house, "WET_ROOM_OUTLET", devices=devices)
    assert "ไม่มีตำแหน่งฝักบัว" in row["note"]
    counts = {c["code"]: c["measured"] for c in design_checks(house)["checks"]}
    assert counts["WET_ROOM_OUTLET"] is None


def test_an_open_stair_landing_is_reported_and_a_closed_one_is_not() -> None:
    from tests.unit.test_stair_details import _house as stair_house

    def edges(**more: Any) -> list[dict[str, Any]]:
        house = {**stair_house(**more), "rooms": [], "boundaries": []}
        for opening in house["openings"]:
            opening["opening_type"] = "window" if "window" in opening["opening_subtype"] else "opening"
        return next(c["rows"] for c in design_checks(house)["checks"] if c["code"] == "OPEN_EDGE")

    assert edges() and all(row["value"] > 150 and "3200" in row["note"] for row in edges())
    assert edges(closed=True) == []
