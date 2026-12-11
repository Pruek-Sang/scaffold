"""Shared Wall-Span Ledger coordinating Structural Columns, Openings, and MEP Wall-Mounting.

Enforces deterministic priority ordering on every architectural wall segment:
  1. Structural column zones `±(col_b/2 + 0.15 m)` — openings never get bisected by columns (P-07).
  2. Doors, `cased_opening`, `stair_passage`, and `vehicle_open_front`.
  3. Windows — reserving at least `1.15 m` of clear solid wall in every `ac_target_rooms` room (BQ-6/P-10).
  4. Wall-mounted MEP hosts (`air_conditioner` >= 1.10 m clear solid span; `switch` >= 0.30 m beside door).
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.layout_engine import RoomLayout

DEFAULT_COLUMN_CLEARANCE_HALF_M = 0.12  # 0.20m col / 2 + 0.02m (opening_layout adds 0.10m edge clearance -> 0.22m total)
DEFAULT_AC_CLEAR_SPAN_M = 1.15
DEFAULT_SWITCH_CLEAR_SPAN_M = 0.30


@dataclass(frozen=True)
class WallSpanInterval:
    """One occupied span along a wall segment [start_m, end_m] in local wall coordinates."""

    start_m: float
    end_m: float
    kind: str  # "column" | "stair" | "door" | "cased_opening" | "window" | "ac" | "switch"
    ref_id: str = ""


@dataclass(frozen=True)
class WallHostPlacement:
    """Verified solid-wall placement for a wall-mounted MEP device (AC / Switch)."""

    wall_segment_id: str
    room_id: str
    position_along_wall_m: float
    span_length_m: float
    world_x_m: float
    world_y_m: float
    normal_dx: float
    normal_dy: float
    host_wall_status: str = "derived_preliminary_host"


def wall_endpoints_from_room(room: RoomLayout, wall_order: int) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return canonical (start, end) endpoints matching WallSegment orders 1..4."""
    x0, y0 = room.x, room.y
    x1, y1 = room.x + room.width, room.y + room.length
    if wall_order == 1:
        return (x0, y0), (x1, y0)
    if wall_order == 2:
        return (x1, y0), (x1, y1)
    if wall_order == 3:
        return (x1, y1), (x0, y1)
    if wall_order == 4:
        return (x0, y1), (x0, y0)
    raise ValueError(f"Unsupported wall_order: {wall_order}")


def predict_preliminary_column_coords(
    rooms: Sequence[RoomLayout],
    stair_boxes: Sequence[tuple[float, float, float, float]] = (),
    *,
    min_span_m: float = 2.5,
    max_span_m: float = 5.5,
) -> list[tuple[float, float]]:
    """Predict deterministic Civil V2 column grid intersections from floor rooms & stairs.

    Uses the exact same axis subdivision rules as `framing_load_path._subdivide_axis_coords`
    so openings avoid future structural columns during architectural materialization (P-07).
    """
    from app.services.calculators.civil_v2.framing_load_path import (
        _point_inside_protected_zone,
        _subdivide_axis_coords,
    )

    if not rooms:
        return []
    wall_xs: list[float] = []
    wall_ys: list[float] = []
    protected_zones: list[Polygon] = []
    protected_xs: list[float] = []
    protected_ys: list[float] = []
    room_polys: list[Polygon] = []

    for rm in rooms:
        x0, y0, x1, y1 = rm.x, rm.y, rm.x + rm.width, rm.y + rm.length
        poly = box(x0, y0, x1, y1)
        room_polys.append(poly)
        wall_xs.extend([x0, x1])
        wall_ys.extend([y0, y1])
        if rm.room_type.lower() == "parking":
            protected_zones.append(poly)
            protected_xs.extend([x0, x1])
            protected_ys.extend([y0, y1])

    for sx, sy, sw, sl in stair_boxes:
        sp = box(sx, sy, sx + sw, sy + sl)
        room_polys.append(sp)
        protected_zones.append(sp)
        wall_xs.extend([sx, sx + sw])
        wall_ys.extend([sy, sy + sl])
        protected_xs.extend([sx, sx + sw])
        protected_ys.extend([sy, sy + sl])

    x_axes = _subdivide_axis_coords(
        wall_xs, priority_coords=protected_xs, min_span_m=min_span_m, max_span_m=max_span_m
    )
    y_axes = _subdivide_axis_coords(
        wall_ys, priority_coords=protected_ys, min_span_m=min_span_m, max_span_m=max_span_m
    )
    floor_union = unary_union(room_polys)

    coords: list[tuple[float, float]] = []
    for xm in x_axes:
        for ym in y_axes:
            if _point_inside_protected_zone(xm, ym, protected_zones):
                continue
            if floor_union.distance(Point(xm, ym)) > 0.25:
                continue
            coords.append((round(xm, 4), round(ym, 4)))
    return coords


