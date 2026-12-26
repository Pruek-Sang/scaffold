"""Exhaust fans follow the reviewed airflow, the rooms and the outside walls on either hand."""
from __future__ import annotations

import math
import uuid

import pytest

from app.services import exhaust_fans as fans
from app.services.calculators import din_panel, hip_panel
from app.services.electrical_placement_model import build_electrical_placement_model

RATE = {"bathroom": 2, "kitchen": 12}
RUN = uuid.UUID(int=7)
# Name, type and x0, y0, x1, y1 on a plan 8 m wide and 9 m deep.
PLAN = [
    ("Living", "living_room", (0, 0, 8, 4)),
    ("Kitchen", "kitchen", (0, 4, 4, 9)),
    ("Bath", "bathroom", (4, 4, 6, 9)),
    ("Bed", "bedroom", (6, 4, 8, 9)),
]


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks use no database."""


def _house(mirror: bool = False, swap: dict[str, str] | None = None) -> dict:
    geometry: dict = {"floors": [{"id": "f1", "floor_number": 1}], "rooms": [], "walls": [], "openings": []}
    for name, kind, (x0, y0, x1, y1) in PLAN:
        if mirror:
            x0, x1 = 8 - x1, 8 - x0
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        geometry["rooms"].append({"id": name, "name": name, "room_code": name, "room_type": (swap or {}).get(name, kind),
                                  "floor_id": "f1", "floor_number": 1, "boundary_points": corners})
        for index, (x, y) in enumerate(corners):
            u, v = corners[(index + 1) % 4]
            outer = (x == u and x in (0, 8)) or (y == v and y in (0, 9))
            geometry["walls"].append({
                "id": str(uuid.uuid5(RUN, f"{name}-{index}")), "side": index, "room_id": name, "floor_id": "f1",
                "start_x_m": x, "start_y_m": y, "end_x_m": u, "end_y_m": v, "thickness_m": 0.15, "is_exterior": outer})
    return geometry


def _cut(geometry: dict, room: str, side: int, start: float, width: float, *, sill=0.9, height=1.2, kind="window"):
    wall, = (w for w in geometry["walls"] if (w["room_id"], w["side"]) == (room, side))
    geometry["openings"].append({
        "id": f"{room}-{side}-{start}", "room_id": room, "floor_id": "f1", "wall_segment_id": wall["id"],
        "opening_type": kind, "opening_subtype": "sliding" if kind == "window" else "single_swing",
        "width_m": width, "height_m": height, "sill_height_m": sill, "position_along_wall_m": start})


def _review(geometry: dict, **status: str) -> dict:
    rows = []
    for room in geometry["rooms"]:
        (x0, y0), _b, (x1, y1), _d = room["boundary_points"]
        flow = (x1 - x0) * (y1 - y0) * 2.6 * RATE.get(room["room_type"], 0)
        state = status.get(room["id"], "MECHANICAL")
        rows.append({"room_id": room["id"], "room_code": room["id"], "floor_id": "f1", "room_type": room["room_type"],
                     "status": state, "reason": "test", "min_flow_m3_h": flow if state == "MECHANICAL" else None,
                     **({"if_mechanical_m3_h": flow} if state == "HOLD" else {})})
    return {"rooms": rows}


def _spots(geometry: dict, room: str, ceiling: float | None = 2.6, columns=()):
    outlines = {r["id"]: r["boundary_points"] for r in geometry["rooms"]}
    return fans.fan_spots(room, outlines[room], geometry["walls"], geometry["openings"], columns, ceiling,
                          [points for key, points in outlines.items() if key != room])


def _place(geometry: dict):
    load, = fans.fan_loads(fans.fan_rows(_review(geometry), geometry), 0.85)
    return build_electrical_placement_model(
        design_run_id=RUN, circuits=[{**load, "circuit_id": "C-13"}], rooms=geometry["rooms"], source_model_hash="",
        walls=geometry["walls"], openings=geometry["openings"],
        ceiling_mounting_heights_m={r["id"]: {"mounting_height_m": 2.6} for r in geometry["rooms"]})


def test_fan_count_covers_the_reviewed_airflow():
    geometry = _house()
    rows = {row["room_id"]: row for row in fans.fan_rows(_review(geometry), geometry)}
    # The kitchen needs 624 m3/h, which is more than one fan gives once the free air figure is reduced.
    assert {key: row["fan_count"] for key, row in rows.items()} == {"Kitchen": 2, "Bath": 1}
    assert all(row["provided_m3h"] >= row["required_m3h"] for row in rows.values())


def test_a_held_room_gets_a_fan_and_keeps_its_hold_but_a_natural_room_gets_none():
    geometry = _house()
    row, = fans.fan_rows(_review(geometry, Bath="HOLD", Kitchen="NATURAL"), geometry)
    assert (row["room_id"], row["review_status"], row["fan_count"]) == ("Bath", "HOLD", 1)
    assert row["installation_verified"] is False


def test_missing_airflow_is_reported_and_never_guessed():
    geometry = _house()
    review = _review(geometry)
    for room in review["rooms"]:
        room["min_flow_m3_h"] = None
    with pytest.raises(fans.FanInputMissing, match="AIRFLOW_MISSING"):
        fans.fan_rows(review, geometry)


def test_a_higher_final_airflow_is_caught():
    geometry = _house()
    review = _review(geometry)
    rows = fans.fan_rows(review, geometry)
    assert fans.uncovered_rooms(review, rows) == []
    next(r for r in review["rooms"] if r["room_id"] == "Bath")["min_flow_m3_h"] = 900.0
    assert fans.uncovered_rooms(review, rows) == ["Bath"]
    assert fans.uncovered_rooms(review, [r for r in rows if r["room_id"] == "Bath"]) == ["Kitchen", "Bath"]


def test_one_circuit_counts_every_fan_once():
    geometry = _house()
    load, = fans.fan_loads(fans.fan_rows(_review(geometry), geometry), 0.85)
    assert load["quantity"] == sum(load["device_counts_by_room"].values()) == 3
    assert load["connected_load_va"] == pytest.approx(27 / 0.85) and load["requires_rcd"] is True


def test_a_fan_takes_clear_outside_wall_before_a_place_above_a_window():
    geometry = _house()
    _cut(geometry, "Kitchen", 2, 0.5, 1.8)
    (_point, best), *_rest = _spots(geometry, "Kitchen")
    assert best["above_opening"] is False
    assert best["wall_inward_normal_xy"] in ([0.0, -1.0], [1.0, 0.0])


def test_a_wide_window_leaves_only_the_place_above_it_and_a_low_ceiling_leaves_none():
    geometry = _house()
    _cut(geometry, "Bath", 2, 0.1, 1.8)
    spots = _spots(geometry, "Bath")
    assert spots and all(props["above_opening"] for _point, props in spots)
    assert _spots(geometry, "Bath", ceiling=2.4) == []
    assert _spots(geometry, "Bath", ceiling=None) == []


def test_fans_keep_clear_of_columns_corners_and_inside_walls():
    geometry = _house()
    walls = {w["id"]: w for w in geometry["walls"]}
    for (x, y), props in _spots(geometry, "Bath", columns=[(5.0, 9.0)]):
        assert walls[props["host_wall_segment_id"]]["is_exterior"] and y == pytest.approx(9 - fans.WALL_OFFSET_M)
        assert 4 + 0.075 + 0.25 <= x <= 6 - 0.075 - 0.25 and abs(x - 5) >= 0.3


@pytest.mark.parametrize("swap", [None, {"Kitchen": "bathroom", "Bath": "kitchen"}])
def test_placed_fans_mirror_with_the_house_and_follow_a_room_swap(swap):
    left, right = _place(_house(swap=swap)), _place(_house(True, swap))
    assert left.issues == right.issues == ()
    want = {"Kitchen": 1, "Bath": 1} if swap else {"Kitchen": 2, "Bath": 1}
    for model in (left, right):
        assert {k: sum(d.room_id == k for d in model.placements) for k in want} == want
        assert all(d.device_type == "ventilation_fan" and d.properties["host_wall_status"] == "derived_preliminary_host"
                   for d in model.placements)
        points = [(d.x_m, d.y_m) for d in model.placements]
        assert all(math.dist(a, b) >= 0.4 for i, a in enumerate(points) for b in points[i + 1:])


@pytest.mark.parametrize(("wall", "low"), [
    # Outlets 0.30 m above the floor along the kitchen wall of the two storey house, 0.38 m apart.
    ([(round(5.75 + .1 * i, 2), 13.76) for i in range(18)], [(x, 13.76) for x in (5.717, 6.101, 6.485, 7.253)]),
    # Outlets and the light switch along the kitchen wall of the one storey house.
    ([(8.96, round(11.7 + .1 * i, 2)) for i in range(14)], [(8.96, y) for y in (11.665, 12.1083, 12.805)]),
])
def test_outlets_and_switches_below_do_not_push_a_fan_off_its_outside_wall(wall, low):
    places = [(point, {}) for point in wall]
    # The rule for devices of the same height leaves no place on this wall.
    assert fans.clear_spots(places, low, [], 0.4) == []
    chosen = [point for point, _props in fans.clear_spots(places, [], low, 0.4)]
    assert chosen and all(math.dist(point, other) >= 0.18 for point in chosen for other in low)
    # Equipment of the same height keeps the full distance, and a crowded wall still takes the fan.
    assert all(math.dist(p, chosen[0]) >= 0.4 for p, _props in fans.clear_spots(places, [chosen[0]], low, 0.4))
    assert fans.clear_spots(places, [], wall, 0.4) == places


def test_a_wall_beside_the_stairs_is_not_an_outside_wall_for_a_fan():
    geometry = _house()
    # A stair north of the bathroom. The wall between them is stored as an outside wall.
    shaft = {"x_m": 4, "y_m": 9, "width_m": 2, "length_m": 3, "bottom_floor_number": 1, "top_floor_number": 2}
    geometry["ancillary_geometry"] = {"stair_shafts": [shaft]}
    stairs = fans.stair_outlines(geometry, 1)
    assert stairs == [[(4, 9), (6, 9), (6, 12), (4, 12)]]
    assert fans.stair_outlines(geometry, 3) == []
    outline = next(r["boundary_points"] for r in geometry["rooms"] if r["id"] == "Bath")
    assert _spots(geometry, "Bath")
    assert fans.fan_spots("Bath", outline, geometry["walls"], [], (), 2.6, stairs) == []


def test_a_room_without_an_outside_wall_keeps_its_fan_and_says_so():
    geometry = _house()
    for wall in geometry["walls"]:
        if wall["room_id"] == "Bath":
            wall["is_exterior"] = False
    model = _place(geometry)
    assert any(issue.endswith(":Bath:FAN_OUTSIDE_WALL_NEEDS_REVIEW") for issue in model.issues)
    fan, = (d for d in model.placements if d.room_id == "Bath")
    assert fan.properties["host_wall_status"] == "needs_data"


def test_the_din_panel_takes_fan_circuits_only_in_its_free_ways():
    fixed = [{"circuit_id": key, "load_type": kind} for key, kind in din_panel.CIRCUITS.items()]
    extra = [{"circuit_id": f"C-{n}", "load_type": "ventilation_fan"} for n in range(13, 18)]
    assert din_panel.layout(fixed) == din_panel.layout()
    plan = din_panel.layout([*fixed, extra[0]])
    assert plan["circuit_slots"]["C-13"] == [13]
    assert [way["slot"] for way in plan["ways"] if way["reserved"]] == [14, 15, 16]
    assert din_panel.circuit_types([*fixed, *extra[:4]]) is not None
    assert din_panel.circuit_types([*fixed, *extra]) is None
    assert din_panel.circuit_types([*fixed, {"circuit_id": "C-13", "load_type": "receptacle"}]) is None


def test_the_three_phase_panel_takes_fan_circuits_within_nine_ways_per_phase():
    def panel(kinds):
        return {"phase_count": 3, "voltage_ll": 400, "voltage_ln": 230, "panel_id": "LP-1", "main_breaker_a": 40,
                "main_current_a": 39.0, "circuits": [{
                    "circuit_id": f"C-{n:02}", "load_type": kind, "phase": "ABC"[n % 3], "poles": 1,
                    "breaker_type": "RCBO", "ic_ka": 6, "rcd_type": "RCBO 30mA", "requires_rcd": True, "breaker_a": 16,
                } for n, kind in enumerate(kinds, 1)]}

    base = ["receptacle"] * 21
    assert len(hip_panel.layout(panel(base))["circuit_slots"]) == 21
    assert len(hip_panel.layout(panel([*base, *["ventilation_fan"] * 2]))["circuit_slots"]) == 23
    assert hip_panel.layout(panel([*base, "receptacle"])) is None
    assert hip_panel.layout(panel([*base, *["ventilation_fan"] * 7])) is None
