"""Authorized new-run wall datum proposal;not beam or masonry design."""
from __future__ import annotations

from collections.abc import Iterator
from copy import deepcopy
import hashlib
from itertools import pairwise
import json
import math
from typing import Any, cast

from shapely import get_parts, union_all
from shapely.affinity import affine_transform, scale
from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Point, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry

from app.services.calculators.floor_plate_source import (
    derive_floor_plate_sources, read_floor_plate_region_mm, validate_floor_plate_sources,
)


WALL_DATUM_RULE = "SCAFFOLD-NEW-RUN-PRELIMINARY-WALL-DATUM/1"
WALL_HEAD_SCHEMA = "scaffold.nonbearing_wall_head/1"
PRELIMINARY_WALL_HEAD_CODE = "WH-150-RC-SLIP-PRELIMINARY"
_WALL_HEAD_CONCEPT_REFERENCE = "https://acsstainless.co.uk/products/wall-ties-restraint-fixings/head-restraints/"


def unresolved_wall_head_contacts(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Freeze a source-specific design input for partially covered wall heads."""
    walls = snapshot["walls"]
    by_id = {wall["id"]: wall for wall in walls}
    floor_list = sorted(snapshot["floors"], key=lambda floor: floor["level_z_m"])
    opening_ids: dict[str, list[str]] = {}
    for opening in snapshot["openings"]:
        opening_ids.setdefault(opening["wall_segment_id"], []).append(opening["id"])
    partial = {row["wall_id"] for row in snapshot["wall_datum_basis"]["preserved"]
               if row["reason"] == "not_fully_below_actual_net_slab"}

    def centreline(wall: dict[str, Any]) -> LineString:
        return LineString([(1000 * wall[f"{end}_x_m"], 1000 * wall[f"{end}_y_m"])
                          for end in ("start", "end")])

    findings = []
    for lower, upper in zip(floor_list, floor_list[1:]):
        region = read_floor_plate_region_mm(
            upper["floor_plate_source"], floor_id=upper["id"], floor_number=upper["floor_number"],
        )
        upper_walls = [wall for wall in walls if wall["floor_id"] == upper["id"] and wall["is_exterior"]]
        underside = (upper["level_z_m"] - upper["slab_thickness_m"]) * 1000
        for wall_id in sorted(partial):
            wall = by_id[wall_id]
            if wall["floor_id"] != lower["id"] or not wall["is_exterior"]:
                continue
            top = (lower["level_z_m"] + wall["height_m"]) * 1000
            if underside - top <= 1:
                continue
            line = centreline(wall)
            strip = line.buffer(wall["thickness_m"] * 500, cap_style=2)
            covered = strip.intersection(region)
            aligned_hosts = []
            for other in upper_walls:
                other_line = centreline(other)
                # Compare the axes, including collinear extensions placed outside the lower segment.
                if other_line.length <= 1:
                    continue
                start, end = line.coords
                dx, dy = end[0] - start[0], end[1] - start[1]
                if any(abs(dx * (point.y - start[1]) - dy * (point.x - start[0])) > line.length
                       for point in map(Point, other_line.coords)):
                    continue
                if covered.intersection(other_line.buffer(other["thickness_m"] * 500, cap_style=2)).area > 1e-6:
                    aligned_hosts.append(other["id"])
            if aligned_hosts:
                findings.append({
                    "wall_id": wall_id, "room_id": wall["room_id"],
                    "lower_floor_id": lower["id"], "upper_floor_id": upper["id"],
                    "upper_wall_ids": sorted(aligned_hosts), "opening_ids": sorted(opening_ids.get(wall_id, [])),
                    "slab_profile_sha256": upper["floor_plate_source"]["profile_sha256"],
                    "wall_top_mm": top, "slab_underside_mm": underside, "clearance_mm": underside - top,
                    "covered_footprint_mm": mapping(covered), "exposed_footprint_mm": mapping(strip.difference(region)),
                    "status": "NEEDS_EVIDENCE", "reason": "WALL_HEAD_ASSEMBLY_REQUIRED",
                })
    return findings


def _preliminary_wall_head(contact: dict[str, Any], wall: dict[str, Any]) -> dict[str, Any] | None:
    if (wall.get("wall_type_code") not in {"wall_brick_150_nonbearing", "stairwell_exterior_enclosure"}
            or wall.get("is_structural") is not False
            or not math.isclose(contact["clearance_mm"], 50., rel_tol=0., abs_tol=1.)):
        return None
    return {
        **{key: contact[key] for key in ("wall_id", "upper_floor_id", "slab_profile_sha256", "opening_ids")},
        "type": "nonbearing_movement_joint",
        "assembly_code": PRELIMINARY_WALL_HEAD_CODE,
        "product_detail_ref": _WALL_HEAD_CONCEPT_REFERENCE,
        "movement_basis_ref": "Level 2 preliminary movement allowance of 5 mm in each direction",
        "lateral_restraint_basis_ref": "Provide sliding lateral restraint to the actual concrete soffit footprint",
        "min_gap_mm": 40., "max_gap_mm": 60., "closing_movement_mm": 5., "opening_movement_mm": 5.,
    }


def propose_preliminary_wall_heads(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Select a Level 2 joint envelope for the modeled 50 mm clay-infill contacts."""
    walls = {wall["id"]: wall for wall in snapshot["walls"]}
    return [declaration for contact in unresolved_wall_head_contacts(snapshot)
            if (declaration := _preliminary_wall_head(contact, walls[contact["wall_id"]])) is not None]


def derive_wall_head_assemblies(
    snapshot: dict[str, Any], declarations: object,
) -> dict[str, Any]:
    """Bind a selected, dimensioned movement joint to a real frozen wall/slab contact."""
    if not isinstance(declarations, list):
        raise ValueError("WALL_HEAD_SOURCE: declarations must be a list")
    if declarations and "wall_datum_basis" not in snapshot:
        raise ValueError("WALL_HEAD_SOURCE: frozen wall datum is required")
    contacts = {row["wall_id"]: row for row in unresolved_wall_head_contacts(snapshot)} if declarations else {}
    walls = {row["id"]: row for row in snapshot["walls"]} if declarations else {}
    assemblies = []
    used = set()
    for declaration in declarations:
        if not isinstance(declaration, dict):
            raise ValueError("WALL_HEAD_SOURCE: assembly declaration must be an object")
        wall_id = declaration.get("wall_id")
        if not isinstance(wall_id, str) or wall_id in used or wall_id not in contacts:
            raise ValueError("WALL_HEAD_SOURCE: duplicate or ineligible wall")
        contact = contacts[wall_id]
        if (declaration.get("upper_floor_id") != contact["upper_floor_id"]
                or declaration.get("slab_profile_sha256") != contact["slab_profile_sha256"]):
            raise ValueError("WALL_HEAD_SOURCE: assembly references a different slab profile")
        if declaration.get("type") != "nonbearing_movement_joint":
            raise ValueError("WALL_HEAD_SOURCE: only nonbearing movement joints are supported")
        evidence = {key: declaration.get(key) for key in (
            "assembly_code", "product_detail_ref", "movement_basis_ref", "lateral_restraint_basis_ref",
        )}
        if any(not isinstance(value, str) or not value.strip() for value in evidence.values()):
            raise ValueError("WALL_HEAD_SOURCE: product, movement and lateral restraint evidence required")
        opening_ids = declaration.get("opening_ids")
        if not isinstance(opening_ids, list) or not all(isinstance(row, str) for row in opening_ids):
            raise ValueError("WALL_HEAD_SOURCE: explicit opening owner inventory required")
        if sorted(opening_ids) != contact["opening_ids"]:
            raise ValueError("WALL_HEAD_SOURCE: opening owner inventory differs from the frozen wall")
        limit_low, limit_high, down, up = (
            _number(declaration.get(key), f"wall_head.{key}") for key in (
                "min_gap_mm", "max_gap_mm", "closing_movement_mm", "opening_movement_mm",
            )
        )
        nominal = contact["clearance_mm"]
        tolerance = 1e-6
        if (min(limit_low, down, up) < 0 or limit_high <= limit_low or nominal - down <= 0
                or nominal - down < limit_low - tolerance or nominal + up > limit_high + tolerance):
            raise ValueError("WALL_HEAD_SOURCE: installed gap and movement exceed assembly limits")
        footprint = shape(contact["covered_footprint_mm"])
        if not footprint.is_valid or footprint.is_empty or footprint.area <= 1e-6:
            raise ValueError("WALL_HEAD_SOURCE: joint has no valid covered footprint")
        preliminary_basis = {}
        if evidence["assembly_code"] == PRELIMINARY_WALL_HEAD_CODE:
            if declaration != _preliminary_wall_head(contact, walls[wall_id]):
                raise ValueError("WALL_HEAD_SOURCE: preliminary concept requires a nominal 50 mm clay infill contact")
            preliminary_basis = {
                "movement_joint_design": {
                    "nominal_gap_mm": nominal,
                    "target_gap_range_mm": [limit_low, limit_high],
                    "assumed_closing_mm": down,
                    "assumed_opening_mm": up,
                    "method": "Fit a compressible joint and sliding lateral restraint only within the covered footprint",
                    "reference_scope": "Typical sliding restraint concept; no proprietary product has been selected",
                    "review_items": ["slab movement", "lateral load and restraint spacing", "anchor edge distance and embedment",
                                     "brick top course", "weather/fire/acoustic treatment as applicable"],
                    "review_status": "ENGINEER REVIEW REQUIRED",
                },
            }
        assemblies.append({
            "wall_id": wall_id,
            "room_id": contact["room_id"],
            "floor_id": contact["lower_floor_id"],
            "upper_floor_id": contact["upper_floor_id"],
            "opening_ids": contact["opening_ids"],
            "slab_profile_sha256": contact["slab_profile_sha256"],
            "footprint_mm": contact["covered_footprint_mm"],
            "bottom_z_mm": contact["wall_top_mm"],
            "top_z_mm": contact["slab_underside_mm"],
            "nominal_void_volume_m3": footprint.area * nominal / 1e9,
            **evidence,
            **preliminary_basis,
            "status": "PRELIMINARY",
            "engineer_review": "PENDING",
            "supports_gravity": False,
        })
        used.add(wall_id)
    return {"schema": WALL_HEAD_SCHEMA, "declarations": deepcopy(declarations),
            "assemblies": sorted(assemblies, key=lambda row: row["wall_id"])}


def read_wall_head_assemblies(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    basis = snapshot.get("wall_head_assemblies")
    if basis is None:
        return []
    if not isinstance(basis, dict) or basis.get("schema") != WALL_HEAD_SCHEMA:
        raise ValueError("WALL_HEAD_SOURCE: unsupported frozen assembly")
    derived = derive_wall_head_assemblies(snapshot, basis.get("declarations"))
    # JSON round-trips turn coordinate tuples into lists without changing geometry.
    if json.dumps(derived, sort_keys=True, allow_nan=False) != json.dumps(basis, sort_keys=True, allow_nan=False):
        raise ValueError("WALL_HEAD_SOURCE: frozen assembly differs from its slab and wall source")
    return cast(list[dict[str, Any]], derived["assemblies"])


def _contact_polygons(geometry: BaseGeometry) -> Iterator[Polygon]:
    if isinstance(geometry, Polygon) and geometry.area > 0:
        yield geometry
    elif isinstance(geometry, (GeometryCollection, MultiPolygon)):
        for part in geometry.geoms:
            yield from _contact_polygons(part)


def measure_wall_head_contact(wall: dict[str, Any], head: dict[str, Any]) -> dict[str, Any]:
    """Measure the unbroken longitudinal contact and any slab setback within it."""
    x, y = (wall[f"start_{axis}_m"] * 1000 for axis in ("x", "y"))
    dx, dy = (wall[f"end_{axis}_m"] * 1000 - start for axis, start in (("x", x), ("y", y)))
    span = math.hypot(dx, dy)
    u, v = dx / span, dy / span
    local = affine_transform(shape(head["footprint_mm"]), [u, v, -v, u, -u * x - v * y, v * x - u * y])
    # A slab intersection can also contain isolated touching lines or points.
    parts = list(_contact_polygons(local))
    intervals: list[list[float]] = []
    for start, _, end, _ in sorted(polygon.bounds for polygon in parts):
        if intervals and start <= intervals[-1][1] + 1e-6:
            intervals[-1][1] = max(intervals[-1][1], end)
        else:
            intervals.append([start, end])
    contact_m = sum(end - start for start, end in intervals) / 1000
    rings = [ring for part in parts for ring in (part.exterior, *part.interiors)]
    orthogonal = all(abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6
                     for ring in rings for a, b in pairwise(ring.coords))
    bands: list[dict[str, Any]] = []
    if orthogonal:
        area_contact = union_all(parts)
        stations = sorted({round(x_mm, 6) for ring in rings for x_mm, _ in ring.coords})
        extent = wall["thickness_m"] * 1000
        for start, end in pairwise(stations):
            middle = (start + end) / 2
            section = area_contact.intersection(LineString([(middle, -extent), (middle, extent)]))
            strips = sorted([round(part.bounds[1], 6), round(part.bounds[3], 6)]
                            for part in get_parts(section) if part.length > 1e-6)
            if strips:
                bands.append({"start_mm": start, "end_mm": end, "support_strips_mm": strips})
    return {
        "method": "scaffold.wall-head-contact/1",
        "wall_span_m": round(span / 1000, 6),
        "covered_length_m": round(contact_m, 6),
        "covered_intervals_mm": [[round(start, 6), round(end, 6)] for start, end in intervals],
        "constant_width_bands": bands,
        "axis_basis": "Station from the wall start. Transverse offset is positive to the left of the wall axis.",
    }


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"WALL_DATUM_SOURCE:{path}: finite source number required")
    return float(value)


def _basis_hash(snapshot: dict[str, Any]) -> str:
    basis = {key: snapshot[key] for key in (
        "project_id", "spec_id", "design_run_id", "floors", "rooms", "walls", "boundaries", "openings")}
    basis["stair_shafts"] = snapshot["ancillary_geometry"].get("stair_shafts", [])
    return hashlib.sha256(json.dumps(basis, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def propose_wall_datum(snapshot: dict[str, Any], policy: str) -> dict[str, Any]:
    """Return a private proposal only when an explicit NEW-run marker requests it."""
    if policy != WALL_DATUM_RULE:
        raise ValueError("WALL_DATUM_SOURCE: unsupported new-run policy")
    if "wall_datum_basis" in snapshot:
        raise ValueError("WALL_DATUM_SOURCE: do not derive an already frozen proposal")
    profiles = validate_floor_plate_sources(snapshot)
    if profiles is None:
        raise ValueError("WALL_DATUM_SOURCE: actual net floor profiles required")
    proposal = deepcopy(snapshot)
    floors = sorted(proposal["floors"], key=lambda row: _number(row["level_z_m"], "floor.level_z_m"))
    if any(a["level_z_m"] >= b["level_z_m"] for a, b in zip(floors, floors[1:])):
        raise ValueError("WALL_DATUM_SOURCE: ambiguous floor levels")
    rooms = {row["id"]: row for row in proposal["rooms"]}
    protected = {identity for identity, room in rooms.items()
                 if room.get("status") != "preliminary" or room.get("source") != "ai"}
    for key in ("walls", "boundaries", "openings"):
        protected.update(row["room_id"] for row in proposal[key]
            if row.get("status") != "preliminary" or row.get("source") != "ai"
            or row.get("source_geometry_design_run_id") is not None)
    changes = []
    preserved = []
    for lower, upper in zip(floors, floors[1:]):
        target = (_number(upper["level_z_m"], "upper.level_z_m")
                  - _number(upper["slab_thickness_m"], "upper.slab_thickness_m")
                  - _number(lower["level_z_m"], "lower.level_z_m"))
        if target <= 0:
            raise ValueError(f"WALL_DATUM_SOURCE:{lower['id']}: nonpositive slab underside clearance")
        region_mm = read_floor_plate_region_mm(upper["floor_plate_source"],
            floor_id=upper["id"], floor_number=upper["floor_number"])
        region = scale(region_mm, xfact=.001, yfact=.001, origin=(0, 0))
        for wall in proposal["walls"]:
            if wall["floor_id"] != lower["id"]:
                continue
            identity = wall["id"]
            if wall["room_id"] in protected or lower.get("status") != "preliminary" or wall.get("is_structural"):
                preserved.append({"wall_id": identity, "reason": "protected_source"})
                continue
            points = [(_number(wall[a], f"{identity}.{a}"), _number(wall[b], f"{identity}.{b}"))
                      for a, b in (("start_x_m", "start_y_m"), ("end_x_m", "end_y_m"))]
            thickness = _number(wall["thickness_m"], f"{identity}.thickness_m")
            height = _number(wall["height_m"], f"{identity}.height_m")
            length = math.dist(*points)
            if min(thickness, height, length) <= 0:
                raise ValueError(f"WALL_DATUM_SOURCE:{identity}: nonpositive wall geometry")
            strip = LineString(points).buffer(thickness/2, cap_style=2)
            if not region.buffer(1e-9).covers(strip):
                preserved.append({"wall_id": identity, "reason": "not_fully_below_actual_net_slab"})
                continue
            for opening in proposal["openings"]:
                if opening["wall_segment_id"] == identity:
                    head = (_number(opening["sill_height_m"], f"{opening['id']}.sill_height_m")
                            + _number(opening["height_m"], f"{opening['id']}.height_m"))
                    if head > target+1e-9:
                        raise ValueError(f"WALL_DATUM_SOURCE:{identity}: opening {opening['id']} exceeds proposed wall top")
            ceiling = rooms[wall["room_id"]].get("ceiling_finish")
            if isinstance(ceiling, dict) and _number(ceiling["height_above_floor_mm"], "ceiling.height_above_floor_mm")/1000 > target+1e-9:
                raise ValueError(f"WALL_DATUM_SOURCE:{identity}: explicit ceiling exceeds proposed wall top")
            if math.isclose(height, target, rel_tol=0., abs_tol=1e-9):
                continue
            wall["height_m"] = target
            changes.append({"wall_id": identity, "room_id": wall["room_id"], "floor_id": lower["id"],
                "upper_floor_id": upper["id"], "before_height_m": height, "after_height_m": target,
                "source_length_m": length, "gross_side_area_before_m2": length*height,
                "gross_side_area_after_m2": length*target, "gross_side_area_delta_m2": length*(target-height)})
    # The profile digest binds wall source as well as XY:rebuild,never patch a hash.
    rebuilt = {str(row["floor_id"]): row for row in derive_floor_plate_sources(proposal)}
    for floor in proposal["floors"]:
        floor["floor_plate_source"] = deepcopy(rebuilt[floor["id"]])
    for row in changes:
        row["upper_floor_profile_sha256"] = rebuilt[row["upper_floor_id"]]["profile_sha256"]
    delta = math.fsum(row["gross_side_area_delta_m2"] for row in changes)
    proposal["wall_datum_basis"] = {
        "schema": "scaffold.wall_datum_basis/1", "source_rule": WALL_DATUM_RULE,
        "source_before_sha256": _basis_hash(snapshot), "source_status": "derived_preliminary",
        "review_status": "needs_engineer_review",
        "quantity_scope": "gross one-side area per source segment;not deduplicated masonry/BOQ or structural approval",
        "formula_id": "SOURCE-WALL-LENGTH-TIMES-DATUM-HEIGHT/1",
        "changes": sorted(changes, key=lambda row: row["wall_id"]),
        "preserved": sorted(preserved, key=lambda row: row["wall_id"]),
        "gross_side_area_delta_m2": delta,
        "statement": (f"Proposed {len(changes)} preliminary wall heights to actual next slab underside; "
                      f"gross source-segment side-area change {delta:.6f} m2; "
                      "protected/void/setback walls unchanged; engineer review required."),
    }
    return proposal


def read_wall_datum_basis(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    """Validate supplied derivation only;absence never triggers a proposal."""
    if "wall_datum_basis" not in snapshot:
        return None
    basis = snapshot["wall_datum_basis"]
    if not isinstance(basis, dict) or basis.get("source_rule") != WALL_DATUM_RULE:
        raise ValueError("WALL_DATUM_SOURCE: invalid frozen basis")
    changes = basis.get("changes")
    if not isinstance(changes, list):
        raise ValueError("WALL_DATUM_SOURCE: frozen changes must be a list")
    before = deepcopy(snapshot)
    before.pop("wall_datum_basis")
    walls = {row["id"]: row for row in before["walls"]}
    seen = set()
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("WALL_DATUM_SOURCE: frozen change must be an object")
        identity = change.get("wall_id")
        if not isinstance(identity, str) or identity not in walls or identity in seen:
            raise ValueError("WALL_DATUM_SOURCE: missing or duplicate derivation wall")
        seen.add(identity)
        after_height = _number(change.get("after_height_m"), f"{identity}.after_height_m")
        if walls[identity]["height_m"] != after_height:
            raise ValueError(f"WALL_DATUM_SOURCE:{identity}: frozen height differs from derivation")
        walls[identity]["height_m"] = _number(change.get("before_height_m"), f"{identity}.before_height_m")
    rebuilt = {str(row["floor_id"]): row for row in derive_floor_plate_sources(before)}
    for floor in before["floors"]:
        floor["floor_plate_source"] = deepcopy(rebuilt[floor["id"]])
    expected = propose_wall_datum(before, WALL_DATUM_RULE)
    if expected != snapshot:
        raise ValueError("WALL_DATUM_SOURCE: frozen source,quantity or disclosure drift")
    return deepcopy(basis)
