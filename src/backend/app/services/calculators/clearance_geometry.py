"""Clear heights over finished floors, shared by the vehicle route and the room ceilings.

All coordinates are project WCS millimetres. Comparisons use the measured value before
rounding. A result never says PASS when part of its source is absent.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import math
from typing import Any
import uuid

from shapely import get_coordinates, get_parts, set_precision
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

VEHICLE_CLEAR_MM = 2600.0
VEHICLE_BEAM_RESERVATION_MM = 600.0
# Room for one conduit between the beam and its board: the envelope and gap of conduit_detour.
BEAM_LINING_GAP_MM = 40.0
MINIMUM_DROP_HEIGHT_MM = 2100.0
_AREA_TOLERANCE_MM2 = 1.0
_LEVEL_TOLERANCE_MM = 1e-6


class ClearanceSourceError(ValueError):
    """A source row is missing, ambiguous or belongs to another run, floor or room."""


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} is not a finite number")
    return float(value)


def _polygon(points: Any, field: str) -> Polygon:
    if not isinstance(points, (list, tuple)) or len(points) < 3:
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} has no outline")
    shape = Polygon([(_number(p[0], field), _number(p[1], field)) for p in points])
    if not shape.is_valid or shape.area <= _AREA_TOLERANCE_MM2:
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} outline is invalid")
    return shape


def _surface(points: Any, field: str) -> tuple[float, float, float]:
    """Return z = a + b*x + c*y for a level floor or a straight ramp."""
    rows = [tuple(_number(v, field) for v in point) for point in points or ()]
    if len(rows) < 3 or any(len(row) != 3 for row in rows):
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} needs three finished floor points")
    x0, y0, z0 = rows[0]
    best: tuple[float, float, float] | None = None
    largest = 0.0
    for i, (x1, y1, z1) in enumerate(rows[1:], 1):
        for x2, y2, z2 in rows[i + 1:]:
            det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(det) > abs(largest):
                largest = det
                b = ((z1 - z0) * (y2 - y0) - (z2 - z0) * (y1 - y0)) / det
                c = ((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / det
                best = (z0 - b * x0 - c * y0, b, c)
    if best is None or abs(largest) < 1.0:
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} floor points are collinear")
    if any(abs(best[0] + best[1] * x + best[2] * y - z) > 0.01 for x, y, z in rows):
        raise ClearanceSourceError(f"CLEARANCE_SOURCE: {field} floor points are not on one plane")
    return best


Plane = tuple[float, float, float]
# One plane, or the higher of the side and lower end of an inclined pipe.
Underside = Plane | tuple[Plane, Plane]


def _obstacle_shape(row: Mapping[str, Any]) -> tuple[BaseGeometry, Underside]:
    """Footprint and underside of a level body or a straight pipe.

    A sloped pipe has flat ends normal to its axis. The lower envelope on the
    projected axis is the higher of the lowest generator (r / cos(theta) below
    the axis) and the lower end face. Extending this across the full square-ended
    buffer is conservative where only part of the pipe overlaps the floor.
    """
    label = f"obstacle {row.get('id')}"
    if "point_mm" in row:
        from shapely.geometry import Point

        x, y, z = (_number(v, label) for v in row["point_mm"])
        return Point(x, y), (z, 0., 0.)
    if "axis_mm" in row:
        start, end = ([_number(v, label) for v in point] for point in row["axis_mm"])
        radius = _number(row.get("outer_diameter_mm"), label) / 2
        if radius <= 0:
            raise ClearanceSourceError(f"CLEARANCE_SOURCE: {label} has no diameter")
        dx, dy = end[0] - start[0], end[1] - start[1]
        run = dx * dx + dy * dy  # squared plan length, mm2
        if run == 0:
            # Only a vertical riser has a level end face at the lower axis endpoint.
            bottom_z = min(start[2], end[2])
            return box(start[0] - radius, start[1] - radius, start[0] + radius, start[1] + radius), (bottom_z, 0., 0.)
        footprint = LineString([start[:2], end[:2]]).buffer(radius, cap_style="square")
        rise = end[2] - start[2]
        slope = rise / run
        axis = (start[2] - slope * (dx * start[0] + dy * start[1]), slope * dx, slope * dy)
        if rise == 0:
            return footprint, (axis[0] - radius, axis[1], axis[2])
        plan = math.sqrt(run)
        side = (axis[0] - radius * math.hypot(plan, rise) / plan, axis[1], axis[2])
        # At the lower end, (Q - low) dot (dx, dy, rise) = 0. The pipe is above it.
        low = end if rise < 0 else start
        bx, by = -dx / rise, -dy / rise
        face = (low[2] - bx * low[0] - by * low[1], bx, by)
        return footprint, (side, face)
    bottom = _number(row.get("bottom_z_mm"), label)
    polygon = _polygon(row.get("polygon_mm"), label)
    if row.get("holes_mm"):
        polygon = Polygon(polygon.exterior.coords, row["holes_mm"])
        if not polygon.is_valid:
            raise ClearanceSourceError(f"CLEARANCE_SOURCE: {label} has invalid voids")
    return polygon, (bottom, 0.0, 0.0)


def _lowest(region: BaseGeometry, upper: Underside, lower: Plane,
            ) -> tuple[float, tuple[float, float, float]]:
    """Smallest distance from a floor plane up to an underside made of the highest of its planes.

    Over each linear piece the minimum lies on the piece boundary, so it is at a vertex of
    the shared region or where a crease between two planes crosses the region boundary.
    """
    points = [(float(x), float(y)) for x, y in get_coordinates(region)]
    planes: tuple[Plane, ...]
    if len(upper) == 3:
        planes = (upper,)
    else:
        planes = upper
        side, face = upper
        c0, cx, cy = (side[j] - face[j] for j in range(3))
        minx, miny, maxx, maxy = region.bounds
        # The side and end face have opposite gradients. Solve for the coordinate
        # with the larger coefficient and clip the crease to all parts of the region.
        if abs(cx) >= abs(cy):
            ends = [(-(c0 + cy * y) / cx, y) for y in (miny - 1, maxy + 1)]
        else:
            ends = [(x, -(c0 + cx * x) / cy) for x in (minx - 1, maxx + 1)]
        crossing = LineString(ends).intersection(region)
        points.extend((float(x), float(y)) for x, y in get_coordinates(crossing))
    best: tuple[float, tuple[float, float, float]] | None = None
    for x, y in points:
        z = max(p[0] + p[1] * x + p[2] * y for p in planes)
        gap = float(z - (lower[0] + lower[1] * x + lower[2] * y))
        if best is None or gap < best[0]:
            best = gap, (float(x), float(y), float(z))
    assert best is not None
    return best


def stair_headroom(
    stair: Mapping[str, Any], obstacles: Iterable[Mapping[str, Any]], *, run_id: str, shaft_id: str,
) -> dict[str, Any]:
    """Measure over entire tread and landing polygons, including their corners."""
    required = _number(stair["headroom"]["minimum_mm"], "stair headroom")
    walks = [*stair["landings"], *(t for flight in stair["flights"] for t in flight["treads"])]
    parts = []
    plane: Underside
    seen: set[str] = set()
    for row in obstacles:
        identity = str(row.get("id") or "")
        if not identity or identity in seen or str(row.get("run_id")) != run_id:
            raise ClearanceSourceError(f"Stair {shaft_id} run {run_id} invalid overhead source {identity}")
        seen.add(identity)
        if "underside_mm" in row:
            footprint = _polygon(row["underside_mm"], identity)
            plane = _surface(row["underside_mm"], identity)
        else:
            footprint, plane = _obstacle_shape(row)
        parts.append((row, footprint, plane))
    covered = unary_union([region for row, region, _ in parts if row["kind"] == "roof"])
    gaps = []
    if not walks or len(walks) != stair["riser_count"] + 1 or len({w["id"] for w in walks}) != len(walks):
        gaps.append("STAIR_SURFACES_INCOMPLETE")
    results: list[dict[str, Any]] = []
    for walk in walks:
        name = walk["id"]
        area = _polygon(walk["vertices_mm"], name)
        floor = _surface(walk["vertices_mm"], name)
        if area.difference(covered).area > 1e-6:
            gaps.append(f"STAIR_ROOF_COVERAGE:{name}")
        hits: list[dict[str, Any]] = []
        for obstacle, region, plane in parts:
            # The supporting floor, its downstand beams and its linings are not overhead at the top landing.
            if floor[0] >= obstacle.get("top_z_mm", math.inf):
                continue
            contact = area.intersection(region)
            if contact.area <= 1e-6:
                continue
            distance, xyz = _lowest(contact, plane, floor)
            hits.append({"surface_id": name, "obstacle_id": obstacle["id"], "kind": obstacle["kind"],
                         "clear_mm": distance, "xyz_mm": list(xyz)})
        if hits:
            results.append(min(hits, key=lambda item: item["clear_mm"]))
        else:
            gaps.append(f"STAIR_OVERHEAD_MISSING:{name}")
    low = min(results, key=lambda item: item["clear_mm"], default=None)
    failed = low is not None and low["clear_mm"] < required
    return {"schema": "scaffold.stair_headroom/1", "shaft_id": shaft_id, "run_id": run_id,
            "geometry_sha256": stair["geometry_sha256"], "minimum_mm": required, "surfaces": results,
            "measured_mm": low["clear_mm"] if low else None, "lowest": low, "gaps": gaps,
            "status": "FAIL" if failed else "NEEDS_DATA" if gaps else "PASS"}


def check_vehicle_route(
    route: Mapping[str, Any] | None, obstacles: Iterable[Mapping[str, Any]], *,
    required_mm: float = VEHICLE_CLEAR_MM, required_kinds: Iterable[str] = (), run_id: str | None = None,
) -> dict[str, Any]:
    """Measure from each finished floor patch to every body over the whole route."""
    result: dict[str, Any] = {
        "schema": "scaffold.vehicle_clearance/1", "required_mm": required_mm, "minimum_mm": None,
        "lowest": None, "failures": [], "gaps": [], "obstacle_count": 0, "status": "NEEDS_DATA",
    }
    gaps: list[str] = result["gaps"]
    segments = list((route or {}).get("segments") or [])
    owner = run_id if run_id is not None else (route or {}).get("run_id")
    if not route or not segments:
        gaps.append("VEHICLE_ROUTE_MISSING")
        return result
    if not owner or str(route.get("run_id")) != str(owner):
        gaps.append("VEHICLE_ROUTE_RUN_MISMATCH")
        return result
    shapes: list[tuple[dict[str, Any], Polygon, tuple[float, float, float]]] = []
    segment_ids: set[str] = set()
    for segment in segments:
        if (not isinstance(segment, Mapping) or not segment.get("id") or not segment.get("kind")
                or str(segment["id"]) in segment_ids):
            gaps.append("VEHICLE_ROUTE_SEGMENT_INVALID")
            continue
        segment_ids.add(str(segment["id"]))
        try:
            shapes.append((dict(segment), _polygon(segment.get("polygon_mm"), f"route {segment.get('id')}"),
                           _surface(segment.get("surface_mm"), f"route {segment.get('id')}")))
        except ClearanceSourceError as error:
            gaps.append(str(error))
    kinds = {row["kind"] for row, _, _ in shapes}
    gaps.extend(f"VEHICLE_ROUTE_SEGMENT_MISSING:{kind}" for kind in ("bay", "portal", "approach") if kind not in kinds)
    joined = unary_union([shape.buffer(1e-6, join_style="mitre") for _, shape, _ in shapes])
    if shapes and joined.geom_type != "Polygon":
        gaps.append("VEHICLE_ROUTE_NOT_CONTINUOUS")

    seen: set[str] = set()
    found: set[str] = set()
    minimum: float | None = None
    for row in obstacles:
        identity = str(row.get("id") or "")
        if not identity or identity in seen:
            raise ClearanceSourceError(f"CLEARANCE_SOURCE: missing or duplicate obstacle ID {identity!r}")
        seen.add(identity)
        if str(row.get("run_id") or "") != str(owner):
            raise ClearanceSourceError(f"CLEARANCE_SOURCE: obstacle {identity} belongs to another run")
        footprint, underside = _obstacle_shape(row)
        worst: dict[str, Any] | None = None
        for segment, shape, surface in shapes:
            shared = shape.intersection(footprint)
            if shared.is_empty or (shared.area <= _AREA_TOLERANCE_MM2 and "point_mm" not in row):
                continue
            if "axis_mm" in row:
                # A buried leg below the entire finished patch is not an overhead obstruction.
                high = max(v[2] for v in row["axis_mm"]) + row["outer_diameter_mm"] / 2
                if high < min(surface[0] + surface[1] * x + surface[2] * y for x, y in get_coordinates(shared)):
                    continue
            gap, point = _lowest(shared, underside, surface)
            if worst is None or gap < worst["clear_mm"]:
                worst = {"obstacle_id": identity, "kind": str(row.get("kind")), "code": row.get("code"),
                         "segment_id": segment["id"], "clear_mm": gap, "xyz_mm": list(point)}
        if worst is None:
            continue
        found.add(str(row.get("kind")))
        if minimum is None or worst["clear_mm"] < minimum:
            minimum, result["lowest"] = worst["clear_mm"], worst
        if worst["clear_mm"] < required_mm:
            result["failures"].append({**worst, "missing_mm": required_mm - worst["clear_mm"]})
    result["obstacle_count"] = len(seen)
    result["minimum_mm"] = minimum
    gaps.extend(f"VEHICLE_OVERHEAD_MISSING:{kind}" for kind in sorted(set(required_kinds) - found))
    if minimum is None:
        gaps.append("VEHICLE_OVERHEAD_MISSING")
    result["failures"].sort(key=lambda row: (row["clear_mm"], row["obstacle_id"]))
    result["status"] = "FAIL" if result["failures"] else "NEEDS_DATA" if gaps else "PASS"
    return result


def _level(polygon: Any, z: float) -> list[list[float]]:
    return [[float(x), float(y), z] for x, y in list(polygon.exterior.coords)[:-1]]


def _ring_coords(ring: Any) -> list[list[float]]:
    return [[float(x), float(y)] for x, y in list(ring.coords)[:-1]]


def _ring(polygon: Any) -> list[list[float]]:
    return _ring_coords(polygon.exterior)


def hip_vehicle_route(geometry: Mapping[str, Any]) -> dict[str, Any] | None:
    """The full front opening, carried through to the rear face of the parking bay.

    The run has one finished floor level at the bay. The ground outside is taken level with it.
    A site ramp needs its own surveyed segment before it can replace that assumption.
    """
    bays = [r for r in geometry["rooms"] if r["room_type"] == "parking"]
    fronts = [o for o in geometry["openings"] if o.get("opening_subtype") == "vehicle_open_front"]
    if len(bays) != 1 or len(fronts) != 1 or fronts[0]["room_id"] != bays[0]["id"]:
        return None
    bay, front = bays[0], fronts[0]
    floor = next((f for f in geometry["floors"] if f["id"] == bay["floor_id"]), None)
    host = next((w for w in geometry["walls"] if w["id"] == front["wall_segment_id"]), None)
    if floor is None or host is None or floor.get("level_z_m") is None:
        return None
    vertices = sorted((v for v in geometry["boundaries"] if v["room_id"] == bay["id"]),
                      key=lambda v: v["vertex_order"])
    outline = _polygon([(v["x_m"] * 1000, v["y_m"] * 1000) for v in vertices], "parking")
    walls = unary_union([
        LineString([(w["start_x_m"] * 1000, w["start_y_m"] * 1000), (w["end_x_m"] * 1000, w["end_y_m"] * 1000)])
        .buffer(w["thickness_m"] * 500, cap_style="square")
        for w in geometry["walls"] if w["floor_id"] == floor["id"]
    ])
    sx, sy = host["start_x_m"] * 1000, host["start_y_m"] * 1000
    ex, ey = host["end_x_m"] * 1000, host["end_y_m"] * 1000
    length = math.hypot(ex - sx, ey - sy)
    ux, uy = (ex - sx) / length, (ey - sy) / length
    start = front["position_along_wall_m"] * 1000
    stop = start + front["width_m"] * 1000
    a, b = (sx + ux * start, sy + uy * start), (sx + ux * stop, sy + uy * stop)
    nx, ny = -uy, ux
    centre = outline.representative_point()
    if (centre.x - sx) * nx + (centre.y - sy) * ny < 0:
        nx, ny = -nx, -ny
    half = host["thickness_m"] * 500
    reach = math.hypot(*(outline.bounds[i + 2] - outline.bounds[i] for i in (0, 1)))

    def strip(near: float, far: float) -> Polygon:
        return Polygon([(a[0] + nx * near, a[1] + ny * near), (b[0] + nx * near, b[1] + ny * near),
                        (b[0] + nx * far, b[1] + ny * far), (a[0] + nx * far, a[1] + ny * far)])

    inside = outline.difference(walls).intersection(strip(half, reach))
    if inside.geom_type != "Polygon" or inside.is_empty:
        return None
    level = float(floor["level_z_m"]) * 1000
    portal, approach = strip(-half, half), strip(-half - 1000, -half)
    return {
        "schema": "scaffold.vehicle_route/1", "run_id": str(geometry["design_run_id"]),
        "floor_id": floor["id"], "room_id": bay["id"], "opening_id": front["id"],
        "width_mm": front["width_m"] * 1000, "level_basis": "finished floor of the parking bay",
        "external_grade": "ASSUMED_LEVEL_WITH_BAY_FLOOR_NEEDS_SITE_SURVEY",
        "segments": [
            {"id": f"{bay['id']}:{kind}", "kind": kind, "polygon_mm": _ring(shape), "surface_mm": _level(shape, level)}
            for kind, shape in (("bay", inside), ("portal", portal), ("approach", approach))
        ],
    }


def frame_obstacles(geometry: Mapping[str, Any], floor_id: str) -> list[dict[str, Any]]:
    """Slab, beams, columns and opening heads which stand over or on one storey."""
    from app.services.calculators.floor_plate_source import read_floor_plate_region_mm

    run_id = geometry["design_run_id"]
    floors = sorted(geometry["floors"], key=lambda f: f["floor_number"])
    floor = next(f for f in floors if f["id"] == floor_id)
    above = next((f for f in floors if f["floor_number"] == floor["floor_number"] + 1), None)
    ancillary = geometry["ancillary_geometry"]
    rows: list[dict[str, Any]] = []
    if above is not None and above.get("floor_plate_source"):
        plate = read_floor_plate_region_mm(
            above["floor_plate_source"], floor_id=above["id"], floor_number=above["floor_number"])
        soffit = (above["level_z_m"] - above["slab_thickness_m"]) * 1000
        for index, part in enumerate(getattr(plate, "geoms", [plate])):
            rows.append({"id": f"{above['id']}:slab:{index}", "kind": "slab", "run_id": run_id,
                         "polygon_mm": _ring(part), "holes_mm": [_ring_coords(h) for h in part.interiors],
                         "bottom_z_mm": soffit})
    for beam in ancillary.get("beams_v2") or []:
        if above is None or int(beam["floor_number"]) != int(above["floor_number"]):
            continue
        strip = LineString([(beam["start_x_m"] * 1000, beam["start_y_m"] * 1000),
                            (beam["end_x_m"] * 1000, beam["end_y_m"] * 1000)]).buffer(
                                beam["width_m"] * 500, cap_style="flat")
        rows.append({"id": beam["id"], "code": beam.get("beam_code"), "kind": "beam",
                     "run_id": beam.get("design_run_id", run_id), "polygon_mm": _ring(strip),
                     "bottom_z_mm": (beam["top_z_m"] - beam["depth_m"]) * 1000,
                     # A half landing beam ends at its landing, below the floor above. People walk over it.
                     **({"top_z_mm": beam["top_z_m"] * 1000} if beam["top_z_m"] < above["level_z_m"] - above["slab_thickness_m"]
                        else {})})
    for column in ancillary.get("columns_v2") or []:
        if column["floor_id"] != floor_id:
            continue
        x, y = column["x_m"] * 1000, column["y_m"] * 1000
        w, d = column["section_width_m"] * 500, column["section_depth_m"] * 500
        rows.append({"id": column["id"], "code": column.get("column_label"), "kind": "column",
                     "run_id": column.get("design_run_id", run_id),
                     "polygon_mm": _ring(box(x - w, y - d, x + w, y + d)),
                     "bottom_z_mm": column["z_bottom_m"] * 1000})
    walls = {w["id"]: w for w in geometry["walls"] if w["floor_id"] == floor_id}
    for opening in geometry["openings"]:
        host = walls.get(opening["wall_segment_id"])
        if host is None:
            continue
        line = LineString([(host["start_x_m"] * 1000, host["start_y_m"] * 1000),
                           (host["end_x_m"] * 1000, host["end_y_m"] * 1000)])
        lo = opening["position_along_wall_m"] * 1000
        span = LineString([line.interpolate(lo), line.interpolate(lo + opening["width_m"] * 1000)])
        head = (floor["level_z_m"] + opening["sill_height_m"] + opening["height_m"]) * 1000
        rows.append({"id": opening["id"], "kind": "opening_head", "run_id": run_id,
                     "polygon_mm": _ring(span.buffer(host["thickness_m"] * 500, cap_style="flat")),
                     "bottom_z_mm": head})
    return rows


def review_vehicle_route(
    geometry: Mapping[str, Any], external: Iterable[Mapping[str, Any]] = (), *, services_included: bool = False,
) -> dict[str, Any]:
    """Frame first, then the same test with the real pipes and devices of this run."""
    route = hip_vehicle_route(geometry)
    if route is None:
        return check_vehicle_route(None, ())
    result = check_vehicle_route(
        route, [*frame_obstacles(geometry, route["floor_id"]), *external],
        required_kinds=("beam", "opening_head", "slab"), run_id=str(geometry["design_run_id"]),
    )
    return {**result, "route": route, "run_id": route["run_id"], "services_included": services_included,
            "scope": "PRELIMINARY / NOT FOR CONSTRUCTION"}


def _surface_light_obstacle(
    device: Mapping[str, Any], envelope: Mapping[str, Any], solids: Sequence[Any],
    level: float, owner: str,
) -> dict[str, Any]:
    """Conservative circumscribed square. Check the whole fixing face, including slab voids."""
    identity = device["id"]
    ref = device.get("mounting_height_source") or {}
    radius = _number(envelope.get("diameter_mm"), identity) / 2000
    depth = _number(envelope.get("depth_mm"), identity)
    if (envelope.get("schema") != "scaffold.surface_light_envelope/1" or min(radius, depth) <= 0
            or device.get("room_id") != envelope["room_id"] or device["floor_id"] != envelope["floor_id"]
            or ref.get("floor_id") != device["floor_id"] or ref.get("category") != "slabs"
            or ref.get("target_source") != "exposed_slab" or ref.get("clearance_body") != envelope):
        raise ClearanceSourceError(f"Invalid parking luminaire source {owner}/{identity}")
    x, y = device["x_m"], device["y_m"]
    shape = box(x - radius, y - radius, x + radius, y + radius)
    top = level + _number(device["mounting_height_m"], identity)
    hosts = [s for s in solids if s.category == "slabs" and s.identity == ref.get("element_id")
             and abs(s.bottom - top) <= 1e-6 and s.footprint.covers(shape)]
    if (len(hosts) != 1 or abs(_number(ref.get("underside_z_m"), identity) - top) > 1e-6
            or any(s.bottom < top - 1e-6 and s.top > top - depth / 1000 and s.footprint.intersects(shape)
                   for s in solids)):
        raise ClearanceSourceError(f"Detached or obstructed parking luminaire {owner}/{identity}")
    return {"id": identity, "kind": "luminaire_body", "run_id": owner,
            "element_id": hosts[0].identity, "bottom_z_mm": top * 1000 - depth,
            "polygon_mm": [[u * 1000, v * 1000] for u, v in _ring(shape)]}


PRELIMINARY_PLATE_MM = {"width_mm": 120, "height_mm": 120, "projection_mm": 20}


def wall_plate_reservation(route: Mapping[str, Any]) -> dict[str, Any]:
    """Preliminary flush box allowance. No claim about plugs or installed product clearance."""
    return {
        "schema": "scaffold.wall_plate_reservation/1", "status": "PROVISIONAL",
        "run_id": route["run_id"], "floor_id": route["floor_id"], "room_id": route["room_id"],
        **PRELIMINARY_PLATE_MM,
    }


def plate_footprint_mm(
    spec: Mapping[str, Any], centre_m: Sequence[float], normal: Sequence[float],
) -> Polygon:
    """Project a plate perpendicular to the actual host normal, centred on the persisted point."""
    nx, ny = normal
    if not math.isclose(math.hypot(nx, ny), 1, abs_tol=1e-6):
        raise ClearanceSourceError("Invalid wall plate normal")
    x, y = (v * 1000 for v in centre_m)
    half_span, half_depth = spec["width_mm"] / 2, spec["projection_mm"] / 2
    return Polygon([(x + a * nx - b * ny, y + a * ny + b * nx)
                    for a, b in ((-half_depth, -half_span), (half_depth, -half_span),
                                 (half_depth, half_span), (-half_depth, half_span))])


def rain_vehicle_obstacles(scene: Mapping[str, Any], owner: str) -> list[dict[str, Any]]:
    """Use the same external cylinder as Scene and IFC, including sloped rainwater legs."""
    from app.services.calculators.pipe_dimensions import PROFILE, pipe_size

    if "rain_pipe_dimension_profile" not in scene:
        return []
    if scene["rain_pipe_dimension_profile"] != PROFILE:
        raise ClearanceSourceError(f"Unknown rain pipe profile for {owner}")
    result = []
    for part in scene.get("roof_details") or []:
        if part["kind"] != "rain_pipe":
            continue
        identity = part["id"]
        size = pipe_size("PVC", part["dn_mm"])
        start = [_number(v, identity) * 1000 for v in part["origin_m"]]
        direction = [_number(v, identity) for v in part["direction"]]
        length = _number(part["length_m"], identity) * 1000
        if (len(start) != 3 or len(direction) != 3 or length <= 0 or not math.isclose(math.hypot(*direction), 1)
                or part["outer_diameter_mm"] != size.outside_mm or part["radius_m"] != size.outside_mm / 2000
                or part["price_code"] != size.price_code or part["dimension_source"] != size.source):
            raise ClearanceSourceError(f"Invalid rain pipe body {owner}/{identity}")
        end = [v + length * u for v, u in zip(start, direction, strict=True)]
        result.append({"id": identity, "kind": "rain_pipe", "run_id": owner,
                       "axis_mm": [start, end], "outer_diameter_mm": size.outside_mm})
    if not result:
        raise ClearanceSourceError(f"Missing rain pipes for {owner}")
    return result


def installed_vehicle_clearance(
    geometry: Mapping[str, Any], scene: Mapping[str, Any], *, exposed_light: Mapping[str, Any] | None = None,
    accessory_radius_mm: float | None = None, plate_spec: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Replay with pipe legs and mounted devices, preserving earlier point-only runs."""
    from itertools import pairwise

    owner = str(geometry["design_run_id"])
    if str(scene["lineage"]["design_run_id"]) != owner:
        raise ClearanceSourceError("Vehicle service inputs belong to another run")
    services: list[dict[str, Any]] = []
    sanitary = scene.get("sanitary") or {}
    gaps = []
    if not sanitary.get("pipes") or sanitary.get("missing_z") or sanitary.get("schematic_ids"):
        gaps.append("VEHICLE_PIPE_EVIDENCE_MISSING")
    for pipe in sanitary.get("pipes") or []:
        if not pipe.get("outer_diameter_mm") or len(pipe["points"]) < 2:
            gaps.append(f"VEHICLE_PIPE_SIZE_OR_AXIS_MISSING:{pipe['id']}")
            continue
        for i, (a, b) in enumerate(pairwise(pipe["points"])):
            if any(len(p) != 3 or None in p for p in (a, b)):
                gaps.append(f"VEHICLE_PIPE_XYZ_MISSING:{pipe['id']}:{i}")
                continue
            services.append({
                "id": f"{pipe['id']}:{i}", "kind": "pipe", "run_id": owner,
                "axis_mm": [[v * 1000 for v in p] for p in (a, b)],
                "outer_diameter_mm": pipe["outer_diameter_mm"],
            })
    levels = {floor["id"]: floor["level_z_m"] for floor in geometry["floors"]}
    devices = scene.get("electrical_devices") or []
    if not devices:
        gaps.append("VEHICLE_DEVICE_EVIDENCE_MISSING")
    solids = []
    if exposed_light is not None:
        from app.services.bim_lapin.pipe_axis_review import _structural_prisms

        route = hip_vehicle_route(geometry)
        if not route or any(exposed_light.get(k) != route[k] for k in ("room_id", "floor_id")):
            raise ClearanceSourceError(f"Parking luminaire outside vehicle bay {owner}")
        solids = _structural_prisms(dict(scene))
    if plate_spec is not None:
        bay = hip_vehicle_route(geometry)
        if not bay or plate_spec != wall_plate_reservation(bay):
            raise ClearanceSourceError(f"Vehicle wall plate reservation mismatch {owner}")
    plates = []
    for device in devices:
        if (plate_spec is not None and device.get("room_id") == plate_spec["room_id"]
                and device.get("type") in {"switch", "receptacle"}):
            inward = device.get("inward_normal_xy")
            h = device.get("mounting_height_m")
            if (device.get("floor_id") != plate_spec["floor_id"] or h is None or not inward
                    or not device.get("host_wall_id") or device.get("mounting") != "wall"):
                gaps.append(f"VEHICLE_WALL_PLATE_HOST_MISSING:{device['id']}")
                continue
            shape = plate_footprint_mm(plate_spec, [device["x_m"], device["y_m"]], inward)
            bottom = (levels[device["floor_id"]] + h) * 1000 - plate_spec["height_mm"] / 2
            plates.append({"id": device["id"], "kind": "wall_plate", "run_id": owner,
                           "code": device["label"], "host_wall_id": device["host_wall_id"],
                           "polygon_mm": _ring(shape), "bottom_z_mm": bottom})
        if device.get("mounting") != "ceiling":
            continue
        height = device.get("mounting_height_m")
        if height is None or device.get("floor_id") not in levels:
            gaps.append(f"VEHICLE_DEVICE_HEIGHT_MISSING:{device['id']}")
            continue
        if exposed_light is not None and device.get("type") == "light" and (
            device.get("room_id") == exposed_light["room_id"]
            or (device.get("mounting_height_source") or {}).get("clearance_body") is not None
        ):
            services.append(_surface_light_obstacle(device, exposed_light, solids, levels[device["floor_id"]], owner))
            continue
        z = levels[device["floor_id"]] + height
        services.append({"id": device["id"], "kind": "mounting_point", "run_id": owner,
                         "point_mm": [device["x_m"] * 1000, device["y_m"] * 1000, z * 1000]})
    bodies = [s for s in services if s["kind"] == "luminaire_body"]
    if exposed_light is not None and not bodies:
        gaps.append("VEHICLE_LIGHT_BODY_MISSING")
    rain = rain_vehicle_obstacles(scene, owner)
    result = review_vehicle_route(geometry, [*services, *plates, *rain], services_included=not gaps)
    if rain:
        result["rain_pipe_bodies"] = rain
    if plate_spec is not None:
        result["wall_plate_reservation"] = plate_spec
        result["wall_plates"] = plates
    if exposed_light is not None:
        result["luminaire_bodies"] = bodies
        result["luminaire_envelope"] = exposed_light
    if accessory_radius_mm is not None:
        from shapely.geometry import Point

        radius = _number(accessory_radius_mm, "pipe accessory reservation")
        if radius <= 0:
            raise ClearanceSourceError(f"Invalid pipe accessory reservation {owner}")
        parts = sanitary.get("accessories") or []
        if not parts or not result.get("route"):
            gaps.append("VEHICLE_PIPE_ACCESSORY_EVIDENCE_MISSING")
        else:
            footprint = unary_union([_polygon(p["polygon_mm"], p["id"]) for p in result["route"]["segments"]])
            offsets = []
            for part in parts:
                x, y, z = (_number(v, part["id"]) * 1000 for v in part["xyz_m"])
                offset = footprint.distance(Point(x, y))
                offsets.append({"id": part["id"], "xyz_mm": [x, y, z], "plan_offset_mm": offset})
                # A hanger may extend to a higher slab. Do not assume its Z extent.
                if offset <= radius:
                    gaps.append(f"VEHICLE_PIPE_ACCESSORY_DETAIL_REQUIRED:{part['id']}")
            result["pipe_accessory_review"] = {
                "basis": "PRELIMINARY_PLAN_RESERVATION", "radius_mm": radius,
                "count": len(offsets), "nearest": min(offsets, key=lambda row: row["plan_offset_mm"]),
            }
    result["gaps"].extend(gaps)
    if gaps and result["status"] == "PASS":
        result["status"] = "NEEDS_DATA"
    result["limits"] = ["external_ramp_survey", "other_device_bodies" if bodies else "device_body_below_mount",
                        "pipe_fittings_and_hangers"]
    return result


