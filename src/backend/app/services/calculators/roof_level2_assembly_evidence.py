"""Source-bound Level 2 preliminary assembly evidence evaluator.

Combines independent calculated evidence across all 50 physical assembly items
(42 whole joints, 4 bearing links, 4 bearing contacts) without issuing
construction certification or altering the curated issued-archive trust boundary.

Every check enforces real utilization <= 1.00 and exact source binding.
Versioned replay bindings define how to compare solved loads. Level 3
site/fabrication/geotechnical obligations remain explicitly
listed in ``engineer_review_required`` with ``capacity_approval = False`` and
``review_status = "PENDING"``.
"""
from __future__ import annotations

import math
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, NoReturn

import numpy as np

from app.services.calculators.civil import ec2_rebar_crack_width, footing_area
from app.services.calculators.roof_body_stress_screen import screen_body_stresses
from app.services.calculators.roof_calculated_link_rating import (
    lower_weld_capacities,
    plate_bottom_wrench,
)
from app.services.calculators.roof_contact_qualification import component_shortfalls
from app.services.calculators.roof_embedded_plate_fem import flexible_plate_contact_cases
from app.services.calculators.roof_link_design import (
    annular_weld_tool_body_bounds,
    select_flat_shaft_cut_length,
)
from app.services.calculators.roof_mesh_convergence import compare_roof_matrices
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)

KEY = "level2_assembly_evidence"
SCHEMA = "scaffold.roof_level2_assembly_evidence/1"
RESULT_SCHEMA = "scaffold.roof_level2_assembly_assessment/1"
RECEIPT_LOAD_BINDING_SCHEMA = "scaffold.roof_receipt_load_binding/1"
RECEIPT_LOAD_BINDING_DECIMAL_SCHEMA = "scaffold.roof_receipt_load_binding/2"
RECEIPT_LOAD_DECIMAL_QUANTUM = Decimal("0.001")
BASIS_REF = (
    "EN 1993-1-1:2005 / EN 1993-1-8:2005 / EN 1992-1-1:2004 / EN 1992-4:2018 / "
    "WST 1008-38; Level 2 preliminary calculated evidence (not construction approval)"
)
LEVEL3_ENGINEER_REVIEW_CHECKLIST: tuple[str, ...] = (
    "wps_and_ndt_weld_inspection",
    "material_mill_certificates_and_fracture_toughness",
    "geotechnical_soil_boring_and_settlement_verification",
    "shop_fabrication_tolerance_and_welder_torch_access",
    "cracked_nonlinear_seismic_and_whole_building_frame_review",
)


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_LEVEL2_ASSEMBLY_EVIDENCE: " + message)


