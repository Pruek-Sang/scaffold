"""Clear walking width of each room once the furniture of the 3D model stands in it.

The widest circle that can roll from the entry (or the stair on an upper floor) to the
middle of a room gives the width. Nothing is moved and no accessibility rule is claimed.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points, unary_union

STEP_MM = 10
WIDEST_MM = 1200
# Flat items that a person walks over or that lie on other furniture.
WALKED_OVER = {"shower_tray", "pillow", "floor_drain"}
# The frozen fixtures of a Run mark the shower zone and the drain as thin plates of 10 mm.
FLAT_M = 0.02
FIXTURES = {"Water closet": "โถส้วม", "Basin": "อ่างล้างหน้า"}
NAMES = {
    "bed": "เตียง", "nightstand": "โต๊ะข้างเตียง", "sofa": "โซฟา", "sofa_back": "โซฟา", "coffee_table": "โต๊ะกลาง",
    "dining_table": "โต๊ะอาหาร", "dining_chair": "เก้าอี้อาหาร", "kitchen_counter": "เคาน์เตอร์ครัว",
    "laundry_counter": "เคาน์เตอร์ซักล้าง", "vanity": "เคาน์เตอร์อ่าง", "headboard": "หัวเตียง",
}
OUTSIDE = {"parking", "terrace", "balcony"}


def _parts(shape: BaseGeometry) -> list[Any]:
    return [part for part in getattr(shape, "geoms", [shape]) if part.area > 0]


def _axis(wall: Mapping[str, Any]) -> LineString:
    return LineString([(1000 * float(wall[f"{end}_x_m"]), 1000 * float(wall[f"{end}_y_m"])) for end in ("start", "end")])


def _passage(opening: Mapping[str, Any], wall: Mapping[str, Any], reach_mm: float = 1.0) -> Polygon:
    axis, start = _axis(wall), 1000 * float(opening["position_along_wall_m"])
    line = LineString([axis.interpolate(start), axis.interpolate(start + 1000 * float(opening["width_m"]))])
    return line.buffer(500 * float(wall["thickness_m"]) + reach_mm, cap_style="flat")


def _middle(room: BaseGeometry, start: Any) -> bool:
    """Reached when the circle has come well clear of the doorway into the room."""
    inner = room.buffer(-300)
    return not inner.is_empty and start.intersects(inner)


def _narrowest(solid: Sequence[tuple[str, Any]], area: Any, wider: Any, room: Any, width: int) -> dict[str, Any]:
    """The gap that lets this width through and stops the next one, on the way from reached ground to the room."""
    lost = area.difference(wider.buffer(STEP_MM)) if not wider.is_empty else area
    best: tuple[float, list[list[int]], list[str]] | None = None
    for (first, one), (second, two) in combinations(solid, 2):
        if not width - 1 <= one.distance(two) < width + STEP_MM + 1:
            continue
        a, b = nearest_points(one, two)
        middle = LineString([a, b]).centroid
        if middle.distance(area) > STEP_MM or lost.distance(middle) > 2 * STEP_MM:
            continue
        far = middle.distance(room) + (0.0 if wider.is_empty else middle.distance(wider))
        if best is None or far < best[0]:
            best = far, [[round(point.x), round(point.y)] for point in (a, b)], [first, second]
    return {} if best is None else {"gap_mm": best[1], "between": best[2]}


def floor_walk_clearance(
    rooms: Mapping[str, tuple[str, Polygon]], walls: Sequence[Mapping[str, Any]], openings: Iterable[Mapping[str, Any]],
    bodies: Sequence[tuple[str, Polygon]], start: BaseGeometry, covered: Sequence[Polygon] = (),
) -> list[dict[str, Any]]:
    """Width in millimetres to each room, and the two bodies that hold the narrowest point.

    `covered` is floor a person may cross, such as the carport, without a result of its own.
    """
    hosts = {str(wall["id"]): wall for wall in walls}
    passages = [_passage(row, hosts[str(row["wall_segment_id"])]) for row in openings
                if row["opening_type"] != "window" and str(row["wall_segment_id"]) in hosts]
    doorways = unary_union(passages)
    solid = [("ผนัง", part) for wall in walls
             for part in _parts(_axis(wall).buffer(500 * float(wall["thickness_m"]), cap_style="square").difference(doorways))]
    solid += bodies
    floor = unary_union([shape for _, shape in rooms.values()] + [*covered, *passages, start])
    free = floor.difference(unary_union([shape for _, shape in solid]))

    def reached(width: int) -> Any:
        clear = free.buffer(-width / 2 + 0.5)
        return unary_union([part for part in _parts(clear) if part.intersects(start)])

    result = []
    widths = range(WIDEST_MM, 0, -STEP_MM)
    areas: dict[int, Any] = {}

    def area(width: int) -> Any:
        if width not in areas:
            areas[width] = reached(width)
        return areas[width]

    for key, (name, shape) in rooms.items():
        low, high = 0, len(widths) - 1
        if not _middle(shape, area(widths[high])):
            result.append({"room_id": key, "room": name, "clear_mm": 0, "gap_mm": None, "between": []})
            continue
        while low < high:
            half = (low + high) // 2
            if _middle(shape, area(widths[half])):
                high = half
            else:
                low = half + 1
        width = widths[low]
        row: dict[str, Any] = {"room_id": key, "room": name, "clear_mm": width, "gap_mm": None, "between": []}
        if width < WIDEST_MM:
            row.update(_narrowest(solid, area(width), area(width + STEP_MM), shape, width))
        result.append(row)
    return result


def walk_clearance(geometry: Mapping[str, Any], furniture: Iterable[Mapping[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Rooms of every floor, measured from the entry door or from the stair."""
    pieces = [row for row in furniture if row.get("category") not in WALKED_OVER
              and (row.get("height_m") is None or float(row["height_m"]) > FLAT_M)]
    ancillary = geometry.get("ancillary_geometry") or {}
    result: dict[int, list[dict[str, Any]]] = {}
    for floor in geometry.get("floors") or ():
        key, number = str(floor["id"]), int(floor["floor_number"])
        walls = [wall for wall in geometry["walls"] if str(wall["floor_id"]) == key]
        hosts = {str(wall["id"]): wall for wall in walls}
        rooms, covered = {}, []
        for room in geometry["rooms"]:
            if str(room["floor_id"]) != key or room["room_type"] in {"stair", "staircase"}:
                continue
            ring = sorted((v for v in geometry["boundaries"] if str(v["room_id"]) == str(room["id"])),
                          key=lambda v: v["vertex_order"])
            corners = [(1000 * float(vertex["x_m"]), 1000 * float(vertex["y_m"])) for vertex in ring]
            if room["room_type"] in OUTSIDE:
                covered.append(Polygon(corners))
            else:
                rooms[str(room["id"])] = (str(room["name"]), Polygon(corners))
        openings = [row for row in geometry["openings"] if str(row["wall_segment_id"]) in hosts]
        entries = [row for row in openings if "entry" in str(row.get("opening_subtype"))]
        shafts = [row for row in openings if row.get("opening_subtype") == "stair_passage"]
        begin = entries if len(entries) == 1 else shafts
        if not begin or not rooms:
            continue
        bodies = []
        for column in ancillary.get("columns_v2") or []:
            if int(column.get("floor_number") or number) != number or column.get("section_width_m") is None:
                continue
            x, y = 1000 * float(column["x_m"]), 1000 * float(column["y_m"])
            w, d = 500 * float(column["section_width_m"]), 500 * float(column["section_depth_m"])
            bodies.append((f"เสา {column.get('column_label') or ''}".strip(), box(x - w, y - d, x + w, y + d)))
        for piece in pieces:
            if str(piece["floor_id"]) == key:
                x, y = 1000 * float(piece["x_m"]), 1000 * float(piece["y_m"])
                w, d = 1000 * float(piece["width_m"]), 1000 * float(piece["depth_m"])
                body: Any = box(x, y, x + w, y + d)
                if piece.get("shape") == "circle":
                    body = Point(x + w / 2, y + d / 2).buffer(math.sqrt(w * d) / 2)
                name = NAMES.get(str(piece.get("category")), str(piece["name"]))
                for english, thai in FIXTURES.items():
                    name = name.replace(english, thai) if name.startswith(english) else name
                bodies.append((name, body))
        # The person stands outside the door, or on the stair, before the first step in.
        pad = _passage(begin[0], hosts[str(begin[0]["wall_segment_id"])], WIDEST_MM)
        outside = pad.difference(unary_union([*covered, *(shape for _, shape in rooms.values())]))
        start = pad if outside.is_empty else outside
        result[number] = floor_walk_clearance(rooms, walls, openings, bodies, start, covered)
    return result
