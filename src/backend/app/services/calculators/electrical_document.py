"""Calculator-owned projection for electrical drawing and schedule models.

The production orchestrator already emits complete circuit calculations.  This
module keeps legacy calculation snapshots usable without letting document
models silently invent engineering values.  Any value derived here carries a
formula ID in the calculation evidence manifest.
"""

from __future__ import annotations

import json
import math
from copy import deepcopy
from hashlib import sha256
from typing import Any

from app.services.calculators.breaker_sizer import (
    select_breaker,
    select_main_breaker,
)
from app.services.calculators.constants import (
    AMPACITY_TABLE,
    MCB_RATINGS,
)
from app.services.calculators.evidence_contract import (
    CALCULATION_EVIDENCE_SCHEMA_V1,
    CALCULATION_EVIDENCE_SCHEMA_V2,
    finalize_evidence_manifest,
    verify_evidence_contract,
)
from app.services.calculators.wire_sizer import (
    declared_minimum_branch_conductor_size,
    select_protective_conductor_size,
    select_wire_size,
)


EVIDENCE_SCHEMA = CALCULATION_EVIDENCE_SCHEMA_V2


class ElectricalCalculationEvidenceError(ValueError):
    """Raised when a calculation snapshot cannot be reconciled honestly."""


def resolve_electrical_document_source(
    electrical: dict[str, Any],
    rules: dict[str, Any],
    *,
    design_basis_hash: str = "",
) -> dict[str, Any]:
    """Return a complete calculator-owned source for electrical documents."""

    resolved = deepcopy(electrical)
    existing_manifest = resolved.get("calculation_evidence_manifest")
    if isinstance(existing_manifest, dict):
        existing_errors = verify_electrical_evidence_manifest(existing_manifest)
        if existing_errors:
            raise ElectricalCalculationEvidenceError(
                "Existing electrical calculation evidence failed verification: "
                + "; ".join(existing_errors)
            )
    strict_aggregate_source = bool(design_basis_hash) or isinstance(
        existing_manifest, dict
    )
    phase_count = _phase_count(resolved, rules)
    voltage_ln = _line_neutral_voltage(resolved, rules, phase_count)
    voltage_ll = _line_line_voltage(resolved, rules, phase_count, voltage_ln)
    default_demand_factor = _to_float(
        resolved.get("demand_factor") or resolved.get("overall_factor"),
        1.0,
    )
    raw_circuits = _raw_circuits(resolved)
    if not raw_circuits:
        resolved["circuits"] = []
        return resolved

    entries: list[dict[str, Any]] = []
    notes: list[str] = []
    circuits = [
        _resolve_circuit(
            raw,
            index=index,
            phase_count=phase_count,
            voltage_ln=voltage_ln,
            voltage_ll=voltage_ll,
            rules=rules,
            default_demand_factor=default_demand_factor,
            entries=entries,
            notes=notes,
        )
        for index, raw in enumerate(raw_circuits, start=1)
    ]

    connected = round(sum(float(row["connected_load_va"]) for row in circuits), 2)
    demand = round(sum(float(row["demand_load_va"]) for row in circuits), 2)
    _reconcile_aggregate_scalar(
        resolved.get("total_connected_va"),
        connected,
        label="total connected load",
        strict=strict_aggregate_source,
        notes=notes,
    )
    _reconcile_aggregate_scalar(
        resolved.get("total_demand_va"),
        demand,
        label="total demand load",
        strict=strict_aggregate_source,
        notes=notes,
    )

    phase_totals = _phase_totals(circuits, phase_count=phase_count)
    phase_currents = {
        phase: round(value / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, value in phase_totals.items()
    }
    phase_demand_totals = _phase_demand_totals(circuits, phase_count=phase_count)
    phase_demand_currents = {
        phase: round(value / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, value in phase_demand_totals.items()
    }
    _assert_phase_map_matches(
        resolved.get("phase_totals_va"),
        phase_totals,
        label="phase connected totals",
    )
    _assert_phase_map_matches(
        resolved.get("phase_demand_totals_va"),
        phase_demand_totals,
        label="phase demand totals",
    )
    _assert_phase_map_matches(
        resolved.get("phase_demand_currents_a"),
        phase_demand_currents,
        label="phase demand currents",
    )

    main_current_basis = (
        "max_phase_demand_va_over_voltage_ln"
        if phase_count == 3
        else "single_phase_demand_va_over_voltage_ln"
    )
    main_current = (
        max(phase_demand_currents.values(), default=0.0)
        if phase_count == 3
        else phase_demand_currents.get("L1", 0.0)
    )
    _assert_main_current_matches(resolved.get("main_current_a"), main_current)
    raw_basis = str(resolved.get("main_current_basis") or main_current_basis)
    if raw_basis != main_current_basis:
        raise ElectricalCalculationEvidenceError(
            f"Main current basis {raw_basis!r} does not match {main_current_basis!r}."
        )

    main_breaker = _main_breaker(resolved)
    if main_breaker <= 0:
        main_breaker, _ = select_main_breaker(main_current)
        notes.append("Main breaker derived by calculator compatibility projection.")
        _append_entry(
            entries,
            evidence_id="electrical.main_breaker",
            formula_id="scaffold.electrical.main-breaker-selection/1",
            inputs={"main_current_a": round(main_current, 2)},
            outputs={"main_breaker_a": main_breaker},
            unit="A",
            source_refs=[{"source_field": "electrical.main_current_a"}],
            status="calculated_compatibility",
        )
    if main_breaker + 0.01 < main_current:
        raise ElectricalCalculationEvidenceError(
            f"Main breaker {main_breaker:g} A is below main current {main_current:g} A."
        )

    spare_pct = _to_float(resolved.get("spare_capacity_pct"), None)
    if spare_pct is None:
        spare_pct = (
            (main_breaker - main_current) / main_breaker * 100.0
            if main_breaker > 0
            else 0.0
        )

    _append_entry(
        entries,
        evidence_id="electrical.aggregate",
        formula_id="scaffold.electrical.panel-aggregation/1",
        inputs={
            "circuits": [
                {
                    "circuit_id": row["circuit_id"],
                    "connected_load_va": row["connected_load_va"],
                    "demand_load_va": row["demand_load_va"],
                    "demand_factor": row["demand_factor"],
                    "phase": row["phase"],
                    "poles": row["poles"],
                    "phase_columns": row["phase_columns"],
                }
                for row in circuits
            ],
            "voltage_ln": voltage_ln,
            "phase_count": phase_count,
        },
        outputs={
            "total_connected_va": connected,
            "total_demand_va": demand,
            "phase_totals_va": phase_totals,
            "phase_demand_totals_va": phase_demand_totals,
            "phase_demand_currents_a": phase_demand_currents,
            "main_current_a": round(main_current, 2),
        },
        unit="mixed",
        source_refs=[{"source_field": "electrical.circuits"}],
        status="calculated",
    )

    resolved.update(
        {
            "phase_count": phase_count,
            "phases": phase_count,
            "voltage_ln": voltage_ln,
            "voltage_ll": voltage_ll,
            "circuits": circuits,
            "total_connected_va": connected,
            "total_demand_va": demand,
            "demand_factor": round(demand / connected, 4) if connected else 0.0,
            "phase_totals_va": phase_totals,
            "phase_currents_a": phase_currents,
            "phase_demand_totals_va": phase_demand_totals,
            "phase_demand_currents_a": phase_demand_currents,
            "main_current_a": round(main_current, 2),
            "main_current_basis": main_current_basis,
            "main_breaker_a": round(main_breaker, 2),
            "spare_capacity_pct": round(float(spare_pct), 1),
            "calculation_source_notes": notes,
        }
    )
    manifest = finalize_evidence_manifest({
        "schema": EVIDENCE_SCHEMA,
        "discipline": "electrical",
        "design_basis_hash": design_basis_hash,
        "entries": entries,
    })
    resolved["calculation_evidence_manifest"] = manifest
    return resolved


def verify_electrical_evidence_manifest(manifest: dict[str, Any]) -> list[str]:
    """Independently recompute aggregate values recorded in the manifest."""

    errors: list[str] = []
    schema = manifest.get("schema")
    if schema not in {EVIDENCE_SCHEMA, CALCULATION_EVIDENCE_SCHEMA_V1}:
        errors.append("manifest schema is invalid")
    if manifest.get("discipline") != "electrical":
        errors.append("manifest discipline is invalid")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        return ["manifest entries must be a list"]
    aggregate = next(
        (
            entry
            for entry in entries
            if isinstance(entry, dict)
            and entry.get("formula_id") == "scaffold.electrical.panel-aggregation/1"
        ),
        None,
    )
    if not isinstance(aggregate, dict):
        return ["electrical aggregate evidence is missing"]
    inputs = aggregate.get("inputs")
    outputs = aggregate.get("outputs")
    if not isinstance(inputs, dict) or not isinstance(outputs, dict):
        return ["electrical aggregate inputs/outputs are invalid"]
    circuits = inputs.get("circuits")
    if not isinstance(circuits, list):
        return ["electrical aggregate circuits are invalid"]

    phase_count = _oracle_int(inputs.get("phase_count"), "phase_count", errors)
    voltage_ln = _oracle_float(inputs.get("voltage_ln"), "voltage_ln", errors)
    connected = 0.0
    demand = 0.0
    expected_connected_phases = (
        {"A": 0.0, "B": 0.0, "C": 0.0}
        if phase_count == 3
        else {"L1": 0.0}
    )
    expected_demand_phases = dict(expected_connected_phases)
    aggregate_ids: set[str] = set()
    for index, raw_row in enumerate(circuits, start=1):
        if not isinstance(raw_row, dict):
            errors.append(f"aggregate circuit {index} is invalid")
            continue
        circuit_id = str(raw_row.get("circuit_id") or f"row-{index}")
        if circuit_id in aggregate_ids:
            errors.append(f"duplicate aggregate circuit_id {circuit_id}")
        aggregate_ids.add(circuit_id)
        load_va = _oracle_float(
            raw_row.get("connected_load_va"),
            f"{circuit_id}.connected_load_va",
            errors,
        )
        demand_va = _oracle_float(
            raw_row.get("demand_load_va"),
            f"{circuit_id}.demand_load_va",
            errors,
        )
        demand_factor = _oracle_float(
            raw_row.get("demand_factor"),
            f"{circuit_id}.demand_factor",
            errors,
        )
        if abs(demand_va - load_va * demand_factor) > 0.05:
            errors.append(f"{circuit_id}.demand_load_va does not reconcile")
        connected += load_va
        demand += demand_va
        _oracle_accumulate_phase(
            expected_connected_phases,
            raw_row,
            load_va,
            phase_count=phase_count,
            circuit_id=circuit_id,
            errors=errors,
        )
        _oracle_accumulate_phase(
            expected_demand_phases,
            raw_row,
            demand_va,
            phase_count=phase_count,
            circuit_id=circuit_id,
            errors=errors,
        )

    connected = round(connected, 2)
    demand = round(demand, 2)
    _oracle_compare_scalar(
        outputs.get("total_connected_va"), connected, "total_connected_va", errors
    )
    _oracle_compare_scalar(
        outputs.get("total_demand_va"), demand, "total_demand_va", errors
    )
    expected_connected_phases = {
        phase: round(value, 2)
        for phase, value in expected_connected_phases.items()
    }
    expected_demand_phases = {
        phase: round(value, 2)
        for phase, value in expected_demand_phases.items()
    }
    _oracle_compare_map(
        outputs.get("phase_totals_va"),
        expected_connected_phases,
        "phase_totals_va",
        errors,
    )
    _oracle_compare_map(
        outputs.get("phase_demand_totals_va"),
        expected_demand_phases,
        "phase_demand_totals_va",
        errors,
    )
    expected_demand_currents = {
        phase: round(value / voltage_ln, 2) if voltage_ln > 0 else 0.0
        for phase, value in expected_demand_phases.items()
    }
    _oracle_compare_map(
        outputs.get("phase_demand_currents_a"),
        expected_demand_currents,
        "phase_demand_currents_a",
        errors,
    )
    expected_main_current = (
        max(expected_demand_currents.values(), default=0.0)
        if phase_count == 3
        else expected_demand_currents.get("L1", 0.0)
    )
    _oracle_compare_scalar(
        outputs.get("main_current_a"),
        expected_main_current,
        "main_current_a",
        errors,
    )

    branch_entries = {
        str(entry.get("evidence_id", "")).removeprefix("electrical.circuit."): entry
        for entry in entries
        if isinstance(entry, dict)
        and str(entry.get("evidence_id", "")).startswith("electrical.circuit.")
    }
    if set(branch_entries) != aggregate_ids:
        errors.append("branch evidence IDs do not match aggregate circuit IDs")
    for circuit_id, entry in branch_entries.items():
        _verify_branch_entry(circuit_id, entry, errors)

    stable = deepcopy(manifest)
    recorded_hash = str(stable.pop("manifest_hash", ""))
    if recorded_hash != _hash_payload(stable):
        errors.append("manifest_hash does not match payload")
    if schema == EVIDENCE_SCHEMA:
        errors.extend(verify_evidence_contract(manifest))
    return errors


def _verify_branch_entry(
    circuit_id: str,
    entry: dict[str, Any],
    errors: list[str],
) -> None:
    inputs = entry.get("inputs")
    outputs = entry.get("outputs")
    if not isinstance(inputs, dict) or not isinstance(outputs, dict):
        errors.append(f"{circuit_id} branch evidence is invalid")
        return
    load_va = _oracle_float(
        inputs.get("connected_load_va"),
        f"{circuit_id}.connected_load_va",
        errors,
    )
    voltage_ln = _oracle_float(
        inputs.get("voltage_ln"), f"{circuit_id}.voltage_ln", errors
    )
    voltage_ll = _oracle_float(
        inputs.get("voltage_ll"), f"{circuit_id}.voltage_ll", errors
    )
    poles = _oracle_int(inputs.get("poles"), f"{circuit_id}.poles", errors)
    conductor_count = _oracle_int(
        inputs.get("conductor_count"),
        f"{circuit_id}.conductor_count",
        errors,
    )
    output_conductor_count = _oracle_int(
        outputs.get("conductor_count"),
        f"{circuit_id}.output_conductor_count",
        errors,
    )
    if poles not in {1, 2, 3, 4}:
        errors.append(f"{circuit_id}.poles is not supported")
    minimum_conductor_count = 5 if poles >= 3 else 3
    if conductor_count != output_conductor_count:
        errors.append(f"{circuit_id}.conductor_count does not reconcile")
    if conductor_count < minimum_conductor_count:
        errors.append(f"{circuit_id}.conductor_count is below profile minimum")
    demand_factor = _oracle_float(
        inputs.get("demand_factor"), f"{circuit_id}.demand_factor", errors
    )
    expected_current = (
        load_va / (math.sqrt(3.0) * voltage_ll)
        if poles >= 3 and voltage_ll > 0
        else load_va / voltage_ln
        if voltage_ln > 0
        else 0.0
    )
    _oracle_compare_scalar(
        outputs.get("current_a"),
        expected_current,
        f"{circuit_id}.current_a",
        errors,
        tolerance=0.05,
    )
    _oracle_compare_scalar(
        outputs.get("demand_load_va"),
        load_va * demand_factor,
        f"{circuit_id}.demand_load_va",
        errors,
        tolerance=0.05,
    )
    breaker = _oracle_float(
        outputs.get("breaker_a"), f"{circuit_id}.breaker_a", errors
    )
    if breaker not in MCB_RATINGS or breaker + 0.01 < expected_current:
        errors.append(f"{circuit_id}.breaker_a is not a safe standard rating")
    wire = _oracle_float(outputs.get("wire_mm2"), f"{circuit_id}.wire_mm2", errors)
    if wire not in AMPACITY_TABLE:
        errors.append(f"{circuit_id}.wire_mm2 is not a standard conductor size")
    raw_minimum = inputs.get("minimum_wire_size_mm2")
    if raw_minimum is not None:
        minimum = _oracle_float(raw_minimum, f"{circuit_id}.minimum_wire_size_mm2", errors)
        if isinstance(raw_minimum, bool) or minimum not in AMPACITY_TABLE:
            errors.append(f"{circuit_id}.minimum wire size is not a positive standard conductor")
        elif wire < minimum:
            errors.append(f"{circuit_id}.wire_mm2 is below declared minimum wire size")
    elif inputs.get("minimum_wire_source_status") not in (None, "needs_data"):
        errors.append(f"{circuit_id}.minimum wire source claims a missing value")
    for source_ref in entry.get("source_refs", []):
        if not isinstance(source_ref, dict) or source_ref.get("minimum_wire_size_mm2") is None:
            continue
        source_minimum = _oracle_float(
            source_ref["minimum_wire_size_mm2"], f"{circuit_id}.source minimum wire size", errors
        )
        if (isinstance(source_ref["minimum_wire_size_mm2"], bool)
                or source_minimum not in AMPACITY_TABLE or raw_minimum is None
                or source_minimum != minimum):
            errors.append(f"{circuit_id}.minimum wire input does not match source declaration")
    _oracle_compare_scalar(
        outputs.get("ground_wire_mm2"),
        select_protective_conductor_size(wire),
        f"{circuit_id}.ground_wire_mm2",
        errors,
        tolerance=0.001,
    )
    conduit = _oracle_float(
        outputs.get("conduit_size_mm"), f"{circuit_id}.conduit_size_mm", errors
    )
    if conduit <= 0:
        errors.append(f"{circuit_id}.conduit_size_mm must be positive")


def _oracle_accumulate_phase(
    target: dict[str, float],
    row: dict[str, Any],
    value: float,
    *,
    phase_count: int,
    circuit_id: str,
    errors: list[str],
) -> None:
    if phase_count == 1:
        target["L1"] += value
        return
    phase = str(row.get("phase") or "").upper()
    poles = _oracle_int(row.get("poles"), f"{circuit_id}.poles", errors)
    if poles >= 3 or phase in {"ABC", "3PH"}:
        for key in ("A", "B", "C"):
            target[key] += value / 3.0
        return
    if phase not in target:
        errors.append(f"{circuit_id}.phase is invalid for three-phase service")
        return
    target[phase] += value


def _oracle_compare_scalar(
    raw: Any,
    expected: float,
    label: str,
    errors: list[str],
    *,
    tolerance: float = 0.01,
) -> None:
    actual = _oracle_float(raw, label, errors)
    if abs(actual - expected) > tolerance:
        errors.append(f"{label} does not reconcile")


def _oracle_compare_map(
    raw: Any,
    expected: dict[str, float],
    label: str,
    errors: list[str],
) -> None:
    if not isinstance(raw, dict):
        errors.append(f"{label} must be an object")
        return
    actual = {
        str(key).upper(): _oracle_float(value, f"{label}.{key}", errors)
        for key, value in raw.items()
    }
    if set(actual) != set(expected) or any(
        abs(actual[key] - expected[key]) > 0.05 for key in expected if key in actual
    ):
        errors.append(f"{label} does not reconcile")


def _oracle_float(raw: Any, label: str, errors: list[str]) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        errors.append(f"{label} must be numeric")
        return 0.0
    if not math.isfinite(value):
        errors.append(f"{label} must be finite")
        return 0.0
    return value


def _oracle_int(raw: Any, label: str, errors: list[str]) -> int:
    value = _oracle_float(raw, label, errors)
    if isinstance(raw, bool) or not value.is_integer():
        errors.append(f"{label} must be an integer")
    return int(value)


def _resolve_circuit(
    raw: dict[str, Any],
    *,
    index: int,
    phase_count: int,
    voltage_ln: float,
    voltage_ll: float,
    rules: dict[str, Any],
    default_demand_factor: float | None,
    entries: list[dict[str, Any]],
    notes: list[str],
) -> dict[str, Any]:
    row = deepcopy(raw)
    circuit_id = str(row.get("circuit_id") or row.get("id") or f"C-{index:02d}")
    load_va = _to_float(
        _first_present(
            row.get("connected_load_va"),
            row.get("load_va"),
            row.get("va"),
            row.get("power_w"),
            row.get("total_demand_w"),
        ),
        None,
    )
    if load_va is None or load_va <= 0:
        raise ElectricalCalculationEvidenceError(
            f"Circuit {circuit_id} has no positive connected load."
        )

    raw_phase = str(row.get("phase") or row.get("line") or "")
    poles = _poles(raw_phase, phase_count, row.get("poles"))
    phase = _phase_label(raw_phase, index=index, phase_count=phase_count, poles=poles)
    conductor_count = _to_int(
        row.get("conductor_count"),
        int(
            rules.get(
                "branch_conductor_count_3ph"
                if poles >= 3
                else "branch_conductor_count_1ph",
                5 if poles >= 3 else 3,
            )
        ),
    )
    minimum_conductor_count = 5 if poles >= 3 else 3
    if conductor_count < minimum_conductor_count:
        raise ElectricalCalculationEvidenceError(
            f"Circuit {circuit_id} has conductor_count={conductor_count}; "
            f"minimum is {minimum_conductor_count}."
        )
    phase_columns = _phase_columns(load_va, phase=phase, phase_count=phase_count, poles=poles)
    expected_current = _current_from_va(
        load_va,
        phases=3 if poles >= 3 else 1,
        voltage_ln=voltage_ln,
        voltage_ll=voltage_ll,
    )
    current = _to_float(_first_present(row.get("current_a"), row.get("current")), None)
    if current is None:
        current = expected_current
        notes.append(f"{circuit_id}: current derived by calculator compatibility projection.")
    elif abs(current - expected_current) > 0.05:
        source_status = str(row.get("source_status") or "").lower()
        if source_status in {"calculated", "user_provided", "engineer_verified"}:
            raise ElectricalCalculationEvidenceError(
                f"Circuit {circuit_id} current does not reconcile with connected load."
            )
        current = expected_current
        notes.append(
            f"{circuit_id}: unverified legacy current replaced by calculator projection."
        )

    breaker = _to_float(
        _first_present(
            row.get("breaker_a"),
            row.get("mcb_a"),
            row.get("breaker"),
            row.get("breaker_rating"),
        ),
        None,
    )
    utilization = _to_float(row.get("utilization_pct"), None)
    if breaker is None or breaker <= 0:
        breaker, utilization = select_breaker(current)
        notes.append(f"{circuit_id}: breaker derived by calculator compatibility projection.")
    elif utilization is None:
        utilization = current / breaker * 100.0 if breaker > 0 else 0.0

    wire = _wire_size(row)
    ampacity = _to_float(row.get("ampacity_a"), None)
    if wire is None:
        wire, selected_ampacity = select_wire_size(current)
        ampacity = ampacity if ampacity is not None else selected_ampacity
        notes.append(f"{circuit_id}: wire derived by calculator compatibility projection.")

    try:
        minimum_wire = declared_minimum_branch_conductor_size(row, rules)
    except ValueError as error:
        raise ElectricalCalculationEvidenceError(f"Circuit {circuit_id}: {error}") from error
    if minimum_wire is not None and wire < minimum_wire:
        raise ElectricalCalculationEvidenceError(
            f"Circuit {circuit_id} selected wire {wire:g} is below declared minimum wire {minimum_wire:g} mm2"
        )
    minimum_wire_status = "declared" if minimum_wire is not None else "needs_data"
    if minimum_wire is None:
        notes.append(f"{circuit_id}: minimum wire size source missing; needs_data.")

    expected_ground_wire = select_protective_conductor_size(float(wire))
    ground_wire = _to_float(row.get("ground_wire_mm2"), None)
    if ground_wire is None:
        ground_wire = expected_ground_wire
        notes.append(
            f"{circuit_id}: ground conductor derived by calculator compatibility projection."
        )
    elif abs(ground_wire - expected_ground_wire) > 0.001:
        source_status = str(row.get("source_status") or "").lower()
        if source_status in {"calculated", "user_provided", "engineer_verified"}:
            raise ElectricalCalculationEvidenceError(
                f"Circuit {circuit_id} ground conductor does not reconcile "
                "with the electrical sizing profile."
            )
        ground_wire = expected_ground_wire
        notes.append(
            f"{circuit_id}: unverified legacy ground conductor replaced by "
            "calculator projection."
        )

    derating_factor = _to_float(row.get("ampacity_derating_factor"), 1.0)
    if derating_factor is None or not 0 < derating_factor <= 1:
        raise ElectricalCalculationEvidenceError(
            f"Circuit {circuit_id} has invalid ampacity derating factor."
        )
    effective_ampacity = _to_float(row.get("effective_ampacity_a"), None)
    if effective_ampacity is None and ampacity is not None:
        effective_ampacity = ampacity * derating_factor

    demand_factor = _to_float(row.get("demand_factor"), default_demand_factor) or 1.0
    demand_factor = min(max(demand_factor, 0.0), 1.0)
    demand_load_va = _to_float(row.get("demand_load_va"), None)
    if demand_load_va is None:
        demand_load_va = load_va * demand_factor
        notes.append(f"{circuit_id}: demand derived by calculator compatibility projection.")

    conduit_size = _to_float(row.get("conduit_size_mm"), None)
    if conduit_size is None:
        conduit_size = 20.0 if wire <= 4.0 else 25.0
        notes.append(f"{circuit_id}: conduit derived by calculator compatibility projection.")

    source_ref: dict[str, Any] = (
        deepcopy(row["source_ref"])
        if isinstance(row.get("source_ref"), dict)
        else {}
    )
    formula_profile = str(
        _first_present(
            row.get("voltage_drop_formula_profile"),
            source_ref.get("voltage_drop_formula_profile"),
            rules.get("voltage_drop_formula_profile"),
        )
        or ""
    )
    if not formula_profile:
        raise ElectricalCalculationEvidenceError(
            f"Circuit {circuit_id} has no voltage-drop formula profile."
        )
    source_ref.setdefault("formula_id", "scaffold.electrical.branch-circuit/1")

    _append_entry(
        entries,
        evidence_id=f"electrical.circuit.{circuit_id}",
        formula_id="scaffold.electrical.branch-circuit/1",
        inputs={
            "connected_load_va": round(load_va, 2),
            "phase": phase,
            "poles": poles,
            "voltage_ln": voltage_ln,
            "voltage_ll": voltage_ll,
            "demand_factor": round(demand_factor, 4),
            "conductor_count": conductor_count,
            "minimum_wire_size_mm2": minimum_wire,
            "minimum_wire_source_status": minimum_wire_status,
        },
        outputs={
            "current_a": round(current, 2),
            "breaker_a": round(float(breaker), 2),
            "wire_mm2": round(float(wire), 3),
            "ground_wire_mm2": round(float(ground_wire), 3),
            "conduit_size_mm": round(float(conduit_size), 2),
            "demand_load_va": round(float(demand_load_va), 2),
            "conductor_count": conductor_count,
        },
        unit="mixed",
        source_refs=[source_ref],
        status=str(row.get("source_status") or "calculated_compatibility"),
    )

    row.update(
        {
            "circuit_id": circuit_id,
            "circuit_no": index,
            "connected_load_va": round(load_va, 2),
            "load_va": round(load_va, 2),
            "current_a": round(current, 2),
            "phase": phase,
            "phase_columns": phase_columns,
            "poles": poles,
            "conductor_count": conductor_count,
            "breaker_a": round(float(breaker), 2),
            "mcb_a": round(float(breaker), 2),
            "utilization_pct": round(float(utilization or 0.0), 1),
            "wire_mm2": round(float(wire), 3),
            "ground_wire_mm2": round(float(ground_wire), 3),
            "ampacity_a": round(float(ampacity), 3) if ampacity is not None else None,
            "minimum_wire_size_mm2": minimum_wire,
            "minimum_wire_source_status": minimum_wire_status,
            "ampacity_derating_factor": round(float(derating_factor), 4),
            "ampacity_derating_source_status": str(
                row.get("ampacity_derating_source_status") or "needs_data"
            ),
            "effective_ampacity_a": (
                round(float(effective_ampacity), 3)
                if effective_ampacity is not None
                else None
            ),
            "wire_ampacity_status": str(
                row.get("wire_ampacity_status")
                or (
                    "NEEDS_DATA"
                    if row.get("ampacity_derating_source_status") in (None, "needs_data")
                    else "PASS"
                )
            ).upper(),
            "demand_factor": round(float(demand_factor), 4),
            "demand_load_va": round(float(demand_load_va), 2),
            "conduit_size_mm": round(float(conduit_size), 2),
            "conduit": str(row.get("conduit") or row.get("conduit_type") or rules.get("conduit_material") or "PVC"),
            "power_factor": _to_float(
                _first_present(row.get("power_factor"), source_ref.get("power_factor")),
                _to_float(rules.get("power_factor"), 1.0),
            ),
            "conductor_temperature_c": _to_float(
                _first_present(
                    row.get("conductor_temperature_c"),
                    source_ref.get("conductor_temperature_c"),
                ),
                _to_float(rules.get("conductor_temperature_c"), 20.0),
            ),
            "reactance_ohm_per_km": _to_float(
                _first_present(
                    row.get("reactance_ohm_per_km"),
                    source_ref.get("reactance_ohm_per_km"),
                ),
                _to_float(rules.get("voltage_drop_reactance_ohm_per_km"), 0.08),
            ),
            "voltage_drop_formula_profile": formula_profile,
            "source_ref": source_ref,
        }
    )
    return row


def _append_entry(
    entries: list[dict[str, Any]],
    *,
    evidence_id: str,
    formula_id: str,
    inputs: dict[str, Any],
    outputs: dict[str, Any],
    unit: str,
    source_refs: list[dict[str, Any]],
    status: str,
) -> None:
    entries.append(
        {
            "evidence_id": evidence_id,
            "formula_id": formula_id,
            "formula_version": formula_id.rsplit("/", 1)[-1],
            "inputs": inputs,
            "outputs": outputs,
            "unit": unit,
            "rounding": "display values rounded half-even by Python round",
            "source_refs": source_refs,
            "status": status,
        }
    )


def _phase_count(electrical: dict[str, Any], rules: dict[str, Any]) -> int:
    raw = str(
        electrical.get("service_type")
        or electrical.get("phase_system")
        or electrical.get("phases")
        or rules.get("default_phase_count")
        or ""
    )
    compact = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    return 3 if compact in {"3", "3.0"} or any(
        token in compact for token in ("3ph", "3p", "380", "400")
    ) else 1


def _line_neutral_voltage(
    electrical: dict[str, Any], rules: dict[str, Any], phase_count: int
) -> float:
    value = _to_float(
        _first_present(
            electrical.get("voltage_ln"),
            electrical.get("voltage_v"),
            electrical.get("voltage"),
            rules.get("voltage_ln"),
        ),
        230.0,
    ) or 230.0
    return 230.0 if phase_count == 3 and value > 300 else value


def _line_line_voltage(
    electrical: dict[str, Any],
    rules: dict[str, Any],
    phase_count: int,
    voltage_ln: float,
) -> float:
    return _to_float(
        _first_present(
            electrical.get("voltage_ll"),
            electrical.get("line_voltage_v"),
            rules.get("voltage_ll"),
        ),
        400.0 if phase_count == 3 else voltage_ln,
    ) or (400.0 if phase_count == 3 else voltage_ln)


def _raw_circuits(electrical: dict[str, Any]) -> list[dict[str, Any]]:
    value = (
        electrical.get("circuits")
        or electrical.get("circuit_loads")
        or electrical.get("panel_schedule")
    )
    return [dict(row) for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _poles(raw_phase: str, phase_count: int, raw_poles: Any) -> int:
    compact = raw_phase.lower().replace(" ", "")
    three_phase = ("3" in compact and compact != "l3") or "abc" in compact
    if raw_poles is None:
        if three_phase and phase_count != 3:
            raise ElectricalCalculationEvidenceError("Three-phase circuit requires three-phase service.")
        return 3 if three_phase else 1
    value = _to_float(raw_poles, None)
    if isinstance(raw_poles, bool) or value is None or not math.isfinite(value) or not value.is_integer():
        raise ElectricalCalculationEvidenceError("Circuit poles must be a supported integer.")
    poles = int(value)
    if poles not in {1, 2, 3, 4} or (phase_count == 1 and poles >= 3):
        raise ElectricalCalculationEvidenceError("Circuit poles are incompatible with service phases.")
    if (three_phase and poles < 3) or (
        compact in {"a", "b", "c", "l1", "l2", "l3", "1ph", "1-phase", "1p"} and poles >= 3
    ):
        raise ElectricalCalculationEvidenceError("Circuit poles contradict the supplied circuit phase.")
    # The optional neutral pole occupies a way, but does not carry an extra phase load.
    return poles


def _phase_label(raw_phase: str, *, index: int, phase_count: int, poles: int) -> str:
    compact = raw_phase.upper().replace("PH", "").replace("Φ", "").strip()
    if phase_count == 1:
        return "L1"
    if poles >= 3:
        return "ABC"
    if compact in {"A", "B", "C", "L1", "L2", "L3"}:
        return {"L1": "A", "L2": "B", "L3": "C"}.get(compact, compact)
    return ("A", "B", "C")[(index - 1) % 3]


def _phase_columns(
    load_va: float, *, phase: str, phase_count: int, poles: int
) -> dict[str, float]:
    if phase_count == 1:
        return {"L1": round(load_va, 2)}
    if poles >= 3 or phase == "ABC":
        share = round(load_va / 3.0, 2)
        return {"A": share, "B": share, "C": share}
    return {
        key: round(load_va, 2) if key == phase else 0.0
        for key in ("A", "B", "C")
    }


def _phase_totals(
    circuits: list[dict[str, Any]], *, phase_count: int
) -> dict[str, float]:
    totals = {"A": 0.0, "B": 0.0, "C": 0.0} if phase_count == 3 else {"L1": 0.0}
    for row in circuits:
        for phase, value in row["phase_columns"].items():
            totals[phase] = totals.get(phase, 0.0) + float(value)
    return {phase: round(value, 2) for phase, value in totals.items()}


def _phase_demand_totals(
    circuits: list[dict[str, Any]], *, phase_count: int
) -> dict[str, float]:
    if phase_count == 1:
        return {"L1": round(sum(float(row["demand_load_va"]) for row in circuits), 2)}
    totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    for row in circuits:
        active = [
            phase
            for phase, connected in row["phase_columns"].items()
            if phase in totals and float(connected) > 0
        ]
        if not active:
            raise ElectricalCalculationEvidenceError(
                f"Circuit {row['circuit_id']} has no assigned phase."
            )
        share = float(row["demand_load_va"]) / len(active)
        for phase in active:
            totals[phase] += share
    return {phase: round(value, 2) for phase, value in totals.items()}


def _current_from_va(
    load_va: float,
    *,
    phases: int,
    voltage_ln: float,
    voltage_ll: float,
) -> float:
    if phases == 3:
        return load_va / (math.sqrt(3.0) * voltage_ll)
    return load_va / voltage_ln


def _wire_size(raw: dict[str, Any]) -> float | None:
    value = _first_present(
        raw.get("wire_mm2"),
        raw.get("wire"),
        raw.get("wire_size"),
        raw.get("cable_size"),
    )
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        digits = ""
        for char in value:
            if char.isdigit() or char == ".":
                digits += char
            elif digits:
                break
        return _to_float(digits, None)
    return None


def _main_breaker(electrical: dict[str, Any]) -> float:
    direct = _to_float(electrical.get("main_breaker_a"), None)
    if direct is not None:
        return direct
    main = electrical.get("main_breaker")
    if isinstance(main, dict):
        return _to_float(
            _first_present(
                main.get("rating_a"), main.get("breaker_a"), main.get("ampere")
            ),
            0.0,
        ) or 0.0
    return 0.0


def _assert_scalar_matches(raw: Any, derived: float, *, label: str) -> None:
    if raw in (None, ""):
        return
    value = _to_float(raw, None)
    if value is None or abs(value - derived) > 0.05:
        raise ElectricalCalculationEvidenceError(
            f"Electrical {label} does not reconcile: source={raw!r}, derived={derived:g}."
        )


def _assert_main_current_matches(raw: Any, derived: float) -> None:
    """Report aggregate current drift in the same engineering terms as the SLD."""

    if raw in (None, ""):
        return
    value = _to_float(raw, None)
    if value is None or abs(value - derived) > 0.05:
        source_label = f"{value:g}" if value is not None else repr(raw)
        raise ElectricalCalculationEvidenceError(
            "Electrical main current does not reconcile with circuit phase demand: "
            f"source={source_label} A, derived={derived:.2f} A."
        )


def _reconcile_aggregate_scalar(
    raw: Any,
    derived: float,
    *,
    label: str,
    strict: bool,
    notes: list[str],
) -> None:
    """Reject trusted aggregate drift while repairing unversioned legacy snapshots."""

    if raw in (None, ""):
        return
    value = _to_float(raw, None)
    if value is not None and abs(value - derived) <= 0.05:
        return
    if strict:
        raise ElectricalCalculationEvidenceError(
            f"Electrical {label} does not reconcile: source={raw!r}, derived={derived:g}."
        )
    notes.append(
        f"Unversioned legacy {label} replaced by calculator projection "
        f"({raw!r} -> {derived:g})."
    )


def _assert_phase_map_matches(
    raw: Any, derived: dict[str, float], *, label: str
) -> None:
    if raw in (None, "", {}):
        return
    if not isinstance(raw, dict):
        raise ElectricalCalculationEvidenceError(f"Electrical {label} must be an object.")
    source = {
        str(key).upper(): _to_float(value, None)
        for key, value in raw.items()
    }
    if set(derived) == {"L1"} and "L1" not in source and "A" in source:
        # The production calculator historically emitted A/B/C for connected
        # totals even on one-phase services. Treat A as L1 only when the other
        # phases are explicitly empty; non-zero B/C remains a hard mismatch.
        if any(abs(float(source.get(phase) or 0.0)) > 0.05 for phase in ("B", "C")):
            raise ElectricalCalculationEvidenceError(
                f"Electrical {label} contains non-zero B/C values for one-phase service."
            )
        source = {"L1": source["A"]}
    elif set(derived) == {"A", "B", "C"} and set(source) == {"L1", "L2", "L3"}:
        source = {
            "A": source["L1"],
            "B": source["L2"],
            "C": source["L3"],
        }
    if set(source) != set(derived) or any(
        value is None or abs(float(value) - derived[key]) > 0.05
        for key, value in source.items()
    ):
        raise ElectricalCalculationEvidenceError(
            f"Electrical {label} does not reconcile with circuits."
        )


def _first_present(*values: Any) -> Any:
    return next((value for value in values if value not in (None, "")), None)


def _to_float(value: Any, default: float | None) -> float | None:
    if value in (None, ""):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if math.isfinite(parsed) else default


def _to_int(value: Any, default: int) -> int:
    parsed = _to_float(value, float(default))
    if parsed is None or not parsed.is_integer():
        return default
    return int(parsed)


def _hash_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
