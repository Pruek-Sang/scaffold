"""Outlets behind a counter rise above it. Devices behind other furniture are named and stay."""
from __future__ import annotations

import uuid
from typing import Any

from app.services.electrical_placement_model import ElectricalPlacementDraft, ElectricalPlacementModel
from app.services.wall_outlet_review import covered_devices, with_counter_outlets, with_wet_room_outlets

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
