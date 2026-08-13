"""Frozen, hashable MEP design basis shared by calculations and exports."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from app.services.calculators.constants import AMPACITY_TABLE, RESISTANCE_TABLE
from app.services.calculators.sanitary import resolve_sanitary_profiles
from app.services.calculators.voltage_drop import resolve_voltage_drop_profile


MEP_DESIGN_BASIS_SCHEMA = "scaffold.mep_design_basis/1"
# This is an explicit preliminary reference condition, not a site-installation
# verification. A Brief or StandardProfile may override it for the actual route.
DEFAULT_AMPACITY_DERATING_FACTOR = 1.0
DEFAULT_AMPACITY_DERATING_BASIS = (
    "reference ambient; one branch circuit per PVC conduit; "
    "engineer to replace for grouping or elevated temperature"
)
MEP_EFFECTIVE_DEFAULTS: dict[str, dict[str, Any]] = {
    "electrical": {
        "voltage_ln": 230.0,
        "voltage_ll": 400.0,
        "default_phase_count": 1,
        "branch_conductor_count_1ph": 3,
        "branch_conductor_count_3ph": 5,
        "minimum_branch_wire_mm2_by_load_type": {
            "default": 1.5,
            "lighting": 1.5,
            "receptacle": 2.5,
            "outlet": 2.5,
            "appliance": 2.5,
            "air_conditioner": 2.5,
            "hvac": 2.5,
            "motor": 2.5,
            "pump": 2.5,
            "water_heater": 2.5,
            "ev_charger": 2.5,
            "solar": 2.5,
        },
        "power_factor": 0.85,
        "conductor_temperature_c": 70.0,
        "ampacity_derating_factor": DEFAULT_AMPACITY_DERATING_FACTOR,
        "ampacity_derating_basis": DEFAULT_AMPACITY_DERATING_BASIS,
        "voltage_drop_reactance_ohm_per_km": 0.08,
        "voltage_drop_formula_profile": "schneider-eig-steady-load-rx/1",
        "outlet_unit_load_va": 180.0,
        "lights_per_sqm": 0.15,
        "watt_per_point": 12.0,
        "max_lights_per_circuit": 10,
        "max_outlets_per_circuit": 8,
        "demand_factor_general": 0.8,
        "demand_factor_lighting": 1.0,
        "heater_power_kw": 3.5,
        "ev_charger_power_kw": 7.0,
        "phase_imbalance_limit_pct": 15.0,
        "conduit_material": "PVC",
        "wet_area_protection": "RCBO 30mA",
        "general_protection": "MCB",
        "meter_rating": "15(45)A",
        "default_panel_id": "LP-1",
        "branch_interrupting_capacity_ka": 6.0,
        "main_interrupting_capacity_ka": 10.0,
        "upstream_panel": "MDB",
        "panel_location": "INDOOR",
        "panel_mounting": "WALL MOUNTED",
        "grounding_system": "TN-C-S",
        "earth_bar": "50x6 mm copper earth bar at MDB",
        "earth_electrode": "Copper-clad rod 16 mm x 2.4 m",
        "earth_resistance_ohm": 5.0,
    },
    "sanitary": {
        "wsfu_fixture_profile_id": "CPC-2016-T610.3-private/1",
        "dfu_fixture_profile_id": "CPC-2016-T702.1-private/1",
        "wsfu_demand_profile_id": "FRC-2017-P2903.6(1)-flush-tank/1",
        "demand_per_person_l_day": 200.0,
        "reserve_days": 1.0,
        "waste_diameter_mm": 50,
        "vent_diameter_mm": 50,
        "soil_diameter_mm": 100,
        "supply_diameter_mm": 20,
        "riser_supply_diameter_mm": 25,
        "minimum_slope": "1:50",
        "slope_by_diameter_mm": {
            "50": "1:50",
            "75": "1:100",
            "100": "1:100",
            "150": "1:100",
        },
        "pump_head_m": 20.0,
        "pump_efficiency": 0.70,
        "drain_material": "PVC",
        "vent_material": "PVC",
        "supply_material": "PPR",
        "sewer_destination": "septic_tank_or_public",
        "cleanout_required": True,
    },
}


def effective_mep_rules(runtime_snapshot: dict[str, Any], discipline: str) -> dict[str, Any]:
    """Resolve code defaults plus the frozen StandardProfile override."""
    resolved = deepcopy(MEP_EFFECTIVE_DEFAULTS.get(discipline, {}))
    profile = runtime_snapshot.get("standard_profile")
    if not isinstance(profile, dict):
        return resolved
    rules = profile.get("rules")
    if not isinstance(rules, dict):
        return resolved
    discipline_rules = rules.get(discipline)
    if isinstance(discipline_rules, dict):
        resolved.update(deepcopy(discipline_rules))
    return resolved


def sanitary_slope_for_diameter(rules: dict[str, Any], diameter_mm: int) -> str:
    """Resolve a traceable sanitary slope from the frozen profile rules."""
    raw_mapping = rules.get("slope_by_diameter_mm")
    if isinstance(raw_mapping, dict):
        exact = raw_mapping.get(str(diameter_mm), raw_mapping.get(diameter_mm))
        if exact:
            return str(exact)

        eligible: list[tuple[int, str]] = []
        for raw_diameter, raw_slope in raw_mapping.items():
            try:
                threshold = int(raw_diameter)
            except (TypeError, ValueError):
                continue
            if threshold <= diameter_mm and raw_slope:
                eligible.append((threshold, str(raw_slope)))
        if eligible:
            return max(eligible, key=lambda item: item[0])[1]

    return str(rules.get("minimum_slope") or "1:50")


def build_mep_design_basis(runtime_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Extract the immutable MEP inputs from a RuntimeHouseSpec snapshot."""
    electrical_rules = effective_mep_rules(runtime_snapshot, "electrical")
    sanitary_rules = effective_mep_rules(runtime_snapshot, "sanitary")
    electrical_profile = resolve_voltage_drop_profile(electrical_rules)
    sanitary_profile = resolve_sanitary_profiles(sanitary_rules)
    electrical_profile["resistance_table_ohm_per_km"] = deepcopy(
        RESISTANCE_TABLE
    )
    electrical_profile["ampacity_table_a"] = deepcopy(AMPACITY_TABLE)
    electrical_profile["ampacity_table_checksum"] = _hash_payload(
        AMPACITY_TABLE
    )

    basis: dict[str, Any] = {
        "schema": MEP_DESIGN_BASIS_SCHEMA,
        "program": {
            key: deepcopy(runtime_snapshot.get(key))
            for key in (
                "floors",
                "bedroom_count",
                "bathroom_count",
                "occupants",
                "has_solar",
                "has_ev",
                "car_count",
            )
        },
        "rooms": deepcopy(runtime_snapshot.get("rooms", [])),
        "electrical": deepcopy(runtime_snapshot.get("electrical", {})),
        "sanitary": deepcopy(runtime_snapshot.get("sanitary", {})),
        "solar": deepcopy(runtime_snapshot.get("solar", {})),
        "ev": deepcopy(runtime_snapshot.get("ev", {})),
        "standard_profile": deepcopy(runtime_snapshot.get("standard_profile", {})),
        "effective_rules": {
            "electrical": electrical_rules,
            "sanitary": sanitary_rules,
        },
        "calculation_profiles": {
            "electrical": electrical_profile,
            "sanitary": sanitary_profile,
        },
    }
    basis["design_basis_hash"] = hash_mep_design_basis(basis)
    return basis


def hash_mep_design_basis(basis: dict[str, Any]) -> str:
    stable = deepcopy(basis)
    stable.pop("design_basis_hash", None)
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _hash_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
