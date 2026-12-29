"""Calculator-owned sanitary evidence for schedules and route models."""

from __future__ import annotations

import json
import math
from copy import deepcopy
from hashlib import sha256
from typing import Any

from app.services.calculators.sanitary import (
    daily_water_demand,
    dfu_total,
    household_tank_minimum,
    pump_power,
    resolve_sanitary_profiles,
    septic_tank_size,
    water_tank_size,
    wsfu_total,
)
from app.services.calculators.evidence_contract import (
    CALCULATION_EVIDENCE_SCHEMA_V1,
    CALCULATION_EVIDENCE_SCHEMA_V2,
    finalize_evidence_manifest,
    verify_evidence_contract,
)
from app.services.mep_design_basis import sanitary_slope_for_diameter


EVIDENCE_SCHEMA = CALCULATION_EVIDENCE_SCHEMA_V2
LEGACY_RISER_COMPATIBILITY_FORMULA = (
    "scaffold.sanitary.riser-supply-compatibility/1"
)
LEGACY_MINIMUM_RISER_SUPPLY_DIAMETER_MM = 25


class SanitaryCalculationEvidenceError(ValueError):
    """Raised when sanitary calculations and their frozen basis disagree."""


def resolve_sanitary_document_source(
    sanitary: dict[str, Any],
    rules: dict[str, Any],
    *,
    design_basis_hash: str = "",
) -> dict[str, Any]:
    """Validate and freeze all numeric inputs consumed by sanitary documents."""

    resolved = deepcopy(sanitary)
    existing_manifest = resolved.get("calculation_evidence_manifest")
    if isinstance(existing_manifest, dict):
        errors = verify_sanitary_evidence_manifest(existing_manifest)
        if errors:
            raise SanitaryCalculationEvidenceError(
                "Existing sanitary calculation evidence failed verification: "
                + "; ".join(errors)
            )

    profiles = resolve_sanitary_profiles(rules)
    raw_fixtures = resolved.get("fixtures")
    if not isinstance(raw_fixtures, list):
        raise SanitaryCalculationEvidenceError(
            "Sanitary calculation authority must provide an expanded fixture list."
        )

    fixture_rows: list[dict[str, Any]] = []
    fixture_units: list[dict[str, Any]] = []
    fixture_ids: set[str] = set()
    for index, raw in enumerate(raw_fixtures, start=1):
        if not isinstance(raw, dict):
            raise SanitaryCalculationEvidenceError(
                f"Sanitary fixture row {index} is invalid."
            )
        fixture_id = _required_text(raw.get("fixture_id"), f"fixture row {index}.fixture_id")
        if fixture_id in fixture_ids:
            raise SanitaryCalculationEvidenceError(
                f"Duplicate sanitary fixture_id {fixture_id!r}."
            )
        fixture_ids.add(fixture_id)
        fixture_type = _required_text(
            raw.get("fixture_type"), f"{fixture_id}.fixture_type"
        )
        fixture_wsfu = _positive_float(
            raw.get("wsfu"), f"{fixture_id}.wsfu", allow_zero=True
        )
        fixture_dfu = _positive_float(
            raw.get("dfu"), f"{fixture_id}.dfu", allow_zero=True
        )
        expected_wsfu = _profile_value(
            profiles["wsfu_fixture_units"], fixture_type, "WSFU"
        )
        expected_dfu = _profile_value(
            profiles["dfu_fixture_units"], fixture_type, "DFU"
        )
        _assert_close(fixture_wsfu, expected_wsfu, f"{fixture_id}.wsfu")
        _assert_close(fixture_dfu, expected_dfu, f"{fixture_id}.dfu")

        drain_diameter = _positive_int(
            raw.get("drain_diameter_mm"), f"{fixture_id}.drain_diameter_mm"
        )
        supply_diameter = _positive_int(
            raw.get("supply_diameter_mm"),
            f"{fixture_id}.supply_diameter_mm",
            allow_zero=True,
        )
        vent_diameter = _positive_int(
            raw.get("vent_diameter_mm"), f"{fixture_id}.vent_diameter_mm"
        )
        slope_label = _required_text(raw.get("slope_label"), f"{fixture_id}.slope_label")
        expected_slope = sanitary_slope_for_diameter(rules, drain_diameter)
        if slope_label != expected_slope:
            raise SanitaryCalculationEvidenceError(
                f"{fixture_id}.slope_label {slope_label!r} does not match "
                f"frozen rule {expected_slope!r}."
            )

        fixture_rows.append(
            {
                "fixture_id": fixture_id,
                "fixture_type": fixture_type,
                "room_id": str(raw.get("room_id") or ""),
                "floor_number": _positive_int(
                    raw.get("floor_number"), f"{fixture_id}.floor_number"
                ),
                "wsfu": fixture_wsfu,
                "dfu": fixture_dfu,
                "drain_diameter_mm": drain_diameter,
                "supply_diameter_mm": supply_diameter,
                "vent_diameter_mm": vent_diameter,
                "slope_label": slope_label,
            }
        )
        fixture_units.append({"fixture": fixture_type, "quantity": 1})

    demand_basis = _required_mapping(resolved.get("demand_basis"), "demand_basis")
    occupants = _positive_int(demand_basis.get("occupants"), "demand_basis.occupants")
    demand_per_person = _positive_float(
        demand_basis.get("demand_l_per_person_day"),
        "demand_basis.demand_l_per_person_day",
    )
    special_demand = _positive_float(
        demand_basis.get("special_demand_l", 0.0),
        "demand_basis.special_demand_l",
        allow_zero=True,
    )
    daily_demand = daily_water_demand(
        occupants,
        demand_l_per_person_day=demand_per_person,
        special_demand_l=special_demand,
    )
    _assert_close(
        _positive_float(resolved.get("daily_demand_l"), "daily_demand_l"),
        daily_demand,
        "daily_demand_l",
    )

    if fixture_units:
        wsfu_summary = wsfu_total(
            fixture_units,
            fixture_unit_table=profiles["wsfu_fixture_units"],
            demand_curve_gpm=profiles["wsfu_demand_curve_gpm"],
            fixture_profile_id=str(profiles["wsfu_fixture_profile_id"]),
            demand_profile_id=str(profiles["wsfu_demand_profile_id"]),
        )
        dfu_summary = dfu_total(
            fixture_units,
            fixture_unit_table=profiles["dfu_fixture_units"],
        )
    else:
        wsfu_summary = {
            "total_wsfu": 0.0,
            "peak_flow_lpm": 0.0,
            "calculation_peak_flow_lpm": 0.0,
            "peak_flow_gpm": 0.0,
            "fixture_count": 0,
            "fixture_profile_id": str(profiles["wsfu_fixture_profile_id"]),
            "demand_profile_id": str(profiles["wsfu_demand_profile_id"]),
            "demand_lookup_method": "ceiling_table",
            "flow_conversion": "L/min = US_gpm * 3.785411784",
        }
        dfu_summary = 0.0
    if fixture_units or resolved.get("wsfu"):
        _assert_mapping_scalars(resolved.get("wsfu"), wsfu_summary, "wsfu")
    _assert_close(
        _positive_float(resolved.get("dfu_total", 0.0), "dfu_total", allow_zero=True),
        dfu_summary,
        "dfu_total",
    )

    tank = _required_mapping(resolved.get("tank"), "tank")
    expected_tank = water_tank_size(
        daily_demand,
        reserve_days=_positive_float(tank.get("reserve_days"), "tank.reserve_days"),
        safety_factor=_positive_float(tank.get("safety_factor"), "tank.safety_factor"),
    )
    _assert_mapping_scalars(tank, expected_tank, "tank")

    septic = _required_mapping(resolved.get("septic"), "septic")
    expected_septic = septic_tank_size(
        daily_demand,
        retention_days=_positive_float(
            septic.get("retention_days"), "septic.retention_days"
        ),
        sludge_allowance_l=_positive_float(
            septic.get("sludge_allowance_l"),
            "septic.sludge_allowance_l",
            allow_zero=True,
        ),
        # Runs before the household minimum have no occupants here and keep the formula alone.
        occupants=(None if septic.get("occupants") is None
                   else _positive_float(septic["occupants"], "septic.occupants")),
    )
    _assert_mapping_scalars(septic, expected_septic, "septic")

    pump_basis = _required_mapping(resolved.get("pump_basis"), "pump_basis")
    pump_flow = _positive_float(
        pump_basis.get("flow_m3_s"), "pump_basis.flow_m3_s", allow_zero=True
    )
    pump_head = _positive_float(pump_basis.get("head_m"), "pump_basis.head_m")
    pump_efficiency = _positive_float(
        pump_basis.get("efficiency"), "pump_basis.efficiency"
    )
    if pump_efficiency >= 1.0:
        raise SanitaryCalculationEvidenceError(
            "pump_basis.efficiency must be less than 1."
        )
    expected_pump_power = pump_power(pump_flow, pump_head, pump_efficiency)
    _assert_close(
        _positive_float(
            resolved.get("pump_power_w"), "pump_power_w", allow_zero=True
        ),
        expected_pump_power,
        "pump_power_w",
        tolerance=0.11,
    )

    route_constraints = _resolve_route_constraints(resolved, rules)
    resolved.update(
        {
            "fixtures": [
                {**deepcopy(raw), **row}
                for raw, row in zip(raw_fixtures, fixture_rows, strict=True)
            ],
            "fixture_count": len(fixture_rows),
            "daily_demand_l": round(daily_demand, 0),
            "wsfu": wsfu_summary,
            "dfu_total": round(dfu_summary, 1),
            "tank": expected_tank,
            "septic": expected_septic,
            "pump_power_w": round(expected_pump_power, 1),
            "route_constraints": route_constraints,
            "calculation_profiles": profiles,
        }
    )

    aggregate_inputs = {
        "fixtures": fixture_rows,
        "profiles": {
            **deepcopy(profiles),
            # JSON object keys must be strings before the manifest is hashed.
            "wsfu_demand_curve_gpm": {
                str(load): flow
                for load, flow in profiles["wsfu_demand_curve_gpm"].items()
            },
        },
        "demand_basis": {
            "occupants": occupants,
            "demand_l_per_person_day": demand_per_person,
            "special_demand_l": special_demand,
        },
        "tank_basis": {
            "reserve_days": expected_tank["reserve_days"],
            "safety_factor": expected_tank["safety_factor"],
        },
        "septic_basis": {
            "retention_days": expected_septic["retention_days"],
            "sludge_allowance_l": expected_septic["sludge_allowance_l"],
            **({"occupants": expected_septic["occupants"]} if "occupants" in expected_septic else {}),
        },
        "pump_basis": {
            "flow_m3_s": pump_flow,
            "head_m": pump_head,
            "efficiency": pump_efficiency,
        },
        "route_constraints": route_constraints,
    }
    aggregate_outputs = {
        "fixture_count": len(fixture_rows),
        "daily_demand_l": round(daily_demand, 0),
        "total_wsfu": wsfu_summary["total_wsfu"],
        "peak_flow_lpm": wsfu_summary["peak_flow_lpm"],
        "dfu_total": round(dfu_summary, 1),
        "tank": expected_tank,
        "septic": expected_septic,
        "pump_power_w": round(expected_pump_power, 1),
    }
    manifest = finalize_evidence_manifest({
        "schema": EVIDENCE_SCHEMA,
        "discipline": "sanitary",
        "design_basis_hash": design_basis_hash,
        "entries": [
            {
                "evidence_id": "sanitary.aggregate",
                "formula_id": "scaffold.sanitary.fixture-demand-and-storage/1",
                "inputs": aggregate_inputs,
                "outputs": aggregate_outputs,
                "source_refs": [
                    {"source_field": "sanitary.fixtures"},
                    {"source_field": "sanitary.demand_basis"},
                    {"source_field": "sanitary.pump_basis"},
                    {"source_field": "mep_design_basis.sanitary"},
                ],
                "status": "calculated",
            }
        ],
    })
    resolved["calculation_evidence_manifest"] = manifest
    return resolved


