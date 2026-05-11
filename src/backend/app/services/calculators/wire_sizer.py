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

from app.services.calculators.constants import AMPIREITY_TABLE

logger = logging.getLogger("scaffold.calculators.wire_sizer")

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

    for size_mm2 in sorted(AMPIREITY_TABLE.keys()):
        if AMPIREITY_TABLE[size_mm2] >= adjusted:
            logger.debug(
                "Selected wire %s mm² (ampacity=%s A) for load=%s A",
                size_mm2,
                AMPIREITY_TABLE[size_mm2],
                load_current_a,
            )
            return (size_mm2, AMPIREITY_TABLE[size_mm2])

    # Exceeds largest wire in table — return largest with warning
    largest = max(AMPIREITY_TABLE.keys())
    logger.warning(
        "Load current %s A exceeds largest wire %s mm² (ampacity=%s A)",
        load_current_a,
        largest,
        AMPIREITY_TABLE[largest],
    )
    return (largest, AMPIREITY_TABLE[largest])
