"""Versioned metadata contract for calculator-owned evidence manifests.

This module describes formulas that already exist in calculators.  It does not
perform engineering calculations and it deliberately separates independent
recomputation from standards compliance.  A formula can be internally verified
while its authority mapping still requires engineer review.
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from typing import Any


CALCULATION_EVIDENCE_SCHEMA_V1 = "scaffold.calculation_evidence_manifest/1"
CALCULATION_EVIDENCE_SCHEMA_V2 = "scaffold.calculation_evidence_manifest/2"
QUANTITY_EVIDENCE_SCHEMA_V1 = "scaffold.quantity_evidence_manifest/1"
QUANTITY_EVIDENCE_SCHEMA_V2 = "scaffold.quantity_evidence_manifest/2"
FORMULA_REGISTRY_VERSION = "phase28i-formulas/1"


@dataclass(frozen=True)
class FormulaDefinition:
    formula_id: str
    expression: str
    input_units: dict[str, str]
    output_units: dict[str, str]
    rounding_profile: str
    authority_refs: tuple[dict[str, str], ...]
    authority_status: str

    @property
    def version(self) -> str:
        return self.formula_id.rsplit("/", 1)[-1]

    @property
    def checksum(self) -> str:
        payload = {
            "formula_id": self.formula_id,
            "expression": self.expression,
            "input_units": self.input_units,
            "output_units": self.output_units,
            "rounding_profile": self.rounding_profile,
        }
        return sha256(_stable_json(payload)).hexdigest()


_INTERNAL_AUTHORITY = {
    "authority_id": "SCAFFOLD-CALCULATION-CONTRACT",
    "version": FORMULA_REGISTRY_VERSION,
    "clause": "independent-recompute",
    "role": "INTERNAL_FORMULA_AUTHORITY",
}

_EIT_BRANCH_AUTHORITY = {
    "authority_id": "EIT-022001-22-2564",
    "version": "Wiring standard for Thailand 2564",
    "clause": "3.1, 3.3, 4.20, 5.17, 5.25",
    "role": "CLAUSE_SCOPE_REFERENCE",
}


def _formula(
    formula_id: str,
    expression: str,
    *,
    input_units: dict[str, str],
    output_units: dict[str, str],
    rounding_profile: str,
    authority_refs: tuple[dict[str, str], ...] = (_INTERNAL_AUTHORITY,),
    authority_status: str = "INTERNAL_RECOMPUTE_VERIFIED",
) -> FormulaDefinition:
    return FormulaDefinition(
        formula_id=formula_id,
        expression=expression,
        input_units=input_units,
        output_units=output_units,
        rounding_profile=rounding_profile,
        authority_refs=authority_refs,
        authority_status=authority_status,
    )


FORMULA_DEFINITIONS: dict[str, FormulaDefinition] = {
    definition.formula_id: definition
    for definition in (
        _formula(
            "scaffold.electrical.main-breaker-selection/1",
            "main_breaker_a = first_profile_rating_gte(main_current_a)",
            input_units={"main_current_a": "A"},
            output_units={"main_breaker_a": "A"},
            rounding_profile="engineering-current-2dp-half-even/1",
            authority_refs=(_INTERNAL_AUTHORITY, _EIT_BRANCH_AUTHORITY),
            authority_status="CLAUSE_SCOPE_MAPPED_ENGINEER_CONFIRMATION_REQUIRED",
        ),
        _formula(
            "scaffold.electrical.panel-aggregation/1",
            "totals = sum(circuit_va); phase_current = phase_demand_va / voltage_ln",
            input_units={
                "circuits.connected_load_va": "VA",
                "circuits.demand_load_va": "VA",
                "circuits.demand_factor": "ratio",
                "voltage_ln": "V",
                "phase_count": "count",
            },
            output_units={
                "total_connected_va": "VA",
                "total_demand_va": "VA",
                "phase_totals_va": "VA",
                "phase_demand_totals_va": "VA",
                "phase_demand_currents_a": "A",
                "main_current_a": "A",
            },
            rounding_profile="electrical-aggregate-2dp-half-even/1",
        ),
        _formula(
            "scaffold.electrical.branch-circuit/1",
            "current = load_va / voltage_basis; protection_and_conductors = frozen_profile_select(current)",
            input_units={
                "connected_load_va": "VA",
                "phase": "enum",
                "poles": "count",
                "voltage_ln": "V",
                "voltage_ll": "V",
                "demand_factor": "ratio",
                "conductor_count": "count",
            },
            output_units={
                "current_a": "A",
                "breaker_a": "A",
                "wire_mm2": "mm2",
                "ground_wire_mm2": "mm2",
                "conduit_size_mm": "mm",
                "demand_load_va": "VA",
                "conductor_count": "count",
            },
            rounding_profile="electrical-branch-mixed-half-even/1",
            authority_refs=(_INTERNAL_AUTHORITY, _EIT_BRANCH_AUTHORITY),
            authority_status="CLAUSE_SCOPE_MAPPED_ENGINEER_CONFIRMATION_REQUIRED",
        ),
        _formula(
            "scaffold.sanitary.fixture-demand-and-storage/1",
            "fixture_profiles -> WSFU/DFU; demand -> tank/septic; pump = rho*g*flow*head/efficiency",
            input_units={
                "fixtures.quantity": "count",
                "fixtures.wsfu": "WSFU",
                "fixtures.dfu": "DFU",
                "demand_basis.occupants": "count",
                "demand_basis.demand_l_per_person_day": "L/person/day",
                "pump_basis.flow_m3_s": "m3/s",
                "pump_basis.head_m": "m",
                "pump_basis.efficiency": "ratio",
                "route_constraints": "mixed",
            },
            output_units={
                "fixture_count": "count",
                "daily_demand_l": "L/day",
                "total_wsfu": "WSFU",
                "peak_flow_lpm": "L/min",
                "dfu_total": "DFU",
                "tank": "mixed",
                "septic": "mixed",
                "pump_power_w": "W",
            },
            rounding_profile="sanitary-demand-mixed-half-even/1",
            authority_status="NEEDS_AUTHORITY_CLAUSE_REVIEW",
        ),
        _formula(
            "scaffold.structural.preliminary-gravity-loads/1",
            "room_area * frozen_dead_live_profile + supplemental_loads -> preliminary_footing",
            input_units={
                "slab_thickness_m": "m",
                "rooms.area_m2": "m2",
                "supplemental_dead_loads_kn": "kN",
                "soil_bearing_kpa": "kPa",
            },
            output_units={
                "room_loads": "mixed",
                "total_dead_load_kn": "kN",
                "total_live_load_kn": "kN",
                "factored_load_kn": "kN",
                "footing": "mixed",
            },
            rounding_profile="structural-preliminary-mixed-half-even/1",
            authority_status="NEEDS_AUTHORITY_CLAUSE_REVIEW",
        ),
        _formula(
            "scaffold.boq.quantity-from-area/1",
            "quantity_m2 = measured_area_m2 * waste_factor",
            input_units={"measured_area_m2": "m2", "waste_factor": "ratio"},
            output_units={"quantity": "m2", "unit": "unit-code"},
            rounding_profile="boq-quantity-2dp-half-even/1",
        ),
        _formula(
            "scaffold.structural.preliminary-gravity-loads/2",
            "net_floor_volume * frozen_concrete_weight replaces room_slab_weight; room_finish_live + supplemental -> preliminary_footing",
            input_units={"architecture_geometry.floors.slab_thickness_m": "m",
                "architecture_geometry.floors.floor_plate_source.net_area_m2": "m2",
                "rooms.area_m2": "m2", "supplemental_dead_loads_kn": "kN", "soil_bearing_kpa": "kPa"},
            output_units={"room_loads": "mixed", "total_dead_load_kn": "kN",
                "total_live_load_kn": "kN", "factored_load_kn": "kN", "footing": "mixed"},
            rounding_profile="structural-preliminary-mixed-half-even/1",
            authority_status="NEEDS_AUTHORITY_CLAUSE_REVIEW",
        ),
        _formula(
            "scaffold.boq.preliminary-grade-beam-concrete/1",
            "quantity = clear span between support faces times beam width times beam depth",
            input_units={"measurement_id": "id"},
            output_units={"quantity": "m3"},
            rounding_profile="boq-volume-3dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.net-support-concrete/1",
            "quantity = gross concrete volume minus union of previously allocated contacting solids in each elevation interval",
            input_units={"measurement_id": "id"}, output_units={"quantity": "m3"},
            rounding_profile="boq-volume-3dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.civil-v2-net-concrete/1",
            "quantity = sum(frozen Civil V2 net member volumes in the category)",
            input_units={"measurement_id": "id"}, output_units={"quantity": "m3"},
            rounding_profile="boq-volume-4dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.civil-v2-rebar-mass/1",
            "quantity = sum(frozen Civil V2 bar masses of the same grade and diameter)",
            input_units={"measurement_id": "id"}, output_units={"quantity": "kg"},
            rounding_profile="boq-mass-2dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.civil-v2-grade-beam-formwork/1",
            "quantity = sum(frozen Civil V2 contact areas of the two formed grade beam sides)",
            input_units={"measurement_id": "id"}, output_units={"quantity": "m2"},
            rounding_profile="boq-area-4dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.preliminary-grade-beam-formwork/1",
            "quantity = clear span between support faces times (beam width + twice beam depth)",
            input_units={"measurement_id": "id"},
            output_units={"quantity": "m2"},
            rounding_profile="boq-area-3dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.preliminary-architecture/1",
            "masonry = net union volume / nominal thickness; ceiling = boundary area minus declared voids",
            input_units={"measurement_id": "id"},
            output_units={"quantity": "m2"},
            rounding_profile="boq-area-3dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.concrete-volume/2",
            "quantity_m3 = sum(validated_floor_net_area_m2 * frozen_floor_slab_thickness_m)",
            input_units={"architecture_geometry.floors.floor_plate_source.net_area_m2": "m2",
                "architecture_geometry.floors.slab_thickness_m": "m"},
            output_units={"quantity": "m3", "unit": "unit-code"},
            rounding_profile="boq-volume-3dp-half-even/1",
        ),
        _formula(
            "scaffold.structural.preliminary-gravity-loads/3",
            "validated_floor_volume_and_frozen_loads / unique_actual_isolated_support_columns / frozen_soil_basis -> preliminary_area",
            input_units={"architecture_geometry": "mixed", "foundation_policy": "versioned-policy",
                         "rooms.area_m2": "m2", "supplemental_dead_loads_kn": "kN", "soil_bearing_kpa": "kPa"},
            output_units={"room_loads": "mixed", "total_dead_load_kn": "kN", "total_live_load_kn": "kN",
                          "factored_load_kn": "kN", "footing": "mixed", "column_basis": "mixed"},
            rounding_profile="structural-preliminary-mixed-half-even/1",
            authority_status="NEEDS_AUTHORITY_CLAUSE_REVIEW",
        ),
        _formula(
            "scaffold.boq.concrete-volume/1",
            "quantity_m3 = sum(room_area_m2 * slab_thickness_m)",
            input_units={
                "room_slabs.area_m2": "m2",
                "room_slabs.slab_thickness_m": "m",
            },
            output_units={"quantity": "m3", "unit": "unit-code"},
            rounding_profile="boq-volume-3dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.wire-route-length/2",
            "quantity_m = sum(segment_ticks * sum(bundle_counts)) / 10000 * waste_factor",
            input_units={"segments": "0.1mm-xyz-and-conductor-bundles", "conductor_count": "count", "waste_factor": "ratio"},
            output_units={"quantity": "m", "unit": "unit-code"},
            rounding_profile="boq-length-2dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.conduit-route-length/2",
            "quantity_m = sum(unique_segment_ticks) / 10000 * waste_factor",
            input_units={"segments": "0.1mm-xyz-and-conductor-bundles", "waste_factor": "ratio"},
            output_units={"quantity": "m", "unit": "unit-code"},
            rounding_profile="boq-length-2dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.wire-route-length/1",
            "quantity_m = route_length_m * conductor_count * waste_factor",
            input_units={
                "route_length_m": "m",
                "conductor_count": "count",
                "waste_factor": "ratio",
            },
            output_units={"quantity": "m", "unit": "unit-code"},
            rounding_profile="boq-length-2dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.conduit-route-length/1",
            "quantity_m = route_length_m * waste_factor",
            input_units={"route_length_m": "m", "waste_factor": "ratio"},
            output_units={"quantity": "m", "unit": "unit-code"},
            rounding_profile="boq-length-2dp-half-even/1",
        ),
        _formula(
            "scaffold.boq.authoritative-quantity/1",
            "quantity = calculator_owned_quantity",
            input_units={"quantity": "declared-unit", "unit": "unit-code"},
            output_units={"quantity": "declared-unit", "unit": "unit-code"},
            rounding_profile="source-owned-no-additional-rounding/1",
        ),
    )
}


def finalize_evidence_manifest(
    manifest: dict[str, Any],
    *,
    schema: str = CALCULATION_EVIDENCE_SCHEMA_V2,
) -> dict[str, Any]:
    """Attach immutable formula metadata and return a hashed manifest."""

    finalized = deepcopy(manifest)
    finalized["schema"] = schema
    entries = finalized.get("entries")
    if not isinstance(entries, list):
        raise ValueError("Evidence manifest entries must be a list.")

    review_items: list[dict[str, str]] = []
    for index, raw_entry in enumerate(entries, start=1):
        if not isinstance(raw_entry, dict):
            raise ValueError(f"Evidence manifest entry {index} must be a mapping.")
        formula_id = str(raw_entry.get("formula_id") or "")
        definition = FORMULA_DEFINITIONS.get(formula_id)
        if definition is None:
            raise ValueError(f"Formula {formula_id!r} is not registered.")
        raw_entry.update(_definition_payload(definition))
        raw_entry.setdefault("source_refs", [])
        if definition.authority_status not in {
            "INTERNAL_RECOMPUTE_VERIFIED",
            "AUTHORITY_CLAUSE_VERIFIED",
        }:
            review_items.append(
                {
                    "evidence_id": str(raw_entry.get("evidence_id") or ""),
                    "formula_id": formula_id,
                    "authority_status": definition.authority_status,
                }
            )

    finalized["formula_contract"] = {
        "registry_version": FORMULA_REGISTRY_VERSION,
        "status": "NEEDS_REVIEW" if review_items else "VERIFIED",
        "review_items": review_items,
    }
    finalized.pop("manifest_hash", None)
    finalized["manifest_hash"] = _manifest_hash(finalized)
    return finalized


def verify_evidence_contract(
    manifest: dict[str, Any],
    *,
    accepted_schemas: set[str] | None = None,
) -> list[str]:
    """Verify formula metadata without trusting values declared by the producer."""

    errors: list[str] = []
    accepted = accepted_schemas or {
        CALCULATION_EVIDENCE_SCHEMA_V2,
        QUANTITY_EVIDENCE_SCHEMA_V2,
    }
    if manifest.get("schema") not in accepted:
        errors.append("evidence contract schema is invalid or legacy")
    if manifest.get("formula_contract", {}).get("registry_version") != (
        FORMULA_REGISTRY_VERSION
    ):
        errors.append("formula registry version is invalid")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        return [*errors, "evidence contract entries must be a list"]
    for index, raw_entry in enumerate(entries, start=1):
        if not isinstance(raw_entry, dict):
            errors.append(f"entry {index} is invalid")
            continue
        formula_id = str(raw_entry.get("formula_id") or "")
        definition = FORMULA_DEFINITIONS.get(formula_id)
        if definition is None:
            errors.append(f"entry {index} formula_id is not registered")
            continue
        expected = _definition_payload(definition)
        evidence_id = str(raw_entry.get("evidence_id") or f"entry-{index}")
        for field, expected_value in expected.items():
            if raw_entry.get(field) != expected_value:
                errors.append(f"{evidence_id}.{field} does not match formula registry")
        source_refs = raw_entry.get("source_refs")
        if not isinstance(source_refs, list):
            errors.append(f"{evidence_id}.source_refs must be a list")
    if str(manifest.get("manifest_hash") or "") != _manifest_hash(manifest):
        errors.append("manifest_hash does not match payload")
    return errors


def authority_review_items(manifest: dict[str, Any]) -> list[dict[str, str]]:
    contract = manifest.get("formula_contract")
    if not isinstance(contract, dict):
        return []
    items = contract.get("review_items")
    return [dict(item) for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _definition_payload(definition: FormulaDefinition) -> dict[str, Any]:
    return {
        "formula_version": definition.version,
        "formula_expression": definition.expression,
        "formula_checksum": definition.checksum,
        "input_units": deepcopy(definition.input_units),
        "output_units": deepcopy(definition.output_units),
        "rounding_profile": definition.rounding_profile,
        "authority_refs": [deepcopy(ref) for ref in definition.authority_refs],
        "authority_status": definition.authority_status,
    }


def _manifest_hash(manifest: dict[str, Any]) -> str:
    stable = deepcopy(manifest)
    stable.pop("manifest_hash", None)
    return sha256(_stable_json(stable)).hexdigest()


def _stable_json(payload: Any) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
