"""Actual API C/G results: verify run-bound evidence before physical semantics."""
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.services.mep_design_basis import hash_mep_design_basis
from tests.helpers.same_spec_mep_source import assert_same_physical_mep_basis
from tests.integration.test_phase28h_design_run_roundtrip import (
    _engineering_values_hash,
    _semantic_result_hash,
)


@pytest.fixture
def actual():
    body = (Path(__file__).parents[1] / "fixtures/phase28i_same_spec_actual_api_20261117.zip").read_bytes()
    assert sha256(body).hexdigest() == "3e36c18670610e049774899251bc4d3dfdbab7e1165a8127810f87db79274623"
    with ZipFile(io.BytesIO(body)) as bundle:
        assert bundle.namelist() == ["semantic-roundtrip-source.json"]
        source = bundle.read("semantic-roundtrip-source.json")
    assert sha256(source).hexdigest() == "1f69ad00c49c26459079378345b97e88eca889f4de729801ba470ec9ebe34d78"
    record = json.loads(source)
    assert record["scope"] == "ACTUAL_SAME_SPEC_API_RESULTS_BEFORE_UNCHANGED_SEMANTIC_ASSERT"
    for key in ("calc_c", "calc_g"):
        assert "coordination_devices" not in record[key]["electrical"]
    return record


def _november_result_hash(actual, run):
    """The pinned November capture predates the persisted device graph."""
    calc = actual[f"calc_{run}"]
    assert "coordination_devices" not in calc["electrical"]
    return _engineering_values_hash(deepcopy(calc["electrical"]), calc["solar"], actual[f"boq_{run}"])


@pytest.mark.parametrize("run", ["c", "g"])
def test_current_result_hash_rejects_archived_runs_without_device_lineage(actual, run):
    with pytest.raises(KeyError, match="coordination_devices"):
        _semantic_result_hash(actual[f"run_{run}"]["id"], actual[f"calc_{run}"], actual[f"boq_{run}"])


def test_actual_repeated_run_proofs_validate_and_physical_basis_is_identical(actual):
    before = deepcopy(actual)
    basis = assert_same_physical_mep_basis(actual["run_c"], actual["run_g"], actual["calc_c"], actual["calc_g"])
    assert basis["program"]["has_ev"]["value"] is True and basis["program"]["bathroom_count"]["value"] == 3
    assert actual == before


def test_actual_same_source_engineering_result_digest_is_repeatable(actual):
    before = deepcopy(actual)
    assert_same_physical_mep_basis(actual["run_c"], actual["run_g"], actual["calc_c"], actual["calc_g"])
    assert _november_result_hash(actual, "c") == _november_result_hash(actual, "g"), (
        "SAME_SPEC_RUN_PROOF_IS_NOT_AN_ENGINEERING_VALUE")
    assert actual == before


@pytest.mark.parametrize("section,field", [("electrical", "main_current_a"), ("solar", "target_daily_kwh"), ("boq", "quantity")])
def test_actual_numeric_or_quantity_change_is_never_normalized(actual, section, field):
    expected = _november_result_hash(actual, "c")
    if section == "boq":
        actual["boq_c"]["items"][0][field] += 1
    else:
        actual["calc_c"][section][field] += 1
    assert _november_result_hash(actual, "c") != expected, "ENGINEERING_VALUE_MASKED_BY_LINEAGE"


def test_rehashed_actual_physical_basis_mutation_is_still_rejected(actual):
    basis = actual["run_g"]["input_snapshot"]["mep_design_basis"]
    basis["electrical"]["voltage"] += 1
    basis["design_basis_hash"] = hash_mep_design_basis(basis)
    with pytest.raises(AssertionError, match="SAME_SPEC_PHYSICAL_MEP_SOURCE_CHANGED"):
        assert_same_physical_mep_basis(actual["run_c"], actual["run_g"], actual["calc_c"], actual["calc_g"])


def test_actual_floor_proof_binding_cannot_be_stripped_without_validation(actual):
    basis = actual["run_g"]["input_snapshot"]["mep_design_basis"]
    basis["electrical_spatial_source"]["floors"][0]["floor_plate_source"]["design_run_id"] = actual["run_c"]["id"]
    basis["design_basis_hash"] = hash_mep_design_basis(basis)
    with pytest.raises(AssertionError, match="SAME_SPEC_FROZEN_PROFILE_BINDING"):
        assert_same_physical_mep_basis(actual["run_c"], actual["run_g"], actual["calc_c"], actual["calc_g"])


def test_actual_valid_manifest_from_other_run_cannot_be_rebound(actual):
    actual["calc_g"]["electrical"]["calculation_evidence_manifest"] = deepcopy(
        actual["calc_c"]["electrical"]["calculation_evidence_manifest"])
    with pytest.raises(AssertionError, match="SAME_SPEC_MANIFEST_BASIS_BINDING"):
        assert_same_physical_mep_basis(actual["run_c"], actual["run_g"], actual["calc_c"], actual["calc_g"])


def test_actual_corrupt_evidence_manifest_cannot_be_normalized(actual):
    actual["calc_c"]["electrical"]["calculation_evidence_manifest"]["manifest_hash"] = "0" * 64
    with pytest.raises(AssertionError, match="SEMANTIC_EVIDENCE_INVALID"):
        _november_result_hash(actual, "c")
