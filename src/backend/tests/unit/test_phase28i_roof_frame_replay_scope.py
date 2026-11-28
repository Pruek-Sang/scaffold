"""Operation-local cache controls; actual CAD delivery is tested separately."""
from copy import deepcopy
from uuid import UUID

import pytest

from app.services.calculators.roof_frame_replay_scope import (
    replay_current,
    roof_replay_scope,
)
from app.services.generators.roof_drainage_model import (
    effective_roof_gap_codes,
    plane_roof_gap_codes,
)

GAP = "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"


def inputs():
    p={"id":"R","vertices":[[0.,0.]],"properties":{"frame_analysis":{
        "multiport_qualification_catalog":[],"multiport_joint_stiffness":{},"supports":[{}]},
        "solved_geometry":{"geometry_sha256":"geometry"},"structure_bearings":{}}}
    c={"columns":[{"id":"C","floor_id":"F","x_mm":0.,"y_mm":0.,"width_mm":200.,
                  "depth_mm":200.,"height_mm":3000.}],
       "floors":[{"floor_id":"F","level_z_mm":0.}]}
    return p,c


class Counter:
    def __init__(self):
        self.calls=0

    def __call__(self,p,c):
        self.calls+=1
        return {"schema":"scaffold.roof_frame_analysis_report/5",
                "value":c["columns"][0]["height_mm"],"values":[1,2]}


def test_same_operation_reuse_defensive_copy_and_saved_result_validation():
    p,c=inputs()
    solver=Counter()
    with roof_replay_scope():
        r=replay_current(p,c,solver)
        r["values"].append(3)
        fresh=replay_current(deepcopy(p),deepcopy(c),solver)
        assert fresh["values"]==[1,2] and solver.calls==1
        p["properties"]["frame_analysis_report"]=deepcopy(fresh)
        assert replay_current(p,c,solver)==fresh and solver.calls==1
        p["properties"]["frame_analysis_report"]["value"]=0.
        with pytest.raises(ValueError,match="saved analysis differs"):
            replay_current(p,c,solver)
        p["properties"].pop("frame_analysis_report")
        with roof_replay_scope():
            replay_current(p,c,solver)
            assert solver.calls==2
        assert replay_current(p,c,solver)==fresh and solver.calls==2
    with roof_replay_scope():
        replay_current(p,c,solver)
    assert solver.calls==3
    replay_current(p,c,solver)
    assert solver.calls==4


@pytest.mark.parametrize("defect",["column","floor","load","vertex","bool","tuple","issued","legacy","duplicate"])
def test_source_changes_or_external_archive_never_hit_previous_result(defect):
    p,c=inputs()
    solver=Counter()
    with roof_replay_scope():
        replay_current(p,c,solver)
        if defect=="column":
            c["columns"][0]["height_mm"]+=1.
        elif defect=="floor":
            c["floors"][0]["level_z_mm"]+=1.
        elif defect=="load":
            p["properties"]["frame_analysis"]["load_cases"]=["W"]
        elif defect=="vertex":
            p["vertices"][0][0]+=1.
        elif defect=="bool":
            p["vertices"][0][0]=False
        elif defect=="tuple":
            p["vertices"][0]=tuple(p["vertices"][0])
        elif defect=="issued":
            p["properties"]["frame_analysis"]["multiport_qualification_catalog"]=["a"*64]
        elif defect=="legacy":
            p["properties"]["frame_analysis"]["joint_assessment"]={}
        else:
            c["columns"].append(deepcopy(c["columns"][0]))
        replay_current(p,c,solver)
        assert solver.calls==2


def test_column_identity_serialization_same_validated_context():
    p,c=inputs()
    solver=Counter()
    c["columns"][0]["id"]=UUID(int=1)
    with roof_replay_scope():
        replay_current(p,c,solver)
        c["columns"][0]["id"]=str(c["columns"][0]["id"])
        c["columns"][0]["irrelevant_label"]="label"
        c["floors"][0]["unrelated_floor_data"]=[]
        replay_current(p,c,solver)
        assert solver.calls==1
        c["columns"][0]["floor_id"]=UUID(int=1)
        replay_current(p,c,solver)
        assert solver.calls==2


def test_physical_result_cannot_use_legacy_gap_clearance_or_stale_source():
    from app.services.calculators.roof_frame_analysis import _digest
    p,_=inputs()
    props=p["properties"]
    r={"roof_plane_id":"R","source_sha256":_digest(props["frame_analysis"]),
       "bearing_source_sha256":_digest(props["structure_bearings"]),
       "fitted_joints":{"roof_geometry_sha256":"geometry","preliminary_source_complete":True},
       "multiport_reanalysis":{}}
    assert effective_roof_gap_codes([GAP],None,r)==(GAP,)
    assert plane_roof_gap_codes(p,[GAP],r)==(GAP,)
    r["fitted_joints"]["preliminary_source_complete"]=False
    r["source_sha256"]="stale"
    with pytest.raises(ValueError,match="different roof revision"):
        plane_roof_gap_codes(p,[GAP],r)
    # Legacy semantics stay unchanged when their actual source was qualified.
    r.pop("multiport_reanalysis")
    r["fitted_joints"]["preliminary_source_complete"]=True
    assert effective_roof_gap_codes([GAP],None,r)==()
