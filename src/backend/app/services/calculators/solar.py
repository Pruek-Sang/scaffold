"""
Solar PV Calculator
====================
Preliminary solar PV system sizing for Thai residential buildings.

Formulas from SCAFFOLD Formula Registry §6 + defaults from BRIEF_MODE_DEFAULTS.
อ้างอิง: DEDE คู่มือออกแบบ
"""

from __future__ import annotations

import logging
import math

from app.services.calculators.civil import solar_roof_load as _civil_solar_roof_load

logger = logging.getLogger("scaffold.calculators.solar")


def daily_energy_kwh(loads: list[dict]) -> float:
    """Calculate daily energy consumption from loads.

    Formula:
        E_day = Σ(load_w × hours × quantity) / 1000

    Args:
        loads: List of load dicts with keys:
            - power_w: Power in watts (must be non-negative)
            - hours: Daily usage hours (must be non-negative)
            - quantity: Number of units (must be >= 1)

    Returns:
        Daily energy in kWh.

    Raises:
        ValueError: If loads list is empty or contains invalid data.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if not loads:
        raise ValueError("Loads list must not be empty")

    total = 0.0
    for i, load in enumerate(loads):
        power = load.get("power_w", 0)
        hours = load.get("hours", 0)
        quantity = load.get("quantity", 1)
        if power < 0:
            raise ValueError(f"Power must be non-negative at index {i}")
        if hours < 0:
            raise ValueError(f"Hours must be non-negative at index {i}")
        if quantity < 1:
            raise ValueError(f"Quantity must be >= 1 at index {i}")
        total += power * hours * quantity

    return total / 1000.0


def pv_size_kw(
    daily_energy_kwh: float,
    peak_sun_hours: float = 5.0,
    system_derate: float = 0.80,
) -> float:
    """Calculate required PV system size in kWp.

    Formula:
        PV_kWp = E_day / (PSH × derate)

    Args:
        daily_energy_kwh: Daily energy consumption in kWh. Must be non-negative.
        peak_sun_hours: Peak sun hours per day. Default 5.0 (Thailand average).
            Must be positive.
        system_derate: System derate factor (accounting for losses). Default 0.80.
            Must be in (0, 1].

    Returns:
        Required PV system size in kWp.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if daily_energy_kwh < 0:
        raise ValueError("Daily energy must be non-negative")
    if peak_sun_hours <= 0:
        raise ValueError("Peak sun hours must be positive")
    if system_derate <= 0 or system_derate > 1:
        raise ValueError("System derate must be in (0, 1]")

    if daily_energy_kwh == 0:
        return 0.0
    return daily_energy_kwh / (peak_sun_hours * system_derate)


def panel_count(pv_kw: float, panel_watt: float = 400.0) -> int:
    """Calculate number of solar panels required.

    Formula:
        count = ceil(PV × 1000 / panel_watt)

    Args:
        pv_kw: Required PV system size in kWp. Must be non-negative.
        panel_watt: Panel rated power in watts. Default 400.0. Must be positive.

    Returns:
        Number of panels (rounded up).

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if pv_kw < 0:
        raise ValueError("PV size must be non-negative")
    if panel_watt <= 0:
        raise ValueError("Panel wattage must be positive")

    if pv_kw == 0:
        return 0
    return math.ceil(pv_kw * 1000.0 / panel_watt)


def roof_area_required(
    panel_count: int,
    panel_area_m2: float = 1.87,
    spacing_factor: float = 1.25,
) -> dict:
    """Calculate roof area required for solar panel installation.

    Formula:
        panel_area_total = panel_count × panel_area_m2
        required_m2 = panel_area_total × spacing_factor

    Args:
        panel_count: Number of panels. Must be non-negative.
        panel_area_m2: Area per panel in m². Default 1.87 (typical 400W panel).
            Must be positive.
        spacing_factor: Spacing factor for access/ventilation. Default 1.25.
            Must be >= 1.0.

    Returns:
        Dict with keys:
        - required_m2: Total roof area required in m²
        - panel_area_m2: Total panel footprint in m²
        - spacing_m2: Additional spacing area in m²

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if panel_count < 0:
        raise ValueError("Panel count must be non-negative")
    if panel_area_m2 <= 0:
        raise ValueError("Panel area must be positive")
    if spacing_factor < 1.0:
        raise ValueError("Spacing factor must be >= 1.0")

    panel_total = panel_count * panel_area_m2
    required = panel_total * spacing_factor

    return {
        "required_m2": round(required, 2),
        "panel_area_m2": round(panel_total, 2),
        "spacing_m2": round(required - panel_total, 2),
    }


