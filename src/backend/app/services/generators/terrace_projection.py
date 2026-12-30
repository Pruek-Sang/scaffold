"""View geometry from the issued opening and terrace guard sources, in mm."""
from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from app.services.calculators.civil_v2.guard_design import guard_parts
from app.services.calculators.stair_components import entry_stairs
from app.services.generators.architectural_plan_geometry import ElevationFacade, elevation_region_rings, wall_geometry
from ezdxf.math import Vec2
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union


def visible_arcs(cx: float, cy: float, radius: float, host: BaseGeometry) -> Iterator[tuple[float, float]]:
    """Split at exact intersections with the visible wall, never tessellate the insert."""
    if host.covers(box(cx - radius, cy - radius, cx + radius, cy + radius)):
        yield 0., 360.
        return
    angles = {0., math.tau}
    for ring, _ in elevation_region_rings(host):
        for a, b in zip(ring, ring[1:] + ring[:1]):
            edge = Vec2(b) - Vec2(a)
            length_sq = edge.dot(edge)
            if not length_sq:
                continue
            start = Vec2(a) - Vec2(cx, cy)
            mid = -start.dot(edge) / length_sq
            nearest = start + edge * mid
            delta = radius ** 2 - nearest.dot(nearest)
            if delta <= 0:
                continue
            half = math.sqrt(delta / length_sq)
            for fraction in (mid - half, mid + half):
                if -1e-10 <= fraction <= 1 + 1e-10:
                    point = start + edge * fraction
                    angles.add(math.atan2(point.y, point.x) % math.tau)
    cuts = sorted(angles)
    visible = []
    for first, last in zip(cuts, cuts[1:]):
        angle = (first + last) / 2
        if last - first > 1e-10 and host.covers(Point(cx + radius * math.cos(angle), cy + radius * math.sin(angle))):
            visible.append((first, last))
    if math.isclose(sum(b - a for a, b in visible), math.tau, abs_tol=1e-9):
        yield 0., 360.
    else:
        for first, last in visible:
            yield math.degrees(first), math.degrees(last)


@dataclass(frozen=True)
class TerracePart:
    code: str
    source_id: str
    floor_id: str
    style: str
    footprint: Polygon
    bottom: float
    top: float


def terrace_parts(spec: dict[str, Any]) -> list[TerracePart]:
    """Use exactly the upright boxes issued to the 3D and IFC writers."""
    geometry = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    result = []
    for guard in ancillary.get("guards_v2") or []:
        if guard["kind"] != "terrace":
            continue
        for part in guard_parts(guard):
            x, y, z = part["origin_m"]
            ux, uy = part["run_dir_xy"]
            width = part["width_m"]
            length, height = part["profile_sz_m"][2]
            # guard_parts starts at the left edge. Extrude toward the right, as in IFC.
            footprint = Polygon([(1000 * (x + u * ux + v * uy), 1000 * (y + u * uy - v * ux))
                                 for u, v in ((0, 0), (length, 0), (length, width), (0, width))])
            result.append(TerracePart(guard["code"], str(guard["source_id"]), str(guard["floor_id"]),
                                      part["style"], footprint, 1000 * z, 1000 * (z + height)))
    return result


def terrace_elevation(parts: list[TerracePart], facade: ElevationFacade) -> Iterator[tuple[TerracePart, BaseGeometry]]:
    """Keep the same opening ownership and occlusion as the terrace aperture."""
    hosts = {(str(floor.floor_id), str(row["id"])): facade.wall_regions[str(wall["id"])]
             for floor, wall in facade.walls for row in floor.openings
             if row.get("opening_subtype") == "terrace_open_side"
             and str(row.get("host_wall_segment_id")) == str(wall["id"])}
    for part in parts:
        region = hosts.get((part.floor_id, part.source_id))
        if region is None:
            continue
        xs = [facade.project(point) for point in part.footprint.exterior.coords]
        patch = box(min(xs), part.bottom, max(xs), part.top).intersection(region)
        if patch.area > 1e-6:
            yield part, patch


def entry_elevation(scene: Mapping[str, Any] | None, facade: ElevationFacade) -> Iterator[tuple[str, str, BaseGeometry]]:
    """Code, model ID and visible outline of the platform and steps before each entry, from the parts of the 3D model."""
    toward, across = (1.0 if facade.direction in {"NORTH", "EAST"} else -1.0), 1 - facade.axis
    hides: list[tuple[float, BaseGeometry]] = []
    for floor, wall in facade.walls:
        ends = wall_geometry(wall)[:2]
        left, right = sorted(facade.project(end) for end in ends)
        # The ground closes the view below a wall, so nothing behind the house shows under it.
        hides.append((max(toward * end[across] for end in ends) - float(wall.get("thickness_mm") or 0) / 2,
                      box(left, -1e6, right, floor.level_z_mm + float(wall.get("height_mm") or 0))))
    source = {str(part["id"]): part for part in (scene or {}).get("entry_porch") or ()}
    faces = []
    for row in entry_stairs(scene):
        for component in row["components"]:
            part = source[component["source_id"]]
            angle = math.radians(float(part["angle_deg"]))
            (cx, cy), w, d = part["center_m"], float(part["width_m"]) / 2, float(part["depth_m"]) / 2
            corners = [(1000 * (cx + a * w * math.cos(angle) - b * d * math.sin(angle)),
                        1000 * (cy + a * w * math.sin(angle) + b * d * math.cos(angle)))
                       for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            along = [facade.project(corner) for corner in corners]
            low = 1000 * float(part["z_bottom_m"])
            faces.append((max(toward * corner[across] for corner in corners), component["code"], component["source_id"],
                          box(min(along), low, max(along), low + 1000 * float(part["height_m"]))))
    for depth, code, key, region in sorted(faces, key=lambda face: (-face[0], face[1])):
        shown = region.difference(unary_union([cover for front, cover in hides if front >= depth - 1]))
        hides.append((depth + 2, region))
        if shown.area > 1:
            yield code, key, shown


def elevation_span_policy(steps: list[tuple[str, str, BaseGeometry]], base_mm: float, width_mm: float) -> str:
    """Steps that go down in front of the wall need the overall width below them."""
    deep = any(region.bounds[1] < base_mm - 300 and region.bounds[2] > 0 and region.bounds[0] < width_mm
               for _, _, region in steps)
    return "below_entry_steps" if deep else "readable_wall_span"


def terrace_section(parts: list[TerracePart], cut: LineString) -> Iterator[tuple[TerracePart, BaseGeometry]]:
    for part in parts:
        span = part.footprint.intersection(cut)
        if span.length > 1e-6:
            ends = [cut.project(Point(point)) for point in span.coords]
            yield part, box(min(ends), part.bottom, max(ends), part.top)
