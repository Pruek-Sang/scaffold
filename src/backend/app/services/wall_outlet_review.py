"""Keep wall outlets usable around the drawn counters and furniture.

The kitchen counter of a new Run is frozen before the outlets are placed. An outlet at the usual low
level behind that counter cannot be reached, so its draft level goes above the counter unless a window
is there. Bathroom outlets go to the level of the switches, away from floor water.
An outlet of a utility room that its counter hides under a window moves to the side wall above the counter.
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
SIDE_WALL_STEP_M = 0.05
DEVICE_GAP_M = 0.40  # Between box centres in plan, as for the switches.
WET_NEIGHBOURS = frozenset({"bathroom", "toilet", "wc", "restroom"})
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


def with_utility_outlets(
    model: ElectricalPlacementModel, geometry: Mapping[str, Any], rooms: Sequence[Mapping[str, Any]],
    columns: Mapping[str, Sequence[tuple[float, float]]], reserved_host: dict[str, Any] | None = None,
) -> ElectricalPlacementModel:
    """Make the outlets behind a utility room counter reachable. Keep every circuit and quantity.

    The level rises above the counter. Where a window is there, the outlet moves to the clear wall beside the
    counter, away from a bathroom wall if both sides are clear. Without such a wall it stays and is named.
    """
    from app.services.calculators.utility_room import utility_rooms
    from app.services.electrical_placement_model import _room_door_sweeps, _room_polygon, _wall_device_candidates

    rows = [{"id": str(d.id), "label": d.label, "device_type": d.device_type, "room_id": d.room_id,
             "x_mm": 1000 * d.x_m, "y_mm": 1000 * d.y_m,
             "mounting_height_mm": None if (level := d.properties.get("mounting_height_m")) is None else 1000 * level}
            for d in model.placements if d.room_id is not None]
    details = [(room, hidden) for room in utility_rooms(dict(geometry), rows, []) if (hidden := {
        d["id"] for d in room["devices"] if d["behind_counter"] and d["kind"] == "receptacle"})]
    if not details:
        if not any((d.properties.get("counter_review") or {}).get("result") == "WINDOW_ABOVE"
                   for d in model.placements):
            return model
    walls = list(geometry.get("walls") or [])
    openings = list(geometry.get("openings") or [])
    hosts = {str(wall["id"]): wall for wall in walls}
    kinds = {str(room["id"]): str(room.get("room_type")) for room in geometry.get("rooms") or []}
    payload = {str(room["id"]): room for room in rooms}
    sweeps = _room_door_sweeps(walls, openings)
    placed = {str(d.id): d for d in model.placements}

    def beside_wet_room(host_id: str) -> bool:
        neighbour = hosts.get(str(hosts[host_id].get("adjacent_wall_segment_id"))) or {}
        return kinds.get(str(neighbour.get("room_id"))) in WET_NEIGHBOURS

    # Kitchens have already passed through with_counter_outlets. Use the same
    # wall, opening, panel, column and swing checks as for the utility room.
    for device_id, device in sorted(placed.items(), key=lambda item: (item[1].label, item[0])):
        review = device.properties.get("counter_review") or {}
        if review.get("result") != "WINDOW_ABOVE" or review.get("basis") != "above_frozen_counter/1":
            continue
        key = str(device.room_id)
        if key not in payload or kinds.get(key) != "kitchen":
            continue
        floor_id = str(payload[key]["floor_id"])
        level = round(review["counter_top_m"] + review["gap_m"], 3)
        others = [(d.x_m, d.y_m) for i, d in placed.items() if d.room_id == key and i != device_id
                  and d.mounting == "wall"]
        old_wall = device.properties.get("host_wall_segment_id")
        options = [(point, host) for point, host in _wall_device_candidates(
            key, _room_polygon(dict(payload[key])), [w for w in walls if str(w.get("room_id")) == key], hosts,
            openings, columns.get(floor_id, ()), level, sample_spacing_m=SIDE_WALL_STEP_M,
            reserved_host=reserved_host, door_sweeps=sweeps.get(key, ()),
        ) if host["host_wall_segment_id"] != old_wall and not beside_wet_room(host["host_wall_segment_id"])
            and not _window_in_front(point, level, floor_id, hosts, openings)
            and all(math.dist(point, other) >= DEVICE_GAP_M for other in others)]
        if options:
            point, host = min(options, key=lambda o: (round(math.dist(o[0], (device.x_m, device.y_m)), 3), o[0]))
            placed[device_id] = replace(device, x_m=point[0], y_m=point[1], properties={
                **device.properties, **host, "mounting_height_m": level, "mounting_height_status": "derived_preliminary",
                "counter_review": {**review, "result": "MOVED_TO_SIDE_WALL", "from_xy_m": [device.x_m, device.y_m],
                                   "from_wall_segment_id": old_wall}})
    # A window can block several outlets at once. Greedy moves leave small gaps
    # between the existing raised outlets. Refit one circuit on one dry wall only
    # when all of its remaining blocked outlets can be made accessible together.
    pending = sorted({(str(d.room_id), d.circuit_key) for d in placed.values()
                      if (d.properties.get("counter_review") or {}).get("result") == "WINDOW_ABOVE"
                      and kinds.get(str(d.room_id)) == "kitchen"})
    for key, circuit in pending:
        if key not in payload:
            continue
        kitchen = [d for d in placed.values() if str(d.room_id) == key and d.mounting == "wall"]
        eligible = [d for d in kitchen if d.circuit_key == circuit and d.device_type == "receptacle"
                    and (d.properties.get("counter_review") or {}).get("basis") == "above_frozen_counter/1"]
        blocked = [d for d in eligible if d.properties["counter_review"]["result"] == "WINDOW_ABOVE"]
        if not blocked:
            continue
        from app.services.device_fronts import SPACES_M

        # Each plate needs its full width plus the hand allowance on both sides.
        # Switches, other appliances and corners retain the regular separation.
        pitch = 2 * SPACES_M["receptacle"][0]
        review = blocked[0].properties["counter_review"]
        level = round(review["counter_top_m"] + review["gap_m"], 3)
        if any(round(r["counter_top_m"] + r["gap_m"], 3) != level
               for r in (d.properties["counter_review"] for d in eligible)):
            continue
        floor_id = str(payload[key]["floor_id"])
        unusable = {d.properties.get("host_wall_segment_id") for d in blocked}
        spans: dict[str, list[tuple[tuple[float, float], dict[str, Any]]]] = {}
        for point, host in _wall_device_candidates(
            key, _room_polygon(dict(payload[key])), [w for w in walls if str(w.get("room_id")) == key], hosts,
            openings, columns.get(floor_id, ()), level, sample_spacing_m=SIDE_WALL_STEP_M / 2,
            reserved_host=reserved_host, door_sweeps=sweeps.get(key, ()),
        ):
            wall_id = host["host_wall_segment_id"]
            if (wall_id not in unusable and not beside_wet_room(wall_id)
                    and not _window_in_front(point, level, floor_id, hosts, openings)):
                spans.setdefault(wall_id, []).append((point, host))
        choices = []
        for wall_id, stations in spans.items():
            row = [d for d in eligible if d in blocked or d.properties.get("host_wall_segment_id") == wall_id]
            fixed = [d for d in kitchen if d not in row]
            clear = [(p, h) for p, h in stations if all(
                math.dist(p, (d.x_m, d.y_m)) + 1e-9 >= (
                    pitch if d.device_type == "receptacle" and d.properties.get("host_wall_segment_id") == wall_id
                    else DEVICE_GAP_M) for d in fixed)]
            if len(clear) < len(row):
                continue
            # Keep the original order projected onto the new wall.
            first, last = clear[0][0], clear[-1][0]
            row.sort(key=lambda d: (d.x_m * (last[0] - first[0]) + d.y_m * (last[1] - first[1]), d.label))
            for gap in (DEVICE_GAP_M, 0.30, 0.25, 0.225, pitch):
                if gap < pitch:
                    continue
                picked: list[tuple[tuple[float, float], dict[str, Any]]] = []
                for p, h in clear:
                    if not picked or math.dist(p, picked[-1][0]) + 1e-9 >= gap:
                        picked.append((p, h))
                    if len(picked) == len(row):
                        break
                if len(picked) == len(row):
                    travel = sum(math.dist(p, (d.x_m, d.y_m)) for d, (p, _) in zip(row, picked, strict=True))
                    choices.append(((-gap, travel, first), row, picked))
                    break
        if choices:
            _, selected, positions = min(choices, key=lambda item: item[0])
            for device, (point, host) in zip(selected, positions, strict=True):
                review = device.properties["counter_review"]
                placed[str(device.id)] = replace(device, x_m=point[0], y_m=point[1], properties={
                    **device.properties, **host, "mounting_height_m": level,
                    "mounting_height_status": "derived_preliminary", "requires_engineer_signoff": True,
                    "counter_review": {**review, "result": "MOVED_TO_SIDE_WALL", "grouped": True,
                                       "minimum_pitch_m": pitch,
                                       "from_xy_m": review.get("from_xy_m", [device.x_m, device.y_m]),
                                       "from_wall_segment_id": review.get("from_wall_segment_id",
                                                                          device.properties.get("host_wall_segment_id"))}})
    for room, hidden in details:
        key, floor_id = room["room_id"], str(payload[room["room_id"]]["floor_id"])
        top = max(c["height_mm"] for c in room["counters"]) / 1000
        front = min(c["box_mm"][1] for c in room["counters"]) / 1000
        level = round(top + ABOVE_COUNTER_M, 3)
        for device_id in sorted(hidden, key=lambda i: (placed[i].label, i)):
            device = placed[device_id]
            source = {"basis": "above_utility_counter/1", "counter_top_m": top, "gap_m": ABOVE_COUNTER_M,
                      "low_level_m": device.properties["mounting_height_m"]}
            raised = {"mounting_height_m": level, "mounting_height_status": "derived_preliminary"}
            if not _window_in_front((device.x_m, device.y_m), level, floor_id, hosts, openings):
                placed[device_id] = replace(device, properties={
                    **device.properties, **raised, "counter_review": {**source, "result": "RAISED"}})
                continue
            others = [(d.x_m, d.y_m) for i, d in placed.items() if d.room_id == key and i != device_id
                      and d.mounting == "wall"]
            options = [(point, host) for point, host in _wall_device_candidates(
                key, _room_polygon(dict(payload[key])), [w for w in walls if str(w.get("room_id")) == key], hosts,
                openings, columns.get(floor_id, ()), level, sample_spacing_m=SIDE_WALL_STEP_M,
                reserved_host=reserved_host, door_sweeps=sweeps.get(key, ()),
            ) if point[1] >= front and abs(host["wall_inward_normal_xy"][0]) > 0.5
                and all(math.dist(point, other) >= DEVICE_GAP_M for other in others)]
            if not options:
                placed[device_id] = replace(device, properties={
                    **device.properties, "counter_review": {**source, "result": "WINDOW_ABOVE"}})
                continue
            point, host = min(options, key=lambda o: (
                beside_wet_room(o[1]["host_wall_segment_id"]), round(math.dist(o[0], (device.x_m, device.y_m)), 3), o[0]))
            placed[device_id] = replace(device, x_m=point[0], y_m=point[1], properties={
                **device.properties, **host, **raised, "counter_review": {
                    **source, "result": "MOVED_TO_SIDE_WALL", "from_xy_m": [device.x_m, device.y_m],
                    "from_wall_segment_id": device.properties.get("host_wall_segment_id")}})
    updated = tuple(placed[str(d.id)] for d in model.placements)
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
