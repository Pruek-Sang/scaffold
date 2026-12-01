"""Temporary archive controls: shared load replay is not a physical rating."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_multiport_qualification import (
    CATALOG,
    LOAD_BASIS_SCHEMA,
    frame_basis,
    replay,
)
from app.services.calculators.roof_multiport_reanalysis import digest
from tests.unit.test_phase28i_physical_qualification import (
    archive_controls,
    basic_fixture,
    select,
)
from tests.unit.test_phase28i_thai_strength_combinations import source


def shared_fixture(tmp_path, monkeypatch, *, diagnostic=False):
    raw, report, physical = basic_fixture()
    t, p, frame, _ = source()
    # Unit-only compiled numerical declaration with temporary reviewed evidence.
    # Never install these records into the production archive.
    if not diagnostic:
        p["basis_kind"] = "declared_project"
    raw.update(frame)
    cases = raw["load_combinations"]
    wind_uls = sorted(k for k,v in p["classifications"].items() if v=="ULS")
    wind_sls = sorted(k for k,v in p["classifications"].items() if v=="SLS")
    strength = sorted(set(cases)-set(wind_sls))

    def expand(value):
        if isinstance(value,dict):
            if set(value)=={"S","U"}:
                return {k:deepcopy(value["U" if k in strength else "S"]) for k in cases}
            return {k:expand(v) for k,v in value.items()}
        if isinstance(value,list):
            return [expand(v) for v in value]
        return value

    report, physical = expand(report), expand(physical)
    report["source_sha256"] = digest(raw)
    store, records = archive_controls(tmp_path,monkeypatch,raw,report,physical)
    load = deepcopy(records["whole_joint:N"]["load_basis"])
    load.update(site_ref=t["wind_design_basis"]["site_ref"],
                strength_combinations=strength,serviceability_combinations=wind_sls,
                wind_strength_combinations=wind_uls,wind_serviceability_combinations=wind_sls)
    shared = {"schema":LOAD_BASIS_SCHEMA,"frame_basis_sha256":frame_basis(raw),"load_basis":load}
    return raw, report, physical, store, records, shared


def test_shared_basis_without_any_item_rating(tmp_path,monkeypatch):
    raw,report,physical,store,_,shared=shared_fixture(tmp_path,monkeypatch)
    select(raw,report,store,[shared])
    result=replay(raw,report,physical)
    assert result["load_basis"]==shared["load_basis"]
    assert result["load_basis_record_sha256"]==raw[CATALOG][0]
    assert result["issued_checks"]=={}
    assert not result["all_items_within_issued_envelopes"]
    assert "rating_schedule" not in result
    assert result==replay(raw,report,physical)
    raw["load_combinations"]["THAI7_GRAVITY"]["SELF_WEIGHT"]=2.
    report["source_sha256"]=digest(raw)
    stale=replay(raw,report,physical)
    assert stale["load_basis"] is None
    assert "load_basis_record_sha256" not in stale


@pytest.mark.parametrize("defect,pattern",[
    ("diagnostic","diagnostic wind"),
    ("missing_combination","omits or misclassifies"),
    ("site","actual declared site"),
    ("missing_document","unavailable or changed"),
    ("duplicate","ambiguous shared"),
    ("conflict","load bases disagree"),
])
def test_shared_basis_rejects_false_qualification(tmp_path,monkeypatch,defect,pattern):
    raw,report,physical,store,records,shared=shared_fixture(
        tmp_path,monkeypatch,diagnostic=defect=="diagnostic")
    load=shared["load_basis"]
    extras=[]
    if defect=="missing_combination":
        load["wind_strength_combinations"].pop()
    elif defect=="site":
        load["site_ref"]="another site"
    elif defect=="missing_document":
        load["coefficient_domain_document_sha256"]="0"*64
    elif defect=="duplicate":
        second=deepcopy(shared)
        second["load_basis"]["standard_ref"]="other revision"
        extras.append(second)
    elif defect=="conflict":
        issued=records["whole_joint:N"]
        issued["load_basis"]=deepcopy(load)
        issued["load_basis"]["standard_ref"]="conflicting standard"
        extras.append(issued)
    select(raw,report,store,[shared,*extras])
    with pytest.raises(ValueError,match=pattern):
        replay(raw,report,physical)


def test_modern_issued_envelope_accepts_complete_common_basis(tmp_path, monkeypatch):
    raw, report, physical, store, records, shared = shared_fixture(tmp_path, monkeypatch)
    for record in records.values():
        record["load_basis"] = deepcopy(shared["load_basis"])
    select(raw, report, store, records.values())
    result = replay(raw, report, physical)
    assert result["load_basis"] == shared["load_basis"]
    assert result["all_items_within_issued_envelopes"]
    assert not result["capacity_approval"]


@pytest.mark.parametrize("defect,pattern", [
    ("omitted_wind", "omits or misclassifies"),
    ("different_site", "actual declared site"),
])
def test_modern_issued_envelope_cannot_bypass_common_basis(tmp_path, monkeypatch, defect, pattern):
    raw, report, physical, store, records, shared = shared_fixture(tmp_path, monkeypatch)
    issued = records["whole_joint:N"]
    issued["load_basis"] = deepcopy(shared["load_basis"])
    if defect == "omitted_wind":
        issued["load_basis"]["wind_strength_combinations"].pop()
    else:
        issued["load_basis"]["site_ref"] = "different project site"
    select(raw, report, store, [issued])
    with pytest.raises(ValueError, match=pattern):
        replay(raw, report, physical)

def test_diagnostic_uplift_explicitly_separate(tmp_path,monkeypatch):
    from app.services.calculators.roof_multiport_qualification import _validate_shared_load_basis
    raw,_,_,_,_,shared=shared_fixture(tmp_path,monkeypatch)
    raw["load_combinations"]["UP_DIAG"]={"SELF_WEIGHT":1.,"UPLIFT":1.}
    load=shared["load_basis"]
    load["combinations_sha256"]=digest(raw["load_combinations"])
    load["strength_combinations"].append("UP_DIAG")
    with pytest.raises(ValueError,match="diagnostic uplift"):
        _validate_shared_load_basis(raw,load,[],set())
    load["strength_combinations"].remove("UP_DIAG")
    load["comparison_combinations"]=["UP_DIAG"]
    _validate_shared_load_basis(raw,load,[],set())
    load["serviceability_combinations"].append("UP_DIAG")
    with pytest.raises(ValueError,match="disjoint"):
        _validate_shared_load_basis(raw,load,[],set())


def test_modern_limit_state_overlap_rejected(tmp_path,monkeypatch):
    from app.services.calculators.roof_multiport_qualification import _validate_shared_load_basis
    raw,_,_,_,_,shared=shared_fixture(tmp_path,monkeypatch)
    load=shared["load_basis"]
    load["serviceability_combinations"].append("THAI7_GRAVITY")
    with pytest.raises(ValueError,match="disjoint"):
        _validate_shared_load_basis(raw,load,[],set())


def test_reviewed_basis_still_requires_roof_live_minimum(tmp_path,monkeypatch):
    from app.services.calculators.roof_multiport_qualification import _validate_shared_load_basis
    raw,_,_,_,_,shared=shared_fixture(tmp_path,monkeypatch)
    raw["roof_normal_pressure_transfer"]["projected_vertical_kn_m2_by_case"]["ROOF_LIVE"]=-.1
    load=shared["load_basis"]
    load["pressure_source_sha256"]=digest(raw["roof_normal_pressure_transfer"])
    with pytest.raises(ValueError,match="below clause 11 minimum"):
        _validate_shared_load_basis(raw,load,[],set())