def beam_drop_rows(
    outline: Polygon, beams: Iterable[Mapping[str, Any]], *, spec_id: str, room_id: str,
    floor_z_mm: float, ceiling_mm: float, board_mm: float, hidden: BaseGeometry | None = None,
) -> list[dict[str, Any]] | None:
    """Lower the board only below the beams that reach into the main ceiling.

    ``hidden`` is the plan area inside walls. With it, a beam or a strip that nobody can see gets no board, and
    neither does a beam that stops above the main board.
    """
    def unseen(shape: BaseGeometry) -> bool:
        return hidden is not None and shape.difference(hidden).area <= _AREA_TOLERANCE_MM2

    strips = []
    for beam in beams:
        identity = str(beam.get("id") or "")
        soffit = (_number(beam["top_z_m"], "beam top") - _number(beam["depth_m"], "beam depth")) * 1000
        height = round(soffit - floor_z_mm - board_mm - BEAM_LINING_GAP_MM, 3)
        if height >= ceiling_mm - _LEVEL_TOLERANCE_MM or (
                hidden is not None and soffit - floor_z_mm >= ceiling_mm + board_mm - _LEVEL_TOLERANCE_MM):
            continue
        axis = LineString([(beam["start_x_m"] * 1000, beam["start_y_m"] * 1000),
                           (beam["end_x_m"] * 1000, beam["end_y_m"] * 1000)])
        half = _number(beam["width_m"], "beam width") * 500
        body = outline.intersection(axis.buffer(half, cap_style="flat"))
        if body.area <= _AREA_TOLERANCE_MM2 or unseen(body):
            continue
        if not identity:
            raise ClearanceSourceError("CLEARANCE_SOURCE: a lowered ceiling needs a beam ID")
        if height < MINIMUM_DROP_HEIGHT_MM:
            return None
        strips.append((height, identity, str(beam.get("beam_code") or ""), soffit,
                       axis.buffer(half + board_mm + BEAM_LINING_GAP_MM, cap_style="flat")))
    found: list[tuple[float, str, str, float, int, Polygon]] = []
    taken: BaseGeometry = Polygon()
    for height, identity, code, soffit, strip in sorted(strips, key=lambda row: row[:2]):
        region = outline.intersection(strip).difference(taken)
        taken = taken.union(strip)
        parts = [p for p in getattr(region, "geoms", [region])
                 if p.geom_type == "Polygon" and p.area > 50.0 and not unseen(p)]
        found += [(height, identity, code, soffit, index, part)
                  for index, part in enumerate(sorted(parts, key=lambda p: p.bounds), 1)]
    if hidden is not None and found:
        # A remainder of the main board that lies wholly inside a wall joins the box beside it.
        for scrap in get_parts(outline.difference(unary_union([row[5] for row in found]))):
            if scrap.geom_type != "Polygon" or not unseen(scrap):
                continue
            index = max(range(len(found)), key=lambda i: found[i][5].boundary.intersection(scrap.boundary).length)
            joined = unary_union([found[index][5], scrap])
            if isinstance(joined, Polygon) and not joined.interiors:
                found[index] = (*found[index][:5], joined)
    rows: list[dict[str, Any]] = []
    for height, identity, code, soffit, index, part in found:
        if part.interiors:
            raise ClearanceSourceError("CLEARANCE_SOURCE: one beam cannot enclose a ceiling")
        rows.append({
            "drop_id": str(uuid.uuid5(uuid.UUID(spec_id), f"ceiling-drop:{room_id}:{identity}:{index}")),
            "beam_id": identity, "beam_code": code, "beam_soffit_z_mm": round(soffit, 3),
            "height_above_floor_mm": height,
            "polygon_mm": [[round(x, 3), round(y, 3)] for x, y in _ring(part)],
        })
    return rows


