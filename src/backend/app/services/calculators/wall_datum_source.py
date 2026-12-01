"""Authorized new-run wall datum proposal;not beam or masonry design."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from typing import Any

from shapely.affinity import scale
from shapely.geometry import LineString

from app.services.calculators.floor_plate_source import (
    derive_floor_plate_sources, read_floor_plate_region_mm, validate_floor_plate_sources,
)


WALL_DATUM_RULE = "SCAFFOLD-NEW-RUN-PRELIMINARY-WALL-DATUM/1"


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
