"""Algebraic controls, not a substitute for actual joint resistance evidence."""
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators.roof_multiport_reanalysis import (
    SCHEMA,
    physical_source_digest,
    rebind_lower_stack_resize,
    rigid_ports,
    validate_port,
)
from scipy.linalg import null_space


def source():
    expected={"N0000:A":[-100.,0.,0.],"N0000:B":[100.,0.,0.]}
    p=np.asarray(list(expected.values()))
    q=rigid_ports(p)
    z=null_space(q.T)
    k=z@np.diag(np.arange(1.,7.)*100000.)@z.T
    g=np.tile([0.,0.,-500.,0.,0.,0.],2)
    return {"node_id":"N0000","port_names":list(expected),"points_mm":p.tolist(),
            "K_n_mm":k.tolist(),"gravity_n":g.tolist(),"mesh_size_mm":40.,
            "minimum_sicn":.2},expected


def test_rigid_modes_work_conjugacy_and_gravity():
    row,expected=source()
    k,g,q=validate_port(row,expected,[0.,0.,0.],1000.,[0.,0.,0.])
    np.testing.assert_allclose(k@q,0.,atol=1e-8)
    np.testing.assert_allclose(q.T@g,[0.,0.,-1000.,0.,0.,0.],atol=1e-8)
    assert np.linalg.matrix_rank(k,tol=1e-6)==6
    p=np.array([[10.,20.,30.]])
    rot=np.array([.01,.02,.03])
    q=rigid_ports(p)
    np.testing.assert_allclose((q@np.r_[np.zeros(3),rot*100.])[:3],np.cross(rot,p[0]),atol=1e-10)


@pytest.mark.parametrize("defect,pattern",[
    ("missing","incident end"),("duplicate","incident end"),("position","port position"),
    ("symmetry","reciprocal"),("rigid","rigid motions"),("negative","positive definite"),
    ("gravity","gravity differs"),("nonfinite","finite bounded matrix"),("mesh","mesh metadata"),
])
def test_rejects_incompatible_matrix_source(defect,pattern):
    row,expected=source()
    if defect=="missing":
        row["port_names"].pop()
    elif defect=="duplicate":
        row["port_names"][1]=row["port_names"][0]
    elif defect=="position":
        row["points_mm"][0][0]+=1.
    elif defect=="symmetry":
        row["K_n_mm"][0][1]+=10.
    elif defect=="rigid":
        row["K_n_mm"][0][0]+=10.
    elif defect=="negative":
        row["K_n_mm"]=(-np.asarray(row["K_n_mm"])).tolist()
    elif defect=="gravity":
        row["gravity_n"][2]+=1.
    elif defect=="nonfinite":
        row["K_n_mm"][0][0]=float("nan")
    else:
        row["minimum_sicn"]=0.
    with pytest.raises(ValueError,match=pattern):
        validate_port(row,expected,[0.,0.,0.],1000.,[0.,0.,0.])


def test_matrix_binding_rejects_physical_change_not_outer_profile_digest():
    raw={"structure_layout_sha256":"old","bearing_source_sha256":"old",
         "members":[{"E":210000.}],"section_fit":{"cut":50.},"supports":[{"diameter":90.}],
         "load_combinations":{"G":1.}}
    changed=deepcopy(raw)
    changed.update(structure_layout_sha256="new",bearing_source_sha256="new",
                   multiport_joint_stiffness={"rows":[]})
    assert physical_source_digest(changed)==physical_source_digest(raw)
    changed["supports"][0]["diameter"]=85.
    assert physical_source_digest(changed)!=physical_source_digest(raw)
    changed=deepcopy(raw);changed["section_fit"]["cut"]=51.
    assert physical_source_digest(changed)!=physical_source_digest(raw)
    changed=deepcopy(raw);changed["load_combinations"]["G"]=1.1
    assert physical_source_digest(changed)!=physical_source_digest(raw)

def stack_source():
    row, _ = source()
    upper = {"column_id": "U", "floor_id": "F1", "point_mm": [500., 500., 3000.],
             "width_mm": 575., "depth_mm": 575., "height_mm": 2700.}
    lower = {"column_id": "L", "floor_id": "F0", "point_mm": [500., 500., 0.],
             "width_mm": 350., "depth_mm": 350., "height_mm": 3000.}
    raw = {"structure_layout_sha256": "old", "bearing_source_sha256": "old",
           "members": [{"E": 210000.}], "section_fit": {"cut": 50.},
           "supports": [{"diameter": 90.}], "load_combinations": {"G": 1.},
           "coupled_plate_contacts": {"schema": "scaffold.roof_coupled_plate_contacts/3",
                                      "support_stack": {"E": 30000.},
                                      "column_stacks": {"B": [upper, lower]}}}
    decl = {"schema": SCHEMA, "basis_ref": "diagnostic matrix", "rows": [row],
            "physical_source_sha256": physical_source_digest(raw)}
    new = deepcopy(raw)
    new.update(structure_layout_sha256="new", bearing_source_sha256="new")
    new["coupled_plate_contacts"]["column_stacks"]["B"][1].update(width_mm=575., depth_mm=575.)
    return raw, new, decl


def test_lower_stack_resize_rebinds_only_identical_local_matrix():
    raw, new, decl = stack_source()
    inputs = deepcopy((raw, new, decl))
    result = rebind_lower_stack_resize(raw, new, decl)
    assert (raw, new, decl) == inputs
    assert result["physical_source_sha256"] == physical_source_digest(new)
    assert result["physical_source_sha256"] != decl["physical_source_sha256"]
    assert result["rows"] == decl["rows"] and result["rows"] is not decl["rows"]


@pytest.mark.parametrize("defect", ["stale", "upper", "shift", "height", "load",
                                    "cut", "shaft", "material", "smaller", "no_change",
                                    "rectangular", "missing", "rating"])
def test_lower_stack_resize_rejects_incompatible_source(defect):
    raw, new, decl = stack_source()
    chain = new["coupled_plate_contacts"]["column_stacks"]["B"]
    if defect == "stale":
        decl["physical_source_sha256"] = "stale"
    elif defect == "upper":
        chain[0].update(width_mm=600., depth_mm=600.)
    elif defect == "shift":
        chain[1]["point_mm"][0] += 1.
    elif defect == "height":
        chain[1]["height_mm"] += 1.
    elif defect == "load":
        new["load_combinations"]["G"] = 1.1
    elif defect == "cut":
        new["section_fit"]["cut"] += 1.
    elif defect == "shaft":
        new["supports"][0]["diameter"] += 1.
    elif defect == "material":
        new["coupled_plate_contacts"]["support_stack"]["E"] = 40000.
    elif defect == "smaller":
        chain[1].update(width_mm=300., depth_mm=300.)
    elif defect == "no_change":
        chain[1].update(width_mm=350., depth_mm=350.)
    elif defect == "rectangular":
        chain[1]["depth_mm"] = 600.
    elif defect == "missing":
        chain.pop()
    else:
        new["joint_assessment"] = "unrelated rating"
    with pytest.raises(ValueError, match="ROOF_MULTIPORT_REPLAY"):
        rebind_lower_stack_resize(raw, new, decl)