def compute_column_wall_reservations(
    rooms: Sequence[RoomLayout],
    column_coords: Sequence[tuple[float, float]],
    *,
    col_half_clearance_m: float = DEFAULT_COLUMN_CLEARANCE_HALF_M,
    wall_proximity_tol_m: float = 0.15,
) -> dict[tuple[uuid.UUID, int], list[tuple[float, float]]]:
    """Convert structural column points into reserved wall spans [(low_m, high_m)] per room wall.

    A column centred on a wall corner uses the existing wall-end allowance.
    If its centre falls inside the wall span, reserve the projected width even
    when the centre is close to an endpoint.
    """
    reservations: dict[tuple[uuid.UUID, int], list[tuple[float, float]]] = {}
    if not column_coords:
        return reservations

    for rm in rooms:
        for order in (1, 2, 3, 4):
            p0, p1 = wall_endpoints_from_room(rm, order)
            line = LineString([p0, p1])
            wlen = line.length
            if wlen <= 1e-4:
                continue
            spans: list[tuple[float, float]] = []
            for cx, cy in column_coords:
                pt = Point(cx, cy)
                if line.distance(pt) > wall_proximity_tol_m:
                    continue
                t = float(line.project(pt))
                if 1e-6 < t < wlen - 1e-6:
                    lo = round(max(0.0, t - col_half_clearance_m), 4)
                    hi = round(min(wlen, t + col_half_clearance_m), 4)
                    if hi - lo > 0.01:
                        spans.append((lo, hi))
            if spans:
                reservations[(rm.room_id, order)] = merge_intervals(spans)
    return reservations


