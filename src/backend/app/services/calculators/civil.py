"""
Civil / Structural Calculator
==============================
Preliminary structural calculations for Thai residential buildings.

Formulas from SCAFFOLD Formula Registry §3 + defaults from BRIEF_MODE_DEFAULTS.
อ้างอิง: วสท. 1008-38
"""

from __future__ import annotations

import logging
import math
import hashlib
import json
from copy import deepcopy
from typing import Any

logger = logging.getLogger("scaffold.calculators.civil")

# ── Live Load Table (kN/m²) per Thai standard ───────────────────────────────
# อ้างอิง: วสท. 1008-38 §4.2
LIVE_LOAD_TABLE: dict[str, float] = {
    "bedroom": 2.0,
    "living_room": 2.0,
    "bathroom": 2.0,
    "kitchen": 3.0,
    "balcony": 2.5,
    "stair": 3.0,
    "corridor": 3.0,
    "roof": 1.0,
    "parking": 2.5,
}

STRUCTURAL_PROFILE_SCHEMA = "scaffold.structural_calculation_profile/1"
STRUCTURAL_EFFECTIVE_DEFAULTS: dict[str, Any] = {
    "profile_id": "TH_RESIDENTIAL_PRELIMINARY_STRUCTURAL/1",
    "source_status": "calculated_compatibility",
    "reinforced_concrete_unit_weight_kn_m3": 24.0,
    "superimposed_dead_load_kn_m2": {
        "floor_finish": 1.0,
        "ceiling_mep": 0.5,
        "partition_allowance": 1.0,
    },
    "live_load_kn_m2": {
        **LIVE_LOAD_TABLE,
        "default": 2.0,
    },
    "load_combinations": {
        "strength_dead_only": {"dead_factor": 1.4, "live_factor": 0.0},
        "strength_dead_live": {"dead_factor": 1.2, "live_factor": 1.6},
    },
    "minimum_preliminary_column_count": 4,
    "column_count_method": "max_room_half_minimum",
    "soil_bearing_kpa_default": 80.0,
    "soil_test_required": True,
    "structural_system": "Reinforced Concrete (RC)",
    "concrete_grade_ksc": 240.0,
    "steel_grade": "SD40",
}


def resolve_structural_profile(spec: dict[str, Any]) -> dict[str, Any]:
    """Resolve a frozen structural profile from the selected StandardProfile."""

    resolved = deepcopy(STRUCTURAL_EFFECTIVE_DEFAULTS)
    standard_profile = spec.get("standard_profile")
    standard_profile = standard_profile if isinstance(standard_profile, dict) else {}
    rules = standard_profile.get("rules")
    rules = rules if isinstance(rules, dict) else {}
    profile_rules = rules.get("structural")
    if isinstance(profile_rules, dict):
        _deep_merge(resolved, profile_rules)
        resolved["source_status"] = "standard_profile"

    legacy_factors = rules.get("load_factors")
    if isinstance(legacy_factors, dict):
        combinations = resolved.get("load_combinations")
        if isinstance(combinations, dict):
            dead_only = combinations.get("strength_dead_only")
            dead_live = combinations.get("strength_dead_live")
            if isinstance(dead_only, dict) and legacy_factors.get("dead_load_factor"):
                dead_only["dead_factor"] = legacy_factors["dead_load_factor"]
            if isinstance(dead_live, dict) and legacy_factors.get("live_load_factor"):
                dead_live["live_factor"] = legacy_factors["live_load_factor"]

    resolved["schema"] = STRUCTURAL_PROFILE_SCHEMA
    resolved["standard_profile_id"] = str(standard_profile.get("id") or "")
    resolved["standard_profile_name"] = str(standard_profile.get("name") or "")
    resolved["standard_profile_version"] = str(
        standard_profile.get("version") or ""
    )
    resolved["profile_hash"] = _hash_structural_payload(resolved)
    return resolved


def _deep_merge(target: dict[str, Any], source: dict[str, Any]) -> None:
    for key, value in source.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_merge(target[key], value)
        else:
            target[key] = deepcopy(value)