def verify_sanitary_evidence_manifest(manifest: dict[str, Any]) -> list[str]:
    """Recompute sanitary evidence without trusting recorded aggregate outputs."""

    errors: list[str] = []
    schema = manifest.get("schema")
    if schema not in {EVIDENCE_SCHEMA, CALCULATION_EVIDENCE_SCHEMA_V1}:
        errors.append("manifest schema is invalid")
    if manifest.get("discipline") != "sanitary":
        errors.append("manifest discipline is invalid")
    entries = manifest.get("entries")
    if not isinstance(entries, list):
        return ["manifest entries must be a list"]
    aggregate = next(
        (
            entry
            for entry in entries
            if isinstance(entry, dict)
            and entry.get("formula_id")
            == "scaffold.sanitary.fixture-demand-and-storage/1"
        ),
        None,
    )
    if not isinstance(aggregate, dict):
        return ["sanitary aggregate evidence is missing"]
    inputs = aggregate.get("inputs")
    outputs = aggregate.get("outputs")
    if not isinstance(inputs, dict) or not isinstance(outputs, dict):
        return ["sanitary aggregate inputs/outputs are invalid"]

    try:
        profiles = _required_mapping(inputs.get("profiles"), "profiles")
        fixtures = inputs.get("fixtures")
        if not isinstance(fixtures, list):
            raise SanitaryCalculationEvidenceError("fixtures must be a list")
        route_constraints = _required_mapping(
            inputs.get("route_constraints"), "route_constraints"
        )
        _verify_route_constraints(route_constraints, errors)
        fixture_units: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for index, fixture in enumerate(fixtures, start=1):
            if not isinstance(fixture, dict):
                raise SanitaryCalculationEvidenceError(
                    f"fixture row {index} is invalid"
                )
            fixture_id = _required_text(
                fixture.get("fixture_id"), f"fixture row {index}.fixture_id"
            )
            if fixture_id in seen_ids:
                errors.append(f"duplicate fixture_id {fixture_id}")
            seen_ids.add(fixture_id)
            fixture_type = _required_text(
                fixture.get("fixture_type"), f"{fixture_id}.fixture_type"
            )
            expected_wsfu = _profile_value(
                profiles.get("wsfu_fixture_units"), fixture_type, "WSFU"
            )
            expected_dfu = _profile_value(
                profiles.get("dfu_fixture_units"), fixture_type, "DFU"
            )
            _oracle_compare(
                fixture.get("wsfu"), expected_wsfu, f"{fixture_id}.wsfu", errors
            )
            _oracle_compare(
                fixture.get("dfu"), expected_dfu, f"{fixture_id}.dfu", errors
            )
            drain_diameter = _positive_int(
                fixture.get("drain_diameter_mm"),
                f"{fixture_id}.drain_diameter_mm",
            )
            expected_slope = _slope_from_frozen_constraints(
                route_constraints, drain_diameter
            )
            if fixture.get("slope_label") != expected_slope:
                errors.append(f"{fixture_id}.slope_label does not reconcile")
            fixture_units.append({"fixture": fixture_type, "quantity": 1})

        demand_basis = _required_mapping(inputs.get("demand_basis"), "demand_basis")
        daily_demand = (
            _positive_int(demand_basis.get("occupants"), "occupants")
            * _positive_float(
                demand_basis.get("demand_l_per_person_day"),
                "demand_l_per_person_day",
            )
            + _positive_float(
                demand_basis.get("special_demand_l", 0.0),
                "special_demand_l",
                allow_zero=True,
            )
        )
        if fixture_units:
            wsfu_total_value = sum(
                _profile_value(
                    profiles.get("wsfu_fixture_units"),
                    str(row["fixture"]),
                    "WSFU",
                )
                for row in fixture_units
            )
            demand_curve = _numeric_curve(profiles.get("wsfu_demand_curve_gpm"))
            peak_gpm = next(
                (flow for load, flow in sorted(demand_curve.items()) if load >= wsfu_total_value),
                None,
            )
            if peak_gpm is None:
                raise SanitaryCalculationEvidenceError(
                    "fixture WSFU exceeds frozen demand curve"
                )
            peak_lpm = round(peak_gpm * 3.785411784, 1)
            dfu_value = sum(
                _profile_value(
                    profiles.get("dfu_fixture_units"),
                    str(row["fixture"]),
                    "DFU",
                )
                for row in fixture_units
            )
        else:
            wsfu_total_value = 0.0
            peak_lpm = 0.0
            dfu_value = 0.0

        tank_basis = _required_mapping(inputs.get("tank_basis"), "tank_basis")
        tank_volume = daily_demand * _positive_float(
            tank_basis.get("reserve_days"), "tank.reserve_days"
        ) * _positive_float(tank_basis.get("safety_factor"), "tank.safety_factor")
        septic_basis = _required_mapping(inputs.get("septic_basis"), "septic_basis")
        septic_volume = daily_demand * _positive_float(
            septic_basis.get("retention_days"), "septic.retention_days"
        ) + _positive_float(
            septic_basis.get("sludge_allowance_l"),
            "septic.sludge_allowance_l",
            allow_zero=True,
        )
        if septic_basis.get("occupants") is not None:
            legal = household_tank_minimum(_positive_float(septic_basis["occupants"], "septic.occupants"))
            septic_volume = max(septic_volume, legal[0]) if legal else septic_volume
        pump_basis = _required_mapping(inputs.get("pump_basis"), "pump_basis")
        pump_w = (
            1000.0
            * 9.81
            * _positive_float(
                pump_basis.get("flow_m3_s"), "pump.flow_m3_s", allow_zero=True
            )
            * _positive_float(pump_basis.get("head_m"), "pump.head_m")
            / _positive_float(pump_basis.get("efficiency"), "pump.efficiency")
        )

        _oracle_compare(outputs.get("fixture_count"), len(fixtures), "fixture_count", errors)
        _oracle_compare(outputs.get("daily_demand_l"), round(daily_demand, 0), "daily_demand_l", errors)
        _oracle_compare(outputs.get("total_wsfu"), round(wsfu_total_value, 1), "total_wsfu", errors)
        _oracle_compare(outputs.get("peak_flow_lpm"), peak_lpm, "peak_flow_lpm", errors)
        _oracle_compare(outputs.get("dfu_total"), round(dfu_value, 1), "dfu_total", errors)
        _oracle_compare(outputs.get("pump_power_w"), round(pump_w, 1), "pump_power_w", errors)
        output_tank = outputs.get("tank")
        if isinstance(output_tank, dict):
            _oracle_compare(output_tank.get("volume_l"), round(tank_volume, 0), "tank.volume_l", errors)
        else:
            errors.append("tank output is invalid")
        output_septic = outputs.get("septic")
        if isinstance(output_septic, dict):
            _oracle_compare(output_septic.get("volume_l"), round(septic_volume, 0), "septic.volume_l", errors)
        else:
            errors.append("septic output is invalid")
    except SanitaryCalculationEvidenceError as exc:
        errors.append(str(exc))

    stable = deepcopy(manifest)
    recorded_hash = str(stable.pop("manifest_hash", ""))
    if recorded_hash != _hash_payload(stable):
        errors.append("manifest_hash does not match payload")
    if schema == EVIDENCE_SCHEMA:
        errors.extend(verify_evidence_contract(manifest))
    return errors


