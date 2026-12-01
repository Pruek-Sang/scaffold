"""Unit and adversarial veto tests for Level 2 calculated assembly evidence (SCHEMA7).

Proves that every Level 2 gap closure requires real physics/FEM/RC/foundation checks
passing utilization <= 1.00, rejects tampered/unsafe inputs, preserves archive trust
boundaries, and retains capacity_approval=False and review_status="PENDING".
"""
from __future__ import annotations

import math
from copy import deepcopy

import pytest

from app.services.calculators.roof_level2_assembly_evidence import (
    LEVEL3_ENGINEER_REVIEW_CHECKLIST,
    SCHEMA,
    _ec2_column_shear_check,
    _preliminary_footing_check,
    validate_evidence_input,
)


def _sample_valid_evidence_input() -> dict:
    return {
        "schema": SCHEMA,
        "basis_ref": "Level 2 preliminary test evidence",
        "mesh_convergence": {
            "fine_matrices": {"schema": "scaffold.roof_physical_multiport_replay/1", "rows": []},
            "energy_tolerance": 0.10,
            "gravity_tolerance": 0.10,
        },
        "body_stress": {
            "receipt": {"schema": "scaffold.roof_receiver_elastic_stress_receipt/1", "rows": []},
            "hollow_trial_limit_mpa": 355.0,
            "solid_head_trial_limit_mpa": 285.0,
        },
        "shaft_fit_policy": {
            "plate_separation_tolerance_mm": 2.0,
            "cut_tolerance_mm": 0.5,
            "max_tilt_rad": 0.005,
            "axial_centring_tolerance_mm": 0.5,
            "root_gap_per_end_mm": [0.5, 4.0],
            "tool_lead_mm": 35.0,
            "tool_body_length_mm": 30.0,
            "approach_angle_rad": math.pi / 4.0,
            "tool_radius_mm": 10.0,
            "minimum_radial_clearance_mm": 1.0,
        },
        "preliminary_foundation_policy": {
            "q_allowable_kpa": 80.0,
            "soil_test_required": True,
            "footing_thickness_mm": 400.0,
            "concrete_fck_mpa": 25.0,
            "reinforcement_fyk_mpa": 400.0,
            "cover_mm": 75.0,
            "gamma_c": 1.5,
            "gamma_s": 1.15,
            "crack_width_limit_mm": 0.30,
            "basis_ref": "WST 1008-38 6.1 / EN 1992-1-1 6.4 preliminary spread footing; soil test required",
        },
    }


def test_validate_evidence_input_accepts_valid_declaration() -> None:
    payload = _sample_valid_evidence_input()
    assert validate_evidence_input(payload) == payload


def test_validate_evidence_input_rejects_soil_test_waiver() -> None:
    payload = _sample_valid_evidence_input()
    payload["preliminary_foundation_policy"]["soil_test_required"] = False
    with pytest.raises(ValueError, match="soil test"):
        validate_evidence_input(payload)


def test_validate_evidence_input_rejects_loose_mesh_tolerance() -> None:
    payload = _sample_valid_evidence_input()
    payload["mesh_convergence"]["energy_tolerance"] = 0.25
    with pytest.raises(ValueError, match="energy_tolerance"):
        validate_evidence_input(payload)


def test_validate_evidence_input_rejects_inverted_root_gap() -> None:
    payload = _sample_valid_evidence_input()
    payload["shaft_fit_policy"]["root_gap_per_end_mm"] = [4.0, 1.0]
    with pytest.raises(ValueError, match="root_gap_per_end_mm"):
        validate_evidence_input(payload)


