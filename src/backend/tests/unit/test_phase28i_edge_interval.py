"""Independent aligned-edge formula controls over complete declared intervals."""
import math
from itertools import product

import pytest
from app.services.calculators.civil import ec2_aligned_edge_interval_bound


@pytest.mark.parametrize("width", [200.,350.,550.,600.])
def test_interval_below_independent_aligned_edge_samples(width):
    result=ec2_aligned_edge_interval_bound(width,2700.,66.,10.,8.,2.,95.,106.,25.)
    lower=result["design_resistance_lower_kn"]
    assert lower>0. and not result["capacity_approval"]
    assert result["c1_bounds_mm"]==[width/2-43.,width/2-23.]
    assert result["maximum_row_spacing_mm"]==82.
    # Aligned row formula evaluated independently at interior points as
    # well as interval endpoints. Not a nonaligned group verification.
    for c,lf,offset,spacing in product(
        [width/2-43.,width/2-38.,width/2-33.,width/2-28.,width/2-23.],
        [95.,97.5,101.,104.,106.],
        [-43.,-33.,-23.,0.,23.,33.,43.],
        [50.,58.,66.,74.,82.],
    ):
        r=1.5*c
        area=(min(width/2,offset+r)-max(-width/2,offset-r))*r
        psi_s=.7+.3*min(1.,(width/2-abs(offset))/r)
        v0=1.7*10**(.1*math.sqrt(lf/c))*lf**(.1*(10/c)**.2)*5*c**1.5/1000
        single=v0*area/(4.5*c*c)*psi_s*.8/1.5
        group_lower=single/(1.+spacing/(3*c))
        assert lower<=group_lower+1e-12


def test_no_tolerance_full_width_limit():
    r=ec2_aligned_edge_interval_bound(550.,2700.,66.,10.,0.,0.,101.,101.,25.)
    c=242.
    v0=1.7*10**(.1*math.sqrt(101/c))*101**(.1*(10/c)**.2)*5*c**1.5/1000
    expected=v0*550*1.5*c/(4.5*c*c)*.9/(1.+66/(3*c))*.8/1.5
    assert r["design_resistance_lower_kn"]==pytest.approx(expected)
    t=ec2_aligned_edge_interval_bound(550.,2700.,66.,10.,8.,2.,95.,106.,25.)
    assert t["design_resistance_lower_kn"]<expected


@pytest.mark.parametrize("i,value",[
    (0,80.),(1,50.),(2,30.),(3,True),(4,-1.),(5,float("nan")),
    (6,107.),(7,2700.),(8,0.),(9,1.),
])
def test_interval_rejects_outside_domain(i,value):
    args=[550.,2700.,66.,10.,8.,2.,95.,106.,25.,1.5]
    args[i]=value
    with pytest.raises(ValueError,match="CIVIL_RESISTANCE"):
        ec2_aligned_edge_interval_bound(*args)