"""Numerical profile refinement controls; no fabricated physical acceptance."""
from copy import deepcopy

import pytest

from app.services.calculators import roof_framing_draft as draft
from app.services.calculators import roof_shell_matrix_producer as producer
from app.services.calculators.roof_support_resize import prepare_contact_mesh_refinement
from tests.unit.test_phase28i_contact_embedment_resize import seed_profile, seat
from tests.unit.test_phase28i_roof_embedded_plate_fem import plate_basis


def seed():
    p=seed_profile()
    for row in p["gravity_analysis"]["assembly_seats_by_roof"]["R"].values():
        row["anchor_calculation"]["flexible_plate"]=plate_basis()
    return p


def test_mesh_only_candidate_reuses_exact_receiver_requests(monkeypatch):
    p=seed()
    old=deepcopy(p)
    raw={k:{} for k in ("load_cases","load_combinations","roof_normal_pressure_transfer",
                        "members","connection_end_details","coupled_plate_contacts",
                        "joint_self_weight","physical_member_self_weight")}
    raw["multiport_joint_stiffness"]={"rows":["control"]}
    def propose(snapshot, profile):
        return {"ancillary_geometry":{"roof_planes":[{"id":"R","properties":{"frame_analysis":deepcopy(raw)}}]}}
    def bind(snapshot, source, candidate, worker):
        assert source==old
        g=candidate["gravity_analysis"]
        assert "multiport_joint_stiffness_by_roof" not in g
        assert "multiport_qualification_catalog" not in g
        with pytest.raises(ValueError,match="changed local receiver geometry"):
            worker({})
        g["multiport_joint_stiffness_by_roof"]=deepcopy(source["gravity_analysis"]["multiport_joint_stiffness_by_roof"])
        g["multiport_qualification_catalog"]=[]
        return candidate, {"R":[]}
    monkeypatch.setattr(draft,"propose_roof_framing",propose)
    monkeypatch.setattr(producer,"prepare_changed_receiver_profile",bind)
    result=prepare_contact_mesh_refinement({},p,[10,4])
    assert p==old
    assert result["profile_id"].endswith("--PLATE-MESH-10-4")
    for cid,v in result["gravity_analysis"]["assembly_seats_by_roof"]["R"].items():
        expected=deepcopy(p["gravity_analysis"]["assembly_seats_by_roof"]["R"][cid])
        expected["anchor_calculation"]["flexible_plate"]["mesh_levels"]=[[8,3],[10,4]]
        assert v==expected


@pytest.mark.parametrize("level",[[8,4],[10,3],[9,4],[18,4],[10,5],None])
def test_invalid_refinement_fails(level):
    with pytest.raises(ValueError,match="mesh levels"):
        prepare_contact_mesh_refinement({},seed(),level)


def test_reject_stale_or_incomplete_inputs():
    p=seed()
    p["gravity_analysis"]["multiport_qualification_catalog"]=["f"*64]
    with pytest.raises(ValueError):
        prepare_contact_mesh_refinement({},p,[10,4])
    p=seed()
    seat(p)["anchor_calculation"]["flexible_plate"]["steel_E_mpa"]=0.
    with pytest.raises(ValueError,match="steel_E"):
        prepare_contact_mesh_refinement({},p,[10,4])
