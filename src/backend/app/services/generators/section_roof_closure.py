"""Closure walls under a gable, and the roof slope, as a building section cuts them."""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

from shapely import get_parts
from shapely.geometry import LineString

Point = tuple[float, float]
Span = tuple[Point, Point]

# A shorter slope leaves no room for its value beside the roof line.
MIN_SLOPE_LABEL_MM = 2400.0
_SLOPE_TOLERANCE_DEG = 0.05


def gable_closure_cuts(
    plane: Mapping[str, Any], solved: Mapping[str, Any], start: Point, end: Point,
) -> list[tuple[str, list[Point]]]:
    """Cut the closure walls of the 3D model, as (wall id, contour in station and elevation mm).

    The walls come from the same builder as the 3D model and the IFC, so the
    section cannot close a gable that the model leaves open, or the reverse.
    """
    from app.services.bim_lapin.scene_compiler import build_gable_closure_walls

    identity = str(plane.get("id") or plane.get("label") or "roof")
    source = {
        "id": identity, "floor_id": plane.get("floor_id"), "plane_label": plane.get("label"),
        "properties": {**plane["properties"], "solved_geometry": solved},
    }
    faces = [{"plane_id": identity, "normal": face["normal"],
              "vertices_wcs_m": [[float(value) / 1000 for value in point] for point in face["vertices_mm"]]}
             for face in solved["faces"]]
    walls = build_gable_closure_walls([source], faces, {}, {"id": "", "floor_number": 0})
    cut = LineString((start, end))
    contours = []
    for wall in walls:
        axis = LineString([(x * 1000, y * 1000) for x, y in (wall["start_m"], wall["end_m"])])
        solid = axis.buffer(float(wall["thickness_m"]) * 500, cap_style="flat")
        bottom = float(wall["z_bottom_m"]) * 1000
        # The first two profile points are the base. The rest run back along the roof.
        base_end = float(wall["length_m"]) * 1000
        head = sorted({(float(s) * 1000, float(z) * 1000) for s, z in wall["profile_sz_m"][2:]})
        head = [*([(0.0, 0.0)] if head[0][0] > 1 else []), *head, *([(base_end, 0.0)] if head[-1][0] < base_end - 1 else [])]

        def height(along: float, head: list[Point] = head) -> float:
            for (s0, z0), (s1, z1) in zip(head, head[1:], strict=False):
                if s0 <= along <= s1:
                    return z0 + (z1 - z0) * (along - s0) / (s1 - s0)
            return head[0][1] if along < head[0][0] else head[-1][1]

        for part in get_parts(cut.intersection(solid)):
            if not isinstance(part, LineString) or part.length <= 1e-6:
                continue
            left, right = sorted(cut.project(point) for point in part.boundary.geoms)
            top = [(station, height(axis.project(cut.interpolate(station)))) for station in (left, right)]
            if max(z for _, z in top) > 10.0:
                contours.append((str(wall["id"]), [
                    (left, bottom), (right, bottom), *((station, bottom + z) for station, z in reversed(top))]))
    return contours


def roof_slope_marks(cuts: Iterable[Span], slope_deg: float) -> list[tuple[float, float, str]]:
    """Place the slope at the middle of each cut that runs straight down its face."""
    marks = []
    for (s0, z0), (s1, z1) in cuts:
        run = abs(s1 - s0)
        if run < MIN_SLOPE_LABEL_MM or slope_deg <= 0:
            continue
        # A cut across the fall shows a flatter line, which is not the roof slope.
        if abs(math.degrees(math.atan2(abs(z1 - z0), run)) - slope_deg) <= _SLOPE_TOLERANCE_DEG:
            marks.append(((s0 + s1) / 2, (z0 + z1) / 2, f"SLOPE {slope_deg:g}\N{DEGREE SIGN}"))
    return marks


def landing_level_marks(source: Mapping[str, Any], start: Point, end: Point) -> list[tuple[float, float, str]]:
    """Give the level of each intermediate landing at the middle of its cut."""
    from shapely.geometry import Polygon

    cut = LineString((start, end))
    marks = []
    for landing in source["landings"]:
        if landing.get("role") != "intermediate":
            continue
        surface = Polygon([(float(x), float(y)) for x, y, _ in landing["vertices_mm"]])
        for part in get_parts(cut.intersection(surface)):
            if isinstance(part, LineString) and part.length > 1e-6:
                level = float(landing["level_mm"])
                marks.append((cut.project(part.interpolate(0.5, normalized=True)), level, f"{level / 1000:+.2f}"))
    return marks
