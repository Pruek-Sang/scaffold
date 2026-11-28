"""Automatic shell producer: actual geometry, no inherited stiffness."""
from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from app.services.calculators.roof_receiver_geometry import shell_geometry
from app.services.calculators.roof_shell_matrix_producer import shell_request


def fixture():
    faces = [
        {"member_id": mid, "end": "start", "corners_mm": [[x,y,z] for y,z in product((-50.,50.), repeat=2)]}
        for mid,x in (("A",-50.),("B",50.))
    ]
    origin = [0.,0.,0.]
    vertices = np.vstack([f["corners_mm"] for f in faces])
    volume, center, _ = shell_geometry(vertices, 20.)
    raw = {
        "all_receiver_hubs": {"by_node": {"N0": {"point_mm":origin, "wall_thickness_mm":20., "receiving_faces":faces}}},
        "connection_end_details": [{"member_id":m,"point_mm":origin,"toward_mm":[x,0.,0.],
                                    "fillet_weld_group":{"geometry":"unit control"}}
                                   for m,x in (("A",-100.),("B",100.))],
        "joint_self_weight": {"joints": [{"node_id":"N0","components":[{"id":"N0:net-miter-hub",
                              "volume_mm3":volume,"centroid_mm":center.tolist(),"density_kn_m3":77.}]}]},
        "members": [{"member_id":m,"material":"S355","E_mpa":210000.,"nu":.3} for m in ("A","B")],
    }
    old_row={"node_id":"N0","port_names":["N0:B","N0:A"],"points_mm":[[50.,0.,0.],[-50.,0.,0.]],
             "mesh_size_mm":40.,"K_n_mm":"old forbidden","gravity_n":"old forbidden"}
    return raw,old_row


def test_exact_geometry_only_worker_request():
    raw,old=fixture()
    saved=deepcopy((raw,old))
    request=shell_request(raw,old,"N0")
    assert request["volume_mm3"]==pytest.approx(100.**3-60.**3)
    assert request["centroid_mm"]==pytest.approx([0.,0.,0.])
    assert [p["name"] for p in request["ports"]]==old["port_names"]
    assert [p["face_mm"] for p in request["ports"]]==old["points_mm"]
    assert request["thickness_mm"]==20.
    assert request["mesh_size_mm"]==40.
    assert "K_n_mm" not in request and "gravity_n" not in request
    assert (raw,old)==saved


@pytest.mark.parametrize("defect",["bearing","missing_port","stale_position","stale_volume","stale_centroid",
                                    "mixed_material","duplicate_detail","wrong_node","duplicate_face"])
def test_invalid_actual_geometry_never_enters_worker(defect):
    raw,old=fixture()
    if defect=="bearing":
        old["port_names"][0]="N0:SHAFT"
    elif defect=="missing_port":
        old["port_names"].pop()
    elif defect=="stale_position":
        old["points_mm"][0][0]+=1.
    elif defect=="stale_volume":
        raw["joint_self_weight"]["joints"][0]["components"][0]["volume_mm3"]+=1.
    elif defect=="stale_centroid":
        raw["joint_self_weight"]["joints"][0]["components"][0]["centroid_mm"][0]+=1.
    elif defect=="mixed_material":
        raw["members"][0]["E_mpa"]=200000.
    elif defect=="duplicate_detail":
        raw["connection_end_details"].append(deepcopy(raw["connection_end_details"][0]))
    elif defect=="wrong_node":
        old["node_id"]="other"
    else:
        raw["all_receiver_hubs"]["by_node"]["N0"]["receiving_faces"].append(
            deepcopy(raw["all_receiver_hubs"]["by_node"]["N0"]["receiving_faces"][0]))
    with pytest.raises(ValueError,match="ROOF_SHELL_MATRIX_PRODUCER"):
        shell_request(raw,old,"N0")
