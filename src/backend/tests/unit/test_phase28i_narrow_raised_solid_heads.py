"""Actual rectangular pocket geometry controls for the new stock-width refit."""
from copy import deepcopy
from itertools import product

import numpy as np
import pytest

from app.services.calculators.roof_bearing_hub_refit import (
    narrow_raised_solid_heads,
    solid_pocket_geometry,
)


def seed():
    nid, cid, rid = "N", "C", "R"
    point=[0.,0.,0.]
    faces=[{"member_id":mid,"end":"start","corners_mm":[[x,y,z] for y,z in product((-100.,100.),repeat=2)]}
           for mid,x in (("A",-220.),("B",220.))]
    geom=solid_pocket_geometry(faces,point,50.,50.)
    components=[{"id":nid+":net-miter-hub","volume_mm3":geom["net_hub_volume_mm3"],
                 "centroid_mm":geom["net_hub_centroid_mm"]}]
    details=[]
    for mid,x in (("A",-220.),("B",220.)):
        details.append({"member_id":mid,"point_mm":point.copy(),"toward_mm":[x*1000/220,0.,0.],
                        "fillet_weld_group":{"weaker_part_fu_mpa":470.,"segments_mm":[
                            {"id":"W","points_mm":[[x,-100.,-80.],[x,-100.,80.]]}]}})
        components.append({"id":f"{nid}:{mid}:W:nominal-deposit","centroid_mm":[x,-100.,0.]})
    return {"profile_id":"UNIT-CONTROL","gravity_analysis":{
        "section_fit_by_roof":{rid:{"cuts":{m:{"start_mm":220.,"end_mm":100.} for m in ("A","B")}}},
        "assembly_seats_by_roof":{rid:{cid:{"schema":"scaffold.roof_fitted_assembly_seat/4","plate_id":nid+":plate",
                                       "receiving_faces":faces,"recess_width_mm":100.,"recess_depth_mm":100.}}},
        "solid_bearing_hubs_by_roof":{rid:{"schema":"scaffold.roof_solid_bearing_hubs/1",
                                        "by_column":{cid:{"longitudinal_axis":0,"longitudinal_cut_mm":220.}}}},
        "all_receiver_hubs_by_roof":{rid:{"by_node":{nid:{"receiving_faces":deepcopy(faces)}}}},
        "joint_self_weight_by_roof":{rid:{"joints":[{"node_id":nid,"point_mm":point,"components":components}]}},
        "connection_end_details":details,
        "bearing_links_by_roof":{rid:{cid:{"strength_basis":{"welds":{"upper":{"weaker_part_fu_mpa":470.}}}}}},
        "normal_pressure_transfer_by_roof":{rid:{"stations_mm_by_member":{"A":[390.,560.],"B":[390.,560.]}}},
        "multiport_joint_stiffness_by_roof":{rid:{"old":"must not inherit"}},"multiport_qualification_catalog":[] }}


def test_narrowed_head_moves_all_related_sources():
    p=seed()
    original=deepcopy(p)
    result=narrow_raised_solid_heads(p,190.,weaker_part_fu_mpa=450.)
    assert p==original
    g=result["gravity_analysis"]
    assert "multiport_joint_stiffness_by_roof" not in g
    assert "multiport_qualification_catalog" not in g
    faces=g["assembly_seats_by_roof"]["R"]["C"]["receiving_faces"]
    assert faces==g["all_receiver_hubs_by_roof"]["R"]["by_node"]["N"]["receiving_faces"]
    for mid,x in (("A",-190.),("B",190.)):
        face=next(f for f in faces if f["member_id"]==mid)
        assert np.asarray(face["corners_mm"])[:,0]==pytest.approx([x]*4)
        detail=next(d for d in g["connection_end_details"] if d["member_id"]==mid)
        assert detail["fillet_weld_group"]["weaker_part_fu_mpa"]==450.
        assert [a[0] for a in detail["fillet_weld_group"]["segments_mm"][0]["points_mm"]]==[x,x]
        assert g["section_fit_by_roof"]["R"]["cuts"][mid]["start_mm"]==190.
        assert g["normal_pressure_transfer_by_roof"]["R"]["stations_mm_by_member"][mid]==pytest.approx([367.5,545.])
    components=g["joint_self_weight_by_roof"]["R"]["joints"][0]["components"]
    expected=380*200*200-100*100*100
    assert components[0]["volume_mm3"]==pytest.approx(expected)
    assert components[0]["centroid_mm"]==pytest.approx([0.,0.,100*100*100*50/expected])
    assert components[1]["centroid_mm"]==[-190.,-100.,0.]
    assert components[2]["centroid_mm"]==[190.,-100.,0.]
    assert g["bearing_links_by_roof"]["R"]["C"]["strength_basis"]["welds"]["upper"]["weaker_part_fu_mpa"]==450.


@pytest.mark.parametrize("defect",["archive","cut","weld","station","axis","strength"])
def test_invalid_revision_does_not_create_candidate(defect):
    p=seed();g=p["gravity_analysis"];cut=190.;fu=450.
    if defect=="archive":
        g["multiport_qualification_catalog"]=["a"*64]
    elif defect=="cut":
        g["section_fit_by_roof"]["R"]["cuts"]["A"]["start_mm"]=219.
    elif defect=="weld":
        g["connection_end_details"][0]["fillet_weld_group"]["segments_mm"][0]["points_mm"][0][0]=-219.
    elif defect=="station":
        g["normal_pressure_transfer_by_roof"]["R"]["stations_mm_by_member"]["A"]=[100.]
    elif defect=="axis":
        g["solid_bearing_hubs_by_roof"]["R"]["by_column"]["C"]["longitudinal_axis"]=1
    else:
        fu=471.
    saved=deepcopy(p)
    with pytest.raises(ValueError,match="ROOF_BEARING_HUB_REFIT"):
        narrow_raised_solid_heads(p,cut,weaker_part_fu_mpa=fu)
    assert p==saved
