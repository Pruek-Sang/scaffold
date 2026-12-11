"""Versioned roof-covering notation shared by CAD and vector PDF adapters.

Spacing is graphic paper notation, never manufactured module size or takeoff.
The caller supplies frozen face boundaries; this module has no source/DB access.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.services.calculators.roof_geometry import validate_roof_edge_trim
from ezdxf.entities import Hatch
from ezdxf.math import Matrix44, Vec2, Vec3, convex_hull_2d
from ezdxf.render.hatching import hatch_entity
from shapely import get_parts, normalize, union_all
from shapely.geometry import LineString, MultiPoint, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import split, unary_union

if TYPE_CHECKING:
    from app.services.generators.base import GeneratorInput


@dataclass(frozen=True)
class ParapetSolid:
    part: str
    footprint_mm: Polygon
    bottom_mm: float
    top_mm: float


def frozen_parapet_solids(source: GeneratorInput) -> list[ParapetSolid]:
    """Read wall and coping solids from the same scene as BIM-MODEL."""
    from app.services.bim_lapin.scene_compiler import (
        compile_bim_3d_scene,
        parapet_plan_spans_m,
    )

    spec = source.spec_json
    geometry = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    roofs = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    if not any(parapet_plan_spans_m(spec, row) for row in roofs):
        return []
    civil = source.calc_results.get("civil")
    scene = compile_bim_3d_scene(
        input_snapshot=spec, civil_calc=civil if isinstance(civil, dict) else None,
        design_run_id=str(source.design_run_id),
        spec_id=str(geometry.get("spec_id") or spec.get("spec_id") or source.design_run_id),
        project_name=source.project_name, project_code=source.project_code,
    )
    result = []
    for wall in scene["parapet_walls"]:
        sx, sy = wall["start_m"]
        ex, ey = wall["end_m"]
        length = math.hypot(ex - sx, ey - sy)
        ux, uy = (ex - sx) / length, (ey - sy) / length
        cx, cy = (sx + ex) / 2, (sy + ey) / 2
        z0 = wall["z_bottom_m"]
        z1 = z0 + wall["height_m"]
        coping_base = z1 + 0.002
        for part, length, width, bottom, top in (
            ("wall", wall["length_m"] + wall["thickness_m"], wall["thickness_m"], z0, z1),
            ("coping", wall["coping_length_m"], wall["coping_width_m"],
             coping_base, coping_base + wall["coping_height_m"]),
        ):
            half_length, half_width = length / 2, width / 2
            footprint = Polygon([
                (1000 * (cx + a * ux * half_length - b * uy * half_width),
                 1000 * (cy + a * uy * half_length + b * ux * half_width))
                for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))
            ])
            result.append(ParapetSolid(part, footprint, bottom * 1000, top * 1000))
    return result


def project_parapet_elevation(
    solids: Sequence[ParapetSolid], project: Callable[[Sequence[float]], float],
) -> list[tuple[str, Polygon]]:
    """Merge overlapping screen faces, preserving the separate coping band."""
    layers: dict[str, list[Polygon]] = {"wall": [], "coping": []}
    for solid in solids:
        stations = [project(point) for point in solid.footprint_mm.exterior.coords]
        if max(stations) - min(stations) > 1e-6:
            layers[solid.part].append(box(min(stations), solid.bottom_mm, max(stations), solid.top_mm))
    return [
        (part, patch)
        for part, polygons in layers.items()
        for patch in get_parts(union_all(polygons))
        if isinstance(patch, Polygon) and not patch.is_empty
    ]


def cut_parapet_section(
    solids: Sequence[ParapetSolid], cut: LineString,
) -> list[tuple[str, Polygon]]:
    """Cut the parapet at the same axis, allowing the drawn footprint ends to reach the exterior face."""
    origin_x, origin_y = cut.coords[0]
    end_x, end_y = cut.coords[-1]
    ux, uy = (end_x - origin_x) / cut.length, (end_y - origin_y) / cut.length
    # Section axes are frozen at the house outline. A coping centred outside
    # that outline can be wider than the wall and touch the original cut first.
    # Continue only across modeled parapet thickness at the two section ends.
    reach = 250.0
    exterior_cut = LineString([
        (origin_x - ux * reach, origin_y - uy * reach),
        (end_x + ux * reach, end_y + uy * reach),
    ])
    result = []
    for solid in solids:
        intersection = exterior_cut.intersection(solid.footprint_mm)
        for span in get_parts(intersection):
            if isinstance(span, LineString) and span.length > 1e-6:
                stations = [(x - origin_x) * ux + (y - origin_y) * uy for x, y in span.coords]
                result.append((solid.part, box(min(stations), solid.bottom_mm, max(stations), solid.top_mm)))
    return result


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
    visible_region: BaseGeometry | None = None,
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
    if visible_region is None:
        hatch.paths.add_polyline_path(points, is_closed=True)
    else:
        if visible_region.is_empty:
            return None
        if visible_region.difference(Polygon(points)).area > 1e-3:
            raise ValueError("Roof material visibility extends outside its source face")
        for part in sorted(get_parts(normalize(visible_region)),key=lambda p: p.wkb):
            if not isinstance(part, Polygon) or not part.is_valid:
                raise ValueError("Roof material visibility requires polygon regions")
            hatch.paths.add_polyline_path(list(part.exterior.coords)[:-1], is_closed=True, flags=1)
            for hole in part.interiors:
                hatch.paths.add_polyline_path(list(hole.coords)[:-1], is_closed=True, flags=0)
    hatch.set_pattern_fill(recipe.code, definition=definitions, pattern_type=2, style=0)
    hatch.dxf.color = 256
    return hatch


def roof_plan_material_visibility(
    roofs: Mapping[str, Mapping[str, Any]],
) -> dict[tuple[str, str], BaseGeometry]:
    """Cut source faces by actual elevation order in an orthographic top view."""
    faces = []
    for owner, solved in sorted(roofs.items()):
        for face in solved["faces"]:
            region = Polygon([p[:2] for p in face["vertices_mm"]])
            nx,ny,nz = face["normal"]
            if not region.is_valid or region.area <= 0 or abs(nz) < 1e-9:
                raise ValueError("Roof plan visibility requires finite nonvertical source faces")
            x,y,z = face["vertices_mm"][0]
            a,b = -nx/nz,-ny/nz
            coefficients = a,b,z-a*x-b*y
            if not all(math.isfinite(v) for v in coefficients):
                raise ValueError("Roof plan visibility requires finite source plane coefficients")
            faces.append(((owner,str(face["id"])),region,coefficients))
    result = {}
    for key,region,plane in faces:
        covers = []
        for other_key,other,above in faces:
            if key == other_key:
                continue
            overlap = region.intersection(other)
            if overlap.area <= 1e-3:
                continue
            a,b,c = (u-v for u,v in zip(above,plane,strict=True))
            norm = math.hypot(a,b)
            if norm < 1e-12:
                if abs(c) < 1e-6:
                    raise ValueError(f"Roof plan visibility: coplanar overlapping faces {key} and {other_key}")
                if c > 0:
                    covers.append(overlap)
                continue
            x0,y0,x1,y1 = overlap.bounds
            center_x,center_y = (x0+x1)/2,(y0+y1)/2
            distance = (a*center_x+b*center_y+c)/norm
            center_x -= distance*a/norm
            center_y -= distance*b/norm
            reach = math.hypot(x1-x0,y1-y0)+abs(distance)+1.
            line = LineString([(center_x-b/norm*reach,center_y+a/norm*reach),
                               (center_x+b/norm*reach,center_y-a/norm*reach)])
            for part in get_parts(overlap):
                if not isinstance(part,Polygon):
                    continue
                for piece in get_parts(split(part,line)):
                    point = piece.representative_point()
                    if a*point.x+b*point.y+c > 0:
                        covers.append(piece)
        result[key] = normalize(region.difference(union_all(covers))) if covers else region
    return result


def fit_declared_roof_slope_arrow(
    vertices: list[tuple[float, float]], fall: Sequence[float], length: float, head_depth: float,
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Keep all three annotation strokes within the declared roof face."""
    face = Polygon(vertices)
    if not face.is_valid or face.area <= 0.:
        raise ValueError("Slope arrow requires a valid roof face")
    origin = face.representative_point()
    dx,dy = fall
    anchor = origin.x,origin.y
    for step in range(8):
        factor = .5**step
        x,y = origin.x+dx*length*factor,origin.y+dy*length*factor
        tip = x,y
        strokes = [(anchor,tip), *[(tip,(x+(-dx+dy*sign/2)*head_depth*factor,
                                        y+(-dy-dx*sign/2)*head_depth*factor)) for sign in (-1,1)]]
        if all(face.covers(LineString(stroke)) for stroke in strokes):
            return strokes
    raise ValueError("No space inside declared roof face for a slope arrow")


