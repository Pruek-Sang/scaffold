"""
House Calculator Orchestrator — Parallel Multi-Discipline Calculation
=====================================================================
Runs all discipline calculators concurrently for a complete house design.
Uses asyncio.gather for parallel execution.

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
            "warnings": self.warnings,
            "errors": self.errors,
            "duration_ms": self.duration_ms,
            "discipline_count": self.discipline_count,
            "discipline_results": self.discipline_results,
        }


async def calculate_house(spec: dict[str, Any]) -> HouseCalculationResult:
    """
    Run all discipline calculators in parallel for a complete house.

    Each discipline runs as a coroutine. Errors in one discipline do NOT
    affect others — errors are captured and reported.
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

    # Run ALL disciplines in parallel
    await asyncio.gather(
        _run_discipline("architecture", _calc_architecture, spec),
        _run_discipline("electrical", _calc_electrical, spec),
        _run_discipline("civil", _calc_civil, spec),
        _run_discipline("sanitary", _calc_sanitary, spec),
        _run_discipline("solar", _calc_solar, spec),
        _run_discipline("boq", _calc_boq, spec),
    )

    result.duration_ms = int((time.monotonic() - start) * 1000)

    # Collect warnings from all disciplines
    for discipline_name in [
        "architecture", "electrical", "civil", "sanitary", "solar", "boq",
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


def _calc_electrical(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate all electrical results."""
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

    # Demand factor calculation
    load_groups: list[dict[str, Any]] = []
    for load in loads:
        load_groups.append({
            "name": load.get("name", "unknown"),
            "power_w": load.get("power_w", 0.0),
            "load_type": load.get("type", "general"),
            "quantity": load.get("quantity", 1),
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
    total_demand = demand_result.get("total_demand_w", 0) if isinstance(demand_result, dict) else demand_result
    if ev:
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
        "demand_factor": demand_result.get("overall_factor", 0) if isinstance(demand_result, dict) else 0,
        "main_breaker_a": main_mcb,
        "main_current_a": round(main_i, 2),
        "spare_capacity_pct": round(spare_pct, 1),
        "warnings": warnings,
    }


# ── Civil Discipline ───────────────────────────────────────────────────────


def _calc_civil(spec: dict[str, Any]) -> dict[str, Any]:
    """Calculate civil/structural results."""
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

    # Solar structural load
    solar_load: dict[str, Any] = {}
    if spec.get("has_solar"):
        solar_info = spec.get("solar", {})
        panel_count_val = solar_info.get("panel_count", 8)
        roof_area = solar_info.get("roof_area_m2", 30.0)
        solar_load = solar_roof_load(panel_count_val, roof_area_m2=roof_area)

    return {
        "slab_dead_load_kn_m2": round(slab_dead, 2),
        "room_live_loads": room_loads,
        "total_live_load_kn": round(total_live, 2),
        "total_dead_load_kn": round(floor_dead, 2),
        "floor_load_combination_kn": round(combo, 2),
        "footing": footing,
        "water_tank_load": tank,
        "solar_roof_load": solar_load,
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

    return {
        "daily_demand_l": round(q_day, 0),
        "tank": tank,
        "wsfu": wsfu_result,
        "dfu_total": round(dfu_result, 1),
        "septic": septic,
        "fixture_count": len(fixtures),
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
