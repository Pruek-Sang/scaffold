"""
House Calculator Orchestrator — Parallel Multi-Discipline Calculation
=====================================================================
Runs all discipline calculators for a complete house design using a
2-pass approach:

Pass 1 (parallel): Architecture, Sanitary, Solar — no external dependencies.
Pass 2 (dependent): Uses Pass 1 results —
  - Civil: reads Solar panel_count → solar_roof_load; reads HVAC outdoor unit weight
  - Electrical: reads Sanitary pump power + HVAC AC power → adds to circuits
  - HVAC: room-level BTU calculation
  - Earthing: earth system design
  - RCD: compliance checking
  - BOQ: reads all results for quantity calculations

Input: HouseSpec (dict with all project parameters)
Output: HouseCalculationResult (aggregated results from all disciplines)

อ้างอิง: วสท. 1008-38, วสท. 2001-56, DEDE คู่มือออกแบบ
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

logger = logging.getLogger("scaffold.calculators.orchestrator")


class HouseCalculationResult:
    """Aggregated result from all discipline calculations."""

    def __init__(self) -> None:
        self.architecture: dict[str, Any] = {}
        self.electrical: dict[str, Any] = {}
        self.civil: dict[str, Any] = {}
        self.sanitary: dict[str, Any] = {}
        self.solar: dict[str, Any] = {}
        self.boq: dict[str, Any] = {}
        self.hvac: dict[str, Any] = {}
        self.earthing: dict[str, Any] = {}
        self.rcd_compliance: dict[str, Any] = {}
        self.warnings: list[str] = []
        self.errors: list[dict[str, str]] = []
        self.duration_ms: int = 0
        self.discipline_count: int = 0
        self.discipline_results: dict[str, str] = {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "architecture": self.architecture,
            "electrical": self.electrical,
            "civil": self.civil,
            "sanitary": self.sanitary,
            "solar": self.solar,
            "boq": self.boq,
            "hvac": self.hvac,
            "earthing": self.earthing,
            "rcd_compliance": self.rcd_compliance,
            "warnings": self.warnings,
            "errors": self.errors,
            "duration_ms": self.duration_ms,
            "discipline_count": self.discipline_count,
            "discipline_results": self.discipline_results,
        }


async def calculate_house(spec: dict[str, Any]) -> HouseCalculationResult:
    """
    Run all discipline calculators using a 2-pass approach.

    Pass 1: Independent disciplines (architecture, sanitary, solar)
    Pass 2: Dependent disciplines (civil, electrical, hvac, earthing, rcd, boq)

    Errors in one discipline do NOT affect others — captured and reported.
    """
    result = HouseCalculationResult()
    start = time.monotonic()

    async def _run_discipline(
        name: str, func: Any, *args: Any, **kwargs: Any
    ) -> None:
        """Run a single discipline, capture errors."""
        try:
            output = func(*args, **kwargs)
            if asyncio.iscoroutine(output):
                output = await output
            setattr(result, name, output)
            result.discipline_results[name] = "ok"
            result.discipline_count += 1
        except Exception as exc:
            logger.error("Discipline %s failed: %s", name, exc)
            result.errors.append({"discipline": name, "error": str(exc)})
            result.discipline_results[name] = "error"

    # ── Pass 1: Independent disciplines (parallel) ───────────────────────
    await asyncio.gather(
        _run_discipline("architecture", _calc_architecture, spec),
        _run_discipline("sanitary", _calc_sanitary, spec),
        _run_discipline("solar", _calc_solar, spec),
        _run_discipline("hvac", _calc_hvac, spec),
        _run_discipline("earthing", _calc_earthing, spec),
        _run_discipline("rcd_compliance", _calc_rcd, spec),
    )

    # ── Pass 2: Dependent disciplines (uses Pass 1 results) ─────────────
    await asyncio.gather(
        _run_discipline("electrical", _calc_electrical, spec, result),
        _run_discipline("civil", _calc_civil, spec, result),
        _run_discipline("boq", _calc_boq, spec),
    )

    result.duration_ms = int((time.monotonic() - start) * 1000)

    # Collect warnings from all disciplines
    for discipline_name in [
        "architecture", "electrical", "civil", "sanitary", "solar",
        "boq", "hvac", "earthing", "rcd_compliance",
    ]:
        data = getattr(result, discipline_name, {})
        if isinstance(data, dict):
            for w in data.get("warnings", []):
                result.warnings.append(f"[{discipline_name}] {w}")

    return result


# ── Architecture Discipline ────────────────────────────────────────────────


def _calc_architecture(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate all architecture quantities."""
    from app.services.calculators.architecture import (
        circulation_area,
        net_usable_area,
        room_area,
    )

    rooms = spec.get("rooms", [])
    total_nua = 0.0
    room_results: list[dict[str, Any]] = []

    for room in rooms:
        w = room.get("width", 0.0)
        l = room.get("length", 0.0)
        area = room_area(w, l)
        total_nua += area
        room_results.append({
            "name": room.get("name", "unknown"),
            "width_m": w,
            "length_m": l,
            "area_m2": round(area, 2),
            "type": room.get("type", "unknown"),
        })

    floors = spec.get("floors", 1)
    gfa = total_nua * floors  # simplified GFA = NUA × floor count
    circ = circulation_area(total_nua)

    return {
        "rooms": room_results,
        "total_nua_m2": round(total_nua, 2),
        "gfa_m2": round(gfa, 2),
        "circulation_m2": round(circ, 2),
        "usable_m2": round(total_nua - circ, 2),
        "floor_count": floors,
        "warnings": [],
    }


