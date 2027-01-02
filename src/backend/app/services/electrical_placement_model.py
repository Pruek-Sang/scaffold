"""Build source-linked preliminary electrical placements from calculated circuits."""

from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass, replace
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any, Callable, Mapping, Sequence

from app.services.electrical_review import provision
from app.services.house_traits import has_fixed_frame

if TYPE_CHECKING:
    from shapely.geometry.base import BaseGeometry


# A preliminary placement profile, not a certified installation clearance.
_PRELIMINARY_SWITCH_SEPARATION_M = 0.4
# Wall devices sit 165 mm or more from the axis, so a nearer leaf stands in front of them.
_OPEN_LEAF_COVER_MM = 300.
# A shower heater hangs this far beside the spray and at most this far from the tap, so that one short hose joins them.
_HEATER_DRY_M = 0.10
_HEATER_REACH_M = 1.50
# A 70 mm switch plate with 60 mm left on each side for the door and window frames.
_LATCH_PIER_MIN_M = 0.19


@dataclass(frozen=True)
class ElectricalPlacementDraft:
    id: uuid.UUID
    circuit_key: str
    room_id: str | None
    device_type: str
    mounting: str
    x_m: float
    y_m: float
    label: str
    source_status: str
    properties: dict[str, Any]
    floor_id: str | None = None


@dataclass(frozen=True)
class ElectricalPlacementModel:
    placements: tuple[ElectricalPlacementDraft, ...]
    issues: tuple[str, ...]
    model_hash: str


def _room_polygon(room: dict[str, Any]) -> list[tuple[float, float]]:
    raw_points = room.get("boundary_points")
    points: list[tuple[float, float]] = []
    if isinstance(raw_points, list):
        for point in raw_points:
            if (
                isinstance(point, dict)
                and point.get("x_m") is not None
                and point.get("y_m") is not None
            ):
                points.append((float(point["x_m"]), float(point["y_m"])))
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                points.append((float(point[0]), float(point[1])))
    if len(points) >= 3:
        return points

    x_m = room.get("x_m")
    y_m = room.get("y_m")
    width = room.get("width")
    length = room.get("length")
    if x_m is None or y_m is None or width is None or length is None:
        return []
    x0, y0 = float(x_m), float(y_m)
    x1, y1 = x0 + float(width), y0 + float(length)
    if x1 <= x0 or y1 <= y0:
        return []
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _point_in_polygon(
    point: tuple[float, float], polygon: Sequence[tuple[float, float]]
) -> bool:
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = previous
        x2, y2 = current
        if (y1 > y) != (y2 > y):
            intersection_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < intersection_x:
                inside = not inside
        previous = current
    return inside


def _interior_candidates(
    polygon: Sequence[tuple[float, float]],
    *,
    count: int,
) -> list[tuple[float, float]]:
    min_x = min(point[0] for point in polygon)
    max_x = max(point[0] for point in polygon)
    min_y = min(point[1] for point in polygon)
    max_y = max(point[1] for point in polygon)
    grid_size = max(8, math.ceil(math.sqrt(max(count, 1))) * 5)
    candidates = [
        (
            min_x + (column + 1) * (max_x - min_x) / (grid_size + 1),
            min_y + (row + 1) * (max_y - min_y) / (grid_size + 1),
        )
        for row in range(grid_size)
        for column in range(grid_size)
    ]
    return [point for point in candidates if _point_in_polygon(point, polygon)]


def _off_the_pipes(
    points: Sequence[tuple[float, float]], zones: Sequence[BaseGeometry],
) -> list[tuple[float, float]]:
    from shapely.geometry import Point

    return [point for point in points if not any(zone.covers(Point(point)) for zone in zones)]


def _heater_beside_shower(
    candidates: Sequence[tuple[tuple[float, float], dict[str, Any]]], walls_by_id: Mapping[str, dict[str, Any]],
    taps: Sequence[tuple[float, float]], sprays: Sequence[BaseGeometry], occupied: Sequence[tuple[float, float]],
    zones: Sequence[BaseGeometry],
) -> tuple[tuple[float, float], dict[str, Any]] | None:
    """Return a free place on the wall that carries the shower tap.

    Outside the spray it is the nearest one. Where a door, a window or a pipe takes the rest of that wall, it is the
    place in the shower farthest from the tap. That place is marked, because it needs a splash-proof unit.
    Of two such places, the one whose whole kept width is free of pipes comes before one where only the conduit is.
    """
    from shapely.geometry import LineString, Point

    from app.services.device_fronts import SPACES_M

    half, rows = SPACES_M["water_heater"][0], []
    for point, props in candidates:
        wall = walls_by_id[props["host_wall_segment_id"]]
        axis = LineString([(float(wall["start_x_m"]), float(wall["start_y_m"])),
                           (float(wall["end_x_m"]), float(wall["end_y_m"]))])
        # The tap stands on the finished face, so it is half a wall and the finish away from the axis.
        near = [math.dist(point, tap) for tap in taps
                if axis.distance(Point(tap)) <= float(wall.get("thickness_m") or 0.15) / 2 + 0.05]
        if (not near or min(near) > _HEATER_REACH_M
                or any(math.dist(point, other) < _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied)
                or not _off_the_pipes([point], zones)):
            continue
        dry = all(spray.distance(Point(point)) >= _HEATER_DRY_M for spray in sprays)
        reach = round(min(near), 4)
        # The zones already hold the pipe with its clearance, so this asks for a little more than the kept width.
        tight = any(zone.distance(Point(point)) < half for zone in zones)
        rows.append((not dry, tight, reach if dry else -reach, point, {
            **props, "shower_wall_review": {"tap_distance_m": reach, "in_spray_zone": not dry}}))
    return min(rows, key=lambda row: row[:4])[3:] if rows else None


def _fans_off_the_tap_wall(
    places: Sequence[tuple[tuple[float, float], dict[str, Any]]], walls_by_id: Mapping[str, dict[str, Any]],
    taps: Sequence[tuple[float, float]],
) -> list[tuple[tuple[float, float], dict[str, Any]]]:
    """Leave the wall of the shower tap to the heater and the pipes when another wall has a clear stretch."""
    from shapely.geometry import LineString, Point

    def carries_tap(wall: Mapping[str, Any]) -> bool:
        axis = LineString([(float(wall["start_x_m"]), float(wall["start_y_m"])),
                           (float(wall["end_x_m"]), float(wall["end_y_m"]))])
        return any(axis.distance(Point(tap)) <= float(wall.get("thickness_m") or 0.15) / 2 + 0.05 for tap in taps)

    wet = {key for key in {props["host_wall_segment_id"] for _, props in places} if carries_tap(walls_by_id[key])}
    away = [row for row in places if row[1]["host_wall_segment_id"] not in wet and not row[1]["above_opening"]]
    return away or list(places)


def _distributed_points(
    polygon: Sequence[tuple[float, float]],
    *,
    count: int,
) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    candidates = _interior_candidates(polygon, count=count)
    if not candidates:
        return []

    center = (
        sum(point[0] for point in polygon) / len(polygon),
        sum(point[1] for point in polygon) / len(polygon),
    )
    selected = [min(candidates, key=lambda point: (math.dist(point, center), point))]
    remaining = [point for point in candidates if point != selected[0]]
    while remaining and len(selected) < count:
        next_point = max(
            remaining,
            key=lambda point: (
                min(math.dist(point, chosen) for chosen in selected),
                -point[1],
                -point[0],
            ),
        )
        selected.append(next_point)
        remaining.remove(next_point)
    return selected



# Drafting allowance for the wall finish and the hinge knuckle, beyond the bare wall face.
_HINGE_FINISH_MM = 20.0
# Keeps the panel in the wall stretch that was picked, instead of choosing a new place for it.
_PANEL_SLIDE_M = 0.30


def _room_door_sweeps(
    walls: Sequence[dict[str, Any]], openings: Sequence[dict[str, Any]], *, any_hinge: bool = False,
) -> dict[str, list[BaseGeometry]]:
    from app.services.generators.dxf_generator import architectural_door_sweeps

    door_walls = [
        {**wall, **{f"{key}_mm": float(wall[f"{key}_m"]) * 1000
                    for key in ("start_x", "start_y", "end_x", "end_y")},
         **({"thickness_mm": float(wall.get("thickness_m") or 0.15) * 1000} if any_hinge else {})}
        for wall in walls
    ]
    doors = [
        {**opening, "host_wall_segment_id": opening.get("wall_segment_id") or opening.get("host_wall_segment_id"),
         "position_along_wall_mm": float(opening.get("position_along_wall_m") or 0) * 1000,
         "width_mm": float(opening.get("width_m") or 0) * 1000}
        for opening in openings if opening.get("opening_type") == "door"
    ]
    sweeps: dict[str, list[BaseGeometry]] = architectural_door_sweeps(
        doors, door_walls, 0, 0, hinge_finish_mm=_HINGE_FINISH_MM if any_hinge else None)
    return sweeps


