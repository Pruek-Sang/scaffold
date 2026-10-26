"""Source-owned wall and opening geometry shared by CAD and PDF renderers."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ezdxf.math import Vec2
from ezdxf.math.clipping import ConcaveClippingPolygon2d

from app.services.generators.base import DXFFloorInput
from app.services.generators.cad_package_contract import MIN_RENDERABLE_OPENING_SPAN_MM

logger = logging.getLogger("scaffold.generators.architectural_plan_geometry")

Point = tuple[float, float]
LineSegment = tuple[Point, Point]


@dataclass(frozen=True)
class ElevationFacade:
    direction: str
    role: str
    bearing_offset: int
    axis: int
    reverse: bool
    view_min_mm: float
    view_max_mm: float
    walls: tuple[tuple[DXFFloorInput, dict[str, Any]], ...]

    @property
    def width_mm(self) -> float:
        return self.view_max_mm - self.view_min_mm

    def project(self, point: Point) -> float:
        coordinate = point[self.axis]
        return self.view_max_mm - coordinate if self.reverse else coordinate - self.view_min_mm

    def title(self, front_orientation: str | None = None) -> str:
        if front_orientation is None:
            return f"{self.direction} ELEVATION"
        bearings = ("north", "northeast", "east", "southeast", "south",
                    "southwest", "west", "northwest")
        if front_orientation not in bearings:
            raise ValueError("Elevation frontage must be a normalized compass bearing")
        bearing = bearings[(bearings.index(front_orientation) + self.bearing_offset) % 8]
        return f"{self.role} ELEVATION - {bearing.upper()}"


def elevation_facades(floors: list[DXFFloorInput]) -> tuple[ElevationFacade, ...]:
    """Use each storey's envelope but one building-wide projection origin."""
    envelopes = []
    for floor in floors:
        points = list(floor.footprint)
        for wall in floor.wall_segments:
            start, end, *_ = wall_geometry(wall)
            points.extend((start, end))
        if not points:
            continue
        if not all(math.isfinite(value) for point in points for value in point):
            raise ValueError("Nonfinite facade envelope")
        envelopes.append((floor, (min(p[0] for p in points), min(p[1] for p in points),
                                  max(p[0] for p in points), max(p[1] for p in points))))
    if not envelopes:
        return ()
    bounds = (min(b[0] for _, b in envelopes), min(b[1] for _, b in envelopes),
              max(b[2] for _, b in envelopes), max(b[3] for _, b in envelopes))
    facades = []
    for direction, role, bearing, face_axis, bound_index, axis, reverse in (
        ("SOUTH", "REAR", 4, 1, 1, 0, False),
        ("NORTH", "FRONT", 0, 1, 3, 0, True),
        ("WEST", "RIGHT", 6, 0, 0, 1, True),
        ("EAST", "LEFT", 2, 0, 2, 1, False),
    ):
        selected = []
        for floor, envelope in envelopes:
            for wall in floor.wall_segments:
                if not wall.get("is_exterior"):
                    continue
                start, end, *_ = wall_geometry(wall)
                if max(abs(p[face_axis] - envelope[bound_index]) for p in (start, end)) <= 250.0:
                    selected.append((floor, wall))
        if selected and bounds[axis + 2] - bounds[axis] > 1.0:
            facades.append(ElevationFacade(direction, role, bearing, axis, reverse,
                                           bounds[axis], bounds[axis + 2], tuple(selected)))
    return tuple(facades)


