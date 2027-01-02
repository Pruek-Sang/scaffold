"""Outlets behind a counter rise above it. Devices behind other furniture are named and stay."""
from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.services.electrical_placement_model import ElectricalPlacementDraft, ElectricalPlacementModel
from app.services.wall_outlet_review import (
    covered_devices,
    with_counter_outlets,
    with_utility_outlets,
    with_wet_room_outlets,
)

LAYOUT = {"assumed_mm": {"counter_top": 850.0}, "fixtures": [
    {"room_id": "kitchen", "counters_m": {"back": [0.0, 2.4, 3.0, 3.0], "side": None, "hob": None}}, {"room_id": "bath"}]}
WALLS = [{"id": "north", "floor_id": "f1", "start_x_m": 0.0, "start_y_m": 3.0, "end_x_m": 3.0, "end_y_m": 3.0}]


def _outlet(x: float, y: float, room: str = "kitchen") -> ElectricalPlacementDraft:
    return ElectricalPlacementDraft(uuid.uuid4(), "C-04", room, "receptacle", "wall", x, y, "R", "derived_preliminary",
                                    {"mounting_height_m": 0.3})


def test_only_outlets_behind_the_counter_rise_and_a_window_stops_them() -> None:
    drafts = (_outlet(0.5, 2.83), _outlet(2.0, 2.83), _outlet(0.5, 0.2), _outlet(0.5, 2.83, "bath"))
    window = {"wall_segment_id": "north", "position_along_wall_m": 1.5, "width_m": 1.0, "sill_height_m": 1.0,
              "height_m": 1.1}
    model = with_counter_outlets(ElectricalPlacementModel(drafts, (), "old"), LAYOUT, WALLS, [window],
                                 {"kitchen": "f1", "bath": "f1"})
    assert [d.properties["mounting_height_m"] for d in model.placements] == [1.1, 0.3, 0.3, 0.3]
    assert [d.properties.get("counter_review", {}).get("result") for d in model.placements] == [
        "RAISED", "WINDOW_ABOVE", None, None]
    assert [(d.id, d.x_m, d.y_m) for d in model.placements] == [(d.id, d.x_m, d.y_m) for d in drafts]
    assert model.model_hash != "old"
    high = {**window, "sill_height_m": 1.6}
    raised = with_counter_outlets(ElectricalPlacementModel(drafts[1:2], (), "old"), LAYOUT, WALLS, [high], {"kitchen": "f1"})
    assert raised.placements[0].properties["mounting_height_m"] == 1.1


def test_bathroom_outlets_rise_and_the_other_rooms_keep_their_level() -> None:
    drafts = (_outlet(0.5, 2.83, "bath"), _outlet(2.0, 2.83, "bath"), _outlet(0.5, 2.83, "bedroom"))
    window = {"wall_segment_id": "north", "position_along_wall_m": 1.5, "width_m": 1.0, "sill_height_m": 1.0, "height_m": 1.1}
    floors = {"bath": "f1", "bedroom": "f1"}
    model = with_wet_room_outlets(ElectricalPlacementModel(drafts, (), "old"), {"bath"}, WALLS, [window], floors)
    assert [d.properties["mounting_height_m"] for d in model.placements] == [1.2, 0.3, 0.3]
    assert [d.properties.get("wet_room_review", {}).get("result") for d in model.placements] == ["RAISED", "WINDOW_ABOVE", None]
    assert [(d.id, d.x_m, d.y_m) for d in model.placements] == [(d.id, d.x_m, d.y_m) for d in drafts]
    assert model.model_hash != "old"


def _utility_house(bathroom: str, door_start: float = 0.725) -> dict[str, Any]:
    """A room of 1.25 x 2.2 m with a door on both sides and a window over the counter at the back."""
    corners = [(0.0, 0.0), (1.25, 0.0), (1.25, 2.2), (0.0, 2.2)]
    walls = [{"id": name, "floor_id": "f1", "room_id": "utility", "start_x_m": a[0], "start_y_m": a[1],
              "end_x_m": b[0], "end_y_m": b[1], "thickness_m": 0.15}
             for name, a, b in zip(("front", "right", "back", "left"), corners, corners[1:] + corners[:1], strict=True)]
    for side, x in (("left", 0.0), ("right", 1.25)):
        host = next(wall for wall in walls if wall["id"] == side)
        host["adjacent_wall_segment_id"] = f"beside-{side}"
        walls.append({**host, "id": f"beside-{side}", "room_id": f"room-{side}", "adjacent_wall_segment_id": side,
                      "start_x_m": x, "start_y_m": host["end_y_m"], "end_x_m": x, "end_y_m": host["start_y_m"]})

    def opening(wall: str, kind: str, start: float, width: float, height: float, sill: float) -> dict[str, Any]:
        return {"id": f"{kind}-{wall}", "floor_id": "f1", "room_id": "utility", "connects_to_room_id": None,
                "wall_segment_id": wall, "opening_type": kind, "position_along_wall_m": start, "width_m": width,
                "opening_subtype": "single_swing" if kind == "door" else "sliding", "height_m": height,
                "sill_height_m": sill, "swing_side": "left" if kind == "door" else None,
                "swing_direction": "inward" if kind == "door" else None}

    return {
        "floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0, "slab_thickness_m": 0.15}],
        "rooms": [{"id": "utility", "floor_id": "f1", "room_type": "utility", "name": "Utility"},
                  *({"id": f"room-{side}", "floor_id": "f1", "name": side,
                     "room_type": "bathroom" if side == bathroom else "kitchen"} for side in ("left", "right"))],
        "boundaries": [{"room_id": "utility", "vertex_order": i, "x_m": x, "y_m": y} for i, (x, y) in enumerate(corners)],
        "walls": walls, "ancillary_geometry": {},
        # The left wall runs from the back to the front.
        "openings": [opening("right", "door", door_start, 0.9, 2.0, 0.0),
                     opening("left", "door", 2.2 - door_start - 0.9, 0.9, 2.0, 0.0),
                     opening("back", "window", 0.2, 0.85, 1.2, 0.9)]}