def switch_door_problems(
    switches: Sequence[dict[str, Any]], walls: Sequence[dict[str, Any]], openings: Sequence[dict[str, Any]],
    lights: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """Name every saved room switch that a door hides or that has no wall, height or control path."""
    from shapely.geometry import Point

    sweeps = _room_door_sweeps(walls, openings)
    problems = []
    for switch in switches:
        point = Point(float(switch["x_m"]) * 1000, float(switch["y_m"]) * 1000)
        if any(sweep.covers(point) for sweep in sweeps.get(str(switch["room_id"]), [])):
            problems.append(f"{switch['label']} is inside a door swing")
        if switch["host_wall_segment_id"] is None or switch["mounting_height_m"] is None:
            problems.append(f"{switch['label']} has no wall or no mounting height")
        props = switch["properties"] or {}
        paths = props.get("door_clear_control_paths")
        targets = props.get("controlled_device_ids")
        if (not isinstance(paths, dict) or not isinstance(targets, list) or not targets
                or not all(isinstance(k, str) and k for k in targets)
                or set(paths) != set(targets) or len(paths) != len(targets)
                or any(not isinstance(path, (list, tuple)) or len(path) < 2 for path in paths.values())):
            problems.append(f"{switch['label']} has a light without a clear control path")
            continue
        for target, vertices in paths.items():
            if any(not isinstance(vertex, (tuple, list)) or len(vertex) != 3
                   or any(type(value) not in (int, float) or not math.isfinite(value) for value in vertex)
                   for vertex in vertices):
                problems.append(f"{switch['label']} has invalid coordinates for {target}")
                continue
            if math.dist(vertices[0][:2], (point.x, point.y)) > 0.1:
                problems.append(f"{switch['label']} control path starts away from its switch")
            if lights is None:
                continue
            light = lights.get(target)
            if (not light or str(light["room_id"]) != str(switch["room_id"])
                    or math.dist(vertices[-1][:2], (float(light["x_m"]) * 1000, float(light["y_m"]) * 1000)) > 0.1):
                problems.append(f"{switch['label']} control path misses its own light {target}")
    return problems


def _coordinate_room_controls(
    placements: list[ElectricalPlacementDraft], rooms: dict[str, dict[str, Any]],
    sweeps_by_room: dict[str, list[BaseGeometry]], issues: list[str], *, fixed_lights: bool = False,
) -> None:
    from app.services.generators.rcp_control_geometry import (
        RCP_LIGHT_RADIUS_MM, RCP_SWITCH_RADIUS_MM, door_clear_control_vertices,
    )

    def persisted_mm(metres: float) -> float:
        # Electrical device anchors are stored as PostgreSQL NUMERIC(10,4) metres.
        return float(Decimal(str(metres)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) * 1000)

    def coordinates(device: ElectricalPlacementDraft) -> tuple[float, float]:
        return persisted_mm(device.x_m), persisted_mm(device.y_m)

    by_id = {str(device.id): index for index, device in enumerate(placements)}
    room_devices: dict[str, list[int]] = {}
    links: list[tuple[int, int, str]] = []
    for index, device in enumerate(placements):
        room_id = device.room_id
        if room_id is None or room_id not in rooms or device.device_type not in {"light", "switch"}:
            continue
        room_devices.setdefault(room_id, []).append(index)
        if device.device_type == "switch" and not device.properties.get("stair_shaft_id"):
            links.extend((index, by_id[target], room_id) for target in device.properties["controlled_device_ids"])

    for relocate in ((False,) if fixed_lights else (True, False)):
        for switch_index, light_index, room_id in links:
            switch, light = placements[switch_index], placements[light_index]
            boundary = [(x * 1000, y * 1000) for x, y in _room_polygon(rooms[room_id])]
            outside = light.mounting == "wall"
            if outside:
                if relocate:
                    continue
                boundary = _through_the_wall(boundary, light)
            symbols = [
                (coordinates(placements[index]), RCP_SWITCH_RADIUS_MM
                 if placements[index].device_type == "switch" else RCP_LIGHT_RADIUS_MM)
                for index in room_devices[room_id] if index not in (switch_index, light_index)
            ]
            vertices = door_clear_control_vertices(
                coordinates(switch), coordinates(light), boundary,
                sweeps=sweeps_by_room.get(room_id, []), protected_symbols=symbols, relocate_light=relocate,
            )
            if relocate:
                if vertices and math.dist(coordinates(light), vertices[-1][:2]) > .1:
                    x, y, _ = vertices[-1]
                    placements[light_index] = replace(
                        light, x_m=x / 1000, y_m=y / 1000,
                        properties={**light.properties, "room_door_clearance_adjusted": True},
                    )
                continue
            switch.properties.setdefault("door_clear_control_paths", {})[str(light.id)] = vertices
            if not vertices:
                issues.append(f"{switch.circuit_key}:{room_id}:{light.label}:RCP_CONTROL_DOOR_CLEARANCE_NEEDS_REVIEW")


def _even_lamp_points(
    polygon: Sequence[tuple[float, float]], count: int, sweeps: Sequence[BaseGeometry],
) -> list[tuple[float, float]]:
    """Rows of equal bays with half a bay to each wall, or nothing when this plain layout does not suit the room."""
    from shapely.geometry import Point, Polygon

    from app.services.generators.rcp_control_geometry import DOOR_CONTROL_CLEARANCE_MM, RCP_LIGHT_RADIUS_MM

    room = Polygon(polygon)
    left, low, right, high = room.bounds
    width, depth = right - left, high - low
    if count < 2 or not room.is_valid or room.area < width * depth * (1 - 1e-6):
        return []

    def stretch(columns: int) -> float:
        bay, row = width / columns, depth / (count // columns)
        return float(max(bay / row, row / bay))

    columns = min((n for n in range(1, count + 1) if count % n == 0), key=stretch)
    if stretch(columns) > 3:
        return []
    rows = count // columns
    points = [(left + width * (i + 0.5) / columns, low + depth * (j + 0.5) / rows)
              for j in range(rows) for i in range(columns)]
    # A lamp symbol over an open leaf would be moved later. Such a room keeps the earlier search.
    reach = DOOR_CONTROL_CLEARANCE_MM + RCP_LIGHT_RADIUS_MM
    if any(sweep.distance(Point(x * 1000, y * 1000)) < reach for x, y in points for sweep in sweeps):
        return []
    return points


def _wall_device_candidates(
    room_id: str,
    polygon: Sequence[tuple[float, float]],
    room_walls: Sequence[dict[str, Any]],
    walls_by_id: dict[str, dict[str, Any]],
    openings: Sequence[dict[str, Any]],
    column_coords: Sequence[tuple[float, float]],
    height_m: float | None,
    *,
    sample_spacing_m: float = 0.34,
    door_clearance_mm: float = 65.,
    latch: tuple[float, float] | None = None,
    reserved_host: dict[str, Any] | None = None,
    door_sweeps: Sequence[BaseGeometry] = (),
) -> list[tuple[tuple[float, float], dict[str, Any]]]:
    """Choose solid wall stretches, checking adjacent openings in the same coordinates."""
    from shapely.geometry import LineString, Point, Polygon

    from app.services.calculators.wall_span_ledger import free_wall_intervals
    boundary = Polygon(polygon)
    if not boundary.is_valid:
        return []
    floor_ids = {wall.get("floor_id") for wall in room_walls}
    same_floor_openings = [opening for opening in openings if opening.get("floor_id") in floor_ids]
    sweeps = [sweep.buffer(door_clearance_mm) for sweep in door_sweeps]
    candidates: list[tuple[tuple[float, float], dict[str, Any]]] = []

    def add(axis: LineString, wall: dict[str, Any], station: float, offset: float, **extra: Any) -> None:
        (x0, y0), (x1, y1) = axis.coords
        ux, uy = (x1 - x0) / axis.length, (y1 - y0) / axis.length
        anchor = axis.interpolate(station)
        constraint = wall.get("_plate_clearance")
        if constraint:
            plate, lane, landing_anchors = constraint
            offset = float(wall["thickness_m"]) / 2 + plate["projection_mm"] / 2000
        for nx, ny in ((-uy, ux), (uy, -ux)):
            point = (round(anchor.x + nx * offset, 4), round(anchor.y + ny * offset, 4))
            if constraint:
                from app.services.calculators.clearance_geometry import plate_footprint_mm

                if any(math.dist(point, other) < _PRELIMINARY_SWITCH_SEPARATION_M for other in landing_anchors):
                    continue
                if lane.intersects(plate_footprint_mm(plate, point, (nx, ny))):
                    continue
            if (boundary.covers(Point(point)) and not any(
                sweep.intersects(Point(point[0] * 1000, point[1] * 1000)) for sweep in sweeps
            )):
                candidates.append((point, {
                    "host_wall_segment_id": str(wall["id"]),
                    "position_along_wall_m": round(station, 4),
                    "wall_inward_normal_xy": [round(nx, 6), round(ny, 6)],
                    "host_wall_status": "derived_preliminary_host",
                    "mounting_height_m": height_m, **extra,
                }))
                return

    for wall in sorted(room_walls, key=lambda row: str(row["id"])):
        x0, y0, x1, y1 = (float(wall[key]) for key in ("start_x_m", "start_y_m", "end_x_m", "end_y_m"))
        axis = LineString([(x0, y0), (x1, y1)])
        length = axis.length
        if length < 0.45:
            continue
        edges: list[tuple[float, float]] = []
        blocked: list[tuple[float, float]] = []
        host_ids = {str(wall["id"])}
        if wall.get("adjacent_wall_segment_id"):
            host_ids.add(str(wall["adjacent_wall_segment_id"]))
        for opening in same_floor_openings:
            host_id = str(opening.get("wall_segment_id") or opening.get("host_wall_segment_id") or "")
            if host_id not in host_ids:
                continue
            sill = opening.get("sill_height_m")
            if (opening.get("opening_type") == "window" and sill is not None and
                    height_m is not None and height_m + 0.15 < float(sill)):
                continue
            host = walls_by_id[host_id]
            host_axis = LineString([(float(host["start_x_m"]), float(host["start_y_m"])),
                                    (float(host["end_x_m"]), float(host["end_y_m"]))])
            start = float(opening.get("position_along_wall_m") or 0)
            end = start + float(opening.get("width_m") or 0)
            a, b = sorted(axis.project(host_axis.interpolate(t)) for t in (start, end))
            edges.append((a, b))
            blocked.append((a - 0.12, b + 0.12))
        if reserved_host and reserved_host["host_wall_segment_id"] == str(wall["id"]):
            station = float(reserved_host["position_along_wall_m"])
            blocked.append((station - 0.36, station + 0.36))
        for x_m, y_m in column_coords:
            pin = Point(x_m, y_m)
            if axis.distance(pin) <= 0.23:
                station = axis.project(pin)
                blocked.append((station - 0.23, station + 0.23))
        offset = max(0.165, float(wall.get("thickness_m") or 0.15) / 2 + 0.09)
        for start, end in free_wall_intervals(length, blocked, edge_clearance_m=0.20):
            samples = int((end - start) / sample_spacing_m)
            stations = [start + (i + 0.5) * (end - start) / samples for i in range(samples)]
            if latch is not None and samples:
                # Compare both ends of each already-cleared wall span, keeping a 10 mm rounding reserve.
                stations.extend((start + 0.01, end - 0.01))
            for station in stations:
                add(axis, wall, station, offset)
        pier = _latch_pier(axis, edges, latch) if latch is not None else None
        if pier is not None:
            width, middle = pier
            others = blocked[len(edges):]
            if not any(a - 0.035 < middle < b + 0.035 for a, b in others):
                add(axis, wall, middle, offset, entry_latch_pier_mm=round(width * 1000, 1))
    return candidates


def _latch_pier(
    axis: Any, edges: Sequence[tuple[float, float]], latch: tuple[float, float],
) -> tuple[float, float] | None:
    """Measure the wall between the latch and the next opening when it only fits one switch plate."""
    from shapely.geometry import Point

    pin = Point(latch)
    if axis.distance(pin) > 1e-6:
        return None
    at = axis.project(pin)
    own = next(((a, b) for a, b in edges if min(abs(a - at), abs(b - at)) < 1e-6), None)
    if own is None:
        return None
    ahead = abs(own[1] - at) < 1e-6
    ends = [a - at for a, _ in edges if a > at] if ahead else [at - b for _, b in edges if b < at]
    if not ends:
        return None
    width = min(ends)
    # A wider pier already has ordinary candidates with the full opening clearance.
    if not _LATCH_PIER_MIN_M <= width < 0.45:
        return None
    return width, at + width / 2 if ahead else at - width / 2


def _receptacle_hosts(
    room_id: str,
    polygon: Sequence[tuple[float, float]],
    room_walls: Sequence[dict[str, Any]],
    walls_by_id: dict[str, dict[str, Any]],
    openings: Sequence[dict[str, Any]],
    column_coords: Sequence[tuple[float, float]],
    height_m: float | None,
    count: int,
    *,
    sample_spacing_m: float = 0.34,
    reserved_host: dict[str, Any] | None = None,
    door_sweeps: Sequence[BaseGeometry] = (),
    clear_of: Sequence[tuple[float, float]] = (),
    away_from: Sequence[BaseGeometry] = (),
) -> list[tuple[tuple[float, float], dict[str, Any]]]:
    from shapely.geometry import Point

    candidates = [option for option in _wall_device_candidates(
        room_id, polygon, room_walls, walls_by_id, openings, column_coords, height_m,
        sample_spacing_m=sample_spacing_m, reserved_host=reserved_host, door_sweeps=door_sweeps,
    ) if all(math.dist(option[0], other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in clear_of)]
    for _, properties in candidates:
        properties.update(
            placement_basis="clear_room_wall_span_and_calculated_device_inventory",
            placement_profile_id="residential-room-wall-receptacle/1",
        )
    if not candidates:
        return []

    def dry(candidate: tuple[tuple[float, float], dict[str, Any]]) -> float:
        """Plan distance to the nearest shower. It ranks the walls of a wet room and approves none of them."""
        return round(min((body.distance(Point(candidate[0])) for body in away_from), default=0.0), 3)

    first = min(candidates, key=lambda candidate: (-dry(candidate), candidate[0][1], candidate[0][0]))
    selected = [first]
    candidates.remove(first)
    while len(selected) < count and candidates:
        def spacing(candidate):
            point, _properties = candidate
            return min(math.dist(point, item[0]) for item in selected), -point[0], -point[1]

        apart = [candidate for candidate in candidates if spacing(candidate)[0] >= 0.33]
        if not apart:
            break
        chosen = max(apart, key=lambda candidate: (dry(candidate), *spacing(candidate)))
        selected.append(chosen)
        candidates.remove(chosen)
    return selected


def _behind_leaf(anchor: Any, sweeps: Sequence[BaseGeometry], latch_of: Sequence[BaseGeometry] = ()) -> bool:
    return any(sweep.distance(anchor) < _OPEN_LEAF_COVER_MM for sweep in sweeps
               if not any(sweep.equals(own) for own in latch_of))


def _reserve_switch(
    switch_options: Sequence[tuple[tuple[float, float], dict[str, Any]]],
    lights: Sequence[tuple[float, float]],
    current: list[tuple[tuple[float, float], dict[str, Any]]],
    door_sweeps: Sequence[BaseGeometry],
    entry_sweeps: Sequence[BaseGeometry],
    arrange: Callable[[tuple[float, float]], list[tuple[tuple[float, float], dict[str, Any]]]],
    latch: tuple[float, float] | None = None,
) -> tuple[tuple[float, float], list[tuple[tuple[float, float], dict[str, Any]]]] | None:
    """Move outlets aside when they leave the switch of a room no wall.

    Keep the outlet set if possible. At the entry first look for an accessible
    wall by the latch, preserving the entire calculated inventory.
    """
    from shapely.geometry import Point

    def clear(point: tuple[float, float], others: Sequence[tuple[float, float]]) -> bool:
        return all(math.dist(point, other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in others)

    options = [point for point, _ in switch_options if clear(point, lights)]
    if not options or (not entry_sweeps and any(clear(point, [host[0] for host in current]) for point in options)):
        return None

    beside_latch = {point for point, row in switch_options if "entry_latch_pier_mm" in row}

    def preference(point: tuple[float, float]) -> tuple[bool, float, tuple[float, float]]:
        anchor = Point(point[0] * 1000, point[1] * 1000)
        # An open leaf hides the wall beside its hinge. It never reaches the pier beside its latch.
        hidden = _behind_leaf(anchor, door_sweeps, entry_sweeps if point in beside_latch else ())
        distance = (math.dist(point, latch) * 1000 if latch is not None
                    else min((sweep.distance(anchor) for sweep in entry_sweeps or door_sweeps), default=0.))
        return hidden, distance, point

    for point in sorted(options, key=preference):
        if clear(point, [host[0] for host in current]):
            return point, current
        hosts = arrange(point)
        if len(hosts) == len(current):
            return point, hosts
    return None


def structural_columns_by_floor(
    architecture: dict[str, Any],
) -> dict[str, list[tuple[float, float]]]:
    """Read the same frozen Civil V2 geometry as CAD, retaining floor ownership."""
    ancillary = architecture.get("ancillary_geometry") or {}
    run_id = architecture.get("design_run_id")
    grouped: dict[str, list[tuple[float, float]]] = {}
    for column in ancillary.get("columns_v2") or []:
        if run_id and column.get("design_run_id") and str(column["design_run_id"]) != str(run_id):
            raise ValueError("Structural column belongs to another design run")
        if not column.get("floor_id"):
            raise ValueError("Structural column is missing its source floor")
        x, y = column.get("x_m"), column.get("y_m")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                   for v in (x, y)):
            raise ValueError("Structural column requires finite coordinates in metres")
        grouped.setdefault(str(column["floor_id"]), []).append((float(x), float(y)))
    return grouped


def review_panel_space(
    panel: dict[str, Any], architecture: dict[str, Any], choice: dict[str, Any], *, detail_sweeps: bool = False,
    any_hinge: bool = True,
) -> dict[str, Any]:
    """Check a draft cabinet on its own wall. Keep the CAD symbol anchor unchanged.

    The drawing does not fix where a hinge sits in the wall, so a clear result has to hold for every position.
    """
    from shapely.affinity import scale
    from shapely.geometry import Polygon, box

    result: dict[str, Any] = {
        "status": "needs_data", "profile": choice["panel_profile"], "source_sha256": choice["sha256"],
        "panel_id": panel["panel_id"], "floor_id": panel["floor_id"], "installation_verified": False,
    }
    floor_id = str(panel["floor_id"])
    floors = [f for f in architecture.get("floors", []) if str(f.get("id")) == floor_id]
    walls = [w for w in architecture.get("walls", []) if str(w.get("floor_id")) == floor_id]
    hosts = [w for w in walls if str(w["id"]) == panel["host_wall_segment_id"]
             and str(w["room_id"]) == panel["room_id"]]
    if len(floors) != 1 or len(hosts) != 1:
        return result
    host = hosts[0]
    base = floors[0].get("level_z_m")
    thickness = host.get("thickness_m")
    height = host.get("height_m")
    if (not all(type(v) in (int, float) and math.isfinite(v) for v in (base, thickness, height))
            or thickness <= 0 or height <= 0):
        return result
    coords = sorted(
        (v for v in architecture.get("boundaries", []) if str(v["room_id"]) == panel["room_id"]
         and str(v.get("floor_id", floor_id)) == floor_id), key=lambda v: v["vertex_order"],
    )
    if len(coords) < 3:
        return result
    room = Polygon([(v["x_m"], v["y_m"]) for v in coords])
    if room.is_empty or not room.is_valid:
        return result
    record = choice["panel"]
    dims = record["dimensions_mm"]
    clear = record["working_clearance_mm"]
    width, depth, tall = (dims[k] / 1000 for k in ("width", "depth", "height"))
    work_width, work_depth = clear["width"] / 1000, clear["depth"] / 1000
    centre = record["mounting_center_height_m"]
    x, y = host["start_x_m"], host["start_y_m"]
    dx, dy = host["end_x_m"] - x, host["end_y_m"] - y
    length = math.hypot(dx, dy)
    nx, ny = panel["wall_inward_normal_xy"]
    station = panel["position_along_wall_m"]
    if (not math.isfinite(length) or not length or not math.isfinite(station)
            or not math.isclose(math.hypot(nx, ny), 1, abs_tol=1e-6)
            or abs(nx * dx + ny * dy) > 1e-6 * length):
        return result
    tx, ty = dx / length, dy / length
    ax = x + tx * station + nx * thickness / 2
    ay = y + ty * station + ny * thickness / 2

    def footprint(span: float, start: float, stop: float) -> list[list[float]]:
        return [[ax + tx * u + nx * v, ay + ty * u + ny * v]
                for u, v in ((-span / 2, start), (span / 2, start), (span / 2, stop), (-span / 2, stop))]

    cabinet = footprint(width, 0, depth)
    work = footprint(work_width, depth, depth + work_depth)
    zone = Polygon(cabinet).union(Polygon(work))
    hits: list[str] = []
    if min(station, length - station) < width / 2 or centre - tall / 2 < 0 or centre + tall / 2 > height:
        hits.append("wall_extent")
    if not room.covers(zone):
        hits.append("room_boundary")
    openings = [o for o in architecture.get("openings", []) if str(o.get("floor_id")) == floor_id]
    door_sweeps = _room_door_sweeps(walls, openings, any_hinge=any_hinge)
    zone_mm = scale(zone, xfact=1000, yfact=1000, origin=(0, 0))
    if any(zone_mm.intersects(sweep) for sweeps in door_sweeps.values() for sweep in sweeps):
        hits.append("door_swing")
        if detail_sweeps:
            # Keep boundary contact as an obstruction even when its intersection has zero area.
            contacts = []
            for label, outline in (("cabinet", cabinet), ("working_space", work)):
                footprint_mm = scale(Polygon(outline), xfact=1000, yfact=1000, origin=(0, 0))
                if any(footprint_mm.intersects(sweep) for sweeps in door_sweeps.values() for sweep in sweeps):
                    contacts.append(label)
            result["door_swing_zones"] = contacts
    columns = (architecture.get("ancillary_geometry") or {}).get("columns_v2") or []
    incomplete = not any(str(col.get("floor_id")) == floor_id for col in columns)
    for col in columns:
        if str(col.get("floor_id")) != floor_id:
            continue
        if architecture.get("design_run_id") and str(col.get("design_run_id")) != str(architecture["design_run_id"]):
            raise ValueError("Panel check received a column from another run")
        w, d = col.get("section_width_m"), col.get("section_depth_m")
        if not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (w, d)):
            incomplete = True
            continue
        cx, cy = col["x_m"], col["y_m"]
        if not (math.isfinite(cx) and math.isfinite(cy)):
            incomplete = True
            continue
        if zone.intersects(box(cx - w / 2, cy - d / 2, cx + w / 2, cy + d / 2)):
            hits.append("column:" + str(col.get("id")))
    result.update(
        status="review_obstruction" if hits else "needs_data" if incomplete else "plan_screened",
        cabinet_xy_m=cabinet, working_xy_m=work, bottom_z_m=base + centre - tall / 2,
        top_z_m=base + centre + tall / 2, mounting_center_above_floor_m=centre,
        door_swing_deg=clear["door_swing_deg"], obstacles=hits, host_wall_segment_id=host["id"],
        door_hinge_basis="any_position_in_wall" if any_hinge else "wall_centreline",
    )
    return result


def locate_main_panel(
    *, rooms: Sequence[dict[str, Any]], architecture: dict[str, Any], panel_id: str,
    column_coords: Sequence[tuple[float, float]] = (),
    panel_choice: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Pick one preliminary source-backed ground-floor position for the service panel."""
    by_room: dict[str, list[dict[str, Any]]] = {}
    for row in architecture.get("boundaries") or []:
        by_room.setdefault(str(row["room_id"]), []).append(row)
    walls = {str(row["id"]): row for row in architecture.get("walls") or []}
    priority = {"foyer": 0, "hallway": 1, "living_room": 2, "living": 2, "dining_room": 3, "utility": 4}
    pilot = architecture.get("pilot_layout") or {}
    if has_fixed_frame(pilot):
        # A reviewed plan keeps the panel at its entrance rooms, also when the narrow hall has a free wall.
        priority["hallway"] = 5
    eligible = [
        room for room in rooms
        if room["floor_number"] == 1 and room.get("type") in priority
        and room.get("slot_type", room["type"]) in priority and str(room["id"]) in by_room
    ]
    floor_columns = structural_columns_by_floor(architecture)
    # The symbol can miss a swing while the cabinet or its working space still intersects it.
    # Keep the original candidate visible for review if every alternative is obstructed.
    fallback = None
    # Free of every known obstacle, while the column register of the floor is still missing.
    unconfirmed = None
    # HIP can run before a cabinet is chosen. Reflect its wall ranking even then,
    # so LP-1 and the downstream circuit lengths share the same handedness.
    mirror = bool(pilot.get("mirror_x") and (panel_choice or pilot.get("archetype_id") == "SC-2F-HIP"))

    # Rank by the position in the house, so a room swap leaves the panel on the same wall.
    for room in sorted(eligible, key=lambda row: (
        priority[row.get("slot_type", row["type"])], row.get("slot_name", row["name"]),
        str(row.get("room_code") or row["id"]),
    )):
        room_id = str(room["id"])
        vertices = sorted(by_room[room_id], key=lambda row: int(row["vertex_order"]))
        polygon = [(float(row["x_m"]), float(row["y_m"])) for row in vertices]
        if len(polygon) < 3:
            continue
        room_walls = [wall for wall in walls.values() if str(wall["room_id"]) == room_id]

        def stations(spacing_m: float) -> list[tuple[tuple[float, float], dict[str, Any]]]:
            found = _wall_device_candidates(
                room_id, polygon, room_walls, walls, architecture.get("openings") or [],
                floor_columns.get(str(room["floor_id"]), column_coords), None, sample_spacing_m=spacing_m,
            )
            # Rank in plan space. A mirrored floor should also mirror the X tie-break.
            return sorted(found, key=lambda opt: (opt[0][1], -opt[0][0] if mirror else opt[0][0]))

        def placed(option: tuple[tuple[float, float], dict[str, Any]]) -> dict[str, Any]:
            (x_m, y_m), host = option
            return {
                "schema": "scaffold.service_panel_placement/1",
                "panel_id": panel_id, "floor_number": 1, "floor_id": str(room["floor_id"]),
                "room_id": room_id, "room_name": room["name"],
                "x_m": x_m, "y_m": y_m, "host_wall_segment_id": host["host_wall_segment_id"],
                "position_along_wall_m": host["position_along_wall_m"],
                "wall_inward_normal_xy": host["wall_inward_normal_xy"],
                "source_status": "derived_preliminary",
                "mounting_height_status": "needs_data",
                "placement_basis": "clear_ground_floor_wall",
            }

        for option in stations(0.60):
            candidate = placed(option)
            if panel_choice is None:
                return candidate
            review = review_panel_space(candidate, architecture, panel_choice)
            if review["status"] == "plan_screened":
                return candidate
            if (review.get("obstacles") == ["door_swing"] and review_panel_space(
                    candidate, architecture, panel_choice, any_hinge=False)["status"] == "plan_screened"):
                # Only the hinge position is in doubt. Slide along the same clear wall before leaving it.
                station = candidate["position_along_wall_m"]
                near = [row for row in map(placed, stations(0.05))
                        if row["host_wall_segment_id"] == candidate["host_wall_segment_id"]
                        and abs(row["position_along_wall_m"] - station) <= _PANEL_SLIDE_M]
                for shifted in sorted(near, key=lambda row: round(abs(row["position_along_wall_m"] - station), 3)):
                    if review_panel_space(shifted, architecture, panel_choice)["status"] == "plan_screened":
                        return shifted
            if fallback is None:
                fallback = candidate
            if unconfirmed is None and review.get("obstacles") == []:
                unconfirmed = candidate
    return unconfirmed or fallback


def _room_counts(circuit: dict[str, Any]) -> dict[str, int]:
    raw_counts = circuit.get("device_counts_by_room")
    if isinstance(raw_counts, dict):
        counts = {
            str(room_id): int(value)
            for room_id, value in raw_counts.items()
            if str(room_id) and int(value) > 0
        }
        if counts:
            return counts

    room_ids = [str(value) for value in circuit.get("room_ids", []) if str(value)]
    quantity = max(int(circuit.get("quantity", 1) or 1), 1)
    if not room_ids:
        return {}
    counts = {room_id: 0 for room_id in room_ids}
    for index in range(quantity):
        counts[room_ids[index % len(room_ids)]] += 1
    return {room_id: count for room_id, count in counts.items() if count > 0}


def _indoor_counts(circuit: dict[str, Any]) -> dict[str, int]:
    """Counts per room without the entrance light, which stands outside the room that owns it."""
    counts = _room_counts(circuit)
    entry = circuit.get("entry_light")
    if entry:
        counts[str(entry["room_id"])] -= 1
    return {room_id: count for room_id, count in counts.items() if count > 0}


def _entry_pair(
    design_run_id: uuid.UUID, circuit: dict[str, Any], entrance: dict[str, Any], source_model_hash: str,
    options: Sequence[tuple[tuple[float, float], dict[str, Any]]], occupied: Sequence[tuple[float, float]],
    polygon: Sequence[tuple[float, float]], sweeps: Sequence[BaseGeometry], issues: list[str],
) -> list[ElectricalPlacementDraft]:
    """The wall light outside the front door and its own switch inside, near the same door."""
    from shapely.geometry import Point

    key, room_id = str(circuit["circuit_id"]), str(entrance["room_id"])
    indoor = _indoor_counts(circuit)
    index = indoor.get(room_id, 0) + 1
    common = {
        "circuit_id": key, "room_id": room_id, "source_ref": dict(circuit.get("source_ref") or {}),
        "source_model_hash": source_model_hash, "placement_basis": entrance["schema"],
        "requires_engineer_signoff": True,
    }
    light = ElectricalPlacementDraft(
        id=_stable_id(design_run_id, circuit_key=key, room_id=room_id, device_type="light", index=index),
        circuit_key=key, room_id=room_id, device_type="light", mounting="wall",
        x_m=entrance["x_m"], y_m=entrance["y_m"], label=_display_code("L", key, sum(indoor.values()) + 1),
        source_status="derived_preliminary",
        properties={
            **common, "device_index": index, "circuit_device_index": sum(indoor.values()) + 1,
            "device_count_in_room": index, "host_wall_segment_id": entrance["host_wall_segment_id"],
            "position_along_wall_m": entrance["position_along_wall_m"],
            "wall_inward_normal_xy": entrance["outward_normal_xy"], "host_wall_status": "derived_preliminary_host",
            "mounting_height_m": entrance["mounting_height_m"], "mounting_height_status": "derived_preliminary",
            "mounting_height_source": {
                "basis": entrance["schema"], "floor_id": entrance["floor_id"], "room_id": room_id,
                "door_id": entrance["door_id"], "element_id": entrance["host_wall_segment_id"],
                "height_m": entrance["mounting_height_m"], "ingress_protection": "NEEDS_ENGINEER_INPUT",
            },
        },
    )
    door = Point(entrance["x_m"] * 1000, entrance["y_m"] * 1000)

    def rank(option: tuple[tuple[float, float], dict[str, Any]]) -> tuple[bool, float, tuple[float, float]]:
        spot = Point(option[0][0] * 1000, option[0][1] * 1000)
        return _behind_leaf(spot, sweeps), spot.distance(door), option[0]

    host: dict[str, Any] = {"host_wall_status": "needs_data"}
    free = [row for row in options if all(
        math.dist(row[0], other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied)]
    if free:
        point, host = min(free, key=rank)
    else:
        spots = _interior_candidates(polygon, count=1)
        point = max(spots, key=lambda spot: (min((math.dist(spot, other) for other in occupied), default=0.), spot))
        issues.append(f"{key}:{room_id}:ENTRY_SWITCH_WALL_HOST_NEEDS_REVIEW")
    number = 2 if room_id in indoor else 1
    switch = ElectricalPlacementDraft(
        id=_stable_id(design_run_id, circuit_key=key, room_id=room_id, device_type="switch", index=number),
        circuit_key=key, room_id=room_id, device_type="switch", mounting="wall", x_m=point[0], y_m=point[1],
        label=_display_code("SW", key, len(indoor) + 1), source_status="derived_preliminary",
        properties={
            **common, "device_index": number, "controlled_device_ids": [str(light.id)],
            "controlled_device_keys": [_placement_semantic_key(light)], **host,
            "placement_profile_id": "residential-room-wall-switch/1", "entry_light_switch": True,
            "mounting_height_status": "frozen_run_default" if host.get("mounting_height_m") else "needs_data",
            "preliminary_separation_m": _PRELIMINARY_SWITCH_SEPARATION_M,
        },
    )
    return [light, switch]


def _through_the_wall(boundary: list[tuple[float, float]], light: ElectricalPlacementDraft) -> list[tuple[float, float]]:
    """Room outline in mm with a passage through the wall to a light on its outer face."""
    from shapely.geometry import LineString, Polygon

    nx, ny = light.properties["wall_inward_normal_xy"]
    x, y = light.x_m * 1000, light.y_m * 1000
    lane = LineString([(x + 160 * nx, y + 160 * ny), (x - 500 * nx, y - 500 * ny)]).buffer(160, cap_style="flat")
    joined = Polygon(boundary).union(lane)
    return [(a, b) for a, b, *_ in joined.exterior.coords[:-1]] if isinstance(joined, Polygon) else boundary


def _stable_id(
    design_run_id: uuid.UUID,
    *,
    circuit_key: str,
    room_id: str,
    device_type: str,
    index: int,
) -> uuid.UUID:
    return uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"scaffold:{design_run_id}:{circuit_key}:{room_id}:{device_type}:{index}",
    )


def _model_hash(placements: Sequence[ElectricalPlacementDraft]) -> str:
    semantic_key_by_id = {
        str(item.id): _placement_semantic_key(item) for item in placements
    }
    payload = [
        {
            "circuit_key": item.circuit_key,
            "room_id": item.room_id,
            **({"floor_id": item.floor_id} if item.room_id is None else {}),
            "device_type": item.device_type,
            "device_index": int(item.properties.get("device_index", 1)),
            "mounting": item.mounting,
            "label": item.label,
            "x_m": round(item.x_m, 4),
            "y_m": round(item.y_m, 4),
            **{key: item.properties[key] for key in (
                "position_along_wall_m", "wall_inward_normal_xy", "mounting_height_m",
            ) if key in item.properties},
            **({"door_clear_control_paths": {
                semantic_key_by_id[target]: vertices
                for target, vertices in item.properties["door_clear_control_paths"].items()
            }} if "door_clear_control_paths" in item.properties else {}),
            "controls": sorted(
                semantic_key_by_id[controlled_id]
                for controlled_id in item.properties.get(
                    "controlled_device_ids", []
                )
                if controlled_id in semantic_key_by_id
            ),
        }
        for item in placements
    ]
    payload.sort(
        key=lambda row: (
            row["circuit_key"],
            row["room_id"] or "",
            row["device_type"],
            row["device_index"],
        )
    )
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _placement_semantic_key(item: ElectricalPlacementDraft) -> str:
    return ":".join(
        (
            item.circuit_key,
            item.room_id or f"floor:{item.floor_id}",
            item.device_type,
            str(int(item.properties.get("device_index", 1))),
        )
    )


def _display_code(prefix: str, circuit_key: str, index: int) -> str:
    suffix = f"-{index}"
    available = 50 - len(prefix) - 1 - len(suffix)
    key = circuit_key
    if len(key) > available:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
        key = f"{key[:available - 13]}-{digest}"
    return f"{prefix}-{key}{suffix}"


def _dedicated_count(value: Any, *, circuit_key: str, allow_zero: bool = False) -> int:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        number = math.nan
    if (isinstance(value, bool) or not math.isfinite(number)
            or number < (0 if allow_zero else 1) or not number.is_integer()):
        raise ValueError(
            f"ELECTRICAL_PLACEMENT_QUANTITY_INVALID: {circuit_key} requires a whole inventory count"
        )
    return int(number)


def _stair_placements(
    circuit: dict[str, Any], *, design_run_id: uuid.UUID, source_model_hash: str,
    switch_mounting_height_m: float | None = None,
) -> list[ElectricalPlacementDraft]:
    from shapely.geometry import Point, Polygon

    group = circuit["stair_lighting_group"]
    key = str(circuit["circuit_id"])
    error = f"ELECTRICAL_STAIR_PLACEMENT_SOURCE_INVALID: {key}"
    if not isinstance(group, dict) or group.get("schema") != "scaffold.stair_lighting_group/1":
        raise ValueError(error)
    locations = group.get("floor_locations", [])
    source_ref = circuit.get("source_ref", {})
    if (circuit.get("type") != "lighting" or circuit.get("room_ids")
            or circuit.get("device_counts_by_room") or len(locations) != 2
            or circuit.get("quantity") != len(locations)
            or group.get("light_quantity") != len(locations)
            or group.get("switch_topology") != "two_location"
            or circuit.get("floor_number") != group.get("owner_floor_number")
            or any(source_ref.get(field) != group.get(field) or not group.get(field)
                   for field in ("stair_shaft_id", "control_group_id", "stair_geometry_sha256"))):
        raise ValueError(error)
    floor_ids = [row["floor_id"] for row in locations]
    if (len(set(floor_ids)) != len(locations) or floor_ids != group.get("served_floor_ids")
            or floor_ids[0] != group.get("owner_floor_id")):
        raise ValueError(error)
    for row in locations:
        uuid.UUID(row["floor_id"])
        polygon = Polygon(row["landing_vertices_m"])
        anchors = [Point(row[name]["x_m"], row[name]["y_m"])
                   for name in ("light_anchor_m", "switch_anchor_m")]
        if (not polygon.is_valid or polygon.is_empty
                or not all(polygon.contains(point) for point in anchors)
                or anchors[0].distance(anchors[1]) <= 0
                or not math.isclose(anchors[0].distance(anchors[1]),
                                    group["preliminary_switch_separation_m"], abs_tol=1e-9)):
            raise ValueError(error)
    devices: list[ElectricalPlacementDraft] = []
    for kind, prefix, mounting, anchor in (
        ("light", "L", "ceiling", "light_anchor_m"),
        ("switch", "SW", "wall", "switch_anchor_m"),
    ):
        lights = list(devices)
        for index, row in enumerate(locations, start=1):
            properties = {
                "circuit_id": key, "source_ref": dict(source_ref),
                "source_model_hash": source_model_hash,
                "stair_shaft_id": group["stair_shaft_id"],
                "control_group_id": group["control_group_id"],
                "switch_topology": group["switch_topology"],
                "stair_geometry_sha256": group["stair_geometry_sha256"],
                "landing_id": row["landing_id"], "floor_number": row["floor_number"],
                "placement_basis": "validated_stair_floor_access_landing",
                "placement_profile_id": group["placement_policy_id"],
                "device_index": index, "requires_engineer_signoff": True,
                "host_wall_status": "needs_data", "mounting_height_status": "needs_data",
                "physical_clearance_status": "needs_data", "physical_route_status": "needs_data",
            }
            if kind == "switch":
                if switch_mounting_height_m is not None:
                    properties.update(
                        mounting_height_m=switch_mounting_height_m,
                        mounting_height_status="frozen_run_default",
                        mounting_height_basis="lighting.switch_height",
                    )
                properties.update(
                    controlled_device_ids=[str(item.id) for item in lights],
                    controlled_device_keys=[_placement_semantic_key(item) for item in lights],
                )
            devices.append(ElectricalPlacementDraft(
                id=_stable_id(design_run_id, circuit_key=key,
                              room_id=f"stair:{group['stair_shaft_id']}:{row['floor_id']}",
                              device_type=kind, index=1),
                circuit_key=key, room_id=None, floor_id=row["floor_id"], device_type=kind,
                mounting=mounting, x_m=row[anchor]["x_m"], y_m=row[anchor]["y_m"],
                label=_display_code(prefix, key, index), source_status="derived_preliminary",
                properties=properties,
            ))
    return devices


def _host_landing_controls(
    groups: dict[int, list[ElectricalPlacementDraft]], circuits: Sequence[dict[str, Any]],
    walls: Sequence[dict[str, Any]], openings: Sequence[dict[str, Any]],
    columns: dict[str, list[tuple[float, float]]], lane: BaseGeometry | None,
    lane_floor: str | None, panel: dict[str, Any] | None,
) -> None:
    """Resolve planning anchors to flush wall boxes before measuring the electrical branches."""
    from shapely.geometry import Polygon

    from app.services.calculators.clearance_geometry import PRELIMINARY_PLATE_MM, plate_footprint_mm

    for index, devices in groups.items():
        locations = circuits[index]["stair_lighting_group"]["floor_locations"]
        for n, device in enumerate(devices):
            if device.device_type != "switch":
                continue
            floor = str(device.floor_id)
            location, = [row for row in locations if row["floor_id"] == floor]
            vertices = location["landing_vertices_m"]
            landing = Polygon([(1000 * x, 1000 * y) for x, y in vertices])
            peers = tuple((d.x_m, d.y_m) for group in groups.values() for d in group
                          if d.floor_id == floor and d.id != device.id)
            keep_clear = lane if lane is not None and floor == lane_floor else Polygon()
            local = [{**w, "_plate_clearance": (PRELIMINARY_PLATE_MM, keep_clear, peers)}
                     for w in walls if str(w["floor_id"]) == floor and float(w.get("thickness_m") or 0) > 0]
            doors = [o for o in openings if str(o["floor_id"]) == floor]
            swings = _room_door_sweeps(local, doors) if doors else {}
            height = device.properties.get("mounting_height_m")
            options = _wall_device_candidates(
                location["landing_id"], vertices, local, {str(w["id"]): w for w in local}, doors,
                columns.get(floor, []), height, sample_spacing_m=.15, reserved_host=panel,
                door_sweeps=[s for values in swings.values() for s in values],
            )
            available = [(xy, host) for xy, host in options if landing.covers(
                plate_footprint_mm(PRELIMINARY_PLATE_MM, xy, host["wall_inward_normal_xy"])
            )]
            if not available or height is None:
                device.properties["landing_wall_review"] = "NEEDS_DATA"
                continue
            light = location["light_anchor_m"]
            (x, y), props = min(available, key=lambda pair: (
                math.dist(pair[0], (light["x_m"], light["y_m"])), pair[0], pair[1]["host_wall_segment_id"]
            ))
            devices[n] = replace(device, x_m=x, y_m=y, properties={
                **device.properties, **props, "landing_wall_review": "wall_face/1",
                "planning_anchor_m": dict(location["switch_anchor_m"]),
            })


def _terrace_eave_points(
    room: Sequence[tuple[float, float]], faces: Sequence[Sequence[tuple[float, float]]], count: int,
) -> list[tuple[float, float]]:
    """Distribute a mirrored draft along the two covered arms of an open corner terrace."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    if not faces or count < 2:
        return []
    terrace = Polygon(room)
    shapes = [Polygon(ring) for ring in faces]
    if (not terrace.is_valid or terrace.area <= 0 or not terrace.equals(terrace.envelope)
            or any(not shape.is_valid or shape.area <= 0 for shape in shapes)):
        return []
    covered = terrace.intersection(unary_union(shapes))
    gap = terrace.difference(covered)
    if gap.is_empty or not gap.equals(gap.envelope):
        return []
    # Work from the open corner towards the walls. The covered strip centres are
    # derived from the actual eave limits, not the original grid of indoor lights.
    x0, y0, x1, y1 = terrace.bounds
    u0, v0, u1, v1 = gap.bounds
    if (u0 == x0) == (u1 == x1) or (v0 == y0) == (v1 == y1):
        return []
    start_x, end_x = (x0, (u1 + x1) / 2) if u0 == x0 else (x1, (u0 + x0) / 2)
    start_y, end_y = (y0, (v1 + y1) / 2) if v0 == y0 else (y1, (v0 + y0) / 2)
    dx, dy = end_x - start_x, end_y - start_y
    nx = max(1, min(count - 1, round(count * abs(dx) / (abs(dx) + abs(dy)))))
    ny = count - nx
    points = [(round(start_x + dx * (i + .5) / nx, 4), round(end_y, 4)) for i in range(nx)]
    points += [(round(end_x, 4), round(start_y + dy * (i + .5) / ny, 4)) for i in range(ny)]
    # Preliminary 150 mm edge margin for the fixture centre, pending product selection.
    inset = covered.buffer(-.15)
    if len(set(points)) != count or any(not inset.covers(Point(p)) for p in points):
        return []
    return points


def build_electrical_placement_model(
    *,
    design_run_id: uuid.UUID,
    circuits: Sequence[dict[str, Any]],
    rooms: Sequence[dict[str, Any]],
    source_model_hash: str,
    walls: Sequence[dict[str, Any]] = (),
    openings: Sequence[dict[str, Any]] = (),
    column_coords: Sequence[tuple[float, float]] = (),
    columns_by_floor: dict[str, list[tuple[float, float]]] | None = None,
    outlet_mounting_height_m: float | None = None,
    switch_mounting_height_m: float | None = None,
    ceiling_mounting_heights_m: dict[str, dict[str, Any]] | None = None,
    service_panel_placement: dict[str, Any] | None = None,
    hip_roof_faces: Sequence[Sequence[tuple[float, float]]] = (),
    vehicle_lane: dict[str, Any] | None = None,
    resolve_landing_walls: bool = False,
    showers_by_room: Mapping[str, Sequence[BaseGeometry]] | None = None,
    shower_taps_by_room: Mapping[str, Sequence[tuple[float, float]]] | None = None,
    pipe_zones_by_room: Mapping[str, Sequence[BaseGeometry]] | None = None,
    stairs_by_floor: Mapping[str, Sequence[Sequence[tuple[float, float]]]] | None = None,
    entrance: dict[str, Any] | None = None,
) -> ElectricalPlacementModel:
    """Create editable preliminary placements without inventing circuit values."""
    showers = showers_by_room or {}
    room_by_id = {str(room.get("id")): room for room in rooms if room.get("id")}

    def _room_order_key(rid: str) -> tuple[Any, ...]:
        rm = room_by_id.get(rid)
        if not rm:
            return (1, 0, "", "", 0.0, 0.0, rid)
        poly = _room_polygon(rm)
        min_y = round(min(pt[1] for pt in poly), 4) if poly else 0.0
        min_x = round(min(pt[0] for pt in poly), 4) if poly else 0.0
        return (
            0,
            int(rm.get("floor_number") or 0),
            str(rm.get("room_code") or ""),
            str(rm.get("name") or ""),
            min_y,
            min_x,
            rid,
        )

    def local_columns(room_id: str) -> Sequence[tuple[float, float]]:
        floor = str(room_by_id.get(room_id, {}).get("floor_id"))
        return (columns_by_floor or {}).get(floor, column_coords)

    # Landings have fixed controls outside the room inventory. Reserve both symbols
    # before sampling the lane wall, even when the stair circuit sorts last.
    ordered_circuits = sorted(circuits, key=lambda item: str(item.get("circuit_id") or ""))
    stair_devices = {
        index: _stair_placements(
            circuit, design_run_id=design_run_id, source_model_hash=source_model_hash,
            switch_mounting_height_m=switch_mounting_height_m,
        )
        for index, circuit in enumerate(ordered_circuits)
        if circuit.get("stair_lighting_group") is not None and str(circuit.get("circuit_id") or "").strip()
    }
    walls_by_room: dict[str, list[dict[str, Any]]] = {}
    reserve = None
    if vehicle_lane is not None:
        from shapely.geometry import Polygon as LanePolygon
        from shapely.ops import unary_union
        from app.services.calculators.clearance_geometry import wall_plate_reservation

        if vehicle_lane["run_id"] != str(design_run_id) or not vehicle_lane["segments"]:
            raise ValueError(f"Invalid vehicle lane {design_run_id}")
        reserve = (wall_plate_reservation(vehicle_lane),
                   unary_union([LanePolygon(s["polygon_mm"]) for s in vehicle_lane["segments"]]))
    if resolve_landing_walls and stair_devices:
        _host_landing_controls(
            stair_devices, ordered_circuits, walls, openings, columns_by_floor or {},
            reserve[1] if reserve else None, str(reserve[0]["floor_id"]) if reserve else None,
            service_panel_placement,
        )
    for w in walls:
        rid = str(w.get("room_id") or "")
        if rid:
            # Keep planning geometry local. No Shapely objects enter the frozen snapshot.
            if reserve is not None and rid == reserve[0]["room_id"]:
                anchors = tuple(
                    point for group in stair_devices.values() for device in group
                    if device.floor_id == str(room_by_id[rid]["floor_id"])
                    for point in [(device.x_m, device.y_m)] + [
                        (anchor["x_m"], anchor["y_m"]) for anchor in [device.properties.get("planning_anchor_m")]
                        if anchor is not None
                    ]
                )
                w = {**w, "_plate_clearance": (*reserve, anchors)}
            walls_by_room.setdefault(rid, []).append(w)
    placements: list[ElectricalPlacementDraft] = []
    issues: list[str] = []

    totals: dict[tuple[str, str], int] = {}
    for circuit in ordered_circuits:
        circuit_type = str(circuit.get("type") or "").strip().casefold()
        if (circuit_type not in {"lighting", "receptacle", "power_outlet"}
                or not str(circuit.get("circuit_id") or "").strip()):
            continue
        device_type = "light" if circuit_type == "lighting" else "receptacle"
        for room_id, count in _indoor_counts(circuit).items():
            key = (room_id, device_type)
            totals[key] = totals.get(key, 0) + count
    point_pools = {
        key: _distributed_points(polygon, count=count)
        for key, count in totals.items()
        if (polygon := _room_polygon(room_by_id.get(key[0]) or {}))
    }
    under_eaves: set[str] = set()
    if hip_roof_faces:
        for (rid, kind), original in point_pools.items():
            target_room = room_by_id[rid]
            if (kind != "light" or target_room.get("room_code") != "TERR-02"
                    or target_room.get("type") != "terrace" or rid in (ceiling_mounting_heights_m or {})):
                continue
            selected_points = _terrace_eave_points(_room_polygon(target_room), hip_roof_faces, len(original))
            if selected_points:
                point_pools[(rid, kind)] = selected_points
                under_eaves.add(rid)
    walls_by_id = {str(wall["id"]): wall for wall in walls if wall.get("id")}
    sweeps_by_room = _room_door_sweeps(walls, openings) if openings else {}
    for (rid, kind), original in point_pools.items():
        # The open parking and terrace follow the slab beams and the eaves instead.
        use = room_by_id[rid].get("type") or room_by_id[rid].get("room_type")
        if kind == "light" and rid not in under_eaves and use not in {"parking", "terrace"}:
            even = _even_lamp_points(_room_polygon(room_by_id[rid]), len(original), sweeps_by_room.get(rid, ()))
            point_pools[(rid, kind)] = even or original
    receptacle_hosts = {
        room_id: _receptacle_hosts(
            room_id, polygon, walls_by_room[room_id], walls_by_id, openings,
            local_columns(room_id), outlet_mounting_height_m, count,
            reserved_host=service_panel_placement,
            door_sweeps=sweeps_by_room.get(room_id, ()), away_from=showers.get(room_id, ()),
        )
        for (room_id, kind), count in totals.items()
        if kind == "receptacle" and room_id in walls_by_room
        and (polygon := _room_polygon(room_by_id.get(room_id) or {}))
    }
    entry_by_room = _room_door_sweeps(walls, [
        opening for opening in openings if str(opening.get("opening_subtype") or "").startswith("entry")
    ]) if openings else {}
    entry_latches: dict[str, tuple[float, float]] = {}
    for door in openings:
        if door.get("opening_subtype") != "entry_single_swing" or door.get("swing_side") not in {"left", "right"}:
            continue
        host = walls_by_id.get(str(door.get("wall_segment_id") or door.get("host_wall_segment_id")))
        if not host:
            continue
        ax, ay = float(host["start_x_m"]), float(host["start_y_m"])
        dx, dy = float(host["end_x_m"]) - ax, float(host["end_y_m"]) - ay
        along = float(door["position_along_wall_m"])
        if door["swing_side"] == "left":
            along += float(door["width_m"])
        fraction = along / math.hypot(dx, dy)
        entry_latches[str(door.get("room_id"))] = (ax + dx * fraction, ay + dy * fraction)
    reserved_switches: dict[str, tuple[float, float]] = {}
    for room_id, current in receptacle_hosts.items():
        lights = point_pools.get((room_id, "light"))
        if not lights:
            continue
        polygon = _room_polygon(room_by_id[room_id])
        sweeps = sweeps_by_room.get(room_id, [])

        def arrange(point: tuple[float, float], room_id: str = room_id) -> list[
                tuple[tuple[float, float], dict[str, Any]]]:
            return _receptacle_hosts(
                room_id, _room_polygon(room_by_id[room_id]), walls_by_room[room_id], walls_by_id, openings,
                local_columns(room_id), outlet_mounting_height_m, totals[(room_id, "receptacle")],
                reserved_host=service_panel_placement, door_sweeps=sweeps_by_room.get(room_id, ()),
                clear_of=(point,), away_from=showers.get(room_id, ()),
            )

        reserved = _reserve_switch(
            _wall_device_candidates(
                room_id, polygon, walls_by_room[room_id], walls_by_id, openings, local_columns(room_id),
                switch_mounting_height_m, sample_spacing_m=.23, door_clearance_mm=125., latch=entry_latches.get(room_id),
                reserved_host=service_panel_placement, door_sweeps=sweeps,
            ), lights, current, sweeps, entry_by_room.get(room_id, ()), arrange, entry_latches.get(room_id),
        )
        if reserved is not None:
            reserved_switches[room_id], receptacle_hosts[room_id] = reserved
    point_offsets: dict[tuple[str, str], int] = {}
    switch_points: dict[str, list[tuple[float, float]]] = {}

    for circuit_index, circuit in enumerate(ordered_circuits):
        circuit_type = str(circuit.get("type") or "").strip().casefold()
        if circuit_type not in {"lighting", "receptacle", "power_outlet"}:
            continue
        circuit_key = str(circuit.get("circuit_id") or "").strip()
        if not circuit_key:
            issues.append("PLACEABLE_CIRCUIT_MISSING_ID")
            continue
        if circuit_index in stair_devices:
            placements.extend(stair_devices[circuit_index])
            continue
        counts_by_room = _indoor_counts(circuit)
        if not counts_by_room and circuit.get("entry_light"):
            continue
        if not counts_by_room:
            issues.append(f"{circuit_key}:ROOM_DEVICE_INVENTORY_NEEDS_DATA")
            continue

        # Reserve ordinals from the source inventory even if a room cannot be drawn.
        device_offset = 0
        for room_index, room_id in enumerate(sorted(counts_by_room, key=_room_order_key), start=1):
            count = counts_by_room[room_id]
            room_offset = device_offset
            device_offset += count
            room = room_by_id.get(room_id)
            polygon = _room_polygon(room or {})
            if not polygon:
                issues.append(f"{circuit_key}:{room_id}:ROOM_BOUNDARY_NEEDS_DATA")
                continue
            device_type = "light" if circuit_type == "lighting" else "receptacle"
            pool_key = (room_id, device_type)
            offset = point_offsets.get(pool_key, 0)
            point_offsets[pool_key] = offset + count
            points = point_pools.get(pool_key, [])[offset:offset + count]
            if len(points) != count:
                issues.append(
                    f"{circuit_key}:{room_id}:PLACEMENT_CAPACITY_NEEDS_REVIEW"
                )
                continue

            source_ref = dict(circuit.get("source_ref") or {})
            common_properties = {
                "circuit_id": circuit_key,
                "room_id": room_id,
                "source_ref": source_ref,
                "source_model_hash": source_model_hash,
                "placement_basis": "room_boundary_and_calculated_device_inventory",
                "placement_profile_id": "residential-room-shared-inventory/2",
                "requires_engineer_signoff": True,
            }
            if device_type == "light" and room_id in under_eaves:
                common_properties["placement_basis"] = "hip_terrace_under_eaves/1"
            room_devices: list[ElectricalPlacementDraft] = []
            for index, point in enumerate(points, start=1):
                host_props: dict[str, Any] = {}
                if device_type == "receptacle":
                    slot = offset + index - 1
                    hosts = receptacle_hosts.get(room_id, [])
                    if slot < len(hosts):
                        point, host_props = hosts[slot]
                    else:
                        host_props = {"host_wall_status": "needs_data"}
                        issues.append(f"{circuit_key}:{room_id}:RECEPTACLE_WALL_CAPACITY_NEEDS_REVIEW")
                if device_type == "light" and (height := (ceiling_mounting_heights_m or {}).get(room_id)):
                    host_props = height
                device_id = _stable_id(
                    design_run_id,
                    circuit_key=circuit_key,
                    room_id=room_id,
                    device_type=device_type,
                    index=index,
                )
                room_devices.append(
                    ElectricalPlacementDraft(
                        id=device_id,
                        circuit_key=circuit_key,
                        room_id=room_id,
                        device_type=device_type,
                        mounting="ceiling" if device_type == "light" else "wall",
                        x_m=point[0],
                        y_m=point[1],
                        label=_display_code("L" if device_type == "light" else "R",
                                            circuit_key, room_offset + index),
                        source_status="derived_preliminary",
                        properties={
                            **common_properties,
                            "device_index": index,
                            "circuit_device_index": room_offset + index,
                            "device_count_in_room": count,
                            **host_props,
                        },
                    )
                )
            placements.extend(room_devices)

            if device_type == "light":
                from shapely.geometry import Point

                host_wall_props: dict[str, Any] = {"host_wall_status": "needs_data"}
                room_walls = walls_by_room.get(room_id, [])
                door_sweeps = sweeps_by_room.get(room_id, ())
                occupied = [*point_pools.get(pool_key, []), *switch_points.get(room_id, []),
                            *(point for point, _properties in receptacle_hosts.get(room_id, []))]
                options = _wall_device_candidates(
                    room_id, polygon, room_walls, walls_by_id, openings, local_columns(room_id), switch_mounting_height_m,
                    sample_spacing_m=.23, door_clearance_mm=125., latch=entry_latches.get(room_id), reserved_host=service_panel_placement,
                    door_sweeps=door_sweeps,
                ) if room_walls else []
                clear_options = [(point, properties) for point, properties in options if all(
                    math.dist(point, other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied
                )]
                corner = min(point[0] for point in polygon), min(point[1] for point in polygon)
                if room_id in reserved_switches and not switch_points.get(room_id):
                    clear_options = [option for option in clear_options if option[0] == reserved_switches[room_id]]
                if clear_options:
                    switch_point, host_wall_props = min(
                        clear_options,
                        key=lambda option: (
                            math.dist(option[0], entry_latches[room_id]) if room_id in entry_latches else
                            min((door.distance(Point(option[0][0] * 1000, option[0][1] * 1000))
                                 for door in door_sweeps), default=0.),
                            math.dist(option[0], corner), option[0],
                        ),
                    )
                    if room_id in entry_latches:
                        latch = entry_latches[room_id]
                        host_wall_props["entry_latch_distance_mm"] = round(math.dist(switch_point, latch) * 1000, 2)
                        host_wall_props["entry_candidates"] = [
                            {"x_m": xy[0], "y_m": xy[1], "wall": row["host_wall_segment_id"],
                             "latch_distance_mm": round(math.dist(xy, latch) * 1000, 2),
                             "within_leaf_cover": _behind_leaf(
                                 Point(xy[0] * 1000, xy[1] * 1000), door_sweeps,
                                 entry_by_room.get(room_id, ()) if "entry_latch_pier_mm" in row else ()),
                             "clear_of_devices": all(math.dist(xy, pt) >= _PRELIMINARY_SWITCH_SEPARATION_M
                                                     for pt in occupied), "selected": xy == switch_point}
                            for xy, row in options
                        ]
                    host_wall_props.update(
                        placement_basis="clear_room_wall_span_and_source_door",
                        placement_profile_id="residential-room-wall-switch/1",
                        mounting_height_status="frozen_run_default" if switch_mounting_height_m else "needs_data",
                    )
                else:
                    candidates = [point for point in _interior_candidates(polygon, count=1) if all(
                        math.dist(point, other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied
                    )]
                    if not candidates:
                        issues.append(f"{circuit_key}:{room_id}:SWITCH_PLACEMENT_CAPACITY_NEEDS_REVIEW")
                        continue
                    switch_point = min(candidates, key=lambda point: (math.dist(point, corner), point))
                    if room_walls:
                        issues.append(f"{circuit_key}:{room_id}:SWITCH_WALL_HOST_NEEDS_REVIEW")
                switch_points.setdefault(room_id, []).append(switch_point)
                switch_id = _stable_id(
                    design_run_id,
                    circuit_key=circuit_key,
                    room_id=room_id,
                    device_type="switch",
                    index=1,
                )
                placements.append(
                    ElectricalPlacementDraft(
                        id=switch_id,
                        circuit_key=circuit_key,
                        room_id=room_id,
                        device_type="switch",
                        mounting="wall",
                        x_m=switch_point[0],
                        y_m=switch_point[1],
                        label=_display_code("SW", circuit_key, room_index),
                        source_status="derived_preliminary",
                        properties={
                            **common_properties,
                            "device_index": 1,
                            "controlled_device_ids": [
                                str(item.id) for item in room_devices
                            ],
                            "controlled_device_keys": [
                                _placement_semantic_key(item)
                                for item in room_devices
                            ],
                            "mounting_height_status": "needs_data",
                            **host_wall_props,
                            "preliminary_separation_m": _PRELIMINARY_SWITCH_SEPARATION_M,
                        },
                    )
                )

    entry_circuits = [row for row in ordered_circuits if row.get("entry_light")]
    if entry_circuits:
        if len(entry_circuits) != 1 or entrance is None:
            raise ValueError("ELECTRICAL_ENTRY_LIGHT_SOURCE_CONFLICT")
        entry_room = entrance["room_id"]
        if str(entry_circuits[0]["entry_light"]["room_id"]) != entry_room or entry_room not in room_by_id:
            raise ValueError("ELECTRICAL_ENTRY_LIGHT_ROOM_CONFLICT")
        placements.extend(_entry_pair(
            design_run_id, entry_circuits[0], entrance, source_model_hash,
            _wall_device_candidates(
                entry_room, _room_polygon(room_by_id[entry_room]), walls_by_room.get(entry_room, []), walls_by_id,
                openings, local_columns(entry_room), switch_mounting_height_m, sample_spacing_m=.12,
                door_clearance_mm=125., latch=entry_latches.get(entry_room), reserved_host=service_panel_placement,
                door_sweeps=sweeps_by_room.get(entry_room, ()),
            ),
            [(d.x_m, d.y_m) for d in placements if d.room_id == entry_room],
            _room_polygon(room_by_id[entry_room]), sweeps_by_room.get(entry_room, ()), issues,
        ))

    if walls:
        _coordinate_room_controls(placements, room_by_id, sweeps_by_room, issues)

    # Dedicated equipment belongs to the persisted source model, not an
    # export-only grid that cannot see already placed lights/sockets/controls.
    dedicated_types = {
        "air_conditioner": ("air_conditioner", "AC", "wall"), "ac": ("air_conditioner", "AC", "wall"),
        "water_heater": ("water_heater", "WH", "wall"), "heater": ("water_heater", "WH", "wall"),
        "pump": ("pump", "PMP", "floor"), "motor": ("motor", "MOT", "floor"),
        "ev_charger": ("ev_charger", "EV", "wall"), "ev": ("ev_charger", "EV", "wall"),
        "ventilation_fan": ("ventilation_fan", "EF", "wall"),
    }
    for circuit in ordered_circuits:
        definition = dedicated_types.get(
            str(circuit.get("type") or circuit.get("load_type") or "").strip().casefold()
        )
        if definition is None:
            continue
        circuit_key = str(circuit.get("circuit_id") or "").strip()
        if not circuit_key:
            issues.append("PLACEABLE_CIRCUIT_MISSING_ID")
            continue
        quantity = _dedicated_count(circuit.get("quantity"), circuit_key=circuit_key)
        source_ref = dict(circuit.get("source_ref") or {})
        if "quantity" in source_ref and _dedicated_count(
            source_ref["quantity"], circuit_key=circuit_key
        ) != quantity:
            raise ValueError(
                f"ELECTRICAL_PLACEMENT_QUANTITY_MISMATCH: {circuit_key} source reference differs from calculated count"
            )
        locations = circuit.get("spatial_placements")
        if locations:
            if (circuit.get("room_ids") or circuit.get("device_counts_by_room")
                    or not isinstance(locations, list) or len(locations) != quantity):
                raise ValueError(f"ELECTRICAL_PLACEMENT_SPATIAL_OWNERSHIP_CONFLICT: {circuit_key}")
            device_type, prefix, mounting = definition
            for index, location in enumerate(locations, start=1):
                if (location.get("schema") != "scaffold.electrical_equipment_location/1"
                        or location.get("owner_kind") != "site" or not location.get("floor_id")
                        or location.get("floor_number") != circuit.get("floor_number")
                        or location.get("device_index") != index
                        or not all(math.isfinite(float(location[key])) for key in ("x_m", "y_m"))):
                    raise ValueError(f"ELECTRICAL_PLACEMENT_SPATIAL_SOURCE_INVALID: {circuit_key}")
                floor_id = str(uuid.UUID(location["floor_id"]))
                placements.append(ElectricalPlacementDraft(
                    id=_stable_id(design_run_id, circuit_key=circuit_key, room_id=f"site:{floor_id}",
                                  device_type=device_type, index=index),
                    circuit_key=circuit_key, room_id=None, floor_id=floor_id,
                    device_type=device_type, mounting=mounting,
                    x_m=float(location["x_m"]), y_m=float(location["y_m"]),
                    label=_display_code(prefix, circuit_key, index), source_status="derived_preliminary",
                    properties={**location, "room_id": None, "device_index": index,
                                "circuit_device_index": index, "circuit_id": circuit_key,
                                "source_ref": source_ref, "source_model_hash": source_model_hash,
                                "placement_basis": "frozen_site_service_geometry_and_calculated_inventory"},
                ))
            continue
        raw_counts = circuit.get("device_counts_by_room")
        if isinstance(raw_counts, dict) and raw_counts:
            counts = {}
            for room_id, raw_count in raw_counts.items():
                count = _dedicated_count(raw_count, circuit_key=circuit_key, allow_zero=True)
                if count:
                    if not str(room_id).strip():
                        raise ValueError(f"ELECTRICAL_PLACEMENT_ROOM_ID_INVALID: {circuit_key}")
                    counts[str(room_id)] = count
        else:
            counts = _room_counts(circuit)
        if not counts:
            issues.append(f"{circuit_key}:ROOM_DEVICE_INVENTORY_NEEDS_DATA")
            continue
        if sum(counts.values()) != quantity:
            raise ValueError(f"ELECTRICAL_PLACEMENT_QUANTITY_MISMATCH: {circuit_key} room inventory differs from calculated count")
        device_type, prefix, mounting = definition
        ordinal = 0
        for room_id, count in sorted(counts.items(), key=lambda item: _room_order_key(item[0])):
            room_offset = ordinal
            ordinal += count
            polygon = _room_polygon(room_by_id.get(room_id) or {})
            if not polygon:
                issues.append(f"{circuit_key}:{room_id}:ROOM_BOUNDARY_NEEDS_DATA")
                continue
            candidates = _interior_candidates(polygon, count=count)
            occupied = [(item.x_m, item.y_m) for item in placements if item.room_id == room_id]
            if (device_type == "air_conditioner" and service_panel_placement
                    and str(service_panel_placement.get("room_id")) == room_id):
                # The separately persisted panel must also reserve its position for dedicated loads.
                occupied.append((float(service_panel_placement["x_m"]), float(service_panel_placement["y_m"])))
            room_walls = walls_by_room.get(room_id) or []
            fan_places: list[tuple[tuple[float, float], dict[str, Any]]] = []
            if device_type == "ventilation_fan":
                from app.services.exhaust_fans import LOW_DEVICES, OPEN_ROOMS, clear_spots, fan_spots

                ceiling = ((ceiling_mounting_heights_m or {}).get(room_id) or {}).get("mounting_height_m")
                fan_places = fan_spots(
                    room_id, polygon, room_walls, openings, local_columns(room_id), ceiling,
                    [*(_room_polygon(other) for key, other in room_by_id.items()
                       if key != room_id and other.get("floor_id") == room_by_id[room_id].get("floor_id")
                       and str(other.get("room_type")).lower() not in OPEN_ROOMS and _room_polygon(other)),
                     *(stairs_by_floor or {}).get(str(room_by_id[room_id].get("floor_id")), ())],
                )
                low = {(item.x_m, item.y_m) for item in placements
                       if item.room_id == room_id and item.device_type in LOW_DEVICES}
            for index in range(1, count+1):
                ac_host_props: dict[str, Any] = {"host_wall_status": "needs_data"}
                placed_pt: tuple[float, float] | None = None
                if device_type == "air_conditioner" and room_walls:
                    from shapely.geometry import Point as _ShPtAc, Polygon as _ShPolyAc
                    from app.services.calculators.wall_span_ledger import find_clear_wall_hosts_for_room

                    ac_poly_geom = _ShPolyAc(polygon)
                    ac_min_sep = max(_PRELIMINARY_SWITCH_SEPARATION_M, 0.70 if count > 1 else 0.50)
                    movable = {
                        (device.x_m, device.y_m): slot for slot, device in enumerate(placements)
                        if device.room_id == room_id and device.device_type == "receptacle"
                        and device.properties.get("host_wall_status") == "derived_preliminary_host"
                        and occupied.count((device.x_m, device.y_m)) == 1
                    }
                    # Keep the original arrangement whenever possible. Only retry by moving
                    # one draft outlet to another legal host, without changing circuit or ID.
                    for replan in (False, True):
                        if replan and not movable:
                            break
                        fixed = [pt for pt in occupied if not replan or pt not in movable]
                        ac_hosts = find_clear_wall_hosts_for_room(
                            room_id=room_id, room_walls=room_walls, openings=openings,
                            column_coords=local_columns(room_id), min_clear_span_m=1.10,
                            prefer_interior=True, near_door_only=False, occupied_points=fixed,
                            min_separation_m=ac_min_sep, inward_offset_m=0.30,
                        )
                        for ac_host in ac_hosts:
                            for sign in (1, -1):
                                normal = (ac_host.normal_dx * sign, ac_host.normal_dy * sign)
                                wall_point = (ac_host.world_x_m, ac_host.world_y_m)
                                unit = math.hypot(*normal)
                                inward = (normal[0] / unit, normal[1] / unit)
                                cand_pt = (round(wall_point[0] + .30 * inward[0], 4),
                                           round(wall_point[1] + .30 * inward[1], 4))
                                front = _ShPtAc(cand_pt[0] + .45 * inward[0], cand_pt[1] + .45 * inward[1])
                                if not ac_poly_geom.covers(_ShPtAc(cand_pt)) or not ac_poly_geom.covers(front):
                                    continue
                                conflicts = [pt for pt in occupied if math.dist(cand_pt, pt) < ac_min_sep
                                             or math.dist(wall_point, pt) < .75 * ac_min_sep]
                                if conflicts:
                                    if not replan or len(conflicts) != 1 or conflicts[0] not in movable:
                                        continue
                                    prior = conflicts[0]
                                    choices = _wall_device_candidates(
                                        room_id, polygon, room_walls, walls_by_id, openings,
                                        local_columns(room_id), outlet_mounting_height_m,
                                        reserved_host=service_panel_placement,
                                        door_sweeps=sweeps_by_room.get(room_id, ()),
                                    )
                                    valid = [(pt, props) for pt, props in choices
                                             if math.dist(pt, cand_pt) >= ac_min_sep
                                             and math.dist(pt, wall_point) >= .75 * ac_min_sep
                                             and all(math.dist(pt, other) >= _PRELIMINARY_SWITCH_SEPARATION_M
                                                     for other in occupied if other != prior)]
                                    if not valid:
                                        continue
                                    point, props = min(valid, key=lambda item: (math.dist(item[0], prior), item[0]))
                                    slot = movable[prior]
                                    old = placements[slot]
                                    placements[slot] = replace(old, x_m=point[0], y_m=point[1],
                                                               properties={**old.properties, **props})
                                    occupied[occupied.index(prior)] = point
                                placed_pt = cand_pt
                                ac_host_props = {
                                    "host_wall_segment_id": ac_host.wall_segment_id,
                                    "position_along_wall_m": ac_host.position_along_wall_m,
                                    "clear_wall_span_m": ac_host.span_length_m,
                                    "host_wall_status": ac_host.host_wall_status,
                                    "wall_inward_normal_xy": [round(direction, 6) for direction in inward],
                                }
                                break
                            if placed_pt is not None:
                                break
                        if placed_pt is not None:
                            break
                    if placed_pt is None:
                        issues.append(f"{circuit_key}:{room_id}:AC_NO_CLEAR_WALL_SPAN_NEEDS_REVIEW")
                if device_type == "ventilation_fan":
                    clear = clear_spots(fan_places, [other for other in occupied if other not in low], low,
                                        _PRELIMINARY_SWITCH_SEPARATION_M)
                    clear = _fans_off_the_tap_wall(
                        clear, walls_by_id, (shower_taps_by_room or {}).get(room_id, ()))
                    dry = _off_the_pipes([row[0] for row in clear], (pipe_zones_by_room or {}).get(room_id, ()))
                    chosen = next((row for row in clear if row[0] in dry), clear[0] if clear else None)
                    if chosen is None:
                        # The room still has its fan and circuit. The duct to open air needs a designer.
                        issues.append(f"{circuit_key}:{room_id}:FAN_OUTSIDE_WALL_NEEDS_REVIEW")
                    else:
                        placed_pt, ac_host_props = chosen
                taps = (shower_taps_by_room or {}).get(room_id, ())
                if device_type == "water_heater" and taps:
                    beside = _heater_beside_shower(
                        _wall_device_candidates(
                            room_id, polygon, room_walls, walls_by_id, openings, local_columns(room_id), None,
                            sample_spacing_m=0.10, door_sweeps=sweeps_by_room.get(room_id, ())),
                        walls_by_id, taps, showers.get(room_id, ()), occupied,
                        (pipe_zones_by_room or {}).get(room_id, ()))
                    if beside is None:
                        issues.append(f"{circuit_key}:{room_id}:HEATER_NOT_ON_SHOWER_WALL_NEEDS_REVIEW")
                    else:
                        placed_pt, host = beside
                        ac_host_props = {key: value for key, value in host.items() if key != "mounting_height_m"}
                if placed_pt is None:
                    available = [pt for pt in candidates if all(
                        math.dist(pt, other) >= _PRELIMINARY_SWITCH_SEPARATION_M for other in occupied)]
                    if not available:
                        issues.append(f"{circuit_key}:{room_id}:PLACEMENT_CAPACITY_NEEDS_REVIEW")
                        break
                    # The conduit comes down to the equipment here, so the point may not stand on a water pipe.
                    available = _off_the_pipes(available, (pipe_zones_by_room or {}).get(room_id, ())) or available
                    if occupied:
                        placed_pt = max(available, key=lambda value: (min(math.dist(value, other) for other in occupied),
                                                                      -value[1], -value[0]))
                    else:
                        centre = (sum(value[0] for value in polygon)/len(polygon),
                                  sum(value[1] for value in polygon)/len(polygon))
                        placed_pt = min(available, key=lambda value: (math.dist(value, centre), value))
                occupied.append(placed_pt)
                placements.append(ElectricalPlacementDraft(
                    id=_stable_id(design_run_id, circuit_key=circuit_key, room_id=room_id,
                                  device_type=device_type, index=index),
                    circuit_key=circuit_key, room_id=room_id, device_type=device_type, mounting=mounting,
                    x_m=placed_pt[0], y_m=placed_pt[1], label=_display_code(prefix, circuit_key, room_offset+index),
                    source_status="derived_preliminary", properties={
                        "circuit_id": circuit_key, "room_id": room_id,
                        "source_ref": source_ref, "source_model_hash": source_model_hash,
                        "placement_basis": "room_boundary_and_calculated_dedicated_inventory",
                        "placement_profile_id": "residential-room-dedicated-inventory/1",
                        "device_index": index, "circuit_device_index": room_offset+index,
                        "device_count_in_room": count, "requires_engineer_signoff": True,
                        "preliminary_anchor_separation_m": _PRELIMINARY_SWITCH_SEPARATION_M,
                        **ac_host_props, "mounting_height_status": "needs_data", **provision(device_type),
                        "physical_clearance_status": "needs_data", "physical_route_status": "needs_data",
                    },
                ))

    return ElectricalPlacementModel(
        placements=tuple(placements),
        issues=tuple(sorted(set(issues))),
        model_hash=_model_hash(placements),
    )


def with_light_levels(
    model: ElectricalPlacementModel, scene: dict[str, Any], room_floors: dict[str, str],
    *, exposed_light: dict[str, Any] | None = None, require_finish: bool = False,
    rooms: Sequence[dict[str, Any]] = (), walls: Sequence[dict[str, Any]] = (),
    openings: Sequence[dict[str, Any]] = (),
) -> ElectricalPlacementModel:
    """Bound a preliminary suspension level by real overhead without replacing a declared finish.

    A roof surface constrains the level. A fixing still requires structural review.
    Stair lights use their own landings, even when a circuit serves both storeys.
    """
    from shapely.geometry import Point, Polygon

    from app.services.bim_lapin.pipe_axis_review import _structural_prisms
    from app.services.bim_lapin.scene_compiler import _roof_elevation_at_xy
    from app.services.calculators.preliminary_ceiling_catalog import _DEFAULT_HEIGHT_M

    elevations = {str(s["id"]): s["elevation_m"] for s in scene["storeys"]}
    bodies = [p for p in _structural_prisms(scene)
              if p.category in {"slabs", "beams", "roof_tie_beams", "ceilings"}]
    roofs = [(r, Polygon([v[:2] for v in r["vertices_wcs_m"]])) for r in scene.get("roof_planes") or []
             if r.get("id") and r.get("normal") and len(r.get("vertices_wcs_m") or []) >= 3]

    def locate(light: ElectricalPlacementDraft) -> ElectricalPlacementDraft:
        if light.device_type != "light" or light.mounting != "ceiling" or light.source_status != "derived_preliminary":
            return light
        floor = room_floors.get(light.room_id) if light.room_id else light.floor_id
        base = elevations.get(floor) if floor else None
        if base is None or not math.isfinite(base):
            return light
        spot = Point(light.x_m, light.y_m)
        faces = [(p.bottom, p.category, p.identity) for p in bodies if p.bottom > base and p.footprint.covers(spot)]
        for roof, outline in roofs:
            if not outline.is_valid or not outline.covers(spot):
                continue
            level = _roof_elevation_at_xy(light.x_m, light.y_m, [roof])
            if level is not None and level > base:
                faces.append((level, "roof_planes", str(roof["id"])))
        if not faces:
            return light
        soffit, category, element = min(faces)
        declared = light.properties.get("mounting_height_m")
        if declared is not None:
            # Retain the exact finish elevation and reference. Only certify the link to the
            # underside when that room's actual board covers the device and nothing is lower.
            ref = light.properties.get("mounting_height_source")
            if not isinstance(ref, dict) or not ref.get("finish_id") or not isinstance(declared, (int, float)):
                return light
            boards = {c["id"]: c for c in scene.get("ceilings") or []
                      if c.get("finish_id", c["id"]) == ref["finish_id"] and c.get("room_id") == light.room_id
                      and c.get("floor_id") == floor and c.get("part") != "return"}
            hits = [(z, key) for z, cat, key in faces if cat == "ceilings" and key in boards]
            if not hits:
                return light
            top, board_id = min(hits)
            if top > soffit + 1e-6:
                return light
            board = boards[board_id]
            if board.get("part") == "drop" and board.get("beam_id"):
                if top >= base + declared:
                    return light
                declared = round(top - base, 6)
                ref = {**ref, "beam_id": board["beam_id"]}
            elif abs(top - base - declared) > 1e-6:
                return light
            return replace(light, properties={**light.properties, "mounting_height_m": declared, "mounting_height_source": {
                **ref, "basis": "scaffold.light_coordination/1", "floor_id": floor, "floor_z_m": base,
                "element_id": board_id, "category": "ceilings", "underside_z_m": top,
                "target_above_floor_m": declared, "target_source": "architecture.ceiling_finishes",
                "xy_basis": light.properties.get("placement_basis"), "fixing_status": "NEEDS_EVIDENCE",
            }})
        if require_finish:
            return light
        exposed = exposed_light if exposed_light and light.room_id == exposed_light["room_id"] else None
        if exposed and (category != "slabs" or exposed["floor_id"] != floor):
            raise ValueError(f"Exposed light {light.label} has no unobstructed slab on {floor}")
        target = soffit - base if exposed else _DEFAULT_HEIGHT_M
        height = round(target, 6) if exposed else math.floor(min(target, soffit - base) * 1000 + 1e-7) / 1000
        if height <= 0:
            return light
        source = {
            "basis": "scaffold.light_coordination/1", "floor_id": floor, "floor_z_m": base,
            "element_id": element, "category": category, "underside_z_m": soffit,
            "target_above_floor_m": target,
            "target_source": "exposed_slab" if exposed else "preliminary_ceiling_catalog",
            **({"clearance_body": exposed} if exposed else {}),
            "landing_id": light.properties.get("landing_id"), "fixing_status": "NEEDS_EVIDENCE",
            "xy_basis": light.properties.get("placement_basis"),
        }
        return replace(light, properties={**light.properties, "mounting_height_m": height,
                                          "mounting_height_status": "derived_preliminary",
                                          "mounting_height_source": source})

    coordinated: dict[uuid.UUID, ElectricalPlacementDraft] = {}
    sweeps = _room_door_sweeps(walls, openings) if require_finish and openings else {}

    def clear_host(light: ElectricalPlacementDraft) -> ElectricalPlacementDraft:
        """Keep the declared board and move only obstructed light points inside it."""
        from shapely.ops import nearest_points

        if light.device_type != "light" or light.mounting != "ceiling":
            return light
        ref = light.properties.get("mounting_height_source") or {}
        floor = room_floors.get(light.room_id or "")
        board_ids = {c["id"] for c in scene.get("ceilings") or []
                     if c.get("finish_id", c["id"]) == ref.get("finish_id")
                     and c.get("floor_id") == floor and c.get("room_id") == light.room_id
                     and c.get("part") != "return"}
        hosts = [p for p in bodies if p.category == "ceilings" and p.identity in board_ids]
        if len(hosts) != 1 or floor is None or floor not in elevations:
            return light
        host, = hosts
        # Keep a 100 mm radius clear of edges and projecting structural members.
        # The extra 1 mm here protects the stored 0.1 mm XY coordinates from rounding.
        region = host.footprint.buffer(-.101)
        blocked_by = []
        for body in bodies:
            if (body.category in {"beams", "roof_tie_beams", "slabs"}
                    and elevations[floor] < body.bottom < host.bottom - 1e-6
                    and body.footprint.intersects(host.footprint)):
                region = region.difference(body.footprint.buffer(.101, join_style="mitre"))
                blocked_by.append(body.identity)
        old = Point(light.x_m, light.y_m)
        if region.covers(old):
            return light
        from shapely.affinity import scale
        from app.services.generators.rcp_control_geometry import DOOR_CONTROL_CLEARANCE_MM, RCP_LIGHT_RADIUS_MM

        for swing in sweeps.get(light.room_id or "", []):
            blocked = swing.buffer(DOOR_CONTROL_CLEARANCE_MM + RCP_LIGHT_RADIUS_MM + 1)
            region = region.difference(scale(blocked, .001, .001, origin=(0, 0)))
        for original in model.placements:
            other = coordinated.get(original.id, original)
            if other.device_type == "light" and other.room_id == light.room_id and other.id != light.id:
                region = region.difference(Point(other.x_m, other.y_m).buffer(.205))
        if region.is_empty:
            raise ValueError(f"No free ceiling face {host.identity} for light {light.id}")
        new = nearest_points(old, region)[1]
        return replace(light, x_m=round(new.x, 4), y_m=round(new.y, 4), properties={
            **light.properties, "placement_basis": "clear_ceiling_face/1",
            "mounting_height_source": {**ref, "prior_xy_m": [light.x_m, light.y_m],
                                       "clearance_members": sorted(blocked_by)},
        })

    if require_finish:
        for light in model.placements:
            lamp = locate(clear_host(light))
            coordinated[light.id] = lamp
            if (lamp.device_type == "light" and lamp.mounting == "ceiling"
                    and (lamp.properties.get("mounting_height_source") or {}).get("category") != "ceilings"):
                raise ValueError(f"Unbound ceiling light {lamp.id} in room {lamp.room_id}")
        changed_rooms = {d.room_id for d in model.placements if d.room_id and (
            d.x_m != coordinated[d.id].x_m or d.y_m != coordinated[d.id].y_m)}
        if changed_rooms:
            # A control line must terminate at the final light, even if another
            # light in the same room was the only one to move.
            affected = {str(r["id"]): r for r in rooms if str(r["id"]) in changed_rooms}
            updated = [coordinated[d.id] for d in model.placements]
            for i, device in enumerate(updated):
                if device.room_id in changed_rooms and device.device_type == "switch":
                    if device.room_id not in affected:
                        raise ValueError(f"Missing switch room {device.room_id}")
                    updated[i] = replace(device, properties={**device.properties, "door_clear_control_paths": {}})
            issues: list[str] = []
            _coordinate_room_controls(updated, affected, sweeps, issues, fixed_lights=True)
            if issues:
                raise ValueError(f"Blocked switch route after ceiling coordination: {issues}")
            return replace(model, placements=tuple(updated), model_hash=_model_hash(updated))
        placed = tuple(coordinated[d.id] for d in model.placements)
    else:
        placed = tuple(locate(d) for d in model.placements)
    return replace(model, placements=placed, model_hash=_model_hash(placed)) if placed != model.placements else model


def with_equipment_levels(
    model: ElectricalPlacementModel, calc: dict[str, Any], finishes: dict[str, dict[str, Any]],
    room_floors: dict[str, str], run_id: str,
) -> ElectricalPlacementModel:
    """Preliminary coordination anchors only. Retain the scope of the selected product."""
    from app.services.calculators.equipment_selection import EDITION, SHOWER, SHOWER_LEVEL_M, SHOWER_REFERENCE
    from app.services.exhaust_fans import FAN, TOP_GAP_M, mounting_height

    inventory = {c["circuit_id"]: c for c in calc["electrical"]["circuits"]}
    selections = {r["room_id"]: r for r in calc["hvac"]["ac_rooms"]}

    def locate(d: ElectricalPlacementDraft) -> ElectricalPlacementDraft:
        if d.device_type not in {"air_conditioner", "water_heater", "pump", "ventilation_fan"}:
            return d
        props = d.properties
        c = inventory[d.circuit_key]
        floor = room_floors[d.room_id] if d.room_id else d.floor_id
        ref: dict[str, Any] = {"basis": "scaffold.equipment_anchor/1", "edition": EDITION, "run_id": run_id,
                               "floor_id": floor, "room_id": d.room_id, "status": "PROVISIONAL",
                               "installation_verified": False, "circuit_id": d.circuit_key}
        if d.device_type == "pump":
            duty = (calc["sanitary"].get("pump_basis") or {}).get("duty")
            if not duty:
                if props.get("equipment_model"):
                    raise ValueError(f"{run_id}/{d.id}: missing selected pump duty")
                return d
            code = duty["code"]
            if props.get("equipment_model") != code or c["power_w"] != duty["input_w"]:
                raise ValueError(f"{run_id}/{d.id}: pump selection differs from duty")
            # The temporary flat-site design uses a level equipment pad at the ground-floor datum.
            height = 0.0
            ref.update(anchor="base", source=duty["curve_url"], datum="assumed_pad_at_ground_floor")
            reason = f"{code} ใช้ฐานระดับเดียวกับพื้นชั้นล่างสำหรับตั้งงบ ต้องตรวจระดับแท่นจริง"
        else:
            if d.room_id is None or d.room_id not in finishes:
                raise ValueError(f"{run_id}/{d.id}: missing equipment ceiling")
            finish = finishes[d.room_id]
            ceiling = finish["mounting_height_m"]
            ref.update(finish_id=finish["mounting_height_source"]["finish_id"], ceiling_m=ceiling)
            if d.device_type == "air_conditioner":
                load = selections.get(d.room_id) or {}
                selection = load.get("reference_equipment")
                if not selection or c.get("route_source_status") in {"user_provided", "engineer_verified"}:
                    return d
                if c["unit_power_w"] != selection["input_w"]:
                    if load.get("conditioning_basis") == "explicit_load_room":
                        return d
                    raise ValueError(f"{run_id}/{d.id}: missing or inconsistent AC rating")
                code = selection["indoor"]
                # Allow 150 mm above the indoor unit for the draft layout, pending fixing details.
                height = math.floor(ceiling * 1000 - 150 - selection["indoor_height_mm"] / 2) / 1000
                ref.update(anchor="indoor_centre", source=selection["source"], top_allowance_mm=150,
                           indoor_height_mm=selection["indoor_height_mm"])
                reason = f"{code} เผื่อเหนือเครื่อง 150 มม. ตามสมมติฐานแบบร่าง ต้องตรวจจุดยึดจริง"
            elif d.device_type == "ventilation_fan":
                if c["unit_power_w"] != FAN["power_w"] or (c.get("source_ref") or {}).get("model") != FAN["model"]:
                    return d
                code, height = FAN["model"], mounting_height(ceiling)
                ref.update(anchor="fan_centre", source=FAN["source"], top_allowance_mm=round(TOP_GAP_M * 1000))
                reason = f"{code} ตำแหน่งแบบร่าง ต้องตรวจช่องเจาะผนังกับคาน เสา และทับหลังก่อนติดตั้ง"
            else:
                if c["unit_power_w"] != 3500:
                    return d
                code, height = SHOWER_REFERENCE, SHOWER_LEVEL_M
                ref.update(anchor="heater_reference", source=SHOWER, reference_range_m=[1.5, 1.7])
                reason = f"{code} ระดับอ้างอิงกลางช่วง 1.50–1.70 ม. ต้องตรวจจุดน้ำและผนังยึดจริง"
                if (props.get("shower_wall_review") or {}).get("in_spray_zone"):
                    reason += " อยู่ในเขตอาบน้ำ ต้องตรวจระดับกันน้ำของเครื่องและระยะตามคู่มือ"
            if not 0 < height < ceiling:
                raise ValueError(f"{run_id}/{d.id}: insufficient height for {code}")
        ref.update(model=code, height_m=height)
        return replace(d, properties={**props, "equipment_model": code, "provision_status": "PROVISIONAL_MODEL",
                                      "provision_reason": reason, "mounting_height_m": height,
                                      "mounting_height_status": "derived_preliminary", "mounting_height_source": ref})

    updated = tuple(locate(d) for d in model.placements)
    return replace(model, placements=updated, model_hash=_model_hash(updated))
