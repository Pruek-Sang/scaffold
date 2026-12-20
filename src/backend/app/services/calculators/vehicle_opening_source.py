"""Validate intentionally unframed draft vehicle bays in frozen CAD inputs."""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence, cast

from app.services.calculators.opening_layout import (
    CARPORT_OPEN_SIDE_RULE,
    CARPORT_OPEN_SIDE_SUBTYPE,
    CASED_OPENING_RULE,
    CASED_OPENING_SUBTYPE,
    OPENING_EDGE_CLEARANCE_M,
    VEHICLE_OPEN_FRONT_RULE,
    VEHICLE_OPEN_FRONT_SUBTYPE,
)


def validate_vehicle_opening_sources(floors: Sequence[Mapping[str, Any]]) -> frozenset[str]:
    """Authenticate the aperture only, not height clearance or actual vehicle access."""
    validated: set[str] = set()
    owners: set[str] = set()
    pairs: dict[str, tuple[str, float, float, set[int]]] = {}
    for floor in floors:
        for opening in floor.get("openings", ()):
            props = opening.get("properties")
            if (opening.get("opening_subtype") != VEHICLE_OPEN_FRONT_SUBTYPE
                    and not (isinstance(props, Mapping) and props.get("source_rule") == VEHICLE_OPEN_FRONT_RULE)):
                continue
            identity = str(opening.get("id") or "")
            err = f"VEHICLE_OPENING_SOURCE: {identity}"
            if (not identity or identity in validated or floor.get("floor_number") != 1
                    or not isinstance(props, Mapping) or props.get("source_rule") != VEHICLE_OPEN_FRONT_RULE
                    or props.get("source_status") != "derived_preliminary"
                    or opening.get("opening_type") != "opening"
                    or opening.get("opening_subtype") != VEHICLE_OPEN_FRONT_SUBTYPE
                    or not floor.get("floor_id") or str(opening.get("floor_id")) != str(floor["floor_id"])
                    or any(opening.get(key) is not None for key in (
                        "connects_to_room_id", "swing_side", "swing_direction", "catalog_ref"))
                    or any(props.get(key) is not None for key in (
                        "assembly_profile", "section_assembly_profile", "assembly_catalog_ref", "assembly_input_ref"))):
                raise ValueError(f"{err}: contradictory unframed aperture provenance")

            owner = str(opening.get("room_id") or "")
            rooms = [room for room in floor.get("rooms", ()) if str(room.get("id")) == owner]
            walls = floor.get("wall_segments", ())
            hosts = [wall for wall in walls
                     if str(wall.get("id")) == str(opening.get("host_wall_segment_id") or "")]
            if (not owner or len(rooms) != 1 or len(hosts) != 1
                    or rooms[0].get("room_type") not in {"parking", "garage"}
                    or str(rooms[0].get("floor_id")) != str(floor["floor_id"])
                    or str(hosts[0].get("room_id")) != owner
                    or str(hosts[0].get("floor_id")) != str(floor["floor_id"])
                    or hosts[0].get("is_exterior") is not True or hosts[0].get("segment_order") != 1):
                raise ValueError(f"{err}: source parking room or exterior frontage wall does not match")

            def number(value: object) -> float:
                if type(value) not in (int, float):
                    raise ValueError(f"{err}: invalid source dimension")
                numeric = cast(int | float, value)
                if not math.isfinite(numeric):
                    raise ValueError(f"{err}: invalid source dimension")
                return float(numeric)

            host = hosts[0]
            start_x, start_y, end_x, end_y, wall_height = (
                number(host.get(f"{key}_mm")) for key in ("start_x", "start_y", "end_x", "end_y", "height"))
            front_y = min(number(wall.get(key)) for wall in walls for key in ("start_y_mm", "end_y_mm"))
            width, height, sill, offset = (number(opening.get(f"{key}_mm"))
                for key in ("width", "height", "sill_height", "position_along_wall"))
            edge = OPENING_EDGE_CLEARANCE_M * 1000
            span = end_x - start_x
            if "vehicle_divider_mm" in props:
                section = number(props["vehicle_divider_mm"])
                if section <= 0 or abs(span - 6000) > .001 or owner in owners:
                    raise ValueError(f"{err}: inconsistent divided frontage")
                span /= 2
                edge = max(edge, section / 2 + 20)
                side = int(offset >= span)
                wall_id, depth, clear_height, seen = pairs.setdefault(owner, (str(host["id"]), section, height, set()))
                if wall_id != str(host["id"]) or depth != section or clear_height != height or side in seen:
                    raise ValueError(f"{err}: mismatched vehicle bay pair")
                seen.add(side)
                offset -= side * span
            elif owner in owners or owner in pairs:
                raise ValueError(f"{err}: duplicate vehicle frontage")
            else:
                owners.add(owner)
            if (abs(start_y-front_y) > .001 or abs(end_y-front_y) > .001
                    or width <= 0 or abs(width + 2*edge - span) > .001
                    or abs(offset-edge) > .001 or sill != 0 or not 0 < height <= wall_height):
                raise ValueError(f"{err}: aperture disagrees with frontage or host geometry")
            validated.add(identity)
    if any(len(seen) != 2 for _, _, _, seen in pairs.values()):
        raise ValueError("VEHICLE_OPENING_SOURCE: missing second vehicle bay")
    return frozenset(validated)


