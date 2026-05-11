"""
Bill of Quantities (BOQ) Calculator
=====================================
Material quantity takeoff for Thai residential construction.

Formulas from SCAFFOLD Formula Registry §7.
"""

from __future__ import annotations

import logging
import math

logger = logging.getLogger("scaffold.calculators.boq")


def qty_from_length(measured_length_m: float, waste_factor: float = 1.10) -> float:
    """Calculate material quantity from measured length including waste.

    Formula:
        qty = length × waste

    Args:
        measured_length_m: Measured length in meters. Must be non-negative.
        waste_factor: Waste factor multiplier. Default 1.10 (10% waste).
            Must be >= 1.0.

    Returns:
        Material quantity in meters.

    Raises:
        ValueError: If length is negative or waste_factor < 1.0.
    """
    if measured_length_m < 0:
        raise ValueError("Measured length must be non-negative")
    if waste_factor < 1.0:
        raise ValueError("Waste factor must be >= 1.0")
    return measured_length_m * waste_factor


def qty_from_area(measured_area_m2: float, waste_factor: float = 1.05) -> float:
    """Calculate material quantity from measured area including waste.

    Formula:
        qty = area × waste

    Args:
        measured_area_m2: Measured area in m². Must be non-negative.
        waste_factor: Waste factor multiplier. Default 1.05 (5% waste).
            Must be >= 1.0.

    Returns:
        Material quantity in m².

    Raises:
        ValueError: If area is negative or waste_factor < 1.0.
    """
    if measured_area_m2 < 0:
        raise ValueError("Measured area must be non-negative")
    if waste_factor < 1.0:
        raise ValueError("Waste factor must be >= 1.0")
    return measured_area_m2 * waste_factor


def pipe_boq(segments: list[float], waste_factor: float = 1.10) -> float:
    """Calculate total pipe length for BOQ from segments.

    Formula:
        total_m = Σ(segments) × waste

    Args:
        segments: List of pipe segment lengths in meters. All must be non-negative.
        waste_factor: Waste factor multiplier. Default 1.10 (10% waste).
            Must be >= 1.0.

    Returns:
        Total pipe length in meters including waste.

    Raises:
        ValueError: If segments list is empty, contains negatives,
            or waste_factor < 1.0.
    """
    if not segments:
        raise ValueError("Segments list must not be empty")
    for i, s in enumerate(segments):
        if s < 0:
            raise ValueError(f"Segment at index {i} must be non-negative, got {s}")
    if waste_factor < 1.0:
        raise ValueError("Waste factor must be >= 1.0")
    return sum(segments) * waste_factor


def wire_boq(circuits: list[dict], waste_factor: float = 1.10) -> float:
    """Calculate total wire length for BOQ from circuits.

    Formula:
        total_m = Σ(route_length × conductor_count) × waste

    Args:
        circuits: List of circuit dicts with keys:
            - route_length_m: Route length in meters (must be non-negative)
            - conductor_count: Number of conductors in the circuit (must be >= 1)
        waste_factor: Waste factor multiplier. Default 1.10 (10% waste).
            Must be >= 1.0.

    Returns:
        Total wire length in meters including waste.

    Raises:
        ValueError: If circuits list is empty or contains invalid data.
    """
    if not circuits:
        raise ValueError("Circuits list must not be empty")
    if waste_factor < 1.0:
        raise ValueError("Waste factor must be >= 1.0")

    total = 0.0
    for i, c in enumerate(circuits):
        route = c.get("route_length_m", 0)
        count = c.get("conductor_count", 0)
        if route < 0:
            raise ValueError(
                f"Route length must be non-negative at index {i}, got {route}"
            )
        if count < 1:
            raise ValueError(
                f"Conductor count must be >= 1 at index {i}, got {count}"
            )
        total += route * count

    return total * waste_factor


def concrete_volume(width_m: float, depth_m: float, length_m: float) -> float:
    """Calculate concrete volume.

    Formula:
        V = w × d × l (m³)

    Args:
        width_m: Width in meters. Must be non-negative.
        depth_m: Depth (or thickness) in meters. Must be non-negative.
        length_m: Length in meters. Must be non-negative.

    Returns:
        Concrete volume in m³.

    Raises:
        ValueError: If any dimension is negative.
    """
    if width_m < 0:
        raise ValueError("Width must be non-negative")
    if depth_m < 0:
        raise ValueError("Depth must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    return width_m * depth_m * length_m


def rebar_weight(length_m: float, diameter_mm: float) -> float:
    """Calculate rebar weight.

    Formula:
        weight_kg = length × (d² / 162)
        Where d is in mm, length in m.
        The factor 1/162 comes from π × 7850 / (4 × 1000²) × 1000.

    Args:
        length_m: Rebar length in meters. Must be non-negative.
        diameter_mm: Rebar diameter in mm. Must be positive.

    Returns:
        Rebar weight in kg.

    Raises:
        ValueError: If length is negative or diameter is not positive.
    """
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if diameter_mm <= 0:
        raise ValueError("Diameter must be positive")

    return length_m * (diameter_mm * diameter_mm / 162.0)


def paint_quantity(
    wall_area_m2: float,
    coat_count: int = 2,
    coverage_m2_per_liter: float = 10.0,
) -> float:
    """Calculate paint quantity required.

    Formula:
        liters = area × coats / coverage

    Args:
        wall_area_m2: Wall area in m². Must be non-negative.
        coat_count: Number of coats. Default 2. Must be >= 1.
        coverage_m2_per_liter: Coverage in m² per liter. Default 10.0.
            Must be positive.

    Returns:
        Paint quantity in liters.

    Raises:
        ValueError: If any parameter is invalid.
    """
    if wall_area_m2 < 0:
        raise ValueError("Wall area must be non-negative")
    if coat_count < 1:
        raise ValueError("Coat count must be >= 1")
    if coverage_m2_per_liter <= 0:
        raise ValueError("Coverage must be positive")

    return wall_area_m2 * coat_count / coverage_m2_per_liter


def line_total(quantity: float, unit_price: float) -> float:
    """Calculate line total price.

    Formula:
        total = qty × price

    Args:
        quantity: Material quantity. Must be non-negative.
        unit_price: Unit price in THB or any currency. Must be non-negative.

    Returns:
        Line total amount.

    Raises:
        ValueError: If quantity or unit_price is negative.
    """
    if quantity < 0:
        raise ValueError("Quantity must be non-negative")
    if unit_price < 0:
        raise ValueError("Unit price must be non-negative")
    return quantity * unit_price