UTILITY_ROOM = {"id": "utility", "floor_id": "f1", "boundary_points": [
    {"x_m": x, "y_m": y} for x, y in ((0.0, 0.0), (1.25, 0.0), (1.25, 2.2), (0.0, 2.2))]}


def test_kitchen_outlet_below_window_uses_free_wall_and_preserves_identity():
    house = _utility_house("left")
    house["rooms"][0]["room_type"] = "kitchen"
    draft = _outlet(0.8, 2.035, "utility")
    draft.properties["host_wall_segment_id"] = "back"
    layout = {"assumed_mm": {"counter_top": 850.0}, "fixtures": [
        {"room_id": "utility", "counters_m": {"back": [0, 1.6, 1.25, 2.2]}}]}
    blocked = with_counter_outlets(ElectricalPlacementModel((draft,), (), "old"), layout,
                                   house["walls"], house["openings"], {"utility": "f1"})
    assert blocked.placements[0].properties["counter_review"]["result"] == "WINDOW_ABOVE"
    moved = with_utility_outlets(blocked, house, [UTILITY_ROOM], {}).placements[0]
    assert moved.id == draft.id and moved.label == draft.label
    assert moved.properties["host_wall_segment_id"] not in ("left", "back")
    assert moved.properties["mounting_height_m"] == pytest.approx(1.10)
    assert moved.properties["counter_review"]["result"] == "MOVED_TO_SIDE_WALL"


@pytest.mark.parametrize("width, available", [(1.65, True), (0.65, False)])
def test_kitchen_window_outlets_repack_one_dry_wall_or_retain_warning(width: float, available: bool) -> None:
    from dataclasses import replace

    from app.services.device_fronts import SPACES_M

    house = _utility_house("left")
    house["rooms"][0]["room_type"] = "kitchen"
    # Keep a window on the back and only one usable stretch on the right.
    house["openings"] = [house["openings"][-1]]
    house["walls"] = [w for w in house["walls"] if w["id"] != "front"]
    next(w for w in house["walls"] if w["id"] == "right")["end_y_m"] = width
    plugs = []
    for i in range(5):
        device = _outlet(0.28 + 0.16 * i, 2.035, "utility")
        device.properties["host_wall_segment_id"] = "back"
        plugs.append(replace(device, label=f"R-{i}"))
    layout = {"assumed_mm": {"counter_top": 850.0}, "fixtures": [
        {"room_id": "utility", "counters_m": {"back": [0, 1.6, 1.25, 2.2]}}]}
    blocked = with_counter_outlets(ElectricalPlacementModel(tuple(plugs), (), "old"), layout,
                                   house["walls"], house["openings"], {"utility": "f1"})
    assert all(d.properties["counter_review"]["result"] == "WINDOW_ABOVE" for d in blocked.placements)
    moved = with_utility_outlets(blocked, house, [UTILITY_ROOM], {})
    assert [(p.id, p.circuit_key, p.label) for p in moved.placements] == [
        (p.id, p.circuit_key, p.label) for p in plugs]
    if not available:
        assert any(d.properties["counter_review"]["result"] == "WINDOW_ABOVE" for d in moved.placements)
        return
    assert all(d.properties["host_wall_segment_id"] == "right" for d in moved.placements)
    assert all(d.properties["mounting_height_m"] == pytest.approx(1.10) for d in moved.placements)
    assert all(d.properties["counter_review"]["grouped"] for d in moved.placements)
    assert all(d.properties["requires_engineer_signoff"] for d in moved.placements)
    stations = sorted(d.y_m for d in moved.placements)
    assert min(b - a for a, b in zip(stations, stations[1:], strict=False)) >= 2 * SPACES_M["receptacle"][0] - 1e-9
    assert with_utility_outlets(moved, house, [UTILITY_ROOM], {}) == moved
    reversed_model = ElectricalPlacementModel(tuple(reversed(blocked.placements)), (), "old")
    replay = with_utility_outlets(reversed_model, house, [UTILITY_ROOM], {})
    assert replay.placements == tuple(reversed(moved.placements))
    # Do not apply one height to a group with inconsistent counter surveys.
    last = blocked.placements[-1]
    changed = replace(last, properties={**last.properties, "counter_review": {
        **last.properties["counter_review"], "counter_top_m": 0.95}})
    mixed = ElectricalPlacementModel((*blocked.placements[:-1], changed), (), "old")
    review = with_utility_outlets(mixed, house, [UTILITY_ROOM], {})
    assert not any(p.properties["counter_review"].get("grouped") for p in review.placements)