def validate_cased_opening_sources(floors: Sequence[Mapping[str, Any]]) -> frozenset[str]:
    """Authenticate unframed internal passages, carport sides and paired HIP terrace openings."""
    validated: set[str] = set()
    terrace_edges: dict[tuple[str, str], list[int]] = {}
    terrace_rule = "SC-2F-HIP/terrace-glass-balcony-v2"
    for floor in floors:
        floor_id = str(floor.get("floor_id") or "")
        rooms_by_id = {str(r.get("id") or ""): r for r in floor.get("rooms", ())}
        walls_by_id = {str(w.get("id") or ""): w for w in floor.get("wall_segments", ())}
        for opening in floor.get("openings", ()):
            subtype = opening.get("opening_subtype")
            props = opening.get("properties")
            is_cased = (
                subtype == CASED_OPENING_SUBTYPE
                or (isinstance(props, Mapping) and props.get("source_rule") == CASED_OPENING_RULE)
            )
            is_carport_side = (
                subtype == CARPORT_OPEN_SIDE_SUBTYPE
                or (isinstance(props, Mapping) and props.get("source_rule") == CARPORT_OPEN_SIDE_RULE)
            )
            is_terrace = isinstance(props, Mapping) and props.get("source_rule") == terrace_rule
            if not is_cased and not is_carport_side and not is_terrace:
                continue
            identity = str(opening.get("id") or "")
            err = f"UNFRAMED_OPENING_SOURCE: {identity}"
            expected_rule = CASED_OPENING_RULE if is_cased else CARPORT_OPEN_SIDE_RULE
            expected_subtype = CASED_OPENING_SUBTYPE if is_cased else CARPORT_OPEN_SIDE_SUBTYPE
            if is_terrace:
                expected_rule, expected_subtype = terrace_rule, "terrace_open_side"
            if (
                not identity
                or identity in validated
                or not isinstance(props, Mapping)
                or props.get("source_rule") != expected_rule
                or props.get("source_status") != "derived_preliminary"
                or opening.get("opening_type") != "opening"
                or opening.get("opening_subtype") != expected_subtype
                or not floor_id
                or str(opening.get("floor_id") or "") != floor_id
                or any(opening.get(k) is not None for k in ("swing_side", "swing_direction", "catalog_ref"))
                or any(
                    props.get(k) is not None
                    for k in ("assembly_profile", "section_assembly_profile", "assembly_catalog_ref", "assembly_input_ref")
                )
            ):
                raise ValueError(f"{err}: contradictory unframed aperture provenance")

            owner = str(opening.get("room_id") or "")
            host_id = str(opening.get("host_wall_segment_id") or "")
            host = walls_by_id.get(host_id)
            if owner not in rooms_by_id or host is None or str(host.get("room_id") or "") != owner:
                raise ValueError(f"{err}: missing host room or wall segment")
            if is_cased:
                target_id = str(opening.get("connects_to_room_id") or "")
                if not target_id or target_id not in rooms_by_id or target_id == owner:
                    raise ValueError(f"{err}: cased_opening requires valid adjacent room on same floor")

            def _num(v: object) -> float:
                if type(v) not in (int, float) or not math.isfinite(float(cast(int | float, v))):
                    raise ValueError(f"{err}: invalid source dimension")
                return float(cast(int | float, v))

            w_mm = _num(opening.get("width_mm"))
            h_mm = _num(opening.get("height_mm"))
            sill_mm = _num(opening.get("sill_height_mm"))
            pos_mm = _num(opening.get("position_along_wall_mm"))
            wall_h = _num(host.get("height_mm"))
            wall_len = math.hypot(
                _num(host.get("end_x_mm")) - _num(host.get("start_x_mm")),
                _num(host.get("end_y_mm")) - _num(host.get("start_y_mm")),
            )
            if is_terrace:
                order = host.get("segment_order")
                if (floor.get("floor_number") != 2 or rooms_by_id[owner].get("room_type") != "terrace"
                        or str(host.get("floor_id")) != floor_id or host.get("is_exterior") is not True
                        or host.get("is_structural") is not False or host.get("adjacent_wall_segment_id") is not None
                        or opening.get("connects_to_room_id") is not None or type(order) is not int
                        or props.get("engineering_review") != ["TERRACE_GUARD", "EDGE_CONNECTION", "DRAINAGE"]
                        or props.get("edge_basis") != "preliminary_solid_upstand"
                        or (sill_mm, pos_mm) != (200., 120.) or h_mm < 2600. or not w_mm > 0
                        or abs(w_mm + 2*pos_mm - wall_len) > .01 or abs(h_mm + sill_mm - wall_h) > .01):
                    raise ValueError(f"{err}: inconsistent HIP terrace edge or missing guard review")
                terrace_edges.setdefault((floor_id, owner), []).append(order)
            elif sill_mm != 0 or w_mm <= 0 or pos_mm < -0.01 or pos_mm + w_mm > wall_len + 0.01 or not 0 < h_mm <= wall_h:
                raise ValueError(f"{err}: aperture disagrees with host wall geometry")
            validated.add(identity)
    if any(sorted(orders) not in ([1, 2], [1, 4]) for orders in terrace_edges.values()):
        raise ValueError("UNFRAMED_OPENING_SOURCE: missing or duplicate HIP terrace edges")
    return frozenset(validated)