def merge_intervals(intervals: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Merge overlapping [lo, hi] spans sorted ascending."""
    if not intervals:
        return []
    ordered = sorted((min(a, b), max(a, b)) for a, b in intervals if abs(b - a) > 1e-9)
    merged: list[tuple[float, float]] = [ordered[0]]
    for lo, hi in ordered[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1e-6:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return merged


def free_wall_intervals(
    wall_length_m: float,
    occupied: Sequence[tuple[float, float]],
    *,
    edge_clearance_m: float = 0.10,
) -> list[tuple[float, float]]:
    """Return sorted clear intervals [(start_m, end_m)] on a wall segment after subtracting occupied spans."""
    lo_bound = edge_clearance_m
    hi_bound = wall_length_m - edge_clearance_m
    if hi_bound <= lo_bound + 1e-6:
        return []
    blocked = merge_intervals(
        [
            (max(lo_bound, a - edge_clearance_m), min(hi_bound, b + edge_clearance_m))
            for a, b in occupied
            if b + edge_clearance_m > lo_bound and a - edge_clearance_m < hi_bound
        ]
    )
    free: list[tuple[float, float]] = []
    cursor = lo_bound
    for b_lo, b_hi in blocked:
        if b_lo - cursor > 1e-6:
            free.append((round(cursor, 4), round(b_lo, 4)))
        cursor = max(cursor, b_hi)
    if hi_bound - cursor > 1e-6:
        free.append((round(cursor, 4), round(hi_bound, 4)))
    return free


def find_clear_wall_host_for_room(
    *,
    room_id: str,
    room_walls: Sequence[Mapping[str, Any]],
    openings: Sequence[Mapping[str, Any]],
    column_coords: Sequence[tuple[float, float]] = (),
    min_clear_span_m: float = DEFAULT_AC_CLEAR_SPAN_M,
    prefer_interior: bool = True,
    near_door_only: bool = False,
    col_half_clearance_m: float = DEFAULT_COLUMN_CLEARANCE_HALF_M,
    occupied_points: Sequence[tuple[float, float]] = (),
    min_separation_m: float = 0.45,
    inward_offset_m: float = 0.22,
) -> WallHostPlacement | None:
    """Find the best clear solid wall span inside a room for hosting an AC unit or wall switch.

    Checks all walls belonging to `room_id` against:
    - All openings on that wall (doors, windows, cased_opening, stair_passage)
    - All structural columns intersecting that wall (`±col_half_clearance_m`)
    - Already placed devices in `occupied_points` (`>= min_separation_m`)
    - Optional proximity to the room's entry door (`near_door_only=True` for wall switches)
    """
    candidates = find_clear_wall_hosts_for_room(
        room_id=room_id,
        room_walls=room_walls,
        openings=openings,
        column_coords=column_coords,
        min_clear_span_m=min_clear_span_m,
        prefer_interior=prefer_interior,
        near_door_only=near_door_only,
        col_half_clearance_m=col_half_clearance_m,
        occupied_points=occupied_points,
        min_separation_m=min_separation_m,
        inward_offset_m=inward_offset_m,
    )
    return candidates[0] if candidates else None


def find_clear_wall_hosts_for_room(
    *,
    room_id: str,
    room_walls: Sequence[Mapping[str, Any]],
    openings: Sequence[Mapping[str, Any]],
    column_coords: Sequence[tuple[float, float]] = (),
    min_clear_span_m: float = DEFAULT_AC_CLEAR_SPAN_M,
    prefer_interior: bool = True,
    near_door_only: bool = False,
    col_half_clearance_m: float = DEFAULT_COLUMN_CLEARANCE_HALF_M,
    occupied_points: Sequence[tuple[float, float]] = (),
    min_separation_m: float = 0.45,
    inward_offset_m: float = 0.22,
) -> list[WallHostPlacement]:
    """Return ranked clear solid wall-host candidates inside a room respecting occupied points."""
    openings_by_wall: dict[str, list[Mapping[str, Any]]] = {}
    for op in openings:
        wid = str(op.get("wall_segment_id") or op.get("host_wall_segment_id") or "")
        if wid:
            openings_by_wall.setdefault(wid, []).append(op)

    def _is_clear_of_occupied(wx: float, wy: float, nx: float, ny: float) -> bool:
        if not occupied_points:
            return True
        ox = wx + nx * inward_offset_m
        oy = wy + ny * inward_offset_m
        return all(
            math.hypot(ox - px, oy - py) >= min_separation_m
            and math.hypot(wx - px, wy - py) >= min_separation_m * 0.75
            for px, py in occupied_points
        )

    candidates: list[tuple[int, float, float, WallHostPlacement]] = []
    for wall in room_walls:
        wid = str(wall.get("id") or "")
        if not wid:
            continue
        x0, y0 = float(wall["start_x_m"]), float(wall["start_y_m"])
        x1, y1 = float(wall["end_x_m"]), float(wall["end_y_m"])
        dx, dy = x1 - x0, y1 - y0
        wlen = math.hypot(dx, dy)
        if wlen < min_clear_span_m + 0.15:
            continue
        ux, uy = dx / wlen, dy / wlen
        # Inward normal for CCW room boundary wall (left normal of start->end)
        nx, ny = -uy, ux

        wall_ops = openings_by_wall.get(wid, [])
        occupied: list[tuple[float, float]] = []
        door_spans: list[tuple[float, float]] = []
        for op in wall_ops:
            pos = float(op.get("position_along_wall_m") or 0.0)
            w = float(op.get("width_m") or 0.0)
            if w > 0:
                occupied.append((pos, pos + w))
                if op.get("opening_type") == "door" or op.get("opening_subtype") == "cased_opening":
                    door_spans.append((pos, pos + w))

        # Subtract columns along this wall
        wline = LineString([(x0, y0), (x1, y1)])
        for cx, cy in column_coords:
            pt = Point(cx, cy)
            if wline.distance(pt) <= 0.18:
                t = float(wline.project(pt))
                occupied.append((max(0.0, t - col_half_clearance_m), min(wlen, t + col_half_clearance_m)))

        edge_margin = 0.25 if near_door_only else 0.20
        clear_spans = free_wall_intervals(wlen, occupied, edge_clearance_m=edge_margin)
        is_ext = bool(wall.get("is_exterior"))

        if near_door_only:
            if not door_spans:
                continue
            for d_lo, d_hi in door_spans:
                for c_lo, c_hi in clear_spans:
                    if c_hi - c_lo + 1e-6 < min_clear_span_m:
                        continue
                    # Pick the end of the clear span closest to the door jamb
                    if c_hi <= d_lo + 0.15:
                        pos_m = round(c_hi - min_clear_span_m / 2.0, 4)
                        dist_to_door = abs(d_lo - pos_m)
                    elif c_lo >= d_hi - 0.15:
                        pos_m = round(c_lo + min_clear_span_m / 2.0, 4)
                        dist_to_door = abs(pos_m - d_hi)
                    else:
                        continue
                    wx = round(x0 + ux * pos_m, 4)
                    wy = round(y0 + uy * pos_m, 4)
                    if not _is_clear_of_occupied(wx, wy, nx, ny):
                        continue
                    candidates.append(
                        (
                            0 if not is_ext else 1,
                            dist_to_door,
                            -(c_hi - c_lo),
                            WallHostPlacement(
                                wall_segment_id=wid,
                                room_id=room_id,
                                position_along_wall_m=pos_m,
                                span_length_m=round(c_hi - c_lo, 4),
                                world_x_m=wx,
                                world_y_m=wy,
                                normal_dx=round(nx, 4),
                                normal_dy=round(ny, 4),
                            ),
                        )
                    )
        else:
            for c_lo, c_hi in clear_spans:
                span = c_hi - c_lo
                if span + 1e-6 < min_clear_span_m:
                    continue
                # Sample midpoint first, plus quarter/three-quarter points on long spans when multiple units share a wall
                sample_positions = [round((c_lo + c_hi) / 2.0, 4)]
                if span >= min_clear_span_m * 1.8:
                    sample_positions.extend([
                        round(c_lo + min_clear_span_m / 2.0, 4),
                        round(c_hi - min_clear_span_m / 2.0, 4),
                    ])
                prio = 0 if ((not is_ext) == prefer_interior) else 1
                has_op_penalty = 0 if not wall_ops else 1
                for s_idx, pos_m in enumerate(sample_positions):
                    wx = round(x0 + ux * pos_m, 4)
                    wy = round(y0 + uy * pos_m, 4)
                    if not _is_clear_of_occupied(wx, wy, nx, ny):
                        continue
                    candidates.append(
                        (
                            has_op_penalty * 2 + prio + (1 if s_idx > 0 else 0),
                            -span,
                            float(wall.get("segment_order") or 0) + s_idx * 0.01,
                            WallHostPlacement(
                                wall_segment_id=wid,
                                room_id=room_id,
                                position_along_wall_m=pos_m,
                                span_length_m=round(span, 4),
                                world_x_m=wx,
                                world_y_m=wy,
                                normal_dx=round(nx, 4),
                                normal_dy=round(ny, 4),
                            ),
                        )
                    )

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    return [item[3] for item in candidates]