# ── Electrical Discipline ──────────────────────────────────────────────────


def _calc_electrical(
    spec: dict[str, Any],
    pass1_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Calculate all electrical results.

    Pass 2 discipline: reads HVAC loads and sanitary pump power from
    Pass 1 results and adds AC circuits and pump circuits.
    """
    from app.services.calculators.breaker_sizer import select_breaker
    from app.services.calculators.demand_factor import calculate_demand_factor
    from app.services.calculators.wire_sizer import (
        calculate_load_current,
        select_wire_size,
    )

    elec = spec.get("electrical", {})
    voltage = elec.get("voltage", 220.0)
    phases = elec.get("phases", 1)
    pf = elec.get("pf", 0.85)
    loads = elec.get("loads", [])

    circuits: list[dict[str, Any]] = []
    total_connected = 0.0

    for load in loads:
        power = load.get("power_w", 0.0)
        name = load.get("name", "unknown")

        i = calculate_load_current(power, voltage, pf, phases)
        wire_size, ampacity = select_wire_size(i)
        mcb, util = select_breaker(i)

        circuits.append({
            "name": name,
            "type": load.get("type", "general"),
            "power_w": power,
            "current_a": round(i, 2),
            "wire_mm2": wire_size,
            "ampacity_a": ampacity,
            "mcb_a": mcb,
            "utilization_pct": round(util, 1),
        })
        total_connected += power

    # ── Add HVAC AC circuits from Pass 1 ────────────────────────────────
    hvac_result = pass1_result.hvac
    ac_rooms = hvac_result.get("ac_rooms", [])
    for ac in ac_rooms:
        name = ac.get("room_name", "AC")
        circuit_load = ac.get("circuit_load", {})
        power = circuit_load.get("power_w", 0.0)
        i = circuit_load.get("current_a", 0.0)
        wire_size, ampacity = select_wire_size(i)
        mcb, util = select_breaker(i)
        circuits.append({
            "name": f"AC {name}",
            "type": "air_conditioner",
            "power_w": round(power, 0),
            "current_a": round(i, 2),
            "wire_mm2": wire_size,
            "ampacity_a": ampacity,
            "mcb_a": mcb,
            "utilization_pct": round(util, 1),
        })
        total_connected += power

    # ── Add water pump circuit from Pass 1 sanitary ─────────────────────
    sanitary_result = pass1_result.sanitary
    pump_w = sanitary_result.get("pump_power_w", 0.0)
    if pump_w > 0:
        i = calculate_load_current(pump_w, voltage, pf, phases)
        wire_size, ampacity = select_wire_size(i)
        mcb, util = select_breaker(i)
        circuits.append({
            "name": "Water Pump",
            "type": "pump",
            "power_w": round(pump_w, 0),
            "current_a": round(i, 2),
            "wire_mm2": wire_size,
            "ampacity_a": ampacity,
            "mcb_a": mcb,
            "utilization_pct": round(util, 1),
        })
        total_connected += pump_w

    # Demand factor calculation
    load_groups: list[dict[str, Any]] = []
    for load in loads:
        load_groups.append({
            "name": load.get("name", "unknown"),
            "power_w": load.get("power_w", 0.0),
            "load_type": load.get("type", "general"),
            "quantity": load.get("quantity", 1),
        })

    # Add pump to demand factor groups (if pump exists)
    if pump_w > 0:
        load_groups.append({
            "name": "Water Pump",
            "power_w": pump_w,
            "load_type": "pump",
            "quantity": 1,
        })

    # Add AC loads to demand factor
    for ac in ac_rooms:
        circuit_load = ac.get("circuit_load", {})
        load_groups.append({
            "name": f"AC {ac.get('room_name', 'AC')}",
            "power_w": circuit_load.get("power_w", 0.0),
            "load_type": "air_conditioner",
            "quantity": 1,
        })

    demand_result = {}
    if load_groups:
        demand_result = calculate_demand_factor(load_groups)
    else:
        demand_result = {"total_demand_w": 0, "overall_factor": 0}

    # EV charger — only if has_ev is True
    ev = spec.get("ev")
    if ev and spec.get("has_ev", False):
        ev_power = ev.get("charger_power_kw", 7.0) * 1000
        ev_i = calculate_load_current(ev_power, voltage, pf, phases)
        ev_wire, ev_amp = select_wire_size(ev_i)
        ev_mcb, ev_util = select_breaker(ev_i)
        circuits.append({
            "name": "EV Charger",
            "type": "ev_charger",
            "power_w": ev_power,
            "current_a": round(ev_i, 2),
            "wire_mm2": ev_wire,
            "ampacity_a": ev_amp,
            "mcb_a": ev_mcb,
            "utilization_pct": round(ev_util, 1),
        })
        total_connected += ev_power

    # Main breaker
    total_demand = (
        demand_result.get("total_demand_w", 0)
        if isinstance(demand_result, dict)
        else demand_result
    )
    if ev and spec.get("has_ev", False):
        total_demand += ev.get("charger_power_kw", 7.0) * 1000
    main_i = calculate_load_current(total_demand, voltage, pf, phases)
    main_mcb, main_util = select_breaker(main_i)

    # Spare capacity
    main_capacity_va = main_mcb * voltage
    spare_pct = (
        ((main_capacity_va - total_demand) / main_capacity_va) * 100.0
        if main_capacity_va > 0
        else 0.0
    )

    warnings: list[str] = []
    if spare_pct < 20:
        warnings.append(
            f"Spare capacity only {spare_pct:.1f}% — "
            "consider upgrading main breaker"
        )

    return {
        "circuits": circuits,
        "total_connected_w": round(total_connected, 0),
        "total_demand_w": round(total_demand, 0),
        "demand_factor": (
            demand_result.get("overall_factor", 0)
            if isinstance(demand_result, dict)
            else 0
        ),
        "main_breaker_a": main_mcb,
        "main_current_a": round(main_i, 2),
        "spare_capacity_pct": round(spare_pct, 1),
        "warnings": warnings,
    }


# ── Civil Discipline ───────────────────────────────────────────────────────


def _calc_civil(
    spec: dict[str, Any],
    pass1_result: HouseCalculationResult,
) -> dict[str, Any]:
    """Calculate civil/structural results.

    Pass 2 discipline: reads solar panel_count from Pass 1 solar result.
    Also reads HVAC outdoor unit weight for roof load consideration.
    """
    from app.services.calculators.civil import (
        dead_load_area,
        footing_area,
        load_combination,
        water_tank_load,
        solar_roof_load,
        live_load,
    )

    civil_spec = spec.get("civil", {})
    rooms = spec.get("rooms", [])

    warnings: list[str] = []

    # Dead loads per floor
    slab_t = civil_spec.get("slab_thickness_m", 0.15)
    slab_dead = dead_load_area(slab_t)

    # Live loads per room
    room_loads: list[dict[str, Any]] = []
    total_live = 0.0
    total_floor_area = 0.0
    for room in rooms:
        area = room.get("width", 0.0) * room.get("length", 0.0)
        total_floor_area += area
        rtype = room.get("type", "living_room")
        ll = live_load(area, rtype)
        room_loads.append({"name": room.get("name"), "live_load_kn": round(ll, 2)})
        total_live += ll

    # Load combination per floor
    floor_dead = slab_dead * total_floor_area
    combo = load_combination(floor_dead, total_live)

    # Footing
    soil_q = civil_spec.get("soil_bearing_kpa", 80.0)
    floors = spec.get("floors", 1)
    total_p = combo * floors
    footing = footing_area(total_p, soil_q)

    # Water tank load
    tank: dict[str, Any] = {}
    if spec.get("has_water_tank", True):
        tank = water_tank_load(1000.0)
        if tank.get("warning"):
            warnings.append(tank["warning"])

    # Solar structural load — read from Pass 1 solar result
    solar_load: dict[str, Any] = {}
    solar_result = pass1_result.solar
    if solar_result.get("skipped") is not True:
        panel_count_val = solar_result.get("panel_count", 8)
        solar_info = spec.get("solar", {})
        roof_area = solar_info.get("roof_area_m2", 30.0)
        solar_load = solar_roof_load(panel_count_val, roof_area_m2=roof_area)

    # HVAC outdoor unit roof load — read from Pass 1 hvac
    hvac_result = pass1_result.hvac
    hvac_roof_load_kn = hvac_result.get("outdoor_unit_weight_kg", 0.0) * 9.81 / 1000.0
    if hvac_roof_load_kn > 0:
        warnings.append(
            f"HVAC outdoor unit roof load ~{hvac_roof_load_kn:.2f} kN — "
            "verify roof structural capacity"
        )

    return {
        "slab_dead_load_kn_m2": round(slab_dead, 2),
        "room_live_loads": room_loads,
        "total_live_load_kn": round(total_live, 2),
        "total_dead_load_kn": round(floor_dead, 2),
        "floor_load_combination_kn": round(combo, 2),
        "footing": footing,
        "water_tank_load": tank,
        "solar_roof_load": solar_load,
        "hvac_roof_load_kn": round(hvac_roof_load_kn, 3),
        "warnings": warnings,
    }


# ── Sanitary Discipline ────────────────────────────────────────────────────


def _calc_sanitary(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate sanitary/plumbing results."""
    from app.services.calculators.sanitary import (
        daily_water_demand,
        dfu_total,
        septic_tank_size,
        water_tank_size,
        wsfu_total,
    )
    from app.services.calculators.sanitary import pump_power as _pump_power

    occupants = spec.get("occupants", 4)
    rooms = spec.get("rooms", [])

    # Water demand
    q_day = daily_water_demand(occupants)

    # Tank sizing
    tank = water_tank_size(q_day)

    # WSFU — count fixtures from rooms
    fixtures: list[dict[str, Any]] = []
    for room in rooms:
        rtype = room.get("type", "")
        if rtype == "bathroom":
            fixtures.append({"fixture": "water_closet", "quantity": 1})
            fixtures.append({"fixture": "lavatory", "quantity": 1})
            fixtures.append({"fixture": "shower", "quantity": 1})
        elif rtype == "kitchen":
            fixtures.append({"fixture": "kitchen_sink", "quantity": 1})

    wsfu_result: dict[str, Any] = {}
    dfu_result: float = 0.0
    if fixtures:
        wsfu_result = wsfu_total(fixtures)
        dfu_result = dfu_total(fixtures)

    # Septic tank
    septic = septic_tank_size(q_day)

    # Pump power estimate for water supply
    # Assume typical pump: 0.5 m³/h at 20m head
    pump_flow_m3_s = 0.5 / 3600.0  # 0.5 m³/h → m³/s
    pump_head_m = 20.0
    pump_power_w = _pump_power(pump_flow_m3_s, pump_head_m)

    return {
        "daily_demand_l": round(q_day, 0),
        "tank": tank,
        "wsfu": wsfu_result,
        "dfu_total": round(dfu_result, 1),
        "septic": septic,
        "fixture_count": len(fixtures),
        "pump_power_w": round(pump_power_w, 1),
        "warnings": [],
    }


# ── Solar Discipline ───────────────────────────────────────────────────────


def _calc_solar(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate solar PV results."""
    from app.services.calculators.solar import (
        inverter_sizing,
        mppt_check,
        panel_count,
        pv_size_kw,
        roof_area_required,
        string_voc,
    )

    if not spec.get("has_solar"):
        return {"skipped": True, "warnings": []}

    solar_spec = spec.get("solar", {})
    warnings: list[str] = []

    # Target energy
    target_kwh_month = solar_spec.get("target_kwh_month", 1000)
    daily_kwh = target_kwh_month / 30.0

    # PV sizing
    pv = pv_size_kw(daily_kwh)

    # Panel count
    panels = panel_count(pv, solar_spec.get("panel_watt", 400))

    # Roof area
    roof_req = roof_area_required(panels)

    # Check against available roof
    available_roof = solar_spec.get("roof_area_m2", 30.0)
    if roof_req["required_m2"] > available_roof:
        warnings.append(
            f"Roof area required {roof_req['required_m2']:.1f}m² "
            f"exceeds available {available_roof:.1f}m²"
        )

    # Inverter
    inv = inverter_sizing(pv)

    # String Voc (default 1 string, all panels in series if <= 15)
    panels_series = min(panels, 15)
    voc = string_voc(panels_series)

    # MPPT check
    mppt = mppt_check(panels_series)

    return {
        "pv_kw": round(pv, 2),
        "panel_count": panels,
        "roof_area": roof_req,
        "inverter": inv,
        "string_voc": voc,
        "mppt": mppt,
        "daily_kwh": round(daily_kwh, 2),
        "warnings": warnings,
    }


# ── HVAC Discipline ────────────────────────────────────────────────────────


def _calc_hvac(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate HVAC/AC results for all rooms.

    Pass 1 discipline: runs independently.

    อ้างอิง: ASHRAE fundamentals, วสท. 2001-56 §4.6, EGAT label 5
    """
    from app.services.calculators.hvac import (
        ac_circuit_load,
        ac_power_consumption,
        ac_unit_size,
        btu_per_room,
    )

    rooms = spec.get("rooms", [])
    orientation = spec.get("orientation", "")
    hvac_spec = spec.get("hvac", {})

    ac_rooms: list[dict[str, Any]] = []
    total_btu = 0
    warnings: list[str] = []

    for room in rooms:
        room_type = room.get("type", "living_room")
        # Skip bathrooms for AC
        if room_type == "bathroom":
            continue

        w = room.get("width", 0.0)
        l = room.get("length", 0.0)
        area = w * l
        if area <= 0:
            continue

        occupants = hvac_spec.get("occupants_per_room", 2)

        # Calculate BTU
        btu_result = btu_per_room(
            room_area_m2=area,
            occupants=occupants,
            room_type=room_type,
            orientation=orientation,
        )

        # AC unit size
        ac_size = ac_unit_size(btu_result["btu_required"])

        # Power consumption — use standard AC size, not raw BTU
        power = ac_power_consumption(ac_size["recommended_btu"])

        # Circuit load — use standard AC size, not raw BTU
        circuit = ac_circuit_load(ac_size["recommended_btu"])

        ac_rooms.append({
            "room_name": room.get("name", "unknown"),
            "room_type": room_type,
            "area_m2": round(area, 2),
            "btu": btu_result,
            "ac_size": ac_size,
            "power": power,
            "circuit_load": circuit,
        })
        total_btu += btu_result["btu_required"]

    # Outdoor unit weight estimate (rough: 1kg per 1000 BTU)
    outdoor_unit_weight_kg = total_btu / 1000.0 * 1.5  # 1.5 kg per 1000 BTU typical

    return {
        "ac_rooms": ac_rooms,
        "total_btu": total_btu,
        "outdoor_unit_weight_kg": round(outdoor_unit_weight_kg, 1),
        "warnings": warnings,
    }


# ── Earthing Discipline ────────────────────────────────────────────────────


def _calc_earthing(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate earthing/grounding results.

    Pass 1 discipline: runs independently.

    อ้างอิง: IEEE 80, วสท. 2001-56 §7
    """
    from app.services.calculators.earthing import (
        check_earthing_system,
        earth_rod_count,
        earth_rod_resistance,
        earthing_conductor_size,
    )
    from app.services.calculators.constants import EARTH_MAX_RESISTANCE_OHM

    earthing_spec = spec.get("earthing", {})
    warnings: list[str] = []

    # Default parameters
    rod_length = earthing_spec.get("rod_length_m", 3.0)
    rod_diameter = earthing_spec.get("rod_diameter_m", 0.016)
    soil_resistivity = earthing_spec.get("soil_resistivity_ohm_m", 100.0)
    system_type = earthing_spec.get("system_type", "TT")
    has_rcd = earthing_spec.get("has_rcd", True)
    spacing = earthing_spec.get("spacing_m", 3.0)
    fault_current = earthing_spec.get("fault_current_a", 1000.0)
    disconnect_time = earthing_spec.get("disconnect_time_s", 1.0)

    # Single rod resistance
    rod_res = earth_rod_resistance(rod_length, rod_diameter, soil_resistivity)

    # Rod count to meet target
    rod_count_result = earth_rod_count(
        target_resistance_ohm=EARTH_MAX_RESISTANCE_OHM,
        single_rod_resistance=rod_res["resistance_ohm"],
        spacing_m=spacing,
        rod_length_m=rod_length,
    )

    # Earthing conductor sizing
    conductor = earthing_conductor_size(fault_current, disconnect_time)

    # System check
    system_check = check_earthing_system(system_type, rod_res["resistance_ohm"], has_rcd)

    if not system_check.get("acceptable", False):
        warnings.append(system_check.get("reason", "Earthing system not acceptable"))

    return {
        "single_rod_resistance": rod_res,
        "rod_count": rod_count_result,
        "conductor": conductor,
        "system_check": system_check,
        "warnings": warnings,
    }


# ── RCD Compliance Discipline ──────────────────────────────────────────────


def _calc_rcd(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate RCD compliance results.

    Pass 1 discipline: runs independently.

    อ้างอิง: วสท. 2001-56 §4.5, มอก. 11
    """
    from app.services.calculators.rcd_checker import (
        check_rcd_compliance,
        check_rcd_requirement,
        select_rcbo,
    )

    warnings: list[str] = []

    # Build circuit list from rooms
    rooms = spec.get("rooms", [])
    circuits: list[dict[str, Any]] = []

    for room in rooms:
        room_type = room.get("type", "living_room")
        room_name = room.get("name", "unknown")

        # General power circuit
        circuits.append({
            "name": f"{room_name} Power",
            "room_type": room_type,
            "circuit_type": "general",
            "has_rcd": spec.get("rcd_installed", False),
        })

        # Lighting circuit
        circuits.append({
            "name": f"{room_name} Lighting",
            "room_type": room_type,
            "circuit_type": "lighting",
            "has_rcd": spec.get("rcd_installed", False),
        })

    # Run compliance check
    compliance = check_rcd_compliance(circuits)

    if not compliance["compliant"]:
        for v in compliance.get("violations", []):
            warnings.append(f"RCD violation: {v.get('reason', '')}")

    return {
        "compliance": compliance,
        "circuits_checked": len(circuits),
        "warnings": warnings,
    }


# ── BOQ Discipline ─────────────────────────────────────────────────────────


def _calc_boq(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate BOQ (Bill of Quantities)."""
    from app.services.calculators.boq import (
        concrete_volume,
        qty_from_area,
    )

    rooms = spec.get("rooms", [])
    floors = spec.get("floors", 1)

    items: list[dict[str, Any]] = []

    # Floor finish
    for room in rooms:
        area = room.get("width", 0.0) * room.get("length", 0.0)
        qty = qty_from_area(area)
        items.append({
            "item": f"พื้น {room.get('name', 'room')}",
            "quantity": round(qty, 2),
            "unit": "m²",
        })

    # Concrete slab
    total_area = sum(
        room.get("width", 0.0) * room.get("length", 0.0) for room in rooms
    )
    civil_spec = spec.get("civil", {})
    slab_t = civil_spec.get("slab_thickness_m", 0.15)
    concrete = concrete_volume(1.0, slab_t, total_area) * floors
    items.append({
        "item": "คอนกรีตพื้น",
        "quantity": round(concrete, 2),
        "unit": "m³",
    })

    return {
        "items": items,
        "item_count": len(items),
        "warnings": [],
    }
