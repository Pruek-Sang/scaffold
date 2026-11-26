"""Explicit roof member geometry; never a bearing or structural check."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable, Sequence
import hashlib
import json
import math
from typing import Any, NoReturn

from shapely import get_coordinates
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from app.services.generators.geometry_loader import validate_frozen_roof_geometry

SCHEMA = "scaffold.roof_structure_layout/1"
SOURCE_PATH = "properties.structure_layout"
ROOF_MEMBER_AXIS = "ROOF_MEMBER_AXIS"
AXIS_TOLERANCE_MM = 1e-6
Point3 = tuple[float, float, float]
Point2 = tuple[float, float]
Axis2 = tuple[Point2, Point2]
ELEVATION_AXIS_MARKER = "ELEVATION_ROOF_MEMBER_AXIS"
ELEVATION_AXIS_LEGEND = "ROOF MEMBER AXES - HIDDEN REFERENCE"
ELEVATION_AXIS_GRAY = .18
SECTION_AXIS_MARKER = "SECTION_ROOF_MEMBER_AXIS"
SECTION_AXIS_LEGEND = "ROOF MEMBERS: CUT AXES ONLY; SECTIONS AND BEARINGS UNVERIFIED"


@dataclass(frozen=True)
class RoofMemberAxis:
    id: str
    start_mm: Point3
    end_mm: Point3
    width_mm: float
    depth_mm: float
    material: str
    evidence_ref: str


@dataclass(frozen=True)
class RoofStructureLayout:
    roof_plane_id: str
    roof_geometry_sha256: str
    layout_sha256: str
    members: tuple[RoofMemberAxis, ...]


def project_roof_member_elevation(
    member: RoofMemberAxis, horizontal: Callable[[Sequence[float]], float],
) -> Axis2 | None:
    """Project a reference axis, omitting an end-on point from elevations."""
    a = (horizontal(member.start_mm), member.start_mm[2])
    b = (horizontal(member.end_mm), member.end_mm[2])
    return (a, b) if math.dist(a, b) > AXIS_TOLERANCE_MM else None


def cut_roof_member_axis(member: RoofMemberAxis, start: Point2, end: Point2) -> Axis2 | None:
    """Project the finite vertical cut of an axis; a crossing is a point."""
    length = math.dist(start, end)
    if length <= AXIS_TOLERANCE_MM:
        raise ValueError("Roof member section requires measurable length")
    ux, uy = ((end[i]-start[i])/length for i in (0, 1))

    def stations(point: Point3) -> tuple[float, float]:
        x, y = point[0]-start[0], point[1]-start[1]
        distance = ux*y-uy*x
        return ux*x+uy*y, 0. if abs(distance) <= AXIS_TOLERANCE_MM else distance

    (t0, d0), (t1, d1) = stations(member.start_mm), stations(member.end_mm)
    z0, z1 = member.start_mm[2], member.end_mm[2]
    if d0 == d1 == 0.:
        left, right = max(0., min(t0, t1)), min(length, max(t0, t1))
        if right < left or abs(t1-t0) <= AXIS_TOLERANCE_MM:
            return None
        return (left, z0+(left-t0)/(t1-t0)*(z1-z0)), (right, z0+(right-t0)/(t1-t0)*(z1-z0))
    if d0 > 0. and d1 > 0. or d0 < 0. and d1 < 0.:
        return None
    ratio = d0/(d0-d1)
    station = t0 + ratio*(t1-t0)
    if station < -AXIS_TOLERANCE_MM or station > length+AXIS_TOLERANCE_MM:
        return None
    at = min(length, max(0., station)), z0+ratio*(z1-z0)
    return at, at


def validate_roof_structure_layout(plane: dict[str, Any]) -> RoofStructureLayout | None:
    """Validate nonvertical, supplied 3D member axes against frozen roof faces.

    This does not check section solids, support/contact, or capacity.
    """
    props = plane.get("properties")
    if not isinstance(props, dict) or "structure_layout" not in props:
        return None
    roof_id = str(plane.get("id") or "")

    def fail(field: str, reason: str) -> NoReturn:
        raise ValueError(f"ROOF_MEMBER_SOURCE:{roof_id}:{SOURCE_PATH}.{field}: {reason}")

    def number(value: object, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (float, int)):
            fail(field, "expected a finite number in mm")
        try:
            result = float(value)
        except OverflowError:
            fail(field, "expected a finite number in mm")
        if not math.isfinite(result):
            fail(field, "expected a finite number in mm")
        return result

    def point(value: object, field: str) -> Point3:
        if not isinstance(value, (list, tuple)) or len(value) != 3:
            fail(field, "expected exactly three XYZ coordinates")
        return number(value[0], field), number(value[1], field), number(value[2], field)

    def text(value: object, field: str) -> str:
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            fail(field, "expected nonempty source text")
        if any(ord(character) < 32 for character in value):
            fail(field, "control character in source text")
        return value

    raw = props["structure_layout"]
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        fail("schema", "unsupported member axis schema")
    if raw.get("units") != "mm":
        fail("units", "axis and section dimensions must use mm")
    if not roof_id or raw.get("roof_plane_id") != roof_id:
        fail("roof_plane_id", "layout must refer to this roof")
    reference = raw.get("source_ref")
    if (not isinstance(reference, dict) or reference.get("source_id") != roof_id
            or reference.get("source_path") != SOURCE_PATH):
        fail("source_ref", "expected exact roof owner and property")
    try:
        solved = validate_frozen_roof_geometry(props.get("solved_geometry"), plane.get("vertices", []))
    except (KeyError, TypeError, ValueError) as exc:
        fail("roof_geometry_sha256", f"invalid frozen geometry: {exc}")
    if raw.get("roof_geometry_sha256") != solved["geometry_sha256"]:
        fail("roof_geometry_sha256", "structure layout refers to different frozen geometry")

    rows = raw.get("members")
    if not isinstance(rows, list) or not rows:
        fail("members", "expected nonempty member inventory")
    footprint = Polygon([v[:2] for v in solved["boundary_mm"]])
    faces = [(Polygon([v[:2] for v in face["vertices_mm"]]),
              face["vertices_mm"][0], face["normal"]) for face in solved["faces"]]
    members: dict[str, RoofMemberAxis] = {}
    for index, row in enumerate(rows):
        field = f"members[{index}]"
        if not isinstance(row, dict):
            fail(field, "expected member mapping")
        identity = text(row.get("id"), field+".id")
        if identity in members or "=" in identity or len(identity.encode("utf-8")) > 160:
            fail(field+".id", "invalid or duplicate member identity")
        axis = row.get("axis_mm")
        if not isinstance(axis, list) or len(axis) != 2:
            fail(field+".axis_mm", "expected two XYZ endpoints")
        start, end = (point(raw_point, field+".axis_mm") for raw_point in axis)
        line = LineString((start[:2], end[:2]))
        if line.length <= AXIS_TOLERANCE_MM or not footprint.buffer(AXIS_TOLERANCE_MM).covers(line):
            fail(field+".axis_mm", "member needs a nonzero plan axis inside the roof")
        # The signed height to each planar surface is affine along the member.
        # Check the endpoints of every clipped face segment, not just the eaves.
        pieces = []
        for polygon, origin, normal in faces:
            clipped = line.intersection(polygon)
            pieces.append(clipped)
            for x, y in get_coordinates(clipped):
                fraction = line.project(Point(x, y)) / line.length
                z = start[2] + fraction*(end[2]-start[2])
                height = (normal[0]*(x-origin[0]) + normal[1]*(y-origin[1])) / normal[2]
                if z + height > origin[2] + AXIS_TOLERANCE_MM:
                    fail(field+".axis_mm", "axis lies above the frozen roof surface")
        if unary_union(pieces).length < line.length - AXIS_TOLERANCE_MM:
            fail(field+".axis_mm", "axis lacks frozen face coverage")
        width = number(row.get("width_mm"), field+".width_mm")
        depth = number(row.get("depth_mm"), field+".depth_mm")
        if width <= 0 or depth <= 0:
            fail(field+(".width_mm" if width <= 0 else ".depth_mm"), "expected positive section dimension")
        members[identity] = RoofMemberAxis(identity, start, end, width, depth,
            text(row.get("material"), field+".material"), text(row.get("evidence_ref"), field+".evidence_ref"))
    try:
        layout_hash = hashlib.sha256(
            json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
    except (TypeError, ValueError) as exc:
        fail("members", f"noncanonical member source: {exc}")
    return RoofStructureLayout(roof_id, solved["geometry_sha256"], layout_hash, tuple(members.values()))
