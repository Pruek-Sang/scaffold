"""Real Batch B finite-link demand replay into the shared Civil calculator."""
from copy import deepcopy
import math

import pytest

from app.services.calculators.civil import (
    annular_fillet_weld_check, circular_section_elastic_check,
    ec2_headed_anchor_splitting_area,
)
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input
from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial


def test_batch_b_shared_civil_resistance_replays_four_links():
    trial,_=proposed_edge_trial(20.)
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"]="scaffold.roof_vertical_bearing_link/2"
    before=_make_supported_batch_b_input(trial,contact_link_trial=True,weld_source=trial["weld_source"])
    plane,=before.dxf_composition.roof.planes
    context=frame_context(before.dxf_composition)
    old=validate_roof_frame_analysis(plane,context)
    weld={"throat_mm":9.,"weaker_part_fu_mpa":470.,"beta_w":.9,"gamma_m2":1.25}
    strength={"schema":"scaffold.civil.circular_link_resistance_basis/1",
        "basis_ref":"Ovako S355J2 EN10025-2:2019 +AR D50 nominal comparison; proposed welds, not approved",
        "fy_mpa":335.,"gamma_m0":1.,"welds":{"upper":deepcopy(weld),"lower":deepcopy(weld)}}
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link["schema"]="scaffold.roof_vertical_bearing_link/3"
        link["strength_basis"]=deepcopy(strength)
    data=_make_supported_batch_b_input(trial,contact_link_trial=True,weld_source=trial["weld_source"])
    actual_plane,=data.dxf_composition.roof.planes
    actual_context=frame_context(data.dxf_composition)
    report=validate_roof_frame_analysis(actual_plane,actual_context)
    assert len(report["bearing_links"])==4
    assert len(report["fitted_joints"]["nodes"])==42
    all_bounds=[]
    for bid,link in report["bearing_links"].items():
        check=link["section_resistance_check"]
        assert check["basis"]==strength
        assert check["capacity_approval"] is False
        assert check["preliminary_source_complete"] is False
        assert len(check["combinations"])==len(report["equilibrium"])
        for case,row in check["combinations"].items():
            top=link["axis_actions"][case]
            # This original /1 component weight source places lower
            # deposits at the joint axis. No direct contact load here.
            bottom=[-v for v in link["contact_node"]["reactions"][case]]
            assert row["upper"]["action_kn_knm"]==pytest.approx(top,abs=1e-8)
            assert row["lower"]["action_kn_knm"]==pytest.approx(bottom,abs=1e-8)
            for key,w in (("upper",top),("lower",bottom)):
                expected=circular_section_elastic_check(50.,335.,1.,.3,w)
                assert row[key]["section"]["utilization_upper_bound"]==pytest.approx(expected["utilization_upper_bound"])
                expected_weld=annular_fillet_weld_check(50.,9.,470.,.9,1.25,w)
                assert row[key]["weld"]["required_throat_mm"]==pytest.approx(expected_weld["required_throat_mm"])
            all_bounds.append(row["shaft_utilization_upper_bound"])
        assert "end_flexibility_checks" in link
        for case,result in link["end_flexibility_checks"].items():
            assert result["actual_relative_motion"]==pytest.approx(result["analytical_relative_motion"],abs=1e-10)
        anchor=report["bearing_contact_demands"][bid]["anchor_contact_calculation"]
        for row in anchor["cases"].values():
            assert row["required_splitting_rebar_area_mm2"]==pytest.approx(
                ec2_headed_anchor_splitting_area(sum(row["anchor_tensions_kn"]),400.,1.15))
            assert not row["splitting_verified"]
    assert all(math.isfinite(v) and v>=0. for v in all_bounds)
    # New material assumptions cannot change the mechanical response.
    assert report["equilibrium"]==old["equilibrium"]
    assert report["nodes"]==old["nodes"]
    assert report["members"]==old["members"]
    assert len(report["fitted_joints"]["unrated_nodes"])==42
    assert len(report["fitted_joints"]["unrated_bearings"])==4
    assert len(report["fitted_joints"]["unverified_bearing_links"])==4
    assert not report["fitted_joints"]["preliminary_source_complete"]
    assert validate_roof_frame_analysis(plane,context)==old
    props=actual_plane["properties"]
    props["frame_analysis_report"]=report
    assert validate_roof_frame_analysis(actual_plane,actual_context)==report
    stale=deepcopy(actual_plane)
    changed=stale["properties"]["frame_analysis"]["supports"][0]["bearing_link"]["strength_basis"]
    changed["fy_mpa"]=1.
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(stale,actual_context)
    stale["properties"].pop("frame_analysis_report")
    weak=validate_roof_frame_analysis(stale,actual_context)
    assert weak["source_sha256"]!=report["source_sha256"]
    assert weak["equilibrium"]==report["equilibrium"]
    assert not weak["fitted_joints"]["preliminary_source_complete"]
    weak_id=stale["properties"]["frame_analysis"]["supports"][0]["bearing_id"]
    assert any(not row["within_component_bounds"] for row in weak["bearing_links"][weak_id][
        "section_resistance_check"]["combinations"].values())
    assert weak_id in weak["fitted_joints"]["bearing_links_outside_component_bounds"]
    # Reuse the exact physical weight routing from the preceding correction.
    # The lower fillet weight reaches the plate, not the bare shaft wrench.
    direct=deepcopy(actual_plane)
    direct_props=direct["properties"]
    direct_props.pop("frame_analysis_report")
    weight=direct_props["frame_analysis"]["joint_self_weight"]
    weight["schema"]="scaffold.roof_joint_self_weight/2"
    by_node={row["node_id"]: bid for bid,row in report["bearing_nodes"].items()}
    for joint in weight["joints"]:
        for component in joint["components"]:
            component["load_application"]=(
                {"kind":"bearing_contact","bearing_id":by_node[joint["node_id"]]}
                if component["id"].endswith(":proposed-stem-fillet-lower")
                else {"kind":"joint_axis"})
    routed=validate_roof_frame_analysis(direct,actual_context)
    for bid,link in routed["bearing_links"].items():
        for case,row in link["section_resistance_check"]["combinations"].items():
            assert row["lower"]["action_kn_knm"]==link["shaft_contact_actions"][case]
            expected=circular_section_elastic_check(50.,335.,1.,.3,link["shaft_contact_actions"][case])
            assert row["lower"]["section"]==expected
    assert not routed["fitted_joints"]["preliminary_source_complete"]
    print("LINK_COMPONENT_BOUNDS",{
        bid:{"max_shaft":max(row["shaft_utilization_upper_bound"] for row in link["section_resistance_check"]["combinations"].values()),
             "max_weld":max(row["weld_utilization_upper_bound"] for row in link["section_resistance_check"]["combinations"].values()),
             "cases":len(link["section_resistance_check"]["combinations"])}
        for bid,link in routed["bearing_links"].items()})
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary,_generate_zip,verify_dxf_zip_quality,
    )
    result=verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"]=="FAIL"
    summary=_auxiliary_failure_summary(result)
    assert "ROOF_STRUCTURE_NEEDS_DATA" in summary["ROOF-PLAN"]["missing_sources"]
