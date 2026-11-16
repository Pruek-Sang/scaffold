"""Explicit source-bound roof drainage PLAN geometry, not hydraulic design.

No outlets, pipe sizes, flow paths, rainfall or capacities are synthesized.
The optional contract lives in the existing immutable roof properties JSON.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
from typing import Any, NoReturn

from shapely.geometry import LineString, Point, Polygon

from app.services.generators.geometry_loader import validate_frozen_roof_geometry


SCHEMA = "scaffold.roof_drainage_layout/1"
PLAN_SCOPE = "plan_geometry_not_hydraulic_approval"
GEOMETRY_EPSILON_MM = 1e-6
SOURCE_STATUSES = frozenset({
    "explicit_design_input", "derived_preliminary", "preliminary", "verified", "engineer_verified",
})
Point2 = tuple[float, float]


@dataclass(frozen=True)
class RoofGutter:
    id: str
    points_mm: tuple[Point2, ...]


@dataclass(frozen=True)
class RoofOutlet:
    id: str
    gutter_id: str
    position_mm: Point2
    diameter_mm: float


@dataclass(frozen=True)
class RoofFlowPath:
    id: str
    roof_face_id: str
    gutter_id: str
    outlet_id: str
    points_mm: tuple[Point2, ...]


@dataclass(frozen=True)
class RoofDrainageLayout:
    roof_plane_id: str
    roof_geometry_sha256: str
    source_status: str
    source_path: str
    layout_sha256: str
    gutters: tuple[RoofGutter, ...]
    outlets: tuple[RoofOutlet, ...]
    flow_paths: tuple[RoofFlowPath, ...]


def validate_roof_drainage_layout(plane: dict[str, Any]) -> RoofDrainageLayout | None:
    """Validate a complete supplied plan layout, preserving missing-source gaps.

    Version 1 supports one declared flow path per roof face. It does not model
    split catchments or establish vertical discharge, gutter levels or sizing.
    """
    properties = plane.get("properties")
    if not isinstance(properties, dict) or "drainage_layout" not in properties:
        return None
    plane_id = str(plane.get("id") or "<missing>")

    def fail(path: str, reason: str) -> NoReturn:
        raise ValueError(f"ROOF_DRAINAGE_SOURCE:{plane_id}:properties.drainage_layout.{path}: {reason}")

    def mapping(value: Any, path: str) -> dict[str, Any]:
        if not isinstance(value, dict):
            fail(path, "expected a mapping")
        return value

    def identity(value: Any, path: str) -> str:
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            fail(path, "expected a nonempty source identity")
        if any(character in value for character in "\r\n=") or len(value.encode("utf-8")) > 160:
            fail(path, "invalid CAD source identity")
        return value

    def positive(value: Any, path: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            fail(path, "expected a finite positive number in mm")
        return float(value)

    def point(value: Any, path: str) -> Point2:
        if not isinstance(value, (list, tuple)) or len(value) != 2 or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value
        ):
            fail(path, "expected two finite mm coordinates")
        return float(value[0]), float(value[1])

    def points(value: Any, path: str) -> tuple[Point2, ...]:
        if not isinstance(value, (list, tuple)) or len(value) < 2:
            fail(path, "expected at least two source points")
        result = tuple(point(v, f"{path}[{i}]") for i, v in enumerate(value))
        if any(math.dist(a, b) <= GEOMETRY_EPSILON_MM for a, b in zip(result, result[1:])):
            fail(path, "zero-length segment")
        if not LineString(result).is_simple:
            fail(path, "self-intersecting path")
        return result

    def rows(key: str) -> list[dict[str, Any]]:
        values = raw.get(key)
        if not isinstance(values, list) or not values:
            fail(key, "expected nonempty source inventory")
        result = [mapping(value, f"{key}[{i}]") for i, value in enumerate(values)]
        ids = [identity(row.get("id"), f"{key}[{i}].id") for i, row in enumerate(result)]
        if len(ids) != len(set(ids)):
            fail(key+".id", "duplicate source identity")
        return result

    raw = mapping(properties["drainage_layout"], "drainage_layout")
    if raw.get("schema") != SCHEMA:
        fail("schema", "unsupported layout schema")
    if raw.get("units") != "mm":
        fail("units", "layout coordinates and diameter must explicitly use mm")
    if plane_id == "<missing>" or raw.get("roof_plane_id") != plane_id:
        fail("roof_plane_id", "layout is not bound to this source roof")
    try:
        solved = validate_frozen_roof_geometry(properties.get("solved_geometry"), plane.get("vertices", []))
    except (ValueError, KeyError, TypeError) as exc:
        fail("roof_geometry_sha256", f"invalid frozen roof binding: {exc}")
    if raw.get("roof_geometry_sha256") != solved["geometry_sha256"]:
        fail("roof_geometry_sha256", "layout is bound to different frozen roof geometry")
    status = raw.get("source_status")
    if not isinstance(status, str) or status not in SOURCE_STATUSES:
        fail("source_status", "unresolved or unsupported source status")
    reference = mapping(raw.get("source_ref"), "source_ref")
    if reference.get("source_id") != plane_id or reference.get("source_path") != "properties.drainage_layout":
        fail("source_ref", "provenance must identify the actual roof property")

    eaves = [LineString([p[:2] for p in edge]) for edge in solved["eaves"]]
    gutters = tuple(RoofGutter(row["id"], points(row.get("points_mm"), f"gutters[{i}].points_mm"))
                    for i, row in enumerate(rows("gutters")))
    gutter_lines = {gutter.id: LineString(gutter.points_mm) for gutter in gutters}
    for i, gutter in enumerate(gutters):
        line = gutter_lines[gutter.id]
        if not any(edge.buffer(GEOMETRY_EPSILON_MM).covers(line) for edge in eaves):
            fail(f"gutters[{i}].points_mm", "gutter does not follow a real source eave")
        if any(line.intersection(gutter_lines[earlier.id]).length > GEOMETRY_EPSILON_MM for earlier in gutters[:i]):
            fail(f"gutters[{i}]", "overlapping gutter source geometry")

    outlets_list = []
    for i, row in enumerate(rows("outlets")):
        path = f"outlets[{i}]"
        gutter_id = identity(row.get("gutter_id"), path+".gutter_id")
        if gutter_id not in gutter_lines:
            fail(path+".gutter_id", "unknown gutter")
        position = point(row.get("position_mm"), path+".position_mm")
        if gutter_lines[gutter_id].distance(Point(position)) > GEOMETRY_EPSILON_MM:
            fail(path+".position_mm", "outlet is not on its source gutter")
        diameter = positive(row.get("diameter_mm"), path+".diameter_mm")
        outlets_list.append(RoofOutlet(row["id"], gutter_id, position, diameter))
    outlets = tuple(outlets_list)
    # Legacy and explicit sources must agree;document type cannot choose truth.
    for path, legacy, keys, factor in (
        ("legacy.downspout_positions", plane.get("downspout_positions", []), ("x_mm", "y_mm"), 1.),
        ("legacy.properties.downspout_positions", properties.get("downspout_positions", []), ("x_m", "y_m"), 1000.),
    ):
        if not isinstance(legacy, list):
            fail(path, "expected legacy outlet inventory")
        if not legacy:
            continue
        unmatched = [outlet.position_mm for outlet in outlets]
        for index, row in enumerate(legacy):
            item = mapping(row, f"{path}[{index}]")
            coordinate = point([item.get(key) for key in keys], f"{path}[{index}]")
            coordinate = coordinate[0]*factor, coordinate[1]*factor
            match = next((i for i,value in enumerate(unmatched)
                          if math.dist(value,coordinate) <= GEOMETRY_EPSILON_MM), None)
            if match is None:
                fail(path, "legacy outlet conflicts with explicit layout")
            unmatched.pop(match)
        if unmatched:
            fail(path, "legacy outlet inventory differs from explicit layout")
    outlet_by_id = {outlet.id: outlet for outlet in outlets}
    face_by_id = {str(face["id"]): face for face in solved["faces"]}
    flows_list = []
    seen_faces: set[str] = set()
    for i, row in enumerate(rows("flow_paths")):
        path = f"flow_paths[{i}]"
        face_id = identity(row.get("roof_face_id"), path+".roof_face_id")
        if face_id not in face_by_id or face_id in seen_faces:
            fail(path+".roof_face_id", "unknown or repeated roof face")
        seen_faces.add(face_id)
        gutter_id = identity(row.get("gutter_id"), path+".gutter_id")
        outlet_id = identity(row.get("outlet_id"), path+".outlet_id")
        if outlet_id not in outlet_by_id:
            fail(path+".outlet_id", "unknown source outlet")
        outlet = outlet_by_id[outlet_id]
        if gutter_id != outlet.gutter_id:
            fail(path+".gutter_id", "flow and outlet reference different gutters")
        coordinates = points(row.get("points_mm"), path+".points_mm")
        if math.dist(coordinates[-1], outlet.position_mm) > GEOMETRY_EPSILON_MM:
            fail(path+".points_mm", "flow does not terminate at its own outlet")
        face = face_by_id[face_id]
        shape = Polygon([p[:2] for p in face["vertices_mm"]])
        if not shape.buffer(GEOMETRY_EPSILON_MM).covers(LineString(coordinates)):
            fail(path+".points_mm", "flow leaves the source face")
        fall_x, fall_y = face["fall_direction_xy"]
        if any((b[0]-a[0])*fall_x + (b[1]-a[1])*fall_y < -GEOMETRY_EPSILON_MM
               for a, b in zip(coordinates, coordinates[1:])):
            fail(path+".points_mm", "flow travels uphill against source fall direction")
        if shape.boundary.distance(Point(coordinates[0])) <= GEOMETRY_EPSILON_MM:
            fail(path+".points_mm", "flow must begin within its source face")
        if not shape.boundary.buffer(GEOMETRY_EPSILON_MM).covers(gutter_lines[gutter_id]):
            fail(path+".gutter_id", "gutter is not on the referenced face boundary")
        flows_list.append(RoofFlowPath(row["id"], face_id, gutter_id, outlet_id, coordinates))
    flows = tuple(flows_list)
    if seen_faces != set(face_by_id):
        fail("flow_paths", "not every actual roof face has a source flow path")
    if {flow.outlet_id for flow in flows} != set(outlet_by_id):
        fail("outlets", "source inventory contains unreferenced outlets")
    if {flow.gutter_id for flow in flows} != set(gutter_lines):
        fail("gutters", "source inventory contains unreferenced gutters")
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    return RoofDrainageLayout(plane_id, solved["geometry_sha256"], status,
        "properties.drainage_layout", digest, gutters, outlets, flows)
