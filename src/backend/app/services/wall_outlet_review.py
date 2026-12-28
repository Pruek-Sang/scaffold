"""Keep wall outlets usable around the drawn counters and furniture.

The kitchen counter of a new Run is frozen before the outlets are placed. An outlet at the usual low
level behind that counter cannot be reached, so its draft level goes above the counter unless a window
is there. Bathroom outlets go to the level of the switches, away from floor water.
Other furniture is a presentation layout. Devices behind it are named and never moved.
"""
from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from typing import Any

from app.services.electrical_placement_model import ElectricalPlacementDraft, ElectricalPlacementModel, _model_hash

ABOVE_COUNTER_M = 0.25  # Draft gap from the counter top to the box centre, pending the splashback design.
WINDOW_GAP_M = 0.12
WET_ROOM_LEVEL_M = 1.20  # Usual draft level in a bathroom, pending the zones and enclosure from the electrical engineer.
REACH_M = 0.40
WALL_TYPES = frozenset({"receptacle", "outlet", "switch"})


def _window_in_front(
    point: tuple[float, float], level: float, floor_id: str, walls: Mapping[str, Mapping[str, Any]],
    openings: Sequence[Mapping[str, Any]],
) -> bool:
    for opening in openings:
        host = walls.get(str(opening.get("wall_segment_id") or opening.get("host_wall_segment_id")))
        if host is None or str(host.get("floor_id")) != floor_id:
            continue
        x, y = float(host["start_x_m"]), float(host["start_y_m"])
        dx, dy = float(host["end_x_m"]) - x, float(host["end_y_m"]) - y
        size = math.hypot(dx, dy)
        along = ((point[0] - x) * dx + (point[1] - y) * dy) / size
        away = abs((point[0] - x) * dy - (point[1] - y) * dx) / size
        start = float(opening["position_along_wall_m"])
        if away > REACH_M or not start - WINDOW_GAP_M < along < start + float(opening["width_m"]) + WINDOW_GAP_M:
            continue
        sill, height = float(opening.get("sill_height_m") or 0), opening.get("height_m")
        if level > sill - WINDOW_GAP_M and (height is None or level < sill + float(height) + WINDOW_GAP_M):
            return True
    return False


def with_counter_outlets(
    model: ElectricalPlacementModel, layout: Mapping[str, Any], walls: Sequence[Mapping[str, Any]],
    openings: Sequence[Mapping[str, Any]], room_floors: Mapping[str, str],
) -> ElectricalPlacementModel:
    """Raise the outlets behind a frozen counter. Keep every position, circuit and quantity."""
    top = float(layout["assumed_mm"]["counter_top"]) / 1000
    counters = {str(row["room_id"]): [rect for key in ("back", "side") if (rect := row["counters_m"].get(key))]
                for row in layout["fixtures"] if row.get("counters_m")}
    hosts = {str(wall["id"]): wall for wall in walls}

    def lift(device: ElectricalPlacementDraft) -> ElectricalPlacementDraft:
        low = device.properties.get("mounting_height_m")
        if device.device_type != "receptacle" or low is None or low >= top or device.room_id not in counters:
            return device
        if not any(x0 - 0.01 <= device.x_m <= x1 + 0.01 and y0 - 0.01 <= device.y_m <= y1 + 0.01
                   for x0, y0, x1, y1 in counters[device.room_id]):
            return device
        level = round(top + ABOVE_COUNTER_M, 3)
        source = {"basis": "above_frozen_counter/1", "counter_top_m": top, "gap_m": ABOVE_COUNTER_M, "low_level_m": low}
        if _window_in_front((device.x_m, device.y_m), level, room_floors[device.room_id], hosts, openings):
            return replace(device, properties={**device.properties, "counter_review": {**source, "result": "WINDOW_ABOVE"}})
        return replace(device, properties={
            **device.properties, "mounting_height_m": level, "mounting_height_status": "derived_preliminary",
            "counter_review": {**source, "result": "RAISED"}})

    updated = tuple(lift(d) for d in model.placements)
    return replace(model, placements=updated, model_hash=_model_hash(updated))


