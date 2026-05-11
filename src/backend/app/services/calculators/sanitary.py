"""
Sanitary / Plumbing Calculator
===============================
Water supply and drainage calculations for Thai residential buildings.

Formulas from SCAFFOLD Formula Registry §5 + defaults from BRIEF_MODE_DEFAULTS.
อ้างอิง: วสท. มาตรฐานประปา
"""

from __future__ import annotations

import logging
import math

logger = logging.getLogger("scaffold.calculators.sanitary")

# ── Standard Tank Sizes (L) ─────────────────────────────────────────────────
TANK_SIZES_L: list[int] = [500, 1000, 1500, 2000, 3000, 5000]

# ── WSFU Table ──────────────────────────────────────────────────────────────
# Water Supply Fixture Units (WSFU) per Thai standard
WSFU_TABLE: dict[str, float] = {
    "water_closet": 4.0,
    "lavatory": 1.0,
    "shower": 2.0,
    "bathtub": 2.0,
    "kitchen_sink": 1.5,
    "washing_machine": 1.5,
    "hose_bibb": 2.5,
    "floor_drain": 0.0,
}

# ── DFU Table ───────────────────────────────────────────────────────────────
# Drainage Fixture Units (DFU) per Thai standard
DFU_TABLE: dict[str, float] = {
    "water_closet": 6.0,
    "lavatory": 1.0,
    "shower": 2.0,
    "bathtub": 2.0,
    "kitchen_sink": 2.0,
    "floor_drain": 0.0,
    "washing_machine": 2.0,
}


def daily_water_demand(
    occupants: int,
    demand_l_per_person_day: float = 200.0,
    special_demand_l: float = 0.0,
) -> float:
    """Calculate daily water demand.

    Formula:
        Q_day = occupants × demand + special (L/day)

    Args:
        occupants: Number of occupants. Must be positive.
        demand_l_per_person_day: Demand per person per day in L. Default 200.0.
            Must be positive.
        special_demand_l: Special/additional demand in L/day. Default 0.0.
            Must be non-negative.

    Returns:
        Daily water demand in liters.

    Raises:
        ValueError: If occupants or demand per person is not positive.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if occupants <= 0:
        raise ValueError("Occupants must be positive")
    if demand_l_per_person_day <= 0:
        raise ValueError("Demand per person must be positive")
    if special_demand_l < 0:
        raise ValueError("Special demand must be non-negative")

    return occupants * demand_l_per_person_day + special_demand_l


def water_tank_size(
    daily_demand_l: float,
    reserve_days: float = 1.0,
    safety_factor: float = 1.2,
) -> dict:
    """Calculate required water tank size.

    Formula:
        volume_l = daily_demand × reserve_days × safety_factor

    Args:
        daily_demand_l: Daily water demand in L. Must be positive.
        reserve_days: Number of days of reserve. Default 1.0. Must be positive.
        safety_factor: Safety factor. Default 1.2. Must be >= 1.0.

    Returns:
        Dict with keys:
        - volume_l: Calculated volume in L
        - recommended_tank_l: Rounded up to nearest standard tank size in L
        - reserve_days: Reserve days used

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if daily_demand_l <= 0:
        raise ValueError("Daily demand must be positive")
    if reserve_days <= 0:
        raise ValueError("Reserve days must be positive")
    if safety_factor < 1.0:
        raise ValueError("Safety factor must be >= 1.0")

    volume_l = daily_demand_l * reserve_days * safety_factor

    # Round up to nearest standard tank size
    recommended = TANK_SIZES_L[-1]  # default to largest
    for size in TANK_SIZES_L:
        if size >= volume_l:
            recommended = size
            break

    return {
        "volume_l": round(volume_l, 0),
        "recommended_tank_l": recommended,
        "reserve_days": reserve_days,
    }


