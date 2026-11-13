"""Preliminary electrical anchors on validated immutable stair access surfaces."""
from __future__ import annotations

from collections.abc import Mapping
import math
from typing import Any
import uuid

from shapely.geometry import Point, Polygon

from app.services.stair_surface_source import StairSurfaceError, validate_stair_surfaces


def _error(path: str) -> ValueError:
    return ValueError(f"ELECTRICAL_STAIR_SOURCE_NEEDS_DATA: {path}")


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool):
        raise _error(path)
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise _error(path) from exc
    if not math.isfinite(number):
        raise _error(path)
    return number


def _identity(value: Any, path: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise _error(path) from exc


def _floor_number(value: Any, path: str) -> int:
    if type(value) is not int or value < 1:
        raise _error(path)
    return value


def _rows(value: Any, path: str) -> list[dict[str, Any]]:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise _error(path)
    return value


def _landing_anchors(
    landing: Mapping[str, Any], *, rotation: int, separation: float,
) -> dict[str, Any]:
    vertices = [[_number(point[0], "landing x") / 1000, _number(point[1], "landing y") / 1000]
                for point in landing["vertices_mm"]]
    polygon = Polygon(vertices)
    centre = polygon.centroid
    if not polygon.is_valid or polygon.area <= 0 or not polygon.contains(centre):
        raise _error("landing interior")
    x_axis, y_axis = {
        0: ((1, 0), (0, 1)), 90: ((0, 1), (-1, 0)),
        180: ((-1, 0), (0, -1)), 270: ((0, -1), (1, 0)),
    }[rotation]
    root_two = math.sqrt(2)
    directions = ((1., 0.), (0., 1.), (-1., 0.), (0., -1.),
                  (1/root_two, 1/root_two), (-1/root_two, 1/root_two),
                  (-1/root_two, -1/root_two), (1/root_two, -1/root_two))
    for dx, dy in directions:
        point = Point(centre.x + separation * (dx*x_axis[0] + dy*y_axis[0]),
                      centre.y + separation * (dx*x_axis[1] + dy*y_axis[1]))
        distance = point.distance(centre)
        if polygon.contains(point) and distance > 0 and math.isclose(distance, separation, rel_tol=1e-9, abs_tol=0):
            return {"landing_id": landing["id"], "floor_level_m": _number(landing["level_mm"], "landing level") / 1000,
                    "landing_vertices_m": vertices,
                    "light_anchor_m": {"x_m": centre.x, "y_m": centre.y},
                    "switch_anchor_m": {"x_m": point.x, "y_m": point.y}}
    raise _error("landing switch anchor capacity")


def stair_lighting_groups(source: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, Any]]:
    """Return complete source groups, not sized circuits or installed wiring."""
    if not isinstance(source, dict) or source.get("schema") != "scaffold.electrical_spatial_source/1":
        raise _error("spatial source schema")
    if (not isinstance(policy, dict) or not isinstance(policy.get("profile_id"), str) or not policy["profile_id"].strip()
            or type(policy.get("lights_per_served_floor")) is not int
            or policy["lights_per_served_floor"] != 1 or policy.get("switch_topology") != "two_location"):
        raise _error("supported versioned stair lighting policy")
    separation = _number(policy.get("preliminary_switch_separation_m"), "switch separation")
    if separation <= 0:
        raise _error("switch separation must be positive")
    floors = _rows(source.get("floors"), "floor source rows")
    if not floors:
        raise _error("floor source empty")
    by_number: dict[int, dict[str, Any]] = {}
    identities: set[str] = set()
    for row in floors:
        number = _floor_number(row.get("floor_number"), "floor number")
        identity = _identity(row.get("id"), "floor id")
        if number in by_number or identity in identities:
            raise _error("duplicate floor identity/number")
        identities.add(identity)
        by_number[number] = row
    projects = {_identity(row.get("project_id"), "floor project") for row in floors}
    specs = {_identity(row.get("source_spec_id"), "floor spec") for row in floors}
    if len(projects) != 1 or len(specs) != 1:
        raise _error("mixed floor project/spec source")
    shafts = _rows(source.get("stair_shafts"), "stair shaft rows")
    groups: list[dict[str, Any]] = []
    shaft_ids: set[str] = set()
    physical_sources: set[tuple[Any, ...]] = set()
    for shaft in shafts:
        identity = _identity(shaft.get("id"), "stair shaft id")
        if identity in shaft_ids:
            raise _error("duplicate stair shaft id")
        shaft_ids.add(identity)
        bottom = _floor_number(shaft.get("bottom_floor_number"), "bottom floor number")
        top = _floor_number(shaft.get("top_floor_number"), "top floor number")
        if top != bottom + 1 or bottom not in by_number or top not in by_number:
            raise _error("two-location group requires actual adjacent served floors")
        served = [by_number[bottom], by_number[top]]
        if (_identity(shaft.get("floor_id"), "shaft origin floor") != _identity(served[0]["id"], "origin floor")
                or _identity(shaft.get("project_id"), "shaft project") not in projects
                or _identity(shaft.get("source_spec_id"), "shaft spec") not in specs):
            raise _error("shaft floor/project/spec conflict")
        checked_shaft = {**shaft, **{
            target: _number(shaft.get(key), f"shaft {key}") * 1000
            for target, key in (("x_mm", "x_m"), ("y_mm", "y_m"),
                                ("width_mm", "width_m"), ("length_mm", "length_m"))}}
        # Validate serialized topology/hash; never re-solve or fit a new stair.
        try:
            geometry = validate_stair_surfaces(
                checked_shaft, bottom_level_mm=_number(served[0].get("level_z_m"), "bottom floor level") * 1000,
                top_level_mm=_number(served[1].get("level_z_m"), "top floor level") * 1000,
            )
        except StairSurfaceError as exc:
            raise _error(f"shaft {identity}: {exc}") from exc
        if geometry is None:
            raise _error("actual stair surface source missing")
        locations = []
        for floor in served:
            level = _number(floor.get("level_z_m"), "served floor level")
            candidates = [row for row in geometry["landings"]
                          if row.get("role") == "floor_access" and math.isclose(
                              _number(row.get("level_mm"), "landing level"), level * 1000, rel_tol=0, abs_tol=.001)]
            if len(candidates) != 1:
                raise _error("unique actual floor-access landing required")
            locations.append({"floor_id": _identity(floor["id"], "served floor id"),
                              "floor_number": floor["floor_number"],
                              **_landing_anchors(candidates[0], rotation=int(_number(geometry["rotation_deg"], "rotation")),
                                                 separation=separation)})
        key = (served[0]["id"], served[1]["id"], tuple(
            (row["floor_level_m"], tuple(sorted(tuple(point) for point in row["landing_vertices_m"])))
            for row in locations))
        if key in physical_sources:
            raise _error("duplicate physical stair source")
        physical_sources.add(key)
        groups.append({
            "schema": "scaffold.stair_lighting_group/1", "stair_shaft_id": identity,
            "control_group_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"scaffold:stair-control:{identity}")),
            "owner_floor_id": _identity(served[0]["id"], "owner floor id"), "owner_floor_number": bottom,
            "served_floor_ids": [row["floor_id"] for row in locations], "floor_locations": locations,
            "light_quantity": len(locations), "switch_topology": "two_location",
            "stair_geometry_sha256": geometry["geometry_sha256"], "placement_policy_id": policy["profile_id"],
            "preliminary_switch_separation_m": separation, "source_status": "derived_preliminary",
            "photometry_status": "NEEDS_ENGINEER_INPUT", "host_wall_status": "needs_data",
            "mounting_height_status": "needs_data", "physical_clearance_status": "needs_data",
            "installed_wiring_status": "NEEDS_ENGINEER_INPUT", "requires_engineer_signoff": True,
        })
        label = shaft.get("shaft_label")
        if isinstance(label, str) and label.strip():
            groups[-1]["stair_label"] = label.strip()
    return sorted(groups, key=lambda row: (row["owner_floor_number"], row["stair_shaft_id"]))
