"""Numerical controls for the optional solid-plate contact model."""
from copy import deepcopy
import json
import math

import numpy as np
import pytest
from shapely.geometry import box

from app.services.calculators.roof_embedded_plate_fem import (
    SCHEMA, _Plate, _assembled_plate, validate_plate_basis,
)


def plate_basis():
    return {
        "schema": SCHEMA, "basis_ref": "Declared comparison springs, not product properties",
        "steel_E_mpa": 210000., "steel_nu": .3, "steel_fy_mpa": 345.,
        "gamma_m0": 1., "steel_density_kn_m3": 77.,
        "concrete_normal_n_mm3": 30000./101.,
        "anchor_axial_n_mm": 200000.*math.pi*25./101.,
        "anchor_shear_n_mm": 200000./2.6*math.pi*25./101.,
        "mesh_levels": [[6,2],[8,3]],
    }


XY=np.array([[-33.,-33.],[-33.,33.],[33.,-33.],[33.,33.]])


def test_uniform_compression_exact_elastic_block_on_springs():
    b=plate_basis()
    # Independent uniaxial exact solution for the implementation's nu=0
    # material limit. The public engineering domain remains narrower.
    b["steel_nu"]=0.
    model=_Plate(75.,20.,XY,50.,9.,b,[6,2])
    model.top_load,model.patch_area=model._top_operator(box(-75.,-75.,75.,75.))
    r=model.solve({"force_kn":[0.,0.,-45.],"moment_knm":[0.,0.,0.]},0.)
    assert r["concrete_compression_kn"]==pytest.approx(45.,abs=1e-7)
    assert r["peak_concrete_compression_mpa"]==pytest.approx(2.,abs=1e-7)
    assert r["anchor_tensions_kn"]==pytest.approx([0.]*4,abs=1e-8)
    assert r["plate_elastic_vm_corner_bound_mpa"]==pytest.approx(2.,abs=1e-7)
    expected=-2./b["concrete_normal_n_mm3"]-2.*20./b["steel_E_mpa"]
    assert r["top_work_conjugate_motion_mm_rad"][2]==pytest.approx(expected,abs=1e-9)
    assert r["bottom_plane_deviation_mm"]<1e-9
    assert max(abs(v) for v in r["support_residual_n_nmm"])<.01
    assert not r["capacity_approval"]


def test_actual_ring_traction_symmetry_combined_action_and_plate_weight():
    b=plate_basis()
    model=_Plate(75.,20.,XY,50.,9.,b,[8,3])
    assert model.patch_area==pytest.approx(
        64*math.sin(2*math.pi/64)/2*((25.+9.*math.sqrt(2))**2-25.**2))
    a=model.solve({"force_kn":[0.,0.,12.],"moment_knm":[0.,0.,0.]},1.35)
    assert a["plate_weight_kn"]==pytest.approx(.15*.15*.02*77.)
    assert max(a["anchor_tensions_kn"])-min(a["anchor_tensions_kn"])<1e-8
    assert sum(a["anchor_tensions_kn"])-a["concrete_compression_kn"]==pytest.approx(
        12.-1.35*a["plate_weight_kn"],abs=1e-7)
    r=model.solve({"force_kn":[3.,-5.,8.],"moment_knm":[.25,-.5,.1]},1.)
    t=model.solve({"force_kn":[-3.,5.,8.],"moment_knm":[-.25,.5,.1]},1.)
    assert r["anchor_tensions_kn"]==pytest.approx(t["anchor_tensions_kn"][::-1],abs=1e-7)
    np.testing.assert_allclose(r["anchor_shears_kn"],-np.asarray(t["anchor_shears_kn"][::-1]),atol=1e-7,rtol=0)
    assert r["plate_elastic_vm_corner_bound_mpa"]==pytest.approx(t["plate_elastic_vm_corner_bound_mpa"],rel=1e-7)
    assert max(abs(v) for v in r["support_residual_n_nmm"])<.01
    assert r["bottom_plane_deviation_mm"]>0.
    assert not r["capacity_approval"]


@pytest.mark.parametrize("key,value", [
    ("steel_fy_mpa",True),("steel_E_mpa",float("inf")),
    ("concrete_normal_n_mm3",0.),("anchor_shear_n_mm",float("nan")),
    ("mesh_levels",[[6,2],[8,2]]),("mesh_levels",[[6,2],[18,3]]),
    ("mesh_levels",[[7,2],[8,3]]),("basis_ref",""),
])
def test_invalid_plate_basis_is_rejected(key,value):
    b=deepcopy(plate_basis())
    b[key]=value
    with pytest.raises(ValueError,match="ROOF_PLATE_CONTACT"):
        validate_plate_basis(b)


def test_cached_geometry_never_reuses_displacement_or_contact_state():
    basis=plate_basis()
    args=(75.,20.,tuple(tuple(row) for row in XY),50.,9.,
          json.dumps(basis,sort_keys=True),(6,2))
    model=_assembled_plate(*args)
    compression={"force_kn":[0.,0.,-45.],"moment_knm":[.25,-.25,0.]}
    uplift={"force_kn":[3.,-5.,12.],"moment_knm":[.1,-.2,.1]}
    first=model.solve(compression,1.)
    assert _assembled_plate(*args) is model
    model.solve(uplift,0.)
    assert model.solve(compression,1.)==first
    fresh=_Plate(75.,20.,XY,50.,9.,basis,[6,2])
    assert fresh.solve(compression,1.)==first