def _resolve_route_constraints(
    sanitary: dict[str, Any], rules: dict[str, Any]
) -> dict[str, Any]:
    raw = sanitary.get("route_constraints")
    constraints = deepcopy(raw) if isinstance(raw, dict) else {}
    required = {
        "soil_diameter_mm": rules.get("soil_diameter_mm"),
        "waste_diameter_mm": rules.get("waste_diameter_mm"),
        "vent_diameter_mm": rules.get("vent_diameter_mm"),
        "supply_diameter_mm": rules.get("supply_diameter_mm"),
        "minimum_slope": rules.get("minimum_slope"),
        "slope_by_diameter_mm": rules.get("slope_by_diameter_mm"),
        "drain_material": rules.get("drain_material"),
        "vent_material": rules.get("vent_material"),
        "supply_material": rules.get("supply_material"),
        "sewer_destination": rules.get("sewer_destination"),
        "cleanout_required": rules.get("cleanout_required"),
    }
    for key, value in required.items():
        if constraints.get(key) in (None, "", {}):
            constraints[key] = deepcopy(value)
    if constraints.get("riser_supply_diameter_mm") in (None, ""):
        supply_diameter = _positive_int(
            constraints.get("supply_diameter_mm"),
            "route_constraints.supply_diameter_mm",
        )
        constraints["riser_supply_diameter_mm"] = max(
            supply_diameter,
            LEGACY_MINIMUM_RISER_SUPPLY_DIAMETER_MM,
        )
        constraints["compatibility_projection"] = {
            "formula_id": LEGACY_RISER_COMPATIBILITY_FORMULA,
            "field": "riser_supply_diameter_mm",
            "input_supply_diameter_mm": supply_diameter,
            "minimum_residential_riser_mm": (
                LEGACY_MINIMUM_RISER_SUPPLY_DIAMETER_MM
            ),
            "reason": "legacy_frozen_profile_missing_field",
        }
        constraints["source_status"] = "calculated_compatibility"
    for key in (
        "soil_diameter_mm",
        "waste_diameter_mm",
        "vent_diameter_mm",
        "supply_diameter_mm",
        "riser_supply_diameter_mm",
    ):
        constraints[key] = _positive_int(constraints.get(key), f"route_constraints.{key}")
    for key in (
        "minimum_slope",
        "drain_material",
        "vent_material",
        "supply_material",
        "sewer_destination",
    ):
        constraints[key] = _required_text(constraints.get(key), f"route_constraints.{key}")
    if not isinstance(constraints.get("slope_by_diameter_mm"), dict):
        raise SanitaryCalculationEvidenceError(
            "route_constraints.slope_by_diameter_mm must be a mapping."
        )
    constraints["cleanout_required"] = bool(constraints.get("cleanout_required"))
    constraints["soil_slope_label"] = sanitary_slope_for_diameter(
        constraints, constraints["soil_diameter_mm"]
    )
    constraints["source_status"] = str(
        constraints.get("source_status") or "frozen_profile"
    )
    role_errors: list[str] = []
    _verify_supply_input_roles(constraints, role_errors)
    if role_errors:
        raise SanitaryCalculationEvidenceError("; ".join(role_errors))
    return constraints


