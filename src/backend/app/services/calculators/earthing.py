"""
Earthing / Grounding Calculator
================================
Earth electrode resistance, rod count, conductor sizing, and system
compliance checking per Thai electrical standards.

Formulas from IEEE 80 and วสท. 2001-56 §7.
อ้างอิง: IEEE 80, วสท. 2001-56 §7
"""

from __future__ import annotations

import logging
import math
from typing import Any

from app.services.calculators.constants import (
    EARTH_CONDUCTOR_K,
    EARTH_MAX_RESISTANCE_OHM,
    SOIL_RESISTIVITY,
)

logger = logging.getLogger("scaffold.calculators.earthing")

# Standard earthing conductor sizes (mm²)
STANDARD_CONDUCTOR_SIZES: list[float] = [
    2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0, 70.0, 95.0,
]


def earth_rod_resistance(
    rod_length_m: float,
    rod_diameter_m: float,
    soil_resistivity_ohm_m: float = 100.0,
) -> dict:
    """Calculate single earth rod resistance using Dwight's formula.

    Formula (IEEE 80):
        R = (ρ / (2πL)) × ln(2L / d)

    Where:
        ρ = soil resistivity (Ω·m)
        L = rod length (m)
        d = rod diameter (m)

    Args:
        rod_length_m: Rod length in meters. Must be positive.
        rod_diameter_m: Rod diameter in meters. Must be positive.
        soil_resistivity_ohm_m: Soil resistivity in Ω·m. Default 100.0
            (garden soil). Must be positive.

    Returns:
        Dict with keys:
        - resistance_ohm: Calculated rod resistance in Ω
        - rod_length_m: Rod length used
        - rod_diameter_m: Rod diameter used
        - soil_resistivity: Soil resistivity used

    Raises:
        ValueError: If any parameter is not positive.

    อ้างอิง: IEEE 80, วสท. 2001-56 §7
    """
    if rod_length_m <= 0:
        raise ValueError(f"Rod length must be positive, got {rod_length_m}")
    if rod_diameter_m <= 0:
        raise ValueError(
            f"Rod diameter must be positive, got {rod_diameter_m}"
        )
    if soil_resistivity_ohm_m <= 0:
        raise ValueError(
            f"Soil resistivity must be positive, got {soil_resistivity_ohm_m}"
        )

    ratio = (2.0 * rod_length_m) / rod_diameter_m
    resistance = (soil_resistivity_ohm_m / (2.0 * math.pi * rod_length_m)) * math.log(ratio)

    return {
        "resistance_ohm": round(resistance, 2),
        "rod_length_m": rod_length_m,
        "rod_diameter_m": rod_diameter_m,
        "soil_resistivity": soil_resistivity_ohm_m,
    }


def earth_rod_count(
    target_resistance_ohm: float,
    single_rod_resistance: float,
    spacing_m: float,
    rod_length_m: float = 3.0,
) -> dict:
    """Calculate number of earth rods in parallel to meet target resistance.

    Simplified parallel resistance with spacing derate:
        n = ceil(R_single / R_target)
        R_parallel = (R_single / n) × (1 / derate)

    Spacing derate:
        - If spacing >= 2 × rod_length: derate = 1.0 (full parallel efficiency)
        - If spacing < 2 × rod_length: derate = 0.8 (mutual interference)

    Args:
        target_resistance_ohm: Target earth resistance in Ω. Must be positive.
            Max 25Ω per Thai practice (วสท.).
        single_rod_resistance: Single rod resistance in Ω. Must be positive.
        spacing_m: Spacing between rods in meters. Must be positive.
        rod_length_m: Rod length in meters. Default 3.0. Must be positive.

    Returns:
        Dict with keys:
        - n_rods: Number of rods required
        - parallel_resistance_ohm: Expected parallel resistance in Ω
        - target_ohm: Target resistance used
        - within_limit: True if parallel_resistance <= target
        - spacing_m: Spacing used

    Raises:
        ValueError: If any parameter is not positive.

    อ้างอิง: IEEE 80, วสท. 2001-56 §7
    """
    if target_resistance_ohm <= 0:
        raise ValueError(
            f"Target resistance must be positive, got {target_resistance_ohm}"
        )
    if single_rod_resistance <= 0:
        raise ValueError(
            f"Single rod resistance must be positive, got {single_rod_resistance}"
        )
    if spacing_m <= 0:
        raise ValueError(f"Spacing must be positive, got {spacing_m}")
    if rod_length_m <= 0:
        raise ValueError(f"Rod length must be positive, got {rod_length_m}")

    # If single rod already meets target
    if single_rod_resistance <= target_resistance_ohm:
        return {
            "n_rods": 1,
            "parallel_resistance_ohm": round(single_rod_resistance, 2),
            "target_ohm": target_resistance_ohm,
            "within_limit": True,
            "spacing_m": spacing_m,
        }

    # Spacing derate factor
    if spacing_m >= 2.0 * rod_length_m:
        derate = 1.0
    else:
        derate = 0.8

    # Calculate rods directly accounting for derate:
    # R_parallel = (R_single / n) × (1/derate)  ≤  R_target
    # ⟹  n  ≥  R_single / (R_target × derate)
    n_rods = math.ceil(single_rod_resistance / (target_resistance_ohm * derate))
    parallel_r = (single_rod_resistance / n_rods) * (1.0 / derate)

    # Safety cap — if >50 rods required, the design needs engineer review
    max_rods = 50
    if n_rods > max_rods:
        logger.warning(
            "Earth rod count %d exceeds practical limit of %d — "
            "engineer review required. Consider chemical enhancement "
            "or deeper rods.",
            n_rods,
            max_rods,
        )

    return {
        "n_rods": n_rods,
        "parallel_resistance_ohm": round(parallel_r, 2),
        "target_ohm": target_resistance_ohm,
        "within_limit": parallel_r <= target_resistance_ohm,
        "spacing_m": spacing_m,
    }


