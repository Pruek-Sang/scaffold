from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

import pytest

from app.services.calculators.calculation_truth_audit import (
    build_calculation_truth_audit,
)
from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
    verify_electrical_evidence_manifest,
)
from app.services.calculators.evidence_contract import (
    CALCULATION_EVIDENCE_SCHEMA_V2,
    QUANTITY_EVIDENCE_SCHEMA_V2,
    authority_review_items,
    verify_evidence_contract,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.sanitary_document import (
    SanitaryCalculationEvidenceError,
    resolve_sanitary_document_source,
    verify_sanitary_evidence_manifest,
)
from app.services.calculators.structural_document import (
    StructuralCalculationEvidenceError,
    resolve_structural_document_source,
    verify_structural_evidence_manifest,
)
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
        "solar": {"roof_area_m2": 60.0},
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
    assert baseline_manifest["schema"] == CALCULATION_EVIDENCE_SCHEMA_V2
    assert verify_evidence_contract(baseline_manifest) == []
    assert baseline_manifest["formula_contract"]["registry_version"]
    assert all(
        {
            "formula_version",
            "formula_expression",
            "formula_checksum",
            "input_units",
            "output_units",
            "rounding_profile",
            "authority_refs",
            "authority_status",
            "source_refs",
        }
        <= set(entry)
        for entry in baseline_manifest["entries"]
    )

    baseline_sanitary_manifest = attached[0]["sanitary"][
        "calculation_evidence_manifest"
    ]
    larger_sanitary_manifest = attached[1]["sanitary"][
        "calculation_evidence_manifest"
    ]
    assert verify_sanitary_evidence_manifest(baseline_sanitary_manifest) == []
    assert verify_sanitary_evidence_manifest(larger_sanitary_manifest) == []
    for manifest in (baseline_sanitary_manifest, larger_sanitary_manifest):
        persisted = json.loads(json.dumps(manifest))
        assert verify_sanitary_evidence_manifest(persisted) == []
        assert persisted["manifest_hash"] == _manifest_hash(persisted)
    assert attached[0]["sanitary"]["fixture_count"] == 4
    assert attached[1]["sanitary"]["fixture_count"] == 8
    assert baseline_sanitary_manifest["manifest_hash"] != (
        larger_sanitary_manifest["manifest_hash"]
    )
    baseline_structural = attached[0]["civil"]
    larger_structural = attached[1]["civil"]
    baseline_structural_manifest = baseline_structural[
        "calculation_evidence_manifest"
    ]
    larger_structural_manifest = larger_structural[
        "calculation_evidence_manifest"
    ]
    assert verify_structural_evidence_manifest(baseline_structural_manifest) == []
    assert verify_structural_evidence_manifest(larger_structural_manifest) == []
    assert baseline_structural["total_dead_load_kn"] != larger_structural[
        "total_dead_load_kn"
    ]
    assert baseline_structural_manifest["manifest_hash"] != (
        larger_structural_manifest["manifest_hash"]
    )
    assert attached[0]["boq"]["quantity_evidence_manifest"]["schema"] == (
        QUANTITY_EVIDENCE_SCHEMA_V2
    )
    assert verify_evidence_contract(
        attached[0]["boq"]["quantity_evidence_manifest"],
        accepted_schemas={QUANTITY_EVIDENCE_SCHEMA_V2},
    ) == []


@pytest.mark.asyncio
async def test_formula_contract_rejects_metadata_tampering_with_rehashed_manifest() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "living-formula-contract",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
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
        if entry["formula_id"] == "scaffold.electrical.branch-circuit/1"
    )
    branch["output_units"]["wire_mm2"] = "m2"
    branch["formula_checksum"] = "0" * 64
    manifest["manifest_hash"] = _manifest_hash(manifest)

    errors = verify_evidence_contract(manifest)

    assert any("output_units" in error for error in errors)
    assert any("formula_checksum" in error for error in errors)
    assert "manifest_hash does not match payload" not in errors


@pytest.mark.asyncio
async def test_unconfirmed_standard_mapping_is_visible_not_false_compliance() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "bath-authority-review",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            }
        ],
    }
    calculated = await calculate_house(spec)
    attached = _attach_calculation_evidence(
        calculated.to_dict(),
        _runtime_snapshot(spec),
    )

    electrical_reviews = authority_review_items(
        attached["electrical"]["calculation_evidence_manifest"]
    )
    sanitary_reviews = authority_review_items(
        attached["sanitary"]["calculation_evidence_manifest"]
    )

    assert electrical_reviews
    assert sanitary_reviews
    assert all("authority_status" in item for item in electrical_reviews)
    assert attached["electrical"]["calculation_evidence_manifest"][
        "formula_contract"
    ]["status"] == "NEEDS_REVIEW"


