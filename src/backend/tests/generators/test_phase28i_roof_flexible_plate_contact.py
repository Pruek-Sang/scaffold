"""Physical plate candidate replay on the original 77-member Batch B geometry."""
from copy import deepcopy
import json
from uuid import NAMESPACE_URL, uuid5

import numpy as np
import pytest

from app.services.calculators.civil import ec2_headed_anchor_splitting_area
from app.services.calculators.roof_fitted_joints import frame_context
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_draft import SCHEMA as DRAFT_SCHEMA
from app.services.calculators.roof_framing_search import _assembly_screen
from tests.generators.test_batch_b_source_dims import _make_supported_batch_b_input
from tests.helpers.roof_embedded_anchor_fit import proposed_edge_trial
from tests.helpers.roof_member_search import member_search_declaration
from tests.unit.test_phase28i_roof_embedded_plate_fem import plate_basis


def _candidate(thickness):
    trial,_=proposed_edge_trial(thickness)
    weld={"throat_mm":9., "weaker_part_fu_mpa":470., "beta_w":.9, "gamma_m2":1.25}
    strength={"schema":"scaffold.civil.circular_link_resistance_basis/1",
              "basis_ref":"Nominal D50 S355J2 shaft, conditional annular weld comparison only",
              "fy_mpa":335., "gamma_m0":1., "welds":{"upper":deepcopy(weld),"lower":deepcopy(weld)}}
    for link in trial["bearing_link_trial"]["links_by_column"].values():
        link.update(schema="scaffold.roof_vertical_bearing_link/3",strength_basis=deepcopy(strength))
    b=plate_basis()
    b.update(basis_ref="Nominal steel fy345 and comparison E/L springs (L101 mm); not validated product stiffness",
             mesh_levels=[[8,2],[12,3]])
    by_node={}
    for cid,seat in trial["seats_by_column"].items():
        seat["anchor_calculation"].update(schema="scaffold.roof_embedded_anchor_calculation/3",
                                          flexible_plate=deepcopy(b))
        by_node[seat["plate_id"].split(":")[0]]=str(uuid5(
            NAMESPACE_URL,f"{DRAFT_SCHEMA}:{trial['roof_plane_id']}:bearing:{cid}"))
    weight=trial["receiving_plate_weight_source"]
    weight["schema"]="scaffold.roof_joint_self_weight/2"
    for joint in weight["joints"]:
        for component in joint["components"]:
            component["load_application"]=(
                {"kind":"bearing_contact","bearing_id":by_node[joint["node_id"]]}
                if component["id"].endswith(":proposed-stem-fillet-lower")
                else {"kind":"joint_axis"})
    data=_make_supported_batch_b_input(trial,contact_link_trial=True,weld_source=trial["weld_source"])
    plane,=data.dxf_composition.roof.planes
    ctx=frame_context(data.dxf_composition)
    return data,plane,ctx


