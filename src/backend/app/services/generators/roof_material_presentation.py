"""Versioned roof-covering notation shared by CAD and vector PDF adapters.

Spacing is graphic paper notation, never manufactured module size or takeoff.
The caller supplies frozen face boundaries; this module has no source/DB access.
"""
from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Callable

from ezdxf.entities import Hatch
from ezdxf.math import Matrix44, Vec2, Vec3, convex_hull_2d
from ezdxf.render.hatching import hatch_entity
from app.services.calculators.roof_geometry import validate_roof_edge_trim


RECIPE_VERSION = "scaffold.roof_covering_notation/1"


@dataclass(frozen=True)
class RoofCoveringRecipe:
    code: str
    label: str
    spacing_paper_mm: float


METAL_SEAMS = RoofCoveringRecipe("SCAFFOLD_METAL_SEAMS", "METAL SEAMS", 3.0)
TILE_COURSES = RoofCoveringRecipe("SCAFFOLD_TILE_COURSES", "STAGGERED TILE COURSES", 2.0)
_MATERIAL_RECIPES = {
    "metal_sheet": METAL_SEAMS,
    "metal_sheet_solar_ready": METAL_SEAMS,
    "standing_seam_metal_sheet": METAL_SEAMS,
    "concrete_tile": TILE_COURSES,
    "clay_tile": TILE_COURSES,
}


def roof_covering_recipe(material: str) -> RoofCoveringRecipe | None:
    return _MATERIAL_RECIPES.get(str(material).strip().casefold())


def roof_covering_note(material: str) -> str:
    recipe = roof_covering_recipe(material)
    if recipe is None:
        return "COVERING NOTATION UNAVAILABLE: VERIFY MATERIAL PROFILE"
    return f"{recipe.label}: GRAPHIC ONLY; NOT MODULE DIMENSIONS"


def make_roof_covering_hatch(
    polygon: Sequence[Sequence[float]], material: str, fall_direction: Sequence[float],
    *, model_per_paper_mm: float, course_direction: Sequence[float] | None = None,
) -> Hatch | None:
    recipe = roof_covering_recipe(material)
    if recipe is None:
        return None
    points = [Vec2(float(point[0]), float(point[1])) for point in polygon]
    if len(points) < 3 or not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("Roof covering notation requires a finite face boundary")
    fall = Vec2(fall_direction)
    if not math.isfinite(fall.magnitude) or fall.magnitude <= 0:
        raise ValueError("Roof covering notation requires a finite fall direction")
    if not math.isfinite(model_per_paper_mm) or model_per_paper_mm <= 0:
        raise ValueError("Roof covering notation requires a positive paper scale")
    fall = fall.normalize()
    course = Vec2(course_direction).normalize() if course_direction is not None else Vec2(-fall.y, fall.x)
    if abs(course.det(fall)) < 1e-9:
        raise ValueError("Roof covering course and fall directions must be independent")
    origin = points[0]
    spacing = recipe.spacing_paper_mm * model_per_paper_mm
    angle = math.degrees(math.atan2(fall.y, fall.x))
    definitions: list[tuple[float, Vec2, Vec2, list[float]]]
    if recipe == METAL_SEAMS:
        definitions = [(angle, origin, course * spacing, [])]
    else:
        definitions = [
            (math.degrees(math.atan2(course.y, course.x)), origin, fall * spacing, []),
            (angle, origin, course * (2 * spacing), [spacing, -spacing]),
            (angle, origin + course * spacing + fall * spacing,
             course * (2 * spacing), [spacing, -spacing]),
        ]
    hatch = Hatch.new(dxfattribs={"layer": "A-ROOF-HATCH"})
    hatch.paths.add_polyline_path(points, is_closed=True)
    hatch.set_pattern_fill(recipe.code, definition=definitions, pattern_type=2, style=0)
    hatch.dxf.color = 256
    return hatch