@pytest.mark.parametrize("bathroom", ["left", "right"])
def test_utility_outlet_under_a_window_moves_to_the_dry_side_wall(bathroom: str) -> None:
    from app.services.calculators.utility_room import utility_rooms

    house = _utility_house(bathroom)
    low, hidden = _outlet(0.4, 0.165, "utility"), _outlet(0.8, 2.035, "utility")
    model = with_utility_outlets(ElectricalPlacementModel((low, hidden), (), "old"), house, [UTILITY_ROOM], {})
    kept, moved = model.placements
    assert kept == low and (moved.id, moved.circuit_key, moved.label) == (hidden.id, hidden.circuit_key, hidden.label)
    dry = "right" if bathroom == "left" else "left"
    assert moved.properties["host_wall_segment_id"] == dry
    assert moved.x_m == pytest.approx(1.085 if dry == "right" else 0.165)
    # Clear of the door end at 1.625 and of the back corner, and still beside the counter.
    assert 1.9 < moved.y_m <= 2.0
    review = moved.properties["counter_review"]
    assert review["result"] == "MOVED_TO_SIDE_WALL" and review["from_xy_m"] == [0.8, 2.035]
    assert moved.properties["mounting_height_m"] == pytest.approx(review["counter_top_m"] + 0.25)
    (room,) = utility_rooms(house, [{
        "id": str(d.id), "label": d.label, "device_type": d.device_type, "room_id": d.room_id, "x_mm": 1000 * d.x_m,
        "y_mm": 1000 * d.y_m, "mounting_height_mm": 1000 * d.properties["mounting_height_m"]} for d in model.placements], [])
    assert not any(d["behind_counter"] for d in room["devices"])
    assert model.model_hash != "old"


def test_utility_outlet_stays_named_without_a_clear_side_wall_and_rises_without_a_window() -> None:
    hidden = _outlet(0.8, 2.035, "utility")
    blocked = with_utility_outlets(
        ElectricalPlacementModel((hidden,), (), "old"), _utility_house("left", 1.1), [UTILITY_ROOM], {}).placements[0]
    assert (blocked.x_m, blocked.y_m, blocked.properties["mounting_height_m"]) == (0.8, 2.035, 0.3)
    assert blocked.properties["counter_review"]["result"] == "WINDOW_ABOVE"
    house = _utility_house("left")
    house["openings"].pop()
    raised = with_utility_outlets(
        ElectricalPlacementModel((hidden,), (), "old"), house, [UTILITY_ROOM], {}).placements[0]
    assert (raised.x_m, raised.y_m) == (0.8, 2.035) and raised.properties["mounting_height_m"] > 0.9
    assert raised.properties["counter_review"]["result"] == "RAISED"
    clear = ElectricalPlacementModel((_outlet(0.4, 0.165, "utility"),), (), "old")
    assert with_utility_outlets(clear, house, [UTILITY_ROOM], {}) is clear


def test_furniture_hides_a_device_only_at_its_level_and_in_front_of_it() -> None:
    def device(uid: str, x: float, level: float, kind: str = "receptacle", normal: Any = (0, -1)) -> dict[str, Any]:
        return {"id": uid, "label": uid, "type": kind, "room_id": "r", "floor_id": "f1", "x_m": x, "y_m": 2.9,
                "mounting_height_m": level, "inward_normal_xy": normal}

    sofa = {"room_id": "r", "floor_id": "f1", "name": "Sofa", "x_m": 0.0, "y_m": 1.8, "width_m": 2.0, "depth_m": 0.9,
            "z_bottom_m": 3.2, "height_m": 0.8, "shape": "rect"}
    devices = [device("LOW", 1.0, 0.3), device("HIGH", 1.0, 1.2, "switch"), device("BESIDE", 2.3, 0.3),
               device("AWAY", 1.0, 0.3, normal=(0, 1)), device("LAMP", 1.0, 0.3, "light")]
    rows = covered_devices(devices, [sofa], {"f1": 3.2})
    assert [(r["label"], r["piece"], r["gap_m"]) for r in rows] == [("LOW", "Sofa", 0.2)]
    assert covered_devices(devices, [{**sofa, "room_id": "other"}], {"f1": 3.2}) == []