def _verify_supply_input_roles(constraints: dict[str, Any], errors: list[str]) -> None:
    main = constraints.get("main_supply_diameter_mm")
    if main is not None:
        _positive_int(main, "route_constraints.main_supply_diameter_mm")
    supplied = constraints.get("supply_input_roles")
    if supplied is None:
        return
    roles = _required_mapping(supplied, "route_constraints.supply_input_roles")
    fields = {"main": "main_supply_diameter_mm", "branch": "supply_diameter_mm", "riser": "riser_supply_diameter_mm"}
    if set(roles) != set(fields):
        errors.append("supply_input_roles inventory does not reconcile")
        return
    for role, field in fields.items():
        basis = _required_mapping(roles[role], f"supply_input_roles.{role}")
        value = constraints.get(field)
        expected = basis.get("nominal_mm")
        if value is not None:
            value = _positive_int(value, f"route_constraints.{field}")
        if expected is not None:
            expected = _positive_int(expected, f"supply_input_roles.{role}.nominal_mm")
        if value != expected or value is None and role != "main":
            errors.append(f"supply_input_roles.{role} nominal does not reconcile with {field}")
        if basis.get("unit") != "mm" or basis.get("input_path") != f"sanitary.water_supply.pipe_size_{role}":
            errors.append(f"supply_input_roles.{role} unit/path does not reconcile")
        if basis.get("representation") not in {"nested", "legacy_dotted", "frozen_profile", "missing"} or not basis.get("source"):
            errors.append(f"supply_input_roles.{role} provenance is invalid")