def elevation_opening_spans(
    floors: list[DXFFloorInput],
) -> dict[str, tuple[Point, Point, float, float]]:
    """Validate source ownership and dimensions before creating any facade."""
    hosts: dict[str, tuple[DXFFloorInput, dict[str, Any]]] = {}
    for floor in floors:
        for wall in floor.wall_segments:
            wall_id = str(wall.get("id") or "")
            if wall_id in hosts:
                raise ValueError(f"Opening host wall {wall_id} is duplicated across floors")
            hosts[wall_id] = (floor, wall)
    spans = {}
    seen: set[str] = set()
    for floor in floors:
        for opening in floor.openings:
            opening_id = str(opening.get("id") or "")
            if not opening_id or opening_id in seen:
                raise ValueError(f"Opening identity is missing or duplicated: {opening_id}")
            seen.add(opening_id)
            host = hosts.get(str(opening.get("host_wall_segment_id") or ""))
            if host is None:
                continue
            host_floor, wall = host
            if host_floor.floor_id != floor.floor_id or (
                opening.get("floor_id") is not None
                and str(opening["floor_id"]) != str(floor.floor_id)
            ):
                raise ValueError(f"Opening {opening_id} has a host on the wrong floor")
            if not wall.get("is_exterior"):
                continue
            first, second = opening_endpoints(wall, opening)
            try:
                raw = (opening.get("sill_height_mm"), opening.get("height_mm"),
                       wall.get("height_mm"), floor.level_z_mm)
                if any(isinstance(value, bool) for value in raw):
                    raise ValueError("boolean geometry")
                sill, height, wall_height, level = (float(value) for value in raw)
                if not all(math.isfinite(value) for value in (sill, height, wall_height, level)):
                    raise ValueError("nonfinite geometry")
                if sill < 0 or height <= 0 or wall_height <= 0 or sill + height > wall_height + 1e-6:
                    raise ValueError("vertical span outside host wall")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Opening {opening_id} has invalid elevation dimensions: {exc}") from exc
            spans[opening_id] = (first, second, level + sill, level + sill + height)
    return spans


def elevation_wall_heights(floors: list[DXFFloorInput]) -> dict[str, float]:
    """Preflight source heights, including walls without any openings."""
    heights = {}
    for floor in floors:
        for wall in floor.wall_segments:
            identity = str(wall.get("id") or "")
            raw = (wall.get("height_mm"), floor.level_z_mm)
            try:
                if any(isinstance(value, bool) for value in raw):
                    raise ValueError("boolean dimensions")
                height, level = map(float, raw)
                if not all(math.isfinite(value) for value in (height, level)) or height <= 0:
                    raise ValueError("nonpositive or nonfinite height")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Elevation wall {identity} has invalid height/level dimensions") from exc
            if not identity or identity in heights:
                raise ValueError("Elevation wall identity is missing or duplicated")
            heights[identity] = height
    return heights


@dataclass(frozen=True)
class ElevationSlabProfile:
    floor_id: str
    floor_number: int
    bounds: tuple[float, float, float, float]