def _hash_structural_payload(payload: dict[str, Any]) -> str:
    stable = deepcopy(payload)
    stable.pop("profile_hash", None)
    encoded = json.dumps(
        stable,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def dead_load_area(thickness_m: float, unit_weight_kn_m3: float = 24.0) -> float:
    """Calculate dead load per unit area for a slab.

    Formula:
        q_dead = thickness × unit_weight (kN/m²)

    Args:
        thickness_m: Slab thickness in meters. Must be positive.
        unit_weight_kn_m3: Material unit weight in kN/m³. Default 24.0 (reinforced concrete).
            Must be positive.

    Returns:
        Dead load in kN/m².

    Raises:
        ValueError: If thickness or unit_weight is not positive.

    อ้างอิง: วสท. 1008-38 §4.1
    """
    if thickness_m <= 0:
        raise ValueError("Thickness must be positive")
    if unit_weight_kn_m3 <= 0:
        raise ValueError("Unit weight must be positive")
    return thickness_m * unit_weight_kn_m3


def wall_line_load(
    thickness_m: float, height_m: float, unit_weight_kn_m3: float = 24.0
) -> float:
    """Calculate wall line load (kN/m).

    Formula:
        w_wall = thickness × height × unit_weight (kN/m)

    Args:
        thickness_m: Wall thickness in meters. Must be positive.
        height_m: Wall height in meters. Must be positive.
        unit_weight_kn_m3: Material unit weight in kN/m³. Default 24.0.
            Must be positive.

    Returns:
        Wall line load in kN/m.

    Raises:
        ValueError: If any parameter is not positive.

    อ้างอิง: วสท. 1008-38 §4.1
    """
    if thickness_m <= 0:
        raise ValueError("Wall thickness must be positive")
    if height_m <= 0:
        raise ValueError("Wall height must be positive")
    if unit_weight_kn_m3 <= 0:
        raise ValueError("Unit weight must be positive")
    return thickness_m * height_m * unit_weight_kn_m3


def live_load(area_m2: float, room_type: str) -> float:
    """Calculate total live load for a room area by room type.

    Formula:
        live_load_total = live_load_kN_m2 × room_area_m2

    Args:
        area_m2: Room area in m². Must be non-negative.
        room_type: Room type key from LIVE_LOAD_TABLE.
            Defaults to "living_room" if type not found.

    Returns:
        Total live load in kN.

    Raises:
        ValueError: If area is negative.

    อ้างอิง: วสท. 1008-38 §4.2
    """
    if area_m2 < 0:
        raise ValueError("Area must be non-negative")

    ll_per_m2 = LIVE_LOAD_TABLE.get(room_type, 2.0)
    return area_m2 * ll_per_m2


def water_tank_load(
    tank_volume_l: float,
    tank_self_weight_kn: float = 0.5,
    safety_factor: float = 1.3,
) -> dict:
    """Calculate water tank load including water weight and safety factor.

    Formula:
        water_weight_kn = (tank_volume_l / 1000) × 9.81
        total_kn = water_weight + tank_self_weight
        design_kn = total × safety_factor

    Args:
        tank_volume_l: Tank volume in liters. Must be positive.
        tank_self_weight_kn: Tank self-weight in kN. Default 0.5.
            Must be non-negative.
        safety_factor: Safety factor for design. Default 1.3.
            Must be >= 1.0.

    Returns:
        Dict with keys:
        - total_kn: Total load (water + tank) in kN
        - design_kn: Design load with safety factor in kN
        - warning: Warning string if load > 10 kN (roof concern)

    Raises:
        ValueError: If volume is not positive or safety_factor < 1.0.

    อ้างอิง: วสท. 1008-38 §4.3
    """
    if tank_volume_l <= 0:
        raise ValueError("Tank volume must be positive")
    if tank_self_weight_kn < 0:
        raise ValueError("Tank self-weight must be non-negative")
    if safety_factor < 1.0:
        raise ValueError("Safety factor must be >= 1.0")

    water_weight_kn = (tank_volume_l / 1000.0) * 9.81
    total_kn = water_weight_kn + tank_self_weight_kn
    design_kn = total_kn * safety_factor

    result: dict = {
        "total_kn": round(total_kn, 2),
        "design_kn": round(design_kn, 2),
    }

    if total_kn > 10.0:
        result["warning"] = (
            f"Water tank load {total_kn:.1f} kN exceeds 10 kN — "
            "engineer review required for roof placement"
        )

    return result


def solar_roof_load(
    panel_count: int,
    panel_weight_kg: float = 22.0,
    rail_weight_kg: float = 50.0,
    roof_area_m2: float = 1.0,
) -> dict:
    """Calculate additional dead load from solar panels on roof.

    Formula:
        total_dead_kn = (panel_count × panel_weight + rail_weight) × 9.81 / 1000
        q_kn_m2 = total_dead / roof_area

    Args:
        panel_count: Number of solar panels. Must be non-negative.
        panel_weight_kg: Weight per panel in kg. Default 22.0.
            Must be non-negative.
        rail_weight_kg: Total rail/mounting weight in kg. Default 50.0.
            Must be non-negative.
        roof_area_m2: Roof area in m². Default 1.0. Must be positive.

    Returns:
        Dict with keys:
        - total_dead_kn: Total dead load in kN
        - q_kn_m2: Distributed load in kN/m²
        - warning: Warning if q exceeds 0.5 kN/m²

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. 1008-38 §4.4
    """
    if panel_count < 0:
        raise ValueError("Panel count must be non-negative")
    if panel_weight_kg < 0:
        raise ValueError("Panel weight must be non-negative")
    if rail_weight_kg < 0:
        raise ValueError("Rail weight must be non-negative")
    if roof_area_m2 <= 0:
        raise ValueError("Roof area must be positive")

    total_dead_kn = (panel_count * panel_weight_kg + rail_weight_kg) * 9.81 / 1000.0
    q_kn_m2 = total_dead_kn / roof_area_m2 if roof_area_m2 > 0 else 0.0

    result: dict = {
        "total_dead_kn": round(total_dead_kn, 3),
        "q_kn_m2": round(q_kn_m2, 3),
    }

    if q_kn_m2 > 0.5:
        result["warning"] = (
            f"Solar roof load {q_kn_m2:.3f} kN/m² exceeds 0.5 kN/m² — "
            "structural engineer review recommended"
        )

    return result


def beam_moment(w_kn_m: float, span_m: float) -> dict:
    """Calculate preliminary simply-supported beam moment and shear.

    Formula:
        M_max = wL² / 8
        V_max = wL / 2

    Args:
        w_kn_m: Distributed load in kN/m. Must be non-negative.
        span_m: Beam span in meters. Must be positive.

    Returns:
        Dict with keys:
        - m_max_knm: Maximum moment in kN·m
        - v_max_kn: Maximum shear in kN
        - warning: Warning if span > 6.0 m

    Raises:
        ValueError: If w is negative or span is not positive.

    อ้างอิง: วสท. 1008-38 §5.1
    """
    if w_kn_m < 0:
        raise ValueError("Distributed load must be non-negative")
    if span_m <= 0:
        raise ValueError("Span must be positive")

    m_max = (w_kn_m * span_m * span_m) / 8.0
    v_max = (w_kn_m * span_m) / 2.0

    result: dict = {
        "m_max_knm": round(m_max, 3),
        "v_max_kn": round(v_max, 3),
    }

    if span_m > 6.0:
        result["warning"] = (
            f"Beam span {span_m:.1f} m exceeds 6.0 m — "
            "deflection check and engineer review required"
        )

    return result


def beam_deflection(
    w_kn_m: float,
    span_m: float,
    E_mpa: float = 25000.0,
    I_m4: float = 0.0001,
) -> float:
    """Calculate simply-supported beam deflection under uniform load.

    Formula:
        δ = 5wL⁴ / (384EI)

    Args:
        w_kn_m: Distributed load in kN/m. Must be non-negative.
        span_m: Beam span in meters. Must be positive.
        E_mpa: Modulus of elasticity in MPa. Default 25000 (concrete).
            Must be positive.
        I_m4: Moment of inertia in m⁴. Default 0.0001. Must be positive.

    Returns:
        Maximum deflection in meters.

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. 1008-38 §5.2
    """
    if w_kn_m < 0:
        raise ValueError("Distributed load must be non-negative")
    if span_m <= 0:
        raise ValueError("Span must be positive")
    if E_mpa <= 0:
        raise ValueError("Modulus of elasticity must be positive")
    if I_m4 <= 0:
        raise ValueError("Moment of inertia must be positive")

    # Convert E from MPa to kN/m²: 1 MPa = 1000 kN/m²
    E_kn_m2 = E_mpa * 1000.0
    deflection = (5.0 * w_kn_m * span_m**4) / (384.0 * E_kn_m2 * I_m4)
    return deflection


def column_load(
    beam_reactions_kn: list[float],
    width_m: float = 0.25,
    depth_m: float = 0.25,
    height_m: float = 3.0,
    unit_weight: float = 24.0,
) -> dict:
    """Calculate preliminary column axial load.

    Formula:
        P = Σ reactions + self_weight
        self_weight = width × depth × height × unit_weight

    Args:
        beam_reactions_kn: List of beam reaction forces in kN. All must be non-negative.
        width_m: Column width in meters. Default 0.25. Must be positive.
        depth_m: Column depth in meters. Default 0.25. Must be positive.
        height_m: Column height in meters. Default 3.0. Must be positive.
        unit_weight: Concrete unit weight in kN/m³. Default 24.0. Must be positive.

    Returns:
        Dict with keys:
        - total_axial_kn: Total axial load in kN
        - self_weight_kn: Column self-weight in kN
        - beam_reaction_sum_kn: Sum of beam reactions in kN

    Raises:
        ValueError: If any parameter is invalid.

    อ้างอิง: วสท. 1008-38 §5.3
    """
    for i, r in enumerate(beam_reactions_kn):
        if r < 0:
            raise ValueError(f"Beam reaction at index {i} must be non-negative, got {r}")
    if width_m <= 0:
        raise ValueError("Column width must be positive")
    if depth_m <= 0:
        raise ValueError("Column depth must be positive")
    if height_m <= 0:
        raise ValueError("Column height must be positive")
    if unit_weight <= 0:
        raise ValueError("Unit weight must be positive")

    beam_sum = sum(beam_reactions_kn)
    self_weight = width_m * depth_m * height_m * unit_weight
    total = beam_sum + self_weight

    return {
        "total_axial_kn": round(total, 3),
        "self_weight_kn": round(self_weight, 3),
        "beam_reaction_sum_kn": round(beam_sum, 3),
    }


def footing_area(
    p_service_kn: float, q_allowable_kpa: float = 80.0
) -> dict:
    """Calculate required footing area.

    Formula:
        A = P / q_allowable

    Args:
        p_service_kn: Service load in kN. Must be positive.
        q_allowable_kpa: Allowable bearing capacity in kPa. Default 80.0.
            Must be positive.

    Returns:
        Dict with keys:
        - area_m2: Required footing area in m²
        - width_m: Square footing width in m
        - warning: Warning if q_allowable < 50 kPa

    Raises:
        ValueError: If any parameter is not positive.

    อ้างอิง: วสท. 1008-38 §6.1
    """
    if p_service_kn <= 0:
        raise ValueError("Service load must be positive")
    if q_allowable_kpa <= 0:
        raise ValueError("Allowable bearing capacity must be positive")

    area_m2 = p_service_kn / q_allowable_kpa
    width_m = math.sqrt(area_m2)

    result: dict = {
        "area_m2": round(area_m2, 3),
        "width_m": round(width_m, 3),
    }

    if q_allowable_kpa < 50.0:
        result["warning"] = (
            f"Allowable bearing capacity {q_allowable_kpa:.0f} kPa is very low — "
            "geotechnical engineer review recommended"
        )

    return result


def load_combination(
    dead: float,
    live: float,
    factor_dead: float = 1.4,
    factor_live: float = 1.6,
) -> float:
    """Calculate USD load combination (ACI preliminary).

    Formula:
        combo = D × 1.4 + L × 1.6

    Args:
        dead: Dead load in kN. Must be non-negative.
        live: Live load in kN. Must be non-negative.
        factor_dead: Dead load factor. Default 1.4. Must be >= 1.0.
        factor_live: Live load factor. Default 1.6. Must be >= 1.0.

    Returns:
        Factored load in kN.

    Raises:
        ValueError: If loads are negative or factors < 1.0.

    อ้างอิง: วสท. 1008-38 §7.1 / ACI 318 USD
    """
    if dead < 0:
        raise ValueError("Dead load must be non-negative")
    if live < 0:
        raise ValueError("Live load must be non-negative")
    if factor_dead < 1.0:
        raise ValueError("Dead load factor must be >= 1.0")
    if factor_live < 1.0:
        raise ValueError("Live load factor must be >= 1.0")

    return dead * factor_dead + live * factor_live
