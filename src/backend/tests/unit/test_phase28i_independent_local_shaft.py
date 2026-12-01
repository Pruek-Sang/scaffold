"""Independent local elastic energy controls, not assembly certification."""
import math
from copy import deepcopy

import numpy as np
import pytest

from app.services.calculators.roof_calculated_link_rating import interaction, shaft_capacities
from app.services.calculators.roof_shaft_local_stability import lower_critical_bound,check_case
from tests.unit.test_phase28i_calculated_link_rating import declaration


def test_critical_bound_against_independent_section_properties_and_rayleigh_trial():
    d,L,E,nu=90.,300.,210000.,.3
    r=lower_critical_bound(d,L,E,nu)
    area=math.pi*d*d/4.
    I=math.pi*d**4/64.
    G=E/(2.*(1.+nu))
    k=6.*(1.+nu)/(7.+6.*nu)
    euler=math.pi**2*E*I/(4.*L*L)
    expected=euler/(1.+euler/(k*G*area))/1000.
    assert r["critical_lower_bound_kn"]==pytest.approx(expected)
    assert r["euler_cantilever_kn"]==pytest.approx(euler/1000.)
    assert r["critical_lower_bound_kn"]<r["euler_cantilever_kn"]
    # Independent Rayleigh quotient for theta=sin(pi*z/(2L)),
    # v'=a*theta. Minimize over a: exact equality for the bound.
    a=1.+euler/(k*G*area)
    z=np.linspace(0.,L,2001)
    theta=np.sin(math.pi*z/(2.*L))
    deriv=math.pi/(2.*L)*np.cos(math.pi*z/(2.*L))
    integrate=lambda f:float(np.sum((f[1:]+f[:-1])/2)*(z[1]-z[0]))
    energy=integrate(E*I*deriv**2+k*G*area*((a-1.)*theta)**2)
    geometric=integrate((a*theta)**2)
    assert energy/geometric/1000.==pytest.approx(expected,rel=1e-10)


def row(n, *, weight=0., fy=None):
    d=declaration()
    cap=shaft_capacities(d,300.)
    u=[0.,0.,n,0.,0.,0.]
    l=[0.,0.,-n-weight,0.,0.,0.]
    return {"upper":{"action_kn_knm":u},"lower":{"action_kn_knm":l},
            "shaft_utilization_upper_bound":max(interaction(u,cap),interaction(l,cap))}


def test_verified_section_and_sufficient_local_buckling_exemption():
    d=declaration()
    critical=lower_critical_bound(90.,300.,210000.,.3)["critical_lower_bound_kn"]
    a=check_case(d,300.,row(100.,weight=.2),.2,1.)
    assert a["status"]=="PASS"
    assert a["compression_kn"]==100.2
    assert a["compression_to_local_critical_lower_bound"]==pytest.approx(100.2/critical)
    assert a["force_moment_equilibrium_residual_kn_knm"]==pytest.approx([0.]*6)
    assert check_case(d,300.,row(.039*critical),0.,1.)["status"]=="PASS"
    assert check_case(d,300.,row(.041*critical),0.,1.)["status"]=="INCOMPLETE"
    assert check_case(d,300.,row(3000.),0.,1.)["status"]=="FAIL"
    assert check_case(d,300.,row(-100.),0.,1.)["compression_kn"]==0.


@pytest.mark.parametrize("args",[(True,300.,210000.,.3),(90.,0.,210000.,.3),
                                 (90.,300.,float("nan"),.3),(90.,300.,210000.,.5)])
def test_invalid_geometry_fails(args):
    with pytest.raises(ValueError,match="positive finite"):
        lower_critical_bound(*args)


def test_stale_section_or_unbalanced_end_action_rejected():
    d=declaration()
    r=row(100.)
    corrupt=deepcopy(r)
    corrupt["shaft_utilization_upper_bound"]*=.5
    with pytest.raises(ValueError,match="section resistance differs"):
        check_case(d,300.,corrupt,0.,1.)
    corrupt=deepcopy(r)
    corrupt["lower"]["action_kn_knm"][0]=2.
    with pytest.raises(ValueError,match="equilibrium differs"):
        check_case(d,300.,corrupt,0.,1.)
    with pytest.raises(ValueError,match="self-weight"):
        check_case(d,300.,r,.1,-1.)
