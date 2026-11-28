import math

import numpy as np
import pytest
from Pynite import FEModel3D, Analysis
from shapely.geometry import box

from app.services.calculators.roof_elastic_stability import critical_factor, _compression_matrix
from app.services.calculators.roof_embedded_plate_fem import _Plate
from tests.unit.test_phase28i_roof_embedded_plate_fem import plate_basis, XY


def test_energy_factor_exact_diagonal_and_threshold():
    k=np.diag([200.,100.,50.])
    g=np.diag([2.,10.,0.])
    r=critical_factor(k,g)
    assert r["elastic_critical_factor"]==pytest.approx(10.)
    assert r["within_nominal_first_order_threshold"]
    assert not critical_factor(k,g*1.001)["within_nominal_first_order_threshold"]
    assert critical_factor(k,np.zeros_like(k))["elastic_critical_factor"] is None


@pytest.mark.parametrize("k,g", [
    ([[1.,0.],[0.,0.]],[[1.,0.],[0.,0.]]),
    ([[1.,2.],[2.,1.]],[[1.,0.],[0.,1.]]),
    ([[1.,0.],[0.,1.]],[[-1.,0.],[0.,1.]]),
    ([[1.,1.],[0.,1.]],[[1.,0.],[0.,1.]]),
])
def test_invalid_energy_matrices(k,g):
    with pytest.raises(ValueError,match="ROOF_ELASTIC_STABILITY"):
        critical_factor(k,g)


def test_cantilever_euler_convergence_and_compression_sign():
    # Four beam elements, exact Euler limit for fixed/free cantilever.
    model=FEModel3D()
    e=210e6
    inertia=1e-5
    for i in range(5):
        model.add_node(str(i),i,0.,0.)
    model.add_material("steel",e,e/2.6,.3,77.)
    model.add_section("section",.01,inertia,inertia,2*inertia)
    for i in range(4):
        model.add_member(str(i),str(i),str(i+1),"steel","section")
    model.def_support("0",True,True,True,True,True,True)
    model.add_node_load("4","FX",-100.,case="C")
    model.add_node_load("4","FX",100.,case="T")
    model.add_load_combo("C",{"C":1.})
    model.add_load_combo("T",{"T":1.})
    model.analyze_linear(log=False)
    free,_,_=Analysis._partition_D(model)
    k=model.Ke("C",False,True,True).tocsr()[free][:,free].toarray()
    g,forces=_compression_matrix(model,"C")
    assert list(forces.values())==pytest.approx([100.]*4)
    r=critical_factor(k,g[np.ix_(free,free)])
    euler=math.pi**2*e*inertia/(4*4.**2)/100.
    assert r["elastic_critical_factor"]==pytest.approx(euler,rel=.002)
    g,forces=_compression_matrix(model,"T")
    assert not g.any()
    assert not any(forces.values())


def test_plate_tangent_exact_and_original_output_unchanged():
    b=plate_basis()
    b["steel_nu"]=0.
    p=_Plate(75.,20.,XY,50.,9.,b,[6,2])
    p.top_load,p.patch_area=p._top_operator(box(-75.,-75.,75.,75.))
    a={"force_kn":[0.,0.,-45.],"moment_knm":[0.,0.,0.]}
    old=p.solve(a,0.)
    new=p.solve(a,0.,include_tangent=True)
    c=np.array(new.pop("top_tangent_compliance_m_rad_per_kn_knm"))
    assert new==old
    assert c[2,2]==pytest.approx(
        (1./b["concrete_normal_n_mm3"]+20./b["steel_E_mpa"])/150.**2,rel=1e-7)
    np.testing.assert_allclose(c,c.T,atol=1e-12)
    assert np.linalg.eigvalsh(c)[0]>0.