def with_wet_room_outlets(
    model: ElectricalPlacementModel, wet_rooms: Collection[str], walls: Sequence[Mapping[str, Any]],
    openings: Sequence[Mapping[str, Any]], room_floors: Mapping[str, str],
) -> ElectricalPlacementModel:
    """Raise the low outlets of a bathroom. Keep every position, circuit and quantity."""
    hosts = {str(wall["id"]): wall for wall in walls}

    def lift(device: ElectricalPlacementDraft) -> ElectricalPlacementDraft:
        low = device.properties.get("mounting_height_m")
        if (device.device_type != "receptacle" or low is None or low >= WET_ROOM_LEVEL_M
                or device.room_id is None or device.room_id not in wet_rooms):
            return device
        source = {"basis": "bathroom_outlet_level/1", "low_level_m": low}
        if _window_in_front((device.x_m, device.y_m), WET_ROOM_LEVEL_M, room_floors[device.room_id], hosts, openings):
            return replace(device, properties={**device.properties, "wet_room_review": {**source, "result": "WINDOW_ABOVE"}})
        return replace(device, properties={
            **device.properties, "mounting_height_m": WET_ROOM_LEVEL_M, "mounting_height_status": "derived_preliminary",
            "wet_room_review": {**source, "result": "RAISED"}})

    updated = tuple(lift(d) for d in model.placements)
    return replace(model, placements=updated, model_hash=_model_hash(updated))


def covered_devices(
    devices: Sequence[Mapping[str, Any]], furniture: Sequence[Mapping[str, Any]], levels: Mapping[str, float],
) -> list[dict[str, Any]]:
    """Wall outlets and switches with a piece of furniture in front of them at their own level."""
    rows = []
    for device in devices:
        if device["type"] not in WALL_TYPES or device.get("mounting_height_m") is None or not device.get("room_id"):
            continue
        x, y, level = float(device["x_m"]), float(device["y_m"]), float(device["mounting_height_m"])
        for piece in furniture:
            if str(piece["room_id"]) != str(device["room_id"]) or piece.get("shape") == "circle":
                continue
            bottom = float(piece["z_bottom_m"]) - levels[str(piece["floor_id"])]
            if not bottom - 0.01 <= level <= bottom + float(piece["height_m"]) + 0.01:
                continue
            x0, y0 = float(piece["x_m"]), float(piece["y_m"])
            gap = math.hypot(max(x0 - x, 0, x - x0 - float(piece["width_m"])),
                             max(y0 - y, 0, y - y0 - float(piece["depth_m"])))
            if gap <= REACH_M and _faces(device, piece):
                rows.append({"id": str(device["id"]), "label": str(device["label"]), "type": device["type"],
                             "floor_id": str(device["floor_id"]), "piece": str(piece["name"]), "gap_m": round(gap, 3),
                             "level_m": level})
    return sorted(rows, key=lambda r: (r["type"], r["label"], r["gap_m"], r["piece"]))


def _faces(device: Mapping[str, Any], piece: Mapping[str, Any]) -> bool:
    """Look 400 mm into the room over the width of a plate. Without a wall direction use the gap alone."""
    normal = device.get("inward_normal_xy")
    if not normal:
        return True
    x, y = float(device["x_m"]), float(device["y_m"])
    nx, ny = map(float, normal)
    half = 0.06
    xs = [x - abs(ny) * half, x + abs(ny) * half, x + nx * REACH_M - abs(ny) * half, x + nx * REACH_M + abs(ny) * half]
    ys = [y - abs(nx) * half, y + abs(nx) * half, y + ny * REACH_M - abs(nx) * half, y + ny * REACH_M + abs(nx) * half]
    x0, y0 = float(piece["x_m"]), float(piece["y_m"])
    return (min(xs) < x0 + float(piece["width_m"]) and max(xs) > x0
            and min(ys) < y0 + float(piece["depth_m"]) and max(ys) > y0)