@pytest.mark.asyncio
async def test_calculation_truth_audit_requires_all_disciplines_and_one_basis() -> None:
    spec = {
        "floors": 1,
        "occupants": 3,
        "rooms": [
            {
                "id": "kitchen-truth-audit",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
            {
                "id": "bath-truth-audit",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            },
        ],
    }
    calculated = await calculate_house(spec)
    attached = _attach_calculation_evidence(
        calculated.to_dict(),
        _runtime_snapshot(spec),
    )

    report = build_calculation_truth_audit(attached)

    assert report["truth_status"] == "PASS"
    assert report["final_status"] == "NEEDS_REVIEW"
    assert report["design_basis_hash"]
    assert {row["discipline"] for row in report["disciplines"]} == {
        "electrical",
        "sanitary",
        "structural",
        "boq",
    }
    assert all(
        row["independent_recompute_status"] == "PASS"
        and row["formula_contract_status"] == "PASS"
        for row in report["disciplines"]
    )

    missing_boq = deepcopy(attached)
    missing_boq.pop("boq")
    failed = build_calculation_truth_audit(missing_boq)
    assert failed["truth_status"] == "FAIL"
    assert "boq evidence manifest is missing" in failed["errors"]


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


@pytest.mark.parametrize("phase_count,phase,live_poles,physical_poles", [
    (1, "L1", 1, 2), (3, "ABC", 3, 4), (3, "B", 1, 2), (3, "L3", 1, 2),
])
def test_neutral_pole_preserves_physical_count_without_changing_calculation(
    phase_count: int, phase: str, live_poles: int, physical_poles: int,
) -> None:
    rules = _runtime_snapshot({})["mep_design_basis"]["effective_rules"]["electrical"]
    source = {
        "phases": phase_count, "voltage_ln": 230, "voltage_ll": 400,
        "circuits": [{"circuit_id": "C-01", "power_w": 9000, "phase": phase,
                      "poles": live_poles}],
    }
    before = resolve_electrical_document_source(source, rules)
    source["circuits"][0]["poles"] = physical_poles
    after = resolve_electrical_document_source(source, rules)
    assert after["circuits"][0]["poles"] == physical_poles
    for field in ("current_a", "conductor_count", "phase_columns", "breaker_a", "wire_mm2"):
        assert before["circuits"][0][field] == after["circuits"][0][field]
    assert before["phase_totals_va"] == after["phase_totals_va"]
    manifest = after["calculation_evidence_manifest"]
    assert verify_electrical_evidence_manifest(manifest) == []
    entry = next(item for item in manifest["entries"] if item["evidence_id"] == "electrical.circuit.C-01")
    assert entry["inputs"]["poles"] == physical_poles
    bad_poles = deepcopy(manifest)
    bad_entry = next(item for item in bad_poles["entries"] if item["evidence_id"] == "electrical.circuit.C-01")
    bad_entry["inputs"]["poles"] = True
    bad_poles["manifest_hash"] = _manifest_hash(bad_poles)
    assert any("poles must be an integer" in error for error in verify_electrical_evidence_manifest(bad_poles))
    # Rehashed evidence must still fail when a neutral is wrongly counted as a fourth phase.
    entry["outputs"]["current_a"] = round(9000 / (4 * 230), 2)
    manifest["manifest_hash"] = _manifest_hash(manifest)
    assert any("current_a does not reconcile" in error for error in verify_electrical_evidence_manifest(manifest))


@pytest.mark.parametrize("phase_count,phase,poles", [
    (1, "L1", True), (1, "L1", 1.5), (1, "L1", 0), (1, "L1", 3),
    (3, "ABC", 2), (3, "B", 4), (3, "ABC", 5), (3, "ABC", float("nan")),
])
def test_circuit_projection_rejects_invalid_or_contradictory_pole_inputs(
    phase_count: int, phase: str, poles: object,
) -> None:
    rules = _runtime_snapshot({})["mep_design_basis"]["effective_rules"]["electrical"]
    with pytest.raises(ElectricalCalculationEvidenceError, match="poles"):
        resolve_electrical_document_source({
            "phases": phase_count,
            "circuits": [{"circuit_id": "C-01", "power_w": 9000, "phase": phase, "poles": poles}],
        }, rules)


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


@pytest.mark.asyncio
async def test_sanitary_manifest_rejects_fixture_and_pump_tampering() -> None:
    spec = {
        "floors": 1,
        "occupants": 3,
        "rooms": [
            {
                "id": "bath-1",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.4,
                "length": 2.8,
            }
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }
    calculated = await calculate_house(spec)
    snapshot = _runtime_snapshot(spec)
    attached = _attach_calculation_evidence(calculated.to_dict(), snapshot)
    manifest = deepcopy(attached["sanitary"]["calculation_evidence_manifest"])
    aggregate = manifest["entries"][0]
    aggregate["inputs"]["fixtures"][0]["wsfu"] += 1.0
    aggregate["outputs"]["pump_power_w"] += 100.0
    manifest["manifest_hash"] = _manifest_hash(manifest)

    errors = verify_sanitary_evidence_manifest(manifest)

    assert any("wsfu does not reconcile" in error for error in errors)
    assert any("pump_power_w does not reconcile" in error for error in errors)
    assert "manifest_hash does not match payload" not in errors


@pytest.mark.asyncio
async def test_structural_manifest_rejects_room_and_footing_tampering() -> None:
    spec = {
        "floors": 1,
        "occupants": 3,
        "rooms": [
            {
                "id": "living-structural",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
            },
            {
                "id": "kitchen-structural",
                "name": "Kitchen",
                "type": "kitchen",
                "floor_number": 1,
                "width": 3.0,
                "length": 4.0,
            },
        ],
    }
    calculated = await calculate_house(spec)
    attached = _attach_calculation_evidence(
        calculated.to_dict(), _runtime_snapshot(spec)
    )
    manifest = deepcopy(attached["civil"]["calculation_evidence_manifest"])
    outputs = manifest["entries"][0]["outputs"]
    outputs["room_loads"][0]["dead_load_kn"] += 10.0
    outputs["footing"]["width_m"] += 1.0
    manifest["manifest_hash"] = _manifest_hash(manifest)

    errors = verify_structural_evidence_manifest(manifest)

    assert any("room_loads[0].dead_load_kn does not reconcile" in error for error in errors)
    assert any("footing.width_m does not reconcile" in error for error in errors)
    assert "manifest_hash does not match payload" not in errors


@pytest.mark.asyncio
async def test_structural_source_rejects_unfrozen_seismic_defaults() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "bed-structural",
                "name": "Bedroom",
                "type": "bedroom",
                "floor_number": 1,
                "width": 3.5,
                "length": 4.0,
            }
        ],
    }
    calculated = await calculate_house(spec)
    civil = calculated.to_dict()["civil"]
    civil["seismic_design"] = {
        "seismic_zone": "Zone 2",
        "pga_g": 0.20,
    }

    with pytest.raises(
        StructuralCalculationEvidenceError,
        match="explicit frozen site data",
    ):
        resolve_structural_document_source(civil, _runtime_snapshot(spec))


