"""Actual public solver controls for the static end flexibility model."""
import math

import numpy as np
import pytest

from app.services.calculators.roof_bearing_link_mechanics import (
    add_circular_link_segments,
    circular_end_flexibility,
    relative_end_motion,
)


def test_three_segments_match_independent_integrated_flexibility():
    d,L,E,nu=50.,.1,210000000.,.3
    report=circular_end_flexibility(L,d,E,nu)
    A=math.pi*(d/2000)**2
    inertia=math.pi*(d/2000)**4/4
    G=E/(2*(1+nu))
    k=6*(1+nu)/(7+6*nu)
    # Integrate curvature compliance independently over the three actual
    # intervals, from the fixed base. Includes mixed force/moment term.
    c=np.zeros((2,2))
    x=0.
    for row in report["segments"]:
        y=x+L*row["fraction"]
        i=row["bending_inertia_m4"]
        c+=np.array([[( (L-x)**3-(L-y)**3 )/3,((L-x)**2-(L-y)**2)/2],
                     [((L-x)**2-(L-y)**2)/2,y-x]])/(E*i)
        x=y
    expected=np.array([[L**3/(3*E*inertia)+L/(k*G*A),L**2/(2*E*inertia)],
                       [L**2/(2*E*inertia),L/(E*inertia)]])
    np.testing.assert_allclose(c,expected,rtol=1e-12,atol=0.)
    assert report["area_m2"]==pytest.approx(A)
    assert report["inertia_m4"]==pytest.approx(inertia)
    assert not report["capacity_approval"]


def test_actual_public_solver_all_six_actions_and_gravity():
    from Pynite import FEModel3D

    model=FEModel3D()
    model.add_node("TOP",0.,0.,.1)
    model.add_node("BASE",0.,0.,0.)
    E,nu=210000000.,.3
    report=circular_end_flexibility(.1,50.,E,nu)
    elements=add_circular_link_segments(model,name="LINK",upper="TOP",lower="BASE",
        upper_mm=(0.,0.,100.),lower_mm=(0.,0.,0.),density_kn_m3=77.,
        nu=nu,flexibility=report)
    model.def_support("BASE",True,True,True,True,True,True)
    weight=.1*report["area_m2"]*77.
    for element in elements:
        model.add_member_dist_load(element.name,"FZ",-weight/.1,-weight/.1,case="W")
    components=("FX","FY","FZ","MX","MY","MZ")
    for label in components:
        model.add_node_load("TOP",label,1.,case=label)
        model.add_load_combo(label,{label:1.,"W":1.})
    model.analyze_linear(check_stability=True)
    for index,label in enumerate(components):
        actions=np.eye(6)[index]
        expected=relative_end_motion(report,actions[:3].tolist(),actions[3:].tolist(),-weight)
        got=[getattr(model.nodes["TOP"],key)[label] for key in ("DX","DY","DZ","RX","RY","RZ")]
        np.testing.assert_allclose(got,expected,rtol=1e-9,atol=1e-12)
        base=np.array([getattr(model.nodes["BASE"],"Rxn"+key)[label] for key in components])
        force=actions[:3]+[0.,0.,-weight]
        moment=actions[3:]+np.cross([0.,0.,.1],actions[:3])
        np.testing.assert_allclose(base,-np.r_[force,moment],rtol=1e-9,atol=1e-10)


@pytest.mark.parametrize("values",[(.1,80.,210000000.,.3),(0.,50.,210000000.,.3),
                                   (.1,50.,float("inf"),.3),(.1,50.,210000000.,.5)])
def test_unsupported_geometry_or_material_fails_closed(values):
    with pytest.raises(ValueError,match="ROOF_LINK_FLEXIBILITY"):
        circular_end_flexibility(*values)
