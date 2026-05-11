"""
Calculators Package — Multi-Discipline Engineering Calculators
==============================================================
Stateless calculation routines per วสท. and Thai engineering standards.

Disciplines:
  - Electrical: wire sizing, voltage drop, breaker sizing, demand factor, conduit
  - Architecture: space planning, area takeoff
  - Civil/Structural: preliminary structural calculations
  - Sanitary/Plumbing: water supply, drainage, septic
  - Solar PV: system sizing, string design
  - BOQ: bill of quantities

Orchestrator:
  - calculate_house: parallel multi-discipline house calculation
"""

from __future__ import annotations

from app.services.calculators.architecture import (
    circulation_area,
    floor_finish_quantity,
    gross_floor_area,
    net_usable_area,
    perimeter,
    room_area,
    wall_area,
)
from app.services.calculators.boq import (
    concrete_volume,
    line_total,
    paint_quantity,
    pipe_boq,
    qty_from_area,
    qty_from_length,
    rebar_weight,
    wire_boq,
)
from app.services.calculators.breaker_sizer import select_breaker
from app.services.calculators.civil import (
    beam_deflection,
    beam_moment,
    column_load,
    dead_load_area,
    footing_area,
    live_load,
    load_combination,
    solar_roof_load,
    wall_line_load,
    water_tank_load,
)
from app.services.calculators.conduit_sizer import select_conduit
from app.services.calculators.demand_factor import calculate_demand_factor
from app.services.calculators.orchestrator import (
    HouseCalculationResult,
    calculate_house,
)
from app.services.calculators.hvac import (
    ac_circuit_load,
    ac_power_consumption,
    ac_unit_size,
    btu_per_room,
    refrigerant_pipe_length,
)
from app.services.calculators.rcd_checker import (
    check_rcd_compliance,
    check_rcd_requirement,
    select_rcbo,
)
from app.services.calculators.earthing import (
    check_earthing_system,
    earth_rod_count,
    earth_rod_resistance,
    earthing_conductor_size,
)
from app.services.calculators.sanitary import (
    daily_water_demand,
    dfu_total,
    drainage_slope,
    grease_trap_size,
    hazen_williamns_head_loss,
    manning_flow,
    pipe_velocity,
    pump_power,
    pump_total_head,
    rainwater_flow,
    septic_tank_size,
    water_tank_size,
    wsfu_total,
)
from app.services.calculators.solar import (
    daily_energy_kwh,
    dc_voltage_drop,
    inverter_sizing,
    mppt_check,
    panel_count,
    pv_size_kw,
    roof_area_required,
    solar_structural_load,
    string_voc,
)
from app.services.calculators.voltage_drop import calculate_voltage_drop
from app.services.calculators.wire_sizer import calculate_load_current, select_wire_size

__all__ = [
    # Electrical
    "calculate_load_current",
    "select_wire_size",
    "calculate_voltage_drop",
    "select_breaker",
    "calculate_demand_factor",
    "select_conduit",
    # HVAC
    "btu_per_room",
    "ac_unit_size",
    "ac_power_consumption",
    "refrigerant_pipe_length",
    "ac_circuit_load",
    # RCD
    "check_rcd_requirement",
    "select_rcbo",
    "check_rcd_compliance",
    # Earthing
    "earth_rod_resistance",
    "earth_rod_count",
    "earthing_conductor_size",
    "check_earthing_system",
    # Architecture
    "room_area",
    "gross_floor_area",
    "net_usable_area",
    "circulation_area",
    "wall_area",
    "floor_finish_quantity",
    "perimeter",
    # Civil
    "dead_load_area",
    "wall_line_load",
    "live_load",
    "water_tank_load",
    "solar_roof_load",
    "beam_moment",
    "beam_deflection",
    "column_load",
    "footing_area",
    "load_combination",
    # Sanitary
    "daily_water_demand",
    "water_tank_size",
    "wsfu_total",
    "pipe_velocity",
    "hazen_williamns_head_loss",
    "pump_total_head",
    "pump_power",
    "dfu_total",
    "drainage_slope",
    "septic_tank_size",
    "grease_trap_size",
    "rainwater_flow",
    "manning_flow",
    # Solar
    "daily_energy_kwh",
    "pv_size_kw",
    "panel_count",
    "roof_area_required",
    "inverter_sizing",
    "string_voc",
    "mppt_check",
    "dc_voltage_drop",
    "solar_structural_load",
    # BOQ
    "qty_from_length",
    "qty_from_area",
    "pipe_boq",
    "wire_boq",
    "concrete_volume",
    "rebar_weight",
    "paint_quantity",
    "line_total",
    # Orchestrator
    "calculate_house",
    "HouseCalculationResult",
]
