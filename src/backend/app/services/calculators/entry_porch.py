"""The entrance outside the front door when no room of the house covers it.

A terrace or a carport in front of the door is a room and already has its own lamp and board.
A plain recess is not, so the light count per room never saw it.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

SCHEMA = "scaffold.entry_light/1"
# Draft choices of this program. The drawing leaves the product and the height to the engineer.
LIGHT_HEIGHT_M = 2.0
FROM_JAMB_M = 0.25
MIN_SPAN_M = 0.30
FACE_OFFSET_M = 0.09
OVER_DOOR_M = 0.20
MIN_RECESS_M2 = 0.3


def _rooms(source: dict[str, Any], floor_id: str) -> dict[str, Polygon]:
    corners: dict[str, list[tuple[int, float, float]]] = {}
    for vertex in source.get("boundaries") or []:
        corners.setdefault(str(vertex["room_id"]), []).append(
            (int(vertex["vertex_order"]), float(vertex["x_m"]), float(vertex["y_m"])))
    return {str(room["id"]): Polygon([(x, y) for _, x, y in sorted(corners[str(room["id"])])])
            for room in source.get("rooms") or []
            if str(room.get("floor_id")) == floor_id and len(corners.get(str(room["id"]), ())) >= 3}


def _spans(source: dict[str, Any], wall: dict[str, Any], door: dict[str, Any], along: Any) -> list[tuple[float, float]]:
    """Other openings of the same wall, measured along the wall of the door."""
    hosts = {str(w["id"]): w for w in source.get("walls") or []}
    same = {str(wall["id"]), str(wall.get("adjacent_wall_segment_id") or "")} - {""}
    rows = []
    for opening in source.get("openings") or []:
        host = str(opening.get("wall_segment_id") or opening.get("host_wall_segment_id") or "")
        if host not in same or opening["id"] == door["id"]:
            continue
        w = hosts[host]
        x, y = float(w["start_x_m"]), float(w["start_y_m"])
        dx, dy = float(w["end_x_m"]) - x, float(w["end_y_m"]) - y
        size = math.hypot(dx, dy)
        start = float(opening["position_along_wall_m"])
        ends = sorted(along(x + dx * t / size, y + dy * t / size) for t in (start, start + float(opening["width_m"])))
        rows.append((ends[0], ends[1]))
    return rows


def entry_light(source: dict[str, Any]) -> dict[str, Any] | None:
    """Place one wall lamp beside the entrance that no room covers. Coordinates are metres."""
    walls = {str(w["id"]): w for w in source.get("walls") or []}
    floors = sorted(source.get("floors") or [], key=lambda row: int(row["floor_number"]))
    if not floors:
        return None
    ground = str(floors[0]["id"])
    for door in sorted(source.get("openings") or [], key=lambda row: str(row["id"])):
        wall = walls.get(str(door.get("wall_segment_id") or door.get("host_wall_segment_id") or ""))
        if (not str(door.get("opening_subtype") or "").startswith("entry") or door.get("connects_to_room_id")
                or wall is None or str(wall.get("floor_id")) != ground or not wall.get("room_id")):
            continue
        rooms = _rooms(source, ground)
        inside = rooms.get(str(wall["room_id"]))
        x0, y0 = float(wall["start_x_m"]), float(wall["start_y_m"])
        dx, dy = float(wall["end_x_m"]) - x0, float(wall["end_y_m"]) - y0
        length = math.hypot(dx, dy)
        if inside is None or length <= 0:
            continue
        ux, uy = dx / length, dy / length
        start = float(door["position_along_wall_m"])
        end = start + float(door["width_m"])
        middle = (start + end) / 2
        half = float(wall.get("thickness_m") or 0.15) / 2
        probe = half + 0.30

        def at(station: float, nx: float, ny: float, off: float) -> tuple[float, float]:
            return x0 + ux * station + nx * off, y0 + uy * station + ny * off

        out = next(((nx, ny) for nx, ny in ((-uy, ux), (uy, -ux))
                    if not inside.covers(Point(at(middle, nx, ny, probe)))), None)
        if out is None or any(shape.covers(Point(at(middle, *out, probe))) for shape in rooms.values()):
            continue  # The space in front of the door belongs to a room.
        taken = _spans(source, wall, door, lambda x, y: (x - x0) * ux + (y - y0) * uy)
        latch_at_end = door.get("swing_side") != "right"
        # Clear wall on both sides of the door, up to the next opening or the face of the side wall.
        after = min([length - half, *(a for a, _ in taken if a >= end)]) - end
        before = start - max([half, *(b for _, b in taken if b <= start)])
        beside = [(after, 1, end), (before, -1, start)]
        station = next((jamb + side * min(FROM_JAMB_M, span / 2)
                        for span, side, jamb in (beside if latch_at_end else beside[::-1]) if span >= MIN_SPAN_M), None)
        height = LIGHT_HEIGHT_M
        if station is None:
            station = middle
            height = round(float(door["height_m"]) + float(door.get("sill_height_m") or 0) + OVER_DOOR_M, 3)
        x, y = at(station, *out, half + FACE_OFFSET_M)
        return {
            "schema": SCHEMA, "room_id": str(wall["room_id"]), "floor_id": ground, "door_id": str(door["id"]),
            "host_wall_segment_id": str(wall["id"]), "position_along_wall_m": round(station, 4),
            "x_m": round(x, 4), "y_m": round(y, 4), "outward_normal_xy": [round(out[0], 6), round(out[1], 6)],
            "mounting_height_m": height, "beside_door": station != middle,
        }
    return None


def entry_recess(source: dict[str, Any], light: dict[str, Any], footprint_mm: list[list[float]]) -> Polygon | None:
    """Floor area in front of that door that the roof outline covers, up to the wall faces. Metres."""
    rooms = _rooms(source, light["floor_id"])
    walls = []
    for wall in source.get("walls") or []:
        if str(wall.get("floor_id")) != light["floor_id"]:
            continue
        a, b = (float(wall["start_x_m"]), float(wall["start_y_m"])), (float(wall["end_x_m"]), float(wall["end_y_m"]))
        half = float(wall.get("thickness_m") or 0.15) / 2
        if a[0] == b[0] or a[1] == b[1]:
            walls.append(box(min(a[0], b[0]) - half, min(a[1], b[1]) - half, max(a[0], b[0]) + half, max(a[1], b[1]) + half))
    house = Polygon([(p[0] / 1000, p[1] / 1000) for p in footprint_mm])
    rest = house.difference(unary_union([*rooms.values(), *walls]))
    parts = rest.geoms if isinstance(rest, MultiPolygon) else [rest]
    spot = Point(light["x_m"], light["y_m"])
    return next((part for part in parts if isinstance(part, Polygon) and part.area >= MIN_RECESS_M2
                 and part.distance(spot) < 1e-6), None)


def recess_area_m2(snapshot: dict[str, Any], footprint_mm: list[list[float]]) -> float:
    """Board area over the entrance for a Run that has the entrance light. An earlier Run gets zero."""
    if not snapshot.get("entry_light"):
        return 0.0
    source = snapshot["architecture_geometry"]
    light = entry_light(source)
    shape = entry_recess(source, light, footprint_mm) if light else None
    return round(shape.area, 6) if shape is not None else 0.0
