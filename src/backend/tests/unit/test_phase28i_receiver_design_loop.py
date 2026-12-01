"""Control flow only: actual mesh and frame checks are separate integration receipts."""
from copy import deepcopy

import pytest

from app.services.calculators import roof_receiver_design_loop as loop
from app.services.calculators.roof_multiport_reanalysis import digest


def test_iteration_rejects_wrong_frame_before_screening():
    with pytest.raises(ValueError,match="current physical input"):
        loop.evaluate_body_iteration({}, {"source_sha256":"stale"},[],{},
                                     producer_ref="control",trial_limit_mpa=315.,catalog_mm=[20.])


@pytest.mark.parametrize("max_rounds,first_status,expected_status,expected_rounds",[
    (1,"resize_required","round_limit_reached",1),
    (2,"resize_required","within_trial",2),
    (3,"blocked","blocked",1),
])
def test_bounded_rounds_and_fresh_worker(monkeypatch,max_rounds,first_status,expected_status,expected_rounds):
    seed={"profile_id":"TEST","gravity_analysis":{"all_receiver_hubs_by_roof":{"R":{}}}}
    declaration={"schema":loop.ASSEMBLY_SCHEMA,"candidate_profiles":[seed]}
    saved=deepcopy(declaration)
    calls=[]
    raw={"roof_plane_id":"R","all_receiver_hubs":{"by_node":{"N":{}}},
         "load_combinations":{"G":{}},"joint_self_weight":{"case":"SW"}}
    class Worker:
        def __enter__(self):
            calls.append("enter")
            return self
        def __exit__(self,*args):
            calls.append("exit")
        def recover_stresses(self,*args):
            calls.append("recover")
            return {"node_id":"N"}
    def prepare(snapshot,profile,worker,**kwargs):
        calls.append("prepare")
        return deepcopy(profile)
    def propose(snapshot,profile):
        calls.append("propose")
        return {"ancillary_geometry":{"roof_planes":[{"id":"R","properties":{"frame_analysis":raw}}]},
                loop.KEY:"key"}
    def solve(proposal,key):
        calls.append("solve")
        return {"R":{"source_sha256":digest(raw),"multiport_reanalysis":{"joint_actions":{"N":{}}}}}
    def evaluate(*args,**kwargs):
        calls.append("evaluate")
        status=first_status if calls.count("evaluate")==1 else "within_trial"
        return {"frame_source_sha256":digest(raw),"stress_receipt":{},
                "resize_plan":{"status":status,"sizes_by_roof":{"R":{"N":20.}}},
                "assembly_screen":{"status":"rejected","reasons":["independent_rating_missing"]}}
    def resize(candidate,sizes):
        assert sizes=={"R":{"N":20.}}
        calls.append("resize")
        return deepcopy(candidate)
    monkeypatch.setattr(loop,"validate_search_declaration",lambda d:d)
    monkeypatch.setattr(loop,"prepare_full_receiver_profile",prepare)
    monkeypatch.setattr(loop,"propose_roof_framing",propose)
    monkeypatch.setattr(loop,"calculate_draft_gravity_reactions",solve)
    monkeypatch.setattr(loop,"evaluate_body_iteration",evaluate)
    monkeypatch.setattr(loop,"resize_receiver_shells",resize)
    result=loop.run_receiver_body_search({},declaration,Worker,producer_ref="control",
                                        trial_limit_mpa=315.,catalog_mm=[20.],max_rounds=max_rounds)
    assert result["status"]==expected_status
    assert len(result["history"])==expected_rounds
    assert calls.count("resize")==expected_rounds-1
    for stage in ("enter","prepare","propose","solve","recover","evaluate","exit"):
        assert calls.count(stage)==expected_rounds
    assert declaration==saved and not result["capacity_approval"]
    assert all(r["assembly_status"]=="rejected" for r in result["history"])
