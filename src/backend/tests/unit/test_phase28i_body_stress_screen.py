"""Body stress screen and failure-driven deterministic resize controls."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_body_stress_screen import (
    next_shell_option,
    screen_body_stresses,
    stress_receipt,
)
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)


def fixture():
    raw={"roof_plane_id":"R","all_receiver_hubs":{"by_node":{n:{"wall_thickness_mm":12.}
         for n in ("A","B","C")}},"load_combinations":{"G":{},"W":{}}}
    raw["multiport_joint_stiffness"]={"physical_source_sha256":physical_source_digest(raw),"rows":[]}
    physical={"source_sha256":digest(raw["multiport_joint_stiffness"]),"joint_actions":{n:{"G":{},"W":{}} for n in ("A","B","C")},
              "ports_by_node":{"A":["A:m"],"B":["B:m"],"C":["C:m","C:SHAFT"]}}
    rows=[{"node_id":n,"cases":["G","W"],"peak_vm_mpa":s,"mesh_size_mm":40.,"minimum_sicn":.2}
          for n,s in (("A",[100.,350.]),("B",[1.,2.]),("C",[10.,20.]))]
    return raw,physical,rows


def receipt(raw,physical,rows):
    return stress_receipt(raw,physical,rows,producer_ref="synthetic arithmetic control, not approval")


def test_next_size_from_failed_body_only():
    raw,physical,rows=fixture()
    result=next_shell_option(raw,physical,receipt(raw,physical,rows),trial_limit_mpa=315.,
                             catalog_mm=[24.,20.,12.])
    assert result["status"]=="resize_required"
    assert result["sizes_by_roof"]=={"R":{"A":20.}}
    assert result["screen"]["counts"]=={"pass":2,"fail":1,"incomplete":0}
    assert not result["capacity_approval"]


@pytest.mark.parametrize("defect",["missing","nonfinite","missing_case","wrong_quality","solid_fail","exhausted"])
def test_incomplete_or_unresizable_stops(defect):
    raw,physical,rows=fixture()
    catalog=[12.,20.]
    if defect=="missing":
        rows.pop(1)
    elif defect=="nonfinite":
        rows[1]["peak_vm_mpa"][0]=float("nan")
    elif defect=="missing_case":
        rows[1]["cases"]=["G","G"]
    elif defect=="wrong_quality":
        rows[1]["minimum_sicn"]=0.
    elif defect=="solid_fail":
        rows[2]["peak_vm_mpa"][1]=400.
    else:
        catalog=[6.,12.]
    result=next_shell_option(raw,physical,receipt(raw,physical,rows),trial_limit_mpa=315.,catalog_mm=catalog)
    assert result["status"]=="blocked" and not result["sizes_by_roof"]


@pytest.mark.parametrize("defect",["source","response","duplicate","unknown"])
def test_stale_or_ambiguous_evidence_rejected(defect):
    raw,physical,rows=fixture()
    r=receipt(raw,physical,rows)
    if defect=="source":
        raw["load_combinations"]["G"]["SELF_WEIGHT"]=1.
    elif defect=="response":
        physical["joint_actions"]["A"]["G"]["changed"]=True
    elif defect=="duplicate":
        r["rows"].append(deepcopy(rows[0]))
    else:
        r["rows"][0]["node_id"]="other"
    with pytest.raises(ValueError,match="ROOF_BODY_STRESS_SCREEN"):
        screen_body_stresses(raw,physical,r,trial_limit_mpa=315.)


def test_pass_does_not_resize():
    raw,physical,rows=fixture()
    rows[0]["peak_vm_mpa"][1]=315.
    result=next_shell_option(raw,physical,receipt(raw,physical,rows),trial_limit_mpa=315.,catalog_mm=[20.])
    assert result["status"]=="within_trial" and not result["sizes_by_roof"]
    assert result["screen"]["all_within_trial_limit"] and not result["capacity_approval"]


def test_new_receipt_cannot_rebind_stale_matrix_response():
    raw,physical,rows=fixture()
    raw["multiport_joint_stiffness"]["rows"].append({"changed":True})
    with pytest.raises(ValueError,match="exact current matrix"):
        receipt(raw,physical,rows)


def test_matrix_changes_invalidate_stress_screen_even_if_response_rebound():
    raw,physical,rows=fixture()
    r=receipt(raw,physical,rows)
    raw["multiport_joint_stiffness"]["rows"].append({"changed":True})
    physical["source_sha256"]=digest(raw["multiport_joint_stiffness"])
    with pytest.raises(ValueError,match="exact current source"):
        screen_body_stresses(raw,physical,r,trial_limit_mpa=315.)


def test_receipt_preserves_original_rows():
    raw,physical,rows=fixture()
    r=receipt(raw,physical,rows)
    rows[0]["peak_vm_mpa"][1]=1.
    result=screen_body_stresses(raw,physical,r,trial_limit_mpa=315.)
    assert result["items"]["A"]["status"]=="FAIL"