def _finite(value: Any, label: str, *, lo: float | None = None, hi: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        fail(f"finite {label} required")
    number = float(value)
    if lo is not None and number < lo:
        fail(f"{label} below allowed lower bound {lo}")
    if hi is not None and number > hi:
        fail(f"{label} above allowed upper bound {hi}")
    return number


def _nonempty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        fail(f"nonempty {label} required")
    return value


def validate_evidence_input(value: Any) -> dict[str, Any]:
    """Validate explicit Level 2 evidence declarations before framing/solve."""
    required = {
        "schema",
        "basis_ref",
        "mesh_convergence",
        "body_stress",
        "shaft_fit_policy",
        "preliminary_foundation_policy",
    }
    optional = {"lower_plate_review"}
    if not isinstance(value, dict) or not required <= set(value) <= (required | optional):
        fail("explicit Level 2 assembly evidence fields required")
    if value["schema"] != SCHEMA:
        fail("unsupported Level 2 assembly evidence schema")
    _nonempty_str(value["basis_ref"], "basis_ref")

    mesh = value["mesh_convergence"]
    if not isinstance(mesh, dict) or set(mesh) != {
        "fine_matrices",
        "energy_tolerance",
        "gravity_tolerance",
    }:
        fail("complete per-joint two-mesh convergence declaration required")
    if not isinstance(mesh["fine_matrices"], dict):
        fail("fine_matrices payload required")
    _finite(mesh["energy_tolerance"], "energy_tolerance", lo=1e-4, hi=0.15)
    _finite(mesh["gravity_tolerance"], "gravity_tolerance", lo=1e-4, hi=0.15)

    stress = value["body_stress"]
    if not isinstance(stress, dict) or set(stress) != {
        "receipt",
        "hollow_trial_limit_mpa",
        "solid_head_trial_limit_mpa",
    }:
        fail("complete 3D FEM body stress receipt declaration required")
    if not isinstance(stress["receipt"], dict):
        fail("body stress receipt dict required")
    _finite(stress["hollow_trial_limit_mpa"], "hollow_trial_limit_mpa", lo=50.0, hi=460.0)
    _finite(stress["solid_head_trial_limit_mpa"], "solid_head_trial_limit_mpa", lo=50.0, hi=460.0)

    fit = value["shaft_fit_policy"]
    fit_fields = {
        "plate_separation_tolerance_mm",
        "cut_tolerance_mm",
        "max_tilt_rad",
        "axial_centring_tolerance_mm",
        "root_gap_per_end_mm",
        "tool_lead_mm",
        "tool_body_length_mm",
        "approach_angle_rad",
        "tool_radius_mm",
        "minimum_radial_clearance_mm",
    }
    if not isinstance(fit, dict) or set(fit) != fit_fields:
        fail("complete shaft axial fit and weld tool access policy required")
    _finite(fit["plate_separation_tolerance_mm"], "plate_separation_tolerance_mm", lo=0.0, hi=10.0)
    _finite(fit["cut_tolerance_mm"], "cut_tolerance_mm", lo=0.0, hi=5.0)
    _finite(fit["max_tilt_rad"], "max_tilt_rad", lo=0.0, hi=0.05)
    _finite(fit["axial_centring_tolerance_mm"], "axial_centring_tolerance_mm", lo=0.0, hi=5.0)
    root_gap = fit["root_gap_per_end_mm"]
    if (
        not isinstance(root_gap, list)
        or len(root_gap) != 2
        or _finite(root_gap[0], "root_gap_min", lo=0.0, hi=10.0)
        > _finite(root_gap[1], "root_gap_max", lo=0.0, hi=10.0)
    ):
        fail("valid root_gap_per_end_mm interval required")
    _finite(fit["tool_lead_mm"], "tool_lead_mm", lo=5.0, hi=200.0)
    _finite(fit["tool_body_length_mm"], "tool_body_length_mm", lo=5.0, hi=200.0)
    _finite(fit["approach_angle_rad"], "approach_angle_rad", lo=0.1, hi=1.4)
    _finite(fit["tool_radius_mm"], "tool_radius_mm", lo=2.0, hi=40.0)
    _finite(fit["minimum_radial_clearance_mm"], "minimum_radial_clearance_mm", lo=0.5, hi=25.0)

    fdn = value["preliminary_foundation_policy"]
    fdn_fields = {
        "q_allowable_kpa",
        "soil_test_required",
        "footing_thickness_mm",
        "concrete_fck_mpa",
        "reinforcement_fyk_mpa",
        "cover_mm",
        "gamma_c",
        "gamma_s",
        "crack_width_limit_mm",
        "basis_ref",
    }
    if not isinstance(fdn, dict) or set(fdn) != fdn_fields:
        fail("complete preliminary foundation policy required")
    if fdn["soil_test_required"] is not True:
        fail("preliminary foundation must explicitly require geotechnical soil test")
    _finite(fdn["q_allowable_kpa"], "q_allowable_kpa", lo=30.0, hi=300.0)
    _finite(fdn["footing_thickness_mm"], "footing_thickness_mm", lo=250.0, hi=1200.0)
    _finite(fdn["concrete_fck_mpa"], "concrete_fck_mpa", lo=18.0, hi=50.0)
    _finite(fdn["reinforcement_fyk_mpa"], "reinforcement_fyk_mpa", lo=240.0, hi=500.0)
    _finite(fdn["cover_mm"], "cover_mm", lo=50.0, hi=100.0)
    _finite(fdn["gamma_c"], "gamma_c", lo=1.5, hi=3.0)
    _finite(fdn["gamma_s"], "gamma_s", lo=1.15, hi=2.0)
    _finite(fdn["crack_width_limit_mm"], "crack_width_limit_mm", lo=0.1, hi=0.35)
    _nonempty_str(fdn["basis_ref"], "preliminary_foundation_policy.basis_ref")

    return value


def _hub_max_face_span_mm(hub: dict[str, Any]) -> float:
    spans: list[float] = []
    for face in hub["receiving_faces"]:
        corners = np.asarray(face["corners_mm"], dtype=float)
        if corners.ndim != 2 or corners.shape[1] != 3 or len(corners) < 3:
            fail("valid receiving face corners required")
        # Pairwise edge lengths around the receiving polygon bound plate width.
        rolled = np.roll(corners, -1, axis=0)
        edges = np.linalg.norm(corners - rolled, axis=1)
        spans.append(float(np.max(edges)))
    return max(spans)


def response_actions_digest(physical: dict[str, Any]) -> str:
    """Canonical physical response digest excluding only outer matrix metadata hash."""
    return digest({k: v for k, v in physical.items() if k != "source_sha256"})


def receipt_load_inputs(physical: dict[str, Any]) -> dict[str, Any]:
    """Select the loads and motions used by the archived body and plate checks."""
    body_keys = ("elastic_body_port_actions_n_nmm_per_100", "port_motion_mm_100rad")
    plate_keys = ("plate_elastic_vm_corner_bound_mpa", "coarse_plate_elastic_vm_corner_bound_mpa", "plate_weight_kn")
    return {
        "response_schema": physical["schema"],
        "ports_by_node": physical["ports_by_node"],
        "member_end_actions": physical["member_end_actions"],
        "contact_demands": physical["contact_demands"],
        "body_ports": {
            node: {case: {key: row[key] for key in body_keys} for case, row in cases.items()}
            for node, cases in physical["joint_actions"].items()
        },
        "lower_plate_top_actions": {
            bearing: {case: row["top_actions_kn_knm"] for case, row in cases.items()}
            for bearing, cases in physical["qualification_support_states"].items()
        },
        "lower_plate_nominal_checks": {
            bearing: {
                "basis": check["basis"],
                "cases": {
                    case: {key: row["flexible_plate_check"][key] for key in plate_keys}
                    for case, row in check["cases"].items()
                },
            }
            for bearing, check in physical["contact_checks"].items()
        },
    }


def receipt_load_inputs_digest(physical: dict[str, Any]) -> str:
    """Preserve the exact worker-input digest used by v1 receipts."""
    return digest({"schema": RECEIPT_LOAD_BINDING_SCHEMA, **receipt_load_inputs(physical)})


def _first_three_replay_decimals(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _first_three_replay_decimals(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_first_three_replay_decimals(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            fail("finite replay load input required")
        truncated = Decimal(str(value)).quantize(RECEIPT_LOAD_DECIMAL_QUANTUM, rounding=ROUND_DOWN)
        return 0.0 if truncated.is_zero() else float(truncated)
    return value


def receipt_load_section_digests(physical: dict[str, Any]) -> dict[str, str]:
    """Bind solved loads to the first three decimal places in their recorded units."""
    inputs = receipt_load_inputs(physical)
    return {
        key: digest(value if key == "ports_by_node" else _first_three_replay_decimals(value))
        for key, value in inputs.items()
    }


def _receipt_response_mismatch(raw: dict[str, Any], physical: dict[str, Any], receipt: dict[str, Any]) -> str | None:
    if "physical_load_binding" not in receipt:
        if (receipt.get("physical_response_sha256") == digest(physical)
                or receipt.get("physical_actions_sha256") == response_actions_digest(physical)):
            return None
        return "legacy response digest"

    binding = receipt["physical_load_binding"]
    if not isinstance(binding, dict) or binding.get("schema") not in (
        RECEIPT_LOAD_BINDING_SCHEMA, RECEIPT_LOAD_BINDING_DECIMAL_SCHEMA,
    ):
        return "binding schema"
    matrix = raw.get("multiport_joint_stiffness")
    if (not isinstance(matrix, dict) or binding.get("matrix_sha256") != digest(matrix)
            or binding.get("matrix_sha256") != physical.get("source_sha256")):
        return "matrix digest"
    if binding.get("physical_source_sha256") != physical_source_digest(raw):
        return "physical source digest"
    if not binding.get("archived_actions_sha256") or binding["archived_actions_sha256"] != receipt.get(
        "physical_actions_sha256"
    ):
        return "archive action digest"

    try:
        if binding["schema"] == RECEIPT_LOAD_BINDING_SCHEMA:
            if binding.get("load_inputs_sha256") != receipt_load_inputs_digest(physical):
                return "exact worker load digest"
            return None
        expected = binding.get("load_section_sha256")
        current = receipt_load_section_digests(physical)
        if not isinstance(expected, dict) or expected.keys() != current.keys():
            return "worker load section inventory"
        changed = [name for name, value in current.items() if expected[name] != value]
        return "three-decimal worker load sections: " + ", ".join(changed) if changed else None
    except (AttributeError, InvalidOperation, KeyError, TypeError, ValueError):
        return "invalid worker load inputs"


def _matches_receipt_response(raw: dict[str, Any], physical: dict[str, Any], receipt: dict[str, Any]) -> bool:
    return _receipt_response_mismatch(raw, physical, receipt) is None


def _check_body_stress_and_slenderness(
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
    stress_decl: dict[str, Any],
) -> dict[str, Any]:
    """Verify 3D Tet10 elastic von Mises stress on all joints + hollow wall slenderness."""
    hollow_limit = float(stress_decl["hollow_trial_limit_mpa"])
    solid_limit = float(stress_decl["solid_head_trial_limit_mpa"])

    # Verify hollow limit does not exceed member steel fy / gamma_m0.
    member_fy_min = min(
        float(m["rhs_shear_basis"]["yield_mpa"]) / float(m["rhs_shear_basis"]["gamma_m0"])
        for m in raw["members"]
    )
    if hollow_limit > member_fy_min + 1e-9:
        fail("hollow_trial_limit_mpa exceeds parent member design yield strength")

    head_stock = (
        raw.get("calculated_local_interface_resistance", {})
        .get("link_rating", {})
        .get("solid_head_stock")
    )
    if head_stock is None:
        fail("solid_head_stock policy required for Level 2 bearing head stress verification")
    head_fy_limit = float(head_stock["fy_mpa"])
    if solid_limit > head_fy_limit + 1e-9:
        fail("solid_head_trial_limit_mpa exceeds solid head stock yield strength")

    # Verify non-circular physical source and actual solved physical response binding.
    receipt = stress_decl["receipt"]
    if (
        receipt.get("schema") != "scaffold.roof_receiver_elastic_stress_receipt/1"
        or receipt.get("capacity_approval") is not False
        or receipt.get("physical_source_sha256") != physical_source_digest(raw)
    ):
        fail("body stress receipt does not match current physical source")
    mismatch = _receipt_response_mismatch(raw, physical, receipt)
    if mismatch is not None:
        fail(f"body stress receipt does not match current solved physical response ({mismatch})")

    raw_base = strip_level2_evidence(raw)
    receipt_for_screen = {
        **{k: v for k, v in receipt.items() if k not in {"physical_actions_sha256", "physical_load_binding"}},
        "frame_source_sha256": digest(raw_base),
        "physical_response_sha256": digest(physical),
    }
    screen_hollow = screen_body_stresses(
        raw_base, physical, receipt_for_screen, trial_limit_mpa=hollow_limit
    )
    screen_solid = screen_body_stresses(
        raw_base, physical, receipt_for_screen, trial_limit_mpa=solid_limit
    )
    bearing_nodes = {row["node_id"] for row in report["bearing_nodes"].values()}
    hubs = raw["all_receiver_hubs"]["by_node"]
    epsilon = math.sqrt(235.0 / member_fy_min)
    ec3_class3_limit = 42.0 * epsilon  # EN 1993-1-1 Table 5.2 internal compression element

    items: dict[str, dict[str, Any]] = {}
    for nid in sorted(hubs):
        is_solid = nid in bearing_nodes
        row = screen_solid["items"][nid] if is_solid else screen_hollow["items"][nid]
        limit_mpa = solid_limit if is_solid else hollow_limit
        if row["status"] == "INCOMPLETE":
            items[nid] = {
                "kind": "solid_bearing_head" if is_solid else "hollow_shell_hub",
                "status": "INCOMPLETE",
                "trial_limit_mpa": limit_mpa,
                "peak_vm_mpa": None,
                "stress_utilization": None,
            }
            continue
        if is_solid:
            slenderness_ok = True
            slenderness_ratio = 0.0
            slenderness_limit = ec3_class3_limit
            winter_rho = 1.0
            effective_limit_mpa = limit_mpa
        else:
            wall_t = float(hubs[nid]["wall_thickness_mm"])
            b_max = _hub_max_face_span_mm(hubs[nid])
            c_clear = max(b_max - 2.0 * wall_t, 0.0)
            slenderness_ratio = c_clear / wall_t
            slenderness_limit = ec3_class3_limit
            # EN 1993-1-1 Table 5.2 + EN 1993-1-5 §4.4(2) Winter effective width
            # (internal compression plate, k_sigma = 4.0, psi = 1.0).
            if slenderness_ratio <= slenderness_limit:
                winter_rho = 1.0
            else:
                lambda_p = slenderness_ratio / (28.4 * epsilon * 2.0)
                winter_rho = min(1.0, max(0.0, (lambda_p - 0.22) / (lambda_p * lambda_p)))
            effective_limit_mpa = winter_rho * limit_mpa
            slenderness_ok = (
                slenderness_ratio <= 60.0
                and winter_rho > 0.0
                and float(row["peak_vm_mpa"]) <= effective_limit_mpa + 1e-9
            )
        effective_util = float(row["peak_vm_mpa"]) / effective_limit_mpa if effective_limit_mpa > 0 else float("inf")
        passed = row["status"] == "PASS" and slenderness_ok
        items[nid] = {
            "kind": "solid_bearing_head" if is_solid else "hollow_shell_hub",
            "status": "PASS" if passed else "FAIL",
            "trial_limit_mpa": limit_mpa,
            "effective_limit_mpa": effective_limit_mpa,
            "winter_rho": winter_rho,
            "peak_vm_mpa": float(row["peak_vm_mpa"]),
            "stress_utilization": effective_util,
            "governing_case": row["governing_case"],
            "mesh_size_mm": row["mesh_size_mm"],
            "plate_slenderness_b_over_t": slenderness_ratio,
            "plate_slenderness_limit": slenderness_limit,
            "plate_slenderness_ok": slenderness_ok,
        }
    return {
        "schema": "scaffold.roof_level2_body_stress_and_slenderness/1",
        "receipt_sha256": digest(stress_decl["receipt"]),
        "hollow_trial_limit_mpa": hollow_limit,
        "solid_head_trial_limit_mpa": solid_limit,
        "ec3_class3_b_over_t_limit": ec3_class3_limit,
        "items": items,
        "all_pass": bool(items) and all(v["status"] == "PASS" for v in items.values()),
        "capacity_approval": False,
    }


def _check_link_fit_and_access(
    raw: dict[str, Any],
    report: dict[str, Any],
    fit_policy: dict[str, Any],
) -> dict[str, Any]:
    """Verify axial cut-length tolerance window and 3D weld-tool clearance on all bearings."""
    supports = {row["bearing_id"]: row["bearing_link"] for row in raw["supports"]}
    hubs_by_node = {row["node_id"]: row for row in report["solid_bearing_hubs"]["hubs"]}
    links = report["bearing_links"]

    sep_tol = float(fit_policy["plate_separation_tolerance_mm"])
    root_gap = (
        float(fit_policy["root_gap_per_end_mm"][0]),
        float(fit_policy["root_gap_per_end_mm"][1]),
    )
    tool_radius = float(fit_policy["tool_radius_mm"])
    min_clear = float(fit_policy["minimum_radial_clearance_mm"])

    items: dict[str, dict[str, Any]] = {}
    for bid in sorted(links):
        link = links[bid]
        decl = supports[bid]
        nid = report["bearing_nodes"][bid]["node_id"]
        hub = hubs_by_node[nid]
        height = float(link["length_mm"])
        diameter = float(decl["diameter_mm"])
        cut = select_flat_shaft_cut_length(
            diameter,
            (height - sep_tol, height + sep_tol),
            cut_tolerance_mm=float(fit_policy["cut_tolerance_mm"]),
            max_tilt_rad=float(fit_policy["max_tilt_rad"]),
            axial_centring_tolerance_mm=float(fit_policy["axial_centring_tolerance_mm"]),
            root_gap_per_end_mm=root_gap,
        )
        # Clear annular radius inside the rectangular solid pocket.
        pocket_clear_r = min(
            float(hub["recess_half_width_mm"]),
            float(hub["recess_half_depth_mm"]),
        )
        upper_throat = float(decl["strength_basis"]["welds"]["upper"]["throat_mm"])
        lower_throat = float(decl["strength_basis"]["welds"]["lower"]["throat_mm"])
        weld_leg = math.sqrt(2.0) * max(upper_throat, lower_throat)
        shaft_off = float(decl["lower_weld_position_allowance_mm"])
        # Relative radial runout across half shaft height due to maximum angular tilt.
        rel_radial = (height / 2.0) * math.sin(float(fit_policy["max_tilt_rad"]))
        sweep = annular_weld_tool_body_bounds(
            shaft_radius_mm=diameter / 2.0,
            weld_leg_mm=weld_leg,
            pocket_clear_radius_mm=pocket_clear_r,
            open_slab_height_mm=height,
            absolute_end_offset_mm=shaft_off,
            relative_radial_uncertainty_mm=rel_radial,
            tool_lead_mm=float(fit_policy["tool_lead_mm"]),
            tool_body_length_mm=float(fit_policy["tool_body_length_mm"]),
            approach_angle_rad=float(fit_policy["approach_angle_rad"]),
        )
        radial_margin = float(sweep["maximum_body_radius_mm"]) - tool_radius
        cut_ok = cut["status"] == "GEOMETRY_CANDIDATE"
        sweep_ok = radial_margin >= min_clear
        items[bid] = {
            "node_id": nid,
            "nominal_separation_mm": height,
            "axial_cut_window": cut,
            "weld_tool_bounds": sweep,
            "radial_clearance_margin_mm": radial_margin,
            "required_radial_clearance_mm": min_clear,
            "status": "PASS" if (cut_ok and sweep_ok) else "FAIL",
        }
    return {
        "schema": "scaffold.roof_level2_link_fit_and_access/1",
        "items": items,
        "all_pass": bool(items) and all(v["status"] == "PASS" for v in items.values()),
        "capacity_approval": False,
    }


def _compute_lower_plates_inline(
    raw_base: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
) -> dict[str, Any]:
    """Compute min/nominal/max lower plate thickness sensitivity directly."""
    supports = {v["bearing_id"]: v["bearing_link"] for v in raw_base["supports"]}
    cases = set(raw_base["load_combinations"])
    results: dict[str, dict[str, Any]] = {}
    for bid, link in sorted(supports.items()):
        seat = report["bearing_contact_demands"][bid]["seat_footprint"]["embedded_plate"]
        fit = seat["anchor_fit"]
        calc = physical["contact_checks"][bid]
        basis = calc["basis"]
        mat = lower_weld_capacities(link, basis)
        lo, hi = mat["plate_thickness_bounds_mm"]
        pw, pd, t = fit["plate_mm"]
        states = physical["qualification_support_states"][bid]
        actions = {c: states[c]["top_actions_kn_knm"] for c in sorted(cases)}
        factors = {c: raw_base["load_combinations"][c].get("SELF_WEIGHT", 0.0) for c in sorted(cases)}
        by_thickness: dict[str, dict[str, Any]] = {}
        for sample in sorted({lo, t, hi}):
            sampled_fit = deepcopy(fit)
            sampled_fit["plate_mm"] = [pw, pd, sample]
            demands = {c: plate_bottom_wrench(w, sample) for c, w in actions.items()}
            solved = flexible_plate_contact_cases(basis, sampled_fit, link, demands, factors)
            rows: dict[str, dict[str, Any]] = {}
            for c, row in solved.items():
                fy = float(row["plate_yield_limit_mpa"])
                coarse = float(row["coarse_plate_elastic_vm_corner_bound_mpa"])
                fine = float(row["plate_elastic_vm_corner_bound_mpa"])
                if sample == t:
                    old = calc["cases"][c]["flexible_plate_check"]
                    if not all(
                        math.isclose(row[k], old[k], rel_tol=1e-7, abs_tol=1e-7)
                        for k in (
                            "plate_elastic_vm_corner_bound_mpa",
                            "coarse_plate_elastic_vm_corner_bound_mpa",
                            "plate_weight_kn",
                        )
                    ):
                        fail(f"nominal plate screen replay mismatch at {bid}/{c}")
                rows[c] = {
                    "coarse_vm_mpa": coarse,
                    "fine_vm_mpa": fine,
                    "yield_limit_mpa": fy,
                    "utilization": max(coarse, fine) / fy,
                    "bottom_wrench": demands[c],
                    "plate_weight_kn": float(row["plate_weight_kn"]),
                }
            controlling = max(rows, key=lambda c: rows[c]["utilization"])
            by_thickness[str(sample)] = {
                "thickness_mm": sample,
                "cases": rows,
                "maximum_utilization": rows[controlling]["utilization"],
                "governing_case": controlling,
            }
        controlling_t = max(by_thickness, key=lambda k: by_thickness[k]["maximum_utilization"])
        max_u = float(by_thickness[controlling_t]["maximum_utilization"])
        results[bid] = {
            "node_id": report["bearing_nodes"][bid]["node_id"],
            "thickness_samples": by_thickness,
            "maximum_utilization": max_u,
            "governing_thickness_mm": float(controlling_t),
            "status": "PASS" if max_u <= 1.0 else "FAIL",
            "capacity_approval": False,
        }
    return {
        "schema": "scaffold.roof_lower_receiver_plate_review/1",
        "scope": "fixed_top_wrench_discrete_thickness_samples_two_meshes_only",
        "frame_source_sha256": digest(raw_base),
        "physical_response_sha256": digest(physical),
        "items": results,
        "capacity_approval": False,
        "assembly_rating": False,
    }


def _check_lower_plates(
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
    evidence_input: dict[str, Any],
) -> dict[str, Any]:
    """Compute or independently verify exact source-bound lower plate thickness review."""
    raw_base = strip_level2_evidence(raw)
    supplied = evidence_input.get("lower_plate_review")
    if supplied is None:
        return _compute_lower_plates_inline(raw_base, report, physical)
    if (
        not isinstance(supplied, dict)
        or supplied.get("schema") != "scaffold.roof_lower_receiver_plate_review/1"
        or supplied.get("capacity_approval") is not False
    ):
        fail("supplied lower_plate_review must use canonical schema and capacity_approval=False")
    if not _matches_receipt_response(raw, physical, supplied):
        fail("supplied lower_plate_review must match exact solved physical response")
    supports = {v["bearing_id"]: v["bearing_link"] for v in raw["supports"]}
    items = supplied.get("items")
    if not isinstance(items, dict) or set(items) != set(supports):
        fail("supplied lower_plate_review missing bearing inventory")
    cases = set(raw["load_combinations"])
    for bid, link in sorted(supports.items()):
        row = items[bid]
        calc = physical["contact_checks"][bid]
        basis = calc["basis"]
        mat = lower_weld_capacities(link, basis)
        lo, hi = mat["plate_thickness_bounds_mm"]
        t_nom = float(basis["plate_mm"][2])
        expected_samples = {str(s) for s in sorted({lo, t_nom, hi})}
        samples = row.get("thickness_samples")
        if not isinstance(samples, dict) or set(samples) != expected_samples:
            fail(f"lower_plate_review thickness samples incomplete for {bid}")
        # Cross-verify nominal thickness against live physical contact check to prevent forgery.
        nom_cases = samples[str(t_nom)]["cases"]
        if set(nom_cases) != cases:
            fail(f"lower_plate_review nominal cases incomplete for {bid}")
        for case in cases:
            old = calc["cases"][case]["flexible_plate_check"]
            rec = nom_cases[case]
            if not (
                math.isclose(rec["fine_vm_mpa"], old["plate_elastic_vm_corner_bound_mpa"], rel_tol=1e-7, abs_tol=1e-7)
                and math.isclose(rec["coarse_vm_mpa"], old["coarse_plate_elastic_vm_corner_bound_mpa"], rel_tol=1e-7, abs_tol=1e-7)
                and math.isclose(rec["plate_weight_kn"], old["plate_weight_kn"], rel_tol=1e-7, abs_tol=1e-7)
            ):
                fail(f"supplied lower_plate_review nominal stress disagrees with physical solve at {bid}/{case}")
        max_u = max(
            float(c_row["utilization"])
            for s_row in samples.values()
            for c_row in s_row["cases"].values()
        )
        expected_status = "PASS" if max_u <= 1.0 else "FAIL"
        if row.get("status") != expected_status:
            fail(f"supplied lower_plate_review status tampered at {bid}")
    return supplied


def _ec2_column_shear_check(
    width_mm: float,
    depth_mm: float,
    bar_axis_cover_mm: float,
    bar_area_mm2: float,
    tie_diameter_mm: float,
    tie_spacing_mm: float,
    fck_mpa: float,
    fyk_mpa: float,
    gamma_c: float,
    gamma_s: float,
    v_ed_kn: float,
    n_ed_compression_kn: float,
) -> dict[str, Any]:
    """EN 1992-1-1:2004 §6.2.2-6.2.3 conservative RC column shear check."""
    d_eff = depth_mm - bar_axis_cover_mm
    if d_eff <= 0.0:
        fail("positive effective column depth required for shear check")
    ac_mm2 = width_mm * depth_mm
    # Only half the 4-bar longitudinal area sits in the tension face.
    as_tens = 0.5 * bar_area_mm2
    rho_l = min(0.02, as_tens / (width_mm * d_eff))
    k_scale = min(2.0, 1.0 + math.sqrt(200.0 / d_eff))
    c_rdc = 0.18 / gamma_c
    v_min = 0.035 * (k_scale ** 1.5) * math.sqrt(fck_mpa)
    fcd = 0.85 * fck_mpa / gamma_c
    sigma_cp = min(max(0.0, n_ed_compression_kn * 1000.0 / ac_mm2), 0.2 * fcd)
    v_rdc_n = max(
        (c_rdc * k_scale * ((100.0 * rho_l * fck_mpa) ** (1.0 / 3.0)) + 0.15 * sigma_cp) * width_mm * d_eff,
        (v_min + 0.15 * sigma_cp) * width_mm * d_eff,
    )
    v_rdc_kn = v_rdc_n / 1000.0

    # Conservative 45-degree truss (cot theta = 1.0) with 2-leg closed ties.
    a_sw = 2.0 * math.pi * (tie_diameter_mm ** 2) / 4.0
    z_arm = 0.9 * d_eff
    fywd = fyk_mpa / gamma_s
    v_rds_kn = (a_sw / tie_spacing_mm) * z_arm * fywd / 1000.0
    nu1 = 0.6 * (1.0 - fck_mpa / 250.0)
    v_rdmax_kn = (width_mm * z_arm * nu1 * fcd * 0.5) / 1000.0  # cot(45) + tan(45) = 2

    capacity_kn = min(max(v_rdc_kn, v_rds_kn), v_rdmax_kn)
    u = v_ed_kn / capacity_kn if capacity_kn > 0.0 else math.inf
    return {
        "v_ed_kn": v_ed_kn,
        "v_rdc_kn": v_rdc_kn,
        "v_rds_kn": v_rds_kn,
        "v_rdmax_kn": v_rdmax_kn,
        "capacity_kn": capacity_kn,
        "utilization": u,
        "status": "PASS" if u <= 1.0 else "FAIL",
    }


def _preliminary_footing_check(
    col_width_mm: float,
    sls_reactions: list[tuple[str, list[float]]],
    uls_reactions: list[tuple[str, list[float]]],
    fdn_policy: dict[str, Any],
) -> dict[str, Any]:
    """WST 1008-38 §6.1 preliminary spread footing sizing + EN 1992-1-1 §6.4 punching shear."""
    q_allow = float(fdn_policy["q_allowable_kpa"])
    h_f_mm = float(fdn_policy["footing_thickness_mm"])
    h_f_m = h_f_mm / 1000.0
    fck = float(fdn_policy["concrete_fck_mpa"])
    cover = float(fdn_policy["cover_mm"])
    gamma_c = float(fdn_policy["gamma_c"])
    rho_conc = 24.0  # kN/m3

    # Size initial square footing from governing SLS service compression via civil.footing_area.
    max_sls_p = max((max(0.0, r[2]) for _, r in sls_reactions), default=0.0)
    # Footing self-weight reduces net allowable bearing capacity.
    net_q_allow = q_allow - rho_conc * h_f_m
    if net_q_allow <= 10.0:
        fail("footing thickness exceeds allowable net bearing capacity")
    base_sizing = footing_area(max(1.0, max_sls_p), net_q_allow)
    min_width_m = max(1.0, col_width_mm / 1000.0 + 0.6, float(base_sizing["width_m"]))

    # Increment width in 100 mm steps (bounded up to 4.0 m) to clear eccentric bearing + kern.
    selected_b_m: float | None = None
    bearing_eval: dict[str, Any] = {}
    b_candidate = math.ceil(min_width_m * 10.0) / 10.0
    while b_candidate <= 4.0 + 1e-9:
        area_m2 = b_candidate * b_candidate
        footing_wt_kn = area_m2 * h_f_m * rho_conc
        case_rows: dict[str, dict[str, Any]] = {}
        ok = True
        for case, wrench in sls_reactions:
            # Bottom-of-column reaction ON foundation: downward compression = max(0, bottom[2]).
            p_tot = wrench[2] + footing_wt_kn
            mx = abs(wrench[3]) + abs(wrench[1]) * h_f_m
            my = abs(wrench[4]) + abs(wrench[0]) * h_f_m
            if p_tot <= 0.0:
                ok = False
                case_rows[case] = {"p_total_kn": p_tot, "q_max_kpa": math.inf, "utilization": math.inf, "status": "FAIL"}
                continue
            ex = my / p_tot
            ey = mx / p_tot
            kern_ratio = 6.0 * (ex + ey) / b_candidate
            q_max = (p_tot / area_m2) * (1.0 + kern_ratio)
            q_min = (p_tot / area_m2) * (1.0 - kern_ratio)
            u_bearing = q_max / q_allow
            case_ok = u_bearing <= 1.0 and q_min >= 0.0
            if not case_ok:
                ok = False
            case_rows[case] = {
                "p_total_kn": p_tot,
                "q_max_kpa": q_max,
                "q_min_kpa": q_min,
                "utilization": u_bearing,
                "status": "PASS" if case_ok else "FAIL",
            }
        bearing_eval = {
            "width_m": round(b_candidate, 3),
            "area_m2": round(area_m2, 3),
            "footing_self_weight_kn": round(footing_wt_kn, 3),
            "max_utilization": max(r["utilization"] for r in case_rows.values()),
            "cases": case_rows,
            "status": "PASS" if ok else "FAIL",
        }
        if ok:
            selected_b_m = round(b_candidate, 3)
            break
        b_candidate = round(b_candidate + 0.1, 3)

    # EN 1992-1-1 §6.4.4 conservative punching shear check at distance 2d around column face.
    b_final_m = selected_b_m if selected_b_m is not None else round(b_candidate - 0.1, 3)
    d_eff_mm = h_f_mm - cover - 16.0
    if d_eff_mm <= 50.0:
        fail("effective footing depth too small for punching shear")
    u_1_mm = 4.0 * col_width_mm + 2.0 * math.pi * (2.0 * d_eff_mm)
    # Conservative minimum flexural reinforcement ratio rho = 0.002 for punching capacity.
    k_scale = min(2.0, 1.0 + math.sqrt(200.0 / d_eff_mm))
    v_rdc_mpa = max(
        (0.18 / gamma_c) * k_scale * ((100.0 * 0.002 * fck) ** (1.0 / 3.0)),
        0.035 * (k_scale ** 1.5) * math.sqrt(fck),
    )
    v_rd_punch_kn = v_rdc_mpa * u_1_mm * d_eff_mm / 1000.0
    # Conservative beta = 1.50 for biaxial eccentricity per EN 1992-1-1 Fig 6.21N corner/eccentric bound.
    max_uls_p = max((max(0.0, r[2]) for _, r in uls_reactions), default=0.0)
    punch_u = (1.50 * max_uls_p) / v_rd_punch_kn if v_rd_punch_kn > 0.0 else math.inf
    punch_ok = punch_u <= 1.0

    overall_ok = (selected_b_m is not None) and punch_ok
    return {
        "schema": "scaffold.roof_level2_preliminary_footing/1",
        "basis_ref": fdn_policy["basis_ref"],
        "q_allowable_kpa": q_allow,
        "soil_test_required": True,
        "civil_footing_area_reference": base_sizing,
        "selected_width_m": b_final_m,
        "footing_thickness_mm": h_f_mm,
        "bearing": bearing_eval,
        "punching_shear": {
            "d_eff_mm": d_eff_mm,
            "control_perimeter_u1_mm": u_1_mm,
            "v_rd_kn": v_rd_punch_kn,
            "max_uls_axial_kn": max_uls_p,
            "eccentricity_factor_beta": 1.50,
            "utilization": punch_u,
            "status": "PASS" if punch_ok else "FAIL",
        },
        "status": "PASS" if overall_ok else "FAIL",
        "capacity_approval": False,
    }


def _check_contact_rc_and_foundation(
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
    fdn_policy: dict[str, Any],
) -> dict[str, Any]:
    """Verify RC column stack cages, shear, SLS crack width, stud interface, and preliminary footing."""
    cage_report = report.get("rc_stack_cage_search")
    if cage_report is None:
        fail("rc_stack_cage_search is required for Level 2 bearing contact qualification")
    coupling = raw["coupled_plate_contacts"]
    rc_screen_cfg = coupling["support_stack"]["rc_section_screen"]
    stacks = coupling["column_stacks"]
    states = physical["qualification_support_states"]
    contacts = physical["contact_checks"]
    cases = sorted(raw["load_combinations"])

    # Classify SLS vs ULS cases from calculated_load_basis or wind_design_basis.
    q = report["multiport_qualification"]
    calc_load = q.get("calculated_load_basis")
    wind_basis = raw.get("roof_normal_pressure_transfer", {}).get("wind_design_basis", {})
    if isinstance(calc_load, dict):
        sls_case_set = set(calc_load["serviceability_combinations"])
        uls_case_set = set(calc_load["strength_combinations"])
    else:
        cls = wind_basis.get("classifications", {})
        sls_case_set = {c for c, s in cls.items() if s == "SLS"} | ({c for c in cases if c == "G"} if "G" in cases else set())
        uls_case_set = set(cases) - sls_case_set

    items: dict[str, dict[str, Any]] = {}
    for bid, chain in sorted(stacks.items()):
        calc = contacts[bid]
        basis = calc["basis"]
        decl = basis["declaration"]
        fck = float(decl["concrete_fck_mpa"])
        fyk = float(decl["reinforcement_fyk_mpa"])
        gamma_c = float(rc_screen_cfg["gamma_c"])
        gamma_s = float(rc_screen_cfg["gamma_s"])
        if not math.isclose(fck, float(fdn_policy["concrete_fck_mpa"]), rel_tol=0.0, abs_tol=1e-6):
            fail(f"foundation concrete_fck_mpa differs from bearing {bid} column concrete")

        # 1. Verify upper + lower column cages from rc_stack_cage_search + column shear.
        column_results: dict[str, dict[str, Any]] = {}
        stack_cages_ok = True
        stack_shear_ok = True
        for idx, col in enumerate(chain):
            cid = col["column_id"]
            cage_row = cage_report["columns"][cid]
            selected = cage_row.get("selected")
            cage_ok = selected is not None and bool(selected.get("within_reference_checks"))
            if not cage_ok:
                stack_cages_ok = False
                column_results[cid] = {"cage_status": "FAIL", "shear_status": "INCOMPLETE"}
                continue
            cage = selected["cage"]
            max_shear_u = 0.0
            worst_shear: dict[str, Any] = {}
            for case in cases:
                replay = states[bid][case]["column_stack_replay"]["columns"][idx]
                top_f, bot_f = replay["end_forces_on_member_kn_knm"]
                # Shear is constant along column under coaxial self-weight.
                v_ed = max(math.hypot(top_f[0], top_f[1]), math.hypot(bot_f[0], bot_f[1]))
                n_comp = min(max(0.0, -top_f[2]), max(0.0, bot_f[2]))
                sh = _ec2_column_shear_check(
                    float(col["width_mm"]),
                    float(col["depth_mm"]),
                    float(cage["bar_axis_cover_mm"]),
                    float(cage["bar_area_mm2"]),
                    float(cage["tie_diameter_mm"]),
                    float(cage["tie_spacing_mm"]),
                    fck,
                    fyk,
                    gamma_c,
                    gamma_s,
                    v_ed,
                    n_comp,
                )
                if sh["utilization"] >= max_shear_u:
                    max_shear_u = sh["utilization"]
                    worst_shear = {"case": case, **sh}
            shear_ok = max_shear_u <= 1.0
            if not shear_ok:
                stack_shear_ok = False
            column_results[cid] = {
                "position": "upper" if idx == 0 else "lower",
                "bar_diameter_mm": cage["bar_diameter_mm"],
                "cage_utilization": selected["maximum_utilization"],
                "cage_status": "PASS",
                "shear": worst_shear,
                "shear_status": "PASS" if shear_ok else "FAIL",
            }

        # 2. Splitting reinforcement + SLS crack-width check via civil.ec2_rebar_crack_width.
        split_geom = basis.get("splitting_reinforcement_geometry")
        splitting_ok = (
            split_geom is not None
            and bool(split_geom.get("within_geometry_bounds"))
            and all(
                bool(calc["cases"][c].get("splitting_reinforcement_check", {}).get("within_component_bounds"))
                for c in cases
            )
        )
        crack_check: dict[str, Any]
        if split_geom is not None:
            s_decl = split_geom["declaration"]
            u_bar_d = float(s_decl["diameter_mm"])
            u_area = float(split_geom["bar_area_mm2"])
            # Peak SLS anchor tension per direction -> steel stress in orthogonal U-bar leg.
            sls_max_t = max(
                (sum(calc["cases"][c]["anchor_tensions_kn"]) for c in sorted(sls_case_set)),
                default=0.0,
            )
            steel_stress = min(600.0, (0.5 * sls_max_t * 1000.0) / u_area)
            cover_u = float(split_geom["geometry_clearances_mm"]["surface_cover_mm"])
            # Effective tension zone around the U-bar per EN 1992-1-1 §7.3.2(3): min(2.5*(c+d/2), b/2).
            b_col = float(chain[0]["width_mm"])
            h_c_eff = min(2.5 * (cover_u + u_bar_d / 2.0), b_col / 2.0)
            ac_eff = b_col * h_c_eff
            spacing_u = min(5.0 * (cover_u + u_bar_d / 2.0), max(u_bar_d, 2.0 * float(s_decl["halfspan_mm"])))
            # Use close-bar spacing bounded to the U-bar tension zone model domain.
            spacing_eff = min(spacing_u, 5.0 * (cover_u + u_bar_d / 2.0))
            ecm = 22000.0 * (((fck + 8.0) / 10.0) ** 0.3)
            fctm = 0.30 * (fck ** (2.0 / 3.0))
            crack_check = ec2_rebar_crack_width(
                steel_stress_mpa=steel_stress,
                es_mpa=200000.0,
                ecm_mpa=ecm,
                fct_eff_mpa=fctm,
                as_mm2=2.0 * u_area,  # two legs of each U-bar resisting splitting across section
                ac_eff_mm2=ac_eff,
                diameter_mm=u_bar_d,
                cover_mm=cover_u,
                spacing_mm=spacing_eff,
                kt=0.4,  # long-term loading (conservative)
                k1=0.8,  # high-bond deformed bars
                k2=1.0,  # pure tension (conservative)
                limit_mm=float(fdn_policy["crack_width_limit_mm"]),
            )
            crack_ok = bool(crack_check["within_limit"])
        else:
            crack_check = {"within_limit": False, "reason": "missing_splitting_reinforcement"}
            crack_ok = False

        # 3. Edge tolerance + stud/plate flush interface checks.
        edge_ok = (
            "edge_tolerance_geometry" in basis
            and all(
                bool(calc["cases"][c].get("edge_tolerance_check", {}).get("within_component_bounds"))
                for c in cases
            )
        )
        fit_geo = basis["maximum_plate_thickness_geometry"]
        stud_interface_ok = (
            fit_geo.get("status") == "within_declared_geometry_bounds"
            and fit_geo.get("plate_offset_mm") == [0.0, 0.0]
            and all(
                max(calc["cases"][c]["conditional_steel_interaction"]) <= 1.0
                and max(calc["cases"][c]["conditional_pullout_utilization"]) <= 1.0
                for c in cases
            )
        )
        shortfalls_empty = all(not component_shortfalls(calc, c) for c in cases)

        # 4. Preliminary spread footing check at bottom of lower column stack.
        bottom_col = chain[-1]
        sls_bot = [
            (c, states[bid][c]["column_stack_replay"]["columns"][-1]["end_forces_on_member_kn_knm"][1])
            for c in sorted(sls_case_set)
        ]
        uls_bot = [
            (c, states[bid][c]["column_stack_replay"]["columns"][-1]["end_forces_on_member_kn_knm"][1])
            for c in sorted(uls_case_set)
        ]
        footing_res = _preliminary_footing_check(
            float(bottom_col["width_mm"]), sls_bot, uls_bot, fdn_policy
        )
        footing_ok = footing_res["status"] == "PASS"

        all_contact_ok = (
            stack_cages_ok
            and stack_shear_ok
            and splitting_ok
            and crack_ok
            and edge_ok
            and stud_interface_ok
            and shortfalls_empty
            and footing_ok
        )
        items[bid] = {
            "columns": column_results,
            "stack_cages_pass": stack_cages_ok,
            "stack_shear_pass": stack_shear_ok,
            "splitting_reinforcement_pass": splitting_ok,
            "sls_crack_width_check": crack_check,
            "sls_crack_width_pass": crack_ok,
            "edge_tolerance_pass": edge_ok,
            "stud_interface_pass": stud_interface_ok,
            "component_shortfalls_empty": shortfalls_empty,
            "preliminary_foundation": footing_res,
            "preliminary_foundation_pass": footing_ok,
            "status": "PASS" if all_contact_ok else "FAIL",
        }
    return {
        "schema": "scaffold.roof_level2_contact_rc_foundation/1",
        "items": items,
        "all_pass": bool(items) and all(v["status"] == "PASS" for v in items.values()),
        "capacity_approval": False,
    }


def evaluate_level2_assembly_evidence(
    plane: dict[str, Any],
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
) -> dict[str, Any]:
    """Run all independent Level 2 assembly evidence checks on the solved frame."""
    evidence_input = validate_evidence_input(raw[KEY])
    if (
        report.get("source_sha256") != digest(raw)
        or physical.get("source_sha256") != digest(raw["multiport_joint_stiffness"])
    ):
        fail("exact current frame and physical response required")

    # 1. Per-joint 42-node 3D solid FEM two-mesh convergence check.
    mesh_decl = evidence_input["mesh_convergence"]
    mesh_conv = compare_roof_matrices(
        plane,
        raw["multiport_joint_stiffness"],
        mesh_decl["fine_matrices"],
        energy_tolerance=float(mesh_decl["energy_tolerance"]),
        gravity_tolerance=float(mesh_decl["gravity_tolerance"]),
    )

    # 2. Per-joint 42-node 3D solid FEM elastic body stress + hollow wall slenderness.
    body_stress = _check_body_stress_and_slenderness(
        raw, report, physical, evidence_input["body_stress"]
    )

    # 3. Bearing link axial cut-length tolerance window + 3D weld-tool clearance.
    link_fit = _check_link_fit_and_access(raw, report, evidence_input["shaft_fit_policy"])

    # 4. Bearing link lateral offset fixed-wrench bounds (reuses canonical calculator).
    # Note: review_fixed_wrench_offsets expects engineering_design already attached;
    # evaluate directly on physical/local link ratings so this runs cleanly BEFORE
    # attach_calculated_design finalizes engineering_design.
    offsets = _evaluate_link_offsets_inline(raw, report, physical)

    # 5. Lower receiver plate thickness envelope across min/nominal/max thicknesses.
    lower_plates = _check_lower_plates(raw, report, physical, evidence_input)

    # 6. Bearing contact RC column cages, shear, SLS crack width, stud interface & preliminary footing.
    contact_rc = _check_contact_rc_and_foundation(
        raw, report, physical, evidence_input["preliminary_foundation_policy"]
    )

    # 7. Level 2 quantitative SLS checks covering all 6 Thai 2567 serviceability items.
    level2_sls = _check_level2_sls(raw, report, physical)

    return {
        "schema": RESULT_SCHEMA,
        "basis_ref": BASIS_REF,
        "frame_source_sha256": digest(raw),
        "physical_source_sha256": physical_source_digest(raw),
        "physical_response_sha256": digest(physical),
        "mesh_convergence": mesh_conv,
        "body_stress": body_stress,
        "link_fit_and_access": link_fit,
        "link_lateral_offsets": offsets,
        "lower_receiver_plates": lower_plates,
        "contact_rc_and_foundation": contact_rc,
        "level2_serviceability": level2_sls,
        "all_checks_pass": bool(
            mesh_conv["within_tolerance"] == mesh_conv["required"]
            and body_stress["all_pass"]
            and link_fit["all_pass"]
            and offsets["all_pass"]
            and all(v["status"] == "PASS" for v in lower_plates["items"].values())
            and contact_rc["all_pass"]
            and level2_sls["all_pass"]
        ),
        "review_status": "PENDING",
        "capacity_approval": False,
        "construction_approval": False,
        "engineer_review_required": list(LEVEL3_ENGINEER_REVIEW_CHECKLIST),
    }


def _check_level2_sls(
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
) -> dict[str, Any]:
    """Quantitatively bound all 6 Level 2 residential roof serviceability items.

    1. ceiling_applicability: checks strictest Thai 2567 Table 1 'plastered' envelope.
    2. actual_wind: verifies non-synthetic DPT 1311-50/EN 1991-1-4 SLS wind increments.
    3. hub_interior_deflection + support_axis_extrapolation: adds exact maximum
       multiport port-to-rigid-reference vertical differential deflection across
       all 42 hubs conservatively onto every span's peak beam deflection.
    4. covering_and_support_drift: bounds bearing-head horizontal drift against H/300.
    5. vibration: verifies fundamental vertical frequency f1 >= 5.0 Hz from total
       gravity + hub deflection bound (non-habitable residential roof screen).
    """
    sls = physical.get("thai_2567_serviceability")
    if not isinstance(sls, dict):
        fail("thai_2567_serviceability grid result required for Level 2 SLS verification")
    ceiling = sls.get("ceiling_assumption")
    ceiling_ok = ceiling == "plastered"

    wind_screen = sls.get("wind_increment_screen")
    q = report["multiport_qualification"]
    calc_load = q.get("calculated_load_basis")
    load_ok = q.get("load_basis") is not None or (
        isinstance(calc_load, dict) and calc_load.get("status") == "PASS"
    )
    wind_ok = bool(
        isinstance(wind_screen, dict)
        and wind_screen.get("within_declared_limits") is True
        and not wind_screen.get("unmatched")
        and wind_screen.get("basis_kind") != "synthetic_qa"
        and load_ok
    )

    # Identify all SLS combinations.
    sls_cases: set[str] = {str(sls["total_case"]), str(sls["dead_case"])}
    if isinstance(wind_screen, dict):
        sls_cases.update(wind_screen.get("pairs", {}).keys())

    # Exact maximum vertical port-to-rigid-reference differential deflection across all hubs.
    max_hub_diff_mm = 0.0
    for nid, by_case in physical["joint_actions"].items():
        for case in sls_cases:
            row = by_case.get(case)
            if row is None:
                continue
            ref_z = float(row["rigid_reference_motion_mm_100rad"][2])
            for pm in row["port_motion_mm_100rad"]:
                diff = abs(float(pm[2]) - ref_z)
                if diff > max_hub_diff_mm:
                    max_hub_diff_mm = diff

    # Conservatively add hub interior differential motion onto every gravity + wind span check.
    bounded_gravity_u = max(
        (float(c["demand_mm"]) + max_hub_diff_mm) / float(c["limit_mm"])
        for c in sls["checks"]
    )
    bounded_wind_u = (
        max(
            (float(c["demand_mm"]) + max_hub_diff_mm) / float(c["limit_mm"])
            for c in wind_screen["checks"]
        )
        if isinstance(wind_screen, dict) and wind_screen.get("checks")
        else math.inf
    )
    hub_bounded_ok = (
        not sls.get("unassessed_member_ids")
        and bounded_gravity_u <= 1.0
        and bounded_wind_u <= 1.0
    )

    # Column-head horizontal drift across all bearing stacks under SLS cases (limit H / 300).
    stacks = raw["coupled_plate_contacts"]["column_stacks"]
    states = physical["qualification_support_states"]
    max_drift_ratio = 0.0
    max_drift_mm = 0.0
    for bid, chain in sorted(stacks.items()):
        total_h_mm = sum(float(col["height_mm"]) for col in chain)
        for case in sls_cases:
            motion = states[bid][case]["contact_motion_m_rad"]
            horiz_mm = math.hypot(float(motion[0]) * 1000.0, float(motion[1]) * 1000.0)
            ratio = horiz_mm / (total_h_mm / 300.0)
            if ratio > max_drift_ratio:
                max_drift_ratio = ratio
                max_drift_mm = horiz_mm
    drift_ok = max_drift_ratio <= 1.0

    # Fundamental vertical frequency lower bound: f1 = 1/(2*pi) * sqrt(g / delta_total_m).
    max_gravity_mm = max(
        float(c["demand_mm"])
        for c in sls["checks"]
        if c["effect"] == "dead_plus_live"
    ) + max_hub_diff_mm
    delta_m = max(1e-6, max_gravity_mm / 1000.0)
    f1_hz = (1.0 / (2.0 * math.pi)) * math.sqrt(9.80665 / delta_m)
    vibration_ok = f1_hz >= 5.0

    all_pass = bool(ceiling_ok and wind_ok and hub_bounded_ok and drift_ok and vibration_ok)
    return {
        "schema": "scaffold.roof_level2_serviceability_verification/1",
        "ceiling_envelope": ceiling,
        "ceiling_applicability_pass": ceiling_ok,
        "actual_wind_sls_pass": wind_ok,
        "max_hub_interior_differential_mm": max_hub_diff_mm,
        "hub_bounded_gravity_utilization": bounded_gravity_u,
        "hub_bounded_wind_utilization": bounded_wind_u,
        "hub_and_support_axis_bound_pass": hub_bounded_ok,
        "max_support_horizontal_drift_mm": max_drift_mm,
        "support_drift_h_over_300_utilization": max_drift_ratio,
        "covering_and_support_drift_pass": drift_ok,
        "estimated_fundamental_frequency_hz": f1_hz,
        "vibration_5hz_roof_screen_pass": vibration_ok,
        "resolved_items": (
            [
                "ceiling_applicability",
                "actual_wind",
                "hub_interior_deflection",
                "covering_and_support_drift",
                "vibration",
                "support_axis_extrapolation",
            ]
            if all_pass
            else []
        ),
        "all_pass": all_pass,
        "capacity_approval": False,
    }


def _evaluate_link_offsets_inline(
    raw: dict[str, Any],
    report: dict[str, Any],
    physical: dict[str, Any],
) -> dict[str, Any]:
    """Compute exact lateral offset bounds using roof_calculated_link_rating kernels."""
    from app.services.calculators.roof_calculated_link_rating import (
        interaction,
        lateral_offset_interaction_bound,
    )

    local = report["calculated_local_interface_resistance"]["link_component_ratings"]
    fit = report["all_receiver_hubs"]["declared_lateral_link_fit"]
    supports = {v["bearing_id"]: v["bearing_link"] for v in raw["supports"]}
    links = local["links"]
    results: dict[str, dict[str, Any]] = {}
    for bid, r in sorted(links.items()):
        f = fit["items"][bid]
        decl = supports[bid]
        e = float(decl["lower_weld_position_allowance_mm"])
        ep = float(f["plate_placement_allowance_mm"])
        if f["status"] != "PASS" or f["shaft_position_allowance_mm"] != e:
            fail(f"invalid lateral link fit at {bid}")
        rows: dict[str, dict[str, float]] = {}
        for case, a in sorted(physical["link_checks"][bid].items()):
            uw, lw = (a[end]["action_kn_knm"] for end in ("upper", "lower"))
            before = r["cases"][case]
            for mode, ratio in (
                ("shaft_section", max(interaction(uw, r["shaft"]), interaction(lw, r["shaft"]))),
                ("upper_weld", interaction(uw, r["upper_weld"])),
                ("lower_weld", interaction(lw, r["lower_weld"])),
            ):
                if not math.isclose(ratio, before[mode + "_utilization"], rel_tol=1e-12, abs_tol=1e-12):
                    fail(f"nominal interaction mismatch at {bid}/{case}/{mode}")
            rows[case] = {
                "shaft_section": max(
                    lateral_offset_interaction_bound(uw, r["shaft"], e),
                    lateral_offset_interaction_bound(lw, r["shaft"], e),
                ),
                "upper_weld": lateral_offset_interaction_bound(uw, r["upper_weld"], e),
                "lower_weld": lateral_offset_interaction_bound(lw, r["lower_weld"], e + ep),
            }
        maxima: dict[str, dict[str, Any]] = {
            k: {
                "utilization": max(v[k] for v in rows.values()),
                "governing_case": max(rows, key=lambda c: rows[c][k]),
            }
            for k in ("shaft_section", "upper_weld", "lower_weld")
        }
        results[bid] = {
            "node_id": f["node_id"],
            "shaft_offset_mm": e,
            "lower_offset_mm": e + ep,
            "cases": rows,
            "maxima": maxima,
            "status": "PASS" if all(float(v["utilization"]) <= 1.0 for v in maxima.values()) else "FAIL",
        }
    return {
        "schema": "scaffold.roof_level2_link_lateral_offsets/1",
        "items": results,
        "all_pass": bool(results) and all(v["status"] == "PASS" for v in results.values()),
        "capacity_approval": False,
    }


def strip_level2_evidence(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of frame_analysis without post-matrix Level 2 evidence."""
    return {k: v for k, v in raw.items() if k != KEY}