def _verify_route_constraints(
    constraints: dict[str, Any], errors: list[str]
) -> None:
    _verify_supply_input_roles(constraints, errors)
    supply_diameter = _positive_int(
        constraints.get("supply_diameter_mm"),
        "route_constraints.supply_diameter_mm",
    )
    riser_diameter = _positive_int(
        constraints.get("riser_supply_diameter_mm"),
        "route_constraints.riser_supply_diameter_mm",
    )
    if riser_diameter < supply_diameter:
        errors.append("riser_supply_diameter_mm is smaller than system supply")

    projection = constraints.get("compatibility_projection")
    if projection is None:
        return
    projection = _required_mapping(
        projection, "route_constraints.compatibility_projection"
    )
    if projection.get("formula_id") != LEGACY_RISER_COMPATIBILITY_FORMULA:
        errors.append("riser compatibility formula_id is invalid")
    projected_supply = _positive_int(
        projection.get("input_supply_diameter_mm"),
        "compatibility_projection.input_supply_diameter_mm",
    )
    projected_minimum = _positive_int(
        projection.get("minimum_residential_riser_mm"),
        "compatibility_projection.minimum_residential_riser_mm",
    )
    if projected_supply != supply_diameter:
        errors.append("riser compatibility supply input does not reconcile")
    expected_riser = max(projected_supply, projected_minimum)
    if riser_diameter != expected_riser:
        errors.append("riser_supply_diameter_mm does not reconcile")
    if constraints.get("source_status") != "calculated_compatibility":
        errors.append("legacy riser compatibility source_status is invalid")