@pytest.mark.asyncio
async def test_frozen_sanitary_source_rejects_stale_fixture_slope() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "bath-1",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.4,
                "length": 2.8,
            }
        ],
    }
    calculated = await calculate_house(spec)
    snapshot = _runtime_snapshot(spec)
    sanitary = calculated.to_dict()["sanitary"]
    sanitary["fixtures"][0]["slope_label"] = "1:5"

    with pytest.raises(
        SanitaryCalculationEvidenceError,
        match="slope_label",
    ):
        resolve_sanitary_document_source(
            sanitary,
            snapshot["mep_design_basis"]["effective_rules"]["sanitary"],
            design_basis_hash=snapshot["mep_design_basis"]["design_basis_hash"],
        )


@pytest.mark.asyncio
async def test_legacy_sanitary_basis_projects_traceable_riser_compatibility() -> None:
    spec = {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "bath-legacy",
                "name": "Legacy Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.4,
                "length": 2.8,
            }
        ],
    }
    calculated = await calculate_house(spec)
    snapshot = _runtime_snapshot(spec)
    sanitary = calculated.to_dict()["sanitary"]
    rules = deepcopy(snapshot["mep_design_basis"]["effective_rules"]["sanitary"])
    sanitary["route_constraints"].pop("riser_supply_diameter_mm", None)
    rules.pop("riser_supply_diameter_mm", None)

    resolved = resolve_sanitary_document_source(
        sanitary,
        rules,
        design_basis_hash=snapshot["mep_design_basis"]["design_basis_hash"],
    )

    constraints = resolved["route_constraints"]
    assert constraints["riser_supply_diameter_mm"] == 25
    assert constraints["source_status"] == "calculated_compatibility"
    assert constraints["compatibility_projection"] == {
        "formula_id": "scaffold.sanitary.riser-supply-compatibility/1",
        "field": "riser_supply_diameter_mm",
        "input_supply_diameter_mm": 20,
        "minimum_residential_riser_mm": 25,
        "reason": "legacy_frozen_profile_missing_field",
    }
    assert verify_sanitary_evidence_manifest(
        resolved["calculation_evidence_manifest"]
    ) == []

    tampered = deepcopy(resolved["calculation_evidence_manifest"])
    tampered["entries"][0]["inputs"]["route_constraints"][
        "riser_supply_diameter_mm"
    ] = 32
    tampered["manifest_hash"] = _manifest_hash(tampered)
    assert "riser_supply_diameter_mm does not reconcile" in (
        verify_sanitary_evidence_manifest(tampered)
    )