def wsfu_total(fixtures: list[dict]) -> dict:
    """Calculate total WSFU and estimate peak flow.

    Formula:
        total_wsfu = Σ(fixture_wsfu × quantity)

    Peak flow estimation (Hunter's curve simplified):
        If total_wsfu <= 10:   peak_lpm ≈ total_wsfu × 3.0
        If total_wsfu <= 100:  peak_lpm ≈ total_wsfu × 1.5 + 15.0
        If total_wsfu > 100:   peak_lpm ≈ total_wsfu × 0.8 + 85.0

    Args:
        fixtures: List of fixture dicts with keys:
            - fixture: str, key from WSFU_TABLE
            - quantity: int, number of fixtures (must be >= 1)

    Returns:
        Dict with keys:
        - total_wsfu: Sum of WSFU values
        - peak_flow_lpm: Estimated peak flow in L/min
        - fixture_count: Number of fixture entries

    Raises:
        ValueError: If fixtures list is empty or contains invalid data.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if not fixtures:
        raise ValueError("Fixtures list must not be empty")

    total_wsfu = 0.0
    for i, f in enumerate(fixtures):
        fixture_name = f.get("fixture", "")
        quantity = f.get("quantity", 0)
        if fixture_name not in WSFU_TABLE:
            raise ValueError(f"Unknown fixture '{fixture_name}' at index {i}")
        if quantity < 1:
            raise ValueError(f"Quantity must be >= 1 at index {i}, got {quantity}")
        total_wsfu += WSFU_TABLE[fixture_name] * quantity

    # Simplified Hunter's curve for peak flow estimation
    if total_wsfu <= 10.0:
        peak_flow_lpm = total_wsfu * 3.0
    elif total_wsfu <= 100.0:
        peak_flow_lpm = total_wsfu * 1.5 + 15.0
    else:
        peak_flow_lpm = total_wsfu * 0.8 + 85.0

    return {
        "total_wsfu": round(total_wsfu, 1),
        "peak_flow_lpm": round(peak_flow_lpm, 1),
        "fixture_count": len(fixtures),
    }


def pipe_velocity(flow_rate_lpm: float, pipe_diameter_mm: float) -> float:
    """Calculate water velocity in a pipe.

    Formula:
        v = Q / A (m/s)
        Where Q is in m³/s, A is in m²

    Args:
        flow_rate_lpm: Flow rate in L/min. Must be non-negative.
        pipe_diameter_mm: Pipe internal diameter in mm. Must be positive.

    Returns:
        Velocity in m/s.

    Raises:
        ValueError: If flow rate is negative or diameter is not positive.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if flow_rate_lpm < 0:
        raise ValueError("Flow rate must be non-negative")
    if pipe_diameter_mm <= 0:
        raise ValueError("Pipe diameter must be positive")

    # Convert L/min to m³/s
    q_m3_s = flow_rate_lpm / 60000.0
    # Pipe area in m²
    radius_m = (pipe_diameter_mm / 1000.0) / 2.0
    area_m2 = math.pi * radius_m * radius_m

    if area_m2 == 0:
        return 0.0
    return q_m3_s / area_m2


