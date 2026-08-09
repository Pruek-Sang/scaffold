from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

import pytest

from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
    verify_electrical_evidence_manifest,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.design_runs import _attach_calculation_evidence
from app.services.mep_design_basis import build_mep_design_basis


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep this pure calculation oracle independent from DB role seeding."""


def _runtime_snapshot(spec: dict[str, Any]) -> dict[str, Any]:
    snapshot = deepcopy(spec)
    snapshot.setdefault(
        "standard_profile",
        {"id": "phase28-test", "version": "1", "rules": {}},
    )
    snapshot["mep_design_basis"] = build_mep_design_basis(snapshot)
    return snapshot


def _manifest_hash(manifest: dict[str, Any]) -> str:
    stable = deepcopy(manifest)
    stable.pop("manifest_hash", None)
    payload = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@pytest.mark.asyncio
async def test_real_calculator_inputs_produce_distinct_verified_evidence() -> None:
    baseline = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "living-1",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
            },
            {
                "id": "bath-1",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }
    larger = {
        "floors": 2,
        "occupants": 5,
        "rooms": [
            *baseline["rooms"],
            {
                "id": "bed-1",
                "name": "Bedroom 1",
                "type": "bedroom",
                "floor_number": 2,
                "width": 3.8,
                "length": 4.0,
            },
            {
                "id": "bath-2",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.4,
                "length": 3.0,
            },
        ],
        "has_solar": True,
        "electrical": {
            "supply": {"voltage": 230, "line_voltage": 400, "phases": 3}
        },
    }

    attached: list[dict[str, Any]] = []
    for spec in (baseline, larger):
        calculated = await calculate_house(spec)
        snapshot = _runtime_snapshot(spec)
        attached.append(_attach_calculation_evidence(calculated.to_dict(), snapshot))

    baseline_electrical = attached[0]["electrical"]
    larger_electrical = attached[1]["electrical"]
    baseline_manifest = baseline_electrical["calculation_evidence_manifest"]
    larger_manifest = larger_electrical["calculation_evidence_manifest"]

    assert verify_electrical_evidence_manifest(baseline_manifest) == []
    assert verify_electrical_evidence_manifest(larger_manifest) == []
    assert baseline_electrical["phase_count"] == 1
    assert larger_electrical["phase_count"] == 3
    assert baseline_electrical["total_connected_va"] != larger_electrical["total_connected_va"]
    assert baseline_manifest["manifest_hash"] != larger_manifest["manifest_hash"]
    assert baseline_manifest["design_basis_hash"] != larger_manifest["design_basis_hash"]


@pytest.mark.asyncio
async def test_manifest_oracle_rejects_tampering_even_with_recomputed_hash() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "kitchen-1",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            }
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }
    calculated = await calculate_house(spec)
    attached = _attach_calculation_evidence(
        calculated.to_dict(),
        _runtime_snapshot(spec),
    )
    manifest = deepcopy(attached["electrical"]["calculation_evidence_manifest"])
    branch = next(
        entry
        for entry in manifest["entries"]
        if entry["evidence_id"].startswith("electrical.circuit.")
    )
    branch["outputs"]["current_a"] += 10.0
    manifest["manifest_hash"] = _manifest_hash(manifest)

    errors = verify_electrical_evidence_manifest(manifest)

    assert any("current_a does not reconcile" in error for error in errors)
    assert "manifest_hash does not match payload" not in errors


def test_calculation_evidence_requires_frozen_design_basis() -> None:
    with pytest.raises(ValueError, match="frozen MEP design basis"):
        _attach_calculation_evidence({"electrical": {"circuits": []}}, {})


def test_unversioned_legacy_aggregate_is_recomputed_with_audit_note() -> None:
    resolved = resolve_electrical_document_source(
        {
            "demand_factor": 0.8,
            "total_connected_va": 1.0,
            "total_demand_va": 1.0,
            "circuits": [
                {
                    "circuit_id": "C-01",
                    "power_w": 1000.0,
                    "mcb_a": 10.0,
                    "wire_mm2": 1.5,
                }
            ],
        },
        _runtime_snapshot({})["mep_design_basis"]["effective_rules"]["electrical"],
    )

    assert resolved["total_connected_va"] == 1000.0
    assert resolved["total_demand_va"] == 800.0
    assert any(
        "legacy total connected load replaced" in note
        for note in resolved["calculation_source_notes"]
    )


def test_frozen_design_run_rejects_stale_aggregate() -> None:
    rules = _runtime_snapshot({})["mep_design_basis"]["effective_rules"]["electrical"]

    with pytest.raises(
        ElectricalCalculationEvidenceError,
        match="total connected load does not reconcile",
    ):
        resolve_electrical_document_source(
            {
                "demand_factor": 0.8,
                "total_connected_va": 1.0,
                "circuits": [
                    {
                        "circuit_id": "C-01",
                        "power_w": 1000.0,
                        "mcb_a": 10.0,
                        "wire_mm2": 1.5,
                    }
                ],
            },
            rules,
            design_basis_hash="frozen-design-basis",
        )