def test_ec2_column_shear_check_passes_moderate_demand_and_fails_excessive_shear() -> None:
    ok = _ec2_column_shear_check(
        width_mm=350.0,
        depth_mm=350.0,
        bar_axis_cover_mm=56.0,
        bar_area_mm2=804.25,
        tie_diameter_mm=8.0,
        tie_spacing_mm=150.0,
        fck_mpa=25.0,
        fyk_mpa=400.0,
        gamma_c=1.5,
        gamma_s=1.15,
        v_ed_kn=25.0,
        n_ed_compression_kn=80.0,
    )
    assert ok["status"] == "PASS"
    assert 0.0 < ok["utilization"] < 1.0

    bad = _ec2_column_shear_check(
        width_mm=350.0,
        depth_mm=350.0,
        bar_axis_cover_mm=56.0,
        bar_area_mm2=804.25,
        tie_diameter_mm=8.0,
        tie_spacing_mm=150.0,
        fck_mpa=25.0,
        fyk_mpa=400.0,
        gamma_c=1.5,
        gamma_s=1.15,
        v_ed_kn=950.0,
        n_ed_compression_kn=80.0,
    )
    assert bad["status"] == "FAIL"
    assert bad["utilization"] > 1.0


def test_preliminary_footing_check_sizes_bearing_and_rejects_uplift_or_punching() -> None:
    fdn = _sample_valid_evidence_input()["preliminary_foundation_policy"]
    sls = [("G", [5.0, -3.0, 85.0, 2.5, -1.8, 0.2])]
    uls = [("THAI7_GRAVITY", [7.0, -4.0, 125.0, 3.5, -2.5, 0.3])]
    res = _preliminary_footing_check(350.0, sls, uls, fdn)
    assert res["status"] == "PASS"
    assert res["soil_test_required"] is True
    assert res["capacity_approval"] is False
    assert res["bearing"]["max_utilization"] <= 1.0
    assert res["punching_shear"]["utilization"] <= 1.0

    # Extreme punching demand must fail honestly.
    uls_extreme = [("THAI7_EXTREME", [0.0, 0.0, 4000.0, 0.0, 0.0, 0.0])]
    res_punch_fail = _preliminary_footing_check(350.0, sls, uls_extreme, fdn)
    assert res_punch_fail["punching_shear"]["status"] == "FAIL"
    assert res_punch_fail["status"] == "FAIL"

    # Net tension / uplift exceeding footing self-weight must fail bearing kern check.
    sls_uplift = [("UPLIFT_EXTREME", [0.0, 0.0, -500.0, 0.0, 0.0, 0.0])]
    res_uplift_fail = _preliminary_footing_check(350.0, sls_uplift, uls, fdn)
    assert res_uplift_fail["status"] == "FAIL"


def test_level3_engineer_review_checklist_preserves_mandatory_site_obligations() -> None:
    expected = {
        "wps_and_ndt_weld_inspection",
        "material_mill_certificates_and_fracture_toughness",
        "geotechnical_soil_boring_and_settlement_verification",
        "shop_fabrication_tolerance_and_welder_torch_access",
        "cracked_nonlinear_seismic_and_whole_building_frame_review",
    }
    assert set(LEVEL3_ENGINEER_REVIEW_CHECKLIST) == expected