def hazen_williamns_head_loss(
    flow_lpm: float,
    pipe_diameter_mm: float,
    length_m: float,
    c_factor: float = 140.0,
) -> float:
    """Calculate head loss using Hazen-Williams formula.

    Formula:
        hf = 10.67 × L × Q^1.852 / (C^1.852 × d^4.87)
        Where Q in m³/s, d in m

    Args:
        flow_lpm: Flow rate in L/min. Must be non-negative.
        pipe_diameter_mm: Pipe internal diameter in mm. Must be positive.
        length_m: Pipe length in meters. Must be non-negative.
        c_factor: Hazen-Williams coefficient. Default 140.0 (PVC).
            Must be positive. Typical: PVC=140, steel=120, HDPE=150.

    Returns:
        Head loss in meters.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if flow_lpm < 0:
        raise ValueError("Flow rate must be non-negative")
    if pipe_diameter_mm <= 0:
        raise ValueError("Pipe diameter must be positive")
    if length_m < 0:
        raise ValueError("Length must be non-negative")
    if c_factor <= 0:
        raise ValueError("C-factor must be positive")

    if flow_lpm == 0 or length_m == 0:
        return 0.0

    # Convert to m³/s
    q_m3_s = flow_lpm / 60000.0
    # Convert diameter to m
    d_m = pipe_diameter_mm / 1000.0

    hf: float = (
        10.67
        * length_m
        * (q_m3_s ** 1.852)
        / ((c_factor ** 1.852) * (d_m ** 4.87))
    )
    return hf


def pump_total_head(
    h_static_m: float, h_friction_m: float, h_residual_m: float = 3.0
) -> float:
    """Calculate pump total head.

    Formula:
        H_total = H_static + H_friction + H_residual

    Args:
        h_static_m: Static head (vertical lift) in meters. Must be non-negative.
        h_friction_m: Friction head loss in meters. Must be non-negative.
        h_residual_m: Residual pressure head in meters. Default 3.0.
            Must be non-negative.

    Returns:
        Total pump head in meters.

    Raises:
        ValueError: If any head component is negative.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if h_static_m < 0:
        raise ValueError("Static head must be non-negative")
    if h_friction_m < 0:
        raise ValueError("Friction head must be non-negative")
    if h_residual_m < 0:
        raise ValueError("Residual head must be non-negative")

    return h_static_m + h_friction_m + h_residual_m


def pump_power(
    flow_m3_s: float, head_m: float, efficiency: float = 0.65
) -> float:
    """Calculate pump power requirement.

    Formula:
        P = ρ × g × Q × H / η (W)
        Where ρ = 1000 kg/m³ (water), g = 9.81 m/s²

    Args:
        flow_m3_s: Flow rate in m³/s. Must be non-negative.
        head_m: Total pump head in meters. Must be non-negative.
        efficiency: Pump efficiency. Default 0.65 (65%). Must be in (0, 1).

    Returns:
        Pump power in watts.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if flow_m3_s < 0:
        raise ValueError("Flow rate must be non-negative")
    if head_m < 0:
        raise ValueError("Head must be non-negative")
    if efficiency <= 0 or efficiency >= 1:
        raise ValueError("Efficiency must be in (0, 1)")

    rho = 1000.0  # kg/m³ (water)
    g = 9.81  # m/s²
    return rho * g * flow_m3_s * head_m / efficiency


def dfu_total(fixtures: list[dict]) -> float:
    """Calculate total Drainage Fixture Units (DFU).

    Formula:
        total_dfu = Σ(fixture_dfu × quantity)

    Args:
        fixtures: List of fixture dicts with keys:
            - fixture: str, key from DFU_TABLE
            - quantity: int, number of fixtures (must be >= 1)

    Returns:
        Total DFU value.

    Raises:
        ValueError: If fixtures list is empty or contains invalid data.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if not fixtures:
        raise ValueError("Fixtures list must not be empty")

    total = 0.0
    for i, f in enumerate(fixtures):
        fixture_name = f.get("fixture", "")
        quantity = f.get("quantity", 0)
        if fixture_name not in DFU_TABLE:
            raise ValueError(f"Unknown fixture '{fixture_name}' at index {i}")
        if quantity < 1:
            raise ValueError(f"Quantity must be >= 1 at index {i}, got {quantity}")
        total += DFU_TABLE[fixture_name] * quantity

    return total


