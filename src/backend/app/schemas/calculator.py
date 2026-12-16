"""
Pydantic schemas for calculator API endpoints.
All endpoints follow the same pattern: stateless calculation with
request validation and structured response.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ── Wire Size Calculator ──────────────────────────────────────────────


class WireSizeRequest(BaseModel):
    """Request payload for /api/v1/calculators/wire-size."""

    power_w: float = Field(..., ge=0, description="Load power in watts")
    voltage: float = Field(default=220.0, gt=0, description="System voltage in volts")
    pf: float = Field(default=0.85, gt=0, le=1.0, description="Power factor")
    phases: int = Field(default=1, ge=1, le=3, description="Number of phases (1 or 3)")


class WireSizeResponse(BaseModel):
    """Response payload for wire size calculation."""

    load_current_a: float = Field(..., description="Calculated load current in amperes")
    wire_size_mm2: float = Field(..., description="Selected wire cross-section in mm²")
    ampacity_a: float = Field(..., description="Maximum ampacity of selected wire in amperes")
    utilization_pct: float = Field(..., description="Load current as percentage of ampacity")


# ── Voltage Drop Calculator ───────────────────────────────────────────


class VoltageDropRequest(BaseModel):
    """Request payload for /api/v1/calculators/voltage-drop."""

    load_current_a: float = Field(..., ge=0, description="Load current in amperes")
    length_m: float = Field(..., ge=0, description="One-way circuit length in meters")
    wire_size_mm2: float = Field(..., gt=0, description="Wire cross-section in mm²")
    phases: int = Field(default=1, ge=1, le=3, description="Number of phases (1 or 3)")
    system_voltage: float = Field(default=220.0, gt=0, description="Nominal system voltage in volts")
    power_factor: float = Field(default=1.0, gt=0, le=1, description="Load power factor")
    reactance_ohm_per_km: float = Field(
        default=0.08, ge=0, description="Conductor reactance in ohm/km"
    )
    conductor_temperature_c: float = Field(
        default=20.0,
        ge=-50,
        le=250,
        description="Operating conductor temperature in Celsius",
    )


class VoltageDropResponse(BaseModel):
    """Response payload for voltage drop calculation."""

    vdrop_v: float = Field(..., description="Absolute voltage drop in volts")
    vdrop_pct: float = Field(..., description="Voltage drop as percentage")
    within_limit: bool = Field(..., description="True if within วสท. 3% limit")
    limit_pct: float = Field(..., description="Applicable voltage drop limit percentage")


# ── Breaker Sizing Calculator ─────────────────────────────────────────


class BreakerSizeRequest(BaseModel):
    """Request payload for /api/v1/calculators/breaker-size."""

    load_current_a: float = Field(..., ge=0, description="Load current in amperes")


class BreakerSizeResponse(BaseModel):
    """Response payload for breaker size calculation."""

    mcb_rating_a: float = Field(..., description="Selected MCB rating in amperes")
    utilization_pct: float = Field(..., description="Load current as percentage of MCB rating")


# ── Conduit Sizing Calculator ─────────────────────────────────────────


class ConduitSizeRequest(BaseModel):
    """Request payload for /api/v1/calculators/conduit-size."""

    wire_sizes_mm2: list[float] = Field(
        ..., min_length=1, description="List of wire cross-sections in mm²"
    )


class ConduitSizeResponse(BaseModel):
    """Response payload for conduit size calculation."""

    conduit_size_mm: float = Field(..., description="Selected nominal conduit diameter in mm")
    fill_pct: float = Field(..., description="Actual fill percentage")
    within_limit: bool = Field(..., description="True if fill <= 40% limit")


# ── Demand Factor Calculator ──────────────────────────────────────────


class LoadGroupInput(BaseModel):
    """A single load group for demand factor calculation."""

    name: str = Field(..., min_length=1, max_length=200, description="Display name for the load group")
    power_w: float = Field(..., ge=0, description="Power per unit in watts")
    load_type: str = Field(
        ..., min_length=1, max_length=50,
        description="Load type key (lighting, power_outlets, air_conditioner, etc.)",
    )
    quantity: int = Field(default=1, ge=1, description="Number of identical units")


class LoadGroupResult(BaseModel):
    """Per-group result for demand factor calculation."""

    name: str
    connected_w: float
    demand_factor: float
    demand_w: float


class DemandFactorRequest(BaseModel):
    """Request payload for /api/v1/calculators/demand-factor."""

    load_groups: list[LoadGroupInput] = Field(
        ..., min_length=1, description="List of load groups for demand calculation"
    )


class DemandFactorResponse(BaseModel):
    """Response payload for demand factor calculation."""

    total_connected_w: float = Field(..., description="Sum of all connected loads in watts")
    total_demand_w: float = Field(..., description="Sum of demand loads in watts")
    overall_factor: float = Field(..., description="Total demand / total connected ratio")
    groups: list[LoadGroupResult] = Field(..., description="Per-group breakdown")


# ── Error Response ────────────────────────────────────────────────────


class CalculatorErrorResponse(BaseModel):
    """Standard error response for calculator endpoints."""

    detail: str = Field(..., description="Error description")


# ── Calculation Result Wrapper (for CalcResult persistence) ───────────


class CalculationResultWrapper(BaseModel):
    """Wrapper for persisting calculation results to bim.calc_results.

    Matches the structure expected by CalcResult model.
    """

    discipline: str = Field(default="electrical", description="Engineering discipline")
    calculator_name: str = Field(..., description="Name of the calculator used")
    input_data: dict[str, Any] = Field(..., description="Input parameters")
    output_data: dict[str, Any] = Field(..., description="Calculation results")
    warnings: list[str] = Field(default_factory=list, description="Warning messages")


# ── House Calculator (Orchestrator) ───────────────────────────────────


class RoomSpec(BaseModel):
    """Room specification for house calculation."""

    name: str = Field(..., min_length=1, max_length=100, description="Room name")
    width: float = Field(..., ge=0, description="Room width in meters")
    length: float = Field(..., ge=0, description="Room length in meters")
    type: str = Field(default="living_room", max_length=50, description="Room type identifier")


class ElectricalLoadSpec(BaseModel):
    """Electrical load specification."""

    id: str | None = None
    load_id: str | None = None
    circuit_id: str | None = None
    name: str = Field(..., min_length=1, max_length=200, description="Load name")
    power_w: float = Field(..., ge=0, description="Load power in watts")
    type: str = Field(default="general", max_length=50, description="Load type")
    quantity: int = Field(default=1, ge=1, description="Number of identical units")


class ElectricalSpec(BaseModel):
    """Electrical system specification."""

    voltage: float = Field(default=220.0, gt=0, description="System voltage")
    phases: int = Field(default=1, ge=1, le=3, description="Number of phases")
    pf: float = Field(default=0.85, gt=0, le=1.0, description="Power factor")
    loads: list[ElectricalLoadSpec] = Field(default_factory=list, description="Electrical loads")


class SolarSpec(BaseModel):
    """Solar PV system specification."""

    intent: str = Field(default="ready", pattern="^(none|ready|installed)$")
    system_type: str = Field(default="on_grid", pattern="^(on_grid|off_grid)$")
    target_load_ids: list[str] = Field(default_factory=list)
    ac_hours_per_day: float | dict[str, float] = Field(default=8.0)
    ev_kwh_per_day: float = Field(default=0.0, ge=0)
    peak_sun_hours: float = Field(default=5.0, gt=0)
    derate: float = Field(default=0.8, gt=0, le=1.0)
    panel_watt: float = Field(default=550, gt=0, description="Panel rated power in watts")
    roof_area_m2: float = Field(default=30.0, gt=0, description="Available roof area in m²")
    panel_count: int | None = Field(default=None, ge=0, description="Panel count (optional)")


class EVSpec(BaseModel):
    """EV charger specification."""

    charger_power_kw: float = Field(default=7.0, ge=0, description="Charger power in kW")


class CivilSpec(BaseModel):
    """Civil/Structural specification."""

    soil_bearing_kpa: float = Field(default=80.0, gt=0, description="Allowable soil bearing capacity in kPa")
    slab_thickness_m: float = Field(default=0.15, gt=0, description="Slab thickness in meters")
    foundation_mode: str = Field(
        default="auto",
        pattern="^(auto|isolated|combined|pile_cap)$",
        description="Foundation selector mode (auto switches to combined on clash or pile_cap when qa < 50 kPa)",
    )
    pile_capacity_kn: float | None = Field(
        default=None, gt=0, description="Optional safe pile working load in kN"
    )
    seismic_province: str | None = Field(
        default=None, max_length=100, description="Optional Thai province for DPT 1301/1302-61 seismic preset"
    )
    parking_slab_mode: str = Field(
        default="slab_on_ground",
        pattern="^(slab_on_ground|suspended)$",
        description="Ground-floor parking slab load path (slab_on_ground vs suspended)",
    )
    roof_purlin_section: str | None = Field(
        default=None, max_length=50, description="Optional cold-formed C/Z purlin profile"
    )


class HouseSpecRequest(BaseModel):
    """Complete house specification for the parallel orchestrator."""

    floors: int = Field(default=1, ge=1, le=10, description="Number of floors")
    rooms: list[RoomSpec] = Field(..., min_length=1, description="Room list")
    occupants: int = Field(default=4, ge=1, description="Number of occupants")
    orientation: str = Field(default="south", max_length=50, description="House orientation")
    has_solar: bool = Field(default=False, description="Whether to include solar PV calculation")
    solar_intent: str = Field(default="ready", pattern="^(none|ready|installed)$")
    solar_system_type: str = Field(default="on_grid", pattern="^(on_grid|off_grid)$")
    has_ev: bool = Field(default=False, description="Whether to include EV charger calculation")
    has_pool: bool = Field(default=False, description="Whether house has a pool")
    has_water_tank: bool = Field(default=True, description="Whether house has a water tank")
    land_area_sqw: float = Field(default=80.0, ge=0, description="Land area in square wah")
    electrical: ElectricalSpec = Field(default_factory=ElectricalSpec, description="Electrical system spec")
    solar: SolarSpec = Field(default_factory=SolarSpec, description="Solar PV spec")
    ev: EVSpec = Field(default_factory=EVSpec, description="EV charger spec")
    civil: CivilSpec = Field(default_factory=CivilSpec, description="Civil/Structural spec")


class HouseCalculationResponse(BaseModel):
    """Aggregated results from all discipline calculations."""

    architecture: dict[str, Any] = Field(default_factory=dict, description="Architecture results")
    electrical: dict[str, Any] = Field(default_factory=dict, description="Electrical results")
    civil: dict[str, Any] = Field(default_factory=dict, description="Civil/Structural results")
    sanitary: dict[str, Any] = Field(default_factory=dict, description="Sanitary/Plumbing results")
    solar: dict[str, Any] = Field(default_factory=dict, description="Solar PV results")
    boq: dict[str, Any] = Field(default_factory=dict, description="BOQ results")
    warnings: list[str] = Field(default_factory=list, description="Aggregated warnings")
    errors: list[dict[str, str]] = Field(default_factory=list, description="Discipline errors")
    duration_ms: int = Field(default=0, description="Total calculation time in milliseconds")
    discipline_count: int = Field(default=0, description="Number of successfully computed disciplines")
    discipline_results: dict[str, str] = Field(
        default_factory=dict, description="Status per discipline (ok/error/skipped)"
    )
