"""Physical cut-span load accounting, not qualification of a hub or its fixings."""
from copy import deepcopy
import math

import numpy as np
import pytest

from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input


DECLARATION = {
    "schema": "scaffold.roof_cut_end_load_transfer/1",
    "basis_ref": "Analytical transfer of declared cut-interval external loads to joint; not verified attachment",
}


def _integrate(axis, interval, row, origin):
    """Independent two-point Gauss integration of a linear force and its moment."""
    a, b = interval
    length = np.linalg.norm(axis[1] - axis[0])
    unit = np.eye(3)[("FX", "FY", "FZ").index(row["direction"])]
    result = np.zeros(6)
    for xi in (-1 / math.sqrt(3), 1 / math.sqrt(3)):
        x = (a+b)/2 + (b-a)/2*xi
        t = x/length
        p = (1-t)*axis[0] + t*axis[1]
        force = (b-a)/2*((1-t)*row["w1_kn_m"] + t*row["w2_kn_m"])*unit
        result += np.r_[force, np.cross(p-origin, force)]
    return result


def test_batch_b_cut_interval_loads_reach_the_actual_joint_not_the_member_body():
    from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial

    trial, _ = proposed_edge_trial(20.)
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"] = "scaffold.roof_vertical_bearing_link/2"
    data = _make_supported_batch_b_input(trial, contact_link_trial=True,
                                         weld_source=trial["weld_source"])
    composition = data.dxf_composition
    assert composition is not None and composition.roof is not None
    plane, = composition.roof.planes
    context = frame_context(composition)
    old = validate_roof_frame_analysis(plane, context)
    assert old is not None
    fresh = deepcopy(plane)
    props = fresh["properties"]
    props.pop("frame_analysis_report", None)
    frame = props["frame_analysis"]
    cuts = frame["section_fit"]["cuts"]
    member_id = next(mid for mid, cut in cuts.items() if min(cut.values()) > 0.)
    frame["load_cases"].append("CUT_SLOPE_TRIAL")
    frame["load_combinations"]["CUT_SLOPE_TRIAL"] = {"CUT_SLOPE_TRIAL": 1.}
    frame["load_combinations"]["CUT_MIX"] = {**frame["load_combinations"]["G"], "CUT_SLOPE_TRIAL": .4}
    for direction, w1, w2 in (("FX", -2.3, 1.7), ("FY", .9, -.6), ("FZ", -1.8, .5)):
        frame["member_loads"].append({"id": "CUT-SLOPE-"+direction, "member_id": member_id,
            "case": "CUT_SLOPE_TRIAL", "direction": direction, "w1_kn_m": w1, "w2_kn_m": w2})
    untransferred = validate_roof_frame_analysis(fresh, context)
    assert untransferred is not None
    frame["cut_end_load_transfer"] = deepcopy(DECLARATION)
    report = validate_roof_frame_analysis(fresh, context)
    assert report is not None
    assert report["section_fit_check"]["passes"]
    transfer = report["cut_end_load_transfer"]
    assert not transfer["capacity_approval"]
    assert transfer["load_count"] == len(frame["member_loads"])
    nodes = {n["id"]: n for n in report["nodes"]}
    node_by_point = {tuple(n["point_mm"]): n["id"] for n in nodes.values()}
    axes = {m["id"]: np.asarray(m["axis_mm"])/1000 for m in props["structure_layout"]["members"]}
    combos = frame["load_combinations"]
    body = {mid: {case: np.zeros(6) for case in combos} for mid in axes}
    joint = {nid: {case: np.zeros(6) for case in combos} for nid in nodes}
    points = {mid: [node_by_point[tuple(p)] for p in m["axis_mm"]]
              for m in props["structure_layout"]["members"] for mid in (m["id"],)}
    # Every original external line load is partitioned exactly once.
    for row in frame["member_loads"]:
        mid = row["member_id"]
        axis = axes[mid]
        length = np.linalg.norm(axis[1]-axis[0])
        a, b = cuts[mid]["start_mm"]/1000, length-cuts[mid]["end_mm"]/1000
        central = _integrate(axis, (a,b), row, np.zeros(3))
        start = _integrate(axis, (0.,a), row, axis[0])
        end = _integrate(axis, (b,length), row, axis[1])
        for case, factors in combos.items():
            factor = factors.get(row["case"], 0.)
            body[mid][case] += factor*central
            joint[points[mid][0]][case] += factor*start
            joint[points[mid][1]][case] += factor*end
    # Physical member mass is already cut-length only; do not move it again.
    weights = report["physical_member_self_weight"]
    assert weights == untransferred["physical_member_self_weight"]
    for mid, row in weights["members"].items():
        for case, factors in combos.items():
            f = np.array([0., 0., -row["weight_kn"]*factors.get(weights["case"],0.)])
            body[mid][case] += np.r_[f, np.cross(np.asarray(row["centroid_mm"])/1000,f)]
    delivered = {mid: {case: np.zeros(6) for case in combos} for mid in axes}
    fitted = report["fitted_joints"]
    assert len(fitted["nodes"]) == 42 and len(axes) == 77
    assert sum(len(n["ends"]) for n in fitted["nodes"].values()) == 154
    for nid, node in fitted["nodes"].items():
        p = np.asarray(node["point_mm"])/1000
        for case in combos:
            expected = joint[nid][case]
            np.testing.assert_allclose(transfer["nodes"][nid]["combinations"][case], expected, atol=1e-9)
            np.testing.assert_allclose(node["applied_cut_end_load_actions"][case], expected, atol=1e-9)
            result = expected.copy()
            for end in node["ends"]:
                w = np.asarray(end["actions"][case])
                f, m = w[:3], w[3:]
                pt = np.asarray(end["face_mm"])/1000
                result += np.r_[f, m+np.cross(pt-p,f)]
                delivered[end["member_id"]][case] += np.r_[f, m+np.cross(pt,f)]
            result += node["applied_joint_weight_actions"][case]
            result += nodes[nid]["reactions"][case]
            if "bearing" in node:
                result += node["bearing"]["actions"][case]
            np.testing.assert_allclose(result, 0., atol=1e-7)
    for mid, values in body.items():
        for case, expected in values.items():
            np.testing.assert_allclose(delivered[mid][case], expected, atol=1e-7, rtol=1e-9)
    assert any(np.linalg.norm(joint[n]["CUT_SLOPE_TRIAL"]) > .01 for n in nodes)
    assert any(np.linalg.norm(joint[n]["G"]) > .01 for n in nodes)
    for case, row in report["equilibrium"].items():
        for field in ("applied_force_kn", "applied_moment_knm"):
            np.testing.assert_allclose(row[field], untransferred["equilibrium"][case][field], atol=1e-9)
        for field in ("residual_force_kn", "residual_moment_knm"):
            np.testing.assert_allclose(row[field], 0., atol=1e-7)
    assert not fitted["preliminary_source_complete"]
    assert len(fitted["unrated_nodes"]) == 42
    assert len(fitted["unrated_bearings"]) == len(fitted["unverified_bearing_links"]) == 4
    assert not report["capacity_approval"]
    props["frame_analysis_report"] = report
    assert validate_roof_frame_analysis(fresh, context) == report
    assert validate_roof_frame_analysis(plane, context) == old
    stale = deepcopy(fresh)
    stale["properties"]["frame_analysis"]["cut_end_load_transfer"]["basis_ref"] += " revised"
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(stale, context)
    bad = deepcopy(fresh)
    bad["properties"].pop("frame_analysis_report")
    bad["properties"]["frame_analysis"]["cut_end_load_transfer"]["schema"] = "unknown"
    with pytest.raises(ValueError, match="cut_end_load_transfer"):
        validate_roof_frame_analysis(bad, context)
    # The CAD consumer must retain all existing incomplete-source warnings.
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary, _generate_zip, declared_placement_hash, verify_dxf_zip_quality,
    )
    plane["properties"] = deepcopy(props)
    model_hash = declared_placement_hash(composition)
    for device in composition.devices:
        device.source_ref["source_model_hash"] = model_hash
    quality = verify_dxf_zip_quality(_generate_zip(data))
    assert quality["local_verdict"] == "FAIL"
    summary = _auxiliary_failure_summary(quality)
    assert set(summary) == {"ELEV-SOUTH", "ELEV-NORTH", "ELEV-WEST", "ELEV-EAST", "ROOF-PLAN"}
    assert "ROOF_STRUCTURE_NEEDS_DATA" in summary["ROOF-PLAN"]["missing_sources"]
    assert all("ELEVATION_ROOF_SOURCE_GAP" in summary[n]["missing_sources"]
               for n in set(summary)-{"ROOF-PLAN"})