def ceiling_parts(surface: Polygon, drops: Sequence[Mapping[str, Any]], ceiling_mm: float,
                  *, legacy_conduit: bool = False,
                  ) -> tuple[BaseGeometry, list[tuple[str, LineString, float, float]]]:
    """Each shared edge has one vertical return, owned by the lower board."""
    shapes = [(_polygon(d["polygon_mm"], f"ceiling drop {d.get('drop_id')}"), float(d["height_above_floor_mm"]))
              for d in drops]
    if not legacy_conduit:
        # Metres times 1000 can miss the stored millimetre by one binary step. Snap both sides to the stored
        # outlines to avoid counting a zero-width wall edge as a face. Earlier conduit rows predate this grid.
        surface = set_precision(surface, 0.001)
        shapes = [(set_precision(shape, 0.001), height) for shape, height in shapes]
    main = surface.difference(unary_union([shape for shape, _ in shapes])) if shapes else surface
    faces: list[tuple[str, LineString, float, float]] = []
    for index, (shape, height) in enumerate(shapes):
        if height >= ceiling_mm or shape.difference(surface).area > _AREA_TOLERANCE_MM2:
            raise ClearanceSourceError(f"Invalid ceiling drop {drops[index]['drop_id']}")
        for other, level in [(main, ceiling_mm), *shapes]:
            if level <= height:
                continue
            for line in get_parts(shape.boundary.intersection(other.boundary)):
                if line.geom_type == "LineString" and line.length > 0:
                    faces.append((str(drops[index]["drop_id"]), line, height, level))
    return main, faces