def earthing_conductor_size(
    fault_current_a: float,
    disconnect_time_s: float = 1.0,
) -> dict:
    """Calculate minimum earthing conductor cross-section using adiabatic formula.

    Formula (วสท. 2001-56 §7.3):
        min_csa = (fault_current × √t) / k

    Where:
        k = 143 for copper conductor at initial temp 30°C

    Result is rounded up to nearest standard conductor size.

    Args:
        fault_current_a: Fault current in amperes. Must be non-negative.
        disconnect_time_s: Disconnect time in seconds. Default 1.0.
            Must be positive.

    Returns:
        Dict with keys:
        - min_csa_mm2: Minimum calculated CSA in mm²
        - recommended_mm2: Rounded up to nearest standard size in mm²
        - fault_current_a: Fault current used
        - disconnect_time_s: Disconnect time used

    Raises:
        ValueError: If fault_current_a is negative or disconnect_time_s <= 0.

    อ้างอิง: วสท. 2001-56 §7.3
    """
    if fault_current_a < 0:
        raise ValueError(
            f"Fault current must be non-negative, got {fault_current_a}"
        )
    if disconnect_time_s <= 0:
        raise ValueError(
            f"Disconnect time must be positive, got {disconnect_time_s}"
        )

    k = EARTH_CONDUCTOR_K  # copper k factor at 30°C

    if fault_current_a == 0.0:
        return {
            "min_csa_mm2": 0.0,
            "recommended_mm2": STANDARD_CONDUCTOR_SIZES[0],
            "fault_current_a": 0.0,
            "disconnect_time_s": disconnect_time_s,
        }

    min_csa = (fault_current_a * math.sqrt(disconnect_time_s)) / k

    # Round up to nearest standard
    recommended = max(STANDARD_CONDUCTOR_SIZES)
    for size in STANDARD_CONDUCTOR_SIZES:
        if size >= min_csa:
            recommended = size
            break

    return {
        "min_csa_mm2": round(min_csa, 2),
        "recommended_mm2": recommended,
        "fault_current_a": fault_current_a,
        "disconnect_time_s": disconnect_time_s,
    }


def check_earthing_system(
    system_type: str,
    resistance_ohm: float,
    has_rcd: bool = True,
) -> dict:
    """Check if an earthing system configuration is acceptable.

    Acceptable systems in Thailand: TT, TN-C-S, TN-S

    Acceptance criteria:
      - TT with RCD (30mA): R ≤ 25Ω (วสท. 2001-56 §7)
      - TT without RCD: R ≤ 100Ω (less strict, requires review)
      - TN-C-S / TN-S: R ≤ 10Ω (recommended)

    Args:
        system_type: Earthing system type. Must be "TT", "TN-C-S", or "TN-S".
        resistance_ohm: Measured/calculated earth resistance in Ω.
            Must be non-negative.
        has_rcd: Whether RCD protection is installed. Default True.

    Returns:
        Dict with keys:
        - system_type: System type evaluated
        - resistance_ohm: Resistance used
        - acceptable: True if the configuration is acceptable
        - reason: Human-readable explanation

    Raises:
        ValueError: If system_type is invalid or resistance is negative.

    อ้างอิง: วสท. 2001-56 §7
    """
    valid_systems = {"TT", "TN-C-S", "TN-S"}
    if system_type not in valid_systems:
        raise ValueError(
            f"System type must be one of {valid_systems}, got '{system_type}'"
        )
    if resistance_ohm < 0:
        raise ValueError(
            f"Resistance must be non-negative, got {resistance_ohm}"
        )

    if system_type == "TT":
        if has_rcd:
            # TT with RCD: R ≤ 25Ω
            acceptable = resistance_ohm <= EARTH_MAX_RESISTANCE_OHM
            if acceptable:
                reason = (
                    f"TT system with RCD: R={resistance_ohm:.1f}Ω "
                    f"≤ {EARTH_MAX_RESISTANCE_OHM:.0f}Ω — compliant "
                    f"per วสท. 2001-56 §7"
                )
            else:
                reason = (
                    f"TT system with RCD: R={resistance_ohm:.1f}Ω > "
                    f"{EARTH_MAX_RESISTANCE_OHM:.0f}Ω — exceeds "
                    f"maximum per วสท. 2001-56 §7. "
                    f"Install additional earth rods or improve soil."
                )
        else:
            # TT without RCD: R ≤ 100Ω
            acceptable = resistance_ohm <= 100.0
            if acceptable:
                reason = (
                    f"TT system without RCD: R={resistance_ohm:.1f}Ω "
                    f"≤ 100Ω — acceptable but RCD recommended "
                    f"per วสท. 2001-56 §4.5"
                )
            else:
                reason = (
                    f"TT system without RCD: R={resistance_ohm:.1f}Ω > "
                    f"100Ω — exceeds maximum. Install RCD or "
                    f"improve earthing system."
                )
    else:
        # TN-C-S or TN-S: R ≤ 10Ω recommended
        acceptable = resistance_ohm <= 10.0
        if acceptable:
            reason = (
                f"{system_type} system: R={resistance_ohm:.1f}Ω ≤ 10Ω — "
                f"acceptable per วสท. 2001-56 §7"
            )
        else:
            reason = (
                f"{system_type} system: R={resistance_ohm:.1f}Ω > 10Ω — "
                f"exceeds recommended maximum. "
                f"Engineer review recommended."
            )

    return {
        "system_type": system_type,
        "resistance_ohm": resistance_ohm,
        "acceptable": acceptable,
        "reason": reason,
    }