def elevation_storey_projection(
    facade: ElevationFacade, wall_heights: dict[str, float],
) -> tuple[tuple[ElevationSlabProfile, ...], tuple[str, ...]]:
    """Project sourced outer slab edges; never fill an unexplained junction."""
    floors = {str(floor.floor_id): floor for floor, _ in facade.walls}
    slabs = []
    gaps = set()
    for floor_id, floor in floors.items():
        thickness = floor.slab_thickness_mm
        if thickness is None or (not isinstance(thickness, bool) and thickness == 0):
            gaps.add(f"FLOOR_SLAB_SOURCE_MISSING:L{floor.floor_number}")
            continue
        if isinstance(thickness, bool) or not math.isfinite(thickness) or thickness < 0:
            raise ValueError(f"Elevation floor {floor_id} has invalid slab thickness")
        points = floor.footprint
        if (len(points) < 3 or not all(math.isfinite(value) for point in points for value in point)
                or abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))) <= 1e-6):
            gaps.add(f"FLOOR_SLAB_OUTLINE_MISSING:L{floor.floor_number}")
            continue
        projected = [facade.project(point) for point in points]
        left, right = min(projected), max(projected)
        if right - left <= MIN_RENDERABLE_OPENING_SPAN_MM:
            gaps.add(f"FLOOR_SLAB_OUTLINE_MISSING:L{floor.floor_number}")
            continue
        # The frozen export adapter defines the floor level as slab top/FFL.
        slabs.append(ElevationSlabProfile(floor_id, floor.floor_number,
            (left, floor.level_z_mm-thickness, right, floor.level_z_mm)))
    by_floor = {slab.floor_id: slab for slab in slabs}
    ordered = sorted(floors.values(), key=lambda row: row.level_z_mm)
    for lower, upper in zip(ordered, ordered[1:]):
        slab = by_floor.get(str(upper.floor_id))
        if slab is None:
            continue
        for floor, wall in facade.walls:
            if floor.floor_id != lower.floor_id:
                continue
            start, end, *_ = wall_geometry(wall)
            left, right = sorted((facade.project(start), facade.project(end)))
            if min(right, slab.bounds[2])-max(left, slab.bounds[0]) <= MIN_RENDERABLE_OPENING_SPAN_MM:
                continue
            face_axis = 1-facade.axis
            aligned = False
            for upper_floor, upper_wall in facade.walls:
                if upper_floor.floor_id != upper.floor_id:
                    continue
                first, second, *_ = wall_geometry(upper_wall)
                upper_left, upper_right = sorted((facade.project(first), facade.project(second)))
                if (max(abs(point[face_axis]-start[face_axis]) for point in (first, second)) <= 1.0
                        and min(right, upper_right)-max(left, upper_left) > MIN_RENDERABLE_OPENING_SPAN_MM):
                    aligned = True
                    break
            if not aligned:
                continue  # A setback is not a same-plane wall/slab junction.
            top = lower.level_z_mm + wall_heights[str(wall["id"])]
            if abs(top-slab.bounds[1]) > 1.0:
                gaps.add(f"STOREY_JUNCTION_UNRESOLVED:L{lower.floor_number}-L{upper.floor_number}")
    return tuple(slabs), tuple(sorted(gaps))


def section_slab_projection(
    floor: DXFFloorInput, start: Point, end: Point,
    *, proposed_voids: tuple[tuple[Point, ...], ...] = (),
) -> tuple[tuple[tuple[float, float, float, float], ...], tuple[str, ...]]:
    """Clip the finite cut to the source footprint, preserving separate spans."""
    if (not all(math.isfinite(v) and not isinstance(v, bool) for p in (start, end) for v in p)
            or math.dist(start, end) <= MIN_RENDERABLE_OPENING_SPAN_MM):
        raise ValueError("Section slab has invalid cut coordinates")
    level, thickness = floor.level_z_mm, floor.slab_thickness_mm
    if isinstance(level, bool) or not math.isfinite(level):
        raise ValueError("Section slab has invalid floor level")
    if thickness is None or (not isinstance(thickness, bool) and thickness == 0):
        return (), (f"FLOOR_SLAB_SOURCE_MISSING:L{floor.floor_number}",)
    if isinstance(thickness, bool) or not math.isfinite(thickness) or thickness < 0:
        raise ValueError("Section slab has invalid thickness")
    points = floor.footprint
    if (len(points) < 3 or not all(math.isfinite(v) and not isinstance(v, bool) for p in points for v in p)
            or abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))) <= 1e-6):
        return (), (f"FLOOR_SLAB_OUTLINE_MISSING:L{floor.floor_number}",)
    origin, destination = Vec2(start), Vec2(end)
    unit = (destination-origin).normalize()
    spans = []
    for first, second in ConcaveClippingPolygon2d(Vec2.list(points)).clip_line(origin, destination):
        left, right = sorted(((first-origin).dot(unit), (second-origin).dot(unit)))
        if right-left > MIN_RENDERABLE_OPENING_SPAN_MM:
            spans.append((left, level-thickness, right, level))
    merged = []
    for span in sorted(spans):
        if merged and abs(merged[-1][2]-span[0]) <= 1e-6:
            merged[-1] = (merged[-1][0], span[1], span[2], span[3])
        else:
            merged.append(span)
    for polygon in proposed_voids:
        for first, second in ConcaveClippingPolygon2d(Vec2.list(polygon)).clip_line(origin, destination):
            left, right = sorted(((first-origin).dot(unit), (second-origin).dot(unit)))
            remaining = []
            for a, bottom, b, top in merged:
                if right <= a or left >= b:
                    remaining.append((a, bottom, b, top))
                else:
                    if left-a > MIN_RENDERABLE_OPENING_SPAN_MM:
                        remaining.append((a, bottom, left, top))
                    if b-right > MIN_RENDERABLE_OPENING_SPAN_MM:
                        remaining.append((right, bottom, b, top))
            merged = remaining
    return tuple(merged), ()


