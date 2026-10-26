"""Real calculator/evidence guards for source-owned branch conductor minima."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest
import pytest_asyncio

from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
    verify_electrical_evidence_manifest,
)
from app.services.calculators.evidence_contract import finalize_evidence_manifest
from app.services.calculators.orchestrator import calculate_house
from app.services.mep_design_basis import effective_mep_rules
from app.schemas.runtime_house_spec import RuntimeHouseSpec


def specification(load_type: str, minimum: float, phases: int) -> dict:
    raw = (
        Path(__file__).resolve().parents[1]
        / "fixtures/phase28i_report_20261016_recorded_input.json"
    ).read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    )
    spec = RuntimeHouseSpec.model_validate(
        json.loads(raw)["runtime_snapshot"]
    ).to_calculator_payload()
    spec["standard_profile"]["rules"]["electrical"][
        "minimum_branch_wire_mm2_by_load_type"
    ] = {
        "default": 1.5,
        load_type: minimum,
    }
    spec["electrical"] = {
        "supply": {"voltage": 230.0, "line_voltage": 400.0, "phases": phases},
        "loads": [
            {
                "circuit_id": "BRANCH",
                "name": "Explicit branch",
                "type": load_type,
                "power_w": 300.0,
                "connected_load_va": 300.0,
                "quantity": 1,
                "poles": phases,
                "phase": "3PH" if phases == 3 else "L1",
                "ampacity_derating_factor": 1.0,
            }
        ],
    }
    return spec


@pytest.mark.asyncio
@pytest.mark.parametrize("load_type", ["receptacle", "air_conditioner", "pump"])
@pytest.mark.parametrize(
    "status", ["derived_preliminary", "calculated", "profile_default"]
)
@pytest.mark.parametrize("minimum", [2.5, 4.0])
@pytest.mark.parametrize("phases", [1, 3])
@pytest.mark.parametrize("length", [2.0, 60.0])
async def test_direct_routed_recalculation_preserves_selected_profile_floor(
    load_type: str,
    status: str,
    minimum: float,
    phases: int,
    length: float,
) -> None:
    spec = specification(load_type, minimum, phases)
    load = spec["electrical"]["loads"][0]
    load.update(wire_mm2=16.0, wire_source_status=status, route_length_m=length)
    original = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [], result.errors
    (row,) = [
        row for row in result.electrical["circuits"] if row["circuit_id"] == "BRANCH"
    ]
    assert row["wire_mm2"] == minimum, "W1_DIRECT_ROUTED_PROFILE_MINIMUM_LOST"
    assert row["minimum_wire_size_mm2"] == minimum
    assert row["source_ref"]["minimum_wire_size_mm2"] == minimum
    assert row["wire_source_status"] == status
    assert row["ground_wire_mm2"] == minimum
    assert row["voltage_drop_pct"] <= row["voltage_drop_limit_pct"]
    assert row["conduit_within_limit"] is True
    assert spec == original, "W1_FROZEN_ENGINE_INPUT_MUTATED"


@pytest_asyncio.fixture
async def calculated() -> tuple[dict, dict]:
    spec = specification("receptacle", 2.5, 1)
    result = await calculate_house(spec)
    assert result.errors == []
    (row,) = [
        row for row in result.electrical["circuits"] if row["circuit_id"] == "BRANCH"
    ]
    assert row["wire_mm2"] == row["minimum_wire_size_mm2"] == 2.5
    return result.electrical, effective_mep_rules(spec, "electrical")


@pytest.mark.parametrize(
    "corruption",
    [
        "below",
        "top_conflict",
        "ref_conflict",
        "profile_conflict",
        "boolean",
        "zero",
        "negative",
        "unsupported",
        "nan",
        "infinity",
        "text",
        "empty",
    ],
)
def test_document_boundary_rejects_declared_minimum_conflicts(
    calculated, corruption: str
) -> None:
    electrical, rules = deepcopy(calculated)
    row = next(row for row in electrical["circuits"] if row["circuit_id"] == "BRANCH")
    if corruption == "below":
        row["wire_mm2"] = row["ground_wire_mm2"] = 1.5
    elif corruption == "top_conflict":
        row["minimum_wire_size_mm2"] = 4.0
    elif corruption == "ref_conflict":
        row["source_ref"]["minimum_wire_size_mm2"] = 4.0
    elif corruption == "profile_conflict":
        row["minimum_wire_size_mm2"] = row["source_ref"]["minimum_wire_size_mm2"] = 1.5
    else:
        bad = {
            "boolean": True,
            "zero": 0.0,
            "negative": -1.0,
            "unsupported": 12.0,
            "nan": float("nan"),
            "infinity": float("inf"),
            "text": "invalid",
            "empty": "",
        }[corruption]
        row["minimum_wire_size_mm2"] = row["source_ref"]["minimum_wire_size_mm2"] = bad
    original = deepcopy(electrical)
    with pytest.raises(
        ElectricalCalculationEvidenceError, match="(?i)minimum.*wire|wire.*minimum"
    ):
        resolve_electrical_document_source(electrical, rules)
    # NaN is deliberately invalid and is not itself an equality predicate.
    assert electrical["circuits"][0]["wire_mm2"] == original["circuits"][0]["wire_mm2"]


def test_missing_minimum_remains_explicit_gap_without_defaulting(calculated) -> None:
    electrical, rules = deepcopy(calculated)
    rules.pop("minimum_branch_wire_mm2_by_load_type")
    for row in electrical["circuits"]:
        row.pop("minimum_wire_size_mm2", None)
        row["source_ref"].pop("minimum_wire_size_mm2", None)
    resolved = resolve_electrical_document_source(electrical, rules)
    branch = next(row for row in resolved["circuits"] if row["circuit_id"] == "BRANCH")
    assert branch.get("minimum_wire_size_mm2") is None
    assert branch.get("minimum_wire_source_status") == "needs_data", (
        "W2_UNKNOWN_MINIMUM_WAS_NOT_DISCLOSED"
    )
    assert any(
        "minimum" in note.lower() and "BRANCH" in note
        for note in resolved["calculation_source_notes"]
    )


@pytest.mark.parametrize("mutation", ["conductor", "minimum_omitted", "minimum_lowered"])
def test_manifest_retains_and_independently_checks_profile_floor(calculated, mutation: str) -> None:
    electrical, rules = calculated
    resolved = resolve_electrical_document_source(electrical, rules)
    manifest = resolved["calculation_evidence_manifest"]
    entry = next(
        row
        for row in manifest["entries"]
        if row["evidence_id"] == "electrical.circuit.BRANCH"
    )
    assert entry["inputs"].get("minimum_wire_size_mm2") == 2.5, (
        "W2_MINIMUM_NOT_IN_EVIDENCE"
    )
    assert verify_electrical_evidence_manifest(manifest) == []
    invalid = deepcopy(manifest)
    target = next(
        row for row in invalid["entries"] if row["evidence_id"] == entry["evidence_id"]
    )
    target["outputs"]["wire_mm2"] = target["outputs"]["ground_wire_mm2"] = 1.5
    if mutation == "minimum_omitted":
        target["inputs"]["minimum_wire_size_mm2"] = None
        target["inputs"]["minimum_wire_source_status"] = "needs_data"
    elif mutation == "minimum_lowered":
        target["inputs"]["minimum_wire_size_mm2"] = 1.5
    invalid.pop("manifest_hash")
    invalid = finalize_evidence_manifest(invalid)
    errors = verify_electrical_evidence_manifest(invalid)
    assert any(
        "BRANCH" in error and "minimum" in error.lower() and "wire" in error.lower()
        for error in errors
    ), errors