def inverter_sizing(pv_kw: float, dc_ac_ratio: float = 1.1) -> dict:
    """Calculate required inverter size.

    Formula:
        inverter_kw = PV_kWp / dc_ac_ratio

    Args:
        pv_kw: Required PV system size in kWp. Must be non-negative.
        dc_ac_ratio: DC to AC ratio. Default 1.1. Must be >= 1.0.

    Returns:
        Dict with keys:
        - inverter_kw: Recommended inverter size in kW
        - dc_ac_ratio: DC/AC ratio used

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if pv_kw < 0:
        raise ValueError("PV size must be non-negative")
    if dc_ac_ratio < 1.0:
        raise ValueError("DC/AC ratio must be >= 1.0")

    inverter_kw = pv_kw / dc_ac_ratio if dc_ac_ratio > 0 else 0.0

    return {
        "inverter_kw": round(inverter_kw, 3),
        "dc_ac_ratio": dc_ac_ratio,
    }


def string_voc(
    panels_series: int,
    panel_voc: float = 45.0,
    temp_correction: float = 1.15,
    max_dc_voltage: float = 600.0,
) -> dict:
    """Calculate string open-circuit voltage with temperature correction.

    Formula:
        Voc_string = panels × Voc × temp_correction

    Args:
        panels_series: Number of panels in series. Must be >= 1.
        panel_voc: Panel open-circuit voltage in V. Default 45.0. Must be positive.
        temp_correction: Temperature correction factor. Default 1.15.
            Must be >= 1.0.
        max_dc_voltage: Maximum DC system voltage in V. Default 600.0.
            Must be positive.

    Returns:
        Dict with keys:
        - voc_cold: Temperature-corrected Voc in V
        - within_limit: True if voc_cold <= max_dc_voltage
        - warning: Warning if exceeds limit

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if panels_series < 1:
        raise ValueError("Panels in series must be >= 1")
    if panel_voc <= 0:
        raise ValueError("Panel Voc must be positive")
    if temp_correction < 1.0:
        raise ValueError("Temperature correction must be >= 1.0")
    if max_dc_voltage <= 0:
        raise ValueError("Max DC voltage must be positive")

    voc_cold = panels_series * panel_voc * temp_correction
    within_limit = voc_cold <= max_dc_voltage

    result: dict = {
        "voc_cold": round(voc_cold, 1),
        "within_limit": within_limit,
    }

    if not within_limit:
        result["warning"] = (
            f"String Voc {voc_cold:.0f}V exceeds max DC voltage {max_dc_voltage:.0f}V — "
            "reduce panels in series"
        )

    return result


def mppt_check(
    panels_series: int,
    panel_vmp: float = 37.0,
    mppt_min: float = 100.0,
    mppt_max: float = 500.0,
) -> dict:
    """Check if string Vmp is within inverter MPPT range.

    Formula:
        vmp_string = panels_series × panel_vmp

    Args:
        panels_series: Number of panels in series. Must be >= 1.
        panel_vmp: Panel maximum power voltage in V. Default 37.0.
            Must be positive.
        mppt_min: MPPT minimum voltage in V. Default 100.0. Must be positive.
        mppt_max: MPPT maximum voltage in V. Default 500.0. Must be positive.

    Returns:
        Dict with keys:
        - vmp_string: String Vmp in V
        - within_range: True if mppt_min <= vmp_string <= mppt_max
        - warning: Warning if outside range

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ
    """
    if panels_series < 1:
        raise ValueError("Panels in series must be >= 1")
    if panel_vmp <= 0:
        raise ValueError("Panel Vmp must be positive")
    if mppt_min <= 0:
        raise ValueError("MPPT min voltage must be positive")
    if mppt_max <= mppt_min:
        raise ValueError("MPPT max must be greater than MPPT min")

    vmp_string = panels_series * panel_vmp
    within_range = mppt_min <= vmp_string <= mppt_max

    result: dict = {
        "vmp_string": round(vmp_string, 1),
        "within_range": within_range,
    }

    if not within_range:
        if vmp_string < mppt_min:
            result["warning"] = (
                f"String Vmp {vmp_string:.0f}V below MPPT min {mppt_min:.0f}V — "
                "increase panels in series"
            )
        else:
            result["warning"] = (
                f"String Vmp {vmp_string:.0f}V exceeds MPPT max {mppt_max:.0f}V — "
                "reduce panels in series"
            )

    return result


