"""Read and register the closed source contours actually stroked on A2."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
import math
from typing import Any

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union


Point = tuple[float, float]
Ring = tuple[Point, ...]
Bounds = tuple[float, float, float, float]
MODEL_TOLERANCE_MM = 1.0
_PATH_JOIN_TOLERANCE_PT = 0.0001


def is_elevation_cover(
    path: dict[str, Any], drawings: Sequence[dict[str, Any]], tolerance_pt: float,
) -> bool:
    """Only ignore a white fill when later foreground strokes trace its perimeter."""
    if (path.get("type") != "f" or path.get("fill") != (1., 1., 1.)
            or path.get("fill_opacity") != 1 or len(path["items"]) != 1
            or path["items"][0][0] != "re" or path.get("seqno") is None):
        return False
    target = box(*path["items"][0][1])
    if target.is_empty or target.area <= 0:
        return False
    # Several adjacent walls can form a single cover. Preserve the model
    # tolerance and allow their individually drawn edges to meet at joints.
    border = target.boundary
    nearby = border.buffer(tolerance_pt)
    strokes = []
    for ink in drawings:
        if (ink.get("seqno", -1) <= path["seqno"] or ink.get("type") != "s"
                or not ink.get("color") or max(ink["color"]) > .5 or ink.get("stroke_opacity") != 1):
            continue
        for item in ink["items"]:
            if item[0] == "re":
                line = box(*item[1]).boundary
            elif item[0] == "l":
                line = LineString([tuple(item[1]), tuple(item[2])])
            else:
                continue
            if line.intersects(nearby):
                strokes.append(line)
    return bool(strokes) and unary_union(strokes).buffer(tolerance_pt).covers(border)


def contour_bounds(points: Ring) -> Bounds:
    xs, ys = zip(*points, strict=True)
    return min(xs), min(ys), max(xs), max(ys)


def _line_rings(path: dict[str, Any]) -> Iterator[Ring]:
    items = path["items"]
    run: list[Point] = []
    for item in items:
        if item[0] != "l":
            run = []
            continue
        start, end = (tuple(point) for point in item[1:])
        if not run or math.dist(run[-1], start) > _PATH_JOIN_TOLERANCE_PT:
            run = [start]
        if math.dist(run[0], end) <= _PATH_JOIN_TOLERANCE_PT:
            if len(run) >= 3:
                yield tuple(run)
            run = []
        else:
            run.append(end)
    # PyMuPDF can expose an implicit close on the final contiguous subpath.
    if len(run) >= 3 and path.get("closePath"):
        yield tuple(run)


def read_closed_pdf_contours(drawings: Sequence[dict[str, Any]]) -> list[Ring]:
    contours: list[Ring] = []
    for path in drawings:
        color = path.get("color")
        if (path["type"] not in {"s", "fs"} or color is None
                or any(abs(channel - 38 / 255) < .005 for channel in color)):
            continue
        for item in path["items"]:
            if item[0] == "re":
                rect = item[1]
                contours.append(tuple(tuple(point) for point in (rect.tl, rect.tr, rect.br, rect.bl)))
            elif item[0] == "qu":
                quad = item[1]
                contours.append(tuple(tuple(point) for point in (quad.ul, quad.ur, quad.lr, quad.ll)))
        contours.extend(_line_rings(path))
    return contours


def _corners(points: Ring, tolerance: float) -> Ring:
    if len(points) < 3:
        return ()
    polygon = Polygon(points)
    if not polygon.is_valid or polygon.area <= 0:
        return ()
    # ReportLab may split a straight edge at a source vertex. Ignore only
    # deviation two orders of magnitude below the existing comparison limit.
    return tuple(polygon.simplify(tolerance / 100).exterior.coords[:-1])


def _same_corners(expected: Ring, actual: Ring, tolerance: float) -> bool:
    if not expected or len(expected) != len(actual):
        return False
    return any(
        all(max(abs(x - a), abs(y - b)) <= tolerance
            for (x, y), (a, b) in zip(expected, ring[offset:] + ring[:offset], strict=True))
        for ring in (actual, actual[::-1]) for offset in range(len(ring))
    )


def register_facade_contours(
    expected: list[Ring], observed: list[Ring], factor: float,
) -> tuple[Point | None, list[Bounds], int, int]:
    tolerance = MODEL_TOLERANCE_MM * factor
    source = [_corners(ring, MODEL_TOLERANCE_MM) for ring in expected]
    if not source or not all(source):
        return None, [], 0, 0
    bounds = [contour_bounds(ring) for ring in source]
    left, bottom, right, top = max(bounds, key=lambda row: row[2] - row[0])
    paper = [(contour_bounds(ring), _corners(ring, tolerance)) for ring in observed]
    candidates = [
        (x0 - left * factor, y1 + bottom * factor)
        for ((x0, y0, x1, y1), corners) in paper
        if corners and abs(x1 - x0 - (right - left) * factor) <= tolerance
        and abs(y1 - y0 - (top - bottom) * factor) <= tolerance
    ]
    valid = []
    for ox, oy in candidates:
        targets = [tuple((ox + x * factor, oy - y * factor) for x, y in ring) for ring in source]
        projected = [contour_bounds(ring) for ring in targets]
        matches = [
            [i for i, (actual_bounds, actual) in enumerate(paper)
             if max(abs(a - b) for a, b in zip(target_bounds, actual_bounds, strict=True)) <= tolerance
             and _same_corners(target, actual, tolerance)]
            for target, target_bounds in zip(targets, projected, strict=True)
        ]
        if all(len(row) == 1 for row in matches) and len({row[0] for row in matches}) == len(source):
            valid.append(((ox, oy), projected))
    if len(valid) != 1:
        return None, [], len(candidates), len(valid)
    origin, projected = valid[0]
    return origin, projected, len(candidates), len(valid)
