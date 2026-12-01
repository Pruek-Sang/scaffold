"""Integration contract controls. Unit evidence here is not a roof design."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_calculated_link_rating import POLICY
from app.services.calculators.roof_calculated_link_rating import SCHEMA as LINK_SCHEMA
from app.services.calculators.roof_calculated_local_resistance import (
    BASIS,
    KEY,
    SCHEMA3,
)
from app.services.calculators.roof_connection_welds import connection_note_lines
from app.services.calculators.roof_multiport_qualification import (
    _resolve_design_item,
    attach_calculated_design,
    current_design_qualification,
    frame_basis,
)
from app.services.calculators.roof_multiport_reanalysis import (
    digest,
    physical_source_digest,
)


def item(kind, identity, required):
    return {"kind":kind, "identity":identity,
            "application_sha256":"a"*64,"demand_sha256":"b"*64,
            "required_gap_evidence":required,"component_shortfalls":[]}


@pytest.mark.parametrize(("covered","basis","state","issued","expected"),[
    (set(),True,"PASS",None,"INCOMPLETE"),
    ({"mode"},False,"PASS",None,"INCOMPLETE"),
    ({"mode"},True,"PASS",None,"PASS"),
    ({"mode"},True,"INCOMPLETE",None,"INCOMPLETE"),
    (set(),True,"INCOMPLETE",True,"PASS"),
    (set(),True,"FAIL",True,"FAIL"),
    ({"mode"},True,"PASS",False,"FAIL"),
])
def test_resolver_state_machine(covered,basis,state,issued,expected):
    # Algebraic logic control: never used to produce any physical rating.
    archive=None if issued is None else {"within_issued_envelope":issued}
    row=_resolve_design_item(item("bearing_link","B",["mode"]),
        {"status":"PASS"},archive,{"method":{"status":state}},covered,basis)
    assert row["status"]==expected
    assert (row["rating_source"] is not None)==(expected=="PASS")


def test_basic_failure_vetoes_otherwise_valid_archive():
    row=_resolve_design_item(item("bearing_link","B",["mode"]),{"status":"FAIL"},
        {"within_issued_envelope":True},{},set(),True)
    assert row["status"]=="FAIL"


def fixture():
    raw={KEY:{"schema":SCHEMA3,"basis_ref":BASIS,"link_rating":deepcopy(POLICY)},
         "multiport_joint_stiffness":{},"multiport_qualification_catalog":[],
         "load_combinations":{"U":{"G":1.}},
         "roof_normal_pressure_transfer":{"wind_design_basis":{"basis_kind":"synthetic_qa"}}}
    phys={"source_sha256":digest(raw["multiport_joint_stiffness"]),
          "member_count":1,"node_count":1}
    items={
        "whole_joint:N":item("whole_joint","N",["body_strength"]),
        "bearing_link:B":item("bearing_link","B",[
            "independent_end_flexibility_and_motion_verification","receiving_plate"]),
        "bearing_contact:B":item("bearing_contact","B",["concrete_strength"])}
    kinds=("whole_joint","bearing_link","bearing_contact")
    basic_counts={k:{"required":1,"pass":1,"fail":0,"incomplete":0} for k in kinds}
    q={"items":items,"frame_basis_sha256":frame_basis(raw),"load_basis":None,
       "issued_checks":{},"counts":{k:{"required":1,"within_issued_envelope":0} for k in kinds},
       "all_items_within_issued_envelopes":False,
       "basic_component_screen":{"items":{k:{"status":"PASS"} for k in items},"counts":basic_counts}}
    local={"schema":SCHEMA3,"source_sha256":physical_source_digest(raw),
           "physical_response_sha256":digest(phys),"basis_ref":BASIS,
           "items":{k:{"kind":v["kind"],"status":"PASS"} for k,v in items.items() if v["kind"]!="bearing_contact"},
           "link_component_ratings":{"schema":LINK_SCHEMA,"source_sha256":physical_source_digest(raw),
               "response_sha256":digest(phys),"policy":deepcopy(POLICY),
               "links":{"B":{"cases":{"U":{"shaft_section_status":"PASS","shaft_section_utilization":.2,
                     "lower_weld_status":"PASS","lower_weld_utilization":.3,
                     "end_motion":{"within_numerical_bound":True}}}}}}}
    report={"source_sha256":digest(raw),"multiport_reanalysis":phys,"multiport_qualification":q,KEY:local}
    return raw,report,phys


def test_actual_adapter_preserves_archive_and_partial_evidence():
    raw,report,phys=fixture()
    q=report["multiport_qualification"]
    original=deepcopy(q)
    assert current_design_qualification(q) is None
    old_notes=connection_note_lines(report)
    attach_calculated_design(raw,report,phys)
    d=current_design_qualification(q)
    assert d["counts"]=={k:{"required":1,"pass":0,"fail":0,"incomplete":1} for k in ("whole_joint","bearing_link","bearing_contact")}
    assert d["load_basis_status"]=="INCOMPLETE"
    assert d["items"]["bearing_link:B"]["calculated_covered_gaps"]==["independent_end_flexibility_and_motion_verification"]
    assert d["items"]["bearing_link:B"]["unresolved_gaps"]==["receiving_plate"]
    assert all(q[k]==v for k,v in original.items())
    assert not d["all_items_pass"] and "rating_schedule" not in d
    assert "ISSUED ASSEMBLY RATINGS (JOINT / LINK / CONTACT)" in old_notes
    assert "LEVEL 2 ASSEMBLY RATINGS (JOINT / LINK / CONTACT)" in connection_note_lines(report)
    assert "0/1 | 0/1 | 0/1 | ENGINEER INPUT REQUIRED" in connection_note_lines(report)
    assert "PRELIMINARY - NOT FOR CONSTRUCTION" in connection_note_lines(report)
    before=digest(d)
    attach_calculated_design(raw,report,phys)
    assert digest(current_design_qualification(q))==before
    q["engineering_design"]["items"]["bearing_link:B"]["status"]="PASS"
    with pytest.raises(ValueError,match="inconsistent current"):
        current_design_qualification(q)


@pytest.mark.parametrize("defect",["stale","stale_link","missing_link","missing_case","synthetic_archive"])
def test_adapter_rejects_stale_or_missing_evidence(defect):
    raw,report,phys=fixture()
    q=report["multiport_qualification"]
    local=report[KEY]
    if defect=="stale":
        local["source_sha256"]="x"
    elif defect=="stale_link":
        local["link_component_ratings"]["response_sha256"]="x"
    elif defect=="missing_link":
        local["link_component_ratings"]["links"].clear()
    elif defect=="missing_case":
        local["link_component_ratings"]["links"]["B"]["cases"].clear()
    else:
        q["load_basis"]={"not":"valid"}  # canonical archive validator would also reject
    with pytest.raises(ValueError):
        attach_calculated_design(raw,report,phys)

def test_partial_rating_schedule_from_replayed_item():
    # Unit-only adapter control, with a qualified archive result assumed.
    # No engineering evidence is issued or installed here.
    raw,report,phys=fixture()
    raw["roof_normal_pressure_transfer"]["wind_design_basis"]["basis_kind"]="declared_project"
    q=report["multiport_qualification"]
    q["load_basis"]={"unit_only":"reviewed replay control"}
    q["issued_checks"]["bearing_link:B"]={"within_issued_envelope":True}
    q["frame_basis_sha256"]=frame_basis(raw)
    report["source_sha256"]=digest(raw)
    local=report[KEY]
    local["source_sha256"]=physical_source_digest(raw)
    local["link_component_ratings"]["source_sha256"]=physical_source_digest(raw)
    attach_calculated_design(raw,report,phys)
    d=current_design_qualification(q)
    partial=d["partial_rating_schedule"]
    assert set(partial["records"])=={"bearing_link:B"}
    assert partial["unrated_items"]==["bearing_contact:B","whole_joint:N"]
    assert partial["load_basis_sha256"]==digest(q["load_basis"])
    assert d["partial_rating_schedule_sha256"]==digest(partial)
    assert not partial["all_items_pass"] and not partial["capacity_approval"]
    assert "rating_schedule" not in d
    assert d["counts"]["bearing_link"]["pass"]==1
    partial["records"]["bearing_link:B"]["demand_sha256"]="stale"
    d["partial_rating_schedule_sha256"]=digest(partial)
    q["engineering_design_sha256"]=digest(d)
    with pytest.raises(ValueError,match="partial engineering rating schedule"):
        current_design_qualification(q)


def test_no_design_rating_without_verified_load_basis():
    row=_resolve_design_item(item("bearing_link","B",["mode"]),
        {"status":"PASS"},{"within_issued_envelope":True},
        {"mode":{"status":"PASS"}},{"mode"},False)
    assert row["status"]=="INCOMPLETE"
    assert row["rating_source"] is None


def test_partial_receipt_cannot_promote_incomplete_item_even_with_new_checksum():
    raw,report,phys=fixture()
    q=report["multiport_qualification"]
    attach_calculated_design(raw,report,phys)
    d=q["engineering_design"]
    row=d["items"]["bearing_link:B"]
    row["status"]="PASS"
    row["rating_source"]="calculated_design"
    d["counts"]["bearing_link"]={"required":1,"pass":1,"fail":0,"incomplete":0}
    q["engineering_design_sha256"]=digest(d)
    with pytest.raises(ValueError,match="inconsistent current engineering item resolution"):
        current_design_qualification(q)
