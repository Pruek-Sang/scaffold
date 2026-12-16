"""
Calculator API Routes
======================
Stateless calculation endpoints per Thai engineering standards.

Available calculators:
  - /api/v1/calculators/wire-size
  - /api/v1/calculators/voltage-drop
  - /api/v1/calculators/breaker-size
  - /api/v1/calculators/conduit-size
  - /api/v1/calculators/demand-factor
  - /api/v1/calculators/house (parallel multi-discipline)
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, status

from app.schemas.calculator import (
    BreakerSizeRequest,
    BreakerSizeResponse,
    CalculatorErrorResponse,
    ConduitSizeRequest,
    ConduitSizeResponse,
    DemandFactorRequest,
    DemandFactorResponse,
    HouseCalculationResponse,
    HouseSpecRequest,
    VoltageDropRequest,
    VoltageDropResponse,
    WireSizeRequest,
    WireSizeResponse,
)
from app.services.calculators.breaker_sizer import select_breaker
from app.services.calculators.conduit_sizer import select_conduit
from app.services.calculators.demand_factor import calculate_demand_factor
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.voltage_drop import calculate_voltage_drop
from app.services.calculators.wire_sizer import calculate_load_current, select_wire_size

logger = logging.getLogger("scaffold.api.calculators")

router = APIRouter(
    prefix="/calculators",
    tags=["Calculators"],
)


# ── Wire Size ─────────────────────────────────────────────────────────


@router.post(
    "/wire-size",
    response_model=WireSizeResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Select wire size based on load power",
    description=(
        "Calculates load current from power, voltage, power factor, and phase count, "
        "then selects the minimum standard wire size (mm²) with sufficient ampacity. "
        "อ้างอิง: วสท. 2001-56, มอก. 11 Table 2"
    ),
)
async def wire_size(payload: WireSizeRequest) -> WireSizeResponse:
    """Calculate wire size for a given electrical load."""
    logger.debug(
        "Wire size request: power=%.0fW V=%.1V pf=%.2f phases=%d",
        payload.power_w,
        payload.voltage,
        payload.pf,
        payload.phases,
    )

    try:
        load_current = calculate_load_current(
            power_w=payload.power_w,
            voltage=payload.voltage,
            pf=payload.pf,
            phases=payload.phases,
        )
        wire_size, ampacity = select_wire_size(load_current)

        return WireSizeResponse(
            load_current_a=round(load_current, 4),
            wire_size_mm2=wire_size,
            ampacity_a=ampacity,
            utilization_pct=round((load_current / ampacity) * 100.0, 2),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# ── Voltage Drop ──────────────────────────────────────────────────────


@router.post(
    "/voltage-drop",
    response_model=VoltageDropResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Calculate voltage drop",
    description=(
        "Calculates voltage drop for a given wire size, current, and circuit length. "
        "Returns absolute (V) and percentage drop, with pass/fail against the "
        "วสท. 2001-56 §3.2.2 branch limit of 3%."
    ),
)
async def voltage_drop(payload: VoltageDropRequest) -> VoltageDropResponse:
    """Calculate voltage drop for a conductor."""
    try:
        vdrop_v, vdrop_pct, within_limit, limit_pct = calculate_voltage_drop(
            load_current_a=payload.load_current_a,
            length_m=payload.length_m,
            wire_size_mm2=payload.wire_size_mm2,
            phases=payload.phases,
            system_voltage=payload.system_voltage,
            power_factor=payload.power_factor,
            reactance_ohm_per_km=payload.reactance_ohm_per_km,
            conductor_temperature_c=payload.conductor_temperature_c,
        )

        return VoltageDropResponse(
            vdrop_v=round(vdrop_v, 4),
            vdrop_pct=round(vdrop_pct, 4),
            within_limit=within_limit,
            limit_pct=limit_pct,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# ── Breaker Size ──────────────────────────────────────────────────────


@router.post(
    "/breaker-size",
    response_model=BreakerSizeResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Select MCB rating",
    description=(
        "Selects the minimum standard MCB rating that can carry the given load current. "
        "Standard ratings: 6, 10, 16, 20, 25, 32, 40, 50, 63 A. "
        "อ้างอิง: วสท. 2001-56"
    ),
)
async def breaker_size(payload: BreakerSizeRequest) -> BreakerSizeResponse:
    """Select MCB rating for a given load current."""
    try:
        rating, utilization = select_breaker(payload.load_current_a)
        return BreakerSizeResponse(
            mcb_rating_a=rating,
            utilization_pct=round(utilization, 2),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# ── Conduit Size ──────────────────────────────────────────────────────


@router.post(
    "/conduit-size",
    response_model=ConduitSizeResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Select PVC conduit size",
    description=(
        "Selects the minimum PVC conduit diameter that accommodates the given "
        "wire bundle with fill ratio <= 40% per มอก. 11. "
        "Standard conduit sizes: 16, 20, 25, 32, 40 mm."
    ),
)
async def conduit_size(payload: ConduitSizeRequest) -> ConduitSizeResponse:
    """Select smallest conduit for given wire bundle."""
    try:
        conduit_size, fill_pct, within_limit = select_conduit(
            payload.wire_sizes_mm2
        )
        return ConduitSizeResponse(
            conduit_size_mm=conduit_size,
            fill_pct=round(fill_pct, 2),
            within_limit=within_limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# ── Demand Factor ─────────────────────────────────────────────────────


@router.post(
    "/demand-factor",
    response_model=DemandFactorResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Calculate demand factor for grouped loads",
    description=(
        "Calculates total connected load, demand load, and overall demand factor "
        "for a set of grouped electrical loads per วสท. 2001-56 demand factor tables."
    ),
)
async def demand_factor(payload: DemandFactorRequest) -> DemandFactorResponse:
    """Calculate demand factor for grouped electrical loads."""
    try:
        groups_dict = [g.model_dump() for g in payload.load_groups]
        result = calculate_demand_factor(groups_dict)
        return DemandFactorResponse(
            total_connected_w=result["total_connected_w"],
            total_demand_w=result["total_demand_w"],
            overall_factor=result["overall_factor"],
            groups=result["groups"],
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


# ── House Calculator (Parallel Multi-Discipline) ──────────────────────


@router.post(
    "/house",
    response_model=HouseCalculationResponse,
    responses={
        400: {"model": CalculatorErrorResponse, "description": "Invalid input"},
        422: {"model": CalculatorErrorResponse, "description": "Validation error"},
    },
    summary="Complete house calculation (parallel multi-discipline)",
    description=(
        "Runs ALL discipline calculators in parallel for a complete Thai residential house. "
        "Disciplines: Architecture, Electrical, Civil/Structural, Sanitary/Plumbing, "
        "Solar PV, and BOQ. All disciplines run concurrently via asyncio.gather. "
        "Errors in one discipline do not affect others."
    ),
)
async def house_calculation(payload: HouseSpecRequest) -> HouseCalculationResponse:
    """Run all discipline calculators in parallel for a complete house."""
    try:
        spec = payload.model_dump()
        # Follow the runtime selection order without letting schema defaults
        # override an explicit nested choice or a legacy has_solar flag.
        if "solar_intent" not in payload.model_fields_set:
            if "intent" in payload.solar.model_fields_set:
                spec["solar_intent"] = payload.solar.intent
            elif "has_solar" in payload.model_fields_set:
                spec["solar_intent"] = "installed" if payload.has_solar else "none"
        if "solar_system_type" not in payload.model_fields_set:
            spec["solar_system_type"] = payload.solar.system_type
        # The defaults describe the form, not measured roof area or declared EV energy.
        for key in ("ev_kwh_per_day", "roof_area_m2"):
            if key not in payload.solar.model_fields_set:
                spec["solar"].pop(key, None)
        result = await calculate_house(spec)
        return HouseCalculationResponse(**result.to_dict())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
