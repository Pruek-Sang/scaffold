"""Actual Batch B U-bar candidate uses the recoupled anchor demands."""
from copy import deepcopy

import pytest
from app.services.calculators.civil import ec2_rebar_bend_check
from app.services.calculators.roof_framing_search import _assembly_screen
from app.services.calculators.roof_splitting_reinforcement import (
    splitting_reinforcement_case,
)
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.helpers.roof_member_search import member_search_declaration


def reinforcement():
    return {"schema":"scaffold.roof_orthogonal_splitting_ubars/1",
            "basis_ref":"Conditional nonwelded DB10 U-bars, poor bond; actual crack-plane and load transfer unverified",
            "diameter_mm":10.,"mandrel_mm":40.,"halfspan_mm":54.,
            "top_depths_mm":[35.,70.],"end_depth_mm":800.,
            "position_tolerance_mm":2.,"load_transfer_end_depth_mm":300.,
            "fctd_mpa":1.2,"fcd_mpa":.85*25/1.5,"ab_mm":12.,
            "eta1":.7,"gamma_s":1.15,"minimum_parallel_clearance_mm":25.}


def test_bend_formula_independent():
    r=ec2_rebar_bend_check(10.,40.,5.,12.,14.)
    assert r["required_mandrel_mm"]==pytest.approx(max(40.,5000*(1/12+1/20)/14))
    assert not r["within_bound"]
    assert ec2_rebar_bend_check(10.,40.,1.,12.,14.)["within_bound"]


@pytest.mark.parametrize("bad",[0.,float("nan"),True])
def test_bend_rejects_invalid_spacing(bad):
    with pytest.raises(ValueError,match="CIVIL_RESISTANCE"):
        ec2_rebar_bend_check(10.,40.,5.,bad,14.)


def test_actual_coupled_contact_ubars_recompute_after_assembly_redesign(monkeypatch):
    from app.services.calculators import roof_framing_draft as draft
    original=draft.propose_roof_framing
    captured=[]
    def record(source,profile):
        if not captured:
            captured.append((deepcopy(source),deepcopy(profile)))
        return original(source,profile)
    with monkeypatch.context() as m:
        m.setattr(draft,"propose_roof_framing",record)
        _candidate(20.)
    source,profile=captured[0]
    gravity=profile["gravity_analysis"]
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            calc=seat["anchor_calculation"]
            calc["flexible_plate"]["mesh_levels"]=[[6,2],[8,3]]
            calc["splitting_reinforcement"]=reinforcement()
    gravity["coupled_plate_contacts"]={"schema":"scaffold.roof_coupled_plate_contacts/2",
                                       "basis_ref":"Conditional coupled plate trial"}
    frozen=draft.propose_roof_framing(source,profile)
    r,=draft.calculate_draft_gravity_reactions(frozen,draft.read_roof_framing_basis(frozen)).values()
    assert len(r["fitted_joints"]["nodes"])==42
    assert len(r["bearing_links"])==4
    print("UBAR_HEADS")
    for bid,contact in r["bearing_contact_demands"].items():
        calc=contact["anchor_contact_calculation"]
        g=calc["basis"]["splitting_reinforcement_geometry"]
        assert g["within_geometry_bounds"],g
        assert g["available_straight_length_mm"]==496.
        assert g["geometry_clearances_mm"]["stud_envelope_clearance_mm"]==pytest.approx(3.5)
        assert g["bar_area_mm2"]==pytest.approx(78.5398163397)
        assert not calc["preliminary_source_complete"]
        for row in calc["cases"].values():
            check=row["splitting_reinforcement_check"]
            expected=sum(row["anchor_tensions_kn"])*500/(400/1.15)
            assert check["required_per_direction_mm2"]==pytest.approx(expected)
            assert not check["splitting_verified"]
            assert check["straight_full_yield_anchorage"]["within_length"]
        print(bid,{case:(row["splitting_reinforcement_check"]["steel_utilization"],
                         row["splitting_reinforcement_check"]["bend_check"]["required_mandrel_mm"],
                         row["splitting_reinforcement_check"]["within_component_bounds"])
                   for case,row in calc["cases"].items()})
        overload=splitting_reinforcement_case(g,1000.,400.)
        assert not overload["within_component_bounds"]
    assert not r["fitted_joints"]["preliminary_source_complete"]
    declaration=member_search_declaration()
    declaration["strength_combinations"]=["STR_GRAVITY","UP"]
    declaration["serviceability_combinations"]=["G","UP"]
    assert _assembly_screen({"R":r},declaration)["status"]=="rejected"
    # Insufficient straight development is rejected on actual reanalysis,
    # without pretending the other failure modes are now verified.
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["splitting_reinforcement"]["end_depth_mm"]=400.
    short=draft.propose_roof_framing(source,profile)
    q,=draft.calculate_draft_gravity_reactions(short,draft.read_roof_framing_basis(short)).values()
    assert q["equilibrium"]==r["equilibrium"]
    assert all(not row["splitting_reinforcement_check"]["within_component_bounds"]
               for c in q["bearing_contact_demands"].values()
               for row in c["anchor_contact_calculation"]["cases"].values())
    assert "assembly_splitting_reinforcement_shortfall" in _assembly_screen({"R":q},declaration)["reasons"]
