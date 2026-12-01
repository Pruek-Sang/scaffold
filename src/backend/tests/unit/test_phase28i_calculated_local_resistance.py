"""Independent mechanics and domain checks for calculated local resistance."""
from copy import deepcopy
from math import pi, sqrt

import pytest

from app.services.calculators.civil import (
    circular_section_elastic_check,
    circular_shaft_compression_buckling_check,
)
from app.services.calculators.roof_calculated_local_resistance import (
    BASIS,
    SCHEMA,
    parent_wall_resistance,
    shaft_resistance,
    validate_policy,
)


def shaft(le=600., n=100., mx=1.):
    d,E,fy,nu=90.,210000.,315.,.3
    decl={"schema":"scaffold.roof_vertical_bearing_link/4","diameter_mm":d,"E_mpa":E,"nu":nu,
          "strength_basis":{"fy_mpa":fy,"gamma_m0":1.},
          "stability_basis":{"basis_ref":"declared QA length","effective_length_mm":le,"gamma_m1":1.}}
    a=[0.,0.,n,mx,0.,0.]
    b=[0.,0.,-n,-mx,0.,0.]
    row={k:{"action_kn_knm":w,"section":circular_section_elastic_check(d,fy,1.,nu,w)}
         for k,w in (("upper",a),("lower",b))}
    row["shaft_buckling_check"]={**circular_shaft_compression_buckling_check(d,300.,le,E,fy,1.,n),
                                 "basis_ref":"declared QA length"}
    return decl,{"U":row}


def test_solid_round_nominal_section_and_ec3_exemption():
    decl,rows=shaft()
    r=shaft_resistance(decl,300.,rows)
    Ncr=pi*pi*210000.*(pi*90.**4/64.)/600.**2/1000.
    a=pi*90.**2/4.
    wel=pi*90.**3/32.
    assert r["status"]=="PASS"
    assert r["area_mm2"]==pytest.approx(a)
    assert r["elastic_section_modulus_mm3"]==pytest.approx(wel)
    assert r["cases"]["U"]["compression_to_euler"]==pytest.approx(100./Ncr)
    assert r["cases"]["U"]["section_utilization"]==pytest.approx((100000./a+1e6/wel)/315.)


def test_nonexempt_combined_case_not_accepted_by_separate_checks():
    decl,rows=shaft(le=2400.)
    r=shaft_resistance(decl,300.,rows)
    assert r["cases"]["U"]["local_axial_buckling_utilization"]<1.
    assert r["cases"]["U"]["section_utilization"]<1.
    assert r["status"]=="INCOMPLETE"
    decl,rows=shaft(mx=100.)
    assert shaft_resistance(decl,300.,rows)["status"]=="FAIL"


def test_shaft_rejects_stale_resistance():
    decl,rows=shaft()
    rows["U"]["shaft_buckling_check"]["euler_critical_kn"]*=10.
    with pytest.raises(ValueError,match="stability kernel differs"):
        shaft_resistance(decl,300.,rows)


def wall():
    # Independent square line group in plane x=0, four 100 mm lines,
    # throat area 1200 mm2, parent area 3200 mm2.
    points=[[0.,-50.,-50.],[0.,50.,-50.],[0.,50.,50.],[0.,-50.,50.]]
    weld={"schema":"scaffold.roof_connection_fillet_weld_report/2",
          "area_mm2":1200.,"centroid_mm":[0.,0.,0.],
          "inertia_mm4":[[4e6,0.,0.],[0.,2e6,0.],[0.,0.,2e6]],
          "effective_welds":[{"id":str(i),"points_mm":[p,points[(i+1)%4]],"length_mm":100.}
                             for i,p in enumerate(points)],
          "combinations":{"N":{},"V":{},"T":{},"M":{}}}
    detail={"fillet_weld_group":{"schema":"scaffold.roof_connection_fillet_welds/2",
             "wall_thickness_mm":8.,"throat_mm":3.,"material":"S355","profile_id":"R"}}
    member={"material":"S355","section":{"profile_id":"R"},
            "rhs_shear_basis":{"material":"S355","profile_id":"R","yield_mpa":355.,"gamma_m0":1.}}
    actions={"N":[32.,0.,0.,0.,0.,0.],"V":[0.,32.,0.,0.,0.,0.],
             "T":[0.,0.,0.,1.,0.,0.],"M":[0.,0.,0.,0.,1.,0.]}
    return detail,member,weld,actions


def test_parent_wall_force_and_moment_traction():
    detail,member,weld,actions=wall()
    r=parent_wall_resistance(detail,member,[0.,0.,0.],[1.,0.,0.],weld,actions)
    assert r["effective_parent_wall_area_mm2"]==pytest.approx(3200.)
    assert r["cases"]["N"]["von_mises_mpa"]==pytest.approx(10.)
    assert r["cases"]["V"]["von_mises_mpa"]==pytest.approx(10.*sqrt(3.))
    assert r["cases"]["T"]["von_mises_mpa"]==pytest.approx(sqrt(3.)*1e6/4e6*sqrt(2.)*50.*3./8.)
    assert r["cases"]["M"]["von_mises_mpa"]==pytest.approx(1e6/2e6*50.*3./8.)
    actions["N"][0]=32000.
    assert parent_wall_resistance(detail,member,[0.,0.,0.],[1.,0.,0.],weld,actions)["status"]=="FAIL"


@pytest.mark.parametrize("defect",["material","inertia","plane","case"])
def test_parent_wall_rejects_mismatched_inputs(defect):
    detail,member,weld,actions=wall()
    if defect=="material":
        detail["fillet_weld_group"]["material"]="S235"
    elif defect=="inertia":
        weld["inertia_mm4"][0][0]*=2.
    elif defect=="plane":
        weld["effective_welds"][0]["points_mm"][0]=[1.,-50.,-50.]
    else:
        actions.pop("N")
    with pytest.raises(ValueError,match="ROOF_LOCAL_INTERFACE_RESISTANCE"):
        parent_wall_resistance(detail,member,[0.,0.,0.],[1.,0.,0.],weld,actions)


def test_policy_cannot_relax_limit_or_promote():
    p={"schema":SCHEMA,"basis_ref":BASIS}
    validate_policy(p)
    with pytest.raises(ValueError,match="policy"):
        validate_policy({**deepcopy(p),"maximum_utilization":1.1})
