"""Preliminary site equipment anchors from immutable physical source geometry."""
from __future__ import annotations

import math
from typing import Any

from shapely import union_all
from shapely.geometry import LineString, Point, Polygon

from app.services.house_traits import has_template
from app.services.electrical_review import provision


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: {name}")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: {name}") from exc
    if not math.isfinite(number):
        raise ValueError(f"ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: {name}")
    return number


def _polygon(rows: list[dict[str, Any]], name: str) -> Polygon:
    orders = [row["vertex_order"] for row in rows]
    if len(rows) < 3 or len(set(orders)) != len(rows) or any(row.get("is_curved") or row.get("is_arc_midpoint") for row in rows):
        raise ValueError(f"ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: {name} ordered straight polygon")
    polygon = Polygon([(_number(row["x_m"], name), _number(row["y_m"], name))
                       for row in sorted(rows, key=lambda row: row["vertex_order"])])
    if not polygon.is_valid or polygon.area <= 0:
        raise ValueError(f"ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: {name} invalid polygon")
    return polygon


def site_equipment_locations(
    source: dict[str, Any], policy: dict[str, Any], *, quantity: int, pump_model: str | None = None,
) -> list[dict[str, Any]]:
    """Select distinct rear service anchors, never certify an installed clearance."""
    if source.get("schema") != "scaffold.electrical_spatial_source/1":
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: spatial source schema")
    offset = _number(policy.get("anchor_offset_m"), "anchor offset")
    types = policy.get("service_room_types")
    if (offset <= 0 or not isinstance(types, list) or not types
            or any(not isinstance(value, str) or not value for value in types)
            or not policy.get("profile_id")):
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: placement policy")
    floors = source.get("floors", [])
    if not floors or len({row["id"] for row in floors}) != len(floors):
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: floor source")
    ground = min(floors, key=lambda row: row["floor_number"])
    site_rows = sorted(source["site_boundary_vertices"], key=lambda row: row["vertex_order"])
    site = _polygon(site_rows, "site")
    frontage = [index for index, row in enumerate(site_rows) if row.get("properties", {}).get("is_road_frontage")]
    if len(frontage) != 1:
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: single source frontage")
    first, second = site_rows[frontage[0]], site_rows[(frontage[0] + 1) % len(site_rows)]
    midpoint = ((first["x_m"] + second["x_m"]) / 2, (first["y_m"] + second["y_m"]) / 2)
    dx, dy = second["x_m"] - first["x_m"], second["y_m"] - first["y_m"]
    length = math.hypot(dx, dy)
    if length <= 0:
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: zero frontage edge")
    direction = (-dy / length, dx / length)
    centre = site.representative_point()
    if (centre.x - midpoint[0]) * direction[0] + (centre.y - midpoint[1]) * direction[1] < 0:
        direction = (-direction[0], -direction[1])

    coverage: list[Polygon] = []
    service: list[tuple[str, Polygon]] = []
    boundary_ids: list[str] = []
    ground_rooms = [row for row in source["rooms"] if row["floor_id"] == ground["id"]]
    for room in sorted(ground_rooms, key=lambda row: row["id"]):
        vertices = [row for row in source["boundaries"] if row["room_id"] == room["id"]]
        if any(row["floor_id"] != ground["id"] for row in vertices):
            raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: mixed room/floor geometry")
        polygon = _polygon(vertices, f"room {room['id']}")
        coverage.append(polygon)
        boundary_ids.extend(row["id"] for row in vertices)
        if room["room_type"] in types:
            service.append((room["id"], polygon))
    if not service:
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: service room geometry")
    for wall in source["walls"]:
        if wall["floor_id"] == ground["id"]:
            thickness = _number(wall.get("thickness_m"), "wall thickness")
            if thickness <= 0:
                raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: wall thickness")
            coverage.append(LineString([(_number(wall["start_x_m"], "wall"), _number(wall["start_y_m"], "wall")),
                                        (_number(wall["end_x_m"], "wall"), _number(wall["end_y_m"], "wall"))]).buffer(thickness / 2))
    for shaft in source["stair_shafts"]:
        if shaft["bottom_floor_number"] <= ground["floor_number"] <= shaft["top_floor_number"]:
            geometry = shaft["properties"]["stair_geometry"]
            if geometry.get("units") != "mm" or geometry.get("schema") != "scaffold.stair_surface_source/1":
                raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: stair source units/schema")
            box = geometry["reservation_mm"]
            x, y, width, depth = (_number(box[key], f"stair {key}") / 1000 for key in ("x", "y", "width", "length"))
            if width <= 0 or depth <= 0:
                raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: stair reservation")
            coverage.append(Polygon([(x, y), (x + width, y), (x + width, y + depth), (x, y + depth)]))
    obstacles = union_all(coverage)
    # Interior holes are not exterior service space. This exclusion does not
    # turn the source coverage into an invented slab/building quantity.
    components = [obstacles] if obstacles.geom_type == "Polygon" else list(obstacles.geoms)
    exclusions = union_all([Polygon(component.exterior) for component in components])
    candidates = set()
    subdivisions = max(4, quantity * 2)
    for _identity, polygon in service:
        points = list(polygon.exterior.coords)
        for start, end in zip(points, points[1:]):
            dx, dy = end[0] - start[0], end[1] - start[1]
            length = math.hypot(dx, dy)
            if length <= 0:
                continue
            for index in range(1, subdivisions):
                for side in (-1, 1):
                    point = Point(round(start[0] + dx * index / subdivisions - side * dy / length * offset, 4),
                                  round(start[1] + dy * index / subdivisions + side * dx / length * offset, 4))
                    if site.contains(point) and not exclusions.covers(point):
                        candidates.add((point.x, point.y))
    pilot = source.get("pilot_layout") or {}
    template = has_template(pilot)
    mirrored = template and pilot.get("mirror_x") is True

    def rank(point: tuple[float, float]) -> tuple[float, float, tuple[float, float]]:
        # Rear distance stays site-relative. Break physical ties in template
        # coordinates so a mirrored wet core keeps the same service anchor.
        rear = (point[0] - midpoint[0]) * direction[0] + (point[1] - midpoint[1]) * direction[1]
        distance = min(Point(point).distance(polygon) for _identity, polygon in service)
        return (-round(rear, 8), round(distance, 8) if template else distance,
                (-point[0], point[1]) if mirrored else point)

    ordered = sorted(candidates, key=rank)
    selected: list[tuple[float, float]] = []
    for point in ordered:
        if all(math.dist(point, other) >= offset for other in selected):
            selected.append(point)
            if len(selected) == quantity:
                break
    if len(selected) != quantity:
        raise ValueError("ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: exterior anchor capacity")
    selection = provision("pump") if pump_model is None else {
        "equipment_model": pump_model, "provision_status": "PROVISIONAL_MODEL",
        "provision_reason": f"เลือกรุ่น {pump_model} จากอัตราไหลและเฮดแล้ว ระดับแท่นยึดขึ้นกับระดับพื้นที่ติดตั้งจริง",
    }
    return [{"schema": "scaffold.electrical_equipment_location/1", "owner_kind": "site",
             "floor_id": ground["id"], "floor_number": ground["floor_number"],
             "x_m": point[0], "y_m": point[1], "device_index": index,
             "source_status": "derived_preliminary", "placement_policy": dict(policy),
             "service_room_ids": sorted(identity for identity, _polygon in service),
             "source_boundary_ids": sorted(boundary_ids),
             "source_site_vertex_ids": sorted(row["id"] for row in site_rows),
             "physical_clearance_status": "needs_data", "physical_route_status": "needs_data",
             "mounting_height_status": "needs_data", **selection, "requires_engineer_signoff": True}
            for index, point in enumerate(selected, start=1)]