def test_draft_cut_end_transfer_is_frozen_and_replayed():
    from app.services.calculators.roof_framing_draft import (
        calculate_draft_gravity_reactions, propose_roof_framing, read_roof_framing_basis,
    )
    from tests.helpers.roof_member_search import member_search_declaration
    from tests.unit.test_phase28i_roof_framing_draft import source

    snapshot, _ = source()
    profile = member_search_declaration()["candidate_profiles"][-1]
    before = deepcopy(snapshot)
    plane, = propose_roof_framing(snapshot, profile)["ancillary_geometry"]["roof_planes"]
    gravity = profile["gravity_analysis"]
    gravity["section_fit_by_roof"] = {"R1": {"schema": "scaffold.roof_member_section_fit/2",
        "basis_ref": "Analytical cut-body calibration",
        "cuts": {m["id"]: {"start_mm": 450., "end_mm": 450.}
                 for m in plane["properties"]["structure_layout"]["members"]}}}
    gravity["physical_member_self_weight_by_roof"] = {"R1": {
        "schema": "scaffold.roof_physical_member_self_weight/1", "case": "SELF_WEIGHT"}}
    old = propose_roof_framing(snapshot, profile)
    old_basis = read_roof_framing_basis(old)
    old_report = calculate_draft_gravity_reactions(old, old_basis)["R1"]
    assert old_report["section_fit_check"]["passes"]
    gravity["cut_end_load_transfer"] = deepcopy(DECLARATION)
    frozen = propose_roof_framing(snapshot, profile)
    basis = read_roof_framing_basis(frozen)
    assert basis["declaration"] == profile and snapshot == before
    report = calculate_draft_gravity_reactions(frozen, basis)["R1"]
    assert report["cut_end_load_transfer"]["load_count"] > 0
    for field in ("applied_force_kn", "applied_moment_knm"):
        np.testing.assert_allclose(report["equilibrium"]["G"][field], old_report["equilibrium"]["G"][field],
                                   atol=1e-9)
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert calculate_draft_gravity_reactions(old, old_basis)["R1"] == old_report
    bad = deepcopy(profile)
    del bad["gravity_analysis"]["physical_member_self_weight_by_roof"]
    with pytest.raises(ValueError, match="cut_end_load_transfer"):
        propose_roof_framing(snapshot, bad)
    overlapping = deepcopy(profile)
    for row in overlapping["gravity_analysis"]["section_fit_by_roof"]["R1"]["cuts"].values():
        row.update(start_mm=200., end_mm=200.)
    bad_frozen = propose_roof_framing(snapshot, overlapping)
    with pytest.raises(ValueError, match="cut_end_load_transfer.*nonoverlapping fitted bodies"):
        calculate_draft_gravity_reactions(bad_frozen, read_roof_framing_basis(bad_frozen))
    import json
    assert read_roof_framing_basis(json.loads(json.dumps(frozen, sort_keys=True))) == basis