def drainage_slope(
    vertical_drop_m: float,
    horizontal_length_m: float,
    min_slope: float = 0.02,
) -> dict:
    """Calculate drainage pipe slope and check against minimum.

    Formula:
        actual_slope = vertical_drop / horizontal_length

    Args:
        vertical_drop_m: Vertical drop in meters. Must be non-negative.
        horizontal_length_m: Horizontal pipe length in meters. Must be positive.
        min_slope: Minimum acceptable slope. Default 0.02 (2%).
            Must be positive.

    Returns:
        Dict with keys:
        - actual_slope: Calculated slope (unitless)
        - actual_pct: Slope as percentage
        - min_slope: Minimum required slope
        - within_limit: True if actual >= minimum

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if vertical_drop_m < 0:
        raise ValueError("Vertical drop must be non-negative")
    if horizontal_length_m <= 0:
        raise ValueError("Horizontal length must be positive")
    if min_slope <= 0:
        raise ValueError("Minimum slope must be positive")

    actual_slope = vertical_drop_m / horizontal_length_m
    return {
        "actual_slope": round(actual_slope, 4),
        "actual_pct": round(actual_slope * 100.0, 2),
        "min_slope": min_slope,
        "min_slope_pct": round(min_slope * 100.0, 2),
        "within_limit": actual_slope >= min_slope,
    }


def septic_tank_size(
    daily_demand_l: float,
    retention_days: float = 1.5,
    sludge_allowance_l: float = 200.0,
) -> dict:
    """Calculate required septic tank volume.

    Formula:
        V = Q_day × retention + sludge (L)

    Args:
        daily_demand_l: Daily water demand in L. Must be positive.
        retention_days: Retention time in days. Default 1.5. Must be positive.
        sludge_allowance_l: Sludge allowance in L. Default 200.0.
            Must be non-negative.

    Returns:
        Dict with keys:
        - volume_l: Calculated volume in L
        - recommended_size_l: Rounded up to nearest standard tank size in L

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if daily_demand_l <= 0:
        raise ValueError("Daily demand must be positive")
    if retention_days <= 0:
        raise ValueError("Retention days must be positive")
    if sludge_allowance_l < 0:
        raise ValueError("Sludge allowance must be non-negative")

    volume_l = daily_demand_l * retention_days + sludge_allowance_l

    # Round up to nearest standard tank size
    recommended = TANK_SIZES_L[-1]
    for size in TANK_SIZES_L:
        if size >= volume_l:
            recommended = size
            break

    return {
        "volume_l": round(volume_l, 0),
        "recommended_size_l": recommended,
    }


