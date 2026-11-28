"""Unit-only archive controls; never use these invented limits on a real roof."""
import hashlib
import json
from copy import deepcopy

import pytest
from app.services.calculators import roof_fitted_joints as archive
from app.services.calculators.roof_multiport_qualification import (
    CATALOG,
    SCHEMA,
    build_inventory,
    frame_basis,
    replay,
    validate_catalog,
)
from app.services.calculators.roof_multiport_reanalysis import digest

AXES=("fx_kn","fy_kn","fz_kn","mx_knm","my_knm","mz_knm")
CASES=("S","U")


def fixture():
    """Minimal algebraic interface data, not a structural design fixture."""
    row={"node_id":"N","port_names":["N:M","N:SHAFT"],
         "points_mm":[[100.,0.,200.],[0.,0.,200.]],"K_n_mm":[],"gravity_n":[]}
    raw={CATALOG:[],"multiport_joint_stiffness":{"rows":[row]},
         "roof_normal_pressure_transfer":{"transfer_basis_ref":"test-only source",
                                           "cases":{"W":{"basis_ref":"test-only design wind"}}},
         "load_combinations":{"U":{"W":1.5},"S":{"W":1.}}}
    report={"source_sha256":digest(raw),
            "fitted_joints":{"nodes":{"N":{"ends":[{"member_id":"M","face_mm":[100.,0.,200.],
                                                     "actions":{"S":[999.]*6,"U":[999.]*6}}]}}},
            "bearing_nodes":{"B":{"node_id":"N","column_id":"C"}},
            "bearing_links":{"B":{"axis_point_mm":[0.,0.,200.],
                                   "contact_mm":[0.,0.,100.],"source_sha256":"x"}},
            "bearing_contact_demands":{"B":{"seat_footprint":{"geometry_source_sha256":"y",
               "embedded_plate":{"top_centroid_mm":[0.,0.,100.],"bottom_centroid_mm":[0.,0.,80.]}}}}}
    actions={c:[1.,0.,0.,1.,0.,0.] for c in CASES}
    top={c:[2.,0.,-3.,0.,1.,0.] for c in CASES}
    bottom={c:{"force_kn":[2.,0.,-3.],"moment_knm":[0.,1.04,0.]} for c in CASES}
    calc={"basis":{},"unverified":["product_specific_evidence"],
          "cases":{c:{"flexible_plate_check":{"plate_elastic_utilization":.2,
                 "coarse_plate_elastic_vm_corner_bound_mpa":10.,"plate_yield_limit_mpa":355.},
                 "known_concrete_interaction":{"interaction_1_5":.2},
                 "conditional_steel_interaction":[.1],"conditional_pullout_utilization":[.2]} for c in CASES}}
    physical={"source_sha256":digest(raw["multiport_joint_stiffness"]),
              "cases":{c:{} for c in CASES},"ports_by_node":{"N":["N:M","N:SHAFT"]},
              "joint_actions":{"N":{c:{"elastic_body_port_actions_n_nmm_per_100":
                  [[1000.,0.,0.,10000.,0.,0.],[-1000.,0.,0.,-10000.,0.,0.]],
                  "port_motion_mm_100rad":[[0.]*6,[0.]*6],
                  "rigid_reference_motion_mm_100rad":[0.]*6} for c in CASES}},
              "member_end_actions":{"N:M":actions},"weld_checks":{"N:M":{"test_only":True}},
              "link_checks":{"B":{c:{"upper":{"action_kn_knm":actions[c]},
                                   "lower":{"action_kn_knm":top[c]},"within_component_bounds":True} for c in CASES}},
              "contact_checks":{"B":calc},"contact_demands":{"B":bottom},
              "qualification_support_states":{"B":{c:{"top_actions_kn_knm":top[c],
                     "contact_motion_m_rad":[.001,0.,0.,0.,0.,0.],
                     "column_stack_replay":{"test_only":True}} for c in CASES}},
              "shortfalls":{"welds":[],"links":[],"contacts":[]}}
    return raw,report,physical


