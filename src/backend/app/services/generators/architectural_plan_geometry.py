"""Source-owned wall and opening geometry shared by CAD and PDF renderers."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from itertools import chain
from typing import Any, SupportsFloat, SupportsIndex

from typing_extensions import Buffer

from ezdxf.math import Vec2
from ezdxf.math.clipping import ConcaveClippingPolygon2d
from shapely.geometry import GeometryCollection, LineString, MultiLineString, Polygon, box as shape_box, shape
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from app.services.generators.base import DXFFloorInput
from app.services.generators.drawing_orientation import DrawingOrientation
from app.services.generators.cad_package_contract import MIN_RENDERABLE_OPENING_SPAN_MM
from app.services.calculators.floor_plate_source import read_floor_plate_region_mm

logger = logging.getLogger("scaffold.generators.architectural_plan_geometry")

Point = tuple[float, float]
LineSegment = tuple[Point, Point]
_ElevationFace = tuple[float, float, float, float, float, float]
ELEVATION_WALL_HEAD_GRAY = .34
ELEVATION_WALL_HEAD_LEGEND = "Wall-head movement joint - preliminary, non-bearing"


def _floor_plate_region(floor: DXFFloorInput) -> BaseGeometry | None:
    if floor.floor_plate_source is None:
        return None
    return read_floor_plate_region_mm(floor.floor_plate_source,
        floor_id=str(floor.floor_id), floor_number=floor.floor_number)


def _line_parts(geometry: BaseGeometry) -> Iterator[LineString]:
    if isinstance(geometry, LineString) and not geometry.is_empty:
        yield geometry
    elif isinstance(geometry, (MultiLineString, GeometryCollection)):
        for part in geometry.geoms:
            yield from _line_parts(part)


def _merge_intervals(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    for left, right in sorted(intervals):
        if result and left <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], right))
        else:
            result.append((left, right))
    return result


def _source_dimension(value: object) -> float:
    if not isinstance(value, (str, Buffer, SupportsFloat, SupportsIndex)):
        raise TypeError("expected numeric source dimension")
    return float(value)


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
    wall_regions: dict[str, BaseGeometry] = field(default_factory=dict)
    wall_head_regions: dict[str, BaseGeometry] = field(default_factory=dict)

    @property
    def width_mm(self) -> float:
        return self.view_max_mm - self.view_min_mm

    def project(self, point: Sequence[float]) -> float:
        coordinate = point[self.axis]
        return self.view_max_mm - coordinate if self.reverse else coordinate - self.view_min_mm

    def title(self, front_orientation: str | None = None, *, orientation_frame: DrawingOrientation | None = None) -> str:
        if front_orientation is None:
            return f"{self.direction} ELEVATION"
        if orientation_frame is not None:
            return orientation_frame.facade_title(self.direction)
        bearings = ("north", "northeast", "east", "southeast", "south",
                    "southwest", "west", "northwest")
        if front_orientation not in bearings:
            raise ValueError("Elevation frontage must be a normalized compass bearing")
        bearing = bearings[(bearings.index(front_orientation) + self.bearing_offset) % 8]
        return f"{self.role} ELEVATION - {bearing.upper()}"


def _visible_face(face: _ElevationFace, blockers: Iterator[_ElevationFace], sign: float) -> BaseGeometry:
    left, right, bottom, top, slope, intercept = face
    region = shape_box(left, bottom, right, top)
    for other in blockers:
        lo, hi = max(left, other[0]), min(right, other[1])
        low, high = max(bottom, other[2]), min(top, other[3])
        if hi-lo <= 1e-6 or high-low <= 1e-6:
            continue
        gradient = sign*(other[4]-slope)
        constant = sign*(other[5]-intercept)
        if abs(gradient) <= 1e-12:
            if constant <= 1e-6:
                continue
        else:
            crossing = (1e-6-constant)/gradient
            if gradient > 0:
                lo = max(lo, crossing)
            else:
                hi = min(hi, crossing)
        if hi-lo > 1e-6:
            region = region.difference(shape_box(lo, low, hi, high))
    return region


def _visible_elevation_walls(
    floors: list[DXFFloorInput], axis: int, reverse: bool,
    view_min: float, view_max: float, near_maximum: bool,
) -> tuple[tuple[tuple[DXFFloorInput, dict[str, Any]], ...], dict[str, BaseGeometry], dict[str, BaseGeometry]]:
    """Clip source centre-plane faces against genuinely nearer projected wall domains."""
    profiles: list[tuple[DXFFloorInput, dict[str, Any], _ElevationFace]] = []
    heads: list[tuple[str, _ElevationFace]] = []
    depth_axis = 1-axis

    def face(start: Point, end: Point, bottom: float, top: float) -> _ElevationFace | None:
        u, v = (view_max-p[axis] if reverse else p[axis]-view_min for p in (start, end))
        if abs(v-u) <= MIN_RENDERABLE_OPENING_SPAN_MM:
            return None
        slope = (end[depth_axis]-start[depth_axis])/(v-u)
        return min(u, v), max(u, v), bottom, top, slope, start[depth_axis]-slope*u

    for floor in floors:
        for wall in floor.wall_segments:
            if not wall.get("is_exterior"):
                continue
            start, end, *_ = wall_geometry(wall)
            bottom, height = floor.level_z_mm, _source_dimension(wall["height_mm"])
            if (isinstance(wall["height_mm"], bool) or isinstance(bottom, bool)
                    or not all(math.isfinite(v) for v in (*start, *end, bottom, height)) or height <= 0):
                raise ValueError("Invalid elevation wall source dimensions")
            if (profile := face(start, end, bottom, bottom+height)) is not None:
                profiles.append((floor, wall, profile))
            head = wall.get("wall_head_assembly")
            if head is not None:
                for ring, hole in elevation_region_rings(shape(head["footprint_mm"])):
                    if hole:
                        continue
                    for first, second in zip(ring, ring[1:]+ring[:1]):
                        chunk = face(first, second, head["bottom_z_mm"], head["top_z_mm"])
                        if chunk is not None:
                            heads.append((str(wall["id"]), chunk))
    selected = []
    regions = {}
    sign = 1. if near_maximum else -1.
    head_profiles = [profile for _, profile in heads]
    for floor, wall, profile in profiles:
        blockers = chain((row[2] for row in profiles if row[1] is not wall), head_profiles)
        region = _visible_face(profile, blockers, sign)
        if not region.is_empty and region.area > 1e-6:
            selected.append((floor, wall))
            regions[str(wall["id"])] = region
    all_profiles = [profile for _, _, profile in profiles] + head_profiles
    head_parts: dict[str, list[BaseGeometry]] = {}
    for identity, profile in heads:
        region = _visible_face(profile, (other for other in all_profiles if other is not profile), sign)
        if region.area > 1e-6:
            head_parts.setdefault(identity, []).append(region)
    return tuple(selected), regions, {key: unary_union(parts).simplify(0.) for key, parts in head_parts.items()}


def elevation_region_rings(region: BaseGeometry) -> Iterator[tuple[tuple[Point, ...], bool]]:
    """Preserve disconnected visible contours and holes, not a replacement bbox."""
    if region.is_empty:
        return
    if isinstance(region, Polygon):
        region = orient(region, sign=1.)
        yield tuple(region.exterior.coords)[:-1], False
        for ring in region.interiors:
            yield tuple(ring.coords)[:-1], True
    elif hasattr(region, "geoms"):
        for part in region.geoms:
            yield from elevation_region_rings(part)


def elevation_facades(floors: list[DXFFloorInput]) -> tuple[ElevationFacade, ...]:
    """Keep one source projection origin and actual depth-visible wall regions."""
    envelopes = []
    for floor in floors:
        points = list(floor.footprint)
        region = _floor_plate_region(floor)
        if region is not None:
            points.extend(point for ring, hole in elevation_region_rings(region) if not hole for point in ring)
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
        selected, regions, heads = _visible_elevation_walls(
            [floor for floor, _ in envelopes], axis, reverse, bounds[axis], bounds[axis+2],
            direction in {"NORTH", "EAST"})
        if selected and bounds[axis + 2] - bounds[axis] > 1.0:
            facades.append(ElevationFacade(direction, role, bearing, axis, reverse,
                                           bounds[axis], bounds[axis + 2], selected, regions, heads))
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
                sill, height, wall_height, level = (_source_dimension(value) for value in raw)
                if not all(math.isfinite(value) for value in (sill, height, wall_height, level)):
                    raise ValueError("nonfinite geometry")
                if sill < 0 or height <= 0 or wall_height <= 0 or sill + height > wall_height + 1e-6:
                    raise ValueError("vertical span outside host wall")
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Opening {opening_id} has invalid elevation dimensions: {exc}") from exc
            spans[opening_id] = (first, second, level + sill, level + sill + height)
    return spans


@dataclass(frozen=True)
class ElevationDimensionSource:
    """A projected source measurement,not a physical floor/assembly design."""

    dim_id: str
    direction: str
    kind: str
    first: Point
    second: Point
    source_ids: tuple[str, ...]
    source_path: str

    @property
    def value_mm(self) -> float:
        return math.dist(self.first, self.second)

    def proof_entry(self) -> dict[str, Any]:
        return {"dim_id": self.dim_id, "source": "persisted_geometry",
            "source_path": self.source_path, "source_ids": list(self.source_ids),
            "derivation": "source_endpoint_projection" if self.kind == "wall_span" else "source_level_difference",
            "entity_type": "elevation", "entity_name": self.direction, "axis": self.kind,
            "value_m": self.value_mm/1000, "expected_mm": self.value_mm,
            "tolerance_mm": 1.0, "source_status": "preliminary", "discipline": "architecture"}


# Paper distance in mm from the wall base to the overall width, by the policy named on the dimension.
ELEVATION_SPAN_LANES = {"readable_wall_span": 10, "below_entry_steps": 20}


def elevation_dimension_sources(
    floors: list[DXFFloorInput], facade: ElevationFacade,
) -> tuple[ElevationDimensionSource, ...]:
    """Measure wall extrema and actual FFLs;never borrow roof/slab bounds."""
    points: list[tuple[float, str]] = []
    tops: list[tuple[float, str]] = []
    levels: list[tuple[float, str]] = []
    for floor in floors:
        if isinstance(floor.level_z_mm, bool) or not math.isfinite(floor.level_z_mm):
            raise ValueError("Invalid source floor level for elevation dimension")
        levels.append((floor.level_z_mm, str(floor.floor_id)))
        for wall in floor.wall_segments:
            values = [wall.get(key) for key in ("start_x_mm", "start_y_mm", "end_x_mm", "end_y_mm", "height_mm")]
            if any(isinstance(v, bool) or v is None for v in values):
                raise ValueError("Missing/boolean wall dimension source")
            numbers = [_source_dimension(v) for v in values]
            if not all(math.isfinite(v) for v in numbers) or numbers[4] <= 0:
                raise ValueError("Invalid wall dimension source")
            identity = str(wall["id"])
            points.extend((facade.project(point), identity) for point in (numbers[:2], numbers[2:4]))
            tops.append((floor.level_z_mm+numbers[4], identity))
    if not points or not levels:
        return ()
    low, high = min(p[0] for p in points), max(p[0] for p in points)
    levels.sort()
    base, top = levels[0][0], max(v[0] for v in tops)
    if high <= low or top <= base or len({identity for _, identity in levels}) != len(levels):
        raise ValueError("Degenerate/duplicate elevation dimension source")
    prefix = f"elevation-{facade.direction}"
    wall_ids = tuple(sorted({identity for position, identity in points if position in (low, high)}))
    height_ids = tuple(sorted({levels[0][1], *(identity for z, identity in tops if z == top)}))
    result = [
        ElevationDimensionSource(prefix+"-wall-span", facade.direction, "wall_span", (low, base), (high, base),
            wall_ids, "dxf_composition.floors[*].wall_segments[*].endpoints_mm"),
        ElevationDimensionSource(prefix+"-wall-height", facade.direction, "wall_height", (low, base), (low, top),
            height_ids, "dxf_composition.floors[*].level_z_mm|wall_segments[*].height_mm"),
    ]
    for (a, aid), (b, bid) in zip(levels, levels[1:]):
        if b <= a:
            raise ValueError("Non-increasing FFL dimension source")
        result.append(ElevationDimensionSource(f"{prefix}-ffl-{aid}-{bid}", facade.direction, "ffl_interval",
            (low, a), (low, b), (aid, bid), "dxf_composition.floors[*].level_z_mm"))
    return tuple(result)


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
                height, level = map(_source_dimension, raw)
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
    span_index: int | None = None


def elevation_storey_projection(
    facade: ElevationFacade, wall_heights: dict[str, float],
) -> tuple[tuple[ElevationSlabProfile, ...], tuple[str, ...]]:
    """Project sourced outer slab edges; never fill an unexplained junction."""
    floors = {str(floor.floor_id): floor for floor, _ in facade.walls}
    slabs = []
    gaps = set()
    slab_regions: dict[str, BaseGeometry] = {}
    for floor_id, floor in floors.items():
        thickness = floor.slab_thickness_mm
        if thickness is None or (not isinstance(thickness, bool) and thickness == 0):
            gaps.add(f"FLOOR_SLAB_SOURCE_MISSING:L{floor.floor_number}")
            continue
        if isinstance(thickness, bool) or not math.isfinite(thickness) or thickness < 0:
            raise ValueError(f"Elevation floor {floor_id} has invalid slab thickness")
        region = _floor_plate_region(floor)
        if region is not None:
            slab_regions[floor_id] = region
            intervals = []
            for ring, hole in elevation_region_rings(region):
                if not hole:
                    projected = [facade.project(point) for point in ring]
                    intervals.append((min(projected), max(projected)))
            for index, (left, right) in enumerate(_merge_intervals(intervals)):
                if right-left > MIN_RENDERABLE_OPENING_SPAN_MM:
                    slabs.append(ElevationSlabProfile(floor_id, floor.floor_number,
                        (left, floor.level_z_mm-thickness, right, floor.level_z_mm), index))
            continue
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
        slab_regions[floor_id] = Polygon(points)
        slabs.append(ElevationSlabProfile(floor_id, floor.floor_number,
            (left, floor.level_z_mm-thickness, right, floor.level_z_mm)))
    by_floor: dict[str, list[ElevationSlabProfile]] = {}
    for slab in slabs:
        by_floor.setdefault(slab.floor_id, []).append(slab)
    ordered = sorted(floors.values(), key=lambda row: row.level_z_mm)
    for lower, upper in zip(ordered, ordered[1:]):
        upper_slabs = by_floor.get(str(upper.floor_id), [])
        if not upper_slabs:
            continue
        for floor, wall in facade.walls:
            if floor.floor_id != lower.floor_id:
                continue
            start, end, *_ = wall_geometry(wall)
            left, right = sorted((facade.project(start), facade.project(end)))
            if not any(min(right, slab.bounds[2])-max(left, slab.bounds[0]) > MIN_RENDERABLE_OPENING_SPAN_MM
                       for slab in upper_slabs):
                continue
            face_axis = 1-facade.axis
            has_contact = False
            slab_region = slab_regions[str(upper.floor_id)]
            for upper_floor, upper_wall in facade.walls:
                if upper_floor.floor_id != upper.floor_id:
                    continue
                first, second, *_ = wall_geometry(upper_wall)
                upper_left, upper_right = sorted((facade.project(first), facade.project(second)))
                if (max(abs(point[face_axis]-start[face_axis]) for point in (first, second)) <= 1.0
                        and min(right, upper_right)-max(left, upper_left) > MIN_RENDERABLE_OPENING_SPAN_MM):
                    width = float(wall.get("thickness_mm") or 0.)
                    upper_width = float(upper_wall.get("thickness_mm") or 0.)
                    # Without a valid footprint, leave the possible mismatch
                    # open instead of treating unknown contact as a setback.
                    if (not slab_region.is_valid or not all(
                            math.isfinite(w) and w > 0 for w in (width, upper_width))):
                        has_contact = True
                        break
                    lower_strip = LineString((start, end)).buffer(width/2., cap_style=2)
                    upper_strip = LineString((first, second)).buffer(upper_width/2., cap_style=2)
                    if lower_strip.intersection(upper_strip).intersection(slab_region).area > 1e-6:
                        has_contact = True
                        break
            if not has_contact:
                continue  # A setback is not a same-plane wall/slab junction.
            top = lower.level_z_mm + wall_heights[str(wall["id"])]
            head = wall.get("wall_head_assembly")
            resolved = head is not None and head["upper_floor_id"] == str(upper.floor_id)
            if abs(top-upper_slabs[0].bounds[1]) > 1.0 and not resolved:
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
    region = _floor_plate_region(floor)
    if region is not None:
        for polygon in proposed_voids:
            void = Polygon(polygon)
            if not void.is_valid or region.intersection(void).area > 1e-6:
                raise ValueError("FLOOR_PLATE_SOURCE: section void differs from frozen floor profile")
        origin, destination = Vec2(start), Vec2(end)
        unit = (destination-origin).normalize()
        intervals = []
        for line in _line_parts(region.intersection(LineString([start, end]))):
            values = [(Vec2(point)-origin).dot(unit) for point in line.coords]
            left, right = min(values), max(values)
            if right-left > MIN_RENDERABLE_OPENING_SPAN_MM:
                intervals.append((left, right))
        return tuple((left, level-thickness, right, level) for left,right in _merge_intervals(intervals)), ()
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
    merged: list[tuple[float, float, float, float]] = []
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


def section_wall_head_bounds(
    assembly: dict[str, Any], start: Point, end: Point,
) -> tuple[tuple[float, float, float, float], ...]:
    """Slice the clipped joint polygon along the finite section line."""
    cut = LineString((start, end))
    footprint = shape(assembly["footprint_mm"])
    if not footprint.is_valid or footprint.is_empty or footprint.area <= 0:
        raise ValueError("Invalid section wall-head footprint")
    bottom, top = float(assembly["bottom_z_mm"]), float(assembly["top_z_mm"])
    if assembly["supports_gravity"] is not False or not math.isfinite(top - bottom) or top <= bottom:
        raise ValueError("Invalid section nonbearing wall-head elevations")
    origin = Vec2(start)
    direction = (Vec2(end) - origin).normalize()
    intervals = []
    for part in _line_parts(cut.intersection(footprint)):
        values = sorted((Vec2(point) - origin).dot(direction) for point in part.coords)
        if values[-1] - values[0] > MIN_RENDERABLE_OPENING_SPAN_MM:
            intervals.append((values[0], values[-1]))
    return tuple((left, bottom, right, top) for left, right in _merge_intervals(intervals))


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
            values = tuple(map(_source_dimension, raw))
            if not all(math.isfinite(v) for v in values) or values[4] <= 0 or values[5] <= 0:
                raise ValueError("invalid physical dimensions")
            a, b = (values[0], values[1]), (values[2], values[3])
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
            opening_raw = opening.get("sill_height_mm"), opening.get("height_mm")
            if any(isinstance(v, bool) for v in opening_raw):
                raise ValueError("boolean dimensions")
            sill, height = map(_source_dimension, opening_raw)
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
        for aperture_profile in openings:
            if aperture_profile.wall_id != identity or aperture_profile.cut_bounds is None:
                continue
            next_solids = []
            for left, bottom, right, top in solids:
                cut_left, cut_bottom, cut_right, cut_top = aperture_profile.cut_bounds
                cut_left, cut_bottom, cut_right, cut_top = (
                    max(cut_left, left), max(cut_bottom, bottom), min(cut_right, right), min(cut_top, top))
                if cut_right <= cut_left or cut_top <= cut_bottom:
                    next_solids.append((left, bottom, right, top))
                    continue
                # Partition material, not the void; no wall edges traverse the aperture.
                for box in ((left, bottom, cut_left, top), (cut_right, bottom, right, top),
                            (cut_left, bottom, cut_right, cut_bottom), (cut_left, cut_top, cut_right, top)):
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
        values = [_source_dimension(value) for value in raw]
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
