"""
HVAC / AC Calculator
=====================
Heating, ventilation, and air conditioning calculations for Thai residential
buildings. Covers BTU load estimation, AC unit sizing, power consumption,
refrigerant pipe sizing, and electrical circuit sizing.

Formulas from ASHRAE fundamentals and Thai engineering practice.
อ้างอิง: ASHRAE fundamentals, วสท. 2001-56, EGAT label 5
"""

from __future__ import annotations

import logging
import math

from app.services.calculators.constants import (
    AC_STANDARD_SIZES,
    DEFAULT_EER,
    HVAC_BTU_PER_M2,
)

logger = logging.getLogger("scaffold.calculators.hvac")


def btu_per_room(
    room_area_m2: float,
    occupants: int = 1,
    room_type: str = "bedroom",
    orientation: str = "",
) -> dict:
    """Calculate cooling BTU requirement for a room.

    Base BTU per m² by room type:
      - bedroom: 600 BTU/m²
      - living_room: 700 BTU/m²
      - kitchen: 800 BTU/m²
      - office: 600 BTU/m²
      - default: 650 BTU/m²

    Additional loads:
      - +400 BTU per occupant
      - +10% if orientation is "west" or "south"

    Args:
        room_area_m2: Room area in square meters. Must be positive.
        occupants: Number of occupants. Must be >= 1. Default 1.
        room_type: Room type key from HVAC_BTU_PER_M2. Default "bedroom".
        orientation: Cardinal orientation. "+10%" if "west" or "south".
            Empty string means no orientation penalty. Default "".

    Returns:
        Dict with keys:
        - btu_required: Total BTU required (rounded to nearest integer)
        - room_type: Room type used
        - orientation: Orientation used
        - orientation_factor: 1.1 if west/south else 1.0
        - occupant_load_btu: Additional BTU from occupants
        - base_btu_m2: Base BTU per m² used

    Raises:
        ValueError: If room_area_m2 is not positive, occupants < 1,
            or room_type is unknown.

    อ้างอิง: ASHRAE fundamentals + Thai practice
    """
    if room_area_m2 <= 0:
        raise ValueError(f"Room area must be positive, got {room_area_m2}")
    if occupants < 1:
        raise ValueError(f"Occupants must be >= 1, got {occupants}")

    base_btu = HVAC_BTU_PER_M2.get(room_type)
    if base_btu is None:
        raise ValueError(
            f"Unknown room_type '{room_type}'. "
            f"Valid types: {list(HVAC_BTU_PER_M2.keys())}"
        )

    # Base load
    base_load = room_area_m2 * base_btu

    # Occupant load
    occupant_load = occupants * 400.0

    # Orientation factor
    orientation_factor = 1.1 if orientation.lower() in ("west", "south") else 1.0

    total = (base_load + occupant_load) * orientation_factor

    return {
        "btu_required": round(total),
        "room_type": room_type,
        "orientation": orientation,
        "orientation_factor": orientation_factor,
        "occupant_load_btu": round(occupant_load),
        "base_btu_m2": base_btu,
    }


def ac_unit_size(btu_required: float) -> dict:
    """Round up BTU requirement to the nearest standard AC unit size.

    Standard split-type AC sizes (BTU/h):
        9000, 12000, 18000, 24000, 30000, 36000, 48000, 60000

    Also provides equivalent:
      - tons: 12000 BTU = 1 ton
      - kw_cooling: 1 ton ≈ 3.517 kW

    Args:
        btu_required: Required cooling capacity in BTU/h. Must be non-negative.

    Returns:
        Dict with keys:
        - recommended_btu: Recommended AC unit size in BTU/h
        - standard_btu: Nearest standard size in BTU/h
        - tons: Cooling capacity in tons
        - kw_cooling: Cooling capacity in kW

    Raises:
        ValueError: If btu_required is negative or exceeds largest standard size.

    อ้างอิง: ASHRAE fundamentals + Thai practice
    """
    if btu_required < 0:
        raise ValueError(f"BTU required must be non-negative, got {btu_required}")
    if btu_required == 0:
        # Zero BTU → return smallest unit
        recommended = AC_STANDARD_SIZES[0]
    else:
        next_size = None
        for size in AC_STANDARD_SIZES:
            if size >= btu_required:
                next_size = size
                break
        if next_size is None:
            raise ValueError(
                f"BTU required {btu_required} exceeds largest standard "
                f"size {AC_STANDARD_SIZES[-1]}"
            )
        recommended = next_size

    tons = recommended / 12000.0
    kw_cooling = tons * 3.517

    return {
        "recommended_btu": recommended,
        "standard_btu": recommended,
        "tons": round(tons, 2),
        "kw_cooling": round(kw_cooling, 2),
    }


