"""Outside dimension chains, columns and entry outline of the floor-plan sheet.

Room numbers on the plan run between wall centrelines. The chains here give the
distances a builder sets out from: column lines and both edges of every door
and window that opens to the outside, the carport or the terrace.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.services.generators.architectural_plan_geometry import (
    opening_endpoints,
    wall_geometry,
    wall_key,
)
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

OPEN_ROOM_TYPES = frozenset({"parking", "terrace"})
SIDES = ("top", "left", "bottom", "right")
CHAIN_FONT_PT = 8.0
ROW_PT = 3.2 * mm
MAX_ROWS = 3
SAME_POINT_MM = 1.0


@dataclass(frozen=True)
class SideChain:
    """Set-out points along one side, in model millimetres, and the openings they locate."""

    side: str
    points_mm: tuple[float, ...]
    opening_ids: tuple[str, ...]
    skipped_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChainLabel:
    text: str
    centre: float
    row: int


def room_outline(room: Any) -> Polygon:
    points = list(getattr(room, "boundary_points_mm", None) or [])
    if len(points) >= 3:
        return Polygon(points)
    x, y = 1000 * float(room.x), 1000 * float(room.y)
    return box(x, y, x + 1000 * float(room.width), y + 1000 * float(room.length))


def is_open_room(room: Any) -> bool:
    return str(getattr(room, "room_type", "") or "").strip().lower() in OPEN_ROOM_TYPES


def stair_outlines(shafts: Iterable[Mapping[str, Any]], floor_number: int) -> list[Polygon]:
    """Stair wells that pass through a floor. They are not rooms, yet they are inside the house."""
    return [
        box(float(shaft["x_mm"]), float(shaft["y_mm"]),
            float(shaft["x_mm"]) + float(shaft["width_mm"]), float(shaft["y_mm"]) + float(shaft["length_mm"]))
        for shaft in shafts
        if int(shaft["bottom_floor_number"]) <= floor_number <= int(shaft["top_floor_number"])
    ]


def grid_positions(grids: Iterable[Mapping[str, Any]], direction: str) -> list[float]:
    found = {
        round(1000 * float(grid["position_m"]), 3) for grid in grids
        if str(grid.get("axis_direction") or "").upper() == direction and grid.get("position_m") is not None
    }
    return sorted(found)


def _merged(points: Iterable[float]) -> tuple[float, ...]:
    result: list[float] = []
    for point in sorted(points):
        if not result or point - result[-1] > SAME_POINT_MM:
            result.append(point)
    return tuple(result)


def _facing(first: Sequence[float], second: Sequence[float], thickness: float, inside: BaseGeometry) -> str | None:
    """Side of the house an opening looks to, or nothing for one between two rooms."""
    dx, dy = second[0] - first[0], second[1] - first[1]
    length = math.hypot(dx, dy)
    reach = max(thickness, 20.0) / 2 + 60.0
    nx, ny = -dy / length, dx / length
    middle = ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)
    ahead, behind = (inside.covers(Point(middle[0] + sign * nx * reach, middle[1] + sign * ny * reach)) for sign in (1, -1))
    if ahead == behind:
        return None
    if ahead:
        nx, ny = -nx, -ny
    if abs(nx) > 0.999:
        return "right" if nx > 0 else "left"
    if abs(ny) > 0.999:
        return "top" if ny > 0 else "bottom"
    return None


def side_chains(
    rooms: Sequence[Any], shafts: Iterable[Polygon], walls: Sequence[dict[str, Any]],
    openings: Sequence[dict[str, Any]], grids: Sequence[Mapping[str, Any]],
    extent: tuple[float, float, float, float],
) -> dict[str, SideChain]:
    """Set-out chain of every side that has a door or window.

    Where two openings of one side lie behind one another, the outer one is
    dimensioned and the other is reported instead of mixing their edges.
    """
    # Room outlines share their wall centrelines. A small overlap closes rounding gaps between them.
    inside = unary_union([outline.buffer(1.0, join_style=2) for outline in (
        *(room_outline(room) for room in rooms if not is_open_room(room)), *shafts)])
    hosts = {wall_key(wall.get("id")): wall for wall in walls}
    found: dict[str, list[tuple[float, float, float, str]]] = {side: [] for side in SIDES}
    for index, opening in enumerate(openings):
        host = hosts.get(wall_key(opening.get("host_wall_segment_id")))
        if host is None or str(opening.get("opening_type") or "").casefold() not in {"door", "window"}:
            continue
        first, second = opening_endpoints(host, opening)
        side = _facing(first, second, float(host.get("thickness_mm") or 0), inside)
        if side is None:
            continue
        along = 0 if side in {"top", "bottom"} else 1
        low, high = sorted((first[along], second[along]))
        depth = first[1 - along] * (1 if side in {"top", "right"} else -1)
        found[side].append((-depth, low, high, str(opening.get("id") or index)))
    chains = {}
    for side, rows in found.items():
        if not rows:
            continue
        horizontal = side in {"top", "bottom"}
        low, high = (extent[0], extent[2]) if horizontal else (extent[1], extent[3])
        shown: list[tuple[float, float, str]] = []
        skipped: list[str] = []
        for _depth, start, end, key in sorted(rows):
            if any(start < other_end - SAME_POINT_MM and end > other_start + SAME_POINT_MM
                   for other_start, other_end, _key in shown):
                skipped.append(key)
            else:
                shown.append((start, end, key))
        lines = [value for value in grid_positions(grids, "X" if horizontal else "Y")
                 if low < value < high and not any(start < value < end for start, end, _key in shown)]
        points = _merged([low, high, *lines, *(value for start, end, _key in shown for value in (start, end))])
        chains[side] = SideChain(side, points, tuple(key for _start, _end, key in sorted(shown)), tuple(skipped))
    return chains


def grid_chain(grids: Sequence[Mapping[str, Any]], direction: str, low: float, high: float) -> tuple[float, ...]:
    """Column lines within the floor, or nothing when fewer than two of them are known."""
    lines = [value for value in grid_positions(grids, direction) if low - 1 <= value <= high + 1]
    return _merged([low, *lines, high]) if len(lines) >= 2 else ()


def chain_labels(points_mm: Sequence[float], points_per_mm: float, font: str) -> list[ChainLabel]:
    """Centre every distance on its own span. One too wide for the span moves to the next free row."""
    ends = [-math.inf] * MAX_ROWS
    labels = []
    for first, second in zip(points_mm, points_mm[1:]):
        text = f"{second - first:.0f}"
        centre, half = (first + second) / 2 * points_per_mm, stringWidth(text, font, CHAIN_FONT_PT) / 2 + 1.2
        row = 0 if 2 * half <= (second - first) * points_per_mm else next(
            (index for index in range(1, MAX_ROWS) if centre - half >= ends[index]), MAX_ROWS - 1)
        ends[row] = centre + half
        labels.append(ChainLabel(text, centre, row))
    return labels


def row_count(labels: Sequence[ChainLabel]) -> int:
    return 1 + max((label.row for label in labels), default=0)


def floor_columns(ancillary: Mapping[str, Any], floor_number: int) -> list[tuple[str, Polygon]]:
    """Structural columns of one floor with their section on plan."""
    columns = []
    for row in ancillary.get("columns_v2") or []:
        if int(row.get("floor_number") or 0) != floor_number:
            continue
        width, depth = (1000 * float(row.get(key) or 0) for key in ("section_width_m", "section_depth_m"))
        if width <= 0 or depth <= 0:
            continue
        x, y = 1000 * float(row["x_m"]), 1000 * float(row["y_m"])
        columns.append((str(row.get("column_label") or row.get("label") or ""),
                        box(x - width / 2, y - depth / 2, x + width / 2, y + depth / 2)))
    return columns


def columns_inside_rooms(
    columns: Iterable[tuple[str, Polygon]], rooms: Sequence[Any], walls: Sequence[dict[str, Any]],
) -> list[tuple[str, str, float]]:
    """Columns that stand clear of every wall inside a closed room: label, room, clear gap to the nearest wall."""
    bodies = []
    for wall in walls:
        start, end, *_ = wall_geometry(wall)
        bodies.append(LineString((start, end)).buffer(max(float(wall.get("thickness_mm") or 0), 20.0) / 2, cap_style=3))
    result = []
    for label, shape in columns:
        room = next((room for room in rooms if not is_open_room(room) and room_outline(room).contains(shape)), None)
        if room is None or not bodies:
            continue
        gap = min(shape.distance(body) for body in bodies)
        if gap > 1:
            result.append((label, str(room.name), gap))
    return result


def entry_outlines(scene: Mapping[str, Any] | None) -> dict[str, list[list[tuple[float, float]]]]:
    """Entry parts of the 3D model on plan, split into floor, posts and the canopy above."""
    parts: dict[str, list[list[tuple[float, float]]]] = {"floor": [], "post": [], "above": []}
    for part in (scene or {}).get("entry_porch") or []:
        angle = math.radians(float(part["angle_deg"]))
        ux, uy = math.cos(angle), math.sin(angle)
        cx, cy = (1000 * float(value) for value in part["center_m"])
        w, d = 500 * float(part["width_m"]), 500 * float(part["depth_m"])
        ring = [(cx + ux * a * w - uy * b * d, cy + uy * a * w + ux * b * d)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        name = str(part["id"])
        kind = "above" if "portico" in name else "floor" if "slab" in name or "step" in name else "post"
        parts[kind].append(ring)
    return parts