def grease_trap_size(
    flow_lpm: float, retention_min: float = 2.0, factor: float = 1.5
) -> float:
    """Calculate grease trap size.

    Formula:
        V = Q × retention × factor (L)

    Args:
        flow_lpm: Flow rate in L/min. Must be non-negative.
        retention_min: Retention time in minutes. Default 2.0. Must be positive.
        factor: Safety factor. Default 1.5. Must be >= 1.0.

    Returns:
        Grease trap volume in liters.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if flow_lpm < 0:
        raise ValueError("Flow rate must be non-negative")
    if retention_min <= 0:
        raise ValueError("Retention time must be positive")
    if factor < 1.0:
        raise ValueError("Safety factor must be >= 1.0")

    return flow_lpm * retention_min * factor


def rainwater_flow(
    rainfall_intensity_mm_h: float,
    catchment_area_m2: float,
    runoff_coeff: float = 0.8,
) -> float:
    """Calculate rainwater runoff flow rate.

    Formula:
        Q = intensity × area × coeff (L/min)
        Where intensity in mm/h, area in m²

    Args:
        rainfall_intensity_mm_h: Rainfall intensity in mm/h. Must be non-negative.
        catchment_area_m2: Catchment (roof) area in m². Must be non-negative.
        runoff_coeff: Runoff coefficient. Default 0.8. Must be in (0, 1].

    Returns:
        Runoff flow rate in L/min.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. มาตรฐานประปา
    """
    if rainfall_intensity_mm_h < 0:
        raise ValueError("Rainfall intensity must be non-negative")
    if catchment_area_m2 < 0:
        raise ValueError("Catchment area must be non-negative")
    if runoff_coeff <= 0 or runoff_coeff > 1:
        raise ValueError("Runoff coefficient must be in (0, 1]")

    # Convert: (mm/h) × (m²) × coeff → L/min
    # 1 mm/h over 1 m² = 1 L/h per m² = 1/60 L/min
    q_l_per_min = (rainfall_intensity_mm_h * catchment_area_m2 * runoff_coeff) / 60.0
    return q_l_per_min


def manning_flow(
    channel_slope: float,
    hydraulic_radius_m: float,
    roughness_n: float = 0.013,
    channel_width_m: float = 0.1,
    channel_depth_m: float = 0.1,
) -> dict:
    """Calculate open-channel flow using Manning's equation.

    Formula (วสท. §5.10):
        V = (1/n) × R^(2/3) × S^(1/2)
        Q = V × A

    Where:
        V = velocity (m/s)
        n = Manning roughness coefficient
        R = hydraulic radius (m)
        S = channel slope (m/m)
        A = cross-sectional area (m²) = width × depth
        Q = flow rate (m³/s)

    Froude number:
        Fr = V / sqrt(g × D_hydraulic)
    Where:
        D_hydraulic = hydraulic depth = A / top_width
        For rectangular channels: top_width = channel_width
        So D_hydraulic = (width × depth) / width = depth
        g = 9.81 m/s²

    Args:
        channel_slope: Channel slope in m/m (e.g., 0.02 = 2%).
            Must be non-negative.
        hydraulic_radius_m: Hydraulic radius R in meters. Must be positive.
        roughness_n: Manning roughness coefficient. Default 0.013 (concrete).
            Must be positive. Typical: PVC=0.009, concrete=0.013,
            cast_iron=0.013, HDPE=0.010, brick=0.015.
        channel_width_m: Channel width in meters. Default 0.1.
            Must be positive. Used for cross-section area.
        channel_depth_m: Channel depth (water depth) in meters. Default 0.1.
            Must be positive. Used for cross-section area.

    Returns:
        Dict with keys:
        - velocity_m_s: Flow velocity in m/s
        - flow_m3_s: Flow rate in m³/s
        - flow_lpm: Flow rate in L/min
        - channel_slope: Slope used
        - roughness_n: Manning's n used
        - froude_number: Froude number (Fr)
        - flow_regime: "subcritical" (Fr<1), "critical" (Fr=1),
          or "supercritical" (Fr>1)

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. §5.10 (Manning's equation for drainage)
    """
    if channel_slope < 0:
        raise ValueError(
            f"Channel slope must be non-negative, got {channel_slope}"
        )
    if hydraulic_radius_m <= 0:
        raise ValueError(
            f"Hydraulic radius must be positive, got {hydraulic_radius_m}"
        )
    if roughness_n <= 0:
        raise ValueError(
            f"Roughness coefficient must be positive, got {roughness_n}"
        )
    if channel_width_m <= 0:
        raise ValueError(
            f"Channel width must be positive, got {channel_width_m}"
        )
    if channel_depth_m <= 0:
        raise ValueError(
            f"Channel depth must be positive, got {channel_depth_m}"
        )

    # Manning's velocity
    velocity = (1.0 / roughness_n) * (hydraulic_radius_m ** (2.0 / 3.0)) * (channel_slope ** 0.5)

    # Cross-sectional area (rectangular)
    area_m2 = channel_width_m * channel_depth_m

    # Flow rate
    flow_m3_s = velocity * area_m2
    flow_lpm = flow_m3_s * 60000.0  # m³/s → L/min

    # Froude number
    g = 9.81  # m/s²
    d_hydraulic = channel_depth_m  # for rectangular channel, D = depth
    if d_hydraulic > 0:
        froude = velocity / math.sqrt(g * d_hydraulic)
    else:
        froude = 0.0

    # Flow regime classification
    if froude < 0.99:
        regime = "subcritical"
    elif froude > 1.01:
        regime = "supercritical"
    else:
        regime = "critical"

    return {
        "velocity_m_s": round(velocity, 3),
        "flow_m3_s": round(flow_m3_s, 6),
        "flow_lpm": round(flow_lpm, 2),
        "channel_slope": channel_slope,
        "roughness_n": roughness_n,
        "froude_number": round(froude, 3),
        "flow_regime": regime,
    }