def roof_elevation_projection(solved: Mapping[str, Any], direction: str,
                              project: Callable[[Sequence[float]], float]) -> tuple[
                                  list[tuple[tuple[float, float], tuple[float, float]]], list[dict[str, Any]]]:
    """Orthographic convex basic roof: silhouette and observer-facing surfaces.

    `project` maps frozen XY to one facade's horizontal coordinate. Vertical
    levels are unchanged. This does not synthesize fascia or structural depth.
    """
    eyes = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}
    eye = eyes[direction]
    points = sorted({(float(project(vertex[:2])), float(vertex[2]))
                     for face in solved["faces"] for vertex in face["vertices_mm"]})
    hull = [(point.x, point.y) for point in convex_hull_2d(points)] if len(points) >= 3 else points
    edges = list(zip(hull, hull[1:] + hull[:1])) if len(hull) >= 3 else list(zip(hull, hull[1:]))
    surfaces = []
    for face in solved["faces"]:
        nx, ny, nz = face["normal"]
        if nx * eye[0] + ny * eye[1] <= 1e-9:
            continue
        polygon = [(float(project(vertex[:2])), float(vertex[2])) for vertex in face["vertices_mm"]]
        area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(polygon, polygon[1:]+polygon[:1])) / 2
        if abs(area) <= 1e-6:
            continue
        horizontal = math.hypot(nx, ny)
        fall_xy = (nx / horizontal, ny / horizontal)
        def delta(xy: Sequence[float]) -> float:
            return project(xy) - project((0, 0))
        fall = (delta(fall_xy), -horizontal / nz)
        course = (delta((-fall_xy[1], fall_xy[0])), 0.0)
        if math.hypot(*course) <= 1e-9:
            raise ValueError("Visible roof face has no projected course direction")
        surfaces.append({"face_id": face["id"], "polygon": polygon, "fall": fall, "course": course})
        edges.extend(zip(polygon, polygon[1:] + polygon[:1]))
    unique = {(a, b) if a <= b else (b, a) for a, b in edges if math.dist(a, b) > 1e-7}
    return sorted(unique), surfaces


def fit_roof_covering_hatch_to_paper(hatch: Hatch, model_per_paper_mm: float) -> None:
    """Resize notation only, retaining transformed boundary and local origin."""
    recipe = next((recipe for recipe in (METAL_SEAMS, TILE_COURSES)
                   if recipe.code == hatch.dxf.pattern_name), None)
    if recipe is None:
        return
    if not math.isfinite(model_per_paper_mm) or model_per_paper_mm <= 0:
        raise ValueError("Roof covering notation requires a positive paper scale")
    if hatch.pattern is None or not hatch.pattern.lines:
        raise ValueError("Roof covering hatch has no editable pattern definition")
    baseline = hatch.pattern.lines[0]
    current_spacing = baseline.offset.magnitude
    if not math.isfinite(current_spacing) or current_spacing <= 0:
        raise ValueError("Roof covering hatch has invalid spacing")
    factor = recipe.spacing_paper_mm * model_per_paper_mm / current_spacing
    origin = baseline.base_point
    definitions = [
        (line.angle, origin + (line.base_point - origin) * factor,
         line.offset * factor, [value * factor for value in line.dash_length_items])
        for line in hatch.pattern.lines
    ]
    hatch.set_pattern_definition(definitions)


def roof_edge_trim_projection(trim: dict[str, Any], solved: dict[str, Any], direction: str,
                              project: Callable[[Sequence[float]], float]) -> list[dict[str, Any]]:
    """Project validated physical fascia faces, without selecting dimensions."""
    validate_roof_edge_trim(trim, solved)
    eye = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}[direction]
    return [{"edge_id": face["id"],
             "polygon": [(float(project(vertex[:2])), float(vertex[2])) for vertex in face["vertices_mm"]]}
            for face in trim["faces"]
            if sum(face["outward_normal_xy"][i]*eye[i] for i in range(2)) > 1e-9]


def transform_roof_covering_hatch(hatch: Hatch, matrix: Matrix44) -> None:
    """Move a covering's physical boundary and pattern through one rigid XY frame."""
    if hatch.pattern is None or not hatch.pattern.lines:
        raise ValueError("Roof covering hatch has no editable pattern definition")
    x_axis = matrix.transform_direction(Vec3(1, 0, 0))
    y_axis = matrix.transform_direction(Vec3(0, 1, 0))
    if (abs(x_axis.magnitude-1) > 1e-9 or abs(y_axis.magnitude-1) > 1e-9
            or abs(x_axis.dot(y_axis)) > 1e-9
            or abs(x_axis.z) > 1e-9 or abs(y_axis.z) > 1e-9
            or x_axis.cross(y_axis).z < 0):
        raise ValueError("Roof covering projection requires a rigid XY translation/rotation")
    definitions = []
    for line in hatch.pattern.lines:
        angle = math.radians(line.angle)
        direction = matrix.transform_direction(Vec3(math.cos(angle), math.sin(angle), 0))
        origin = matrix.transform(Vec3(line.base_point.x, line.base_point.y, 0))
        offset = matrix.transform_direction(Vec3(line.offset.x, line.offset.y, 0))
        definitions.append((math.degrees(math.atan2(direction.y, direction.x)),
                            Vec2(origin), Vec2(offset), list(line.dash_length_items)))
    # ezdxf transforms HATCH boundaries but does not translate pattern origins.
    # Restore the independently transformed definition after its boundary operation.
    hatch.transform(matrix)
    hatch.set_pattern_definition(definitions)


def roof_covering_segments(hatch: Hatch) -> Iterator[tuple[Vec3, Vec3]]:
    # ezdxf defaults to random hatch-origin jitter; the product must be deterministic.
    return hatch_entity(hatch, jiggle_origin=False)
