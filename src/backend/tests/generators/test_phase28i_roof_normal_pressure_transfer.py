"""Signed surface-pressure transfer on the retained Batch B roof, not a wind design."""
from copy import deepcopy
import math

import numpy as np
import pytest

from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input


def _pressure_source(plane):
    props = plane["properties"]
    stations = {}
    for row in props["structure_layout"]["members"]:
        if row["role"] not in ("eave_beam", "purlin"):
            continue
        cut = props["frame_analysis"]["section_fit"]["cuts"][row["id"]]
        span = math.dist(*row["axis_mm"])
        body = span - cut["start_mm"] - cut["end_mm"]
        stations[row["id"]] = [cut["start_mm"] + body / 3, cut["start_mm"] + 2 * body / 3]
    return {
        "schema": "scaffold.roof_normal_pressure_transfer/1",
        "roof_geometry_sha256": props["solved_geometry"]["geometry_sha256"],
        "transfer_basis_ref": "Analytical discrete attachment wrench calibration only, not qualified cladding",
        "stations_mm_by_member": stations,
        "cases": {
            "NORMAL_TRIAL": {
                "basis_ref": "Unit suction/half pressure calibration, not site design wind",
                "outward_kn_m2_by_face": {"F1": 1., "F2": -.5},
            }
        },
    }


