"""Shared civil formula verification. No construction or whole-joint approval."""
import math

import numpy as np
import pytest

from app.services.calculators.civil import (
    annular_fillet_weld_check,
    circular_section_elastic_check,
    ec2_headed_anchor_splitting_area,
    ec2_rebar_anchorage,
    ec2_rebar_crack_width,
    ec1_net_surface_pressure,
    steel_von_mises_mpa,
)


def test_round_section_pure_actions_and_shear_bound():
    d, fy = 50., 335.
    a, i = math.pi*d*d/4, math.pi*d**4/64
    def check(w):
        return circular_section_elastic_check(d, fy, 1., .3, w)
    assert check([0.,0.,a*fy/1000,0.,0.,0.])["utilization_upper_bound"] == pytest.approx(1.)
    assert check([0.,0.,0.,i*fy/(d/2)/1e6,0.,0.])["utilization_upper_bound"] == pytest.approx(1.)
    assert check([0.,0.,0.,0.,0.,2*i*fy/(d/2)/math.sqrt(3)/1e6])["utilization_upper_bound"] == pytest.approx(1.)
    # Independent full elastic disk shear/normal fields. The beam bound
    # must dominate every sampled simultaneous stress, not just 4V/3A.
    for w in ([3.,-5.,91.,1.2,-2.1,.4], [-5.,1.,-12.,-.3,.2,-1.1]):
        r = check(w)
        x, y = np.meshgrid(np.linspace(-d/2,d/2,121), np.linspace(-d/2,d/2,121))
        mask = x*x+y*y <= (d/2)**2
        x,y=x[mask],y[mask]
        fx,fy_,fz,mx,my,mz = np.asarray(w)*np.array([1e3]*3+[1e6]*3)
        nu=.3
        sig=fz/a+(mx*y-my*x)/i
        tx=((3+2*nu)*((d/2)**2-x*x)-(1-2*nu)*y*y)*fx/(8*(1+nu)*i) - (
            (1+2*nu)*fy_*x*y/(4*(1+nu)*i))+(-mz*y/(2*i))
        ty=((3+2*nu)*((d/2)**2-y*y)-(1-2*nu)*x*x)*fy_/(8*(1+nu)*i) - (
            (1+2*nu)*fx*x*y/(4*(1+nu)*i))+(mz*x/(2*i))
        assert np.sqrt(sig**2+3*(tx**2+ty**2)).max() <= r["von_mises_upper_mpa"]+1e-9
        assert not r["capacity_approval"]
    assert steel_von_mises_mpa([80.,80.,80.,0.,0.,0.]) == 0.
    assert steel_von_mises_mpa([100.,0.,0.,30.,0.,0.]) == pytest.approx(math.sqrt(12700.))


def test_annular_weld_full_signed_wrench_and_required_throat():
    r=25.
    w=[3.,-5.,91.,1.2,-2.1,.4]
    report=annular_fillet_weld_check(2*r,9.,470.,.9,1.25,w)
    a=2*math.pi*r*9
    i=a*r*r/2
    angle=np.linspace(0,2*math.pi,10001)
    x,y=r*np.cos(angle),r*np.sin(angle)
    fx,fy,fz,mx,my,mz=np.asarray(w)*np.array([1e3]*3+[1e6]*3)
    t=np.stack((fx/a-mz*y/(2*i),fy/a+mz*x/(2*i),fz/a+(mx*y-my*x)/i),axis=1)
    assert np.linalg.norm(t,axis=1).max()<=report["traction_upper_mpa"]+1e-9
    assert report["required_throat_mm"] == pytest.approx(max(3.,9*report["utilization_upper_bound"]))
    assert annular_fillet_weld_check(50,9,470,.9,1.25,[0.,0.,1000.,0.,0.,0.])["within_bound"] is False
    assert not report["capacity_approval"]


def test_ec2_headed_splitting_rebar_and_anchorage():
    assert ec2_headed_anchor_splitting_area(20.,400.,1.15)==pytest.approx(28.75)
    # EN 1992-1-1 8.4, D10, fctd 1.2 MPa, poor bond,
    # no beneficial anchorage coefficients (all alpha=1).
    r=ec2_rebar_anchorage(10.,400/1.15,1.2,.7,500.)
    assert r["fbd_mpa"]==pytest.approx(1.89)
    assert r["required_length_mm"]==pytest.approx(460.087416609)
    assert r["within_length"]
    assert not ec2_rebar_anchorage(10.,400/1.15,1.2,.7,450.)["within_length"]
    assert not r["capacity_approval"]


def test_ec2_crack_width_close_spacing_and_strain_floor():
    # EN 1992-1-1 7.3.4; deliberately simple hand check with rho=.01.
    r=ec2_rebar_crack_width(200.,200000.,30000.,2.6,100.,10000.,10.,25.,100.,.4,.8,1.,.3)
    assert r["rho_eff"]==pytest.approx(.01)
    assert r["maximum_crack_spacing_mm"]==pytest.approx(425.)
    assert r["mean_strain_difference"]==pytest.approx(.0006)
    assert r["crack_width_mm"]==pytest.approx(.255)
    assert r["within_limit"]
    assert not ec2_rebar_crack_width(300.,200000.,30000.,2.6,100.,10000.,10.,25.,100.,.4,.8,1.,.3)["within_limit"]
    with pytest.raises(ValueError,match="spacing"):
        ec2_rebar_crack_width(200.,200000.,30000.,2.6,100.,10000.,10.,25.,151.,.4,.8,1.,.3)
    assert not r["capacity_approval"]


def test_ec1_opposite_surface_signs():
    assert ec1_net_surface_pressure(1.2,-.8,.8,.2)==pytest.approx(1.12)
    assert ec1_net_surface_pressure(1.2,.7,.8,-.3)==pytest.approx(-1.08)
    assert ec1_net_surface_pressure(1.,.4,1.,.4)==0.


@pytest.mark.parametrize("bad", [float("nan"),float("inf"),True,0.,-1.])
def test_invalid_round_diameter(bad):
    with pytest.raises(ValueError):
        circular_section_elastic_check(bad,335.,1.,.3,[0.]*6)
