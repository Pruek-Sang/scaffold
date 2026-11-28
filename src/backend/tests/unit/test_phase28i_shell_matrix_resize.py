"""Physical shell enlargement and exact changed-body stiffness binding."""
from copy import deepcopy
from itertools import product

import numpy as np
import pytest
from app.services.calculators.roof_multiport_reanalysis import (
    SCHEMA,
    bind_resized_shell_matrices,
    physical_source_digest,
    rigid_ports,
)
from app.services.calculators.roof_receiver_geometry import (
    resize_receiver_shells,
    shell_geometry,
)
from scipy.linalg import null_space


def fixture():
    points = np.array(list(product((-50., 50.), repeat=3)))
    nid = "N0"
    faces = [{"corners_mm": points[:4].tolist()}, {"corners_mm": points[4:].tolist()}]
    row = {"point_mm": [0., 0., 0.], "wall_thickness_mm": 12., "receiving_faces": faces}
    volume, centroid, _ = shell_geometry(points, 12.)
    component = {"id": nid+":net-miter-hub", "volume_mm3": volume, "centroid_mm": centroid.tolist(),
                 "density_kn_m3": 77., "load_application": {"kind": "joint_axis"}}
    ledger = {"schema": "scaffold.roof_joint_self_weight/2",
              "joints": [{"node_id": nid, "components": [component]}]}
    receiver = {"schema": "scaffold.roof_all_receiver_hubs/1",
                "by_node": {nid: row}, "steel_density_kn_m3": 77.}
    g = {"all_receiver_hubs_by_roof": {"R": receiver},
         "assembly_seats_by_roof": {"R": {}},
         "joint_self_weight_by_roof": {"R": ledger}}
    profile = {"gravity_analysis": g}
    def frame(p):
        q = p["gravity_analysis"]
        return {"all_receiver_hubs": deepcopy(q["all_receiver_hubs_by_roof"]["R"]),
                "joint_self_weight": deepcopy(q["joint_self_weight_by_roof"]["R"]),
                "load_combinations": {"G": {"SELF_WEIGHT": 1.}}}
    def matrix(f, multiplier):
        pos = [[-50., 0., 0.], [50., 0., 0.]]
        q = rigid_ports(np.array(pos))
        z = null_space(q.T)
        k = z@np.diag(np.arange(1., 7.)*1e5*multiplier)@z.T
        c = f["joint_self_weight"]["joints"][0]["components"][0]
        w = c["volume_mm3"]*77./1e6
        return {"node_id": nid, "port_names": ["N0:A", "N0:B"], "points_mm": pos,
                "K_n_mm": k.tolist(), "gravity_n": [0., 0., -w/2., 0., 0., 0.]*2,
                "mesh_size_mm": 20., "minimum_sicn": .2}
    original = frame(profile)
    new_profile = resize_receiver_shells(profile, {"R": {"N0": 20.}})
    candidate = frame(new_profile)
    declaration = {"schema": SCHEMA, "basis_ref": "algebraic control only",
                   "physical_source_sha256": physical_source_digest(original),
                   "rows": [matrix(original, 1.)]}
    replacement = {"schema": "scaffold.roof_shell_matrix_replacement/1",
                   "physical_source_sha256": physical_source_digest(candidate),
                   "rows": [matrix(candidate, 2.)]}
    return profile, new_profile, original, candidate, declaration, replacement


def test_resize_recomputes_exact_shell_volume_and_keeps_input():
    p, n, a, b, d, r = fixture()
    saved = deepcopy((a, b, d, r))
    for profile, thickness in ((p, 12.), (n, 20.)):
        g = profile["gravity_analysis"]
        v = g["joint_self_weight_by_roof"]["R"]["joints"][0]["components"][0]["volume_mm3"]
        assert v == pytest.approx(100.**3-(100.-2.*thickness)**3)
    result = bind_resized_shell_matrices(a, b, d, r)
    assert (a, b, d, r) == saved
    assert result["physical_source_sha256"] == physical_source_digest(b)
    assert result["rows"] == r["rows"] and result["rows"] is not r["rows"]


@pytest.mark.parametrize("defect", ["old_digest", "new_digest", "missing", "stale_matrix",
                                    "stale_gravity", "position", "load", "material", "bearing"])
def test_reject_unsafe_resize_rebinding(defect):
    _, _, a, b, d, r = fixture()
    if defect == "old_digest":
        d["physical_source_sha256"] = "old"
    elif defect == "new_digest":
        r["physical_source_sha256"] = "old"
    elif defect == "missing":
        r["rows"] = []
    elif defect == "stale_matrix":
        r["rows"][0]["K_n_mm"] = d["rows"][0]["K_n_mm"]
    elif defect == "stale_gravity":
        r["rows"][0]["gravity_n"] = d["rows"][0]["gravity_n"]
    elif defect == "position":
        r["rows"][0]["points_mm"][0][0] += 1.
    elif defect == "load":
        b["load_combinations"]["G"]["SELF_WEIGHT"] = 2.
    elif defect == "material":
        b["joint_self_weight"]["joints"][0]["components"][0]["density_kn_m3"] = 78.
    else:
        d["rows"][0]["port_names"][0] = "N0:SHAFT"
    if defect != "new_digest":
        r["physical_source_sha256"] = physical_source_digest(b)
    with pytest.raises(ValueError, match="ROOF_MULTIPORT_REPLAY"):
        bind_resized_shell_matrices(a, b, d, r)


@pytest.mark.parametrize("value", [6., 12., 31.])
def test_reject_unsupported_shell_size(value):
    p, *_ = fixture()
    with pytest.raises(ValueError, match="ROOF_RECEIVER_GEOMETRY"):
        resize_receiver_shells(p, {"R": {"N0": value}})
