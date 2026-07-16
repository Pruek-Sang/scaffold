"""
Wire Sizing Calculator
======================
Performs wire size selection per มอก. 11 and วสท. 2001-56.

Load current calculation and wire ampacity selection for copper THW
conductors in conduit at 30°C ambient temperature.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

from app.services.calculators.constants import AMPACITY_TABLE
from app.services.calculators.voltage_drop import calculate_voltage_drop

logger = logging.getLogger("scaffold.calculators.wire_sizer")


@dataclass(frozen=True)
class RouteWireSizingResult:
    """Resolved conductor and compliance evidence for a routed branch circuit."""

    wire_size_mm2: float
    ampacity_a: float
    ampacity_within_limit: bool
    voltage_drop_pct: float
    voltage_drop_within_limit: bool
    voltage_drop_limit_pct: float
    sizing_basis: str

# ── Load Current Calculation ──────────────────────────────────────────────


def calculate_load_current(
    power_w: float,
    voltage: float = 220.0,
    pf: float = 0.85,
    phases: int = 1,
) -> float:
    """Calculate load current from power, voltage, power factor, and phase.

    Single-phase formula (วสท. 2001-56):
        I = P / (V × PF)

    Three-phase formula (วสท. 2001-56):
        I = P / (√3 × V × PF)

    Args:
        power_w: Load power in watts. Must be non-negative.
        voltage: System voltage in volts. Must be positive. Default 220 V.
        pf: Power factor. Must be in (0, 1]. Default 0.85.
        phases: Number of phases (1 or 3). Default 1.

    Returns:
        Load current in amperes.

    Raises:
        ValueError: If any parameter is out of valid range.

    อ้างอิง: วสท. 2001-56
    """
    if voltage <= 0:
        raise ValueError("Voltage must be positive")
    if pf <= 0 or pf > 1:
        raise ValueError("Power factor must be in (0, 1]")
    if power_w < 0:
        raise ValueError("Power must be non-negative")

    if phases == 1:
        return power_w / (voltage * pf)
    elif phases == 3:
        return power_w / (math.sqrt(3.0) * voltage * pf)
    else:
        raise ValueError("Phases must be 1 or 3")


# ── Wire Size Selection ───────────────────────────────────────────────────


def select_wire_size(
    load_current_a: float,
    continuous: bool = False,
) -> tuple[float, float]:
    """Select the smallest wire whose ampacity meets or exceeds the load current.

    If continuous=True, applies a 1.25 continuous load factor to the
    current before wire selection per วสท. 2001-56 §4.6.

    Iterates over standard wire sizes in ascending order and returns the
    first size with ampacity >= load_current_a (adjusted if continuous).

    Args:
        load_current_a: Calculated load current in amperes. Must be non-negative.
        continuous: Whether the load is continuous (>=3 hours). Default False.
            If True, multiplies load_current_a by 1.25 before selection.

    Returns:
        Tuple of (wire_size_mm2, ampacity_a).

    Notes:
        If the adjusted current exceeds the largest wire ampacity in the
        table, the largest wire is returned with a warning logged. This is
        an unsafe condition — engineer review is required to specify
        custom busbar or multiple parallel conductors.

    Raises:
        ValueError: If load_current_a is negative.

    อ้างอิง: มอก. 11 Table 2; วสท. 2001-56 §4.6 (continuous load)
    """
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")

    adjusted = load_current_a * 1.25 if continuous else load_current_a
    logger.debug(
        "select_wire_size: load_current_a=%s, continuous=%s, adjusted=%s",
        load_current_a,
        continuous,
        adjusted,
    )

    for size_mm2 in sorted(AMPACITY_TABLE.keys()):
        if AMPACITY_TABLE[size_mm2] >= adjusted:
            logger.debug(
                "Selected wire %s mm² (ampacity=%s A) for load=%s A",
                size_mm2,
                AMPACITY_TABLE[size_mm2],
                load_current_a,
            )
            return (size_mm2, AMPACITY_TABLE[size_mm2])

    # Exceeds largest wire in table — return largest with warning
    largest = max(AMPACITY_TABLE.keys())
    logger.warning(
        "Load current %s A exceeds largest wire %s mm² (ampacity=%s A)",
        load_current_a,
        largest,
        AMPACITY_TABLE[largest],
    )
    return (largest, AMPACITY_TABLE[largest])


def select_wire_size_for_voltage_drop(
    load_current_a: float,
    *,
    length_m: float,
    minimum_wire_size_mm2: float | None = None,
    phases: int = 1,
    system_voltage: float = 220.0,
    continuous: bool = False,
) -> tuple[float, float, float, bool]:
    """Select the smallest standard conductor that passes ampacity and branch VD.

    The ampacity result is the lower bound. When route length is known, larger
    standard conductors are evaluated in ascending order until the calculated
    branch voltage drop is within the standard limit.
    """
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if minimum_wire_size_mm2 is not None and minimum_wire_size_mm2 <= 0:
        raise ValueError("minimum_wire_size_mm2 must be positive")

    ampacity_wire, _ampacity = select_wire_size(load_current_a, continuous=continuous)
    lower_bound = max(ampacity_wire, minimum_wire_size_mm2 or 0.0)
    adjusted_current = load_current_a * 1.25 if continuous else load_current_a
    candidates = [
        size
        for size in sorted(AMPACITY_TABLE)
        if size >= lower_bound and AMPACITY_TABLE[size] >= adjusted_current
    ]
    if not candidates:
        raise ValueError(
            "No standard conductor satisfies the adjusted branch-circuit ampacity"
        )

    for wire_size in candidates:
        _drop_v, drop_pct, within_limit, _limit_pct = calculate_voltage_drop(
            load_current_a,
            length_m,
            wire_size,
            phases=phases,
            system_voltage=system_voltage,
        )
        result = (
            wire_size,
            AMPACITY_TABLE[wire_size],
            round(drop_pct, 3),
            within_limit,
        )
        if within_limit:
            return result

    raise ValueError(
        "No standard conductor satisfies branch-circuit voltage drop for the route"
    )


def resolve_route_wire_sizing(
    load_current_a: float,
    *,
    length_m: float,
    requested_wire_size_mm2: float | None = None,
    wire_source_status: str = "derived_preliminary",
    phases: int = 1,
    system_voltage: float = 220.0,
    continuous: bool = False,
) -> RouteWireSizingResult:
    """Resolve a routed conductor without overwriting an engineer-provided size.

    User-provided wire sizes are verified in place and may return a failing
    ampacity or voltage-drop result. Derived sizes are increased through the
    standard conductor table until both ampacity and voltage drop pass.
    """
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if wire_source_status not in {
        "user_provided",
        "needs_data",
        "derived_preliminary",
        "calculated",
        "profile_default",
    }:
        raise ValueError(f"Unsupported wire_source_status={wire_source_status!r}")
    preserve_requested_wire = wire_source_status in {"user_provided", "needs_data"}
    if preserve_requested_wire:
        if requested_wire_size_mm2 is None:
            raise ValueError("A user-provided wire requires requested_wire_size_mm2")
        wire_size = float(requested_wire_size_mm2)
        if wire_size not in AMPACITY_TABLE:
            raise ValueError(f"Wire size {wire_size:g} mm2 is not a supported standard size")
        adjusted_current = load_current_a * 1.25 if continuous else load_current_a
        ampacity = AMPACITY_TABLE[wire_size]
        _drop_v, drop_pct, within_limit, limit_pct = calculate_voltage_drop(
            load_current_a,
            length_m,
            wire_size,
            phases=phases,
            system_voltage=system_voltage,
        )
        return RouteWireSizingResult(
            wire_size_mm2=wire_size,
            ampacity_a=ampacity,
            ampacity_within_limit=ampacity >= adjusted_current,
            voltage_drop_pct=round(drop_pct, 3),
            voltage_drop_within_limit=within_limit,
            voltage_drop_limit_pct=limit_pct,
            sizing_basis=(
                "user_provided_wire_verified"
                if wire_source_status == "user_provided"
                else "unverified_wire_provenance_preserved"
            ),
        )

    wire_size, ampacity, _drop_pct, _within_limit = select_wire_size_for_voltage_drop(
        load_current_a,
        length_m=length_m,
        minimum_wire_size_mm2=requested_wire_size_mm2,
        phases=phases,
        system_voltage=system_voltage,
        continuous=continuous,
    )
    adjusted_current = load_current_a * 1.25 if continuous else load_current_a
    _drop_v, verified_drop_pct, verified_within_limit, limit_pct = calculate_voltage_drop(
        load_current_a,
        length_m,
        wire_size,
        phases=phases,
        system_voltage=system_voltage,
    )
    return RouteWireSizingResult(
        wire_size_mm2=wire_size,
        ampacity_a=ampacity,
        ampacity_within_limit=ampacity >= adjusted_current,
        voltage_drop_pct=round(verified_drop_pct, 3),
        voltage_drop_within_limit=verified_within_limit,
        voltage_drop_limit_pct=limit_pct,
        sizing_basis="ampacity_and_voltage_drop",
    )