def test_receipt_load_binding_checks_worker_inputs_separately_from_report_diagnostics() -> None:
    from app.services.calculators.roof_level2_assembly_evidence import (
        RECEIPT_LOAD_BINDING_DECIMAL_SCHEMA,
        RECEIPT_LOAD_BINDING_SCHEMA,
        _matches_receipt_response,
        receipt_load_inputs_digest,
        receipt_load_section_digests,
        response_actions_digest,
    )
    from app.services.calculators.roof_multiport_reanalysis import digest, physical_source_digest

    raw = {"multiport_joint_stiffness": {"version": 1}, "load_combinations": {"G": {"SELF_WEIGHT": 1.0}}}
    previous = {
        "schema": "scaffold.roof_physical_multiport_replay/1",
        "source_sha256": digest(raw["multiport_joint_stiffness"]),
        "ports_by_node": {"N": ["END"]},
        "member_end_actions": {"END": {"G": [2.5]}},
        "contact_demands": {"B": {"G": [2.5]}},
        "joint_actions": {"N": {"G": {
            "elastic_body_port_actions_n_nmm_per_100": [2.5],
            "port_motion_mm_100rad": [0.25],
            "rigid_reference_motion_mm_100rad": [0.125],
        }}},
        "qualification_support_states": {"B": {"G": {"top_actions_kn_knm": [2.5]}}},
        "contact_checks": {"B": {"basis": {"plate_mm": [300., 300., 20.]}, "cases": {"G": {
            "flexible_plate_check": {
                "plate_elastic_vm_corner_bound_mpa": 1.0,
                "coarse_plate_elastic_vm_corner_bound_mpa": 1.2,
                "plate_weight_kn": 0.14,
                "bottom_plane_deviation_mm": 0.125,
            },
        }}}},
    }
    legacy = {"physical_actions_sha256": response_actions_digest(previous)}
    receipt = {**legacy, "physical_load_binding": {
        "schema": RECEIPT_LOAD_BINDING_SCHEMA,
        "physical_source_sha256": physical_source_digest(raw),
        "archived_actions_sha256": legacy["physical_actions_sha256"],
        "matrix_sha256": previous["source_sha256"],
        "load_inputs_sha256": receipt_load_inputs_digest(previous),
    }}
    decimal_receipt = {**legacy, "physical_load_binding": {
        **receipt["physical_load_binding"],
        "schema": RECEIPT_LOAD_BINDING_DECIMAL_SCHEMA,
        "load_section_sha256": receipt_load_section_digests(previous),
    }}
    replay = deepcopy(previous)
    joint = replay["joint_actions"]["N"]["G"]
    plate = replay["contact_checks"]["B"]["cases"]["G"]["flexible_plate_check"]
    joint["rigid_reference_motion_mm_100rad"][0] += 1e-15
    plate["bottom_plane_deviation_mm"] += 1e-15
    assert _matches_receipt_response(raw, previous, legacy)
    assert not _matches_receipt_response(raw, replay, legacy)
    assert _matches_receipt_response(raw, replay, receipt)
    assert _matches_receipt_response(raw, replay, decimal_receipt)
    assert not _matches_receipt_response(raw, previous, {**receipt, "physical_actions_sha256": "0" * 64})
    assert not _matches_receipt_response(raw, replay, {**receipt, "physical_load_binding": None})

    changed_source = deepcopy(raw)
    changed_source["load_combinations"]["G"]["SELF_WEIGHT"] += 0.001
    assert not _matches_receipt_response(changed_source, replay, receipt)
    assert not _matches_receipt_response(changed_source, replay, decimal_receipt)
    changed_matrix = {**raw, "multiport_joint_stiffness": {"version": 2}}
    assert not _matches_receipt_response(changed_matrix, replay, receipt)
    assert not _matches_receipt_response(changed_matrix, replay, decimal_receipt)
    for values in (joint["elastic_body_port_actions_n_nmm_per_100"], joint["port_motion_mm_100rad"],
                   replay["qualification_support_states"]["B"]["G"]["top_actions_kn_knm"]):
        previous_value = values[0]
        values[0] = previous_value + 0.0009
        assert not _matches_receipt_response(raw, replay, receipt)
        assert _matches_receipt_response(raw, replay, decimal_receipt)
        values[0] = previous_value + 0.0011
        assert not _matches_receipt_response(raw, replay, receipt)
        assert not _matches_receipt_response(raw, replay, decimal_receipt)
        values[0] = previous_value
    plate["plate_elastic_vm_corner_bound_mpa"] = 1.0011
    assert not _matches_receipt_response(raw, replay, receipt)
    assert not _matches_receipt_response(raw, replay, decimal_receipt)
    plate["plate_elastic_vm_corner_bound_mpa"] = 1.0
    replay["ports_by_node"]["N"] = ["WRONG"]
    assert not _matches_receipt_response(raw, replay, decimal_receipt)