def test_actual_interface_units_and_datums_not_centre_axis():
    raw,report,physical=fixture()
    items=build_inventory(raw,report,physical)
    assert set(items)=={"whole_joint:N","bearing_link:B","bearing_contact:B"}
    q=items["whole_joint:N"]
    assert q["demand"]["body_port_actions_kn_knm"]["N:M"]["S"]==[1.,0.,0.,1.,0.,0.]
    assert q["demand"]["body_port_actions_kn_knm"]["N:SHAFT"]["U"]==[-1.,0.,0.,-1.,0.,0.]
    assert items["bearing_contact:B"]["geometry"]["plate_bottom_mm"]==[0.,0.,80.]
    assert items["bearing_contact:B"]["demand"]["contact_top_actions_kn_knm"]["S"]==[2.,0.,-3.,0.,1.,0.]
    assert "product_specific_evidence" in items["bearing_contact:B"]["required_gap_evidence"]
    physical["contact_demands"]["B"]["S"]["moment_knm"][1]=1.
    with pytest.raises(ValueError,match="top and bottom"):
        build_inventory(raw,report,physical)


def test_empty_catalog_never_rates_a_component():
    raw,report,physical=fixture()
    r=replay(raw,report,physical)
    assert not r["all_items_within_issued_envelopes"] and not r["capacity_approval"]
    assert all(c["required"]==1 and c["within_issued_envelope"]==0 for c in r["counts"].values())


def archive_controls(tmp_path,monkeypatch,raw,report,physical):
    docs=tmp_path/"documents"
    docs.mkdir()
    monkeypatch.setattr(archive,"RATING_SCHEDULES",tmp_path)

    def store(obj):
        content=json.dumps(obj,sort_keys=True,separators=(",",":")).encode()
        ref=hashlib.sha256(content).hexdigest()
        (docs/ref).write_bytes(content)
        return ref

    doc=store({"warning":"SYNTHETIC UNIT CONTROL ONLY; no actual engineering evidence"})
    load={"load_basis_document_sha256":doc,"coefficient_domain_document_sha256":doc,
          "site_ref":"synthetic site","standard_ref":"synthetic standard",
          "pressure_source_sha256":digest(raw["roof_normal_pressure_transfer"]),
          "combinations_sha256":digest(raw["load_combinations"]),
          "strength_combinations":["U"],"serviceability_combinations":["S"],
          "wind_strength_combinations":["U"],"wind_serviceability_combinations":["S"]}
    def limits(axes):
        return {sign:{axis:100. for axis in axes} for sign in ("positive","negative")}
    def record(item):
        if item["kind"]=="bearing_link":
            extra={"schema":"scaffold.roof_bearing_link_envelope/2",
                   "interfaces":{k:limits(AXES) for k in ("axis_on_roof","contact_on_support")},
                   "contact_rotations":limits(("rx_rad","ry_rad","rz_rad")),
                   "contact_translations":limits(("dx_m","dy_m","dz_m"))}
        else:
            names=(list(item["demand"]["body_port_actions_kn_knm"]) if item["kind"]=="whole_joint"
                   else ["embedded_plate_top"])
            extra={"interfaces":{n+":physical":limits(AXES) for n in names}}
        rating={"application_sha256":item["application_sha256"],"detail_ref":"unit-only",
                "rating_ref":"unit-only","revision":"unit-only","source_document_sha256":doc,
                "assembly_materials_ref":"unit-only","restraint_and_offset_model_ref":"unit-only",**extra}
        return {"schema":SCHEMA,"frame_basis_sha256":frame_basis(raw),
                "kind":item["kind"],"identity":item["identity"],
                "application_sha256":item["application_sha256"],"demand_sha256":item["demand_sha256"],
                "load_basis":deepcopy(load),"gap_evidence":{k:doc for k in item["required_gap_evidence"]},
                "rating":rating}
    items=build_inventory(raw,report,physical)
    return store,{k:record(v) for k,v in items.items()}


def select(raw,report,store,records):
    raw[CATALOG]=[store(r) for r in records]
    report["source_sha256"]=digest(raw)


