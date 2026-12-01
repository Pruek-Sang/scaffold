"""Independent hand-computable gravity controls; no design approval."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_load_review_scope import review_preliminary_gravity
from app.services.calculators.roof_load_transfer_review import review_roof_load_transfer
from app.services.calculators.roof_multiport_reanalysis import digest
from tests.unit.test_phase28i_thai_strength_combinations import source


def fixture():
    t,_,raw,plane=source()
    plane.update(id="R")
    plane["properties"]["solved_geometry"]={
        "geometry_sha256":t["roof_geometry_sha256"],
        "faces":[{"vertices_mm":[[0.,0.,10000.],[2000.,0.,10000.],
                  [2000.,1000.,10000.],[0.,1000.,10000.]],"plan_area_m2":2.}]}
    raw.update(roof_plane_id="R",member_loads=[],structure_layout_sha256="unit-layout",
               section_fit={},members=[{"member_id":"M"}],supports=[{"bearing_id":"B"}],
               physical_member_self_weight={"case":"SELF_WEIGHT","schema":"unit"},
               joint_self_weight={"case":"SELF_WEIGHT","schema":"unit"},
               multiport_joint_stiffness={})
    raw["load_combinations"].update(G={"SELF_WEIGHT":1.,"COVERING_DEAD":1.,"EQUIPMENT":1.,"ROOF_LIVE":1.},
                                    UP={"SELF_WEIGHT":1.,"UPLIFT":1.})
    transfer={"source_sha256":digest(t),"roof_geometry_sha256":t["roof_geometry_sha256"],
              "projected_vertical_kn_m2_by_case":deepcopy(t["projected_vertical_kn_m2_by_case"]),
              "surface_resultants":{k:{"force_kn":[0.,0.,2*q],"moment_knm":[q,-2*q,0.]}
                 for k,q in t["projected_vertical_kn_m2_by_case"].items()}}
    m={"case":"SELF_WEIGHT","source_sha256":digest({"declaration":raw["physical_member_self_weight"],
       "structure_layout_sha256":raw["structure_layout_sha256"],"section_fit":raw["section_fit"],
       "members":raw["members"]}),"members":{"M":{"weight_kn":2.,"centroid_mm":[1000.,500.,10000.]}},
       "total_weight_kn":2.}
    j={"case":"SELF_WEIGHT","source_sha256":digest(raw["joint_self_weight"]),
       "nodes":{"N":{"weight_kn":1.,"point_mm":[1000.,500.,10000.],"moment_at_node_knm":[0.,0.,0.]}},
       "bearing_contacts":{"B":{"weight_kn":.5,"point_mm":[1000.,500.,0.],"moment_at_contact_knm":[0.,0.,0.]}},
       "total_weight_kn":1.5}
    links={"B":{"case":"SELF_WEIGHT","weight_kn":.5,"axis_point_mm":[1000.,500.,10000.],
                "contact_mm":[1000.,500.,0.]}}
    # 1.4*(4.0 + 1.0 + 0.5) + 1.7*2.0 = 11.1 kN, all at (1,0.5)m.
    report={"roof_plane_id":"R","source_sha256":digest(raw),"roof_normal_pressure_transfer":transfer,
            "physical_member_self_weight":m,"joint_self_weight":j,"bearing_links":links,
            "fitted_joints":{"nodes":{"N":{}}},
            "equilibrium":{"THAI7_GRAVITY":{"applied_force_kn":[0.,0.,-11.1],
                "applied_moment_knm":[-5.55,11.1,0.],"residual_force_kn":[0.]*3,"residual_moment_knm":[0.]*3}},
            "multiport_reanalysis":{"source_sha256":digest(raw["multiport_joint_stiffness"]),
                "cases":{k:{"whole_equilibrium_residual_kn_knm":[0.]*6} for k in raw["load_combinations"]}}}
    return plane,raw,report


def test_hand_calculated_gravity_and_classification():
    p,raw,r=fixture()
    before=deepcopy((p,raw,r))
    out=review_preliminary_gravity(p,raw,r)
    assert out["status"]=="PASS"
    assert out["factored_wrench_kn_knm"]==pytest.approx([0.,0.,-11.1,-5.55,11.1,0.])
    assert out["weight_kn"]=={"members":2.,"joints_and_plates":1.5,"links":.5}
    assert out["case_classifications"]["UP"]["classification"]=="DIAGNOSTIC_UPLIFT"
    assert out["case_classifications"]["G"]["classification"]=="GRAVITY_SERVICE_REFERENCE"
    assert out["case_classifications"]["THAI7_GRAVITY"]["classification"]=="GRAVITY_CODE_ULS"
    assert out["case_classifications"]["THAI7_W1_COMBINED"]["classification"]=="DIAGNOSTIC_WIND"
    assert out["full_load_basis_qualified"] is False and out["capacity_approval"] is False
    assert (p,raw,r)==before


@pytest.mark.parametrize("defect,message",[
    ("stale","current bounded"),("area","projected area differs"),("surface","gravity resultant differs"),
    ("ledger","self-weight totals differ"),("moment","gravity force or moment differs"),
    ("balance","equilibrium outside"),("low_live","below clause 11 minimum"),
])
def test_gravity_review_fails_closed(defect,message):
    p,raw,r=fixture()
    if defect=="stale":
        r["source_sha256"]="stale"
    elif defect=="area":
        p["properties"]["solved_geometry"]["faces"][0]["plan_area_m2"]=3.
    elif defect=="surface":
        r["roof_normal_pressure_transfer"]["surface_resultants"]["ROOF_LIVE"]["force_kn"][2]=-1.
    elif defect=="ledger":
        r["physical_member_self_weight"]["total_weight_kn"]=3.
    elif defect=="moment":
        r["equilibrium"]["THAI7_GRAVITY"]["applied_moment_knm"][0]=0.
    elif defect=="balance":
        r["multiport_reanalysis"]["cases"]["THAI7_GRAVITY"]["whole_equilibrium_residual_kn_knm"][0]=1.
    else:
        t=raw["roof_normal_pressure_transfer"]
        t["projected_vertical_kn_m2_by_case"]["ROOF_LIVE"]=-.1
        r["source_sha256"]=digest(raw)
        r["roof_normal_pressure_transfer"]["source_sha256"]=digest(t)
        r["roof_normal_pressure_transfer"]["projected_vertical_kn_m2_by_case"]=deepcopy(t["projected_vertical_kn_m2_by_case"])
    with pytest.raises(ValueError,match=message):
        review_preliminary_gravity(p,raw,r)


def transfer_fixture():
    plane, raw, report = fixture()
    face, = plane["properties"]["solved_geometry"]["faces"]
    face.update(id="F", normal=[0., 0., 1.])
    source = raw["roof_normal_pressure_transfer"]
    for case in source["cases"]:
        for family in (source["cases"], source["wind_design_basis"]["cases"]):
            family[case]["pressure_zones"]["Z"]["projected_bounds_mm"] = [0., 0., 2000., 1000.]
    transfer = report["roof_normal_pressure_transfer"]
    transfer["source_sha256"] = digest(source)
    report["source_sha256"] = digest(raw)
    transfer["computed_outward_kn_m2_by_case"] = {}
    for case, wind in source["cases"].items():
        z = wind["pressure_zones"]["Z"]
        # The 2 m2 test face has outward traction q_i * .2 + q_e.
        load = .2 * z["q_opposite_kn_m2"] + z["q_external_kn_m2"]
        transfer["computed_outward_kn_m2_by_case"][case] = {"Z": load}
        transfer["surface_resultants"][case] = {"force_kn": [0., 0., 2*load],
                                                "moment_knm": [load, -2*load, 0.]}
    transfer["attachments"] = [
        {"member_id": "m", "station_mm": station, "axis_point_mm": [1000., 500., 10000.],
         "patches": [{"face_id": "F", "centroid_mm": [1000., 500., 10000.], "surface_area_m2": 1.}],
         "zone_patches_by_case": {key: [{"zone_id": "Z", "face_id": "F",
             "centroid_mm": [1000., 500., 10000.], "surface_area_m2": 1.}] for key in source["cases"]},
         "cases": {key: {"force_kn": [0., 0., row["force_kn"][2] / 2], "moment_knm": [0.]*3}
                   for key, row in transfer["surface_resultants"].items()}}
        for station in (10., 50.)
    ]
    report["bearing_contact_demands"] = {"B": {"seat_footprint": {"embedded_plate": {
        "bottom_centroid_mm": [1000., 500., 0.],
    }}}}
    actions = {}
    for case, factors in raw["load_combinations"].items():
        fz = sum(factor * (-4. if key == "SELF_WEIGHT" else transfer["surface_resultants"][key]["force_kn"][2])
                 for key, factor in factors.items())
        actions[case] = {"force_kn": [0., 0., fz], "moment_knm": [0.]*3}
        report["equilibrium"][case] = {"applied_force_kn": [0., 0., fz],
            "applied_moment_knm": [.5*fz, -fz, 0.], "residual_force_kn": [0.]*3, "residual_moment_knm": [0.]*3}
    report["multiport_reanalysis"]["contact_demands"] = {"B": actions}
    return plane, raw, report


def test_roof_load_transfer_uses_signed_wind_and_reconstructs_support_moment():
    plane, raw, report = transfer_fixture()
    gravity = review_preliminary_gravity(plane, raw, report)
    receipt = review_roof_load_transfer(plane, raw, report, gravity)
    assert receipt["wind_basis_kind"] == "synthetic_qa" and receipt["capacity_approval"] is False
    assert set(receipt["combinations"]) == set(raw["load_combinations"])
    wind = receipt["surface_actions_kn_knm"]["W1"]
    assert wind[2] > 0.
    assert wind[3:] == pytest.approx([.5*wind[2], -wind[2], 0.])
    assert receipt["combinations"]["THAI7_W1_STABILIZING"]["roof_on_support_difference_kn_knm"] == pytest.approx([0.]*6)


@pytest.mark.parametrize(("defect", "message"), [
    ("pressure", "signed zone pressure"), ("station", "attachment or load case"),
    ("moment", "physical support equilibrium"), ("balanced couple", "attachment wrench differs"),
])
def test_roof_load_transfer_refuses_corrupted_inputs(defect, message):
    plane, raw, report = transfer_fixture()
    if defect == "pressure":
        report["roof_normal_pressure_transfer"]["computed_outward_kn_m2_by_case"]["W1"]["Z"] *= -1.
    elif defect == "station":
        report["roof_normal_pressure_transfer"]["attachments"].pop()
    elif defect == "balanced couple":
        first, second = report["roof_normal_pressure_transfer"]["attachments"]
        first["cases"]["W1"]["moment_knm"][0] += 1.
        second["cases"]["W1"]["moment_knm"][0] -= 1.
    else:
        report["multiport_reanalysis"]["contact_demands"]["B"]["SLS_W"]["moment_knm"][1] += 1.
    gravity = review_preliminary_gravity(plane, raw, report)
    with pytest.raises(ValueError, match=message):
        review_roof_load_transfer(plane, raw, report, gravity)