def split_ceiling(surface: Polygon, drops: Sequence[Mapping[str, Any]], ceiling_mm: float,
                  ) -> tuple[BaseGeometry, float]:
    """Horizontal pieces and the exposed vertical area in square millimetres."""
    main, faces = ceiling_parts(surface, drops, ceiling_mm)
    return main, sum(edge.length * (high - low) for _, edge, low, high in faces)


def ceiling_room_geometry(geometry: Mapping[str, Any], finish: Mapping[str, Any],
                          *, legacy_conduit: bool = False) -> dict[str, Any]:
    """One beam-cut room for the later model views. The same row feeds the obstacle test."""
    from app.services.generators.ceiling_finish_model import finish_surface, read_ceiling_finish

    room = next((r for r in geometry["rooms"] if r["id"] == finish["room_id"]), None)
    floor = next((f for f in geometry["floors"] if room and f["id"] == room["floor_id"]), None)
    if room is None or floor is None:
        raise ClearanceSourceError("CLEARANCE_SOURCE: ceiling room or floor is absent from this run")
    source = read_ceiling_finish({**room, "ceiling_finish": finish}, floor["id"], spec_id=geometry["spec_id"])
    assert source is not None
    points = [(v["x_m"] * 1000, v["y_m"] * 1000) for v in sorted(
        (v for v in geometry["boundaries"] if v["room_id"] == room["id"]), key=lambda v: v["vertex_order"])]
    surface = finish_surface(source, points)
    main, _ = ceiling_parts(surface, finish.get("beam_drops") or (), source.height_mm, legacy_conduit=legacy_conduit)
    level = float(floor["level_z_m"]) * 1000
    regions = [{"id": source.finish_id if i == 0 else f"{source.finish_id}:{i}", "beam_id": None,
                "polygon_mm": _ring(part), "holes_mm": [[[float(x), float(y)] for x, y in list(h.coords)[:-1]]
                                                        for h in part.interiors],
                "floor_z_mm": level, "ceiling_z_mm": level + source.height_mm}
               for i, part in enumerate(getattr(main, "geoms", [main]))]
    regions += [{"id": d["drop_id"], "beam_id": d["beam_id"], "polygon_mm": d["polygon_mm"], "holes_mm": [],
                 "floor_z_mm": level, "ceiling_z_mm": level + d["height_above_floor_mm"]}
                for d in finish.get("beam_drops") or ()]
    return {"schema": "scaffold.ceiling_room_geometry/1", "unit": "mm", "run_id": str(geometry["design_run_id"]),
            "floor_id": floor["id"], "room_id": room["id"], "finish_id": source.finish_id,
            "material_ref": source.material_ref, "regions": regions}


def room_obstructions(room: Mapping[str, Any], obstacles: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Bodies which hang below the finished ceiling of this run."""
    found = []
    for row in obstacles:
        if str(row.get("run_id")) != room["run_id"]:
            raise ClearanceSourceError(f"CLEARANCE_SOURCE: obstacle {row.get('id')} belongs to another run")
        footprint, underside = _obstacle_shape(row)
        for region in room["regions"]:
            shape = Polygon(region["polygon_mm"], region["holes_mm"])
            shared = shape.intersection(footprint)
            if shared.area <= _AREA_TOLERANCE_MM2:
                continue
            gap, point = _lowest(shared, underside, (region["ceiling_z_mm"], 0.0, 0.0))
            if gap < -_LEVEL_TOLERANCE_MM and point[2] > region["floor_z_mm"]:
                found.append({"obstacle_id": str(row["id"]), "region_id": region["id"], "room_id": room["room_id"],
                              "floor_id": room["floor_id"], "below_ceiling_mm": -gap, "xyz_mm": list(point)})
    return sorted(found, key=lambda r: (-r["below_ceiling_mm"], r["obstacle_id"], r["region_id"]))
