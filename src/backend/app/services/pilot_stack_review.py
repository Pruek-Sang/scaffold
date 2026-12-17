"""Read-only XY screening for a pilot soil riser, independent of its drawing jog."""
from __future__ import annotations

import math
from typing import Any

from shapely import LineString, Polygon, box, union_all
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry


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
