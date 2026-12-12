"""Frozen, hashable MEP design basis shared by calculations and exports."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from src.shared.residential_defaults import PRELIMINARY_PUMP_HEAD_M
from app.services.calculators.constants import AMPACITY_TABLE, RESISTANCE_TABLE
from app.services.calculators.sanitary import resolve_sanitary_profiles
from app.services.calculators.voltage_drop import resolve_voltage_drop_profile
from app.services.calculators.sanitary_placement import PLACEMENT_POLICY


MEP_DESIGN_BASIS_SCHEMA = "scaffold.mep_design_basis/1"
MEP_HASH_PROFILE = "json-string-keys-sorted/1"
DEFAULT_EARTH_ROD_LENGTH_M = 2.4
DEFAULT_EARTH_ROD_DIAMETER_M = 0.016
# This is an explicit preliminary reference condition, not a site-installation
# verification. A Brief or StandardProfile may override it for the actual route.
DEFAULT_AMPACITY_DERATING_FACTOR = 1.0
DEFAULT_AMPACITY_DERATING_BASIS = (
    "reference ambient; one branch circuit per PVC conduit; "
    "engineer to replace for grouping or elevated temperature"
)
MEP_EFFECTIVE_DEFAULTS: dict[str, dict[str, Any]] = {
    "hvac": {
        "conditioning_policy": {
            "profile_id": "residential-conditioned-room-intent/1",
            "room_types": ["bedroom"],
        },
    },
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
        "lighting_inventory_policy": {
            "profile_id": "residential-lighting-inventory/1",
            "room_counts": {"bedroom": 1, "bathroom": 1},
        },
        "stair_lighting_policy": {
            "profile_id": "residential-stair-lighting/1",
            "lights_per_served_floor": 1,
            "switch_topology": "two_location",
            "preliminary_switch_separation_m": 0.4,
        },
        "explicit_load_ownership_policy": {
            "profile_id": "residential-explicit-load-owner/1",
            "equipment_prefixes": {"air_conditioner": ["air conditioner", "a/c", "ac"]},
            "room_type_aliases": {"living": "living_room", "dining": "dining_room", "utility": "utility_room"},
        },
        "watt_per_point": 12.0,
        "site_equipment_placement_policy": {
            "profile_id": "residential-rear-service-anchor/1",
            "load_types": ["pump"],
            "service_room_types": ["utility", "utility_room", "kitchen"],
            "anchor_offset_m": 0.4,
        },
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
        # Preliminary residential intent, not utility-approved equipment.
        "service_equipment": {
            "profile_id": "residential-service-equipment/1",
            "metering_type": "direct",
            "incoming_fuse_required": False,
            "phase_indicator_required": False,
            "main_breaker_type": None,
            "main_breaker_poles": None,
        },
        "default_panel_id": "LP-1",
        "branch_interrupting_capacity_ka": 6.0,
        "main_interrupting_capacity_ka": 10.0,
        "upstream_panel": "MDB",
        "panel_location": "INDOOR",
        "panel_mounting": "WALL MOUNTED",
        "grounding_system": "TN-C-S",
        "earth_bar": "50x6 mm copper earth bar at MDB",
        "earth_electrode": (
            f"Copper-clad rod {DEFAULT_EARTH_ROD_DIAMETER_M * 1000:g} mm x {DEFAULT_EARTH_ROD_LENGTH_M:g} m"
        ),
        "earth_resistance_ohm": 5.0,
    },
    "sanitary": {
        "placement_policy": PLACEMENT_POLICY,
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
        "pump_head_m": PRELIMINARY_PUMP_HEAD_M,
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


def _electrical_spatial_source(runtime_snapshot: dict[str, Any]) -> dict[str, Any] | None:
    architecture = runtime_snapshot.get("architecture_geometry")
    if architecture is None:
        return None
    if not isinstance(architecture, dict) or not architecture.get("schema"):
        raise ValueError("ELECTRICAL_SPATIAL_SOURCE_INVALID: architecture snapshot schema missing")
    ancillary = architecture.get("ancillary_geometry")
    if not isinstance(ancillary, dict):
        raise ValueError("ELECTRICAL_SPATIAL_SOURCE_INVALID: ancillary geometry missing")
    source: dict[str, Any] = {
        "schema": "scaffold.electrical_spatial_source/1",
        "source_schema": architecture["schema"],
    }
    for name in ("floors", "rooms", "boundaries", "walls", "openings",
                 "stair_shafts", "site_boundary_vertices"):
        rows = ancillary.get(name) if name in {"stair_shafts", "site_boundary_vertices"} else architecture.get(name)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"ELECTRICAL_SPATIAL_SOURCE_INVALID: {name} requires source rows")
        # Run association is not a physical fact. Keep all source coordinates,
        # units, IDs and status, without making identical replays hash differently.
        source[name] = [{key: deepcopy(value) for key, value in row.items()
                         if key != "design_run_id"} for row in rows]
    return source


def build_mep_design_basis(runtime_snapshot: dict[str, Any]) -> dict[str, Any]:
    """Extract the immutable MEP inputs from a RuntimeHouseSpec snapshot."""
    electrical_rules = effective_mep_rules(runtime_snapshot, "electrical")
    sanitary_rules = effective_mep_rules(runtime_snapshot, "sanitary")
    hvac_rules = effective_mep_rules(runtime_snapshot, "hvac")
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
        "hash_profile": MEP_HASH_PROFILE,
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
        "hvac": deepcopy(runtime_snapshot.get("hvac", {})),
        "standard_profile": deepcopy(runtime_snapshot.get("standard_profile", {})),
        "effective_rules": {
            "electrical": electrical_rules,
            "sanitary": sanitary_rules,
            "hvac": hvac_rules,
        },
        "calculation_profiles": {
            "electrical": electrical_profile,
            "sanitary": sanitary_profile,
        },
    }
    spatial_source = _electrical_spatial_source(runtime_snapshot)
    if spatial_source is not None:
        basis["electrical_spatial_source"] = spatial_source
        architecture = runtime_snapshot["architecture_geometry"]
        if not architecture.get("project_id") or not architecture.get("spec_id"):
            raise ValueError("SANITARY_SPATIAL_SOURCE_INVALID: frozen project/spec identity missing")
        basis["sanitary_spatial_source"] = {
            "schema": "scaffold.sanitary_spatial_source/1",
            "coordinate_units": "m",
            "source_schema": spatial_source["source_schema"],
            "project_id": deepcopy(architecture["project_id"]),
            "spec_id": deepcopy(architecture["spec_id"]),
            **{name: deepcopy(spatial_source[name])
               for name in ("floors", "rooms", "boundaries", "walls", "openings")},
        }
    basis["design_basis_hash"] = hash_mep_design_basis(basis)
    return basis


def hash_mep_design_basis(basis: dict[str, Any]) -> str:
    stable = deepcopy(basis)
    stable.pop("design_basis_hash", None)
    # JSON/JSONB stringifies numeric table keys. Canonicalize before sorting,
    # but never collapse two source keys into one engineering value.
    stable = json.loads(
        json.dumps(stable, ensure_ascii=False, default=str, allow_nan=False),
        object_pairs_hook=_unique_json_object,
    )
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"MEP_DESIGN_BASIS_DUPLICATE_JSON_KEY:{key}")
        result[key] = value
    return result


def _hash_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