def screen_straight_vehicle_access(
    composition: Mapping[str, Any],
    opening_id: str,
    *,
    body_bounds_mm: Sequence[float],
    clearance_mm: float,
    envelope_basis_ref: str,
) -> dict[str, Any]:
    """Check an explicitly declared rectangle translated straight into one bay.

    Scope: axis-aligned rectangular sites, one road at local y-min, one
    authenticated unframed parking opening, and the supplied ground-floor
    walls, columns and other room polygons. A clear result is NOT vehicle,
    road/kerb, grade, height, turning or construction approval. No inferred
    obstacle inventory, source mutations or changes to legacy aperture gates.
    """
    from shapely.geometry import Polygon, box

    result: dict[str, Any] = {
        "schema": "scaffold.straight_vehicle_plan_screen/1",
        "scope": "planar_straight_translation_declared_walls_columns_and_rooms_only",
        "opening_id": opening_id, "envelope_basis_ref": envelope_basis_ref,
        "vehicle_access_approval": False, "status": "needs_data",
        "blocking_source_ids": [], "reasons": [],
    }

    def num(value: object) -> float:
        if type(value) not in (int, float):
            raise ValueError("invalid numeric geometry")
        n = float(cast(int | float, value))
        if not math.isfinite(n):
            raise ValueError("nonfinite geometry")
        return n

    def polygon(points: Any) -> Polygon:
        poly = Polygon([(num(x), num(y)) for x, y in points])
        if not poly.is_valid or poly.area <= 0:
            raise ValueError("invalid polygon")
        return poly

    try:
        if not isinstance(envelope_basis_ref, str) or not envelope_basis_ref.strip():
            raise ValueError("explicit nominal body basis required")
        margin = num(clearance_mm)
        x0, y0, x1, y1 = (num(v) for v in body_bounds_mm)
        if margin < 0 or x1 <= x0 or y1 <= y0:
            raise ValueError("invalid body bounds or clearance")
        floors = composition["floors"]
        ground, = [f for f in floors if f["floor_number"] == 1]
        fid = str(ground["floor_id"])
        if opening_id not in validate_vehicle_opening_sources(floors):
            raise ValueError("authenticated vehicle opening required")
        opening, = [o for o in ground["openings"] if str(o["id"]) == opening_id]
        owner, = [r for r in ground["rooms"] if str(r["id"]) == str(opening["room_id"])]
        host, = [w for w in ground["wall_segments"]
                 if str(w["id"]) == str(opening["host_wall_segment_id"])]
        site = composition["site_boundary"]
        lot = polygon(site["vertices"])
        sx0, sy0, sx1, sy1 = lot.bounds
        if not lot.equals(box(sx0, sy0, sx1, sy1)):
            raise ValueError("only rectangular site supported")
        (a, b), = site["road_frontage_edges"]
        va, vb = site["vertices"][a], site["vertices"][b]
        if {tuple(va), tuple(vb)} != {(sx0, sy0), (sx1, sy0)}:
            raise ValueError("only complete local y-min frontage supported")
        access, = [v for v in site["access_points"] if v["feature_type"] == "driveway_candidate"]
        side = access.get("requested_side_from_road")
        ax, ay = num(access["x_mm"]), num(access["y_mm"])
        if side not in (None, "left", "right") or ay != sy0 or not sx0 <= ax <= sx1:
            raise ValueError("invalid access intent/frontage")
        if side == "left" and ax > (sx0+sx1)/2 or side == "right" and ax < (sx0+sx1)/2:
            raise ValueError("access marker contradicts requested side")
        # Nominal envelope remains at fixed x for the entire translation.
        # It starts outside the source lot; only the sweep inside the lot
        # is checked. No credit for the unknown external approach.
        final = box(x0-margin, y0-margin, x1+margin, y1+margin)
        fx0, fy0, fx1, fy1 = final.bounds
        if fy0 < sy0:
            raise ValueError("final envelope starts outside frontage")
        sweep = box(fx0, sy0, fx1, fy1)
        result.update(
            clearance_mm=margin, body_bounds_mm=[x0,y0,x1,y1],
            sweep_bounds_mm=list(sweep.bounds), road_entry_x_mm=(x0+x1)/2,
            parking_room_id=str(owner["id"]), host_wall_id=str(host["id"]),
            floor_id=fid, requested_side_from_road=side,
        )
        reasons: list[str] = []
        if not lot.covers(sweep):
            reasons.append("sweep_outside_site")
        if not polygon(owner["boundary_vertices"]).covers(final):
            reasons.append("final_envelope_outside_parking")
        mid = (sx0+sx1)/2
        if (side == "left" and fx1 > mid) or (side == "right" and fx0 < mid):
            reasons.append("outside_requested_frontage_half")
        portal_start = num(host["start_x_mm"])+num(opening["position_along_wall_mm"])
        portal_end = portal_start+num(opening["width_mm"])
        if fx0 <= portal_start or fx1 >= portal_end or fy0 < num(host["start_y_mm"]):
            reasons.append("envelope_does_not_fit_front_portal")
        blockers: set[str] = set()
        identities: set[str] = set()

        def check(identity: Any, shape: Any) -> None:
            key = str(identity or "")
            if not key or key in identities:
                raise ValueError("missing or duplicate obstacle identity")
            identities.add(key)
            if sweep.intersects(shape):
                blockers.add(key)

        # The host opening is the only aperture credited; all other wall
        # openings are conservatively treated as solid for this narrow check.
        from shapely.geometry import LineString
        for wall in ground["wall_segments"]:
            if str(wall.get("floor_id")) != fid:
                raise ValueError("wall floor mismatch")
            axy = (num(wall["start_x_mm"]), num(wall["start_y_mm"]))
            bxy = (num(wall["end_x_mm"]), num(wall["end_y_mm"]))
            half = num(wall["thickness_mm"])/2
            if half <= 0 or axy == bxy:
                raise ValueError("invalid wall")
            shape = LineString([axy,bxy]).buffer(half, cap_style=2)
            if str(wall["id"]) == str(host["id"]):
                shape = shape.difference(box(portal_start, axy[1]-half, portal_end, axy[1]+half))
            check(wall["id"], shape)
        columns = [c for c in composition["columns"] if str(c["floor_id"]) == fid]
        if not columns:
            raise ValueError("no ground-column inventory; clearance not established")
        for c in columns:
            if c.get("source_status") not in ("preliminary", "derived_preliminary", "explicit_design_input", "verified", "confirmed", "approved"):
                raise ValueError("unresolved column source")
            x,y = num(c["x_mm"]),num(c["y_mm"])
            w,d = num(c["width_mm"]),num(c["depth_mm"])
            if w <= 0 or d <= 0:
                raise ValueError("invalid column footprint")
            check(c["id"],box(x-w/2,y-d/2,x+w/2,y+d/2))
        for room in ground["rooms"]:
            if str(room.get("floor_id")) != fid:
                raise ValueError("room floor mismatch")
            if str(room["id"]) != str(owner["id"]):
                check(room["id"],polygon(room["boundary_vertices"]))
        if blockers:
            reasons.append("declared_obstruction_intersects_sweep")
        result.update(status="blocked" if reasons else "clear_in_declared_plan",
                      blocking_source_ids=sorted(blockers), reasons=sorted(reasons),
                      declared_obstacle_count=len(identities),
                      ground_column_count=len(columns))
        return result
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
        result.update(status="needs_data", reasons=[str(exc)])
        return result
