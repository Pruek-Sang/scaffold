from copy import deepcopy

import pytest

from app.services.calculators.roof_load_review_scope import load_scope
from app.services.calculators.roof_multiport_qualification import (
    CATALOG, PORTABLE_LOAD_SCHEMA, frame_basis, portable_load_catalog, replay,
)
from app.services.calculators.roof_multiport_reanalysis import digest
from tests.unit.test_phase28i_shared_load_basis import shared_fixture, select


def fixture(tmp_path, monkeypatch, *, diagnostic=False):
    raw, report, physical, store, records, shared = shared_fixture(
        tmp_path, monkeypatch, diagnostic=diagnostic)
    raw.update(roof_plane_id="R", member_loads=[])
    plane={"id":"R","material":"tile","properties":{"solved_geometry":{
        "geometry_sha256":raw["roof_normal_pressure_transfer"]["roof_geometry_sha256"]}}}
    ctx={"roof":{"planes":[deepcopy(plane)]},"floors":[{
        "floor_id":"F","level_z_mm":0.,"slab_thickness_mm":150.,
        "footprint":[[0.,0.],[5000.,0.],[5000.,5000.],[0.,5000.]],
        "wall_segments":[{"id":"W","is_exterior":True,"start_x_mm":0.,
            "start_y_mm":0.,"end_x_mm":5000.,"end_y_mm":0.,
            "thickness_mm":150.,"height_mm":3000.}],
        "openings":[{"id":"O","host_wall_segment_id":"W","opening_type":"window",
            "width_mm":1000.,"height_mm":1000.,"sill_height_mm":900.,
            "position_along_wall_mm":500.,"properties":{}}],
    }],"columns":[{"id":"C","floor_id":"F","x_mm":0.,"y_mm":0.,
                   "width_mm":300.,"depth_mm":300.,"height_mm":3000.}]}
    record={"schema":PORTABLE_LOAD_SCHEMA,"load_scope_sha256":load_scope(plane,ctx,raw),
            "load_basis":deepcopy(shared["load_basis"])}
    select(raw,report,store,[record])
    return raw,report,physical,plane,ctx,store,record,shared,records


def test_reuse_only_load_scope(tmp_path,monkeypatch):
    raw,report,physical,plane,ctx,_,record,_,_=fixture(tmp_path,monkeypatch)
    a=replay(raw,report,physical,plane=plane,composition=ctx)
    assert a["load_basis"]==record["load_basis"]
    assert a["load_basis_scope_sha256"]==record["load_scope_sha256"]
    assert a["issued_checks"]=={}
    assert not a["all_items_within_issued_envelopes"]
    assert "rating_schedule" not in a
    assert portable_load_catalog(raw[CATALOG])==raw[CATALOG]
    old=frame_basis(raw)
    raw["structure_layout_sha256"]="new internal section"
    raw["bearing_source_sha256"]="new anchor embedment"
    report["source_sha256"]=digest(raw)
    assert frame_basis(raw)!=old
    b=replay(raw,report,physical,plane=plane,composition=ctx)
    assert b["load_basis"]==a["load_basis"]
    assert b["issued_checks"]=={}
    assert b==replay(raw,report,physical,plane=plane,composition=ctx)


