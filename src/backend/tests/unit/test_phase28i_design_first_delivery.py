"""Design-first delivery controls; not structural approval evidence."""
from copy import deepcopy
import pytest

from app.services.calculators.roof_framing_search import (
    DRAFT_DELIVERY_POLICY, review_candidate_disposition, validate_search_declaration,
)
from app.services.calculators.roof_multiport_qualification import attach_calculated_design
from tests.helpers.roof_member_search import member_search_declaration
from tests.unit.test_phase28i_integrated_design_qualification import fixture


def solved():
    raw,report,physical=fixture()
    report.update(roof_plane_id="R",capacity_approval=False,whole_roof_approval=False)
    physical["shortfalls"]={"links":[],"welds":[],"contacts":[]}
    # Changing the synthetic fixture response also changes its evidence bindings.
    from app.services.calculators.roof_multiport_reanalysis import digest
    from app.services.calculators.roof_calculated_local_resistance import KEY
    report[KEY]["physical_response_sha256"]=digest(physical)
    report[KEY]["link_component_ratings"]["response_sha256"]=digest(physical)
    report["multiport_qualification"]["basic_component_screen"]["all_component_screens_pass"]=True
    attach_calculated_design(raw,report,physical)
    return report


def test_missing_archive_does_not_stop_labelled_draft():
    report=solved()
    outcome={"reasons":["assembly_rating_source_missing","assembly_multiport_qualification_missing"],
             "self_weight_kn":10.,"status":"rejected"}
    before=deepcopy((outcome,report))
    row=review_candidate_disposition(outcome,{"R":report})
    assert row["delivery_status"]=="DRAFT_FOR_REVIEW"
    assert row["calculation_status"]=="INCOMPLETE"
    assert row["review_status"]=="PENDING"
    assert row["capacity_approval"] is False and row["construction_approval"] is False
    assert row["pending_reasons"]==sorted(outcome["reasons"])
    assert row["frame_sources"]["R"]["load_basis_status"]=="INCOMPLETE"
    assert (outcome,report)==before


@pytest.mark.parametrize("reason",[
    "member_resistance_shortfall","assembly_multiport_calculated_shortfall",
    "declared_member_section_overlap","assembly_physical_weight_missing",
    "unknown_future_rejection","assembly_rating_basis_differs",
])
def test_hard_or_unknown_reason_blocks_selection(reason):
    row=review_candidate_disposition({"reasons":[reason],"self_weight_kn":10.},{"R":solved()})
    assert row["delivery_status"]=="DIAGNOSTIC_ONLY"
    assert reason in row["blocking_reasons"]


@pytest.mark.parametrize("defect",["physical_failure","basic_failure","stale_evidence","missing_frame","negative_weight"])
def test_current_evidence_is_required(defect):
    report=solved()
    weight=10.
    if defect=="physical_failure":
        report["multiport_reanalysis"]["shortfalls"]["links"]=["failed-link"]
    elif defect=="basic_failure":
        report["multiport_qualification"]["basic_component_screen"]["items"]["bearing_link:B"]["status"]="FAIL"
    elif defect=="stale_evidence":
        report["multiport_qualification"]["engineering_design_sha256"]="bad"
    elif defect=="missing_frame":
        del report["multiport_reanalysis"]
    else:
        weight=-1.
    row=review_candidate_disposition({"reasons":["assembly_rating_source_missing"],"self_weight_kn":weight},{"R":report})
    assert row["delivery_status"]=="DIAGNOSTIC_ONLY"
    assert row["blocking_reasons"]


def test_no_implicit_opt_in_for_legacy_member_search():
    raw=member_search_declaration()
    raw["delivery_policy"]=DRAFT_DELIVERY_POLICY
    with pytest.raises(ValueError,match="candidate_search.delivery_policy"):
        validate_search_declaration(raw)

def test_registered_default_profile_selection_preserves_explicit_precedence():
    from app.services.calculators.roof_framing_draft import select_framing_declaration
    decl=member_search_declaration()
    rules={"structural":{"roof_framing_profiles":{decl["profile_id"]:decl},
                         "residential_2f_default_framing_profile_id":decl["profile_id"]}}
    assert select_framing_declaration({},rules) is None
    assert select_framing_declaration({},rules,residential_2f=True)==decl
    assert select_framing_declaration({}, {},residential_2f=True) is None
    explicit={"id":"explicit-input"}
    assert select_framing_declaration({"framing_draft":explicit},rules,residential_2f=True)==explicit
    assert select_framing_declaration({"framing_profile_id":decl["profile_id"]},rules,residential_2f=True)==decl


def residential_snapshot(height=8000.):
    return {"floors":[{"id":"F1"},{"id":"F2"}],
            "ancillary_geometry":{"roof_planes":[{"id":"R","properties":{"solved_geometry":{
                "geometry_sha256":"actual-roof","faces":[{"vertices_mm":[[0.,0.,height]]}]}}}]}}


