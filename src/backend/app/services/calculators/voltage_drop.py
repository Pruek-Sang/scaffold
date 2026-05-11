"""
Voltage Drop Calculator
=======================
Calculates voltage drop per วสท. 2001-56 §3.2.2 for copper conductors
at 20°C reference temperature.

Supports single-phase and three-phase circuits. Returns both
absolute voltage drop (volts) and percentage drop.
"""

from __future__ import annotations

import logging
import math

from app.services.calculators.constants import (
    RESISTANCE_TABLE,
    VD_BRANCH_LIMIT_PCT,
    VD_TOTAL_LIMIT_PCT,
)

logger = logging.getLogger("scaffold.calculators.voltage_drop")


def calculate_voltage_drop(
    load_current_a: float,
    length_m: float,
    wire_size_mm2: float,
    phases: int = 1,
    system_voltage: float = 220.0,
) -> tuple[float, float, bool, float]:
    """Calculate voltage drop for a given conductor size and circuit length.

    Single-phase formula (วสท. 2001-56 §3.2.2):
        VD = 2 × I × L × R / 1000

    Three-phase formula:
        VD = √3 × I × L × R / 1000

    Where R is the conductor resistance in Ω/km at 20°C.

    Args:
        load_current_a: Load current in amperes. Must be non-negative.
        length_m: One-way circuit length in meters. Must be non-negative.
        wire_size_mm2: Conductor cross-section in mm². Must exist in
            RESISTANCE_TABLE.
        phases: Number of phases (1 or 3). Default 1.
        system_voltage: Nominal system voltage in volts. Default 220 V.

    Returns:
        Tuple of:
        - vdrop_v: Absolute voltage drop in volts.
        - vdrop_pct: Voltage drop as percentage of system voltage.
        - within_limit: True if vdrop_pct <= VD_BRANCH_LIMIT_PCT (3%).
        - limit_pct: The applicable limit percentage.

    Raises:
        ValueError: If wire_size_mm2 is not in the resistance table, or
            if any parameter is out of valid range.

    อ้างอิง: วสท. 2001-56 §3.2.2
    """
    if load_current_a < 0:
        raise ValueError("Load current must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if system_voltage <= 0:
        raise ValueError("System voltage must be positive")
    if phases not in (1, 3):
        raise ValueError("Phases must be 1 or 3")

    if wire_size_mm2 not in RESISTANCE_TABLE:
        raise ValueError(
            f"Wire size {wire_size_mm2} mm² not in resistance table; "
            f"available sizes: {sorted(RESISTANCE_TABLE.keys())}"
        )

    r_ohm_per_km = RESISTANCE_TABLE[wire_size_mm2]  # Ω/km at 20°C

    if phases == 1:
        vdrop_v = (2.0 * load_current_a * length_m * r_ohm_per_km) / 1000.0
    else:
        vdrop_v = (math.sqrt(3.0) * load_current_a * length_m * r_ohm_per_km) / 1000.0

    vdrop_pct = (vdrop_v / system_voltage) * 100.0
    limit_pct = VD_BRANCH_LIMIT_PCT
    within_limit = vdrop_pct <= limit_pct

    logger.debug(
        "VD: I=%.2fA L=%.1fm wire=%.1fmm² → %.4fV (%.2f%%) limit=%.1f%% within=%s",
        load_current_a,
        length_m,
        wire_size_mm2,
        vdrop_v,
        vdrop_pct,
        limit_pct,
        within_limit,
    )

    return (vdrop_v, vdrop_pct, within_limit, limit_pct)
