"""Bounded minimum-weight search using declared RHS member resistance checks.

Selection is conditional member screening. Joint, restraint applicability,
assemblies and whole-roof approval retain their existing source boundaries.
"""
from __future__ import annotations

import json
import math
from copy import deepcopy
from typing import Any

SCHEMA = "scaffold.roof_framing_search_input/1"
MAX_CANDIDATES = 8


def validate_search_declaration(raw: Any) -> dict[str, Any]:
    from app.services.calculators.roof_framing_draft import (
        _fail,
        _number,
        _profile,
        _text,
    )

    fields = {"schema", "profile_id", "profile_version", "basis_ref", "candidate_profiles",
              "strength_combinations", "serviceability_combinations", "serviceability"}
    if not isinstance(raw, dict) or set(raw) != fields or raw.get("schema") != SCHEMA:
        _fail("candidate_search", "complete bounded search declaration required")
    for key in ("profile_id", "profile_version", "basis_ref"):
        _text(raw[key], "candidate_search."+key)
    candidates = raw["candidate_profiles"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= MAX_CANDIDATES:
        _fail("candidate_search", "one to eight complete candidate profiles required")
    profiles = [_profile(candidate) for candidate in candidates]
    names = [profile["profile_id"] for profile in profiles]
    if len(set(names)) != len(names):
        _fail("candidate_search", "unique candidate profile identities required")
    for key in ("strength_combinations", "serviceability_combinations"):
        cases = raw[key]
        if not isinstance(cases, list) or not cases or any(not isinstance(case, str) for case in cases):
            _fail("candidate_search."+key, "explicit nonempty combination inventory required")
        if len(set(cases)) != len(cases):
            _fail("candidate_search."+key, "duplicate combination")
        for case in cases:
            _text(case, "candidate_search."+key)
    common_loads = None
    for profile in profiles:
        gravity = profile.get("gravity_analysis")
        methods = {"axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "rhs_member_stability_basis"}
        if (profile["seed_section"]["kind"] != "rectangular_hollow_catalog"
                or not isinstance(gravity, dict) or not methods <= gravity.keys()
                or not isinstance(gravity["section_bending_rating"], dict)
                or "linear_interaction_basis_ref" not in gravity["section_bending_rating"]):
            _fail("candidate_search", "each candidate requires catalog RHS and the declared supported member methods")
        # The current objective ranks analytical member-axis volume only.
        # Do not silently compare it with a fitted assembly's added weight.
        if "joint_self_weight_by_roof" in gravity:
            _fail("candidate_search", "joint self-weight requires a fitted assembly weight objective")
        if "physical_member_self_weight_by_roof" in gravity:
            _fail("candidate_search", "physical member self-weight requires a fitted assembly weight objective")
        if "assembly_seats_by_roof" in gravity:
            _fail("candidate_search", "fitted assembly seats require a fitted assembly weight objective")
        if "bearing_links_by_roof" in gravity:
            _fail("candidate_search", "physical bearing links require a fitted assembly weight objective")
        requested = set(raw["strength_combinations"]) | set(raw["serviceability_combinations"])
        if requested != gravity["combinations"].keys():
            _fail("candidate_search", "every candidate combination must be classified as strength or serviceability")
        loads = {key: gravity.get(key) for key in (
            "projected_dead_kn_m2", "projected_live_kn_m2", "additional_vertical_pressures",
            "combinations", "restraints", "restraint_basis_ref")}
        if common_loads is not None and loads != common_loads:
            _fail("candidate_search", "candidate loads, combinations and support restraints must be identical")
        common_loads = loads
    limits = raw["serviceability"]
    if not isinstance(limits, dict) or set(limits) != {"basis_ref", "span_ratio", "maximum_displacement_mm"}:
        _fail("candidate_search.serviceability", "sourced span-ratio and absolute displacement limits required")
    _text(limits["basis_ref"], "candidate_search.serviceability.basis_ref")
    for key in ("span_ratio", "maximum_displacement_mm"):
        _number(limits[key], "candidate_search.serviceability."+key)
    return deepcopy(raw)


def _member_screen(
    reports: dict[str, Any], declaration: dict[str, Any],
) -> dict[str, Any]:
    """Bound member extrema across all requested cases without joint approval."""
    from app.services.calculators.roof_framing_draft import _fail

    strength: list[tuple[float, str, str, str]] = []
    displacements: list[tuple[float, str, str, str]] = []
    reasons: set[str] = set()
    missing_connection_ends = 0
    missing_vertical_ratings = 0
    limits = declaration["serviceability"]
    for roof_id, report in sorted(reports.items()):
        if report is None or not report.get("members"):
            _fail("candidate_search", "complete actual frame result required")
        for member in report["members"]:
            for case in declaration["strength_combinations"]:
                result = member["combinations"][case]
                required = {"linear_section_interaction", "rhs_shear_torsion_screen", "rhs_member_stability_check"}
                if not required <= result.keys():
                    _fail("candidate_search", "missing computed member method")
                section, shear, stability = (result[key] for key in (
                    "linear_section_interaction", "rhs_shear_torsion_screen", "rhs_member_stability_check"))
                # Add the full shear/torsion bound to both section and stability
                # bounds, so separate sub-checks cannot hide concurrent demand.
                ratio = max(section["utilization_upper_bound"], stability["equation_6_61_upper_bound"],
                            stability["equation_6_62_upper_bound"]) + shear["sum_of_absolute_ratios"]
                strength.append((ratio, roof_id, member["member_id"], case))
                if not section["within_table"] or not stability["within_table_and_factor_bounds"]:
                    reasons.add("member_method_outside_declared_bounds")
            allowed_mm = min(member["span_m"]*1000/limits["span_ratio"], limits["maximum_displacement_mm"])
            if not math.isfinite(allowed_mm) or allowed_mm <= 0:
                _fail("candidate_search.serviceability", "displacement bound exceeds finite calculation range")
            for case in declaration["serviceability_combinations"]:
                result = member["combinations"][case]
                peaks = [max(map(abs, result["local_"+axis+"_range_m"])) for axis in ("dx", "dy", "dz")]
                # Independent component maxima bound the displacement norm at
                # every station, including extrema between sample stations.
                ratio = math.hypot(*peaks)*1000/allowed_mm
                displacements.append((ratio, roof_id, member["member_id"], case))
        for contact in report["bearing_contact_demands"].values():
            check = contact.get("vertical_check")
            missing_vertical_ratings += check is None
            if check and any(not row["passes"] for row in check["combinations"].values()):
                reasons.add("declared_vertical_contact_shortfall")
            envelope = contact.get("contact_envelope_check")
            if envelope and any(not row["passes"] for row in envelope["combinations"].values()):
                reasons.add("declared_contact_envelope_shortfall")
        for ends in report.get("member_on_joint_global_actions", {}).values():
            missing_connection_ends += sum("connection_end_check" not in end for end in ends)
            if any(not end["connection_end_check"]["within_declared_envelope"]
                   for end in ends if "connection_end_check" in end):
                reasons.add("declared_connection_component_shortfall")
        for member_ends in report.get("bending_end_release_checks", {}).values():
            for end in member_ends.values():
                rotation = end.get("rotation_capacity_check")
                if rotation and any(not row["passes"] for row in rotation["combinations"].values()):
                    reasons.add("declared_end_rotation_shortfall")
        fit = report.get("section_fit_check")
        if fit and not fit["passes"]:
            reasons.add("declared_member_section_overlap")
        joints = report.get("fitted_joints")
        if joints and joints["rating_schedule_sha256"] and not joints["preliminary_source_complete"]:
            reasons.add("declared_assembly_checks_incomplete_or_outside_bounds")
    worst_strength, worst_displacement = max(strength), max(displacements)
    if not all(math.isfinite(row[0]) for row in (*strength, *displacements)):
        _fail("candidate_search", "nonfinite member utilization")
    if worst_strength[0] > 1.:
        reasons.add("member_resistance_shortfall")
    if worst_displacement[0] > 1.:
        reasons.add("member_displacement_shortfall")

    def controlling(row: tuple[float, str, str, str]) -> dict[str, Any]:
        return dict(zip(("utilization", "roof_plane_id", "member_id", "combination"), row, strict=True))

    return {"status": "rejected" if reasons else "within_declared_member_bounds",
            "reasons": sorted(reasons), "strength_control": controlling(worst_strength),
            "displacement_control": controlling(worst_displacement),
            "missing_connection_end_details": missing_connection_ends,
            "missing_vertical_contact_ratings": missing_vertical_ratings}


def search_roof_framing(snapshot: dict[str, Any], raw: Any, *, legacy: bool = False) -> dict[str, Any]:
    from app.services.calculators.roof_framing_draft import (
        KEY,
        _digest,
        _fail,
        calculate_draft_gravity_reactions,
        propose_roof_framing,
    )

    declaration = validate_search_declaration(raw)
    outcomes: list[dict[str, Any]] = []
    qualified: list[tuple[float, str, dict[str, Any]]] = []
    for candidate in sorted(declaration["candidate_profiles"], key=lambda p: p["profile_id"]):
        profile = (deepcopy(candidate) if legacy else
                   json.loads(json.dumps(candidate, sort_keys=True, allow_nan=False)))
        if not legacy:
            profile["gravity_analysis"]["combination_ordering"] = "lexicographic"
        outcome = {"profile_id": profile["profile_id"], "profile_sha256": _digest(profile)}
        try:
            proposal = propose_roof_framing(snapshot, profile)
            basis = proposal[KEY]
            reports = calculate_draft_gravity_reactions(proposal, basis)
            weight = math.fsum(row["candidate_volume_m3"] for row in basis["roofs"]) * profile["gravity_analysis"]["unit_weight_kn_m3"]
            if not math.isfinite(weight) or weight <= 0:
                _fail("candidate_search", "nonfinite or zero candidate self-weight")
            outcome.update(self_weight_kn=weight, analysis_sha256=_digest(reports),
                           **_member_screen(reports, declaration))
            if outcome["status"] == "within_declared_member_bounds":
                qualified.append((weight, profile["profile_id"], proposal))
        except ValueError as exc:
            if not str(exc).startswith(("NEEDS_ENGINEER_INPUT: ROOF_", "ROOF_")):
                raise
            outcome.update(status="rejected", reasons=["invalid_candidate_source_or_model"], diagnostic=str(exc))
        outcomes.append(outcome)
    if not qualified:
        _fail("candidate_search.exhausted", json.dumps(outcomes, sort_keys=True, separators=(",", ":")))
    weight, selected, proposal = min(qualified, key=lambda row: (row[0], row[1]))
    basis = proposal[KEY]
    body = {key: value for key, value in basis.items() if key != "basis_sha256"}
    body["candidate_search"] = {
        "schema": f"scaffold.roof_framing_member_search_report/{1 if legacy else 2}", "declaration": declaration,
        "scope": "declared_member_bounds_only", "objective": "minimum_self_weight_kn_then_profile_id",
        "selected_profile_id": selected, "selected_self_weight_kn": weight, "outcomes": outcomes,
    }
    for roof in body["roofs"]:
        roof["statement"] += f" Member search selected {selected} within declared member bounds; joint and restraint applicability remain unverified."
    proposal[KEY] = {**body, "basis_sha256": _digest(body)}
    return proposal