@pytest.mark.parametrize("roof,expected,source,status",[
    ({},.6,"DEFAULT_ASSUMPTION","INPUT_RESOLVED"),
    ({"wind_exposure":"open_coastal"},1.,"EXPOSURE_DEFAULT","INPUT_RESOLVED"),
    ({"wind_reference_kn_m2":{"value":1.2,"source":"user"}},1.2,"user","INPUT_RESOLVED"),
    ({"wind_exposure":"open_coastal","wind_reference_kn_m2":.6},.6,"declared","INCOMPLETE"),
    ({"wind_exposure":"unknown"},None,"EXPOSURE_DEFAULT","INCOMPLETE"),
])
def test_residential_defaults_and_overrides(roof,expected,source,status):
    from app.services.calculators.roof_design_first import resolve_residential_inputs
    row=resolve_residential_inputs(residential_snapshot(),roof,{"ground_elevation_mm":0.},
                                  floor_count=2,structure_type="concrete_frame")
    wind=row["wind_reference"]
    assert (wind["value_kn_m2"],wind["source"],wind["status"])==(expected,source,status)
    assert wind["applied_to_frame"] is False
    assert "applicable_shape_and_roof_pressure_method" in wind["unresolved"]
    assert row["material_defaults"]["reinforcement_fy_min_mpa"]==390.
    assert row["gravity_defaults_kn_m2"]=={"covering_dead":.5,"permanent_equipment":.25,"ordinary_roof_live":1.}
    assert row["capacity_approval"] is False


def test_residential_input_domain_is_not_inferred_from_floor_count():
    from app.services.calculators.roof_design_first import resolve_residential_inputs
    assert resolve_residential_inputs(residential_snapshot(),{}, {},floor_count=1,structure_type="concrete_frame") is None
    row=resolve_residential_inputs(residential_snapshot(12000.),{},{"ground_elevation_mm":0.},
                                  floor_count=2,structure_type="concrete_frame")
    assert row["wind_reference"]["status"]=="INCOMPLETE"
    assert "outside_simplified_height_domain" in row["wind_reference"]["unresolved"]
    pending=resolve_residential_inputs(residential_snapshot(),{}, {},floor_count=2,structure_type="concrete_frame")
    assert pending["wind_reference"]["value_kn_m2"]==.6
    assert "ground_datum_and_height_domain_pending" in pending["wind_reference"]["unresolved"]


def test_design_first_report_does_not_create_approval_or_hide_cases():
    from app.services.calculators.roof_design_first import build_design_first_report
    from app.services.calculators.roof_parameter_register import build_roof_parameter_register
    from app.services.calculators.roof_framing_search import DRAFT_SCOPE
    from app.services.calculators.roof_multiport_reanalysis import digest
    from app.services.calculators.roof_calculated_local_resistance import KEY
    raw,report,physical=fixture()
    report.update(roof_plane_id="R",capacity_approval=False,whole_roof_approval=False)
    physical["shortfalls"]={"links":[],"welds":[],"contacts":[]}
    report[KEY]["physical_response_sha256"]=digest(physical)
    report[KEY]["link_component_ratings"]["response_sha256"]=digest(physical)
    report["multiport_qualification"]["basic_component_screen"]["all_component_screens_pass"]=True
    attach_calculated_design(raw,report,physical)
    delivery=review_candidate_disposition({"reasons":["assembly_rating_source_missing"],"self_weight_kn":10.},{"R":report})
    basis={"basis_sha256":"unit","candidate_search":{"scope":DRAFT_SCOPE,"review_delivery":delivery}}
    snapshot={"roof_framing_draft_basis":basis,
              "ancillary_geometry":{"roof_planes":[{"id":"R","properties":{"frame_analysis":raw}}]}}
    out=build_design_first_report(snapshot,basis,{"R":report})
    assert out["delivery"]["review_status"]=="PENDING"
    assert out["roofs"]["R"]["load_basis"]["full_design_status"]=="INCOMPLETE"
    assert set(out["roofs"]["R"]["load_basis"]["case_classifications"])=={"U"}
    assert out["capacity_approval"] is False
    register = build_roof_parameter_register(None, snapshot, out)
    group = register["roofs"]["R"]
    assert group["load_basis_status"] == "INCOMPLETE"
    assert "applicable_full_design_load_basis" in group["unresolved"]
    assert {row["parameter"]: row["value"] for row in group["rows"] if row["use"] == "U"} == raw["load_combinations"]["U"]
    changed=deepcopy(snapshot)
    changed["ancillary_geometry"]["roof_planes"][0]["properties"]["frame_analysis"]["changed"]=True
    with pytest.raises(ValueError,match="stale draft evidence"):
        build_design_first_report(changed,basis,{"R":report})
    with pytest.raises(ValueError, match="frame declaration differs"):
        build_roof_parameter_register(None, changed, out)

    geometry_review = {
        "schema": "scaffold.roof_flat_shaft_end_fit/1",
        "frame_source_sha256": out["roofs"]["R"]["frame_source_sha256"],
        "capacity_approval": False,
        "unverified": ["weld_root_gap_and_access"],
        "items": {"B": {"node_id": "N1", "status": "INCOMPLETE", "nominal_plate_separation_mm": 300.0,
                        "nominal_axial_clearance_mm": 0.0, "initial_axial_clearance_loss_mm_per_mrad": 0.09}},
    }
    out["roofs"]["R"]["shaft_end_fit"] = geometry_review
    group = build_roof_parameter_register(None, snapshot, out)["roofs"]["R"]
    assert "weld_root_gap_and_access" in group["unresolved"]
    clearance, = (row for row in group["rows"] if row["parameter"] == "Shaft axial clearance")
    assert (clearance["value"], clearance["unit"], clearance["use"], clearance["state"]) == (
        0.0, "mm", "N1", "INCOMPLETE",
    )
    geometry_review["frame_source_sha256"] = "stale"
    with pytest.raises(ValueError, match="shaft end fit differs"):
        build_roof_parameter_register(None, snapshot, out)