@dataclass(frozen=True)
class SectionWallProfile:
    wall_id: str
    floor_id: str
    bounds: tuple[float, float, float, float]
    solids: tuple[tuple[float, float, float, float], ...]
    source_status: str


@dataclass(frozen=True)
class SectionOpeningProfile:
    opening_id: str
    wall_id: str
    floor_id: str
    cut_bounds: tuple[float, float, float, float] | None
    projected_bounds: tuple[float, float, float, float] | None
    offset_from_cut_mm: float
    opening_type: str
    source_status: str


def section_prism_span(
    start: Point, end: Point, a: Point, b: Point, thickness: float,
) -> tuple[float, float] | None:
    """Cut a finite rectangular plan prism; stations retain cut direction."""
    origin, destination = Vec2(start), Vec2(end)
    unit = (destination-origin).normalize()
    direction = (Vec2(b)-Vec2(a)).normalize()
    normal = Vec2(-direction.y, direction.x) * (thickness/2)
    polygon = [Vec2(a)+normal, Vec2(b)+normal, Vec2(b)-normal, Vec2(a)-normal]
    intervals = ConcaveClippingPolygon2d(polygon).clip_line(origin, destination)
    if not intervals:
        return None
    left, right = sorted(((intervals[0][0]-origin).dot(unit), (intervals[0][1]-origin).dot(unit)))
    return (left, right) if right-left > MIN_RENDERABLE_OPENING_SPAN_MM else None


