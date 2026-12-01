"""Independent nominal contact and concrete cone equation controls."""
from copy import deepcopy
import math

import numpy as np
import pytest

from app.services.calculators.roof_embedded_anchor_fit import assess_embedded_anchor_fit
from app.services.calculators.roof_embedded_anchor_contact import (
    anchor_calculation_basis,
    assess_anchor_contact,
    cone_group,
)
from tests.helpers.roof_embedded_anchor_fit import (
    proposed_anchor_calculation_basis as trial_basis,
    proposed_anchor_geometry,
)



def test_actual_embedded_plate_thickness_domain_and_blowout_guard():
    layout = proposed_anchor_geometry()
    fit = assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,25.))
    source = trial_basis()
    original = deepcopy(source)
    r = anchor_calculation_basis(source,fit,layout)
    assert source == original
    assert r["hef_nominal_mm"] == 101.
    assert r["hef_bounds_mm"] == [95.,106.]
    assert r["edge_formula_thickness_limit_mm"] == 23.75
    assert not r["edge_formula_geometry_domain"]
    assert not r["blowout_verification_required"]
    # Strict inequality applies throughout the bounds.
    thinner = assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,23.))
    source["plate_thickness_bounds_mm"] = [22.,23.75]
    assert not anchor_calculation_basis(source,thinner,layout)["edge_formula_geometry_domain"]
    source["plate_thickness_bounds_mm"] = [22.,23.7]
    assert anchor_calculation_basis(source,thinner,layout)["edge_formula_geometry_domain"]
    deeper = deepcopy(layout)
    deeper["total_depth_mm"] = 128.
    fit2 = assess_embedded_anchor_fit(deeper,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,25.))
    assert anchor_calculation_basis(original,fit2,deeper)["blowout_verification_required"]


def test_cone_group_projection_single_corner_and_eccentric_group():
    hef=100.
    n0=8.9*5*100**1.5/1000.
    single=cone_group(np.array([[0.,0.]]),np.array([10.]),[1000.,1000.,2700.],hef)
    assert single["projected_area_mm2"]==90000.
    assert single["design_kn"]==pytest.approx(n0/1.5)
    corner=cone_group(np.array([[60.,60.]]),np.array([10.]),[200.,200.,2700.],hef)
    assert corner["projected_area_mm2"]==190.**2
    assert corner["design_kn"]==pytest.approx(n0*190.**2/90000*(.7+.3*40/150)/1.5)
    xy=np.array([[-33.,-33.],[-33.,33.],[33.,-33.],[33.,33.]])
    equal=cone_group(xy,np.ones(4),[200.,200.,2700.],hef)
    eccentric=cone_group(xy,np.array([1.,1.,1.,5.]),[200.,200.,2700.],hef)
    assert equal["projected_area_mm2"]==40000.
    assert equal["design_kn"]==pytest.approx(n0*40000/90000*(.7+.3*67/150)/1.5)
    assert eccentric["eccentricity_mm"]==pytest.approx([16.5,16.5])
    assert eccentric["design_kn"]==pytest.approx(equal["design_kn"]/(1+16.5/150)**2)


def test_contact_equilibrium_and_split_demand_not_qualification():
    layout=proposed_anchor_geometry()
    fit=assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,25.))
    basis=anchor_calculation_basis(trial_basis(),fit,layout)
    r=assess_anchor_contact(basis,fit,{
        "compression":{"force_kn":[0.,0.,-45.],"moment_knm":[0.,0.,0.]},
        "tension":{"force_kn":[8.,4.,12.],"moment_knm":[0.,0.,0.]},
        "torsion":{"force_kn":[0.,0.,0.],"moment_knm":[0.,0.,.4]},
    })
    assert r["status"]=="incomplete" and not r["capacity_approval"]
    assert "edge_formula_outside_geometry_domain" in r["unverified"]
    c=r["cases"]["compression"]
    assert c["anchor_tensions_kn"]==pytest.approx([0.]*4)
    assert c["peak_concrete_compression_mpa"]==pytest.approx(2.)
    t=r["cases"]["tension"]
    assert t["anchor_tensions_kn"]==pytest.approx([3.]*4)
    np.testing.assert_allclose(t["anchor_shears_kn"],[[2.,1.]]*4)
    assert t["required_splitting_rebar_area_mm2"]==pytest.approx(.5*12000/(400/1.15))
    assert len(t["cone_groups"])==15
    assert not t["splitting_verified"]
    assert t["pryout_group"]["demand_kn"]==pytest.approx(math.hypot(8.,4.))
    assert r["cases"]["torsion"]["opposing_shear_requires_virtual_edge_check"]
    assert r["cases"]["torsion"]["pryout_group"] is None