def ac_power_consumption(btu: float, eer: float | None = None) -> dict:
    """Calculate AC unit electrical power consumption from BTU and EER.

    Formula:
        power_w = btu / eer

    Where EER (Energy Efficiency Ratio) = cooling BTU/h / power input W.

    Args:
        btu: Cooling capacity in BTU/h. Must be non-negative.
        eer: Energy Efficiency Ratio. If None, uses DEFAULT_EER (10.0).
            Must be > 0 if provided.

    Returns:
        Dict with keys:
        - power_w: Electrical power consumption in watts
        - power_kw: Electrical power consumption in kW
        - eer: EER value used

    Raises:
        ValueError: If btu is negative or eer <= 0.

    อ้างอิง: EGAT label 5, ASHRAE
    """
    if btu < 0:
        raise ValueError(f"BTU must be non-negative, got {btu}")

    if eer is None:
        eer = DEFAULT_EER
    elif eer <= 0:
        raise ValueError(f"EER must be positive, got {eer}")

    if btu == 0:
        return {"power_w": 0.0, "power_kw": 0.0, "eer": eer}

    power_w = btu / eer
    return {
        "power_w": round(power_w, 2),
        "power_kw": round(power_w / 1000.0, 3),
        "eer": eer,
    }


def refrigerant_pipe_length(
    indoor_outdoor_m: float,
    vertical_m: float,
    pipe_diameter_mm: float = 9.52,
    system_type: str = "split",
) -> dict:
    """Calculate equivalent refrigerant pipe length with fittings penalty.

    Formula:
        equivalent_length = indoor_outdoor_m + (vertical_m × 1.3)

    Where 1.3 accounts for fittings/bends penalty factor.

    Max allowed:
      - "split": 15m for split-type single zone (default)
      - "multi_split": 30m for multi-split systems

    Args:
        indoor_outdoor_m: Horizontal distance between indoor and outdoor
            units in meters. Must be non-negative.
        vertical_m: Vertical height difference in meters. Must be non-negative.
        pipe_diameter_mm: Refrigerant pipe outer diameter in mm. Default 9.52.
            Must be positive.
        system_type: Type of AC system. "split" (default, 15m max) or
            "multi_split" (30m max). Other values default to 15m.

    Returns:
        Dict with keys:
        - equivalent_length_m: Equivalent pipe length in meters
        - within_limit: True if equivalent <= max_allowed_m
        - max_allowed_m: Maximum allowed equivalent length
        - indoor_outdoor_m: Horizontal distance used
        - vertical_m: Vertical height difference used
        - pipe_diameter_mm: Pipe diameter used
        - system_type: AC system type used

    Raises:
        ValueError: If any distance is negative or pipe_diameter_mm <= 0.

    อ้างอิง: ASHRAE, manufacturer guidelines for split AC
    """
    if indoor_outdoor_m < 0:
        raise ValueError(
            f"Horizontal distance must be non-negative, got {indoor_outdoor_m}"
        )
    if vertical_m < 0:
        raise ValueError(
            f"Vertical height must be non-negative, got {vertical_m}"
        )
    if pipe_diameter_mm <= 0:
        raise ValueError(
            f"Pipe diameter must be positive, got {pipe_diameter_mm}"
        )

    equivalent = indoor_outdoor_m + (vertical_m * 1.3)

    # Determine max allowed based on system type
    # Split-type single zone: 15m, multi-split: 30m
    if system_type == "multi_split":
        max_allowed = 30.0
    else:
        max_allowed = 15.0

    return {
        "equivalent_length_m": round(equivalent, 2),
        "within_limit": equivalent <= max_allowed,
        "max_allowed_m": max_allowed,
        "indoor_outdoor_m": indoor_outdoor_m,
        "vertical_m": vertical_m,
        "pipe_diameter_mm": pipe_diameter_mm,
        "system_type": system_type,
    }


def ac_circuit_load(
    btu: float,
    eer: float | None = None,
    voltage: float = 220.0,
    pf: float = 0.85,
) -> dict:
    """Calculate electrical circuit load for an AC unit.

    Formula:
        power_w = btu / eer
        current_a = power_w / (voltage × pf)

    Args:
        btu: AC cooling capacity in BTU/h. Must be non-negative.
        eer: Energy Efficiency Ratio. If None, uses DEFAULT_EER (10.0).
        voltage: System voltage in volts. Default 220.0. Must be positive.
        pf: Power factor. Default 0.85. Must be in (0, 1].

    Returns:
        Dict with keys:
        - power_w: Electrical power in watts
        - current_a: Load current in amperes
        - voltage: Voltage used
        - pf: Power factor used

    Raises:
        ValueError: If any parameter is out of valid range.

    อ้างอิง: วสท. 2001-56 §4.6
    """
    if btu < 0:
        raise ValueError(f"BTU must be non-negative, got {btu}")
    if voltage <= 0:
        raise ValueError(f"Voltage must be positive, got {voltage}")
    if pf <= 0 or pf > 1:
        raise ValueError(f"Power factor must be in (0, 1], got {pf}")

    if eer is None:
        eer = DEFAULT_EER
    elif eer <= 0:
        raise ValueError(f"EER must be positive, got {eer}")

    power_w = btu / eer if btu > 0 else 0.0
    current_a = power_w / (voltage * pf) if power_w > 0 else 0.0

    return {
        "power_w": round(power_w, 2),
        "current_a": round(current_a, 2),
        "voltage": voltage,
        "pf": pf,
    }