def irregular_roof_outline(
    solved: Mapping[str, Any], project: Callable[[Sequence[float]], tuple[float, float]],
) -> list[tuple[tuple[float, float], tuple[float, float]]] | None:
    """Union complete face projections, not a bounding hull through a recess."""
    plan = Polygon([point[:2] for point in solved["boundary_mm"]])
    if plan.equals(plan.convex_hull):
        return None  # Preserve the frozen convex profile's original edge grammar.
    if not plan.is_valid or plan.area <= 0.:
        raise ValueError("Irregular roof has an invalid plan boundary")
    faces: list[BaseGeometry] = []
    for face in solved["faces"]:
        points = [project(point) for point in face["vertices_mm"]]
        polygon = Polygon(points)
        if polygon.area <= 1e-7:
            faces.append(MultiPoint(points).convex_hull)
        elif polygon.is_valid:
            faces.append(polygon)
        else:
            raise ValueError(f"Invalid roof elevation face {face['id']}")

    def rings(region: BaseGeometry) -> Iterator[Any]:
        if isinstance(region, Polygon):
            yield region.exterior
            yield from region.interiors
        elif isinstance(region, LineString):
            yield region
        elif hasattr(region, "geoms"):
            for part in region.geoms:
                yield from rings(part)

    return [(a,b) for ring in rings(unary_union(faces))
            for a,b in zip(ring.coords, list(ring.coords)[1:]) if math.dist(a,b) > 1e-7]


def roof_elevation_projection(solved: Mapping[str, Any], direction: str,
                              project: Callable[[Sequence[float]], float]) -> tuple[
                                  list[tuple[tuple[float, float], tuple[float, float]]], list[dict[str, Any]]]:
    """Orthographic roof silhouette and observer-facing surfaces.

    `project` maps frozen XY to one facade's horizontal coordinate. Vertical
    levels are unchanged. This does not synthesize fascia or structural depth.
    """
    eyes = {"SOUTH": (0, -1), "NORTH": (0, 1), "WEST": (-1, 0), "EAST": (1, 0)}
    eye = eyes[direction]
    edges = irregular_roof_outline(solved, lambda vertex: (float(project(vertex[:2])), float(vertex[2])))
    if edges is None:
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