@pytest.mark.parametrize("change",["wall","opening","column","footprint","roof","pressure","combination","floor_transfer"])
def test_scope_change_cannot_reuse_review(tmp_path,monkeypatch,change):
    raw,report,physical,plane,ctx,*_=fixture(tmp_path,monkeypatch)
    f=ctx["floors"][0]
    if change=="wall":
        f["wall_segments"][0]["height_mm"]+=100.
    elif change=="opening":
        f["openings"][0]["width_mm"]+=100.
    elif change=="column":
        ctx["columns"][0]["width_mm"]+=100.
    elif change=="footprint":
        f["footprint"][1][0]+=100.
    elif change=="roof":
        plane["material"]=ctx["roof"]["planes"][0]["material"]="metal"
    elif change=="pressure":
        raw["roof_normal_pressure_transfer"]["wind_design_basis"]["site_ref"]="other site"
    elif change == "floor_transfer":
        from app.services.calculators.roof_support_stack_stiffness import FLOOR_TRANSFER_SCHEMA

        raw["coupled_plate_contacts"] = {"support_stack": {"floor_transfer": {
            "schema": FLOOR_TRANSFER_SCHEMA, "basis_ref": "Declared calibration actions",
            "combinations_sha256": digest(raw["load_combinations"]),
            "factored_wrenches_by_case": {case: {"C": [0., 0., -1., 0., 0., 0.]}
                                         for case in raw["load_combinations"]},
        }}}
    else:
        raw["load_combinations"]["THAI7_GRAVITY"]["SELF_WEIGHT"]=2.
    report["source_sha256"]=digest(raw)
    result=replay(raw,report,physical,plane=plane,composition=ctx)
    assert result["load_basis"] is None
    assert not result["all_items_within_issued_envelopes"]


def test_missing_context_or_wall_owner_rejected(tmp_path,monkeypatch):
    raw,report,physical,plane,ctx,*_=fixture(tmp_path,monkeypatch)
    with pytest.raises(ValueError,match="actual enclosure context"):
        replay(raw,report,physical)
    ctx["floors"][0]["wall_segments"][0]["floor_id"]="other"
    with pytest.raises(ValueError,match="different floor"):
        replay(raw,report,physical,plane=plane,composition=ctx)
    ctx["floors"][0]["wall_segments"]=[]
    with pytest.raises(ValueError,match="exterior wall"):
        replay(raw,report,physical,plane=plane,composition=ctx)


def test_no_diagnostic_or_inherited_capacity(tmp_path,monkeypatch):
    raw,report,physical,plane,ctx,store,record,shared,records=fixture(tmp_path,monkeypatch,diagnostic=True)
    with pytest.raises(ValueError,match="diagnostic wind"):
        replay(raw,report,physical,plane=plane,composition=ctx)
    for old in (shared, records["whole_joint:N"]):
        select(raw,report,store,[old])
        with pytest.raises(ValueError,match="may not be inherited"):
            portable_load_catalog(raw[CATALOG])
    select(raw,report,store,[record])
    assert portable_load_catalog(raw[CATALOG])==raw[CATALOG]

def test_wind_review_request_does_not_reuse_qa_coefficients(tmp_path,monkeypatch):
    from app.services.calculators.roof_load_review_scope import project_wind_review_request, wind_enclosure_digest
    raw,_,_,plane,ctx,*_=fixture(tmp_path,monkeypatch,diagnostic=True)
    plane["properties"]["solved_geometry"]["faces"]=[{"vertices_mm":[[0.,0.,10000.]]}]
    ctx["roof"]["planes"]=[deepcopy(plane)]
    result=project_wind_review_request(plane,ctx,raw)
    assert wind_enclosure_digest(plane, ctx, raw) == result["geometry_sha256"]
    assert result["status"]=="PENDING_EXTERNAL_REVIEW"
    assert result["diagnostic_load_scope_sha256"]==load_scope(plane,ctx,raw)
    assert result["required_submission"]["cases"] is None
    assert all(v is None for v in result["required_submission"]["site"].values())
    assert result["load_basis_qualified"] is False
    assert result["capacity_approval"] is False
    revised_loads = deepcopy(raw)
    revised_loads["roof_normal_pressure_transfer"]["wind_design_basis"]["site_ref"] = "Another site reference"
    assert wind_enclosure_digest(plane, ctx, revised_loads) == result["geometry_sha256"]
    assert load_scope(plane,ctx,revised_loads) != result["diagnostic_load_scope_sha256"]
    ctx["floors"][0]["openings"][0]["width_mm"]+=100.
    assert wind_enclosure_digest(plane, ctx, raw) != result["geometry_sha256"]
    assert project_wind_review_request(plane,ctx,raw)["geometry_sha256"]!=result["geometry_sha256"]
    ctx["floors"][0]["wall_segments"]=[]
    with pytest.raises(ValueError,match="exterior wall"):
        project_wind_review_request(plane,ctx,raw)
