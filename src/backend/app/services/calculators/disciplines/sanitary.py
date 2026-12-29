"""Water, drainage, fixtures and pump demand."""
from __future__ import annotations

from typing import Any

from .inputs import _nested, _profile_rules, _room_floor, _room_key


def _calc_sanitary(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate sanitary/plumbing results."""
    from app.services.mep_design_basis import sanitary_slope_for_diameter
    from src.shared.residential_defaults import checked_pump_head_m
    from app.services.sanitary_supply_source import resolve_supply_input_roles

    from app.services.calculators.sanitary import (
        daily_water_demand,
        dfu_total,
        resolve_sanitary_profiles,
        septic_tank_size,
        water_tank_size,
        wsfu_total,
    )
    from app.services.calculators.sanitary import pump_power as _pump_power

    occupants = spec.get("occupants", 4)
    rooms = [room for room in spec.get("rooms", []) if isinstance(room, dict)]
    sanitary = (
        spec.get("sanitary", {}) if isinstance(spec.get("sanitary"), dict) else {}
    )
    profile = _profile_rules(spec, "sanitary")

    # Water demand
    demand_per_person = float(
        _nested(
            sanitary,
            "water_supply",
            "demand_per_person",
            default=profile.get("demand_per_person_l_day", 200.0),
        )
        or 200.0
    )
    q_day = daily_water_demand(occupants, demand_l_per_person_day=demand_per_person)

    # Tank sizing
    reserve_days = float(
        _nested(
            sanitary, "septic", "reserve_days", default=profile.get("reserve_days", 1.0)
        )
        or 1.0
    )
    tank = water_tank_size(q_day, reserve_days=reserve_days)

    # WSFU — count fixtures from rooms
    fixture_units: list[dict[str, Any]] = []
    fixtures: list[dict[str, Any]] = []
    sanitary_profiles = resolve_sanitary_profiles(profile)
    wsfu_table = sanitary_profiles["wsfu_fixture_units"]
    dfu_table = sanitary_profiles["dfu_fixture_units"]
    demand_curve = sanitary_profiles["wsfu_demand_curve_gpm"]
    wsfu_profile_id = str(sanitary_profiles["wsfu_fixture_profile_id"])
    dfu_profile_id = str(sanitary_profiles["dfu_fixture_profile_id"])
    demand_profile_id = str(sanitary_profiles["wsfu_demand_profile_id"])

    waste_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_waste",
            default=profile.get("waste_diameter_mm", 50),
        )
        or 50
    )
    vent_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_vent",
            default=profile.get("vent_diameter_mm", 50),
        )
        or 50
    )
    soil_size = int(
        _nested(
            sanitary,
            "drainage",
            "pipe_size_soil",
            default=profile.get("soil_diameter_mm", 100),
        )
        or 100
    )
    supply_roles = resolve_supply_input_roles(sanitary, profile)
    supply_size = int(supply_roles["branch"]["nominal_mm"])
    riser_supply_size = int(supply_roles["riser"]["nominal_mm"])
    slope_min = str(profile.get("minimum_slope", "1:50") or "1:50")
    slope_by_diameter_raw = profile.get("slope_by_diameter_mm", {})
    slope_by_diameter = (
        dict(slope_by_diameter_raw) if isinstance(slope_by_diameter_raw, dict) else {}
    )

    slope_rules = {
        "minimum_slope": slope_min,
        "slope_by_diameter_mm": slope_by_diameter,
    }

    def add_fixture(room: dict[str, Any], fixture_type: str, ordinal: int) -> None:
        room_id = str(room.get("id") or room.get("name") or f"room-{ordinal}")
        drain_size = soil_size if fixture_type == "water_closet" else waste_size
        fixtures.append(
            {
                "fixture_id": f"FX-{room_id}-{fixture_type}-{ordinal:02d}",
                "fixture_type": fixture_type,
                "room_id": room_id,
                "room_name": str(room.get("name") or room_id),
                "floor_number": _room_floor(room),
                "wsfu": wsfu_table[fixture_type],
                "dfu": dfu_table[fixture_type],
                "supply_diameter_mm": 0
                if fixture_type == "floor_drain"
                else supply_size,
                "drain_diameter_mm": drain_size,
                "vent_diameter_mm": vent_size,
                "slope_label": sanitary_slope_for_diameter(slope_rules, drain_size),
                "source_status": "derived_preliminary",
                "source_ref": {
                    "source_table": "bim.rooms",
                    "source_id": room_id,
                    "source_field": "room_type",
                    "wsfu_profile_id": wsfu_profile_id,
                    "dfu_profile_id": dfu_profile_id,
                },
            }
        )
        fixture_units.append({"fixture": fixture_type, "quantity": 1})

    for room in rooms:
        rtype = _room_key(room)
        if "bath" in rtype or "toilet" in rtype:
            for fixture_type in ("water_closet", "lavatory", "shower", "floor_drain"):
                add_fixture(room, fixture_type, len(fixtures) + 1)
        elif "kitchen" in rtype:
            add_fixture(room, "kitchen_sink", len(fixtures) + 1)

    if spec.get("sanitary_spatial_source") is not None:
        from app.services.calculators.sanitary_placement import place_sanitary_fixtures

        fixtures = place_sanitary_fixtures(
            fixtures, spec["sanitary_spatial_source"], profile["placement_policy"])

    wsfu_result: dict[str, Any] = {}
    dfu_result: float = 0.0
    if fixture_units:
        wsfu_result = wsfu_total(
            fixture_units,
            fixture_unit_table=wsfu_table,
            demand_curve_gpm=demand_curve,
            fixture_profile_id=wsfu_profile_id,
            demand_profile_id=demand_profile_id,
        )
        dfu_result = dfu_total(
            fixture_units,
            fixture_unit_table=dfu_table,
        )

    # Septic tank
    septic = septic_tank_size(q_day, occupants=occupants)

    display_peak_flow_lpm = float(wsfu_result.get("peak_flow_lpm", 0.0) or 0.0)
    calculation_peak_flow_lpm = float(
        wsfu_result.get(
            "calculation_peak_flow_lpm",
            display_peak_flow_lpm,
        )
        or 0.0
    )
    pump_flow_m3_s = calculation_peak_flow_lpm / 60_000.0
    pump_head_m = checked_pump_head_m(
        _nested(sanitary, "storage", "pump_head_m", default=profile["pump_head_m"])
    )
    pump_efficiency = float(
        _nested(
            sanitary,
            "storage",
            "pump_efficiency",
            default=profile.get("pump_efficiency", 0.70),
        )
        or 0.70
    )
    pump_power_w = _pump_power(pump_flow_m3_s, pump_head_m, efficiency=pump_efficiency)
    duty = None
    if spec.get("pump_curve_edition"):
        from app.services.calculators.pump_duty import EDITION, match_duty

        if spec["pump_curve_edition"] != EDITION:
            raise ValueError("Unknown pump curve edition")
        duty = match_duty(calculation_peak_flow_lpm, pump_head_m)
    route_constraints: dict[str, Any] = {
        "soil_diameter_mm": soil_size,
        "waste_diameter_mm": waste_size,
        "vent_diameter_mm": vent_size,
        "supply_diameter_mm": supply_size,
        "riser_supply_diameter_mm": riser_supply_size,
        "main_supply_diameter_mm": supply_roles["main"]["nominal_mm"],
        "supply_input_roles": supply_roles,
        "minimum_slope": slope_min,
        "soil_slope_label": sanitary_slope_for_diameter(slope_rules, soil_size),
        "drain_material": str(profile.get("drain_material") or "PVC"),
        "vent_material": str(profile.get("vent_material") or "PVC"),
        "supply_material": str(profile.get("supply_material") or "PPR"),
        "sewer_destination": str(
            profile.get("sewer_destination") or "septic_tank_or_public"
        ),
        "cleanout_required": bool(profile.get("cleanout_required", True)),
        "source_status": "profile_default",
    }
    requested_tank_side = sanitary.get("wastewater_tank_side")
    if requested_tank_side is not None:
        from app.services.calculators.sanitary import select_wastewater_terminal

        route_constraints["wastewater_terminal"] = select_wastewater_terminal(
            requested_tank_side, spec.get("architecture_geometry") or {},
        )
    if slope_by_diameter:
        route_constraints["slope_by_diameter_mm"] = slope_by_diameter

    return {
        "daily_demand_l": round(q_day, 0),
        "demand_basis": {
            "occupants": int(occupants),
            "demand_l_per_person_day": demand_per_person,
            "special_demand_l": 0.0,
            "formula": ("Q_day_L=occupants*demand_L_per_person_day+special_demand_L"),
            "source_status": "calculated_from_runtime_spec_and_profile",
        },
        "tank": tank,
        "fixtures": fixtures,
        "wsfu": wsfu_result,
        "dfu_total": round(dfu_result, 1),
        "septic": septic,
        "fixture_count": len(fixtures),
        "pump_power_w": round(pump_power_w, 1),
        "pump_basis": {
            "peak_flow_lpm": round(display_peak_flow_lpm, 1),
            "calculation_peak_flow_lpm": calculation_peak_flow_lpm,
            "flow_m3_s": pump_flow_m3_s,
            "head_m": pump_head_m if duty else round(pump_head_m, 2),
            **({"duty": duty} if duty else {}),
            "efficiency": round(pump_efficiency, 3),
            "fluid_density_kg_m3": 1000.0,
            "gravity_m_s2": 9.81,
            "hydraulic_power_formula": "P_W=rho_kg_m3*g_m_s2*Q_m3_s*H_m/eta",
            "flow_input_precision": "unrounded_wsfu_demand_table_conversion",
            "source_status": "calculated_from_preliminary_inputs",
            "flow_formula_profile": demand_profile_id,
            "fixture_profile_id": wsfu_profile_id,
            "engineer_review_required": True,
        },
        "calculation_profiles": sanitary_profiles,
        "route_constraints": route_constraints,
        "source_status": "derived_preliminary",
        "warnings": (
            []
            if sanitary_profiles["jurisdiction_override_complete"]
            else [
                "Sanitary fixture units use a versioned residential reference "
                "profile; governing Thai StandardProfile and engineer review remain required."
            ]
        ),
    }
