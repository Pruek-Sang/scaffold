"""Read-only XY screening for a pilot soil riser, independent of its drawing jog."""
from __future__ import annotations

import math
from typing import Any

from shapely import LineString, Point, Polygon, box, get_parts, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry


FOOTING_SCHEMA = "scaffold.pilot_wc_axis/3"
# The pipe router keeps 10 mm beyond the selected radius. The extra 10 mm covers stored rounding.
FOOTING_CLEARANCE_M = 0.02
FOOTING_STEP_M = 0.05


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Missing finite coordinate")
    return float(value)


def _footprints(ancillary: dict[str, Any], floors: set[int]) -> list[tuple[str, BaseGeometry]]:
    masks: list[tuple[str, BaseGeometry]] = []
    for key in ("beams_v2", "columns_v2"):
        if not ancillary.get(key):
            raise ValueError("Missing structural projections")
        covered: set[int] = set()
        for row in ancillary[key]:
            if row["floor_number"] not in floors:
                continue
            if not row.get("id"):
                raise ValueError("Missing structural member identity")
            covered.add(row["floor_number"])
            if key == "beams_v2":
                line = LineString([
                    (_number(row[f"{end}_x_m"]), _number(row[f"{end}_y_m"]))
                    for end in ("start", "end")
                ])
                width = _number(row["width_m"])
                if not line.length or width <= 0:
                    raise ValueError("Invalid beam footprint")
                shape = line.buffer(width / 2, cap_style=2)
            else:
                x, y = _number(row["x_m"]), _number(row["y_m"])
                dx = _number(row["section_width_m"]) / 2
                dy = _number(row["section_depth_m"]) / 2
                if min(dx, dy) <= 0:
                    raise ValueError("Invalid column footprint")
                shape = box(x - dx, y - dy, x + dx, y + dy)
            masks.append((str(row["id"]), shape))
        if covered != floors:
            raise ValueError("Missing member inventory on a served floor")
    return masks


def _common_area(
    ledger: dict[str, Any], wet_rooms: set[tuple[int, str]], floors: set[int],
) -> tuple[BaseGeometry, list[str]]:
    per_floor: dict[int, list[Polygon]] = {n: [] for n in floors}
    seen: set[tuple[int, str]] = set()
    for floor in ledger["floors"]:
        level = floor["floor_number"]
        for room in floor["rooms"]:
            key = (level, str(room["room_id"]))
            if key not in wet_rooms:
                continue
            polygon = Polygon([(_number(x), _number(y)) for x, y in room["clear_polygon_m"]])
            if key in seen or not polygon.is_valid or polygon.area <= 0:
                raise ValueError("Ambiguous or invalid net room geometry")
            seen.add(key)
            per_floor[level].append(polygon)
    if seen != wet_rooms or not all(per_floor.values()):
        raise ValueError("Missing WC host on a served floor")
    lower, upper = sorted(floors)
    return (union_all(per_floor[lower]).intersection(union_all(per_floor[upper])),
            [room_id for _, room_id in sorted(seen)])


def _screen_vent(
    point: Point, area: BaseGeometry, obstacles: BaseGeometry, rules: dict[str, Any],
) -> dict[str, Any]:
    """Screen the connected part of the existing one-metre vent offset.

    A nominal envelope can veto a draft. It cannot establish the outside
    diameter, fitting space, permitted penetrations or actual clearances.
    """
    pending = {"status": "NEEDS_EVIDENCE", "reason": "no_connected_nominal_corridor"}
    soil = _number(rules.get("soil_outside_mm", rules["soil_diameter_mm"])) / 2000
    vent = _number(rules.get("vent_outside_mm", rules["vent_diameter_mm"])) / 2000
    if min(soil, vent) <= 0:
        raise ValueError("Nonpositive nominal diameter")
    if min(area.boundary.distance(point), obstacles.distance(point)) <= soil + 1e-9:
        return dict(pending, reason="nominal_soil_envelope_obstructed")
    reach = LineString([(point.x, point.y), (point.x, point.y + 1.0)])
    free = area.difference(obstacles)
    spans = [s for s in get_parts(reach.intersection(free)) if s.length > 0 and s.covers(point)]
    if len(spans) != 1:
        return pending
    span = spans[0]
    # Keep the preferred offset when clear. Otherwise centre the vent
    # between the stack and the first boundary, never jump a beam.
    for y in (point.y + 1, point.y + span.length / 2):
        candidate = Point(point.x, round(y, 4))
        if (not span.covers(candidate) or point.distance(candidate) <= soil + vent + 1e-9
                or free.boundary.distance(candidate) <= vent + 1e-9):
            continue
        return {"status": "derived_preliminary", "y_m": candidate.y,
                "connected_span_m": round(span.length, 6),
                "soil_dn_mm": rules["soil_diameter_mm"], "vent_dn_mm": rules["vent_diameter_mm"],
                "distance_to_structure_xy_m": round(candidate.distance(obstacles), 6),
                "installation_status": "NEEDS_EVIDENCE"}
    return pending