def test_all_three_existing_envelopes_replay_in_temporary_archive(tmp_path,monkeypatch):
    raw,report,physical=fixture()
    store,records=archive_controls(tmp_path,monkeypatch,raw,report,physical)
    select(raw,report,store,records.values())
    r=replay(raw,report,physical)
    assert r["all_items_within_issued_envelopes"] and not r["capacity_approval"]
    assert r["rating_schedule_sha256"]==digest(r["rating_schedule"])
    assert set(r["rating_schedule"]["records"])==set(records)
    assert all(c["within_issued_envelope"]==1 for c in r["counts"].values())
    assert r["issued_checks"]["whole_joint:N"]["utilization_by_combination"]["S"]==pytest.approx(.04)
    assert r["issued_checks"]["bearing_contact:B"]["utilization_by_combination"]["S"]==pytest.approx(.06)
    assert r["issued_checks"]["bearing_link:B"]["utilization_by_combination"]["S"]==pytest.approx(.08001)
    select(raw,report,store,[records["whole_joint:N"]])
    partial=replay(raw,report,physical)
    assert partial["counts"]["whole_joint"]["within_issued_envelope"]==1
    assert not partial["all_items_within_issued_envelopes"]
    assert "rating_schedule" not in partial
    assert "rating_schedule_sha256" not in partial


@pytest.mark.parametrize("defect,pattern",[
    ("stale_demand","actual application or demand"),
    ("stale_application","actual application or demand"),
    ("missing_gap","every independent failure-mode gap"),
    ("missing_document","unavailable or changed"),
    ("diagnostic_wind","diagnostic wind source"),
    ("wrong_load_basis","pressure or combination source"),
    ("missing_wind_case","classified design combinations"),
    ("duplicate","ambiguous issued revision"),
    ("legacy_record","complete issued physical"),
    ("unknown_identity","unknown physical assembly"),
    ("missing_interface","every connected interface"),
])
def test_reject_issued_record_defects(tmp_path,monkeypatch,defect,pattern):
    raw,report,physical=fixture()
    if defect=="diagnostic_wind":
        raw["roof_normal_pressure_transfer"]["cases"]["W"]["basis_ref"]="unit pressure, diagnostic"
        report["source_sha256"]=digest(raw)
    store,records=archive_controls(tmp_path,monkeypatch,raw,report,physical)
    record=records["whole_joint:N"]
    if defect=="stale_demand":
        record["demand_sha256"]="0"*64
    elif defect=="stale_application":
        record["application_sha256"]="0"*64
    elif defect=="missing_gap":
        record["gap_evidence"].pop(next(iter(record["gap_evidence"])))
    elif defect=="missing_document":
        record["rating"]["source_document_sha256"]="0"*64
    elif defect=="wrong_load_basis":
        record["load_basis"]["pressure_source_sha256"]="0"*64
    elif defect=="missing_wind_case":
        record["load_basis"]["wind_strength_combinations"]=[]
    elif defect=="legacy_record":
        record["schema"]="scaffold.roof_assembly_qualification_record/1"
    elif defect=="unknown_identity":
        record["identity"]="other"
    elif defect=="missing_interface":
        record["rating"]["interfaces"].pop("N:SHAFT:physical")
    if defect=="duplicate":
        duplicate=deepcopy(record)
        duplicate["rating"]["revision"]="2"
        select(raw,report,store,[record,duplicate])
    else:
        select(raw,report,store,[record])
    with pytest.raises(ValueError,match=pattern):
        replay(raw,report,physical)


def test_stale_frame_is_unrated_and_component_shortfall_remains(tmp_path,monkeypatch):
    raw,report,physical=fixture()
    physical["shortfalls"]["welds"]=[["N:M","S"]]
    store,records=archive_controls(tmp_path,monkeypatch,raw,report,physical)
    record=records["whole_joint:N"]
    select(raw,report,store,[record])
    r=replay(raw,report,physical)
    assert r["counts"]["whole_joint"]["within_issued_envelope"]==0
    assert r["counts"]["whole_joint"]["shortfalls"]==["whole_joint:N"]
    raw["load_combinations"]["U"]["W"]=2.
    report["source_sha256"]=digest(raw)
    r=replay(raw,report,physical)
    assert r["counts"]["whole_joint"]["unrated"]==["whole_joint:N"]


def test_zero_signed_capacity_cannot_be_a_pass(tmp_path,monkeypatch):
    raw,report,physical=fixture()
    store,records=archive_controls(tmp_path,monkeypatch,raw,report,physical)
    record=records["whole_joint:N"]
    record["rating"]["interfaces"]["N:M:physical"]["positive"]["fx_kn"]=0.
    select(raw,report,store,[record])
    r=replay(raw,report,physical)
    assert r["issued_checks"]["whole_joint:N"]["utilization_by_combination"]["S"] is None
    assert r["counts"]["whole_joint"]["within_issued_envelope"]==0