def dc_voltage_drop(
    current_a: float,
    length_m: float,
    wire_size_mm2: float,
    system_voltage_v: float = 0.0,
) -> dict:
    """Calculate DC voltage drop for solar array wiring.

    Formula:
        VD = 2 × I × L × ρ / A
        Where ρ = 0.01724 Ω·mm²/m (copper at 20°C), A = wire cross-section

    Args:
        current_a: DC current in amperes. Must be non-negative.
        length_m: One-way cable length in meters. Must be non-negative.
        wire_size_mm2: Wire cross-section in mm². Must be positive.
        system_voltage_v: DC system voltage in volts for percentage calculation.
            Default 0.0 (skip % calculation). Must be non-negative.
            For solar strings, use Voc_string = panels_series × panel_voc.

    Returns:
        Dict with keys:
        - vd_v: Voltage drop in V
        - vd_pct: Voltage drop as percentage (0.0 if system_voltage_v is 0)
        - system_voltage_v: System voltage used for % calc
        - warning: Warning if VD exceeds 3%

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ, มอก. 11
    """
    if current_a < 0:
        raise ValueError("Current must be non-negative")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if wire_size_mm2 <= 0:
        raise ValueError("Wire size must be positive")
    if system_voltage_v < 0:
        raise ValueError("System voltage must be non-negative")

    # DC resistance for copper: R = ρ × L / A
    # Using ρ = 0.01724 Ω·mm²/m at 20°C (copper)
    # Then multiply by 2 for round-trip
    rho_copper = 0.01724  # Ω·mm²/m
    r_total = 2.0 * length_m * rho_copper / wire_size_mm2
    vd_v = current_a * r_total

    # Calculate percentage if system voltage provided
    vd_pct = 0.0
    if system_voltage_v > 0:
        vd_pct = (vd_v / system_voltage_v) * 100.0

    result: dict = {
        "vd_v": round(vd_v, 3),
        "vd_pct": round(vd_pct, 2),
        "system_voltage_v": system_voltage_v,
    }

    # Warn if VD > 3% of system voltage
    if vd_pct > 3.0 and system_voltage_v > 0:
        result["warning"] = (
            f"DC voltage drop {vd_pct:.1f}% ({vd_v:.2f}V) exceeds 3% limit — "
            "upsizing cable recommended per DEDE guidelines"
        )
    elif vd_v > 0.5 and system_voltage_v == 0:
        result["warning"] = (
            f"DC voltage drop {vd_v:.2f}V detected — "
            "provide system_voltage_v for percentage check"
        )

    return result


def solar_structural_load(
    panel_count: int,
    panel_weight_kg: float = 22.0,
    rail_weight_kg: float = 50.0,
    roof_area_m2: float = 30.0,
) -> dict:
    """Calculate additional structural load from solar panels.

    Delegates to civil.solar_roof_load internally.

    Args:
        panel_count: Number of solar panels. Must be non-negative.
        panel_weight_kg: Weight per panel in kg. Default 22.0.
        rail_weight_kg: Total rail/mounting weight in kg. Default 50.0.
        roof_area_m2: Roof area in m². Default 30.0. Must be positive.

    Returns:
        Dict with keys from civil.solar_roof_load.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: DEDE คู่มือออกแบบ / วสท. 1008-38 §4.4
    """
    return _civil_solar_roof_load(
        panel_count=panel_count,
        panel_weight_kg=panel_weight_kg,
        rail_weight_kg=rail_weight_kg,
        roof_area_m2=roof_area_m2,
    )
