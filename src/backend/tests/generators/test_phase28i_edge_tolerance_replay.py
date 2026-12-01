"""Opt-in interval screen is bound to actual recoupled roof demands."""
from copy import deepcopy

import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_contact_qualification import component_shortfalls
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_framing_search import _assembly_screen
from tests.generators.test_phase28i_raised_shaft import fitted as inset_fixture
from tests.generators.test_phase28i_raised_shaft import raised_trial as shaft_fixture
from tests.helpers.roof_member_search import member_search_declaration

fitted = inset_fixture
raised_trial = shaft_fixture


def test_actual_edge_interval_replay_rejects_without_qualification(raised_trial):
    source, original, _, _, baseline=raised_trial
    profile=deepcopy(original)
    for seats in profile["gravity_analysis"]["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["edge_tolerance_screen"]="aligned_grid_interval_v1"
    proposal=draft.propose_roof_framing(source,profile)
    report,=draft.calculate_draft_gravity_reactions(proposal,proposal[draft.KEY]).values()
    assert len(report["members"])==77
    assert len(report["fitted_joints"]["nodes"])==42
    assert len(report["bearing_links"])==4
    assert report["equilibrium"]==baseline["equilibrium"]
    for bid,contact in report["bearing_contact_demands"].items():
        calc=contact["anchor_contact_calculation"]
        old=baseline["bearing_contact_demands"][bid]["anchor_contact_calculation"]
        assert calc["status"]=="incomplete"
        assert not calc["capacity_approval"] and not calc["preliminary_source_complete"]
        geometry=calc["basis"]["edge_tolerance_geometry"]
        lower=geometry["design_resistance_lower_kn"]
        for case,row in calc["cases"].items():
            assert row["anchor_shears_kn"]==old["cases"][case]["anchor_shears_kn"]
            check=row["edge_tolerance_check"]
            expected=max(e["demand_bound_kn"] for e in row["edge_failure_checks"].values())/lower
            assert check["maximum_utilization"]==pytest.approx(expected)
            assert not check["demand_tolerance_verified"]
            if not check["within_component_bounds"]:
                assert "edge_tolerance" in component_shortfalls(calc,case)
        bad=deepcopy(calc)
        case=next(iter(bad["cases"]))
        del bad["cases"][case]["edge_tolerance_check"]
        assert "edge_tolerance" in component_shortfalls(bad,case)
    declaration=member_search_declaration()
    declaration["strength_combinations"]=["STR_GRAVITY","UP"]
    declaration["serviceability_combinations"]=[k for k in report["equilibrium"] if k!="STR_GRAVITY"]
    result=_assembly_screen({"R":report},declaration)
    assert result["status"]=="rejected"
    assert "assembly_flexible_contact_qualification_missing" in result["reasons"]
    assert all("edge_tolerance_nominal_demand_max" in r for r in result["flexible_plate_component_screens"])
    plane,=proposal["ancillary_geometry"]["roof_planes"]
    plane={**plane,"vertices":[p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    plane["properties"]["frame_analysis_report"]=report
    assert validate_roof_frame_analysis(plane,draft._full_bearing_composition(proposal))==report
def test_raised_support_resize_recomputes_actual_candidates(raised_trial):
    import json

    from app.services.calculators.roof_framing_search import RESIZE_SCHEMA
    from app.services.calculators.roof_support_resize import expand_support_variants

    source, original, _, _, _ = raised_trial
    seed=deepcopy(original)
    for seats in seed["gravity_analysis"]["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["edge_tolerance_screen"]="aligned_grid_interval_v1"
    saved=deepcopy(seed)
    options=[
        {"id":"D75","diameter_mm":75.,"upper_throat_mm":9.,"lower_throat_mm":9.,
         "plate_thickness_mm":20.,"stud_grid_mm":66.},
        {"id":"D80","diameter_mm":80.,"upper_throat_mm":9.,"lower_throat_mm":9.,
         "plate_thickness_mm":20.,"stud_grid_mm":66.},
    ]
    variants=expand_support_variants([seed],options,8)
    assert seed==saved and len(variants)==2
    declaration=member_search_declaration()
    declaration.update(schema=RESIZE_SCHEMA,candidate_profiles=[seed],
                       support_resize_options=options,
                       strength_combinations=["STR_GRAVITY","UP"],
                       serviceability_combinations=[k for k in seed["gravity_analysis"]["combinations"] if k!="STR_GRAVITY"])
    with pytest.raises(ValueError,match="candidate_search.exhausted") as exc:
        draft.propose_roof_framing(source,declaration)
    outcomes=json.loads(str(exc.value).split("candidate_search.exhausted: ",1)[1])
    assert len(outcomes)==2
    assert all(r["status"]=="rejected" and r.get("resize_evaluated") for r in outcomes),outcomes
    assert len({r["analysis_sha256"] for r in outcomes})==2
    assert len({r["weight_breakdown_kn"]["bearing_links"] for r in outcomes})==2
    assert len({r["weight_breakdown_kn"]["joint_components"] for r in outcomes})==2
    assert all("assembly_flexible_contact_qualification_missing" in r["reasons"] for r in outcomes)
    assert all(len(r["flexible_plate_component_screens"])==4 for r in outcomes)
    assert seed==saved
    bad=deepcopy(options[:1]);bad[0]["diameter_mm"]=81.
    with pytest.raises(ValueError,match="no diameter increase"):
        expand_support_variants([seed],bad,8)