@pytest.mark.parametrize("key,value",[
    ("head_thickness_mm",True),("head_thickness_bounds_mm",[8.,9.]),
    ("plate_thickness_bounds_mm",[26.,27.]),("concrete_fck_mpa",30.),
    ("reinforcement_fyk_mpa",601.),("anchor_E_mpa",float("inf")),
])
def test_invalid_calculation_source_fails_closed(key,value):
    layout=proposed_anchor_geometry()
    fit=assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,25.))
    source=trial_basis()
    source[key]=value
    with pytest.raises(ValueError,match="ROOF_ANCHOR_CALCULATION"):
        anchor_calculation_basis(source,fit,layout)


def _v2_source():
    source=trial_basis()
    source["schema"]="scaffold.roof_embedded_anchor_calculation/2"
    return source


def test_v2_thinner_plate_and_all_four_edges_are_replayed():
    layout=proposed_anchor_geometry()
    fit=assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,20.))
    source=_v2_source()
    source["plate_thickness_bounds_mm"]=[19.,21.]
    basis=anchor_calculation_basis(source,fit,layout)
    assert basis["schema"]=="scaffold.roof_embedded_anchor_calculation_basis/2"
    assert basis["edge_formula_geometry_domain"]
    result=assess_anchor_contact(basis,fit,{
        "x":{"force_kn":[8.,0.,0.],"moment_knm":[0.,0.,0.]},
        "y":{"force_kn":[0.,8.,0.],"moment_knm":[0.,0.,0.]},
        "torsion":{"force_kn":[0.,0.,0.],"moment_knm":[0.,0.,.4]},
        "combined":{"force_kn":[8.,0.,12.],"moment_knm":[0.,0.,0.]},
        "zero":{"force_kn":[0.,0.,0.],"moment_knm":[0.,0.,0.]},
    })
    assert result["schema"]=="scaffold.roof_embedded_anchor_contact_calculation/2"
    assert result["status"]=="incomplete"
    assert not result["capacity_approval"]
    assert not result["preliminary_source_complete"]
    cases=result["cases"]
    x=cases["x"]["edge_failure_checks"]
    y=cases["y"]["edge_failure_checks"]
    assert set(x)=={"x-","x+","y-","y+"}
    assert x["x+"]["demand_bound_kn"]==pytest.approx(8.)
    assert x["x-"]["demand_bound_kn"]==0.
    assert x["y+"]["demand_bound_kn"]==pytest.approx(4.)
    assert x["x+"]["design_kn"]==pytest.approx(y["y+"]["design_kn"])
    # Independent Eq7.41/7.43/7.44/7.45/7.47 for the actual nearest pair.
    c=67.
    lf=101.
    alpha=.1*math.sqrt(lf/c)
    beta=.1*(10./c)**.2
    v0=1.7*10.**alpha*lf**beta*5*c**1.5/1000.
    expected=v0*(200.*1.5*c)/(4.5*c*c)*(.7+.3*c/(1.5*c))/(1.+66./(3*c))/1.5
    assert x["x+"]["design_kn"]==pytest.approx(expected)
    # Same group under torsion must not cancel opposite shear.
    t=cases["torsion"]
    assert len(t["pryout_virtual_edge_checks"])==4
    assert all(row["projected_area_mm2"]==pytest.approx(10000.) for row in t["pryout_virtual_edge_checks"])
    assert all(row["minimum_virtual_edge_mm"]==pytest.approx(33.) for row in t["pryout_virtual_edge_checks"])
    assert all(row["utilization"]>0. for row in t["pryout_virtual_edge_checks"])
    assert all(row["torsion_interaction_factor"]==.8 for row in t["edge_failure_checks"].values())
    assert t["known_concrete_interaction"]["scope"]=="known_nominal_modes_only_not_full_verification"
    assert t["known_concrete_interaction"]["shear_ratio"]>0.
    assert cases["combined"]["known_concrete_interaction"]["interaction_1_5"]>0.
    assert cases["zero"]["known_concrete_interaction"]["interaction_1_5"]==0.
    assert "splitting_rebar_anchorage_and_crack_control" in result["unverified"]


def test_v2_invalid_plate_does_not_extrapolate_edge_capacity():
    layout=proposed_anchor_geometry()
    fit=assess_embedded_anchor_fit(layout,column_mm=(200.,200.,2700.),plate_mm=(150.,150.,25.))
    basis=anchor_calculation_basis(_v2_source(),fit,layout)
    result=assess_anchor_contact(basis,fit,{"x":{"force_kn":[8.,0.,0.],"moment_knm":[0.,0.,0.]}})
    assert not basis["edge_formula_geometry_domain"]
    assert "edge_formula_outside_geometry_domain" in result["unverified"]
    assert result["cases"]["x"]["edge_failure_checks"] is None
    assert result["cases"]["x"]["known_concrete_interaction"] is None
    assert not result["preliminary_source_complete"]
