"""Bounded minimum-weight search using declared RHS member resistance checks.

Selection is conditional member screening. Joint, restraint applicability,
assemblies and whole-roof approval retain their existing source boundaries.
"""
from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from typing import Any

from app.services.calculators.roof_normal_pressure_transfer import INSET_SCHEMAS

SCHEMA = "scaffold.roof_framing_search_input/1"
ASSEMBLY_SCHEMA = "scaffold.roof_framing_search_input/2"
RESIZE_SCHEMA = "scaffold.roof_framing_search_input/3"
MEMBER_SUPPORT_RESIZE_SCHEMA = "scaffold.roof_framing_search_input/4"
RESIZE_SCHEMAS = (RESIZE_SCHEMA, MEMBER_SUPPORT_RESIZE_SCHEMA)
SEARCH_SCHEMAS = (SCHEMA, ASSEMBLY_SCHEMA, *RESIZE_SCHEMAS)


def _expanded_candidates(declaration: dict[str, Any], snapshot: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    profiles: list[dict[str, Any]] = declaration["candidate_profiles"]
    if "shell_resize_options" in declaration:
        from app.services.calculators.roof_support_resize import (
            expand_shell_variants,
            validate_shell_options,
        )

        validate_shell_options(profiles, declaration["shell_resize_options"], MAX_CANDIDATES)
        # The declaration validator has no geometry snapshot. Actual variants
        # are expanded once from the real source, before the normal solve.
        return profiles if snapshot is None else expand_shell_variants(
            snapshot, profiles, declaration["shell_resize_options"], MAX_CANDIDATES)
    if "corner_relief_options_mm" in declaration:
        from app.services.calculators.roof_bearing_hub_refit import refit_corner_relief
        from app.services.calculators.roof_framing_draft import _fail

        options = declaration["corner_relief_options_mm"]
        if (declaration["schema"] != ASSEMBLY_SCHEMA or not isinstance(options, list)
                or not options or len(profiles)*(1+len(options)) > MAX_CANDIDATES
                or any(type(x) not in (int,float) or not 5. <= x <= 18. for x in options)
                or len(set(options)) != len(options)):
            _fail("candidate_search.corner_relief_options_mm", "bounded distinct physical relief options required")
        # Keep the original candidate in the same complete comparison.
        # Every variant regenerates its real receiving faces, welds,
        # geometry and mass before the normal frame solver and rating replay.
        return [*profiles, *(refit_corner_relief(p,x) for p in profiles for x in sorted(options))]
    if declaration["schema"] not in RESIZE_SCHEMAS:
        return profiles
    from app.services.calculators.roof_support_resize import expand_support_variants

    if declaration["schema"] == MEMBER_SUPPORT_RESIZE_SCHEMA:
        from app.services.calculators.roof_member_resize import expand_member_variants

        profiles = expand_member_variants(profiles, declaration["member_resize_options"], MAX_CANDIDATES)
    return expand_support_variants(profiles, declaration["support_resize_options"], MAX_CANDIDATES)
ASSEMBLY_SCOPE = "declared_preliminary_assembly_bounds"
DRAFT_DELIVERY_POLICY = "scaffold.roof_design_first_delivery/1"
DRAFT_SCOPE = "calculated_assembly_draft_for_review"
MAX_CANDIDATES = 8
PHYSICAL_SPLIT_SLS = "scaffold.roof_physical_relative_and_absolute_sls/1"
PROJECT_WIND_INPUT = "scaffold.roof_project_wind_submission/1"


def _validate_project_wind_submission(submission: Any) -> None:
    from app.services.calculators.roof_framing_draft import _fail, _text
    from app.services.calculators.roof_wind_geometry_domain import METHOD

    fields = {"schema", "roof_id", "geometry_sha256", "declaration", "service_combinations"}
    if (not isinstance(submission, dict) or set(submission) - {"domain_method"} != fields
            or submission["schema"] != PROJECT_WIND_INPUT
            or not isinstance(submission["geometry_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", submission["geometry_sha256"]) is None
            or not isinstance(submission["declaration"], dict)
            or not isinstance(submission["service_combinations"], dict)):
        _fail("candidate_search.project_wind", "explicit project wind inputs and enclosure checksum required")
    _text(submission["roof_id"], "candidate_search.project_wind.roof_id")
    if "domain_method" in submission and submission["domain_method"] != METHOD:
        _fail("candidate_search.project_wind.domain_method", "unsupported automatic geometry screen")


def with_project_wind(declaration: Any, submission: Any) -> dict[str, Any]:
    """Combine the Spec input with the selected new-run framing search."""
    from app.services.calculators.roof_framing_draft import _fail

    if (not isinstance(declaration, dict) or declaration.get("delivery_policy") != DRAFT_DELIVERY_POLICY
            or "project_wind" in declaration):
        _fail("candidate_search.project_wind", "one project declaration and a design-first assembly search required")
    return validate_search_declaration({**declaration, "project_wind": submission})


def validate_search_declaration(raw: Any) -> dict[str, Any]:
    from app.services.calculators.roof_framing_draft import (
        _fail,
        _number,
        _profile,
        _text,
    )

    fields = {"schema", "profile_id", "profile_version", "basis_ref", "candidate_profiles",
              "strength_combinations", "serviceability_combinations", "serviceability"}
    if isinstance(raw, dict) and raw.get("schema") == ASSEMBLY_SCHEMA and "corner_relief_options_mm" in raw:
        fields.add("corner_relief_options_mm")
    if isinstance(raw, dict) and raw.get("schema") == ASSEMBLY_SCHEMA and "shell_resize_options" in raw:
        fields.add("shell_resize_options")
        if "corner_relief_options_mm" in raw:
            _fail("candidate_search", "shell and corner-relief expansions must be separate physical families")
    if isinstance(raw, dict) and raw.get("schema") in RESIZE_SCHEMAS:
        fields.add("support_resize_options")
        if raw["schema"] == MEMBER_SUPPORT_RESIZE_SCHEMA:
            fields.add("member_resize_options")
    if isinstance(raw,dict) and "delivery_policy" in raw:
        if (raw.get("schema") not in (ASSEMBLY_SCHEMA,*RESIZE_SCHEMAS)
                or raw["delivery_policy"]!=DRAFT_DELIVERY_POLICY):
            _fail("candidate_search.delivery_policy", "versioned assembly draft policy required")
        fields.add("delivery_policy")
    if isinstance(raw, dict) and "project_wind" in raw:
        if raw.get("delivery_policy") != DRAFT_DELIVERY_POLICY:
            _fail("candidate_search.project_wind", "design-first assembly search required")
        _validate_project_wind_submission(raw["project_wind"])
        fields.add("project_wind")
    if not isinstance(raw, dict) or set(raw) != fields or raw.get("schema") not in SEARCH_SCHEMAS:
        _fail("candidate_search", "complete bounded search declaration required")
    for key in ("profile_id", "profile_version", "basis_ref"):
        _text(raw[key], "candidate_search."+key)
    candidates = raw["candidate_profiles"]
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= MAX_CANDIDATES:
        _fail("candidate_search", "one to eight complete candidate profiles required")
    for candidate in candidates:
        _profile(candidate)
    profiles = [_profile(candidate) for candidate in _expanded_candidates(raw)]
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
    assembly = raw["schema"] in (ASSEMBLY_SCHEMA, *RESIZE_SCHEMAS)
    common_loads = None
    for profile in profiles:
        gravity = profile.get("gravity_analysis")
        methods = {"axial_compression_rating", "section_bending_rating", "rhs_shear_basis", "rhs_member_stability_basis"}
        if (profile["seed_section"]["kind"] != "rectangular_hollow_catalog"
                or not isinstance(gravity, dict) or not methods <= gravity.keys()
                or not isinstance(gravity["section_bending_rating"], dict)
                or "linear_interaction_basis_ref" not in gravity["section_bending_rating"]):
            _fail("candidate_search", "each candidate requires catalog RHS and the declared supported member methods")
        # Legacy searches must not silently compare axis volume against a
        # physically different assembly objective. New searches retain the
        # actual fitted sources and reject incomplete qualification.
        if assembly:
            required = {"section_fit_by_roof", "physical_member_self_weight_by_roof",
                        "joint_self_weight_by_roof", "assembly_seats_by_roof"}
            if not required <= gravity.keys() or profile.get("bearing_geometry") != "fitted_assembly_plate_overlap":
                _fail("candidate_search", "fitted geometry, cut members and assembly component weights required")
        else:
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
        load_keys: tuple[str, ...] = ("projected_dead_kn_m2", "projected_live_kn_m2", "additional_vertical_pressures",
                                        "normal_pressure_transfer_by_roof", "cut_end_load_transfer", "combinations")
        # Full assemblies may have different declared restraints. Their own
        # matched rating and demand analysis must qualify that restraint.
        if not assembly:
            load_keys = (*load_keys, "restraints", "restraint_basis_ref")
        loads = {key: gravity.get(key) for key in load_keys}
        pressure = loads["normal_pressure_transfer_by_roof"]
        if (assembly and profile.get("edge_axis_inset_mm") and isinstance(pressure, dict)
                and all(row.get("schema") in INSET_SCHEMAS
                        for row in pressure.values())):
            # Physical attachment stations necessarily move when the fitted
            # members change. Compare the actual complete surface loads and
            # geometry instead; each candidate independently verifies its
            # own station coverage and exact six-component transfer.
            loads["normal_pressure_transfer_by_roof"] = {
                rid: {k: v for k, v in row.items() if k != "stations_mm_by_member"}
                for rid, row in pressure.items()}
        if common_loads is not None and loads != common_loads:
            _fail("candidate_search", "candidate loads and combinations must be identical" if assembly
                  else "candidate loads, combinations and support restraints must be identical")
        common_loads = loads
    limits = raw["serviceability"]
    fields = {"basis_ref", "span_ratio", "maximum_displacement_mm"}
    if isinstance(limits, dict) and "evaluation" in limits:
        fields.add("evaluation")
        if (limits["evaluation"] != PHYSICAL_SPLIT_SLS or not assembly
                or any(not p["gravity_analysis"].get("multiport_joint_stiffness_by_roof")
                       or p["gravity_analysis"].get("relative_deflection_diagnostics", {}).get("schema")
                       != "scaffold.roof_relative_deflection_diagnostics/4" for p in profiles)):
            _fail("candidate_search.serviceability", "split criterion requires actual V4 physical assembly diagnostics")
    if not isinstance(limits, dict) or set(limits) != fields:
        _fail("candidate_search.serviceability", "sourced span-ratio and absolute displacement limits required")
    _text(limits["basis_ref"], "candidate_search.serviceability.basis_ref")
    for key in ("span_ratio", "maximum_displacement_mm"):
        _number(limits[key], "candidate_search.serviceability."+key)
    return deepcopy(raw)


def _prepare_wind_candidate(snapshot, profile, declaration):
    """Resolve source-bound project loads before candidate analysis and screening."""
    from app.services.calculators.roof_framing_draft import _fail
    from app.services.calculators.roof_wind_profile import prepare_project_wind_replacement

    submission = declaration["project_wind"]
    rid = submission["roof_id"]
    revised = prepare_project_wind_replacement(
        snapshot, profile, {rid: submission["declaration"]}, submission["service_combinations"],
        enclosure_sha256=submission["geometry_sha256"], domain_method=submission.get("domain_method"),
    )
    gravity = revised["gravity_analysis"]
    classes = gravity["normal_pressure_transfer_by_roof"][rid]["wind_design_basis"]["classifications"]
    unchanged = gravity["combinations"].keys() - classes.keys()
    strength = unchanged & set(declaration["strength_combinations"]) | {
        name for name, state in classes.items() if state == "ULS"
    }
    service = unchanged & set(declaration["serviceability_combinations"]) | {
        name for name, state in classes.items() if state == "SLS"
    }
    if strength | service != gravity["combinations"].keys():
        _fail("candidate_search.project_wind", "every replacement combination must be screened")
    screen_source = {**declaration, "strength_combinations": sorted(strength),
                     "serviceability_combinations": sorted(service)}
    return revised, screen_source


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
    split_diagnostics = {}
    split_gate = limits.get("evaluation") == PHYSICAL_SPLIT_SLS
    for roof_id, report in sorted(reports.items()):
        if report is None or not report.get("members"):
            _fail("candidate_search", "complete actual frame result required")
        physical = report.get("multiport_reanalysis")
        member_rows = physical["members"] if physical is not None else report["members"]
        if {r["member_id"] for r in member_rows} != {r["member_id"] for r in report["members"]}:
            _fail("candidate_search", "physical member inventory differs")
        split = physical.get("serviceability_diagnostics") if physical is not None else None
        if split_gate and (split is None or physical is None
                           or "wind_increment_screen" not in physical.get("thai_2567_serviceability", {})):
            _fail("candidate_search", "split criterion requires complete V4 physical displacement diagnostics")
        chord, absolute, legacy_displacements = [], [], []
        for member in member_rows:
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
                legacy_displacements.append((ratio, roof_id, member["member_id"], case))
                if not split_gate:
                    displacements.append((ratio, roof_id, member["member_id"], case))
                if split is not None:
                    rel = result.get("relative_deflection_diagnostics", {})
                    span = rel.get("body_span_m")
                    demand = rel.get("transverse_upper_bound_m")
                    if (type(span) not in (int, float) or not math.isfinite(span)
                            or not math.isclose(span, member["span_m"], rel_tol=1e-10, abs_tol=1e-10)
                            or type(demand) not in (int, float) or not math.isfinite(demand) or demand < 0.):
                        _fail("candidate_search", "complete actual cut-body chord demand required")
                    # A local chord limit measures deformation, not rigid translation.
                    # The separately declared absolute cap measures total movement.
                    local_limit = (member["span_m"]*1000/limits["span_ratio"]
                                   if split_gate else allowed_mm)
                    chord_ratio = demand*1000./local_limit
                    absolute_ratio = math.hypot(*peaks)*1000./limits["maximum_displacement_mm"]
                    chord.append((chord_ratio, member["member_id"], case, demand*1000.))
                    absolute.append((absolute_ratio, member["member_id"], case, math.hypot(*peaks)*1000.))
                    if split_gate:
                        displacements.append((max(chord_ratio, absolute_ratio), roof_id, member["member_id"], case))
        if split is not None:
            cases = split["cases"]
            if not set(declaration["serviceability_combinations"]) <= cases.keys():
                _fail("candidate_search", "complete same-case support and outboard demand required")
            def control(row: tuple[float, str, str, float]) -> dict[str, Any]:
                return dict(zip(("trial_utilization", "member_id", "combination", "demand_mm"), row, strict=True))
            local, global_abs = max(chord), max(absolute)
            legacy_ratio = max(r[0] for r in legacy_displacements)
            if local[0] > 1.:
                next_step = "investigate_local_member_flexure"
            elif global_abs[0] > 1.:
                next_step = "investigate_global_frame_and_support_motion"
            elif not split_gate and legacy_ratio > 1.:
                next_step = "resolve_combined_absolute_span_criterion_before_more_resize"
            else:
                next_step = "establish_project_overhang_support_and_cladding_limits"
            split_diagnostics[roof_id] = {
                "scope": ("declared_split_member_screen_not_whole_roof_sls" if split_gate
                          else "diagnostic_comparison_only_legacy_gate_unchanged"),
                **({"evaluation": PHYSICAL_SPLIT_SLS, "governing_kind":
                    "local_chord" if local[0] >= global_abs[0] else "absolute_movement"} if split_gate else {}),
                "local_cut_body_chord_trial": control(local),
                "global_member_absolute_cap_trial": control(global_abs),
                "legacy_combined_ratio": legacy_ratio,
                "support_and_outboard_demands": {c: cases[c] for c in declaration["serviceability_combinations"]},
                "next_design_action": next_step,
                "unverified": ["applicable_project_sls_load_cases", "actual_cantilever_load_path_and_limit",
                               "support_drift_cladding_differential_and_settlement_limits"],
                "capacity_approval": False}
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
            **({"displacement_control_model": PHYSICAL_SPLIT_SLS} if split_gate else {}),
            **({"split_serviceability_diagnostics": split_diagnostics} if split_diagnostics else {}),
            "missing_connection_end_details": missing_connection_ends,
            "missing_vertical_contact_ratings": missing_vertical_ratings}


def _candidate_contact_calculation(report: dict[str, Any], bid: str) -> tuple[dict[str, Any], str]:
    """Use the physical contact solve when the candidate uses multiport actions.

    The old centre-axis result is retained as evidence of the older model,
    but cannot govern a new model's numerical design step. The issued rating,
    complete contact evidence and assembly acceptance gates remain separate.
    """
    from app.services.calculators.roof_framing_draft import _fail

    contacts = report["bearing_contact_demands"]
    legacy = contacts[bid].get("anchor_contact_calculation") or {}
    physical = report.get("multiport_reanalysis")
    if physical is None:
        return legacy, "legacy_centre_axis"
    checks = physical.get("contact_checks", {})
    if (set(checks)!=set(contacts) or set(checks)!=set(report["bearing_nodes"])
            or set(physical["cases"])!=set(report["equilibrium"])):
        _fail("candidate_search", "complete physical contact and combination inventory required")
    actual = checks[bid]
    if (actual.get("schema")!="scaffold.roof_embedded_anchor_contact_calculation/3"
            or actual.get("basis")!=legacy.get("basis")
            or set(actual.get("cases", {}))!=set(physical["cases"])):
        _fail("candidate_search", "physical contact basis or load combinations differ")
    return actual, "physical_multiport"


def _assembly_screen(reports: dict[str, Any], declaration: dict[str, Any]) -> dict[str, Any]:
    """Rank only complete declared preliminary assemblies on physical weight.

    The underlying frame solver independently recomputes the fitted geometry,
    member and interface demands, physical cut weights and archived rating
    bindings. This policy does not derive or manufacture joint capacities,
    verify fabrication, or turn declared mass into construction approval.
    """
    screen = _member_screen(reports, declaration)
    reasons = set(screen["reasons"])
    if screen["missing_connection_end_details"]:
        reasons.add("assembly_connection_end_source_missing")
    totals: dict[str, list[float]] = {"cut_members": [], "joint_components": [], "bearing_links": []}
    physical_weights_complete = True
    flexible_plate_screens: list[dict[str, Any]] = []
    thai_path_screens: dict[str, Any] = {}
    physical_qualification_screens: dict[str, Any] = {}

    def positive_weight(value: Any) -> bool:
        return (isinstance(value, (float, int)) and not isinstance(value, bool)
                and math.isfinite(value) and value > 0.)

    def add_inventory(category: str, weight: Any, key: str, identities: set[str],
                      additional_weights: tuple[float, ...] = ()) -> None:
        nonlocal physical_weights_complete
        if (not isinstance(weight, dict) or weight.get("case") != "SELF_WEIGHT"
                or not isinstance(weight.get(key), dict) or set(weight[key]) != identities
                or not positive_weight(weight.get("total_weight_kn"))):
            physical_weights_complete = False
            return
        rows = weight[key].values()
        if any(not isinstance(row, dict) or not positive_weight(row.get("weight_kn")) for row in rows):
            physical_weights_complete = False
            return
        total = math.fsum([*(row["weight_kn"] for row in rows), *additional_weights])
        if not math.isclose(total, weight["total_weight_kn"], rel_tol=1.e-10, abs_tol=1.e-10):
            physical_weights_complete = False
            return
        totals[category].append(total)

    for roof_id, report in sorted(reports.items()):
        joints = report.get("fitted_joints") or {}
        schedule = joints.get("rating_schedule")
        if not joints.get("rating_schedule_sha256") or not isinstance(schedule, dict):
            reasons.add("assembly_rating_source_missing")
        elif (any(set(schedule.get(key, ())) != set(declaration[key])
                  for key in ("strength_combinations", "serviceability_combinations"))
              or schedule.get("serviceability") != declaration["serviceability"]):
            reasons.add("assembly_rating_basis_differs")
        if not joints.get("preliminary_source_complete"):
            reasons.add("assembly_checks_incomplete_or_outside_bounds")
        if not (report.get("section_fit_check") or {}).get("passes"):
            reasons.add("assembly_fitted_geometry_missing_or_invalid")
        bearings = set(report.get("bearing_nodes", {}))
        contacts = report.get("bearing_contact_demands") or {}
        if (not bearings or set(contacts) != bearings
                or any(not row.get("vertical_check") or not row.get("contact_envelope_check")
                       or (row.get("seat_footprint") or {}).get("method") != "fitted_assembly_plate_overlap"
                       for row in contacts.values())):
            reasons.add("assembly_contact_source_missing")
        for bid, contact in sorted(contacts.items()):
            calc, contact_model = _candidate_contact_calculation(report, bid)
            if calc.get("schema") != "scaffold.roof_embedded_anchor_contact_calculation/3":
                continue
            # Compare actual reanalysed candidate cases; numerical or nominal
            # component results can reject a candidate but cannot qualify it.
            cases = calc["cases"]
            if set(cases) != set(report["equilibrium"]):
                reasons.add("assembly_flexible_plate_cases_missing")
                continue
            from app.services.calculators.roof_contact_qualification import (
                flexible_contact_case_bounds,
            )

            plate = [row["flexible_plate_check"] for row in cases.values()]
            bounds = [flexible_contact_case_bounds(row) for row in cases.values()]
            ratio = max(row["plate"] for row in bounds)
            steel = max(row["steel"] for row in bounds)
            pullout = max(row["pullout"] for row in bounds)
            concrete_ratio = (max(row["concrete"] for row in bounds)
                              if all(row["concrete"] is not None for row in bounds) else None)
            if ratio > 1.:
                reasons.add("assembly_flexible_plate_elastic_shortfall")
            if steel > 1. or pullout > 1. or (concrete_ratio is not None and concrete_ratio > 1.):
                reasons.add("assembly_flexible_contact_nominal_shortfall")
            if concrete_ratio is None:
                reasons.add("assembly_flexible_contact_concrete_domain_missing")
            if ("splitting_reinforcement_geometry" in calc["basis"]
                    and (not calc["basis"]["splitting_reinforcement_geometry"]["within_geometry_bounds"]
                         or any(not row.get("splitting_reinforcement_check", {}).get("within_component_bounds")
                                for row in cases.values()))):
                reasons.add("assembly_splitting_reinforcement_shortfall")
            edge_tolerance = None
            if "edge_tolerance_geometry" in calc["basis"]:
                if all("edge_tolerance" in row for row in bounds):
                    edge_tolerance = max(row["edge_tolerance"] for row in bounds)
                if (edge_tolerance is None or not math.isfinite(edge_tolerance)
                        or edge_tolerance > 1. or edge_tolerance < 0.):
                    reasons.add("assembly_edge_tolerance_screen_shortfall")
            envelope = contact.get("contact_envelope_check") or {}
            issued = envelope.get("issued_qualification_replay")
            if not calc["preliminary_source_complete"] and not issued:
                reasons.add("assembly_flexible_contact_qualification_missing")
            if issued and (set(envelope["combinations"]) != set(cases)
                           or any(not row["passes"] for row in envelope["combinations"].values())):
                reasons.add("assembly_issued_contact_qualification_shortfall")
            flexible_plate_screens.append({
                "roof_plane_id": roof_id, "bearing_id": bid,
                "plate_mm": calc["basis"]["plate_mm"],
                "combination_count": len(cases),
                "plate_elastic_utilization_max_both_meshes": ratio,
                "conditional_anchor_steel_max": steel,
                "conditional_anchor_pullout_max": pullout,
                "conditional_concrete_interaction_max": concrete_ratio,
                **({"edge_tolerance_nominal_demand_max":edge_tolerance}
                   if "edge_tolerance_geometry" in calc["basis"] else {}),
                "max_plate_vm_mesh_change_mpa": max(row["plate_vm_mesh_change_mpa"] for row in plate),
                "embedded_plate_weight_kn": plate[0]["plate_weight_kn"],
                **({"contact_action_model": contact_model} if contact_model=="physical_multiport" else {}),
                "scope": "component_screen_only_not_a_rating",
            })
        multiport = report.get("multiport_reanalysis")
        if multiport is not None:
            # A declared elastic port model is not independent resistance or
            # stiffness qualification. Never promote the older centre-axis
            # resistance checks as if they were the new physical design.
            physical_ratings = report.get("multiport_qualification")
            if physical_ratings is not None:
                physical_qualification_screens[roof_id] = {
                    "frame_basis_sha256":physical_ratings["frame_basis_sha256"],
                    "counts":physical_ratings["counts"],
                    **({"basic_component_screen":physical_ratings["basic_component_screen"]}
                       if "basic_component_screen" in physical_ratings else {}),
                    "all_items_within_issued_envelopes":physical_ratings["all_items_within_issued_envelopes"],
                    "capacity_approval":False}
            from app.services.calculators.roof_multiport_qualification import current_design_qualification

            design = current_design_qualification(physical_ratings) if physical_ratings is not None else None
            if design is not None:
                physical_qualification_screens[roof_id]["engineering_design"] = {
                    "counts":design["counts"],"all_items_pass":design["all_items_pass"],
                    "load_basis_status":design["load_basis_status"],
                    "source_sha256":physical_ratings["engineering_design_sha256"]}
                if any(row["status"]=="FAIL" for row in design["items"].values()):
                    reasons.add("assembly_multiport_calculated_shortfall")
            complete = (design["all_items_pass"] if design is not None else
                        physical_ratings is not None and physical_ratings["all_items_within_issued_envelopes"])
            if not complete:
                reasons.add("assembly_multiport_qualification_missing")
            else:
                from app.services.generators.roof_drainage_model import roof_structure_preliminary_complete

                if not roof_structure_preliminary_complete(report):
                    reasons.add("assembly_multiport_consumer_replay_pending")
            thai = multiport.get("thai_2567_serviceability")
            if thai is not None:
                thai_path_screens[roof_id] = thai
                if not math.isfinite(thai["max_utilization"]) or thai["max_utilization"] > 1.:
                    reasons.add("assembly_thai_direct_path_deflection_shortfall")
                wind = thai.get("wind_increment_screen")
                if wind is not None:
                    if wind["unmatched"] or wind["max_utilization"] is None:
                        reasons.add("assembly_thai_wind_increment_incomplete")
                    elif not wind["within_declared_limits"]:
                        reasons.add("assembly_thai_wind_increment_shortfall")
                l2_sls_ok = bool(
                    report.get("level2_assembly_evidence", {})
                    .get("level2_serviceability", {})
                    .get("all_pass")
                )
                if (thai["unverified"] and not l2_sls_ok) or thai["unassessed_member_ids"]:
                    reasons.add("assembly_thai_whole_roof_serviceability_missing")
            for key,rows in multiport["shortfalls"].items():
                if rows:
                    reasons.add("assembly_multiport_"+key+"_shortfall")
        rc = report.get("rc_section_screen")
        if rc is not None:
            if not rc["within_reference_section_screen"]:
                reasons.add("assembly_rc_reference_section_shortfall")
            if rc["lower_columns_without_cages"]:
                reasons.add("assembly_rc_lower_column_cage_missing")
        local = report.get("calculated_local_interface_resistance")
        if local is not None:
            for kind, counts in local["counts"].items():
                if counts["fail"]:
                    reasons.add("assembly_calculated_"+kind+"_local_shortfall")
                if counts["incomplete"]:
                    reasons.add("assembly_calculated_"+kind+"_local_incomplete")
        cage = report.get("rc_stack_cage_search")
        if cage is not None and not cage["all_within_reference_checks"]:
            reasons.add("assembly_rc_stack_cage_reference_shortfall")
        add_inventory("cut_members", report.get("physical_member_self_weight"), "members",
                      {member["member_id"] for member in report["members"]})
        links = report.get("bearing_links") or {}
        if declaration.get("schema") in RESIZE_SCHEMAS:
            if any(not (link.get("section_resistance_check") or {}).get("combinations") for link in links.values()):
                reasons.add("assembly_link_component_source_missing")
            if joints.get("bearing_links_outside_component_bounds"):
                reasons.add("assembly_link_component_shortfall")
        joint_weight = report.get("joint_self_weight")
        contact_weights: tuple[float, ...] = ()
        routed_links = {bid for bid, link in links.items()
                        if "contact_component_weight_source_sha256" in link}
        if routed_links or (isinstance(joint_weight, dict) and "bearing_contacts" in joint_weight):
            attached = joint_weight.get("bearing_contacts") if isinstance(joint_weight, dict) else None
            if (not isinstance(attached, dict) or set(attached) != set(links)
                    or routed_links != set(links)):
                physical_weights_complete = False
            else:
                values = []
                for bid, row in attached.items():
                    if (not isinstance(row, dict)
                            or row.get("point_mm") != links[bid].get("contact_mm")
                            or row.get("source_sha256") != links[bid]["contact_component_weight_source_sha256"]
                            or not isinstance(row.get("component_ids"), list)
                            or any(not isinstance(i, str) or not i for i in row["component_ids"])):
                        physical_weights_complete = False
                        continue
                    value = row.get("weight_kn")
                    if row["component_ids"]:
                        if not positive_weight(value):
                            physical_weights_complete = False
                            continue
                    elif type(value) not in (int, float) or value != 0.:
                        physical_weights_complete = False
                        continue
                    assert value is not None
                    values.append(float(value))
                contact_weights = tuple(values)
        add_inventory("joint_components", joint_weight, "nodes",
                      set(joints.get("nodes", {})), contact_weights)
        if links and (set(links) != bearings or any(row.get("case") != "SELF_WEIGHT"
                      or not positive_weight(row.get("weight_kn")) for row in links.values())):
            physical_weights_complete = False
        else:
            totals["bearing_links"].extend(row["weight_kn"] for row in links.values())

    if not physical_weights_complete:
        reasons.add("assembly_physical_weight_missing")
    breakdown = {key: math.fsum(values) for key, values in totals.items()}
    weight = math.fsum(breakdown.values()) if physical_weights_complete else None
    if weight is not None and not positive_weight(weight):
        reasons.add("assembly_physical_weight_missing")
        weight = None
    return {**screen, "status": "rejected" if reasons else "within_declared_assembly_bounds",
            "reasons": sorted(reasons), "self_weight_kn": weight,
            "weight_breakdown_kn": breakdown if weight is not None else None,
            **({"thai_direct_path_screens": thai_path_screens} if thai_path_screens else {}),
            **({"physical_qualification_screens":physical_qualification_screens}
               if physical_qualification_screens else {}),
            **({"flexible_plate_component_screens": flexible_plate_screens,
                "separate_embedded_support_plate_weight_kn": math.fsum(
                    row["embedded_plate_weight_kn"] for row in flexible_plate_screens)}
               if flexible_plate_screens else {})}


# These reasons retain unresolved engineering or integration obligations.
# They are eligible only for a labelled review draft after current physical
# screens are replayed. Unknown reasons and numerical shortfalls fail closed.
_DRAFT_PENDING_REASONS = frozenset({
    "assembly_rating_source_missing",
    "assembly_checks_incomplete_or_outside_bounds",
    "assembly_contact_source_missing",
    "assembly_flexible_contact_qualification_missing",
    "assembly_flexible_contact_concrete_domain_missing",
    "assembly_multiport_qualification_missing",
    "assembly_multiport_consumer_replay_pending",
    "assembly_thai_whole_roof_serviceability_missing",
    "assembly_thai_wind_increment_incomplete",
    "assembly_rc_lower_column_cage_missing",
    "assembly_calculated_whole_joint_local_incomplete",
    "assembly_calculated_bearing_link_local_incomplete",
})


def review_candidate_disposition(outcome, reports):
    """Separate a draft deliverable from technical/independent approval.

    Only canonical solved physical frames with complete passing basic
    numerical screens may be selected as incomplete review drafts. Keep
    every original rejection reason; never turn a failed check into a pass.
    """
    from app.services.calculators.roof_multiport_qualification import current_design_qualification

    reasons=set(outcome["reasons"])
    blocked=sorted(reasons-_DRAFT_PENDING_REASONS)
    result={"schema":DRAFT_DELIVERY_POLICY,"calculation_status":"INCOMPLETE",
            "delivery_status":"DIAGNOSTIC_ONLY","review_status":"PENDING",
            "blocking_reasons":blocked,"pending_reasons":sorted(reasons & _DRAFT_PENDING_REASONS),
            "frame_sources":{},"capacity_approval":False,"construction_approval":False}
    if blocked:
        result["calculation_status"]="FAIL" if any("shortfall" in r or "overlap" in r for r in blocked) else "INCOMPLETE"
        return result
    weight=outcome.get("self_weight_kn")
    if not reports or type(weight) not in (float,int) or not math.isfinite(weight) or weight<=0.:
        result["blocking_reasons"].append("complete_solved_weight_required")
        return result
    try:
        for rid,report in sorted(reports.items()):
            physical=report["multiport_reanalysis"]
            q=report["multiport_qualification"]
            basic=q["basic_component_screen"]
            design=current_design_qualification(q)
            if (report["roof_plane_id"]!=rid or report["capacity_approval"] is not False
                    or report["whole_roof_approval"] is not False
                    or not q["items"] or set(basic["items"])!=set(q["items"])
                    or design is None):
                result["blocking_reasons"].append("complete_current_physical_inventory_required")
                return result
            if (any(physical["shortfalls"].values())
                    or any(row["status"]=="FAIL" for row in basic["items"].values())
                    or any(row["status"]=="FAIL" for row in design["items"].values())
                    or any(row["within_issued_envelope"] is not True for row in q["issued_checks"].values())):
                result["calculation_status"]="FAIL"
                result["blocking_reasons"].append("current_physical_shortfall")
                return result
            if (basic["all_component_screens_pass"] is not True
                    or any(row["status"]!="PASS" for row in basic["items"].values())):
                result["blocking_reasons"].append("complete_basic_component_screen_required")
                return result
            result["frame_sources"][rid]={"source_sha256":report["source_sha256"],
                "engineering_design_sha256":q["engineering_design_sha256"],
                "load_basis_status":design["load_basis_status"],
                "counts":deepcopy(design["counts"])}
    except (KeyError, TypeError, ValueError, AttributeError):
        result["blocking_reasons"].append("invalid_current_physical_evidence")
        return result
    if not reasons and all(v["load_basis_status"]=="PASS" and
            all(c["pass"]==c["required"] for c in v["counts"].values())
            for v in result["frame_sources"].values()):
        result["calculation_status"]="PASS"
    result["delivery_status"]="DRAFT_FOR_REVIEW"
    return result


def search_roof_framing(snapshot: dict[str, Any], raw: Any, *, legacy: bool = False) -> dict[str, Any]:
    from app.services.calculators.roof_framing_draft import (
        KEY,
        _digest,
        _fail,
        calculate_draft_gravity_reactions,
        propose_roof_framing,
    )

    declaration = validate_search_declaration(raw)
    assembly = declaration["schema"] in (ASSEMBLY_SCHEMA, *RESIZE_SCHEMAS)
    resized = declaration["schema"] in RESIZE_SCHEMAS
    member_resized = declaration["schema"] == MEMBER_SUPPORT_RESIZE_SCHEMA
    design_first = declaration.get("delivery_policy")==DRAFT_DELIVERY_POLICY
    if assembly and legacy:
        _fail("candidate_search", "assembly search requires canonical analysis")
    outcomes: list[dict[str, Any]] = []
    qualified: list[tuple[float, str, dict[str, Any]]] = []
    drafts: list[tuple[int, float, str, dict[str, Any]]] = []
    for candidate in sorted(_expanded_candidates(declaration, snapshot), key=lambda p: p["profile_id"]):
        profile = (deepcopy(candidate) if legacy else
                   json.loads(json.dumps(candidate, sort_keys=True, allow_nan=False)))
        if not legacy:
            profile["gravity_analysis"]["combination_ordering"] = "lexicographic"
        outcome = {"profile_id": profile["profile_id"], "profile_sha256": _digest(profile)}
        try:
            screen_source = declaration
            if "project_wind" in declaration:
                profile, screen_source = _prepare_wind_candidate(snapshot, profile, declaration)
                outcome["profile_sha256"] = _digest(profile)
            proposal = propose_roof_framing(snapshot, profile)
            basis = proposal[KEY]
            reports = calculate_draft_gravity_reactions(proposal, basis)
            if assembly:
                outcome.update(analysis_sha256=_digest(reports), **_assembly_screen(reports, screen_source))
                if resized:
                    # The new scope varies plate dimensions. Include the
                    # support plate in the objective, not as a hidden constant.
                    if outcome["self_weight_kn"] is not None:
                        plate_weight = outcome["separate_embedded_support_plate_weight_kn"]
                        outcome["roof_assembly_self_weight_kn"] = outcome["self_weight_kn"]
                        outcome["self_weight_kn"] += plate_weight
                        outcome["weight_breakdown_kn"]["embedded_support_plates"] = plate_weight
                    outcome["resize_evaluated"] = True
                    if member_resized:
                        outcome["member_catalog_profile_id"] = profile["seed_section"]["profile_id"]
                if design_first:
                    delivery=review_candidate_disposition(outcome,reports)
                    outcome["review_delivery"]=delivery
                    if delivery["delivery_status"]=="DRAFT_FOR_REVIEW":
                        if delivery["calculation_status"]=="PASS":
                            qualified.append((outcome["self_weight_kn"],profile["profile_id"],proposal))
                        else:
                            drafts.append((len(delivery["pending_reasons"]),outcome["self_weight_kn"],profile["profile_id"],proposal))
                elif outcome["status"] == "within_declared_assembly_bounds":
                    qualified.append((outcome["self_weight_kn"], profile["profile_id"], proposal))
            else:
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
    if qualified:
        weight,selected,proposal=min(qualified,key=lambda row:(row[0],row[1]))
    elif design_first and drafts:
        _,weight,selected,proposal=min(drafts,key=lambda row:row[:3])
    else:
        _fail("candidate_search.exhausted", json.dumps(outcomes, sort_keys=True, separators=(",", ":")))
    delivery=next(row["review_delivery"] for row in outcomes if row["profile_id"]==selected) if design_first else None
    basis = proposal[KEY]
    body = {key: value for key, value in basis.items() if key != "basis_sha256"}
    body["candidate_search"] = {
        "schema": ("scaffold.roof_framing_assembly_search_report/4" if design_first
                   else "scaffold.roof_framing_assembly_search_report/3" if member_resized
                   else "scaffold.roof_framing_assembly_search_report/2" if resized
                   else "scaffold.roof_framing_assembly_search_report/1" if assembly
                   else f"scaffold.roof_framing_member_search_report/{1 if legacy else 2}"),
        "declaration": declaration,
        "scope": DRAFT_SCOPE if design_first else ASSEMBLY_SCOPE if assembly else "declared_member_bounds_only",
        "objective": ("complete_calculation_then_fewest_pending_reasons_then_physical_weight_then_profile_id" if design_first
                      else "minimum_declared_roof_assembly_plus_embedded_plate_weight_kn_then_profile_id" if resized
                      else "minimum_declared_physical_assembly_self_weight_kn_then_profile_id" if assembly
                      else "minimum_self_weight_kn_then_profile_id"),
        "selected_profile_id": selected, "selected_self_weight_kn": weight, "outcomes": outcomes,
        **({"review_delivery":delivery} if design_first else {}),
    }
    if design_first:
        assert delivery is not None
        statement = (
            f" Design-first draft {selected}; calculation {delivery['calculation_status']}; "
            "review PENDING; PRELIMINARY - NOT FOR CONSTRUCTION. "
            "Pending: " + ", ".join(delivery["pending_reasons"]) + "."
        )
    elif assembly:
        statement = (
            f" Assembly search selected {selected} within declared preliminary assembly bounds; "
            "not construction approval."
        )
    else:
        statement = (
            f" Member search selected {selected} within declared member bounds; "
            "joint and restraint applicability remain unverified."
        )
    for roof in body["roofs"]:
        roof["statement"] += statement
    proposal[KEY] = {**body, "basis_sha256": _digest(body)}
    return proposal
