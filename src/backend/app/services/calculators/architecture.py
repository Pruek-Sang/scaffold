"""
Architecture Calculator
=======================
Space planning and quantity takeoff calculations for Thai residential buildings.

Formulas from SCAFFOLD Formula Registry §2.
อ้างอิง: วสท. 1008-38
"""

from __future__ import annotations

import logging
import math

logger = logging.getLogger("scaffold.calculators.architecture")


def room_area(width_m: float, length_m: float) -> float:
    """Calculate room area from width and length.

    Formula:
        A = width × length (m²)

    Args:
        width_m: Room width in meters. Must be non-negative.
        length_m: Room length in meters. Must be non-negative.

    Returns:
        Room area in square meters.

    Raises:
        ValueError: If width or length is negative.

    อ้างอิง: วสท. 1008-38
    """
    if width_m < 0:
        raise ValueError("Width must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    return width_m * length_m


def gross_floor_area(floor_areas: list[float]) -> float:
    """Calculate gross floor area (GFA) from per-floor areas.

    Formula:
        GFA = Σ floor_area (m²)

    Args:
        floor_areas: List of floor areas in m². All must be non-negative.

    Returns:
        Total gross floor area in m².

    Raises:
        ValueError: If any floor area is negative or list is empty.

    อ้างอิง: วสท. 1008-38
    """
    if not floor_areas:
        raise ValueError("Floor areas list must not be empty")
    for i, area in enumerate(floor_areas):
        if area < 0:
            raise ValueError(f"Floor area at index {i} must be non-negative, got {area}")
    return sum(floor_areas)


def net_usable_area(room_areas: list[float]) -> float:
    """Calculate net usable area (NUA) from room areas.

    Formula:
        NUA = Σ room_area (m²)

    Args:
        room_areas: List of room areas in m². All must be non-negative.

    Returns:
        Total net usable area in m².

    Raises:
        ValueError: If any room area is negative or list is empty.

    อ้างอิง: วสท. 1008-38
    """
    if not room_areas:
        raise ValueError("Room areas list must not be empty")
    for i, area in enumerate(room_areas):
        if area < 0:
            raise ValueError(f"Room area at index {i} must be non-negative, got {area}")
    return sum(room_areas)


def circulation_area(nua: float, factor: float = 0.15) -> float:
    """Calculate circulation area from net usable area.

    Formula:
        circulation = NUA × factor (default 15%)

    Args:
        nua: Net usable area in m². Must be non-negative.
        factor: Circulation factor (default 0.15 for 15%). Must be in (0, 1).

    Returns:
        Circulation area in m².

    Raises:
        ValueError: If nua is negative or factor is not in (0, 1).

    อ้างอิง: วสท. 1008-38
    """
    if nua < 0:
        raise ValueError("Net usable area must be non-negative")
    if factor <= 0 or factor >= 1:
        raise ValueError("Circulation factor must be in (0, 1)")
    return nua * factor


def wall_area(
    wall_length: float, wall_height: float, opening_area: float = 0.0
) -> float:
    """Calculate net wall area excluding openings.

    Formula:
        wall_area = length × height - openings (m²)

    Args:
        wall_length: Wall length in meters. Must be non-negative.
        wall_height: Wall height in meters. Must be non-negative.
        opening_area: Total opening area (windows, doors) in m². Default 0.
            Must be non-negative and must not exceed gross wall area.

    Returns:
        Net wall area in m².

    Raises:
        ValueError: If dimensions are negative or opening exceeds gross area.

    อ้างอิง: วสท. 1008-38
    """
    if wall_length < 0:
        raise ValueError("Wall length must be non-negative")
    if wall_height < 0:
        raise ValueError("Wall height must be non-negative")
    if opening_area < 0:
        raise ValueError("Opening area must be non-negative")

    gross = wall_length * wall_height
    if opening_area > gross:
        raise ValueError(
            f"Opening area {opening_area:.2f} m² exceeds gross wall area {gross:.2f} m²"
        )
    return gross - opening_area


def floor_finish_quantity(room_area: float, waste_factor: float = 1.05) -> float:
    """Calculate floor finish material quantity including waste.

    Formula:
        qty = area × waste (m²)

    Args:
        room_area: Room area in m². Must be non-negative.
        waste_factor: Waste factor multiplier. Default 1.05 (5% waste).
            Must be >= 1.0.

    Returns:
        Material quantity in m².

    Raises:
        ValueError: If room_area is negative or waste_factor < 1.0.

    อ้างอิง: วสท. 1008-38
    """
    if room_area < 0:
        raise ValueError("Room area must be non-negative")
    if waste_factor < 1.0:
        raise ValueError("Waste factor must be >= 1.0")
    return room_area * waste_factor


def perimeter(width_m: float, length_m: float) -> float:
    """Calculate room perimeter.

    Formula:
        P = 2(w + l) (m)

    Args:
        width_m: Room width in meters. Must be non-negative.
        length_m: Room length in meters. Must be non-negative.

    Returns:
        Room perimeter in meters.

    Raises:
        ValueError: If width or length is negative.

    อ้างอิง: วสท. 1008-38
    """
    if width_m < 0:
        raise ValueError("Width must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    return 2.0 * (width_m + length_m)
