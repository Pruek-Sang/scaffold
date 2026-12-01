"""Physical lower-bearing attachment regression on the retained original geometry."""
import pytest

from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input

def test_batch_b_lower_bearing_weld_mass_reaches_actual_contact_without_loading_shaft():
    """Route the retained physical lower fillets to the plate, not the roof axis."""
    from copy import deepcopy

    import numpy as np

    from app.services.calculators.roof_fitted_joints import frame_context
    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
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
    legacy = validate_roof_frame_analysis(plane, context)
    assert legacy is not None
    fresh = deepcopy(plane)
    props = fresh["properties"]
    props.pop("frame_analysis_report", None)
    frame = props["frame_analysis"]
    source = frame["joint_self_weight"]
    source["schema"] = "scaffold.roof_joint_self_weight/2"
    by_node = {row["node_id"]: bid for bid, row in legacy["bearing_nodes"].items()}
    deposits = {}
    for joint in source["joints"]:
        for component in joint["components"]:
            if component["id"].endswith(":proposed-stem-fillet-lower"):
                bid = by_node[joint["node_id"]]
                component["load_application"] = {"kind": "bearing_contact", "bearing_id": bid}
                deposits[bid] = deepcopy(component)
            else:
                component["load_application"] = {"kind": "joint_axis"}
    assert len(deposits) == 4
    without = deepcopy(fresh)
    for joint in without["properties"]["frame_analysis"]["joint_self_weight"]["joints"]:
        joint["components"] = [c for c in joint["components"]
                               if c["load_application"]["kind"] != "bearing_contact"]
    before = validate_roof_frame_analysis(without, context)
    actual = validate_roof_frame_analysis(fresh, context)
    assert before is not None and actual is not None
    assert actual["joint_self_weight"]["total_weight_kn"] == pytest.approx(
        legacy["joint_self_weight"]["total_weight_kn"])
    for bid, component in deposits.items():
        link = actual["bearing_links"][bid]
        assert all(link["restraints_at_contact"].values())
        weight = component["volume_mm3"] * component["density_kn_m3"] * 1e-9
        contact = actual["bearing_contact_demands"][bid]
        old_contact = before["bearing_contact_demands"][bid]
        for case, factors in frame["load_combinations"].items():
            force = np.array([0., 0., -weight * factors.get(source["case"], 0.)])
            moment = np.cross((np.array(component["centroid_mm"]) -
                               np.array(contact["contact_mm"])) / 1000., force)
            np.testing.assert_allclose(link["axis_actions"][case],
                                       before["bearing_links"][bid]["axis_actions"][case], atol=1e-8)
            np.testing.assert_allclose(link["shaft_contact_actions"][case],
                                       before["bearing_links"][bid]["shaft_contact_actions"][case], atol=1e-8)
            row, old = contact["combinations"][case], old_contact["combinations"][case]
            np.testing.assert_allclose(np.array(row["force_kn"]) - old["force_kn"], force, atol=1e-8)
            np.testing.assert_allclose(np.array(row["moment_knm"]) - old["moment_knm"], moment, atol=1e-8)
        assert contact["embedded_contact_application_sha256"] != old_contact["embedded_contact_application_sha256"]
    for case in actual["equilibrium"]:
        for key in ("applied_force_kn", "applied_moment_knm"):
            np.testing.assert_allclose(actual["equilibrium"][case][key], legacy["equilibrium"][case][key], atol=1e-8)
    joints = actual["fitted_joints"]
    assert len(joints["unrated_nodes"]) == 42
    assert len(joints["unrated_bearings"]) == len(joints["unverified_bearing_links"]) == 4
    assert not joints["preliminary_source_complete"]
    assert validate_roof_frame_analysis(plane, context) == legacy
    props["frame_analysis_report"] = actual
    assert validate_roof_frame_analysis(fresh, context) == actual
    bad = deepcopy(fresh)
    bad["properties"].pop("frame_analysis_report")
    components = [c for j in bad["properties"]["frame_analysis"]["joint_self_weight"]["joints"]
                  for c in j["components"] if c["load_application"]["kind"] == "bearing_contact"]
    components[0]["load_application"]["bearing_id"] = components[1]["load_application"]["bearing_id"]
    with pytest.raises(ValueError, match="joint_self_weight.*actual bearing"):
        validate_roof_frame_analysis(bad, context)

    from app.services.calculators.roof_framing_search import _assembly_screen
    from tests.helpers.roof_member_search import member_search_declaration

    declaration = member_search_declaration()
    declaration["strength_combinations"] = ["STR_GRAVITY", "UP"]
    declaration["serviceability_combinations"] = ["G", "UP"]
    outcome = _assembly_screen({fresh["id"]: actual}, declaration)
    assert outcome["status"] == "rejected"
    assert "assembly_rating_source_missing" in outcome["reasons"]
    assert "assembly_physical_weight_missing" not in outcome["reasons"]
    assert outcome["weight_breakdown_kn"]["joint_components"] == pytest.approx(
        legacy["joint_self_weight"]["total_weight_kn"])
    assert outcome["self_weight_kn"] == pytest.approx(sum(outcome["weight_breakdown_kn"].values()))

    # Replay the same explicit inventory via the actual new-run framing
    # producer, then verify that saved CAD keeps the incomplete-source gap.
    trial["receiving_plate_weight_source"] = deepcopy(source)
    delivered = _make_supported_batch_b_input(trial, contact_link_trial=True,
                                              weld_source=trial["weld_source"])
    assert delivered.dxf_composition is not None and delivered.dxf_composition.roof is not None
    delivered_plane, = delivered.dxf_composition.roof.planes
    delivered_context = frame_context(delivered.dxf_composition)
    delivered_report = validate_roof_frame_analysis(delivered_plane, delivered_context)
    assert delivered_report is not None
    # New-run framing regenerates its provenance/layout digest from the
    # changed profile. Equal physical results must not imply equal source IDs.
    assert delivered_plane["properties"]["frame_analysis"]["joint_self_weight"] == source
    assert delivered_report["source_sha256"] != actual["source_sha256"]
    for key in ("nodes", "members", "equilibrium", "joint_self_weight"):
        assert delivered_report[key] == actual[key]
    for bid in deposits:
        for key in ("axis_actions", "shaft_contact_actions", "end_flexibility_checks"):
            assert delivered_report["bearing_links"][bid][key] == actual["bearing_links"][bid][key]
        assert delivered_report["bearing_contact_demands"][bid]["combinations"] == actual["bearing_contact_demands"][bid]["combinations"]
    assert not delivered_report["fitted_joints"]["preliminary_source_complete"]
    stale = deepcopy(delivered_plane)
    stale["properties"]["frame_analysis_report"] = actual
    with pytest.raises(ValueError, match="saved analysis differs"):
        validate_roof_frame_analysis(stale, delivered_context)
    delivered_plane["properties"]["frame_analysis_report"] = delivered_report
    assert validate_roof_frame_analysis(delivered_plane, delivered_context) == delivered_report
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary, _generate_zip, verify_dxf_zip_quality,
    )
    result = verify_dxf_zip_quality(_generate_zip(delivered))
    assert result["local_verdict"] == "FAIL"
    assert "ROOF-PLAN" in _auxiliary_failure_summary(result)
    # The corrected source does not turn missing assembly ratings into PASS.
    assert not actual["capacity_approval"]