def test_batch_b_surface_pressure_preserves_all_six_components():
    data = _make_supported_batch_b_input()
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    legacy = validate_roof_frame_analysis(plane, context)
    assert legacy is not None
    candidate = deepcopy(plane)
    props = candidate["properties"]
    props.pop("frame_analysis_report", None)
    frame = props["frame_analysis"]
    source = _pressure_source(candidate)
    assert len(source["stations_mm_by_member"]) == 35
    frame["roof_normal_pressure_transfer"] = source
    frame["load_cases"].append("NORMAL_TRIAL")
    frame["load_combinations"]["NORMAL_TRIAL"] = {"NORMAL_TRIAL": 1.}
    frame["load_combinations"]["G_PLUS_NORMAL"] = {**frame["load_combinations"]["G"], "NORMAL_TRIAL": .4}
    report = validate_roof_frame_analysis(candidate, context)
    assert report is not None
    # Independent rectangular gable integration from original geometry.
    area = 8.65 * 3.075 / math.cos(math.radians(30))
    z = 6 + 3.075 * math.tan(math.radians(30)) / 2
    forces = [area * np.array([0., -.5, math.sqrt(3)/2]),
              -.5 * area * np.array([0., .5, math.sqrt(3)/2])]
    centroids = [np.array([4.25, 1.4625, z]), np.array([4.25, 4.5375, z])]
    force = sum(forces)
    moment = sum(np.cross(p, f) for p, f in zip(centroids, forces, strict=True))
    eq = report["equilibrium"]["NORMAL_TRIAL"]
    np.testing.assert_allclose(eq["applied_force_kn"], force, atol=1e-9)
    np.testing.assert_allclose(eq["applied_moment_knm"], moment, atol=1e-9)
    np.testing.assert_allclose(eq["residual_force_kn"], 0., atol=1e-7)
    np.testing.assert_allclose(eq["residual_moment_knm"], 0., atol=1e-7)
    transfer = report["roof_normal_pressure_transfer"]
    assert transfer["attachment_count"] == 70
    assert not transfer["capacity_approval"]
    # Free-body balance for every member, not only the whole roof. The
    # engine's reported signed member-on-joint actions must transmit the
    # same wrench as the discrete loads at the actual member stations.
    member_applied = {row["member_id"]: np.zeros(6) for row in frame["members"]}
    for attachment in transfer["attachments"]:
        action = attachment["cases"]["NORMAL_TRIAL"]
        f = np.asarray(action["force_kn"])
        m = np.asarray(action["moment_knm"])
        p = np.asarray(attachment["axis_point_mm"])/1000.
        member_applied[attachment["member_id"]] += np.r_[f, m + np.cross(p, f)]
    member_delivered = {mid: np.zeros(6) for mid in member_applied}
    node_points = {node["id"]: np.asarray(node["point_mm"])/1000. for node in report["nodes"]}
    for nid, actions in report["member_on_joint_global_actions"].items():
        for action in actions:
            w = np.asarray(action["combinations"]["NORMAL_TRIAL"])
            member_delivered[action["member_id"]] += np.r_[w[:3], w[3:] + np.cross(node_points[nid], w[:3])]
    assert len(member_applied) == 77
    for mid, expected in member_applied.items():
        np.testing.assert_allclose(member_delivered[mid], expected, atol=1e-7, rtol=1e-9)
    for field, values in (("applied_force_kn", force), ("applied_moment_knm", moment)):
        np.testing.assert_allclose(report["equilibrium"]["G_PLUS_NORMAL"][field],
                                   np.asarray(legacy["equilibrium"]["G"][field]) + .4 * values, atol=1e-9)
    assert any(max(abs(x) for x in row["combinations"]["NORMAL_TRIAL"]["torque_x_knm"]) > .01
               for row in report["members"])
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert not report["capacity_approval"]
    props["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(candidate, context) == report
    assert validate_roof_frame_analysis(plane, context) == legacy
    # Same calibrated physical pressures, computed through shared Civil
    # from explicitly declared coefficients on the two opposite surfaces.
    coefficient_candidate = deepcopy(candidate)
    coefficient_props = coefficient_candidate["properties"]
    coefficient_props.pop("frame_analysis_report")
    declaration = coefficient_props["frame_analysis"]["roof_normal_pressure_transfer"]
    declaration["schema"] = "scaffold.roof_normal_pressure_transfer/2"
    case = declaration["cases"]["NORMAL_TRIAL"]
    case.pop("outward_kn_m2_by_face")
    case["pressure_coefficients_by_face"] = {
        "F1": {"q_external_kn_m2": 1., "c_external": -.75,
               "q_opposite_kn_m2": .5, "c_opposite": .5},
        "F2": {"q_external_kn_m2": 1., "c_external": .75,
               "q_opposite_kn_m2": .5, "c_opposite": .5},
    }
    recomputed = validate_roof_frame_analysis(coefficient_candidate, context)
    assert recomputed["source_sha256"] != report["source_sha256"]
    assert recomputed["roof_normal_pressure_transfer"]["computed_outward_kn_m2_by_case"] == {
        "NORMAL_TRIAL": {"F1": 1., "F2": -.5}}
    for key in ("equilibrium", "nodes", "members", "member_on_joint_global_actions"):
        assert recomputed[key] == report[key]
    assert not recomputed["fitted_joints"]["preliminary_source_complete"]
    coefficient_props["frame_analysis_report"] = recomputed
    assert validate_roof_frame_analysis(coefficient_candidate, context) == recomputed
    invalid = deepcopy(coefficient_candidate)
    invalid["properties"].pop("frame_analysis_report")
    invalid["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["cases"]["NORMAL_TRIAL"][
        "pressure_coefficients_by_face"]["F1"]["q_external_kn_m2"] = -1.
    with pytest.raises(ValueError, match="velocity pressures must be nonnegative"):
        validate_roof_frame_analysis(invalid, context)
    bad = deepcopy(candidate)
    bad["properties"].pop("frame_analysis_report")
    del bad["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["stations_mm_by_member"][
        next(iter(source["stations_mm_by_member"]))]
    with pytest.raises(ValueError, match="roof_normal_pressure_transfer.*attachment inventory"):
        validate_roof_frame_analysis(bad, context)
    bad = deepcopy(candidate)
    bad["properties"].pop("frame_analysis_report")
    stations = bad["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["stations_mm_by_member"]
    next(iter(stations.values()))[0] = 0.
    with pytest.raises(ValueError, match="roof_normal_pressure_transfer.*physical body"):
        validate_roof_frame_analysis(bad, context)
    stale = deepcopy(candidate)
    stale["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["cases"]["NORMAL_TRIAL"][
        "outward_kn_m2_by_face"]["F1"] *= 2
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(stale, context)
    # Real exported CAD must reread the new demand source yet retain its
    # structural needs-data status. This is not a positive Batch B gate.
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary, _generate_zip, declared_placement_hash, verify_dxf_zip_quality,
    )
    plane["properties"] = deepcopy(props)
    model_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    result = verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"] == "FAIL"
    summary = _auxiliary_failure_summary(result)
    assert set(summary) == {"ELEV-SOUTH", "ELEV-NORTH", "ELEV-WEST", "ELEV-EAST", "ROOF-PLAN"}, summary
    assert "ROOF_STRUCTURE_NEEDS_DATA" in summary["ROOF-PLAN"]["missing_sources"], summary
    for name in set(summary) - {"ROOF-PLAN"}:
        assert "ELEVATION_ROOF_SOURCE_GAP" in summary[name]["missing_sources"], summary


@pytest.mark.parametrize("swap", [False, True])
def test_new_run_rebuilds_signed_normal_pressure_source(swap):
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions, propose_roof_framing, read_roof_framing_basis,
    )
    from tests.helpers.roof_member_search import member_search_declaration
    from tests.unit.test_phase28i_roof_framing_draft import source as make_roof

    snapshot, _ = make_roof(swap=swap)
    original = deepcopy(snapshot)
    profile = member_search_declaration()["candidate_profiles"][-1]
    gravity = profile["gravity_analysis"]
    baseline = propose_roof_framing(snapshot, profile)
    plane, = baseline["ancillary_geometry"]["roof_planes"]
    gravity["section_fit_by_roof"] = {"R1": {
        "schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical fitted body station calibration",
        "cuts": {row["id"]: {"start_mm": 0., "end_mm": 0.}
                 for row in plane["properties"]["structure_layout"]["members"]},
    }}
    baseline = propose_roof_framing(snapshot, profile)
    old_basis = read_roof_framing_basis(baseline)
    old_report = calculate_draft_gravity_reactions(baseline, old_basis)["R1"]
    plane, = baseline["ancillary_geometry"]["roof_planes"]
    declaration = _pressure_source(plane)
    gravity["normal_pressure_transfer_by_roof"] = {"R1": declaration}
    gravity["combinations"]["NORMAL_TRIAL"] = {"NORMAL_TRIAL": 1.}
    frozen = propose_roof_framing(snapshot, profile)
    basis = read_roof_framing_basis(frozen)
    assert snapshot == original
    assert basis["declaration"] == profile
    report = calculate_draft_gravity_reactions(frozen, basis)["R1"]
    # Each face is 6 x 2 m in plan, 30 degrees. Unequal signs create
    # a nonzero resultant along the across-ridge axis and normal uplift.
    solved = plane["properties"]["solved_geometry"]
    expected = np.zeros(6)
    for face in solved["faces"]:
        normal = np.asarray(face["normal"])
        force = declaration["cases"]["NORMAL_TRIAL"]["outward_kn_m2_by_face"][face["id"]] * (
            12. / math.cos(math.radians(30))) * normal
        centre = np.mean(face["vertices_mm"], axis=0)/1000.
        expected += np.r_[force, np.cross(centre, force)]
    equilibrium = report["equilibrium"]["NORMAL_TRIAL"]
    np.testing.assert_allclose(np.r_[equilibrium["applied_force_kn"], equilibrium["applied_moment_knm"]],
                               expected, atol=1e-9)
    assert abs(expected[0 if swap else 1]) > 1.
    assert abs(expected[1 if swap else 0]) < 1e-9
    assert not report["fitted_joints"]["preliminary_source_complete"]
    # Old saved sources continue to use exactly the old path.
    assert calculate_draft_gravity_reactions(baseline, read_roof_framing_basis(baseline))["R1"] == old_report
    assert "roof_normal_pressure_transfer" not in old_report
    import json

    assert read_roof_framing_basis(json.loads(json.dumps(frozen, sort_keys=True))) == basis
    bad = deepcopy(frozen)
    framed, = bad["ancillary_geometry"]["roof_planes"]
    framed["properties"]["frame_analysis"]["roof_normal_pressure_transfer"]["cases"]["NORMAL_TRIAL"][
        "outward_kn_m2_by_face"]["F1"] *= 2.
    with pytest.raises(ValueError, match="frozen framing differs"):
        read_roof_framing_basis(bad)
    wrong = deepcopy(profile)
    wrong["gravity_analysis"]["normal_pressure_transfer_by_roof"]["WRONG"] = wrong["gravity_analysis"][
        "normal_pressure_transfer_by_roof"].pop("R1")
    with pytest.raises(ValueError, match="pressure declarations must match every actual roof"):
        propose_roof_framing(snapshot, wrong)
    wrong = deepcopy(profile)
    wrong["gravity_analysis"]["normal_pressure_transfer_by_roof"]["R1"]["cases"]["GHOST"] = (
        wrong["gravity_analysis"]["normal_pressure_transfer_by_roof"]["R1"]["cases"].pop("NORMAL_TRIAL"))
    with pytest.raises(ValueError, match="combinations must reference declared gravity cases"):
        propose_roof_framing(snapshot, wrong)