def test_batch_b_flexible_plate_candidates_recompute_all_four_actual_heads(monkeypatch):
    declaration=member_search_declaration()
    declaration["strength_combinations"]=["STR_GRAVITY","UP"]
    declaration["serviceability_combinations"]=["G","UP"]
    source_hashes=set()
    previous_plate_weight=0.
    bounds=[]
    profiles=[]
    snapshot=None
    from app.services.calculators import roof_framing_draft as draft
    from app.services.calculators.roof_framing_search import search_roof_framing

    propose=draft.propose_roof_framing
    for thickness in (18.,20.,22.):
        captured=[]
        def record(source,profile):
            if not captured:
                captured.append((deepcopy(source),deepcopy(profile)))
            return propose(source,profile)

        # Capture the exact existing fixture's source and declaration, but
        # still execute the real producer and all numerical calculations.
        with monkeypatch.context() as m:
            m.setattr(draft,"propose_roof_framing",record)
            data,plane,ctx=_candidate(thickness)
        source,profile=captured[0]
        if snapshot is None:
            snapshot=source
        else:
            assert source==snapshot
        profile["profile_id"]=f"BATCH-B-PLATE-{int(thickness)}"
        profiles.append(profile)
        report=validate_roof_frame_analysis(plane,ctx)
        source_hashes.add(report["source_sha256"])
        assert len(report["members"])==77
        assert len(report["fitted_joints"]["nodes"])==42
        assert len(report["bearing_links"])==4
        factors=plane["properties"]["frame_analysis"]["load_combinations"]
        rows=[]
        plate_weights=[]
        for bid,contact in report["bearing_contact_demands"].items():
            calc=contact["anchor_contact_calculation"]
            assert calc["schema"]=="scaffold.roof_embedded_anchor_contact_calculation/3"
            assert calc["basis"]["plate_mm"]==[150.,150.,thickness]
            assert not calc["preliminary_source_complete"]
            assert not calc["capacity_approval"]
            assert set(calc["cases"])==set(report["equilibrium"])
            for case,row in calc["cases"].items():
                check=row["flexible_plate_check"]
                action=contact["embedded_plate_bottom_demand"]["combinations"][case]
                w=.15*.15*(thickness/1000)*77.
                factor=factors[case].get("SELF_WEIGHT",0.)
                assert check["plate_weight_kn"]==pytest.approx(w)
                assert check["plate_weight_factor"]==pytest.approx(factor)
                assert sum(row["anchor_tensions_kn"])-row["concrete_compression_kn"]==pytest.approx(
                    action["force_kn"][2]-w*factor,abs=1e-5)
                np.testing.assert_allclose(np.sum(row["anchor_shears_kn"],axis=0),
                                           action["force_kn"][:2],atol=1e-5,rtol=0)
                assert max(abs(x) for x in check["support_residual_n_nmm"])<.2
                assert row["required_splitting_rebar_area_mm2"]==pytest.approx(
                    ec2_headed_anchor_splitting_area(sum(row["anchor_tensions_kn"]),400.,1.15))
                assert not row["splitting_verified"]
                assert not check["mesh_independence_verified"]
                assert not check["capacity_approval"]
                rows.append(check)
            plate_weights.append(w)
        assert len(rows)==12
        assert sum(plate_weights)>previous_plate_weight
        previous_plate_weight=sum(plate_weights)
        result=_assembly_screen({"BATCH-B":report},declaration)
        assert result["status"]=="rejected"
        assert "assembly_rating_source_missing" in result["reasons"]
        assert "assembly_contact_source_missing" in result["reasons"]
        assert "assembly_flexible_contact_qualification_missing" in result["reasons"]
        assert len(result["flexible_plate_component_screens"])==4
        assert result["separate_embedded_support_plate_weight_kn"]==pytest.approx(sum(plate_weights))
        for screen in result["flexible_plate_component_screens"]:
            assert screen["plate_mm"]==[150.,150.,thickness]
            assert screen["combination_count"]==3
            assert screen["scope"]=="component_screen_only_not_a_rating"
        assert len(report["fitted_joints"]["unrated_nodes"])==42
        assert len(report["fitted_joints"]["unrated_bearings"])==4
        assert len(report["fitted_joints"]["unverified_bearing_links"])==4
        bounds.append({"thickness_mm":thickness,
                       "max_plate_utilization":max(row["plate_elastic_utilization"] for row in rows),
                       "max_mesh_vm_delta_mpa":max(row["plate_vm_mesh_change_mpa"] for row in rows),
                       "max_anchor_mesh_delta_kn":max(row["maximum_anchor_tension_mesh_change_kn"] for row in rows),
                       "plate_weight_kn":sum(plate_weights),
                       "max_both_meshes":max(v["plate_elastic_utilization_max_both_meshes"]
                                             for v in result["flexible_plate_component_screens"]),
                       "max_conditional_concrete_interaction":max(
                           (v["conditional_concrete_interaction_max"]
                            for v in result["flexible_plate_component_screens"]
                            if v["conditional_concrete_interaction_max"] is not None),default=None),
                       "max_conditional_steel_interaction":max(
                           v["conditional_anchor_steel_max"]
                           for v in result["flexible_plate_component_screens"]),
                       "member_displacement_control":result["displacement_control"],
                       "reasons":result["reasons"]})
    assert len(source_hashes)==3
    print("FLEXIBLE_PLATE_CANDIDATES",bounds)
    # Exercise the production assembly search over all three full physical
    # declarations. No mocked solver, no fabricated schedule, no selection
    # when the existing qualification gate rejects every candidate.
    declaration.update(schema="scaffold.roof_framing_search_input/2",
                       profile_id="BATCH-B-FLEXIBLE-PLATE-SEARCH",candidate_profiles=profiles)
    saved=deepcopy(declaration)
    with pytest.raises(ValueError,match="candidate_search.exhausted") as exc:
        search_roof_framing(snapshot,declaration)
    outcomes=json.loads(str(exc.value).split("candidate_search.exhausted: ",1)[1])
    assert len(outcomes)==3
    for expected,outcome in zip(bounds,outcomes,strict=True):
        assert outcome["status"]=="rejected"
        assert outcome["separate_embedded_support_plate_weight_kn"]==pytest.approx(expected["plate_weight_kn"])
        assert len(outcome["flexible_plate_component_screens"])==4
        assert "assembly_flexible_contact_qualification_missing" in outcome["reasons"]
    assert declaration==saved
    plane["properties"]["frame_analysis_report"]=report
    assert validate_roof_frame_analysis(plane,ctx)==report
    # Candidate geometry never substitutes for the separate rating sources.
    from tests.generators.test_batch_b_source_dims import (
        _auxiliary_failure_summary, _generate_zip, verify_dxf_zip_quality,
    )
    result=verify_dxf_zip_quality(_generate_zip(data))
    assert result["local_verdict"]=="FAIL"
    assert "ROOF_STRUCTURE_NEEDS_DATA" in _auxiliary_failure_summary(result)["ROOF-PLAN"]["missing_sources"]