def test_level2_verified_50of50_vetoes_tampered_stress_hash_and_tool_clearance() -> None:
    """Adversarial vetoes on the real verified 42-joint FEM asset (no synthetic bypass)."""
    from app.services.calculators.roof_level2_assembly_evidence import (
        _check_body_stress_and_slenderness,
        _check_link_fit_and_access,
        response_actions_digest,
    )
    from app.services.calculators.roof_level2_auto_pipeline import load_verified_2f_preset
    from app.services.generators.roof_drainage_model import roof_structure_preliminary_complete

    preset = load_verified_2f_preset()
    assert preset["schema"] == "scaffold.roof_level2_fem_preset/1"
    assert len(preset["fine_matrices"]["rows"]) == 42
    assert len(preset["body_stress_receipt"]["rows"]) == 42

    # 1. Incomplete or non-PENDING or capacity_approval=True reports must NEVER pass CAD gate.
    assert roof_structure_preliminary_complete(None) is False
    assert roof_structure_preliminary_complete({
        "multiport_reanalysis": {"shortfalls": {}},
        "capacity_approval": True,
        "whole_roof_approval": False,
    }) is False

    # 2. Tampering body stress receipt actions hash must raise ValueError.
    tampered_receipt = deepcopy(preset["body_stress_receipt"])
    tampered_receipt["physical_actions_sha256"] = "0" * 64
    dummy_raw = {
        "members": [{"rhs_shear_basis": {"yield_mpa": 355.0, "gamma_m0": 1.0}}],
        "calculated_local_interface_resistance": {
            "link_rating": {"solid_head_stock": {"fy_mpa": 265.0}}
        },
        "all_receiver_hubs": {"by_node": {}},
    }
    dummy_physical = {"source_sha256": "abc", "cases": {}}
    assert response_actions_digest(dummy_physical) != "0" * 64
    with pytest.raises(ValueError, match="ROOF_LEVEL2_ASSEMBLY_EVIDENCE"):
        _check_body_stress_and_slenderness(
            dummy_raw,
            {"bearing_nodes": {}},
            dummy_physical,
            {
                "receipt": tampered_receipt,
                "hollow_trial_limit_mpa": 355.0,
                "solid_head_trial_limit_mpa": 265.0,
            },
        )

    # 3. Oversized torch radius (12.0 mm > 11.27 mm radial bound) must FAIL all 4 bearing links.
    fit_policy = _sample_valid_evidence_input()["shaft_fit_policy"]
    fit_policy["tool_radius_mm"] = 12.0
    bearing_id = "b-test-1"
    link_raw = {
        "supports": [{
            "bearing_id": bearing_id,
            "bearing_link": {
                "diameter_mm": 90.0,
                "lower_weld_position_allowance_mm": 5.0,
                "strength_basis": {
                    "welds": {"upper": {"throat_mm": 9.0}, "lower": {"throat_mm": 9.0}},
                },
            },
        }],
    }
    link_report = {
        "bearing_links": {bearing_id: {"length_mm": 300.0}},
        "bearing_nodes": {bearing_id: {"node_id": "N0009"}},
        "solid_bearing_hubs": {
            "hubs": [{"node_id": "N0009", "recess_half_width_mm": 110.0, "recess_half_depth_mm": 110.0}],
        },
        "all_receiver_hubs": {
            "declared_lateral_link_fit": {
                "items": {bearing_id: {"plate_placement_allowance_mm": 5.0}},
            },
        },
    }
    res_oversized = _check_link_fit_and_access(link_raw, link_report, fit_policy)
    assert res_oversized["all_pass"] is False
    assert res_oversized["items"][bearing_id]["status"] == "FAIL"

    # 4. Loose 2.0 mm separation tolerance fails axial cut window; tight 1.5 mm passes with > 1.0 mm clearance.
    fit_policy["tool_radius_mm"] = 10.0
    res_loose = _check_link_fit_and_access(link_raw, link_report, fit_policy)
    assert res_loose["all_pass"] is False
    fit_policy["plate_separation_tolerance_mm"] = 1.5
    res_ok = _check_link_fit_and_access(link_raw, link_report, fit_policy)
    assert res_ok["all_pass"] is True
    assert res_ok["items"][bearing_id]["radial_clearance_margin_mm"] >= 1.0
