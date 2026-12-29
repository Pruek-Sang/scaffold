"""
Sanitary / Plumbing Calculator
===============================
Residential water-supply and drainage calculations.

Formulas from SCAFFOLD Formula Registry §5 + defaults from BRIEF_MODE_DEFAULTS.
อ้างอิง: วสท. มาตรฐานประปา
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from typing import Any

logger = logging.getLogger("scaffold.calculators.sanitary")

# ── Standard Tank Sizes (L) ─────────────────────────────────────────────────
TANK_SIZES_L: list[int] = [500, 1000, 1500, 2000, 3000, 5000]

# ── WSFU Table ──────────────────────────────────────────────────────────────
# Private-use WSFU baseline from the versioned profile declared below.
WSFU_TABLE: dict[str, float] = {
    "water_closet": 2.5,
    "lavatory": 1.0,
    "shower": 2.0,
    "bathtub": 4.0,
    "kitchen_sink": 1.5,
    "washing_machine": 4.0,
    "dishwasher": 1.5,
    "hose_bibb": 2.5,
    "floor_drain": 0.0,
}

# ── DFU Table ───────────────────────────────────────────────────────────────
# Private-use DFU baseline from the versioned profile declared below.
DFU_TABLE: dict[str, float] = {
    "water_closet": 3.0,
    "lavatory": 1.0,
    "shower": 2.0,
    "bathtub": 2.0,
    "kitchen_sink": 2.0,
    "floor_drain": 2.0,
    "washing_machine": 3.0,
    "dishwasher": 2.0,
}

WSFU_PROFILE_ID = "CPC-2016-T610.3-private/1"
DFU_PROFILE_ID = "CPC-2016-T702.1-private/1"
WSFU_DEMAND_PROFILE_ID = "FRC-2017-P2903.6(1)-flush-tank/1"


# Interior Ministry notice on the septic part and treatment part of a detached house, Royal Gazette
# 30 August 2567, table 1. People up to, total, septic part and anaerobic filter in litres of working volume.
HOUSEHOLD_TANK_RULE = "https://download.asa.or.th/03media/04law/cba/ma/ma67-02.pdf"
HOUSEHOLD_TANK_MINIMUM_L: tuple[tuple[int, int, int, int], ...] = (
    (4, 1300, 1000, 300), (5, 1670, 1300, 370), (6, 1950, 1500, 450), (10, 3250, 2500, 750), (15, 4800, 3700, 1100),
    (20, 6500, 5000, 1500), (25, 7900, 6000, 1900), (30, 9300, 7000, 2300), (35, 10600, 8000, 2600),
    (40, 12000, 9000, 3000), (45, 13400, 10000, 3400), (50, 14800, 11000, 3800), (55, 16000, 11900, 4100),
    (60, 17300, 12800, 4500), (70, 19900, 14600, 5300), (80, 22400, 16400, 6000), (90, 25000, 18200, 6800),
    (100, 27500, 20000, 7500), (110, 30000, 21700, 8300), (120, 32500, 23500, 9000),
    (130, 35100, 25300, 9800), (140, 37500, 27000, 10500), (150, 40100, 28800, 11300),
    (160, 42500, 30500, 12000), (170, 45100, 32300, 12800), (180, 47500, 34000, 13500),
    (190, 50100, 35800, 14300), (200, 52500, 37500, 15000),
)
# Single treatment tanks above the storage range, from the OBEC price list.
LARGE_TREATMENT_TANKS_L = (3000, 4000, 5000, 6000)


def household_tank_minimum(occupants: float) -> tuple[int, int, int] | None:
    """Total, septic and filter volumes of the notice, or None above the 200 people covered by table 1."""
    if not math.isfinite(occupants) or occupants <= 0:
        raise ValueError("Occupants must be positive")
    return next((row[1:] for row in HOUSEHOLD_TANK_MINIMUM_L if occupants <= row[0]), None)


def _select_standard_tank_bank(required_volume_l: float) -> dict[str, Any]:
    """Select a sufficient combination of catalog tank sizes.

    The catalog contains single-tank sizes only. A required volume above the
    largest entry must therefore become a tank bank, never an undersized
    largest-single-tank fallback. Selection minimizes total installed capacity
    first, then tank count, with larger units preferred for deterministic output.
    """
    if not math.isfinite(required_volume_l) or required_volume_l <= 0:
        raise ValueError("Required tank volume must be a finite positive value")

    sizes = sorted({int(size) for size in TANK_SIZES_L if int(size) > 0})
    if not sizes:
        raise ValueError("Standard tank size catalog must not be empty")

    increment = sizes[0]
    target = int(math.ceil(required_volume_l / increment) * increment)
    best: dict[int, list[int]] = {0: []}
    for capacity in range(increment, target + 1, increment):
        candidates: list[list[int]] = []
        for size in sizes:
            previous = capacity - size
            if previous < 0 or previous not in best:
                continue
            candidates.append(sorted([*best[previous], size], reverse=True))
        if candidates:
            best[capacity] = min(
                candidates,
                key=lambda units: (len(units), tuple(-unit for unit in units)),
            )

    units = best.get(target)
    if not units:
        raise ValueError(
            f"Standard tank catalog cannot satisfy {required_volume_l:g} L"
        )

    installed_capacity = sum(units)
    return {
        "installed_capacity_l": installed_capacity,
        "tank_unit_sizes_l": units,
        "tank_count": len(units),
        "selection_status": (
            "standard_single_tank" if len(units) == 1 else "standard_tank_bank"
        ),
        "selection_method": "minimum_capacity_then_count",
    }

# WSFU to GPM for predominantly flush-tank systems. Lookup rounds up to
# the next tabulated load instead of inventing an interpolation curve.
WSFU_TO_GPM_FLUSH_TANK: dict[float, float] = {
    1: 3.0,
    2: 5.0,
    3: 6.5,
    4: 8.0,
    5: 9.4,
    6: 10.7,
    7: 11.8,
    8: 12.8,
    9: 13.7,
    10: 14.6,
    11: 15.4,
    12: 16.0,
    13: 16.5,
    14: 17.0,
    15: 17.5,
    16: 18.0,
    17: 18.4,
    18: 18.8,
    19: 19.2,
    20: 19.6,
    25: 21.5,
    30: 23.3,
    35: 24.9,
    40: 26.3,
    45: 27.7,
    50: 29.1,
}


def _profile_checksum(payload: dict[Any, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validated_fixture_unit_table(
    raw_table: dict[Any, Any] | None,
    *,
    fallback: dict[str, float],
    table_name: str,
) -> dict[str, float]:
    selected = fallback if raw_table is None else raw_table
    if not isinstance(selected, dict) or not selected:
        raise ValueError(f"{table_name} must not be empty")

    missing = sorted(set(fallback) - {str(key) for key in selected})
    if missing:
        raise ValueError(
            f"{table_name} missing required fixtures: {', '.join(missing)}"
        )

    normalized: dict[str, float] = {}
    for raw_fixture, raw_value in selected.items():
        fixture = str(raw_fixture).strip()
        if not fixture:
            raise ValueError(f"{table_name} contains an empty fixture name")
        try:
            value = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"{table_name}[{fixture!r}] must be numeric"
            ) from exc
        if not math.isfinite(value):
            raise ValueError(f"{table_name}[{fixture!r}] must be finite")
        if value < 0:
            raise ValueError(f"{table_name}[{fixture!r}] must be non-negative")
        normalized[fixture] = value
    return normalized


def _validated_demand_curve(
    raw_curve: dict[Any, Any] | None,
) -> dict[float, float]:
    selected = WSFU_TO_GPM_FLUSH_TANK if raw_curve is None else raw_curve
    if not isinstance(selected, dict) or not selected:
        raise ValueError("WSFU demand curve must not be empty")

    normalized: dict[float, float] = {}
    for raw_load, raw_flow in selected.items():
        try:
            load = float(raw_load)
            flow = float(raw_flow)
        except (TypeError, ValueError) as exc:
            raise ValueError("WSFU demand curve keys and values must be numeric") from exc
        if not math.isfinite(load) or not math.isfinite(flow):
            raise ValueError("WSFU demand curve keys and values must be finite")
        if load <= 0 or flow <= 0:
            raise ValueError("WSFU demand curve keys and values must be positive")
        normalized[load] = flow

    ordered = sorted(normalized.items())
    for (_, previous_flow), (_, current_flow) in zip(ordered, ordered[1:]):
        if current_flow < previous_flow:
            raise ValueError("WSFU demand curve flow must be non-decreasing")
    return dict(ordered)


def resolve_sanitary_profiles(rules: dict[str, Any] | None) -> dict[str, Any]:
    """Resolve and fingerprint the exact fixture/demand tables used by a run."""
    selected_rules = rules if isinstance(rules, dict) else {}
    wsfu_table = _validated_fixture_unit_table(
        selected_rules.get("wsfu_fixture_units"),
        fallback=WSFU_TABLE,
        table_name="WSFU fixture-unit table",
    )
    dfu_table = _validated_fixture_unit_table(
        selected_rules.get("dfu_fixture_units"),
        fallback=DFU_TABLE,
        table_name="DFU fixture-unit table",
    )
    demand_curve = _validated_demand_curve(
        selected_rules.get("wsfu_demand_curve_gpm")
    )

    wsfu_profile_id = str(
        selected_rules.get("wsfu_fixture_profile_id") or WSFU_PROFILE_ID
    )
    dfu_profile_id = str(
        selected_rules.get("dfu_fixture_profile_id") or DFU_PROFILE_ID
    )
    demand_profile_id = str(
        selected_rules.get("wsfu_demand_profile_id") or WSFU_DEMAND_PROFILE_ID
    )
    wsfu_checksum = _profile_checksum(wsfu_table)
    dfu_checksum = _profile_checksum(dfu_table)
    demand_checksum = _profile_checksum(demand_curve)

    return {
        "wsfu_fixture_units": wsfu_table,
        "dfu_fixture_units": dfu_table,
        "wsfu_demand_curve_gpm": demand_curve,
        "wsfu_fixture_profile_id": wsfu_profile_id,
        "dfu_fixture_profile_id": dfu_profile_id,
        "wsfu_demand_profile_id": demand_profile_id,
        "wsfu_fixture_checksum": wsfu_checksum,
        "dfu_fixture_checksum": dfu_checksum,
        "wsfu_demand_checksum": demand_checksum,
        "wsfu_fixture_resolved_id": f"{wsfu_profile_id}#sha256:{wsfu_checksum[:16]}",
        "dfu_fixture_resolved_id": f"{dfu_profile_id}#sha256:{dfu_checksum[:16]}",
        "wsfu_demand_resolved_id": f"{demand_profile_id}#sha256:{demand_checksum[:16]}",
        "jurisdiction_override_present": any(
            key in selected_rules
            for key in (
                "wsfu_fixture_units",
                "dfu_fixture_units",
                "wsfu_demand_curve_gpm",
            )
        ),
        "jurisdiction_override_complete": all(
            key in selected_rules
            for key in (
                "wsfu_fixture_units",
                "dfu_fixture_units",
                "wsfu_demand_curve_gpm",
            )
        ),
    }


def _whole_fixture_quantity(raw_quantity: Any, *, index: int) -> int:
    try:
        quantity = float(raw_quantity)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Quantity must be a finite whole number at index {index}"
        ) from exc
    if not math.isfinite(quantity) or quantity < 1 or not quantity.is_integer():
        raise ValueError(
            f"Quantity must be a finite whole number >= 1 at index {index}, "
            f"got {raw_quantity}"
        )
    return int(quantity)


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

    selection = _select_standard_tank_bank(volume_l)

    return {
        "volume_l": round(volume_l, 0),
        "recommended_tank_l": selection["installed_capacity_l"],
        "tank_unit_sizes_l": selection["tank_unit_sizes_l"],
        "tank_count": selection["tank_count"],
        "selection_status": selection["selection_status"],
        "selection_method": selection["selection_method"],
        "reserve_days": reserve_days,
        "safety_factor": safety_factor,
    }


def wsfu_total(
    fixtures: list[dict],
    *,
    fixture_unit_table: dict[str, float] | None = None,
    demand_curve_gpm: dict[float, float] | None = None,
    fixture_profile_id: str = WSFU_PROFILE_ID,
    demand_profile_id: str = WSFU_DEMAND_PROFILE_ID,
) -> dict:
    """Aggregate WSFU and convert it through a versioned demand table.

    Formula:
        total_wsfu = Σ(fixture_wsfu × quantity)

    Demand conversion uses a conservative ceiling lookup from the selected
    StandardProfile table. The legacy approximations below are documentation
    of the removed behavior only and are not executed:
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

    unit_table = _validated_fixture_unit_table(
        fixture_unit_table,
        fallback=WSFU_TABLE,
        table_name="WSFU fixture-unit table",
    )
    curve = _validated_demand_curve(demand_curve_gpm)
    total_wsfu = 0.0
    fixture_count = 0
    for i, f in enumerate(fixtures):
        fixture_name = f.get("fixture", "")
        quantity = _whole_fixture_quantity(f.get("quantity", 0), index=i)
        if fixture_name not in unit_table:
            raise ValueError(f"Unknown fixture '{fixture_name}' at index {i}")
        total_wsfu += float(unit_table[fixture_name]) * quantity
        fixture_count += quantity

    normalised_curve = sorted(curve.items())
    demand_gpm = next(
        (gpm for load, gpm in normalised_curve if load >= total_wsfu),
        None,
    )
    if demand_gpm is None:
        raise ValueError(
            f"Total WSFU {total_wsfu:g} exceeds demand profile "
            f"{demand_profile_id!r}; provide a governing StandardProfile table"
        )
    peak_flow_lpm = demand_gpm * 3.785411784

    return {
        "total_wsfu": round(total_wsfu, 1),
        "peak_flow_lpm": round(peak_flow_lpm, 1),
        "calculation_peak_flow_lpm": peak_flow_lpm,
        "peak_flow_gpm": round(demand_gpm, 2),
        "fixture_count": fixture_count,
        "fixture_profile_id": fixture_profile_id,
        "demand_profile_id": demand_profile_id,
        "demand_lookup_method": "ceiling_table",
        "flow_conversion": "L/min = US_gpm * 3.785411784",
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


def dfu_total(
    fixtures: list[dict],
    *,
    fixture_unit_table: dict[str, float] | None = None,
) -> float:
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

    unit_table = _validated_fixture_unit_table(
        fixture_unit_table,
        fallback=DFU_TABLE,
        table_name="DFU fixture-unit table",
    )
    total = 0.0
    for i, f in enumerate(fixtures):
        fixture_name = f.get("fixture", "")
        quantity = _whole_fixture_quantity(f.get("quantity", 0), index=i)
        if fixture_name not in unit_table:
            raise ValueError(f"Unknown fixture '{fixture_name}' at index {i}")
        total += float(unit_table[fixture_name]) * quantity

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
    occupants: float | None = None,
) -> dict:
    """Calculate required septic tank volume.

    Formula:
        V = Q_day × retention + sludge (L)

    Args:
        daily_demand_l: Daily water demand in L. Must be positive.
        retention_days: Retention time in days. Default 1.5. Must be positive.
        sludge_allowance_l: Sludge allowance in L. Default 200.0.
            Must be non-negative.
        occupants: People of a detached house. Applies the minimum working
            volume of the Interior Ministry notice. None keeps the formula alone.

    Returns:
        Dict with keys:
        - volume_l: Required volume in L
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

    household: dict[str, Any] = {}
    if occupants is not None:
        minimum = household_tank_minimum(occupants)
        household = {
            "occupants": occupants, "calculated_volume_l": round(volume_l, 0),
            "legal_minimum_l": minimum[0] if minimum else None,
            "legal_septic_part_l": minimum[1] if minimum else None,
            "legal_filter_part_l": minimum[2] if minimum else None,
            "legal_source": HOUSEHOLD_TANK_RULE,
        }
        volume_l = max(volume_l, minimum[0]) if minimum else volume_l

    selection = _select_standard_tank_bank(volume_l)
    single = next((size for size in LARGE_TREATMENT_TANKS_L if size >= volume_l), None)
    if household and selection["tank_count"] > 1 and single is not None:
        # One tank holds both parts of the notice. A bank would split the septic part.
        selection = {"installed_capacity_l": single, "tank_unit_sizes_l": [single], "tank_count": 1,
                     "selection_status": "standard_single_tank", "selection_method": "smallest_single_treatment_tank"}

    return {
        "volume_l": round(volume_l, 0),
        "recommended_size_l": selection["installed_capacity_l"],
        "tank_unit_sizes_l": selection["tank_unit_sizes_l"],
        "tank_count": selection["tank_count"],
        "selection_status": selection["selection_status"],
        "selection_method": selection["selection_method"],
        "retention_days": retention_days,
        "sludge_allowance_l": sludge_allowance_l,
        **household,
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


def select_wastewater_terminal(side: str, architecture: dict[str, Any]) -> dict[str, Any]:
    """Source a preliminary tank point outside the house on the selected site side."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    if side not in {"left", "right", "front", "rear"}:
        raise ValueError("NEEDS_CLARIFICATION: wastewater tank side is not recognized")
    boundaries = (architecture.get("ancillary_geometry") or {}).get("site_boundary_vertices") or []
    floors = architecture.get("floors") or []
    if not floors or len(boundaries) < 3 or any(
        row.get("is_curved") or (row.get("properties") or {}).get("dimension_status") in {
            "assumed_from_area", "derived_sketch_extent",
        }
        for row in boundaries
    ):
        raise ValueError("NEEDS_EVIDENCE: wastewater tank placement requires sourced site and floor boundaries")
    ground = min(floors, key=lambda floor: floor["floor_number"])
    regions = (ground.get("floor_plate_source") or {}).get("regions") or []
    if not regions:
        raise ValueError("NEEDS_EVIDENCE: wastewater tank placement requires the ground floor plate")
    ordered = sorted(boundaries, key=lambda row: row["vertex_order"])
    site = Polygon([(float(row["x_m"]), float(row["y_m"])) for row in ordered])
    building = unary_union([Polygon(row["exterior_m"], row.get("holes_m") or []) for row in regions])
    if not site.is_valid or building.is_empty or not building.is_valid or not site.covers(building):
        raise ValueError("NEEDS_EVIDENCE: invalid wastewater tank site or footprint geometry")
    sx0, sy0, sx1, sy1 = site.bounds
    bx0, by0, bx1, by1 = building.bounds
    centre_x, centre_y = (bx0 + bx1) / 2, (by0 + by1) / 2
    x, y = {
        "left": ((sx0 + bx0) / 2, centre_y),
        "right": ((sx1 + bx1) / 2, centre_y),
        "front": (centre_x, (sy0 + by0) / 2),
        "rear": (centre_x, (sy1 + by1) / 2),
    }[side]
    point = Point(round(x, 4), round(y, 4))
    if not site.contains(point) or building.covers(point):
        raise ValueError(f"NEEDS_EVIDENCE: no sourced exterior point on requested wastewater tank side {side}")
    return {
        "side": side,
        "x_m": point.x,
        "y_m": point.y,
        "floor_id": ground["id"],
        "site_vertex_ids": [row["id"] for row in ordered],
        "source_status": "derived_preliminary",
        "review_status": "NEEDS_INVERT_CLEARANCE_AND_GROUND_LEVEL_EVIDENCE",
    }