@pytest.mark.parametrize("bad",[["x"],["0"*64]*2,"0"*64,[None]])
def test_invalid_catalog(bad):
    with pytest.raises(ValueError,match="curated qualification"):
        validate_catalog(bad)


def basic_fixture():
    raw, report, physical = fixture()
    physical["weld_checks"]["N:M"] = {
        "schema": "scaffold.roof_connection_fillet_weld_report/2",
        "combinations": {case: {"utilization": .4, "passes": True} for case in CASES},
    }
    for row in physical["link_checks"]["B"].values():
        for end in ("upper", "lower"):
            for mode in ("section", "weld"):
                row[end][mode] = {"utilization_upper_bound": .3, "within_bound": True}
    physical["contact_checks"]["B"]["schema"] = "scaffold.roof_embedded_anchor_contact_calculation/3"
    return raw, report, physical


def test_basic_all_components_pass_without_issuing_rating():
    raw, report, physical = basic_fixture()
    r = replay(raw, report, physical)
    basic = r["basic_component_screen"]
    assert basic["all_component_screens_pass"]
    assert all(v == {"required": 1, "pass": 1, "fail": 0, "incomplete": 0}
               for v in basic["counts"].values())
    assert basic["items"]["whole_joint:N"]["checked_ratios"] == 2
    assert basic["items"]["bearing_link:B"]["checked_ratios"] == 8
    assert basic["items"]["bearing_contact:B"]["checked_ratios"] == 8
    assert not basic["capacity_approval"]
    assert not r["all_items_within_issued_envelopes"]
    assert not r["capacity_approval"] and "rating_schedule" not in r


@pytest.mark.parametrize("defect,key,expected", [
    ("missing_weld_case", "whole_joint:N", "INCOMPLETE"),
    ("missing_weld_check", "whole_joint:N", "INCOMPLETE"),
    ("weld_overload", "whole_joint:N", "FAIL"),
    ("nonfinite_weld", "whole_joint:N", "INCOMPLETE"),
    ("missing_link_end_check", "bearing_link:B", "INCOMPLETE"),
    ("link_overload", "bearing_link:B", "FAIL"),
    ("contact_overload", "bearing_contact:B", "FAIL"),
    ("contact_missing_schema", "bearing_contact:B", "INCOMPLETE"),
])
def test_basic_missing_or_failed_component_cannot_pass(defect, key, expected):
    raw, report, physical = basic_fixture()
    weld = physical["weld_checks"]["N:M"]
    link = physical["link_checks"]["B"]["U"]
    contact = physical["contact_checks"]["B"]
    if defect == "missing_weld_case":
        weld["combinations"].pop("U")
    elif defect == "missing_weld_check":
        weld["combinations"]["U"].pop("passes")
    elif defect == "weld_overload":
        weld["combinations"]["U"]["utilization"] = 1.01
    elif defect == "nonfinite_weld":
        weld["combinations"]["U"]["utilization"] = float("nan")
    elif defect == "missing_link_end_check":
        link["lower"].pop("weld")
    elif defect == "link_overload":
        link["lower"]["weld"]["utilization_upper_bound"] = 1.01
    elif defect == "contact_overload":
        contact["cases"]["U"]["conditional_steel_interaction"] = [1.01]
    elif defect == "contact_missing_schema":
        contact.pop("schema")
    from app.services.calculators.roof_multiport_qualification import basic_component_screen
    # Mutate the already source-validated packet to exercise the screen itself.
    # Source hashing rejects nonfinite JSON before replay, so keep that mutation local.
    base_raw, base_report, base_physical = basic_fixture()
    items = build_inventory(base_raw, base_report, base_physical)
    items["whole_joint:N"]["demand"]["weld_checks"]["N:M"] = weld
    items["bearing_link:B"]["demand"]["component_checks"]["U"] = link
    items["bearing_contact:B"]["demand"]["anchor_contact_calculation"] = contact
    result = basic_component_screen(items, set(CASES))
    assert result["items"][key]["status"] == expected
    assert not result["all_component_screens_pass"]
    assert not result["capacity_approval"]
