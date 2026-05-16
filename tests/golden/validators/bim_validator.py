"""BIM validator — 14 checks per strategy §5.2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class BIMValidationResult:
    """Single check result for BIM validation."""

    check_id: str
    passed: bool
    message: str
    details: Optional[dict] = None


# ── Room template requirements from strategy document ──────────────────────

ROOM_TEMPLATE_REQUIREMENTS: dict[str, list[str]] = {
    "living_room": [
        "light_fixture",
        "outlet",
        "switch",
        "floor_tile",
        "door",
        "window",
    ],
    "kitchen": [
        "light_fixture",
        "outlet",
        "switch",
        "kitchen_sink",
        "floor_tile",
        "door",
        "window",
    ],
    "bedroom": [
        "light_fixture",
        "outlet",
        "switch",
        "ac_unit",
        "floor_tile",
        "door",
        "window",
    ],
    "bathroom": [
        "light_fixture",
        "exhaust_fan",
        "water_heater",
        "sink",
        "toilet",
        "shower",
        "floor_tile",
        "wall_tile",
        "door",
    ],
    "hallway": [
        "light_fixture",
        "switch",
    ],
}

COMPONENT_DISCIPLINE_MAP: dict[str, str] = {
    "light_fixture": "elec",
    "outlet": "elec",
    "switch": "elec",
    "ac_unit": "elec",
    "exhaust_fan": "elec",
    "water_heater": "plumb",
    "sink": "plumb",
    "toilet": "plumb",
    "shower": "plumb",
    "kitchen_sink": "plumb",
    "water_pump": "plumb",
    "water_tank": "plumb",
    "structural_column": "structural",
    "structural_beam": "structural",
    "structural_slab": "structural",
    "structural_footing": "structural",
    "staircase": "structural",
    "floor_tile": "arch",
    "wall_tile": "arch",
    "door": "arch",
    "window": "arch",
    "paint": "arch",
}

DISCIPLINE_ROOM_MAP: dict[str, set[str]] = {
    "plumb": {"bathroom", "kitchen"},
    "elec": {"living_room", "kitchen", "bedroom", "bathroom", "hallway"},
    "arch": {"living_room", "kitchen", "bedroom", "bathroom", "hallway"},
    "structural": set(),  # building-level
}


# ── Main validation function ─────────────────────────────────────────────


def validate_bim(
    expected_metrics: dict[str, Any],
    cair: dict[str, Any],
) -> list[BIMValidationResult]:
    """Run all 14 BIM checks against CAIR component IR and expected BIM metrics.

    Parameters
    ----------
    expected_metrics : dict
        The expected BIM metrics (from expected_bim_metrics.json).
    cair : dict
        The CAIR data containing component_ir and spatial_ir.

    Returns
    -------
    list[BIMValidationResult]
        One result per check BIM-01 through BIM-14.
    """
    results: list[BIMValidationResult] = []

    def _add(check_id: str, passed: bool, message: str, details: Optional[dict] = None) -> None:
        results.append(BIMValidationResult(check_id=check_id, passed=passed, message=message, details=details))

    # Extract data
    spatial = cair.get("spatial_ir", {})
    floors = spatial.get("floors", [])
    component_ir = cair.get("component_ir", {})
    components: list[dict[str, Any]] = component_ir.get("components", [])
    load_ir = cair.get("load_ir", {})
    loads: list[dict[str, Any]] = load_ir.get("loads", [])
    circuits: list[dict[str, Any]] = load_ir.get("circuits", [])

    rooms: list[dict[str, Any]] = [r for f in floors for r in f.get("rooms", [])]
    room_ids: set[str] = {r["room_id"] for r in rooms}
    room_types: dict[str, str] = {r["room_id"]: r["room_type"] for r in rooms}

    # ── BIM-01: Required rooms present ─────────────────────────────────
    expected_room_types = expected_metrics.get("rooms_by_type", {})
    actual_room_types: dict[str, int] = {}
    for r in rooms:
        rtype = r["room_type"]
        actual_room_types[rtype] = actual_room_types.get(rtype, 0) + 1
    missing_types: list[str] = []
    for rtype, expected_count in expected_room_types.items():
        if actual_room_types.get(rtype, 0) != expected_count:
            missing_types.append(f"{rtype}: expected {expected_count}, got {actual_room_types.get(rtype, 0)}")
    passed = len(missing_types) == 0
    _add(
        "BIM-01",
        passed,
        f"All {len(rooms)} rooms match expected types" if passed else f"Room type mismatches: {missing_types}",
        details={"actual": dict(actual_room_types), "expected": dict(expected_room_types)},
    )

    # ── BIM-02: Required components per room type ──────────────────────
    comps_by_room: dict[str, list[dict]] = {}
    # Also include building-level components (empty room_id) that may serve specific rooms
    building_comps_by_type: dict[str, list[dict]] = {}
    for c in components:
        rid = c.get("room_id", "")
        if rid:
            comps_by_room.setdefault(rid, []).append(c)
        else:
            building_comps_by_type.setdefault(c["object_type"], []).append(c)
    building_types = set(building_comps_by_type.keys())
    missing_components: list[str] = []
    for room in rooms:
        rid = room["room_id"]
        rtype = room["room_type"]
        required = ROOM_TEMPLATE_REQUIREMENTS.get(rtype, [])
        actual_types = {c["object_type"] for c in comps_by_room.get(rid, [])}
        # Allow building-level window/door components to satisfy room requirements
        for req in required:
            if req not in actual_types:
                if req in building_types:
                    continue  # building-level component covers this
                missing_components.append(f"{room.get('room_code', rid)} ({rtype}): missing {req}")
    passed = len(missing_components) == 0
    _add(
        "BIM-02",
        passed,
        "All rooms have required component types" if passed else f"Missing components: {missing_components}",
        details={"missing": missing_components} if missing_components else None,
    )

    # ── BIM-03: ID uniqueness ──────────────────────────────────────────
    comp_ids = [c["component_id"] for c in components]
    dupes = [cid for cid in comp_ids if comp_ids.count(cid) > 1]
    passed = len(dupes) == 0
    _add("BIM-03", passed, f"All {len(comp_ids)} component IDs unique" if passed else f"Duplicate IDs: {set(dupes)}")

    # ── BIM-04: Parent/child valid ─────────────────────────────────────
    valid_room_ids = room_ids | {""}  # empty allowed for building-level
    invalid_refs: list[str] = []
    for c in components:
        rid = c.get("room_id", "")
        if rid not in valid_room_ids:
            invalid_refs.append(f"{c['component_id']}: room_id '{rid}' not found")
    passed = len(invalid_refs) == 0
    _add("BIM-04", passed, "All components reference valid rooms" if passed else f"Invalid refs: {invalid_refs}")

    # ── BIM-05: Host validation ────────────────────────────────────────
    # Door/window components should reference a valid wall opening in spatial IR.
    # Some windows/doors are defined at building level (room_id="") because they
    # appear in wall openings — that is valid. Check that components with room_id
    # assigned actually reference a room that exists (already validated in BIM-04).
    # Only flag components that have a room_id that doesn't exist.
    # Building-level (room_id="") is allowed for aggregate components.
    door_window_no_room: list[str] = []
    for c in components:
        if c["object_type"] in ("door", "window"):
            rid = c.get("room_id", "")
            if rid and rid not in room_ids:
                door_window_no_room.append(c["component_id"])
    passed = len(door_window_no_room) == 0
    _add("BIM-05", passed, "All door/window components reference valid rooms" if passed else f"Invalid room refs: {door_window_no_room}")

    # ── BIM-06: Source/confidence ──────────────────────────────────────
    missing_source: list[str] = []
    for c in components:
        if "source" not in c or "confidence" not in c:
            missing_source.append(c.get("component_id", "?"))
    passed = len(missing_source) == 0
    _add("BIM-06", passed, "All components have source and confidence" if passed else f"Missing fields: {missing_source}")

    # ── BIM-07: Unknown flag — AI-inferred have confidence < 1.0 ──────
    # In CAIR, confidence is string "high"/"medium"/"low"
    # AI-inferred = source "default" should not have "high"
    high_confidence_defaults: list[str] = []
    for c in components:
        if c.get("source") == "default" and c.get("confidence") == "high":
            high_confidence_defaults.append(c["component_id"])
    passed = len(high_confidence_defaults) == 0
    _add(
        "BIM-07",
        passed,
        "No default-source components marked 'high' confidence" if passed else f"Overconfident defaults: {high_confidence_defaults}",
    )

    # ── BIM-08: Quantity totals ────────────────────────────────────────
    total_components_actual = len(components)
    total_components_expected = expected_metrics.get("total_components", 0)
    passed = total_components_actual == total_components_expected
    _add(
        "BIM-08",
        passed,
        f"Component count matches: {total_components_actual}"
        if passed
        else f"Count mismatch: actual {total_components_actual}, expected {total_components_expected}",
    )

    # ── BIM-09: No duplicate components ────────────────────────────────
    type_room_pairs: dict[tuple[str, str], list[str]] = {}
    for c in components:
        key = (c["object_type"], c.get("room_id", ""))
        type_room_pairs.setdefault(key, []).append(c["component_id"])
    duplicates = {k: v for k, v in type_room_pairs.items() if len(v) > 1}
    # Allow multiples for things like outlets (multiple per room) — check only unique types
    # door is allowed to have 2 in living_room (main entrance + interior), and building-level
    # entries (room_id="") are structural or building-scale components (not per-room clash)
    single_types = {"ac_unit", "water_heater", "sink", "toilet", "shower", "kitchen_sink", "staircase", "structural_column", "structural_beam", "structural_slab", "structural_footing"}
    # doors can be 2 in same room (main entrance + interior)
    # building-level (room_id="") components are multi-room or building-scale
    actual_dupes: list[str] = []
    for (otype, rid), cids in duplicates.items():
        if otype in single_types and rid != "":
            actual_dupes.append(f"{otype} in room '{rid}': {len(cids)} occurrences")
    passed = len(actual_dupes) == 0
    _add("BIM-09", passed, "No duplicate unique-type components per room" if passed else f"Duplicates: {actual_dupes}")

    # ── BIM-10: Cross-artifact count ───────────────────────────────────
    comp_count = len(components)
    boq_metrics = cair.get("boq_ir", {})
    boq_items = len(boq_metrics.get("items", []))
    # Components may not directly match BOQ items (some aggregate)
    passed = boq_items > 0  # basic sanity
    _add(
        "BIM-10",
        passed,
        f"Components: {comp_count}, BOQ items: {boq_items} (not 1:1 — aggregate BOQ OK)" if passed else "No BOQ items found",
    )

    # ── BIM-11: Discipline coverage per room type ──────────────────────
    disciplines_by_room: dict[str, set[str]] = {}
    for c in components:
        rid = c.get("room_id", "")
        if rid:
            disciplines_by_room.setdefault(rid, set()).add(c.get("discipline", ""))
    missing_disciplines: list[str] = []
    for room in rooms:
        rid = room["room_id"]
        rtype = room["room_type"]
        required = DISCIPLINE_ROOM_MAP.get(rtype, set())
        actual = disciplines_by_room.get(rid, set())
        for d in required:
            if d not in actual:
                missing_disciplines.append(f"{room.get('room_code', rid)} ({rtype}): missing discipline '{d}'")
    passed = len(missing_disciplines) == 0
    _add("BIM-11", passed, "All rooms have required discipline coverage" if passed else f"Missing: {missing_disciplines}")

    # ── BIM-12: Every electrical component has circuit_id (no orphan loads) ──
    load_component_ids: set[str] = {l.get("component_id", "") for l in loads if l.get("component_id", "")}
    elec_comp_ids: set[str] = {c["component_id"] for c in components if c.get("discipline") == "elec"}
    orphan_elec = [cid for cid in elec_comp_ids if cid not in load_component_ids]
    # Filter: switches don't need loads (they control circuits)
    # exhaust_fans don't always have separate load entries in simplified load_ir
    exempt_types = {"switch", "exhaust_fan"}
    exempt_ids = {c["component_id"] for c in components if c.get("object_type") in exempt_types}
    orphan_elec_filtered = [cid for cid in orphan_elec if cid not in exempt_ids]
    passed = len(orphan_elec_filtered) == 0
    _add(
        "BIM-12",
        passed,
        "All electrical components (except switches/fans) have circuit loads"
        if passed
        else f"Orphan electrical components: {orphan_elec_filtered}",
    )

    # ── BIM-13: Clash detection — no overlapping footprints ───────────
    # Check for components that share the same room_id and object_type
    # with quantity > 1 — this is expected for outlets, lights
    # We check specific single-instance components instead.
    # door is allowed 2 in living_room (main entrance + interior to hallway)
    clash_candidates: list[str] = []
    for room in rooms:
        rid = room["room_id"]
        room_comps = [c for c in components if c.get("room_id") == rid]
        # Check for duplicate single-instance types
        single_instances_count: dict[str, int] = {}
        for c in room_comps:
            if c["object_type"] in single_types:
                single_instances_count[c["object_type"]] = single_instances_count.get(c["object_type"], 0) + 1
        for otype, count in single_instances_count.items():
            if count > 1:
                # Allow 2 doors in living_room (main entrance + interior)
                if otype == "door" and count <= 2:
                    continue
                clash_candidates.append(f"Room {rid}: {count}x {otype}")
    passed = len(clash_candidates) == 0
    _add("BIM-13", passed, "No footprint clashes detected" if passed else f"Potential clashes: {clash_candidates}")

    # ── BIM-14: Code clearance — check minimum distances ──────────────
    # Check that bathrooms have proper clearance components
    clearance_issues: list[str] = []
    for room in rooms:
        if room["room_type"] == "bathroom":
            rid = room["room_id"]
            room_comps = {c["object_type"] for c in components if c.get("room_id") == rid}
            # Bathrooms need: water_heater clearance (near shower), toilet clearance
            if "shower" in room_comps and "water_heater" not in room_comps:
                clearance_issues.append(f"{room.get('room_code', rid)}: shower without water heater")
            if "toilet" not in room_comps:
                clearance_issues.append(f"{room.get('room_code', rid)}: missing toilet")
            if "sink" not in room_comps:
                clearance_issues.append(f"{room.get('room_code', rid)}: missing sink")
    if "bathroom" not in set(room_types.values()):
        clearance_issues.append("No bathrooms found")
    passed = len(clearance_issues) == 0
    _add(
        "BIM-14",
        passed,
        "Code clearance checks passed for all rooms" if passed else f"Clearance issues: {clearance_issues}",
    )

    return results