def _clear_of_footings(
    point: Point, ancillary: dict[str, Any], area: BaseGeometry, obstacles: BaseGeometry, radius: float,
) -> tuple[Point, list[str]] | None:
    """Slide the riser along its wet wall until its envelope clears every footing plan."""
    from app.services.sanitary_route_design import CLEARANCE_M

    reach = radius + FOOTING_CLEARANCE_M
    # Match the router at the beam face. Only footings need the extra allowance for stored rounding.
    structure_reach = radius + CLEARANCE_M
    pads = []
    for row in ancillary.get("foundations_v2") or []:
        width, length = _number(row["width_m"]), _number(row["length_m"])
        x, y = _number(row["center_x_m"]), _number(row["center_y_m"])
        if min(width, length) <= 0 or not row.get("footing_code"):
            raise ValueError("Invalid footing footprint")
        pads.append((str(row["footing_code"]), box(x - width / 2, y - length / 2, x + width / 2, y + length / 2)))
    blocking = sorted(code for code, pad in pads if pad.distance(point) <= reach)
    if not blocking:
        return point, []
    free = area.difference(obstacles)
    for step in range(1, 41):
        for side in (-1, 1):
            moved = Point(point.x, round(point.y + side * step * FOOTING_STEP_M, 4))
            if (free.contains(moved) and min(area.boundary.distance(moved), obstacles.distance(moved)) + 1e-9 >= structure_reach
                    and all(pad.distance(moved) > reach for _, pad in pads)):
                return moved, blocking
    return None


def common_wc_axis(
    snapshot: dict[str, Any], sanitary: dict[str, Any], *, screen_vent: bool = False,
    clear_footings: bool = False,
) -> dict[str, Any] | None:
    """Propose a shared lower wet-wall axis for a new fixed-frame study only.

    Anchor at the existing service inset in template coordinates. Require a
    unique WC host per storey at the point. Structure can veto the point,
    never select one or establish clearance, sleeve approval or a height.
    """
    geometry = snapshot.get("architecture_geometry") or {}
    pilot = geometry.get("pilot_layout") or {}
    brief = snapshot.get("brief_configuration") or {}
    ledger = brief.get("pilot_area_ledger") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    if (pilot.get("archetype_id") != "SC-2F-HIP" or pilot.get("frame_study") != "fixed-frame-1217-v1"
            or pilot != brief.get("pilot_layout") or type(pilot.get("mirror_x")) is not bool
            or not geometry.get("spec_id") or geometry["spec_id"] != ledger.get("source_spec_id")
            or ledger.get("archetype_id") != pilot["archetype_id"] or ancillary.get("riser_zones")
            or sanitary.get("riser_zones") or sanitary.get("pipe_routes") or sanitary.get("route_measurements")
            or (sanitary.get("route_constraints") or {}).get("wastewater_terminal")):
        return None
    fixtures = sanitary.get("fixtures") or []
    hosts = {(f["floor_number"], str(f["room_id"])) for f in fixtures
             if f.get("room_id") and f.get("fixture_type") in ("water_closet", "toilet", "wc")}
    if {n for n, _ in hosts} != {1, 2} or sum(n == 1 for n, _ in hosts) != 1:
        return None
    try:
        area, _ = _common_area(ledger, hosts, {1, 2})
        lower, = (r for f in ledger["floors"] for r in f["rooms"]
                  if f["floor_number"] == 1 and (1, str(r["room_id"])) in hosts)
        axis = Polygon([(_number(x), _number(y)) for x, y in lower["axis_polygon_m"]])
        if not axis.is_valid or axis.is_empty or not axis.equals(axis.envelope):
            return None
        x1, y1, x2, y2 = axis.bounds
        inset = min(0.20, (x2 - x1) * 0.08)
        x = round(x2 - inset if pilot["mirror_x"] else x1 + inset, 4)
        y = round((y1 + y2) / 2, 4)
        point = Point(x, y)
        if not area.contains(point):
            return None
        selected = sorted((f["floor_number"], str(r["room_id"])) for f in ledger["floors"]
                          for r in f["rooms"] if (f["floor_number"], str(r["room_id"])) in hosts
                          and Polygon(r["clear_polygon_m"]).contains(point))
        if [n for n, _ in selected] != [1, 2]:
            return None
        obstacles = union_all([p for _, p in _footprints(ancillary, {1, 2})])
        if obstacles.intersects(point):
            return None
        preferred = y
        rules = sanitary.get("route_constraints") or {}
        diameter = None
        if snapshot.get("pipe_dimension_profile"):
            from app.services.calculators.pipe_dimensions import PROFILE, pipe_size
            from app.services.sanitary_route_design import CLEARANCE_M

            if snapshot["pipe_dimension_profile"] != PROFILE:
                return None
            diameter = pipe_size(rules["drain_material"], rules["soil_diameter_mm"]).outside_mm
            vent = pipe_size(rules["vent_material"], rules["vent_diameter_mm"]).outside_mm
            rules = {**rules, "soil_outside_mm": diameter, "vent_outside_mm": vent}
            # Shift towards the wet room interior on the 10 mm layout grid until the OD clears the beam.
            need = diameter / 2000 + CLEARANCE_M
            for step in range(11):
                candidate = Point(round(x + (-1 if pilot["mirror_x"] else 1) * step * .01, 4), y)
                if (area.contains(candidate)
                        and min(area.boundary.distance(candidate), obstacles.distance(candidate)) + 1e-9 >= need):
                    point = candidate
                    x = point.x
                    break
            else:
                return None
        blocking: list[str] = []
        if clear_footings:
            # Roof reactions can enlarge the corner footing beside the wet wall. A riser may not cross it.
            radius = _number(diameter or rules["soil_diameter_mm"]) / 2000
            moved = _clear_of_footings(point, ancillary, area, obstacles, radius)
            if moved is None and diameter is not None:
                return None
            if moved is not None:
                point, blocking = moved
                y = point.y
        result: dict[str, Any] = {
            "schema": "scaffold.pilot_wc_axis/1", "source_spec_id": geometry["spec_id"],
            "basis": "lower_wc_service_inset", "status": "derived_preliminary",
            "room_ids": [key for _, key in selected], "mirror_x": pilot["mirror_x"],
            "x_m": x, "y_m": y, "distance_to_structure_xy_m": round(point.distance(obstacles), 6),
            "distance_to_room_edge_xy_m": round(point.distance(area.boundary), 6),
            "installation_status": "NEEDS_EVIDENCE",
        }
        if screen_vent:
            result["schema"] = "scaffold.pilot_wc_axis/2"
            result["vent"] = _screen_vent(point, area, obstacles, rules)
            if diameter is not None:
                result["outside_diameter_mm"] = diameter
                result["vent"]["outside_diameter_mm"] = rules["vent_outside_mm"]
        if blocking:
            result["schema"] = FOOTING_SCHEMA
            result["moved_for_footings"] = {"preferred_y_m": preferred, "footing_codes": blocking,
                                            ("clearance_beyond_outside_radius_m" if diameter is not None
                                             else "clearance_beyond_nominal_radius_m"): FOOTING_CLEARANCE_M}
        return result
    except (KeyError, TypeError, ValueError, GEOSException):
        return None