def section_wall_projection(
    floor: DXFFloorInput, start: Point, end: Point,
) -> tuple[tuple[SectionWallProfile, ...], tuple[SectionOpeningProfile, ...]]:
    """Intersect finite wall/opening prisms; preserve source START and material voids."""
    if (not all(math.isfinite(v) and not isinstance(v, bool) for p in (start, end) for v in p)
            or math.dist(start, end) <= MIN_RENDERABLE_OPENING_SPAN_MM):
        raise ValueError("Section wall has invalid cut coordinates")
    origin, destination = Vec2(start), Vec2(end)
    unit = (destination-origin).normalize()
    hosts, openings = {}, []

    def cut_span(a: Point, b: Point, thickness: float) -> tuple[float, float] | None:
        return section_prism_span(start, end, a, b, thickness)

    for wall in floor.wall_segments:
        identity = str(wall.get("id") or "")
        try:
            raw = [wall.get(key) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm",
                "thickness_mm", "height_mm")] + [floor.level_z_mm]
            if any(isinstance(v, bool) for v in raw):
                raise ValueError("boolean dimensions")
            values = tuple(map(float, raw))
            if not all(math.isfinite(v) for v in values) or values[4] <= 0 or values[5] <= 0:
                raise ValueError("invalid physical dimensions")
            a, b = values[:2], values[2:4]
            if math.dist(a, b) <= MIN_RENDERABLE_OPENING_SPAN_MM or not identity or identity in hosts:
                raise ValueError("invalid wall segment/identity")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Section wall {identity} has invalid source geometry: {exc}") from exc
        hosts[identity] = (wall, a, b, values[4], values[5], cut_span(a, b, values[4]))
    seen = set()
    for opening in floor.openings:
        identity = str(opening.get("id") or "")
        if not identity or identity in seen:
            raise ValueError("Section opening identity is missing or duplicated")
        seen.add(identity)
        host_id = str(opening.get("host_wall_segment_id") or "")
        host = hosts.get(host_id)
        if host is None:
            continue  # The package source-gap contract owns missing hosts.
        wall, _a, _b, thickness, wall_height, _span = host
        if opening.get("floor_id") is not None and str(opening["floor_id"]) != str(floor.floor_id):
            raise ValueError(f"Section opening {identity} has a host on the wrong floor")
        first, second = opening_endpoints(wall, opening)
        try:
            raw = opening.get("sill_height_mm"), opening.get("height_mm")
            if any(isinstance(v, bool) for v in raw):
                raise ValueError("boolean dimensions")
            sill, height = map(float, raw)
            if (not all(math.isfinite(v) for v in (sill, height)) or sill < 0 or height <= 0
                    or sill+height > wall_height+1e-6):
                raise ValueError("vertical span outside host")
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Section opening {identity} has invalid vertical dimensions: {exc}") from exc
        bottom, top = floor.level_z_mm+sill, floor.level_z_mm+sill+height
        aperture = cut_span(first, second, thickness)
        projected = sorted(((Vec2(first)-origin).dot(unit), (Vec2(second)-origin).dot(unit)))
        left, right = max(0, projected[0]), min(math.dist(start, end), projected[1])
        midpoint = (Vec2(first)+Vec2(second))/2
        openings.append(SectionOpeningProfile(identity, host_id, str(floor.floor_id),
            (aperture[0], bottom, aperture[1], top) if aperture else None,
            (left, bottom, right, top) if right-left > MIN_RENDERABLE_OPENING_SPAN_MM else None,
            abs((midpoint.x-origin.x)*unit.y-(midpoint.y-origin.y)*unit.x),
            str(opening.get("opening_type") or "opening"),
            str(opening.get("source_status", opening.get("status", "needs_data")))))
    walls = []
    for identity, (wall, _a, _b, _thickness, height, span) in hosts.items():
        if span is None:
            continue
        bounds = (span[0], floor.level_z_mm, span[1], floor.level_z_mm+height)
        solids = [bounds]
        for opening in openings:
            if opening.wall_id != identity or opening.cut_bounds is None:
                continue
            next_solids = []
            for left, bottom, right, top in solids:
                a, b, c, d = opening.cut_bounds
                a, b, c, d = max(a, left), max(b, bottom), min(c, right), min(d, top)
                if c <= a or d <= b:
                    next_solids.append((left, bottom, right, top))
                    continue
                # Partition material, not the void; no wall edges traverse the aperture.
                for box in ((left, bottom, a, top), (c, bottom, right, top),
                            (a, bottom, c, b), (a, d, c, top)):
                    if box[2]-box[0] > 1e-6 and box[3]-box[1] > 1e-6:
                        next_solids.append(box)
            solids = next_solids
        walls.append(SectionWallProfile(identity, str(floor.floor_id), bounds, tuple(solids),
            str(wall.get("source_status", wall.get("status", "needs_data")))))
    return tuple(walls), tuple(openings)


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


def opening_endpoints(wall: dict[str, Any], opening: dict[str, Any]) -> LineSegment:
    """Project the source START offset without silently resizing an aperture."""
    try:
        raw = [wall.get(key) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm")]
        raw.extend(opening.get(key) for key in ("position_along_wall_mm", "width_mm"))
        if any(isinstance(value, bool) for value in raw):
            raise ValueError("boolean geometry")
        values = [float(value) for value in raw]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("nonfinite geometry")
        start, _end, length, ux, uy = wall_geometry(wall)
        offset, width = values[-2:]
        if offset < 0 or width <= 0 or offset + width > length + 1e-6:
            raise ValueError("span outside host wall")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Opening {wall_key(opening.get('id'))} has invalid host span: {exc}") from exc
    return (
        (start[0] + ux * offset, start[1] + uy * offset),
        (start[0] + ux * (offset + width), start[1] + uy * (offset + width)),
    )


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