def _slope_from_frozen_constraints(
    constraints: dict[str, Any], diameter_mm: int
) -> str:
    mapping = constraints.get("slope_by_diameter_mm")
    if isinstance(mapping, dict):
        exact = mapping.get(str(diameter_mm), mapping.get(diameter_mm))
        if exact:
            return str(exact)
        eligible: list[tuple[int, str]] = []
        for raw_diameter, raw_slope in mapping.items():
            try:
                threshold = int(raw_diameter)
            except (TypeError, ValueError):
                continue
            if threshold <= diameter_mm and raw_slope:
                eligible.append((threshold, str(raw_slope)))
        if eligible:
            return max(eligible, key=lambda item: item[0])[1]
    return _required_text(constraints.get("minimum_slope"), "minimum_slope")


def _required_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SanitaryCalculationEvidenceError(f"{label} must be a mapping.")
    return value


def _required_text(value: Any, label: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise SanitaryCalculationEvidenceError(f"{label} is required.")
    return text


def _positive_float(value: Any, label: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool):
        raise SanitaryCalculationEvidenceError(f"{label} must be numeric.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise SanitaryCalculationEvidenceError(f"{label} must be numeric.") from exc
    if not math.isfinite(result) or result < 0 or (result == 0 and not allow_zero):
        comparator = "non-negative" if allow_zero else "positive"
        raise SanitaryCalculationEvidenceError(f"{label} must be {comparator}.")
    return result


def _positive_int(value: Any, label: str, *, allow_zero: bool = False) -> int:
    result = _positive_float(value, label, allow_zero=allow_zero)
    if not result.is_integer():
        raise SanitaryCalculationEvidenceError(f"{label} must be a whole number.")
    return int(result)


def _profile_value(table: Any, fixture_type: str, label: str) -> float:
    if not isinstance(table, dict) or fixture_type not in table:
        raise SanitaryCalculationEvidenceError(
            f"{label} profile has no fixture {fixture_type!r}."
        )
    return _positive_float(
        table[fixture_type], f"{label}[{fixture_type}]", allow_zero=True
    )


def _numeric_curve(value: Any) -> dict[float, float]:
    if not isinstance(value, dict) or not value:
        raise SanitaryCalculationEvidenceError("WSFU demand curve is missing.")
    return {
        _positive_float(load, "demand curve load"): _positive_float(
            flow, "demand curve flow"
        )
        for load, flow in value.items()
    }


def _assert_close(
    actual: float,
    expected: float,
    label: str,
    *,
    tolerance: float = 0.05,
) -> None:
    if abs(actual - expected) > tolerance:
        raise SanitaryCalculationEvidenceError(
            f"{label} does not reconcile: {actual:g} != {expected:g}."
        )


def _assert_mapping_scalars(actual: Any, expected: dict[str, Any], label: str) -> None:
    if not isinstance(actual, dict):
        raise SanitaryCalculationEvidenceError(f"{label} must be a mapping.")
    for key, expected_value in expected.items():
        if isinstance(expected_value, (int, float)) and not isinstance(expected_value, bool):
            actual_value = _positive_float(
                actual.get(key), f"{label}.{key}", allow_zero=True
            )
            _assert_close(actual_value, float(expected_value), f"{label}.{key}", tolerance=0.11)
        elif actual.get(key) != expected_value:
            raise SanitaryCalculationEvidenceError(
                f"{label}.{key} does not reconcile."
            )


def _oracle_compare(
    actual: Any, expected: float | int, label: str, errors: list[str]
) -> None:
    try:
        actual_value = float(actual)
    except (TypeError, ValueError):
        errors.append(f"{label} is not numeric")
        return
    if not math.isfinite(actual_value) or abs(actual_value - float(expected)) > 0.11:
        errors.append(f"{label} does not reconcile")


def _hash_payload(payload: dict[str, Any]) -> str:
    stable = deepcopy(payload)
    stable.pop("manifest_hash", None)
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()
