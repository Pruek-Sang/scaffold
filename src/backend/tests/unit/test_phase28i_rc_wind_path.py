"""RC cage search independent arithmetic and fail-closed controls."""
from copy import deepcopy
from math import pi

import pytest

from app.services.calculators.roof_rc_stack_design import (
    REFERENCE,
    SCHEMA,
    evaluate_cage,
    proposed_cage,
    section_samples,
    validate_policy,
)
from app.services.calculators.roof_thai_grid_sls import wind_increment_pairs


def policy():
    return {"schema":SCHEMA,"basis_ref":REFERENCE,"bar_catalog_mm":[12.,16.,20.],
            "cover_mm":30.,"tie_diameter_mm":10.,"tie_mandrel_mm":40.,
            "tie_spacing_mm":100.,"aggregate_mm":20.}


def test_lower_cage_actual_geometry_and_minimum_steel():
    p=validate_policy(policy())
    c=proposed_cage(350.,12.,p)
    assert c["bar_area_mm2"]==pytest.approx(144*pi)
    assert c["nominal_cover_mm"]==30.
    assert c["clear_bar_spacing_mm"]>25.
    assert proposed_cage(100.,12.,p) is None
    assert proposed_cage(350.,32.,p) is not None
    col={"width_mm":350.,"depth_mm":350.,"height_mm":3000.}
    a={"G":[(0.,[100.,0.,0.]),(.5,[110.,0.,0.]),(1.,[120.,0.,0.])]}
    r=evaluate_cage(c,col,a,(25.,400.,.85,1.5,1.15))
    assert r["required_minimum_steel_mm2"]==pytest.approx(245.)
    assert r["within_reference_checks"]
    assert r["checks"]["G"][0]["moments_abs_knm"]==pytest.approx([2.,2.])
    a["G"][-1]=(1.,[120.,1000.,1000.])
    assert not evaluate_cage(c,col,a,(25.,400.,.85,1.5,1.15))["within_reference_checks"]


@pytest.mark.parametrize("defect",["duplicate","cover","tie","spacing"])
def test_invalid_catalog_or_fit(defect):
    p=policy()
    if defect=="duplicate":
        p["bar_catalog_mm"]=[12.,12.]
    elif defect=="cover":
        p["cover_mm"]=0.
    elif defect=="tie":
        p["tie_mandrel_mm"]=1.
    else:
        p["tie_spacing_mm"]=300.
    if defect=="spacing":
        assert proposed_cage(350.,12.,validate_policy(p)) is None
    else:
        with pytest.raises(ValueError,match="ROOF_RC_STACK_DESIGN"):
            validate_policy(p)


def test_actual_end_and_independent_midpoint_signs():
    r={"end_forces_on_member_kn_knm":[[0.,0.,-100.,5.,3.,0.],[0.,0.,120.,-15.,-7.,0.]],
       "midsection_actions":{"depth_from_head_mm":1500.,"compression_positive_kn":110.,
                             "global_moments_knm":[10.,5.,0.]}}
    assert section_samples(r,3000.)==[(0.,[100.,5.,3.]),(.5,[110.,10.,5.]),(1.,[120.,15.,7.])]
    r["midsection_actions"]["compression_positive_kn"]=100.
    with pytest.raises(ValueError,match="midpoint"):
        section_samples(r,3000.)


def test_wind_pairs_require_identical_independently_solved_gravity():
    p={"cases":{"W":{"limit_state":"SLS"},"WU":{"limit_state":"ULS"}},
       "classifications":{"C":"SLS","CU":"ULS"},"basis_kind":"synthetic_qa"}
    raw={"roof_normal_pressure_transfer":{"wind_design_basis":p},
         "load_combinations":{"G":{"SELF_WEIGHT":1.},"C":{"SELF_WEIGHT":1.,"W":1.},
                              "CU":{"SELF_WEIGHT":1.,"WU":1.}}}
    assert wind_increment_pairs(raw)["pairs"]=={"C":"G"}
    b=deepcopy(raw)
    b["load_combinations"]["G2"]={"SELF_WEIGHT":1.}
    assert wind_increment_pairs(b)["unmatched"]==["C"]
    raw["load_combinations"]["G"]["SELF_WEIGHT"]=.9
    assert wind_increment_pairs(raw)["unmatched"]==["C"]
    assert wind_increment_pairs({}) is None

def test_actual_recess_weight_break_is_not_a_tolerance():
    r={"end_forces_on_member_kn_knm":[[0.,0.,-100.,5.,3.,0.],[0.,0.,129.,-15.,-7.,0.]],
       "midsection_actions":{"depth_from_head_mm":1500.,"compression_positive_kn":114.,
                             "global_moments_knm":[10.,5.,0.]}}
    samples=section_samples(r,3000.,recess_depth_mm=20.,removed_weight_kn=1.,gross_weight_kn=30.)
    assert samples[1][0]==pytest.approx(20./3000.)
    assert samples[1][1][0]==pytest.approx(99.2)
    assert samples[2][1]==[114.,10.,5.]
    with pytest.raises(ValueError,match="midpoint"):
        section_samples(r,3000.)
    with pytest.raises(ValueError,match="gross minus recess"):
        section_samples(r,3000.,recess_depth_mm=20.,removed_weight_kn=1.,gross_weight_kn=31.)
