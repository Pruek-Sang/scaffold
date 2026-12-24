"""Cut the compiled house model on a drawn section line and close the cut faces.

The plane and the viewing direction are those of the building section, so the
coloured cut and the measured drawing show the same place from the same side.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from shapely import constrained_delaunay_triangles, get_parts
from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

Triangle = tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]
Point2 = tuple[float, float]

_DIRECTIONS: dict[Point2, str] = {
    (0.0, 1.0): "looking_north", (0.0, -1.0): "looking_south", (1.0, 0.0): "looking_east", (-1.0, 0.0): "looking_west"}


@dataclass(frozen=True)
class CutMaterial:
    """One fill colour. Where two solids share a place, the earlier material is shown."""

    key: str
    label: str
    rgb: tuple[float, float, float]
    styles: frozenset[str]


CUT_MATERIALS = (
    CutMaterial("cut_concrete", "คอนกรีต: ฐานราก ตอม่อ เสา คาน พื้น บันได", (0.62, 0.20, 0.17), frozenset({
        "col_plastered", "slab_interior", "slab_carport", "concrete", "stair", "footing", "beam"})),
    CutMaterial("cut_masonry", "ผนังและครีบตกแต่ง", (0.87, 0.55, 0.36), frozenset({
        "wall", "wall_ext", "wall_int", "trim_band", "parapet_cap"})),
    CutMaterial("cut_roof", "วัสดุมุงหลังคา", (0.13, 0.17, 0.24), frozenset({"roof"})),
    CutMaterial("cut_frame", "กรอบ กระจก รางน้ำและเชิงชาย", (0.20, 0.45, 0.62), frozenset({"frame", "glass"})),
    CutMaterial("cut_board", "ฝ้าเพดานและฝ้าชายคา", (0.93, 0.76, 0.30), frozenset({"ceiling", "soffit"})),
    CutMaterial("cut_wood", "ไม้ ลูกนอน และเฟอร์นิเจอร์", (0.55, 0.38, 0.24), frozenset({
        "stair_wood", "door_leaf", "furn_wood", "furn_fabric", "furn_bedding", "furn_ceramic", "furn_counter"})),
)
CUT_PALETTE = {material.key: material.rgb for material in CUT_MATERIALS}
_MATERIAL_BY_STYLE = {style: material.key for material in CUT_MATERIALS for style in material.styles}


@dataclass(frozen=True)
class SectionCut:
    """A vertical cut in model metres, read with its start on the left as in the drawing."""

    section_id: str
    start: Point2
    end: Point2
    grids: tuple[tuple[float, str], ...] = ()
    levels: tuple[float, ...] = ()

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    @property
    def along(self) -> Point2:
        return (self.end[0] - self.start[0]) / self.length, (self.end[1] - self.start[1]) / self.length

    @property
    def view(self) -> Point2:
        """The way the reader looks. It follows from the line, so an earlier wrong title cannot turn the model."""
        x, y = self.along
        return 0.0 - y, x + 0.0

    @property
    def direction(self) -> str:
        x, y = self.view
        return _DIRECTIONS.get((round(x, 6) + 0.0, round(y, 6) + 0.0), "")

    def world(self, station: float, z: float) -> np.ndarray:
        x, y = self.along
        return np.array([self.start[0] + station * x, self.start[1] + station * y, z], dtype=np.float64)

    @property
    def place(self) -> str:
        """The constant coordinate of the cut, as set out on the floor plan."""
        axis, value = ("X", self.start[0]) if abs(self.along[0]) < abs(self.along[1]) else ("Y", self.start[1])
        return f"{axis} {value:.3f} m"


def section_cuts(
    rows: Iterable[Mapping[str, Any]], grids: Iterable[Mapping[str, Any]] = (), levels: Iterable[float] = (),
) -> list[SectionCut]:
    """Read frozen section lines in drawing order, with the grid lines that each one crosses."""
    grid_rows = list(grids)
    marks = tuple(sorted({0.0, *(round(float(level), 4) for level in levels)}))
    cuts = []
    for row in sorted(rows, key=lambda item: str(item.get("section_id") or "")):
        identity = str(row.get("section_id") or "").strip()
        start = (float(row["start_x_m"]), float(row["start_y_m"]))
        end = (float(row["end_x_m"]), float(row["end_y_m"]))
        if not identity or not all(math.isfinite(value) for value in (*start, *end)) or math.dist(start, end) < 0.01:
            raise ValueError(f"Section {identity or '?'} has no usable cut line")
        cut = SectionCut(identity, start, end)
        along = cut.along
        crossed = []
        for grid in grid_rows:
            index = 0 if grid.get("axis_direction") == "X" else 1
            if abs(along[index]) < 1e-9:
                continue
            station = (float(grid["position_m"]) - start[index]) / along[index]
            if -1e-6 <= station <= cut.length + 1e-6 and str(grid.get("axis_label") or "").strip():
                crossed.append((round(station, 4), str(grid["axis_label"])))
        cuts.append(SectionCut(identity, start, end, tuple(sorted(crossed)), marks))
    return cuts


def _closed_faces(segments: Sequence[tuple[Point2, Point2]]) -> list[Polygon]:
    """Turn the outline left on the plane by one closed solid into its cut faces."""
    lines = [LineString(segment) for segment in segments if segment[0] != segment[1]]
    faces = []
    for face in polygonize(unary_union(lines)) if lines else ():
        point = face.representative_point()
        crossings = sum(
            (a[1] > point.y) != (b[1] > point.y)
            and point.x < (b[0] - a[0]) * (point.y - a[1]) / (b[1] - a[1]) + a[0]
            for a, b in segments
        )
        if crossings % 2:
            faces.append(face)
    return faces


def cut_faces(triangles: Iterable[Triangle], cut: SectionCut) -> tuple[list[Triangle], dict[int, tuple[str, BaseGeometry]]]:
    """Return the part beyond the plane, and each solid's cut face as (style, area) in station and level."""
    origin, view = np.array([*cut.start, 0.0]), np.array([*cut.view, 0.0])
    along = np.array([*cut.along, 0.0])
    kept: list[Triangle] = []
    outlines: dict[int, tuple[str, list[tuple[Point2, Point2]]]] = {}

    for a, b, c, style, alpha, identity in triangles:
        points = (a, b, c)
        depth = [round(float((point - origin) @ view), 9) for point in points]
        inside = [value >= 0 for value in depth]
        if all(inside):
            kept.append((a, b, c, style, alpha, identity))
            continue
        if not any(inside):
            continue
        ring: list[np.ndarray] = []
        crossing: list[Point2] = []
        for index in range(3):
            other = (index + 1) % 3
            if inside[index]:
                ring.append(points[index])
            if inside[index] == inside[other]:
                continue
            # Neighbouring triangles must meet at exactly the same point.
            first, second = sorted((index, other), key=lambda item: tuple(points[item]))
            share = depth[first] / (depth[first] - depth[second])
            point = points[first] + share * (points[second] - points[first])
            ring.append(point)
            crossing.append((round(float((point - origin) @ along), 6), round(float(point[2]), 6)))
        kept.extend((ring[0], ring[index], ring[index + 1], style, alpha, identity) for index in range(1, len(ring) - 1))
        outlines.setdefault(identity, (style, []))[1].append((crossing[0], crossing[1]))
    faces = {}
    for identity, (style, segments) in outlines.items():
        area = unary_union(_closed_faces(segments))
        if area.area > 1e-8:
            faces[identity] = (style, area)
    return kept, faces


def fill_cut(faces: Iterable[tuple[str, BaseGeometry]], cut: SectionCut, first_id: int) -> tuple[list[Triangle], list[str]]:
    """Build flat coloured faces on the plane, one object for each material."""
    areas: dict[str, list[BaseGeometry]] = {}
    for style, area in faces:
        areas.setdefault(_MATERIAL_BY_STYLE.get(style, "cut_masonry"), []).append(area)
    taken: BaseGeometry = Polygon()
    triangles: list[Triangle] = []
    shown = []
    for index, material in enumerate(row for row in CUT_MATERIALS if row.key in areas):
        visible = unary_union(areas[material.key]).difference(taken)
        taken = unary_union([taken, visible])
        parts = [part for part in get_parts(visible) if isinstance(part, Polygon) and part.area > 1e-8]
        if parts:
            shown.append(material.key)
        for part in parts:
            for face in get_parts(constrained_delaunay_triangles(part)):
                a, b, c = (cut.world(station, z) for station, z in list(face.exterior.coords)[:3])
                triangles.append((a, b, c, material.key, 1.0, first_id + index))
    return triangles, shown
