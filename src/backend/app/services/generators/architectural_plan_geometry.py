"""Source-owned wall and opening geometry shared by CAD and PDF renderers."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator
from typing import Any

from app.services.generators.cad_package_contract import MIN_RENDERABLE_OPENING_SPAN_MM

logger = logging.getLogger("scaffold.generators.architectural_plan_geometry")

Point = tuple[float, float]
LineSegment = tuple[Point, Point]


def wall_key(value: Any) -> str:
    return str(value or "")


def wall_geometry(
    wall: dict[str, Any],
) -> tuple[Point, Point, float, float, float]:
    start = (float(wall.get("start_x_mm", 0.0)), float(wall.get("start_y_mm", 0.0)))
    end = (float(wall.get("end_x_mm", 0.0)), float(wall.get("end_y_mm", 0.0)))
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= MIN_RENDERABLE_OPENING_SPAN_MM:
        raise ValueError(f"Wall {wall_key(wall.get('id'))} has zero length")
    return start, end, length, dx / length, dy / length


def point_on_wall(wall: dict[str, Any], distance_mm: float) -> Point:
    start, _end, length, ux, uy = wall_geometry(wall)
    clamped = min(max(distance_mm, 0.0), length)
    return start[0] + ux * clamped, start[1] + uy * clamped


def project_point_to_wall(wall: dict[str, Any], point: Point) -> float:
    start, _end, length, ux, uy = wall_geometry(wall)
    projected = (point[0] - start[0]) * ux + (point[1] - start[1]) * uy
    return min(max(projected, 0.0), length)


def opening_span(wall: dict[str, Any], opening: dict[str, Any]) -> tuple[float, float]:
    _start, _end, length, _ux, _uy = wall_geometry(wall)
    span_start = min(max(float(opening.get("position_along_wall_mm", 0.0)), 0.0), length)
    span_end = min(span_start + max(float(opening.get("width_mm", 0.0)), 0.0), length)
    return span_start, span_end


def solid_wall_intervals(
    length_mm: float, opening_spans: list[tuple[float, float]],
) -> list[tuple[float, float]]:
    merged: list[list[float]] = []
    for start, end in sorted(opening_spans):
        clipped_start = min(max(start, 0.0), length_mm)
        clipped_end = min(max(end, clipped_start), length_mm)
        if clipped_end - clipped_start <= MIN_RENDERABLE_OPENING_SPAN_MM:
            continue
        if merged and clipped_start <= merged[-1][1] + MIN_RENDERABLE_OPENING_SPAN_MM:
            merged[-1][1] = max(merged[-1][1], clipped_end)
        else:
            merged.append([clipped_start, clipped_end])

    intervals: list[tuple[float, float]] = []
    cursor = 0.0
    for start, end in merged:
        if start - cursor > MIN_RENDERABLE_OPENING_SPAN_MM:
            intervals.append((cursor, start))
        cursor = max(cursor, end)
    if length_mm - cursor > MIN_RENDERABLE_OPENING_SPAN_MM:
        intervals.append((cursor, length_mm))
    return intervals


def opening_spans_by_wall(
    walls: list[dict[str, Any]], openings: list[dict[str, Any]],
) -> dict[str, list[tuple[float, float]]]:
    walls_by_id = {wall_key(wall.get("id")): wall for wall in walls}
    spans: dict[str, list[tuple[float, float]]] = {}
    for opening in openings:
        host_id = wall_key(opening.get("host_wall_segment_id"))
        host = walls_by_id.get(host_id)
        if host is None:
            logger.warning(
                "Skipping wall gap for opening %s without host wall %s",
                opening.get("id"), host_id,
            )
            continue
        host_span = opening_span(host, opening)
        spans.setdefault(host_id, []).append(host_span)

        adjacent_id = wall_key(host.get("adjacent_wall_segment_id"))
        adjacent = walls_by_id.get(adjacent_id)
        if adjacent is None:
            continue
        first_point = point_on_wall(host, host_span[0])
        second_point = point_on_wall(host, host_span[1])
        projected = sorted(
            (project_point_to_wall(adjacent, first_point), project_point_to_wall(adjacent, second_point))
        )
        spans.setdefault(adjacent_id, []).append((projected[0], projected[1]))
    return spans


def wall_face_segments(
    walls: list[dict[str, Any]], openings: list[dict[str, Any]],
) -> Iterator[tuple[dict[str, Any], tuple[LineSegment, ...]]]:
    spans_by_wall = opening_spans_by_wall(walls, openings)
    drawn_geometry: set[tuple[Point, Point, float]] = set()
    for wall in walls:
        wall_id = wall_key(wall.get("id"))
        start, end, length, ux, uy = wall_geometry(wall)
        thickness = max(float(wall.get("thickness_mm", 150.0)), 20.0)
        canonical_endpoints = tuple(
            sorted(((round(start[0], 3), round(start[1], 3)), (round(end[0], 3), round(end[1], 3))))
        )
        geometry_key = (canonical_endpoints[0], canonical_endpoints[1], round(thickness, 3))
        if geometry_key in drawn_geometry:
            continue
        drawn_geometry.add(geometry_key)
        nx, ny = -uy, ux
        segments: list[LineSegment] = []
        for interval_start, interval_end in solid_wall_intervals(
            length, spans_by_wall.get(wall_id, []),
        ):
            center_start = (start[0] + ux * interval_start, start[1] + uy * interval_start)
            center_end = (start[0] + ux * interval_end, start[1] + uy * interval_end)
            half = thickness / 2.0
            first_start = (center_start[0] + nx * half, center_start[1] + ny * half)
            first_end = (center_end[0] + nx * half, center_end[1] + ny * half)
            second_start = (center_start[0] - nx * half, center_start[1] - ny * half)
            second_end = (center_end[0] - nx * half, center_end[1] - ny * half)
            segments.extend(
                ((first_start, first_end), (first_end, second_end),
                 (second_end, second_start), (second_start, first_start))
            )
        yield wall, tuple(segments)