def soil_riser_review(
    snapshot: dict[str, Any], fixtures: list[dict[str, Any]], zones: list[dict[str, Any]],
    *, from_floor: int, to_floor: int, endpoints: tuple[tuple[float, float], tuple[float, float]],
    nominal_mm: int,
) -> dict[str, Any]:
    """Report what the two endpoint floors establish. Never route from a projection."""
    result: dict[str, Any] = {
        "status": "NEEDS_EVIDENCE", "basis": "net_room_xy/1",
        "from_floor": from_floor, "to_floor": to_floor, "nominal_mm": nominal_mm,
        "offset_xy_m": round(math.dist(*endpoints), 6),
        "pending": ["outside_diameter", "installation_clearance", "penetrations", "levels_and_inverts"],
    }
    geometry = snapshot.get("architecture_geometry") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    supplied = [z for z in [*zones, *(ancillary.get("riser_zones") or [])]
                if isinstance(z, dict) and str(z.get("discipline") or "sanitary").lower() == "sanitary"]
    if supplied:
        result["reason"] = "project_zones_require_coordination"
        result["zone_ids"] = sorted({str(z.get("zone_id") or z.get("id")) for z in supplied})
        return result
    if abs(to_floor - from_floor) != 1:
        return dict(result, reason="intermediate_floor_geometry_required")
    ledger = (snapshot.get("brief_configuration") or {}).get("pilot_area_ledger") or {}
    if (not geometry.get("spec_id") or ledger.get("source_spec_id") != geometry["spec_id"]
            or ledger.get("archetype_id") != (geometry.get("pilot_layout") or {}).get("archetype_id")):
        return dict(result, reason="missing_or_stale_pilot_ledger")
    floors = {from_floor, to_floor}
    wet_rooms = {
        (fixture["floor_number"], str(fixture["room_id"])) for fixture in fixtures or []
        if isinstance(fixture, dict) and fixture.get("room_id") and fixture.get("floor_number") in floors
        and fixture.get("fixture_type") in ("water_closet", "toilet", "wc")
    }
    try:
        overlap, room_ids = _common_area(ledger, wet_rooms, floors)
        result.update(room_ids=room_ids, net_overlap_m2=round(overlap.area, 6))
        if overlap.area <= 0:
            return dict(result, reason="no_common_net_room_area")
        masks = _footprints(ancillary, floors)
        obstacles = [(key, mask) for key, mask in masks if mask.intersects(overlap)]
        available = overlap.difference(union_all([mask for _, mask in obstacles]))
    except (KeyError, TypeError, ValueError, GEOSException):
        reason = "missing_or_invalid_structure" if "net_overlap_m2" in result else "missing_or_invalid_room_hosts"
        return dict(result, reason=reason)
    result["projected_member_ids"] = sorted({key for key, _ in obstacles})
    result["after_structural_projection_m2"] = round(available.area, 6)
    result["reason"] = "projected_area_fully_obstructed" if available.area <= 0 else "verify_service_envelope"
    return result
