"""Project frozen stair surfaces after shared source validation."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from app.services.stair_surface_source import (
    Point, TOL,
    StairSurfaceError as StairSurfaceError,
    validate_stair_surfaces as validate_stair_surfaces,
    _edge_at as _edge_at,
    _near as _near,
    _number as _number,
    _on_boundary as _on_boundary,
    _points as _points,
    _require as _require,
    _same_points as _same_points,
)


def reflow_direction_label_in_crop(entity: Any, source_entities: Any,
                                   crop: tuple[float, float, float, float], scale: int, *,
                                   crop_polygon: Any = None, in_place: bool = False,
                                   obstacle_bounds: Sequence[tuple[float, float, float, float]] = ()) -> Any:
    """Keep source UP/DN text complete in the visible part of its actual landing."""
    from ezdxf import bbox
    from ezdxf.math import Matrix44
    from shapely.affinity import translate
    from shapely.geometry import MultiPoint, Point as PlanPoint, Polygon, box
    from shapely.ops import nearest_points

    def tags(row: Any) -> set[str]:
        return {str(tag.value) for tag in row.get_xdata("SCAFFOLD") if tag.code == 1000} if row.has_xdata("SCAFFOLD") else set()

    values = tags(entity)
    if entity.dxftype() != "TEXT" or "stair_role=direction_label" not in values:
        return entity
    ink = bbox.extents([entity], fast=False)
    if not ink.has_data:
        raise ValueError("STAIR_CONTEXT_LABEL_NO_BOUNDS: direction text")
    margin = .5*scale
    ownership = {value for value in values if value.startswith(("stair_id=", "surface_id="))}
    edges = [row for row in source_entities if row.dxftype() == "LINE"
             and "stair_role=surface_edge" in tags(row) and ownership <= tags(row)]
    if not ownership or not edges:
        raise ValueError("STAIR_CONTEXT_LABEL_SOURCE_MISSING: actual landing edges")
    landing = MultiPoint([(point.x, point.y) for edge in edges for point in (edge.dxf.start, edge.dxf.end)]).convex_hull
    viewport = Polygon(crop_polygon) if crop_polygon is not None else box(*crop)
    visible = landing.intersection(viewport).buffer(-margin, join_style=2)
    glyph = box(ink.extmin.x, ink.extmin.y, ink.extmax.x, ink.extmax.y)
    # Strictly beyond1mm paper clearance, without buffering/moving actual
    # symbols or changing the source0.1mm coordinate resolution.
    clearance = scale + .0001
    if any(not all(math.isfinite(value) for value in row) or row[2] < row[0] or row[3] < row[1]
           for row in obstacle_bounds):
        raise ValueError("STAIR_CONTEXT_LABEL_INVALID_INK: nonfinite or inverted bounds")
    blocked = any(not (glyph.bounds[2] < row[0]-clearance or glyph.bounds[0] > row[2]+clearance
        or glyph.bounds[3] < row[1]-clearance or glyph.bounds[1] > row[3]+clearance)
        for row in obstacle_bounds)
    if visible.covers(glyph) and not blocked:
        return entity
    # A translation is feasible iff all four glyph corners stay in this convex
    # visible landing. Intersect translated polygons; do not use a rotated AABB.
    feasible = None
    for x, y in list(glyph.exterior.coords)[:4]:
        candidate = translate(visible, xoff=-x, yoff=-y)
        feasible = candidate if feasible is None else feasible.intersection(candidate)
    if feasible is not None and obstacle_bounds:
        gx0, gy0, gx1, gy1 = glyph.bounds
        for x0, y0, x1, y1 in obstacle_bounds:
            # Configuration space: forbid every translation whose full glyph
            # rectangle enters fixed device/text ink plus the paper clearance.
            feasible = feasible.difference(box(x0-gx1-clearance, y0-gy1-clearance,
                x1-gx0+clearance, y1-gy0+clearance))
    if feasible is None or feasible.is_empty:
        raise ValueError("STAIR_CONTEXT_LABEL_NO_CAPACITY: visible landing cannot contain unchanged direction text")
    _original, nearest = nearest_points(PlanPoint(0., 0.), feasible)
    dx, dy = nearest.x, nearest.y
    projected = entity if in_place else entity.copy()
    if not in_place:
        projected.dxf.handle = entity.dxf.handle
    projected.transform(Matrix44.translate(dx, dy, 0.))
    if "annotation_recipe=landing_crop_clamp/1" not in values:
        projected.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"),
            (1000, "annotation_recipe=landing_crop_clamp/1")])
    if obstacle_bounds and "annotation_recipe=landing_ink_avoidance/1" not in values:
        projected.set_xdata("SCAFFOLD", [*projected.get_xdata("SCAFFOLD"),
            (1000, "annotation_recipe=landing_ink_avoidance/1")])
    return projected


def fit_stair_arrowheads_to_paper(entities: Sequence[Any], scale: float) -> None:
    """Refit existing schematic heads, never the frozen stair or travel path."""
    def tags(row: Any) -> set[str]:
        return {str(t.value) for t in row.get_xdata("SCAFFOLD") if t.code == 1000} if row.has_xdata("SCAFFOLD") else set()

    for arrow in entities:
        values = tags(arrow)
        if "stair_role=travel_arrow" not in values or arrow.dxftype() != "LWPOLYLINE":
            continue
        ownership = {v for v in values if v.startswith(("stair_id=", "floor_number=", "cad_sheet_id="))}
        heads = [e for e in entities if "stair_role=arrowhead" in tags(e) and ownership <= tags(e)]
        path = list(arrow.get_points("xy"))
        if not heads:
            continue
        if len(path) < 2 or any(e.dxftype() != "LINE" for e in heads):
            raise ValueError("STAIR_ARROWHEAD_INVALID_SOURCE: editable path/strokes required")
        a, tip = path[-2:]
        dx, dy = tip[0] - a[0], tip[1] - a[1]
        distance = math.hypot(dx, dy)
        if not math.isfinite(scale) or scale <= 0 or distance <= TOL:
            raise ValueError("STAIR_ARROWHEAD_INVALID_SOURCE: positive scale and terminal segment required")
        ux, uy = dx / distance, dy / distance
        size = min(2.0 * scale, distance / 3)
        for head in heads:
            vx, vy = head.dxf.end.x - tip[0], head.dxf.end.y - tip[1]
            side = ux * vy - uy * vx
            if abs(side) <= TOL:
                raise ValueError("STAIR_ARROWHEAD_INVALID_SOURCE: side of travel direction required")
            sign = 1 if side < 0 else -1
            head.dxf.start = tip
            head.dxf.end = (tip[0] - size * ux + sign * size * .45 * uy,
                            tip[1] - size * uy - sign * size * .45 * ux)


def section_stair_edges(
    source: Mapping[str, Any], start: tuple[float, float], end: tuple[float, float],
) -> list[tuple[tuple[float, float], tuple[float, float], list[str]]]:
    """Intersect frozen rectangular faces with a finite vertical section plane.

    Output coordinates are section station and absolute source elevation. No
    underside, material thickness or rail assembly is inferred from surface ink.
    """
    length = math.dist(start, end)
    _require(all(math.isfinite(v) for p in (start, end) for v in p) and length > TOL,
             "section", "invalid finite cut")
    ux, uy = ((end[i]-start[i])/length for i in range(2))
    groups: dict[tuple[int, float], list[tuple[float, float, str]]] = {}

    def add(a: Point, b: Point, identity: str) -> None:
        p, q = [((r[0]-start[0])*ux+(r[1]-start[1])*uy, r[2]) for r in (a, b)]
        if abs(q[0]-p[0]) <= TOL:
            if not -TOL <= p[0] <= length+TOL:
                return
        else:
            t0, t1 = sorted(((0-p[0])/(q[0]-p[0]), (length-p[0])/(q[0]-p[0])))
            low, high = max(0., t0), min(1., t1)
            if low > high:
                return
            p, q = [(p[0]+t*(q[0]-p[0]), p[1]+t*(q[1]-p[1])) for t in (low, high)]
        if math.dist(p, q) <= TOL:
            return
        axis = 0 if abs(p[0]-q[0]) > TOL else 1
        fixed = round(p[1-axis], 6)
        groups.setdefault((axis, fixed), []).append((min(p[axis], q[axis]), max(p[axis], q[axis]), identity))

    surfaces = [*(row for flight in source["flights"] for kind in ("risers", "treads") for row in flight[kind]),
                *source["landings"]]
    for surface in surfaces:
        vertices = surface["vertices_mm"]
        distances = [ux*(p[1]-start[1])-uy*(p[0]-start[0]) for p in vertices]
        edges = list(zip(vertices, [*vertices[1:], vertices[0]], strict=True))
        if all(abs(d) <= TOL for d in distances):
            for a, b in edges:
                add(a, b, surface["id"])
            continue
        hits: list[Point] = []
        for index, (a, b) in enumerate(edges):
            da, db = distances[index], distances[(index+1) % len(vertices)]
            if abs(da) <= TOL:
                hits.append(a)
            if da*db < 0:
                hits.append((a[0]+da/(da-db)*(b[0]-a[0]), a[1]+da/(da-db)*(b[1]-a[1]),
                             a[2]+da/(da-db)*(b[2]-a[2])))
        unique: list[Point] = []
        for p in hits:
            if not any(math.dist(p, q) <= TOL for q in unique):
                unique.append(p)
        if len(unique) >= 2:
            a, b = max(((a, b) for i, a in enumerate(unique) for b in unique[i+1:]),
                       key=lambda pair: math.dist(*pair))
            add(a, b, surface["id"])
    result = []
    for (axis, fixed), intervals in sorted(groups.items()):
        stops = sorted({round(v, 6) for a, b, _ in intervals for v in (a, b)})
        for a, b in zip(stops, stops[1:]):
            ids = sorted({identity for low, high, identity in intervals if low-TOL <= (a+b)/2 <= high+TOL})
            if ids and b-a > TOL:
                section_start, section_end = ((a, fixed), (b, fixed)) if axis == 0 else ((fixed, a), (fixed, b))
                result.append((section_start, section_end, ids))
    return result


def draw_stair_plan(space: Any, shaft: Mapping[str, Any], *, floor_number: int,
                    bottom_level_mm: float, top_level_mm: float,
                    drawing_scale: int, audit_tag: str) -> list[Any]:
    """Editable, source-owned step/landing edges at 1:1 model millimetres.

    Dashed edges above the lower-floor 1.5m graphic cut do not claim overhead
    clearance. The upper void is a reservation, not an already cut slab.
    """
    if floor_number not in (shaft["bottom_floor_number"], shaft["top_floor_number"]):
        return []
    source = validate_stair_surfaces(shaft, bottom_level_mm=bottom_level_mm, top_level_mm=top_level_mm)
    if source is None:
        return []
    upper = floor_number == shaft["top_floor_number"]
    entities: list[Any] = []
    base = [(1000, "entity_type=stair_plan"), (1000, f"stair_id={shaft['id']}"),
            (1000, f"floor_number={floor_number}"), (1000, f"audit_tag={audit_tag}"),
            (1000, f"geometry_sha256={source['geometry_sha256']}"),
            (1000, "source_status=derived_preliminary")]

    def tag(entity: Any, role: str, ids: list[str]) -> None:
        entity.set_xdata("SCAFFOLD", [*base, (1000, f"stair_role={role}"),
                                      *((1000, f"surface_id={identity}") for identity in ids)])
        entities.append(entity)

    # Split collinear source edges at their endpoints; emit each interval once.
    # This preserves step/source ownership without double-inking shared edges.
    groups: dict[tuple[int, float], list[tuple[float, float, str, str]]] = {}
    surfaces = [*(t for f in source["flights"] for t in f["treads"]), *source["landings"]]
    if upper:
        surfaces.append({"id": "VOID-RESERVATION", "vertices_mm": source["upper_void_vertices_mm"]})
    for row in surfaces:
        vertices = row["vertices_mm"]
        layer = ("A-STAIR-OVERHEAD" if row["id"] == "VOID-RESERVATION" else
                 "A-STAIR" if upper or vertices[0][2] <= bottom_level_mm + 1500 else "A-STAIR-OVERHEAD")
        for a, b in zip(vertices, [*vertices[1:], vertices[0]], strict=True):
            axis = 0 if abs(b[0] - a[0]) > TOL else 1
            fixed = round(a[1 - axis], 6)
            groups.setdefault((axis, fixed), []).append((min(a[axis], b[axis]), max(a[axis], b[axis]), row["id"], layer))
    for flight in source["flights"]:
        for riser in flight["risers"]:
            vertices = riser["vertices_mm"]
            a, b = _edge_at([tuple(p) for p in vertices], max(p[2] for p in vertices))
            axis = 0 if abs(b[0] - a[0]) > TOL else 1
            layer = "A-STAIR" if upper or a[2] <= bottom_level_mm + 1500 else "A-STAIR-OVERHEAD"
            groups.setdefault((axis, round(a[1 - axis], 6)), []).append((min(a[axis], b[axis]), max(a[axis], b[axis]), riser["id"], layer))
    for (axis, fixed), intervals in sorted(groups.items()):
        stops = sorted({round(v, 6) for a, b, _, _ in intervals for v in (a, b)})
        for a, b in zip(stops, stops[1:]):
            owners = [(identity, layer) for low, high, identity, layer in intervals if low - TOL <= (a + b) / 2 <= high + TOL]
            identities = sorted({identity for identity, _ in owners})
            if not identities or b - a <= TOL:
                continue
            layer = "A-STAIR" if any(layer == "A-STAIR" for _, layer in owners) else "A-STAIR-OVERHEAD"
            start, end = ((a, fixed), (b, fixed)) if axis == 0 else ((fixed, a), (fixed, b))
            tag(space.add_line(start, end, dxfattribs={"layer": layer}), "surface_edge", identities)

    path = [tuple(p[:2]) for p in source["travel_path_mm"]]
    first = source["flights"][0]["risers"][0]["vertices_mm"]
    last = source["flights"][-1]["risers"][-1]["vertices_mm"]
    path[0] = tuple(sum(p[i] for p in first) / 4 for i in range(2))
    path[-1] = tuple(sum(p[i] for p in last) / 4 for i in range(2))
    path = [p for index, p in enumerate(path) if index == 0 or math.dist(p, path[index - 1]) > TOL]
    if upper:
        path.reverse()
    tag(space.add_lwpolyline(path, dxfattribs={"layer": "A-STAIR"}), "travel_arrow", [])
    a, b = path[-2:]
    dx, dy = b[0] - a[0], b[1] - a[1]
    distance = math.hypot(dx, dy)
    size = min(2.0 * drawing_scale, distance / 3)
    ux, uy = dx / distance, dy / distance
    for sign in (-1, 1):
        tip = (b[0] - size * ux + sign * size * 0.45 * uy,
               b[1] - size * uy - sign * size * 0.45 * ux)
        tag(space.add_line(b, tip, dxfattribs={"layer": "A-STAIR"}), "arrowhead", [])
    landing = source["landings"][2 if upper else 0]
    center = tuple(sum(p[i] for p in landing["vertices_mm"]) / 4 for i in range(2))
    from ezdxf.enums import TextEntityAlignment

    label = space.add_text("DN" if upper else "UP", dxfattribs={"layer": "A-STAIR", "height": 3.0 * drawing_scale})
    label.set_placement(center, align=TextEntityAlignment.MIDDLE_CENTER)
    tag(label, "direction_label", [landing["id"]])
    return entities
