"""Electrical circuits, sizing and load schedules."""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from ..house_result import HouseCalculationResult
from .electrical_loads import _derived_residential_loads
from .inputs import _nested, _profile_rules, _room_key
from .supply import _branch_supply


def _calc_electrical(
    spec: dict[str, Any], pass1_result: HouseCalculationResult
) -> dict[str, Any]:
    """Calculate an inspectable residential circuit inventory for E1/E2."""
    from app.services.calculators.breaker_sizer import (
        select_breaker,
        select_main_breaker,
    )
    from app.services.calculators.constants import (
        AMPACITY_TABLE,
        SERVICE_BREAKER_PROFILE_ID,
    )
    from app.services.calculators.conduit_sizer import select_conduit
    from app.services.calculators.province_basis import SMALL_METER_LOAD_A
    from app.services.calculators.voltage_drop import resolve_voltage_drop_profile
    from app.services.calculators.wire_sizer import (
        resolve_route_wire_sizing,
        resolve_minimum_branch_conductor_size,
        select_protective_conductor_size,
        select_wire_size,
    )

    elec = (
        spec.get("electrical", {}) if isinstance(spec.get("electrical"), dict) else {}
    )
    profile = _profile_rules(spec, "electrical")
    frozen_profile = spec.get("standard_profile")
    frozen_rules = frozen_profile.get("rules") if isinstance(frozen_profile, dict) else None
    electrical_rules = frozen_rules.get("electrical") if isinstance(frozen_rules, dict) else None
    supply = elec.get("supply", {}) if isinstance(elec.get("supply"), dict) else {}
    voltage_ln, pf_default = _branch_supply(spec)

    phase_count_raw = supply.get("phases")
    if phase_count_raw is None or phase_count_raw == "":
        phase_count_raw = elec.get("phases")
    if isinstance(phase_count_raw, dict) and "value" in phase_count_raw:
        phase_count_source = str(phase_count_raw.get("source") or "")
        phase_count_raw = phase_count_raw.get("value")
    else:
        phase_count_source = "user" if phase_count_raw not in (None, "") else ""
    explicit_phase_selected = (
        phase_count_raw not in (None, "")
        and phase_count_source not in {"system_default", "default"}
    )
    if phase_count_raw is None or phase_count_raw == "":
        phase_count_raw = profile.get("default_phase_count", 1)
    if isinstance(phase_count_raw, dict):
        phase_count_raw = phase_count_raw.get("value", 1)
    phase_count = int(phase_count_raw)
    if phase_count not in {1, 3}:
        raise ValueError(
            f"Electrical design basis has invalid phase_count={phase_count}"
        )
    auto_upgrade_cfg = elec.get("auto_upgrade_three_phase")
    if isinstance(auto_upgrade_cfg, dict):
        auto_upgrade_three_phase = bool(auto_upgrade_cfg.get("value", False))
        auto_upgrade_threshold_a = float(auto_upgrade_cfg.get("threshold_a", 80.0) or 80.0)
    else:
        auto_upgrade_three_phase = bool(auto_upgrade_cfg)
        auto_upgrade_threshold_a = 80.0

    voltage_ll_raw = supply.get("line_voltage")
    if voltage_ll_raw is None or voltage_ll_raw == "":
        voltage_ll_raw = elec.get("voltage_ll")
    if voltage_ll_raw is None or voltage_ll_raw == "":
        voltage_ll_raw = profile.get("voltage_ll", 400.0)
    voltage_ll = float(voltage_ll_raw)
    if not math.isfinite(voltage_ll) or voltage_ll <= 0:
        raise ValueError(f"Electrical design basis has invalid voltage_ll={voltage_ll}")
    voltage_drop_profile = resolve_voltage_drop_profile(profile)
    conductor_temperature_c = float(voltage_drop_profile["conductor_temperature_c"])
    reactance_ohm_per_km = float(voltage_drop_profile["reactance_ohm_per_km"])
    voltage_drop_formula_profile = str(
        voltage_drop_profile["voltage_drop_formula_profile"]
    )

    explicit = []
    for source_index, item in enumerate(elec.get("loads", [])):
        if not isinstance(item, dict):
            continue
        from app.services.calculators.electrical_ownership import resolve_explicit_load_owner

        normalized = resolve_explicit_load_owner(
            item, spec.get("rooms", []), profile["explicit_load_ownership_policy"],
        )
        normalized["source_ref"] = {
            "source_table": "bim.project_specs",
            "source_field": f"electrical.loads[{source_index}]",
            **dict(normalized.get("source_ref") or {}),
        }
        if normalized.get("room_id") and not normalized.get("room_ids"):
            normalized["room_ids"] = [str(normalized["room_id"])]
        normalized.setdefault("source_status", "user_provided")
        explicit.append(normalized)
    explicit_types = {
        str(item.get("type") or "general").strip().lower() for item in explicit
    }
    suppressed_derived_types: set[str] = set()
    derived_base = _derived_residential_loads(spec, elec)
    loads = explicit + [
        item
        for item in derived_base
        if item.get("stair_lighting_group")
        or str(item.get("type") or "general").strip().lower() not in explicit_types
    ]
    suppressed_derived_types.update(
        str(item.get("type") or "general").strip().lower()
        for item in derived_base
        if not item.get("stair_lighting_group")
        and str(item.get("type") or "general").strip().lower() in explicit_types
    )
    derived_ac_rooms = pass1_result.hvac.get("ac_rooms", [])
    if derived_ac_rooms and "air_conditioner" in explicit_types:
        suppressed_derived_types.add("air_conditioner")
    for ac in [] if "air_conditioner" in explicit_types else derived_ac_rooms:
        circuit_load = ac.get("circuit_load", {})
        power = float(circuit_load.get("power_w", 0.0) or 0.0)
        if power > 0:
            loads.append(
                {
                    "name": f"AC {ac.get('room_name', 'Room')}",
                    "type": "air_conditioner",
                    "power_w": power,
                    "connected_load_va": power / pf_default,
                    "demand_factor": 1.0,
                    "floor_number": int(ac.get("floor_number", 1) or 1),
                    "room_ids": [str(ac["room_id"])] if ac.get("room_id") else [],
                    "source_status": "calculated",
                    "source_ref": {
                        "source_table": "bim.calc_results",
                        "source_field": "hvac.ac_rooms[*].circuit_load",
                        "conditioning_basis": ac.get("conditioning_basis", "needs_data"),
                        "conditioning_policy": deepcopy(pass1_result.hvac.get("conditioning_policy", {})),
                    },
                }
            )
    pump_w = float(pass1_result.sanitary.get("pump_power_w", 0.0) or 0.0)
    explicit_pump = bool({"pump", "water_pump"} & explicit_types)
    if pump_w > 0 and explicit_pump:
        suppressed_derived_types.add("pump")
    if pump_w > 0 and not explicit_pump:
        pump_basis = pass1_result.sanitary.get("pump_basis") or {}
        pump_ref = {"source_table": "bim.calc_results", "source_field": "sanitary.pump_power_w"}
        pump_va = pump_w / pf_default
        if spec.get("pump_curve_edition"):
            from app.services.calculators.pump_duty import validate_duty

            duty = validate_duty(pump_basis.get("duty"), pump_basis["calculation_peak_flow_lpm"], pump_basis["head_m"])
            lo, hi = duty["voltage_range_v"]
            if not lo <= voltage_ln <= hi or duty["input_w"] < pump_w:
                raise ValueError(f"Supply or motor power incompatible with {duty['code']}")
            pump_w, pump_va = duty["input_w"], voltage_ln * duty["current_a"]
            pump_ref.update(source_field="sanitary.pump_basis.duty.input_w", model=duty["code"],
                            curve_url=duty["curve_url"])
        loads.append(
            {
                "name": "Water Pump",
                "type": "pump",
                "power_w": pump_w,
                "connected_load_va": pump_va,
                # Design ratio for the two nameplate limits, not a measured running PF.
                "power_factor": pump_w / pump_va,
                "demand_factor": 1.0,
                "requires_rcd": True,
                "source_status": "calculated",
                "source_ref": pump_ref,
            }
        )
    ev = spec.get("ev", {}) if isinstance(spec.get("ev"), dict) else {}
    explicit_ev = bool({"ev_charger", "electric_vehicle_charger"} & explicit_types)
    if spec.get("has_ev", False) and explicit_ev:
        suppressed_derived_types.add("ev_charger")
    if spec.get("has_ev", False) and not explicit_ev:
        parking = [room for room in spec.get("rooms", [])
                   if str(room.get("type", room.get("room_type", ""))).lower() == "parking"]
        ev_owner: dict[str, object] = {}
        ownership: dict[str, object] = {
            "ownership_rule": "SCAFFOLD-DERIVED-EV-PARKING/1",
            "ownership_status": "needs_data",
            "ownership_issue": "missing_or_ambiguous_source_parking_room",
            "requires_engineer_signoff": True,
        }
        if (len(parking) == 1 and parking[0].get("id")
                and type(parking[0].get("floor_number")) is int and parking[0]["floor_number"] >= 1):
            ev_room = parking[0]
            ev_owner = {"room_ids": [str(ev_room["id"])], "floor_number": ev_room["floor_number"]}
            ownership = {
                "ownership_rule": "SCAFFOLD-DERIVED-EV-PARKING/1",
                "ownership_method": "unique_source_parking_room",
                "ownership_status": "derived_preliminary",
                "ownership_room_id": str(ev_room["id"]),
                "ownership_room_name": ev_room.get("name"),
                "requires_engineer_signoff": True,
            }
        ev_w = (
            float(
                ev.get("charger_power_kw", profile.get("ev_charger_power_kw", 7.0))
                or 7.0
            )
            * 1000.0
        )
        loads.append(
            {
                "name": "EV Charger",
                "type": "ev_charger",
                "power_w": ev_w,
                "connected_load_va": ev_w / pf_default,
                "demand_factor": 1.0,
                "poles": 3 if phase_count == 3 else 1,
                "phase": "3PH" if phase_count == 3 else "L1",
                "requires_rcd": True,
                **ev_owner,
                "source_status": "user_provided",
                "source_ref": {
                    "source_table": "bim.project_specs",
                    "source_field": "has_ev|ev.charger_power_kw",
                    **ownership,
                },
            }
        )

    # The fans come last, so the circuit numbers of every earlier load stay the same.
    fan_source = spec.get("mechanical_source")
    if fan_source and "ventilation_fan" in explicit_types:
        suppressed_derived_types.add("ventilation_fan")
    elif fan_source:
        from app.services.calculators.room_ventilation import review_ventilation
        from app.services.exhaust_fans import fan_loads, fan_rows

        review = review_ventilation(fan_source["snapshot"], pass1_result.hvac, run_id=fan_source["run_id"],
                                    spec_id=fan_source["spec_id"])
        if review is not None:
            fans = fan_rows(review, fan_source["snapshot"]["architecture_geometry"])
            pass1_result.hvac["exhaust_fans"] = fans
            loads.extend(fan_loads(fans, pf_default))

    from app.services.calculators.rcd_checker import check_rcd_requirement, is_integral_rcbo

    protected_rooms = {
        str(room.get("id") or room.get("name"))
        for room in spec.get("rooms", [])
        if (room.get("id") or room.get("name")) and check_rcd_requirement(_room_key(room))["required"]
    }
    protect_all = elec.get("protect_all_branch_circuits") is True
    circuits: list[dict[str, Any]] = []
    for index, load in enumerate(loads, start=1):
        load_name = str(load.get("name") or f"Circuit {index}")
        room_ids = list(load.get("room_ids", []))
        requires_rcd = bool(
            protect_all or load.get("requires_rcd", False) or protected_rooms.intersection(map(str, room_ids))
        )
        quantity_raw = load.get("quantity", 1)
        if isinstance(quantity_raw, bool):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid quantity={quantity_raw!r}"
            )
        quantity_float = float(quantity_raw)
        if (
            not math.isfinite(quantity_float)
            or quantity_float < 1
            or not quantity_float.is_integer()
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid quantity={quantity_raw!r}"
            )
        quantity = int(quantity_float)
        unit_power_w = float(load.get("power_w", 0.0) or 0.0)
        if not math.isfinite(unit_power_w) or unit_power_w < 0:
            raise ValueError(
                f"Electrical load {load_name!r} has negative power_w={unit_power_w}"
            )
        load_pf_raw = load.get("power_factor")
        has_explicit_pf = load_pf_raw is not None and load_pf_raw != ""
        connected_va_raw = load.get("connected_load_va")
        has_explicit_va = connected_va_raw is not None and connected_va_raw != ""
        if connected_va_raw is not None and connected_va_raw != "":
            unit_connected_va = float(connected_va_raw)
        elif unit_power_w == 0:
            unit_connected_va = 0.0
        else:
            unit_connected_va = unit_power_w / pf_default
        inferred_pf = (
            unit_power_w / unit_connected_va
            if not has_explicit_pf
            and has_explicit_va
            and unit_power_w > 0
            and unit_connected_va > 0
            else None
        )
        if load_pf_raw is not None and load_pf_raw != "":
            load_pf = float(load_pf_raw)
        elif inferred_pf is not None:
            load_pf = inferred_pf
        else:
            load_pf = pf_default
        if not math.isfinite(load_pf) or not 0 < load_pf <= 1:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid power_factor={load_pf}"
            )
        if not has_explicit_va and unit_power_w > 0:
            unit_connected_va = unit_power_w / load_pf
        if not math.isfinite(unit_connected_va) or unit_connected_va < 0:
            raise ValueError(
                f"Electrical load {load_name!r} has negative connected_load_va="
                f"{unit_connected_va}"
            )
        expected_unit_power_w = unit_connected_va * load_pf
        if (
            unit_power_w > 0
            and unit_connected_va > 0
            and not math.isclose(
                unit_power_w,
                expected_unit_power_w,
                rel_tol=0.01,
                abs_tol=1.0,
            )
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has inconsistent power_w, "
                "connected_load_va, and power_factor: "
                f"{unit_power_w:g} W != {unit_connected_va:g} VA x {load_pf:g}"
            )
        if unit_power_w == 0 and unit_connected_va > 0:
            unit_power_w = expected_unit_power_w
        if unit_power_w > 0 and unit_connected_va == 0:
            raise ValueError(
                f"Electrical load {load_name!r} has zero connected_load_va for positive power_w"
            )
        power_w = unit_power_w * quantity
        connected_va = unit_connected_va * quantity
        demand_factor_raw = load.get("demand_factor")
        demand_factor = (
            1.0
            if demand_factor_raw is None or demand_factor_raw == ""
            else float(demand_factor_raw)
        )
        if not math.isfinite(demand_factor) or not 0 <= demand_factor <= 1:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid demand_factor={demand_factor}"
            )
        demand_va = connected_va * demand_factor
        demand_w = power_w * demand_factor
        poles_raw = load.get("poles")
        poles = 1 if poles_raw is None or poles_raw == "" else int(poles_raw)
        if poles < 1:
            raise ValueError(f"Electrical load {load_name!r} has invalid poles={poles}")
        raw_phase = str(load.get("phase") or "").strip().upper()
        canonical_phase = {"L1": "A", "L2": "B", "L3": "C"}.get(raw_phase, raw_phase)
        is_three_phase = phase_count == 3 and (
            poles >= 3 or canonical_phase in {"3PH", "3P", "ABC", "A/B/C"}
        )
        current_a = (
            connected_va / (math.sqrt(3.0) * voltage_ll)
            if is_three_phase
            else connected_va / voltage_ln
        )
        load_type = str(load.get("type") or "general").strip().lower()
        minimum_wire_size = resolve_minimum_branch_conductor_size(load_type, profile)
        continuous = load_type == "lighting"
        breaker_a, utilization = select_breaker(current_a, continuous=continuous)
        interrupting_capacity_raw = (
            load.get("ic_ka")
            or load.get("interrupting_capacity_ka")
            or profile.get("branch_interrupting_capacity_ka")
        )
        if interrupting_capacity_raw in (None, ""):
            raise ValueError(
                f"Electrical load {load_name!r} has no branch interrupting-capacity basis"
            )
        interrupting_capacity_ka = float(interrupting_capacity_raw)
        if not math.isfinite(interrupting_capacity_ka) or interrupting_capacity_ka <= 0:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid "
                f"interrupting_capacity_ka={interrupting_capacity_ka}"
            )
        derating_raw = load.get("ampacity_derating_factor")
        derating_source_status = "user_provided"
        derating_basis = str(
            load.get("ampacity_derating_basis") or "project electrical load input"
        )
        if derating_raw is None or derating_raw == "":
            derating_raw = profile.get("ampacity_derating_factor")
            derating_source_status = (
                "profile_default"
                if derating_raw is not None and derating_raw != ""
                else "needs_data"
            )
            derating_basis = str(
                profile.get("ampacity_derating_basis")
                or "missing installation derating basis"
            )
        if (
            derating_source_status == "needs_data"
            or derating_raw is None
            or derating_raw == ""
        ):
            ampacity_derating_factor = 1.0
        else:
            ampacity_derating_factor = float(derating_raw)
        if (
            not math.isfinite(ampacity_derating_factor)
            or not 0 < ampacity_derating_factor <= 1
        ):
            raise ValueError(
                f"Electrical load {load_name!r} has invalid "
                f"ampacity_derating_factor={ampacity_derating_factor}"
            )
        requested_wire_raw = load.get("wire_mm2")
        has_explicit_wire = requested_wire_raw is not None and requested_wire_raw != ""
        raw_wire_source_status = load.get("wire_source_status")
        wire_source_status = (
            str(raw_wire_source_status)
            if has_explicit_wire and raw_wire_source_status
            else "needs_data"
            if has_explicit_wire
            else "derived_preliminary"
        )
        if wire_source_status not in {
            "user_provided",
            "needs_data",
            "derived_preliminary",
            "calculated",
            "profile_default",
        }:
            raise ValueError(
                f"Electrical load {load_name!r} has invalid wire_source_status="
                f"{wire_source_status!r}"
            )
        if has_explicit_wire:
            wire_size = float(str(requested_wire_raw))
            if wire_size not in AMPACITY_TABLE:
                raise ValueError(
                    f"Electrical load {load_name!r} has unsupported wire_mm2={wire_size:g}"
                )
            if wire_size < minimum_wire_size:
                raise ValueError(
                    f"Electrical load {load_name!r} specifies wire_mm2={wire_size:g}, "
                    f"below the {load_type!r} profile minimum "
                    f"{minimum_wire_size:g} mm2"
                )
            ampacity = AMPACITY_TABLE[wire_size]
        else:
            wire_size, ampacity = select_wire_size(
                current_a,
                continuous=continuous,
                ampacity_derating_factor=ampacity_derating_factor,
            )
            if wire_size < minimum_wire_size:
                wire_size = minimum_wire_size
                ampacity = AMPACITY_TABLE[wire_size]
        floor_number = max(int(load.get("floor_number", 1) or 1), 1)
        spatial_placements = []
        placement_policy = profile["site_equipment_placement_policy"]
        if (load_type in placement_policy["load_types"] and not load.get("room_ids")
                and spec.get("electrical_spatial_source") is not None):
            from app.services.calculators.site_equipment import site_equipment_locations

            selection = load.get("source_ref") or {}
            from_duty = load_type == "pump" and selection.get("source_field") == "sanitary.pump_basis.duty.input_w"
            spatial_placements = site_equipment_locations(
                spec["electrical_spatial_source"], placement_policy, quantity=quantity,
                pump_model=selection["model"] if from_duty else None,
            )
            floor_number = spatial_placements[0]["floor_number"]
        route_length_raw = load.get("route_length_m")
        route_length: float | None = None
        if route_length_raw is not None and route_length_raw != "":
            route_length = float(route_length_raw)
            if not math.isfinite(route_length) or route_length < 0:
                raise ValueError(
                    f"Electrical load {load_name!r} has negative route_length_m={route_length}"
                )
        vd_pct: float | None = None
        vd_within_limit: bool | None = None
        vd_limit_pct: float | None = None
        effective_ampacity = ampacity * ampacity_derating_factor
        ampacity_within_limit = effective_ampacity >= (
            current_a * 1.25 if continuous else current_a
        )
        wire_sizing_basis = (
            "user_provided_wire_unverified"
            if wire_source_status == "user_provided"
            else "unverified_wire_provenance_preserved"
            if has_explicit_wire
            else "ampacity"
        )
        if route_length is not None:
            wire_result = resolve_route_wire_sizing(
                current_a,
                length_m=route_length,
                requested_wire_size_mm2=(
                    wire_size
                    if has_explicit_wire
                    and wire_source_status in {"user_provided", "needs_data"}
                    else minimum_wire_size
                ),
                wire_source_status=wire_source_status,
                phases=3 if is_three_phase else 1,
                system_voltage=voltage_ll if is_three_phase else voltage_ln,
                continuous=continuous,
                power_factor=load_pf,
                reactance_ohm_per_km=reactance_ohm_per_km,
                conductor_temperature_c=conductor_temperature_c,
                ampacity_derating_factor=ampacity_derating_factor,
            )
            wire_size = wire_result.wire_size_mm2
            ampacity = wire_result.ampacity_a
            effective_ampacity = wire_result.effective_ampacity_a
            ampacity_within_limit = wire_result.ampacity_within_limit
            vd_pct = wire_result.voltage_drop_pct
            vd_within_limit = wire_result.voltage_drop_within_limit
            vd_limit_pct = wire_result.voltage_drop_limit_pct
            wire_sizing_basis = wire_result.sizing_basis
        ground_wire = select_protective_conductor_size(wire_size)
        count_key = "branch_conductor_count_3ph" if is_three_phase else "branch_conductor_count_1ph"
        raw_count = load.get("conductor_count")
        count_source = "load"
        if raw_count is None:
            raw_count = profile[count_key]
            count_source = (
                "standard_profile" if isinstance(electrical_rules, dict) and count_key in electrical_rules
                else "system_default"
            )
        try:
            numeric_count = float(raw_count)
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Electrical load {load_name!r} has invalid conductor_count") from exc
        if isinstance(raw_count, bool) or not numeric_count.is_integer():
            raise ValueError(f"Electrical load {load_name!r} has invalid conductor_count")
        conductor_count = int(numeric_count)
        minimum_conductor_count = 5 if is_three_phase else 3
        if conductor_count < minimum_conductor_count:
            raise ValueError(
                f"Electrical load {load_name!r} has conductor_count="
                f"{conductor_count}; minimum is {minimum_conductor_count}"
            )
        current_carrying_count = conductor_count - 1
        conduit_size, conduit_fill_pct, conduit_within_limit = select_conduit(
            [*[wire_size] * current_carrying_count, ground_wire]
        )
        source_status = str(
            load.get("source_status")
            or ("user_provided" if explicit else "derived_preliminary")
        )
        route_source_status = (
            str(load.get("route_source_status") or "needs_data")
            if route_length is not None
            else "needs_data"
        )
        voltage_drop_source_status = (
            "calculated" if route_length is not None else "needs_data"
        )
        wire_ampacity_status = (
            "FAIL"
            if not ampacity_within_limit
            else "NEEDS_DATA"
            if derating_source_status == "needs_data"
            else "PASS"
        )
        load_source_ref = load.get("source_ref")
        load_source_ref = (
            dict(load_source_ref)
            if isinstance(load_source_ref, dict)
            else {
                "source_table": "bim.project_specs",
                "source_field": "electrical.loads",
            }
        )
        protection = str(profile["wet_area_protection"] if requires_rcd else profile["general_protection"]).strip()
        breaker_type = "MCCB" if breaker_a > 63 else "MCB"
        if requires_rcd and is_integral_rcbo(protection):
            breaker_type = "RCBO"
        circuits.append(
            {
                "load_id": str(
                    load.get("id")
                    or load.get("load_id")
                    or load.get("circuit_id")
                    or f"LOAD-{index:02d}"
                ),
                "circuit_id": str(load.get("circuit_id") or f"C-{index:02d}"),
                "circuit_no": index,
                "name": load_name,
                "description": str(load.get("description") or load_name),
                "type": load_type,
                "load_type": load_type,
                "quantity": quantity,
                "unit_power_w": round(unit_power_w, 2),
                "unit_connected_load_va": round(unit_connected_va, 2),
                "power_w": round(power_w, 2),
                "power_factor": round(load_pf, 4),
                "connected_load_va": round(connected_va, 2),
                "load_va": round(connected_va, 2),
                "demand_factor": round(demand_factor, 4),
                "demand_load_va": round(demand_va, 2),
                "demand_power_w": round(demand_w, 2),
                "current_a": round(current_a, 2),
                "phase": "3PH" if is_three_phase else canonical_phase,
                "poles": 3 if is_three_phase else 1,
                "wire_mm2": wire_size,
                "minimum_wire_size_mm2": minimum_wire_size,
                "minimum_wire_profile": "minimum_branch_wire_mm2_by_load_type",
                "wire_source_status": wire_source_status,
                "wire_ampacity_status": wire_ampacity_status,
                "ampacity_derating_factor": round(ampacity_derating_factor, 4),
                "ampacity_derating_source_status": derating_source_status,
                "ampacity_derating_basis": derating_basis,
                "effective_ampacity_a": round(effective_ampacity, 3),
                "ground_wire_mm2": ground_wire,
                "conductor_count": conductor_count,
                "conductor_count_source": count_source,
                "ampacity_a": ampacity,
                "mcb_a": breaker_a,
                "breaker_a": breaker_a,
                "ic_ka": round(interrupting_capacity_ka, 2),
                "utilization_pct": round(utilization, 1),
                "conduit_size_mm": conduit_size,
                "conduit": str(profile["conduit_material"]),
                "conduit_fill_pct": round(conduit_fill_pct, 2),
                "conduit_within_limit": conduit_within_limit,
                "route_length_m": round(route_length, 2)
                if route_length is not None
                else None,
                "voltage_drop_pct": round(vd_pct, 3) if vd_pct is not None else None,
                "voltage_drop_limit_pct": vd_limit_pct,
                "voltage_drop_status": (
                    "PASS"
                    if vd_within_limit is True
                    else "FAIL"
                    if vd_within_limit is False
                    else "NEEDS_DATA"
                ),
                "requires_rcd": requires_rcd,
                "rcd_type": protection,
                "breaker_type": breaker_type,
                "floor_number": floor_number,
                "room_ids": room_ids,
                "source_room_ids": list(room_ids),
                "device_counts_by_room": dict(load.get("device_counts_by_room", {})),
                **({"stair_lighting_group": deepcopy(load["stair_lighting_group"])}
                   if load.get("stair_lighting_group") else {}),
                **({"entry_light": dict(load["entry_light"])} if load.get("entry_light") else {}),
                **({"spatial_placements": spatial_placements} if spatial_placements else {}),
                "lighting_assessment_status": (
                    "NEEDS_ENGINEER_INPUT"
                    if load_type == "lighting"
                    else "NOT_APPLICABLE"
                ),
                "source_status": source_status,
                "route_source_status": route_source_status,
                "voltage_drop_source_status": voltage_drop_source_status,
                "engineer_review_required": (
                    wire_ampacity_status != "PASS"
                    or voltage_drop_source_status != "calculated"
                    or load_type == "lighting"
                ),
                "voltage_drop_formula_profile": voltage_drop_formula_profile,
                "conductor_temperature_c": conductor_temperature_c,
                "reactance_ohm_per_km": reactance_ohm_per_km,
                "source_ref": {
                    **load_source_ref,
                    **(
                        {"photometry_status": "NEEDS_ENGINEER_INPUT"}
                        if load_type == "lighting"
                        else {}
                    ),
                    "wire_source_status": wire_source_status,
                    "wire_sizing_basis": wire_sizing_basis,
                    "minimum_wire_size_mm2": minimum_wire_size,
                    "minimum_wire_profile": ("minimum_branch_wire_mm2_by_load_type"),
                    "interrupting_capacity_ka": round(
                        interrupting_capacity_ka,
                        2,
                    ),
                    "interrupting_capacity_profile": (
                        "branch_interrupting_capacity_ka"
                    ),
                    "ampacity_derating_factor": round(
                        ampacity_derating_factor,
                        4,
                    ),
                    "ampacity_derating_source_status": derating_source_status,
                    "ampacity_derating_basis": derating_basis,
                    "route_source_status": route_source_status,
                    "voltage_drop_source_status": voltage_drop_source_status,
                    "voltage_drop_formula_profile": voltage_drop_formula_profile,
                    "power_factor": round(load_pf, 4),
                    "quantity": quantity,
                    "unit_power_w": round(unit_power_w, 2),
                    "unit_connected_load_va": round(unit_connected_va, 2),
                    "conductor_temperature_c": conductor_temperature_c,
                    "reactance_ohm_per_km": reactance_ohm_per_km,
                },
            }
        )

    phase_upgrade_basis: str | None = None
    if (
        phase_count == 1
        and not explicit_phase_selected
        and auto_upgrade_three_phase
        and voltage_ln > 0
    ):
        projected_1p_demand_a = sum(float(row["demand_load_va"]) for row in circuits) / voltage_ln
        if projected_1p_demand_a > auto_upgrade_threshold_a:
            phase_count = 3
            phase_upgrade_basis = (
                f"auto_upgraded_1p_to_3p_demand_{projected_1p_demand_a:.1f}a_"
                f"exceeded_{auto_upgrade_threshold_a:g}a"
            )
            for circuit in circuits:
                if circuit.get("phase") == "L1":
                    circuit["phase"] = ""

    phase_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    if phase_count == 3:
        for circuit in sorted(
            circuits, key=lambda item: float(item["connected_load_va"]), reverse=True
        ):
            if circuit["phase"] == "3PH":
                share = float(circuit["connected_load_va"]) / 3.0
                for phase in phase_totals:
                    phase_totals[phase] += share
            elif circuit["phase"] in phase_totals:
                phase_totals[str(circuit["phase"])] += float(
                    circuit["connected_load_va"]
                )
            else:
                target = min(phase_totals, key=lambda phase: phase_totals[phase])
                circuit["phase"] = target
                phase_totals[target] += float(circuit["connected_load_va"])
    else:
        for circuit in circuits:
            circuit["phase"] = "L1"
            phase_totals["A"] += float(circuit["connected_load_va"])

    phase_demand_totals = {"A": 0.0, "B": 0.0, "C": 0.0}
    for circuit in circuits:
        demand_va = float(circuit["demand_load_va"])
        if phase_count == 3 and circuit["phase"] == "3PH":
            share = demand_va / 3.0
            for phase in phase_demand_totals:
                phase_demand_totals[phase] += share
        elif phase_count == 3 and circuit["phase"] in phase_demand_totals:
            phase_demand_totals[str(circuit["phase"])] += demand_va
        else:
            phase_demand_totals["A"] += demand_va

    total_connected_va = sum(float(row["connected_load_va"]) for row in circuits)
    total_demand_va = sum(float(row["demand_load_va"]) for row in circuits)
    phase_demand_currents = {
        phase: value / voltage_ln if voltage_ln > 0 else 0.0
        for phase, value in phase_demand_totals.items()
    }
    if phase_count == 3:
        # Mixed residential branch circuits are not inherently balanced.
        # Size the feeder from the highest line-neutral phase demand.
        main_current = max(phase_demand_currents.values(), default=0.0)
        main_current_basis = "max_phase_demand_va_over_voltage_ln"
    else:
        main_current = phase_demand_currents["A"]
        main_current_basis = "single_phase_demand_va_over_voltage_ln"
    main_breaker, main_util = select_main_breaker(main_current)
    spare_pct = (
        (main_breaker - main_current) / main_breaker * 100.0 if main_breaker else 0.0
    )
    phase_values = (
        list(phase_totals.values()) if phase_count == 3 else [phase_totals["A"]]
    )
    phase_average = sum(phase_values) / len(phase_values) if phase_values else 0.0
    imbalance = (
        ((max(phase_values) - min(phase_values)) / phase_average * 100.0)
        if phase_average
        else 0.0
    )
    demand_phase_values = (
        list(phase_demand_totals.values())
        if phase_count == 3
        else [phase_demand_totals["A"]]
    )
    demand_phase_average = (
        sum(demand_phase_values) / len(demand_phase_values)
        if demand_phase_values
        else 0.0
    )
    demand_imbalance = (
        (max(demand_phase_values) - min(demand_phase_values))
        / demand_phase_average
        * 100.0
        if demand_phase_average
        else 0.0
    )
    warnings: list[str] = []
    unresolved_lighting_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["lighting_assessment_status"] == "NEEDS_ENGINEER_INPUT"
    ]
    if unresolved_lighting_ids:
        warnings.append(
            "LUMINAIRE_PHOTOMETRY_NEEDS_ENGINEER_INPUT: catalog lumen, optics, "
            "mounting and room illumination evidence required for circuits: "
            + ", ".join(unresolved_lighting_ids)
        )
    if main_util > 100.0:
        warnings.append(
            "Calculated demand exceeds standard MCB table; engineer sizing required."
        )
    imbalance_limit = float(profile.get("phase_imbalance_limit_pct", 15.0) or 15.0)
    if phase_count == 3 and imbalance > imbalance_limit:
        warnings.append(
            f"Phase imbalance {imbalance:.1f}% exceeds {imbalance_limit:g}% StandardProfile limit."
        )
    derating_missing_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["ampacity_derating_source_status"] == "needs_data"
    ]
    derating_failure_ids = [
        str(circuit["circuit_id"])
        for circuit in circuits
        if circuit["wire_ampacity_status"] == "FAIL"
    ]
    if derating_missing_ids:
        warnings.append(
            "Cable ambient/grouping/installation derating factor requires "
            "engineer input for circuits: " + ", ".join(derating_missing_ids)
        )
    if derating_failure_ids:
        warnings.append(
            "Effective conductor ampacity is insufficient for circuits: "
            + ", ".join(derating_failure_ids)
        )
    installation_derating_status = (
        "FAIL"
        if derating_failure_ids
        else "NEEDS_DATA"
        if derating_missing_ids
        else "PASS"
    )

    meter_sizing_a = max(float(main_breaker), float(main_current))
    # The utilities allow less load on a small meter than its printed maximum, so the load decides as well.
    small_meter = meter_sizing_a <= 45.0 and float(main_current) <= SMALL_METER_LOAD_A
    if phase_count == 3:
        if small_meter:
            meter_rating = "15(45)A 3P"
        elif meter_sizing_a <= 100.0:
            meter_rating = "30(100)A 3P"
        else:
            meter_rating = "CT-rated 3P"
    elif small_meter:
        meter_rating = "15(45)A"
    elif meter_sizing_a <= 100.0:
        meter_rating = "30(100)A"
    else:
        meter_rating = "Utility review"

    meter_needs_review = phase_count == 1 and meter_sizing_a > 100.0
    if meter_needs_review:
        warnings.append("Single-phase service exceeds the direct meter range. Confirm utility service and metering.")

    return {
        "service_type": "3ph-400/230v" if phase_count == 3 else "1ph-230v",
        "phase_count": phase_count,
        "phases": phase_count,
        **({"phase_upgrade_basis": phase_upgrade_basis} if phase_upgrade_basis else {}),
        "voltage_ln": voltage_ln,
        "voltage_ll": voltage_ll,
        "panel_id": str(_nested(elec, "main_panel", "panel_id", default="LP-1")),
        "meter": {
            "rating": meter_rating,
            "phase_count": phase_count,
            "sizing_current_a": round(meter_sizing_a, 2),
            "basis": "MEA/PEA residential demand sizing",
        },
        "circuits": sorted(circuits, key=lambda item: int(item["circuit_no"])),
        "total_connected_w": round(sum(float(row["power_w"]) for row in circuits), 2),
        "total_connected_va": round(total_connected_va, 2),
        "total_demand_w": round(
            sum(float(row["demand_power_w"]) for row in circuits), 2
        ),
        "total_demand_va": round(total_demand_va, 2),
        "demand_factor": round(total_demand_va / total_connected_va, 4)
        if total_connected_va
        else 0.0,
        "main_breaker_a": main_breaker,
        "main_breaker_profile_id": SERVICE_BREAKER_PROFILE_ID,
        "main_current_a": round(main_current, 2),
        "spare_capacity_pct": round(spare_pct, 1),
        "phase_totals_va": {
            key: round(value, 2) for key, value in phase_totals.items()
        },
        "phase_demand_totals_va": (
            {key: round(value, 2) for key, value in phase_demand_totals.items()}
            if phase_count == 3
            else {"L1": round(phase_demand_totals["A"], 2)}
        ),
        "phase_demand_currents_a": (
            {key: round(value, 2) for key, value in phase_demand_currents.items()}
            if phase_count == 3
            else {"L1": round(phase_demand_currents["A"], 2)}
        ),
        "main_current_basis": main_current_basis,
        "phase_imbalance_pct": round(imbalance, 2),
        "phase_demand_imbalance_pct": round(demand_imbalance, 2),
        "load_inventory_policy": "explicit_type_overrides_cross_discipline_derived",
        "suppressed_derived_types": sorted(suppressed_derived_types),
        "installation_derating_status": installation_derating_status,
        "engineer_review_required": (
            installation_derating_status != "PASS"
            or meter_needs_review
            or bool(unresolved_lighting_ids)
            or any(circuit["voltage_drop_status"] != "PASS" for circuit in circuits)
        ),
        "source_status": "derived_preliminary" if not explicit else "calculated",
        "warnings": warnings,
    }
