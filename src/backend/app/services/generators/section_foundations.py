"""Project the frozen Civil V2 foundations onto a finite building section.

The structural plan, schedules, IFC and 3D scene all read ``foundations_v2``.
This module gives the building section the same pads, caps, codes and sizes.
Runs without Civil V2 keep the earlier ``composition.footings`` path.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from shapely.geometry import LineString, box

from app.services.calculators.foundation_source import foundation_top_level_m, pedestal_size_m
from app.services.generators.base import DXFFloorInput

Point = tuple[float, float]
Bounds = tuple[float, float, float, float]

DEFAULT_SLAB_MM = 150.0
PILE_EMBED_MM = 100.0
# Pile length needs a soil report, so a section shows a broken stub, never a length.
PILE_STUB_MM = 700.0
SAME_ROW_MM = 50.0
NO_FOUNDATION_NOTE = "No foundation cut or ahead of this view / see foundation plan"
_LOOKING: dict[str, Point] = {
    "north": (0.0, 1.0), "south": (0.0, -1.0), "east": (1.0, 0.0), "west": (-1.0, 0.0),
}


LABEL_GAP_MM = 20.0  # Free space on each side of a foundation code.


@dataclass(frozen=True)
class SectionSupport:
    """A pedestal or pile in section coordinates (station, level) in mm."""

    kind: str
    identity: str
    bounds: Bounds
    projection: str


@dataclass(frozen=True)
class SectionFoundation:
    code: str
    foundation_type: str
    projection: str
    bounds: Bounds
    width_mm: float
    length_mm: float
    depth_mm: float
    offset_from_cut_mm: float
    level_assumed: bool
    supports: tuple[SectionSupport, ...] = ()

    @property
    def lowest_mm(self) -> float:
        return min(self.bounds[1], *(item.bounds[1] for item in self.supports))

    def label_station(self, text_mm: float = 0.0, others: tuple[Bounds, ...] = ()) -> float:
        """Middle of the widest part of the pad that no pedestal or grid axis crosses.

        A code wider than that part stands beside the pad, on the side away from the other foundations.
        """
        left, _, right, _ = self.bounds
        axes = sorted((item.bounds[0] + item.bounds[2]) / 2 for item in self.supports
                      if item.kind == "pedestal")
        stops = [left, *(axis for axis in axes if left < axis < right), right]
        if len(stops) == 2:
            stops.insert(1, (left + right) / 2)
        start, end = max(zip(stops, stops[1:]), key=lambda pair: pair[1] - pair[0])
        if end - start >= text_mm + 2 * LABEL_GAP_MM or not text_mm:
            return (start + end) / 2
        away = text_mm / 2 + 3 * LABEL_GAP_MM

        def room(station: float) -> float:
            return min((max(low - station, station - high) for low, _, high, _ in others), default=math.inf)

        # The right side comes first when both sides are free.
        return max((right + away, left - away), key=lambda station: min(room(station), away))


def section_foundation_sources(spec: dict[str, Any]) -> dict[str, list[dict[str, Any]]] | None:
    """Return the frozen Civil V2 foundations and ground columns, or None for an earlier run."""
    architecture = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    ancillary = architecture.get("ancillary_geometry") or {}
    rows = ancillary.get("foundations_v2") or []
    if not rows:
        return None
    columns = ancillary.get("columns_v2") or []
    ground = min((int(row["floor_number"]) for row in columns), default=0)
    return {"foundations": list(rows),
            "columns": [row for row in columns if int(row["floor_number"]) == ground]}


def _mm(row: dict[str, Any], field: str, *, positive: bool = False) -> float:
    value = row.get(field)
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not math.isfinite(value) or (positive and value <= 0)):
        raise ValueError(f"SECTION_FOUNDATION_SOURCE: {row.get('footing_code') or row.get('id')}.{field}")
    return float(value) * 1000.0


def _looking(view_direction: str) -> Point | None:
    words = str(view_direction or "").lower().replace("_", " ").split()
    return _LOOKING.get(words[-1]) if words else None


def section_foundations(
    source: dict[str, list[dict[str, Any]]], floors: list[DXFFloorInput],
    start: Point, end: Point, view_direction: str,
) -> list[SectionFoundation]:
    """Select cut foundations, or the nearest row ahead of the viewer when the cut misses them all.

    A foundation behind the viewer is never returned. An empty list means that this
    section has no foundation to show, and the drawing must say so.
    """
    length = math.dist(start, end)
    unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
    cut = LineString((start, end))
    ground = min(floors, key=lambda floor: floor.floor_number)
    slab_mm = ground.slab_thickness_mm or DEFAULT_SLAB_MM
    # A title without a cardinal direction leaves the drawn line: its start is on the reader's left.
    looking = _looking(view_direction) or (-unit[1], unit[0])

    def station(point: Point) -> float:
        return (point[0] - start[0]) * unit[0] + (point[1] - start[1]) * unit[1]

    def span(shape: Any) -> tuple[float, float]:
        values = [station(point) for point in shape.exterior.coords]
        return min(values), max(values)

    def off_cut(point: Point) -> float:
        return (point[0] - start[0]) * unit[1] - (point[1] - start[1]) * unit[0]

    codes: set[str] = set()
    cut_rows: list[tuple[dict[str, Any], str, Any, tuple[float, float]]] = []
    other_rows: list[tuple[dict[str, Any], str, Any, tuple[float, float]]] = []
    for row in source["foundations"]:
        code = str(row.get("footing_code") or "").strip()
        if not code or code in codes:
            raise ValueError(f"SECTION_FOUNDATION_SOURCE: missing or duplicate footing code {code!r}")
        codes.add(code)
        x, y = _mm(row, "x_m"), _mm(row, "y_m")
        width, depth_y = _mm(row, "width_m", positive=True), _mm(row, "length_m", positive=True)
        shape = box(x, y, x + width, y + depth_y)
        overlap = cut.intersection(shape)
        if overlap.geom_type == "LineString" and overlap.length > 1e-6:
            # The section mark may stop inside a pad. Show the pad at its real
            # width on the cut plane so it can be checked against the schedule.
            reach = width + depth_y
            plane = LineString((
                (start[0] - reach * unit[0], start[1] - reach * unit[1]),
                (end[0] + reach * unit[0], end[1] + reach * unit[1]),
            )).intersection(shape)
            stations = [station(point) for point in plane.coords]
            cut_rows.append((row, code, shape, (min(stations), max(stations))))
        else:
            left, right = span(shape)
            if right > 0 and left < length:
                other_rows.append((row, code, shape, (left, right)))

    chosen, projection = cut_rows, "cut"
    candidates = [item for item in other_rows if (
        (item[2].centroid.x - start[0]) * looking[0]
        + (item[2].centroid.y - start[1]) * looking[1]) > 0]
    if not chosen and candidates:
        projection = "projected"
        nearest = min(candidates, key=lambda item: (round(cut.distance(item[2]), 3), round(item[3][0], 3), item[1]))
        row_offset = off_cut((nearest[2].centroid.x, nearest[2].centroid.y))
        chosen = [item for item in candidates
                  if abs(off_cut((item[2].centroid.x, item[2].centroid.y)) - row_offset) <= SAME_ROW_MM]

    result = []
    for row, code, shape, (left, right) in sorted(chosen, key=lambda item: (item[3][0], item[1])):
        depth = _mm(row, "depth_m", positive=True)
        top_m, assumed = foundation_top_level_m(
            row, ground_elevation_m=ground.level_z_mm / 1000.0, slab_thickness_m=slab_mm / 1000.0)
        top = top_m * 1000.0
        supports = []
        for column in source["columns"]:
            cx, cy = _mm(column, "x_m"), _mm(column, "y_m")
            min_x, min_y, max_x, max_y = shape.bounds
            if not (min_x <= cx <= max_x and min_y <= cy <= max_y):
                continue
            wide, deep = (1000 * side for side in pedestal_size_m(
                row, column, _mm(column, "section_width_m", positive=True) / 1000,
                _mm(column, "section_depth_m", positive=True) / 1000))
            stub = box(cx - wide / 2, cy - deep / 2, cx + wide / 2, cy + deep / 2)
            under_slab = ground.level_z_mm - slab_mm
            if under_slab - top > 10.0:
                low, high = span(stub)
                supports.append(SectionSupport(
                    "pedestal", str(column.get("id") or column.get("column_label") or ""),
                    (low, top, high, under_slab),
                    "cut" if projection == "cut" and cut.intersects(stub) else "projected"))
        if str(row.get("foundation_type")) == "pile_cap":
            centre = shape.centroid
            size = float(row.get("pile_diameter_mm") or 0.0)
            if not math.isfinite(size) or size <= 0:
                raise ValueError(f"SECTION_FOUNDATION_SOURCE: {code}.pile_diameter_mm")
            drawn: dict[float, SectionSupport] = {}
            for index, local in enumerate(row.get("pile_coordinates_local_m") or [], start=1):
                px, py = centre.x + float(local[0]) * 1000.0, centre.y + float(local[1]) * 1000.0
                pile = box(px - size / 2, py - size / 2, px + size / 2, py + size / 2)
                low, high = span(pile)
                state = "cut" if projection == "cut" and cut.intersects(pile) else "projected"
                item = SectionSupport("pile", f"{code}-{index}",
                    (low, top - depth - PILE_STUB_MM, high, top - depth + PILE_EMBED_MM), state)
                key = round(low, 1)
                if key not in drawn or (state == "cut" and drawn[key].projection != "cut"):
                    drawn[key] = item
            supports.extend(drawn[key] for key in sorted(drawn))
        result.append(SectionFoundation(
            code=code, foundation_type=str(row.get("foundation_type") or "isolated"), projection=projection,
            bounds=(left, top - depth, right, top), width_mm=shape.bounds[2] - shape.bounds[0],
            length_mm=shape.bounds[3] - shape.bounds[1], depth_mm=depth,
            offset_from_cut_mm=0.0 if projection == "cut" else cut.distance(shape),
            level_assumed=assumed, supports=tuple(supports)))
    return result
