"""
Civil / Structural Calculator
==============================
Preliminary structural calculations for Thai residential buildings.

Formulas from SCAFFOLD Formula Registry §3 + defaults from BRIEF_MODE_DEFAULTS.
อ้างอิง: วสท. 1008-38
"""
# NOTE (Path Isolation / Zero Regression):
# Legacy V1 functions stay in this module (`app.services.calculators.civil`) so
# historical V1 DesignRun replays and existing imports remain 100% intact.
# All Civil Level 2 engines live strictly in `app.services.calculators.civil_v2/`
# (avoiding a `civil/` directory that would shadow `civil.py` in Python).

from __future__ import annotations

import hashlib
import json
import logging
import math
from copy import deepcopy
from dataclasses import asdict, dataclass
from typing import Any, NoReturn

from app.services.calculators.province_basis import NO_REPORT_BEARING_KPA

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
    "soil_bearing_kpa_default": NO_REPORT_BEARING_KPA,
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


# ?? Steel connections: conventional RHS local resistance ??????????????

RHS_JOINT_STANDARD = "BS EN 1993-1-8:2005 AC2, 7.1, 7.2, 7.5; Tables 7.8, 7.11, 7.14; Eq. 7.4"
RHS_JOINT_BENCHMARK = "Ongelin & Valkonen, SSAB EN 1993 Handbook 2016, Examples 3.1, 3.3, 3.11"
RHS_JOINT_STANDARD_URL = "https://www.phd.eng.br/wp-content/uploads/2015/12/en.1993.1.8.2005-1.pdf"
RHS_JOINT_BENCHMARK_URL = (
    "https://www.ssab.com/-/media/files/en/infra/news-and-articles/"
    "ssab-domex-tube-structural-hollow-sections-en-1993-handbook.pdf"
)


@dataclass(frozen=True)
class RHSSection:
    """Declared conventional EN 10210/10219 RHS section in the joint axes."""

    b_mm: float
    h_mm: float
    t_mm: float
    fy_mpa: float
    compression_class: int
    product_standard: str
    wpl_ip_mm3: float | None = None
    wpl_op_mm3: float | None = None


def _rhs_joint_fail(message: str) -> NoReturn:
    raise ValueError("RHS_JOINT_RESISTANCE: " + message)


def _rhs_joint_number(value: Any, name: str) -> float:
    if type(value) not in (int, float):
        _rhs_joint_fail(name + " requires an explicit finite number")
    try:
        number = float(value)
    except OverflowError:
        _rhs_joint_fail(name + " outside finite range")
    if not math.isfinite(number):
        _rhs_joint_fail(name + " outside finite range")
    return number


def _rhs_joint_section(section: RHSSection) -> tuple[float, float, float, float]:
    if not isinstance(section, RHSSection):
        _rhs_joint_fail("actual declared RHS section required")
    b, h, t, fy = (_rhs_joint_number(v, k) for k, v in (
        ("b", section.b_mm), ("h", section.h_mm), ("t", section.t_mm), ("fy", section.fy_mpa)))
    if (not 2.5 <= t <= 25. or not 2*t < min(b, h)
            or not 235. <= fy <= 460.
            or not .5 <= h/b <= 2. or max(b, h)/t > 35.
            or type(section.compression_class) is not int or section.compression_class not in (1, 2)
            or section.product_standard not in ("EN 10210", "EN 10219")):
        _rhs_joint_fail("outside section geometry, material or declared axial Class 1/2 domain")
    # Conservative upper bound on internal flat compression width.
    # EN 1993-1-1:2005 Table 5.2; deliberately narrower than the full domain.
    if (max(b, h)-2*t)/t > 38*math.sqrt(235./fy):
        _rhs_joint_fail("section cannot satisfy conservative axial Class 2 width/thickness bound")
    # A gross sharp-corner modulus only bounds the actual catalogue value.
    for name, modulus, upper in (
        ("Wpl ip", section.wpl_ip_mm3, (b*h*h-(b-2*t)*(h-2*t)**2)/4),
        ("Wpl op", section.wpl_op_mm3, (h*b*b-(h-2*t)*(b-2*t)**2)/4),
    ):
        if modulus is not None and not 0. < _rhs_joint_number(modulus, name) <= upper:
            _rhs_joint_fail(name + " outside gross-section bound")
    return b, h, t, fy


def assess_rhs_joint(
    chord: RHSSection, brace: RHSSection, *, kind: str, angle_deg: float,
    gamma_m5: float, chord_compression_stress_mpa: float,
    axial_compression_kn: float, moment_ip_knm: float, moment_op_knm: float,
    shear_ip_kn: float, shear_op_kn: float, torsion_knm: float,
) -> dict[str, Any]:
    """Reusable conditional local resistance of declared unreinforced T/Y/X RHS.

    EN 1993-1-8:2005 AC2 (not an automatic choice of Thai design standard).
    Callers must establish centred, uniplanar, full-perimeter welded joints,
    actual section orientation/properties, loading pattern and applicability;
    X requires compatible matched opposing braces. This function does not
    establish those conditions from geometry. Compression is positive.
    Chord stress is the governing simultaneous compressive face stress.
    In-plane and out-of-plane bending are at the actual brace/chord face.
    Zero shear/torsion is required for a covered interaction, and bending
    is restricted to 90 degrees. No stiffness, weld, fabrication, stability,
    load-basis, whole-assembly or construction approval can be inferred.
    """
    b0, h0, t0, fy0 = _rhs_joint_section(chord)
    b1, h1, t1, fy1 = _rhs_joint_section(brace)
    theta = _rhs_joint_number(angle_deg, "angle")
    if (kind not in ("T", "Y", "X") or not 30. <= theta <= 90.
            or (kind == "T" and theta != 90.) or (kind == "Y" and theta == 90.)):
        _rhs_joint_fail("only conventional planar T/Y/matched X angle domain")
    if _rhs_joint_number(gamma_m5, "gamma_M5") != 1.:
        _rhs_joint_fail("only explicit gamma_M5=1 comparison basis implemented")
    stress = _rhs_joint_number(chord_compression_stress_mpa, "chord stress")
    if abs(stress) > fy0:
        _rhs_joint_fail("chord stress outside elastic yield bound")
    axial, mip, mop, vip, vop, torque = (_rhs_joint_number(v, k) for k, v in (
        ("N", axial_compression_kn), ("Mip", moment_ip_knm),
        ("Mop", moment_op_knm), ("Vip", shear_ip_kn),
        ("Vop", shear_op_kn), ("Mt", torsion_knm)))
    beta, eta, gamma = b1/b0, h1/b0, b0/(2*t0)
    if not .25 <= beta <= 1.:
        _rhs_joint_fail("brace/chord width ratio outside Table 7.8")
    sine = math.sin(math.radians(theta))
    cosine = 0. if theta == 90. else math.cos(math.radians(theta))
    if kind == "X" and beta > .85 and cosine > h1/h0:
        _rhs_joint_fail("oblique wide X joint needs separate chord-shear resistance")
    # Apply the smaller grade factor to all modes for mixed grades.
    grade_factor = .9 if max(fy0, fy1) > 355. else 1.
    n = stress/fy0

    def kn(at_beta: float) -> float:
        value = min(1., 1.3-.4*n/at_beta) if n > 0. else 1.
        if value <= 0.:
            _rhs_joint_fail("nonpositive chord stress factor")
        return value

    k = kn(beta)
    beff = min(b1, 10*t0/b0*(fy0*t0/(fy1*t1))*b1)
    bep = min(b1, 10*t0/b0*b1)

    def face_capacity(at_beta: float) -> float:
        return (grade_factor*kn(at_beta)*fy0*t0**2/((1-at_beta)*sine)
                *(2*eta/sine+4*math.sqrt(1-at_beta))/1000.)

    axial_modes: dict[str, float] = {}
    if beta <= .85:
        axial_modes["chord_face"] = face_capacity(beta)
    else:
        slenderness = 3.46*(h0/t0-2)/math.sqrt(sine)/(math.pi*math.sqrt(210000./fy0))
        # Curve c: conservative for a conventional hot-finished RHS also.
        phi = .5*(1+.49*(slenderness-.2)+slenderness**2)
        chi = min(1., 1/(phi+math.sqrt(max(0., phi**2-slenderness**2))))
        fb = fy0 if axial < 0. else chi*fy0*(.8*sine if kind == "X" else 1.)
        side = grade_factor*k*fb*t0/sine*(2*h1/sine+10*t0)/1000.
        if beta == 1.:
            axial_modes["chord_sidewall"] = side
        else:
            fraction = (beta-.85)/.15
            axial_modes["chord_interpolation"] = (1-fraction)*face_capacity(.85)+fraction*side
    if beta >= .85:
        axial_modes["brace_effective_width"] = grade_factor*fy1*t1*(2*h1-4*t1+2*beff)/1000.
        if beta <= 1-1/gamma:
            axial_modes["punching_shear"] = (
                grade_factor*fy0*t0/(math.sqrt(3)*sine)*(2*h1/sine+2*bep)/1000.)

    ip_modes: dict[str, float] = {}
    op_modes: dict[str, float] = {}
    if theta == 90.:
        if beta <= .85:
            ip_modes["chord_face"] = (grade_factor*k*fy0*t0**2*h1
                *(.5/eta+2/math.sqrt(1-beta)+eta/(1-beta))/1e6)
            op_modes["chord_face"] = (grade_factor*k*fy0*t0**2
                *(h1*(1+beta)/(2*(1-beta))+math.sqrt(2*b0*b1*(1+beta)/(1-beta)))/1e6)
        else:
            if brace.wpl_ip_mm3 is None or brace.wpl_op_mm3 is None:
                _rhs_joint_fail("actual catalogue plastic moduli required for wide perpendicular joint")
            fyk = fy0*(.8 if kind == "X" else 1.)
            ip_modes["chord_sidewall"] = grade_factor*.5*fyk*t0*(h1+5*t0)**2/1e6
            op_modes["chord_sidewall"] = grade_factor*fyk*t0*(b0-t0)*(h1+5*t0)/1e6
            ip_modes["brace_effective_width"] = grade_factor*fy1*(
                brace.wpl_ip_mm3-(1-beff/b1)*b1*(h1-t1)*t1)/1e6
            op_modes["brace_effective_width"] = grade_factor*fy1*(
                brace.wpl_op_mm3-.5*(1-beff/b1)**2*b1**2*t1)/1e6
        if kind == "T":
            op_modes["chord_distortion"] = grade_factor*2*fy0*t0*(
                h1*t0+math.sqrt(b0*h0*t0*(b0+h0)))/1e6
    if any(not math.isfinite(v) or v <= 0.
           for modes in (axial_modes, ip_modes, op_modes) for v in modes.values()):
        _rhs_joint_fail("nonpositive or nonfinite local resistance")
    nr = min(axial_modes.values())
    mir = min(ip_modes.values()) if ip_modes else None
    mor = min(op_modes.values()) if op_modes else None
    unsupported = bool(vip or vop or torque or (theta != 90. and (mip or mop)))
    interaction = None if unsupported else abs(axial)/nr + (
        abs(mip)/mir if mir is not None else 0.) + (abs(mop)/mor if mor is not None else 0.)
    if interaction is not None and not math.isfinite(interaction):
        _rhs_joint_fail("interaction outside finite range")
    return {
        "schema": "scaffold.civil.rhs_local_joint_resistance/1",
        "scope": "conditional_declared_unreinforced_planar_rhs_local_modes_only",
        "standard_reference": RHS_JOINT_STANDARD,
        "standard_url": RHS_JOINT_STANDARD_URL,
        "benchmark_reference": RHS_JOINT_BENCHMARK,
        "benchmark_url": RHS_JOINT_BENCHMARK_URL,
        "chord": asdict(chord), "brace": asdict(brace), "kind": kind, "angle_deg": theta,
        "gamma_m5": gamma_m5, "grade_factor": grade_factor,
        "chord_compression_stress_mpa": stress, "beta": beta, "eta": eta, "gamma": gamma, "kn": k,
        "actions": {"axial_compression_kn": axial, "moment_ip_knm": mip, "moment_op_knm": mop,
                    "shear_ip_kn": vip, "shear_op_kn": vop, "torsion_knm": torque},
        "axial_modes_kn": axial_modes, "axial_resistance_kn": nr,
        "moment_ip_modes_knm": ip_modes, "moment_ip_resistance_knm": mir,
        "moment_op_modes_knm": op_modes, "moment_op_resistance_knm": mor,
        "interaction": interaction,
        "status": ("unsupported_actions" if unsupported else
                   "within_covered_modes" if interaction is not None and interaction <= 1.
                   else "covered_modes_shortfall"),
        "unverified": ["actual_joint_topology_and_full_perimeter_weld_execution",
                       "applicable_selected_design_basis_and_section_properties",
                       "weld_strength_member_stability_and_joint_stiffness",
                       "whole_assembly_and_all_other_applicable_failure_modes"],
        "capacity_approval": False, "preliminary_source_complete": False,
    }



# ?? Shared steel, reinforcement and surface-pressure calculations ??????
# No automatic choice of national design basis. These kernels are only
# applicable to their explicitly documented component models.

def _civil_finite(value: Any, name: str) -> float:
    if type(value) not in (int, float):
        raise ValueError("CIVIL_RESISTANCE: " + name + " must be numeric")
    try:
        result = float(value)
    except OverflowError:
        raise ValueError("CIVIL_RESISTANCE: " + name + " outside finite range") from None
    if not math.isfinite(result) or abs(result) > 1e15:
        raise ValueError("CIVIL_RESISTANCE: " + name + " outside finite calculation range")
    return result


def _civil_vector(value: Any, size: int, name: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise ValueError("CIVIL_RESISTANCE: " + name + " has wrong size")
    return [_civil_finite(v, name) for v in value]


def steel_von_mises_mpa(stress_mpa: list[float]) -> float:
    """General 3D J2 yield stress, in order xx,yy,zz,xy,yz,zx (MPa)."""
    x, y, z, xy, yz, zx = _civil_vector(stress_mpa, 6, "stress")
    return math.hypot((x-y)/math.sqrt(2), (y-z)/math.sqrt(2), (z-x)/math.sqrt(2),
                      math.sqrt(3)*xy, math.sqrt(3)*yz, math.sqrt(3)*zx)


def circular_section_elastic_check(diameter_mm: float, fy_mpa: float, gamma_m0: float,
                                  nu: float, wrench_kn_knm: list[float]) -> dict[str, Any]:
    """Conservative bound of the Saint-Venant stress field of a solid round bar.

    Local axial direction Z. Wrench at the actual section centroid:
    Fx,Fy,Fz (kN), Mx,My,Mz (kNm). No end disturbance, notch, instability,
    fracture, fatigue, weld, or receiver resistance represented.
    EN 1993-1-1:2005 6.2.1 Eq 6.1; Burcharth 1988, p7 Eqs 4-6.
    Not the section properties of a numerical shear-flexibility surrogate.
    """
    d, fy, gamma, nu = (_civil_finite(v,k) for v,k in (
        (diameter_mm,"diameter"),(fy_mpa,"fy"),(gamma_m0,"gamma_M0"),(nu,"nu")))
    if not (1. <= d <= 2000. and 0. < fy <= 460. and 1. <= gamma <= 3. and 0. <= nu < .5):
        raise ValueError("CIVIL_RESISTANCE: outside solid circular elastic calculation domain")
    fx,fy_,fz,mx,my,mz = _civil_vector(wrench_kn_knm,6,"wrench")
    r=d/2
    area=math.pi*r*r
    inertia=math.pi*r**4/4
    torsion=2*inertia
    normal=abs(fz)*1000/area+math.hypot(mx,my)*1e6*r/inertia
    # Rotate the circular disk so V is aligned to one coordinate. The
    # longitudinal shear component is bounded by alpha*V/A; the cross
    # component by beta*V/(2A), since |xy|<=R^2/2.
    alpha=(3+2*nu)/(2*(1+nu))
    beta=(1+2*nu)/(1+nu)
    transverse_bound=math.hypot(alpha,beta/2)*math.hypot(fx,fy_)*1000/area
    torque_bound=abs(mz)*1e6*r/torsion
    shear=transverse_bound+torque_bound
    equivalent=math.hypot(normal,math.sqrt(3)*shear)
    limit=fy/gamma
    return {"scope":"nominal_saint_venant_solid_section_elastic_upper_bound_only",
            "standard_reference":"EN 1993-1-1:2005 6.2.1 Eq 6.1",
            "stress_field_reference":"H.F. Burcharth 1988 p7 Eqs 4-6",
            "area_mm2":area,"inertia_mm4":inertia,"torsion_mm4":torsion,
            "normal_upper_mpa":normal,"transverse_shear_upper_mpa":transverse_bound,
            "torsion_shear_upper_mpa":torque_bound,"von_mises_upper_mpa":equivalent,
            "yield_limit_mpa":limit,"utilization_upper_bound":equivalent/limit,
            "within_bound":equivalent<=limit,"capacity_approval":False}


def circular_shaft_compression_buckling_check(
    diameter_mm: float, length_mm: float, effective_length_mm: float,
    elastic_modulus_mpa: float, fy_mpa: float, gamma_m1: float,
    compression_kn: float,
) -> dict[str, Any]:
    """EC3 2005 6.3.1.1-3, Table 6.2 curve c for solid sections.

    Conditional axial flexural buckling only. Effective length must be
    independently justified for the assembled restraint/load path. No
    combined bending/buckling, end disturbance or global stability approval.
    """
    d, length, le, e, fy, gamma, n = (
        _civil_finite(v, k) for v, k in (
            (diameter_mm, "diameter"), (length_mm, "length"),
            (effective_length_mm, "effective_length"), (elastic_modulus_mpa, "E"),
            (fy_mpa, "fy"), (gamma_m1, "gamma_M1"), (compression_kn, "compression"),
        )
    )
    if not (1. <= d <= 2000. and 0. < length <= le <= 1e6
            and 0. < e <= 250000. and 0. < fy <= 460. and 1. <= gamma <= 3.
            and n >= 0.):
        raise ValueError("CIVIL_RESISTANCE: invalid solid shaft buckling basis")
    a = math.pi*d**2/4.
    i = math.pi*d**4/64.
    critical_n = math.pi**2*e*i/le**2
    slenderness = math.sqrt(a*fy/critical_n)
    phi = .5*(1.+.49*(slenderness-.2)+slenderness**2)
    chi = min(1., 1./(phi+math.sqrt(max(0., phi**2-slenderness**2))))
    resistance = chi*a*fy/gamma/1000.
    return {
        "scope": "conditional_axial_flexural_buckling_only",
        "standard_reference": "EN 1993-1-1:2005 6.3.1.1-3 Eq 6.46-6.50; Table 6.2 curve c",
        "effective_length_mm": le, "euler_critical_kn": critical_n/1000.,
        "relative_slenderness": slenderness, "chi": chi, "compression_kn": n,
        "resistance_kn": resistance, "utilization": n/resistance,
        "within_bound": n <= resistance, "capacity_approval": False,
    }


def fillet_weld_design_shear_mpa(fu_mpa: float, beta_w: float, gamma_m2: float) -> float:
    """EN 1993-1-8:2005 4.5.3.3 Eq 4.4, caller supplies valid material factors."""
    fu,beta,gamma=(_civil_finite(v,k) for v,k in (
        (fu_mpa,"fu"),(beta_w,"beta_w"),(gamma_m2,"gamma_M2")))
    if not (0.01<=fu and 0.01<=beta and 0.01<=gamma):
        raise ValueError("CIVIL_RESISTANCE: positive weld material parameters required")
    strength=fu/(math.sqrt(3.)*beta*gamma)
    if not math.isfinite(strength) or strength<=0.:
        raise ValueError("CIVIL_RESISTANCE: weld strength outside finite range")
    return strength


def annular_fillet_weld_check(diameter_mm: float, throat_mm: float, fu_mpa: float,
                             beta_w: float, gamma_m2: float,
                             wrench_kn_knm: list[float]) -> dict[str, Any]:
    """Full-size closed circular root line, uniform effective throat.

    Root-centred elastic line group, with no effective-length or partial
    perimeter credit. EN 1993-1-8:2005 4.5.3.3 and 4.6. The declared weld
    execution, parent geometry, fit, eccentricity and stiffness must be
    independently established. Wrench at ring centre, local Z normal.
    """
    d,a,fu,beta,gamma=(_civil_finite(v,k) for v,k in (
        (diameter_mm,"diameter"),(throat_mm,"throat"),(fu_mpa,"fu"),
        (beta_w,"beta_w"),(gamma_m2,"gamma_M2")))
    if not (1.<=d<=2000. and 3.<=a and math.sqrt(2)*a<=d/2
            and 30.<=math.pi*d<=150*a and 0.<fu<=700. and .8<=beta<=1.
            and 1.25<=gamma<=3.):
        raise ValueError("CIVIL_RESISTANCE: outside closed annular fillet trial domain")
    fx,fy,fz,mx,my,mz=_civil_vector(wrench_kn_knm,6,"wrench")
    r=d/2
    area=2*math.pi*r*a
    inertia=area*r*r/2
    # Orthogonal normal and in-plane parts of the affine root traction.
    normal=abs(fz)*1000/area+math.hypot(mx,my)*1e6*r/inertia
    planar=math.hypot(fx,fy)*1000/area+abs(mz)*1e6*r/(2*inertia)
    stress=math.hypot(normal,planar)
    strength=fillet_weld_design_shear_mpa(fu,beta,gamma)
    ratio=stress/strength
    return {"scope":"declared_full_perimeter_annular_root_line_elastic_bound_only",
            "standard_reference":"EN 1993-1-8:2005 4.5.3.3 Eq 4.4 and 4.6",
            "area_mm2":area,"traction_upper_mpa":stress,
            "resistance_mpa":strength,"utilization_upper_bound":ratio,
            "required_throat_mm":max(3.,a*ratio),
            "within_bound":ratio<=1.,"capacity_approval":False}


def ec2_headed_anchor_splitting_area(tension_kn: float, fyk_mpa: float, gamma_s: float) -> float:
    """EN 1992-4:2018 7.2.1.7(2)b)2), Eq 7.22, headed fasteners only.

    Total positive design anchor tension, kN; required effective steel
    crossing splitting plane, mm2. Does not verify its position, bond,
    crack width or the other concrete failure modes.
    """
    n,fy,gamma=(_civil_finite(v,k) for v,k in (
        (tension_kn,"tension"),(fyk_mpa,"fyk"),(gamma_s,"gamma_s")))
    if not (n>=0. and 0.<fy<=600. and 1.<=gamma<=3.):
        raise ValueError("CIVIL_RESISTANCE: invalid headed anchor splitting basis")
    return .5*n*1000/(fy/gamma)


def ec2_rebar_anchorage(diameter_mm: float, design_stress_mpa: float, fctd_mpa: float,
                        eta1: float, available_length_mm: float) -> dict[str, Any]:
    """EN 1992-1-1:2004 8.4.2-8.4.4, straight ribbed tension bar <=32 mm.

    No beneficial alpha reductions, all 1. Caller establishes fctd,
    bond class, actual available length beyond load-transfer region,
    cover, splitting confinement, spacing and concrete quality.
    """
    d,s,f,eta,available=(_civil_finite(v,k) for v,k in (
        (diameter_mm,"diameter"),(design_stress_mpa,"design stress"),(fctd_mpa,"fctd"),
        (eta1,"bond quality"),(available_length_mm,"available length")))
    if not (0.1<=d<=32. and 0.<=s<=600. and 0.01<=f<=5. and eta in (.7,1.) and available>=0.):
        raise ValueError("CIVIL_RESISTANCE: outside straight ribbed bar anchorage domain")
    fbd=2.25*eta*f
    basic=d/4*s/fbd
    required=max(basic,10*d,100.)
    return {"scope":"declared_straight_ribbed_tension_bar_anchorage_only",
            "standard_reference":"EN 1992-1-1:2004 Eqs 8.2,8.3,8.4,8.6",
            "fbd_mpa":fbd,"basic_length_mm":basic,"required_length_mm":required,
            "available_length_mm":available,"within_length":available>=required,"capacity_approval":False}


def ec2_rebar_bend_check(diameter_mm: float, mandrel_mm: float, tension_kn: float,
                        ab_mm: float, fcd_mpa: float) -> dict[str, Any]:
    """EN 1992-1-1:2004 Table 8.1N(a), Eq 8.1; non-welded bars only."""
    d, mandrel, n, ab, fcd = (_civil_finite(v, k) for v,k in (
        (diameter_mm,"diameter"), (mandrel_mm,"mandrel"), (tension_kn,"tension"),
        (ab_mm,"ab"), (fcd_mpa,"fcd")))
    if not (0. < d <= 32. and mandrel > 0. and n >= 0. and ab > 0. and 0. < fcd <= 55.):
        raise ValueError("CIVIL_RESISTANCE: invalid non-welded bar bend basis")
    required = max((4. if d <= 16. else 7.)*d, n*1000*(1/ab+1/(2*d))/fcd)
    return {"scope": "conditional_nonwelded_bar_bend_only",
            "standard_reference": "EN 1992-1-1:2004 Table 8.1N(a), Eq 8.1",
            "required_mandrel_mm": required, "provided_mandrel_mm": mandrel,
            "within_bound": mandrel >= required, "capacity_approval": False}


def ec2_rebar_crack_width(steel_stress_mpa: float, es_mpa: float, ecm_mpa: float,
                         fct_eff_mpa: float, as_mm2: float, ac_eff_mm2: float,
                         diameter_mm: float, cover_mm: float, spacing_mm: float,
                         kt: float, k1: float, k2: float, limit_mm: float) -> dict[str, Any]:
    """EN 1992-1-1:2004 7.3.4, closely spaced nonprestressed bonded bars.

    Actual cracked section steel stress from SLS including imposed strain;
    effective tension area and strain distribution must be established
    independently. Uses recommended k3=3.4, k4=.425; no extrapolation to
    isolated concentrated anchorage zones without an applicable crack model.
    """
    s,es,ec,f,area,concrete,d,c,spacing,kt,k1,k2,limit=(
        _civil_finite(v,k) for v,k in (
        (steel_stress_mpa,"steel stress"),(es_mpa,"Es"),(ecm_mpa,"Ecm"),
        (fct_eff_mpa,"fct_eff"),(as_mm2,"As"),(ac_eff_mm2,"Ac_eff"),
        (diameter_mm,"diameter"),(cover_mm,"cover"),(spacing_mm,"spacing"),
        (kt,"kt"),(k1,"k1"),(k2,"k2"),(limit_mm,"limit")))
    if not (0.<=s<=600. and 1000.<=ec<es<=300000. and .01<=f<=10. and 0.<area<concrete
            and .1<=d<=32. and c>0. and spacing>=d and kt in (.4,.6)
            and k1 in (.8,1.6) and .5<=k2<=1. and 0.<limit<=.4):
        raise ValueError("CIVIL_RESISTANCE: outside bonded reinforcement crack calculation domain")
    if spacing>5*(c+d/2):
        raise ValueError("CIVIL_RESISTANCE: spacing exceeds close-bar crack model")
    rho=area/concrete
    if rho < 1e-6:
        raise ValueError("CIVIL_RESISTANCE: effective reinforcement ratio outside numerical domain")
    strain=max((s-kt*f/rho*(1+es/ec*rho))/es,.6*s/es)
    spacing_max=3.4*c+.425*k1*k2*d/rho
    width=spacing_max*strain
    if not all(math.isfinite(v) for v in (strain,spacing_max,width)):
        raise ValueError("CIVIL_RESISTANCE: crack width outside finite range")
    return {"scope":"declared_effective_tension_section_crack_width_only",
            "standard_reference":"EN 1992-1-1:2004 7.3.4 Eqs 7.8-7.11",
            "rho_eff":rho,"mean_strain_difference":strain,
            "maximum_crack_spacing_mm":spacing_max,"crack_width_mm":width,
            "limit_mm":limit,"within_limit":width<=limit,"capacity_approval":False}


def ec1_net_surface_pressure(q_external_kn_m2: float, c_external: float,
                             q_opposite_kn_m2: float, c_opposite: float) -> float:
    """EN 1991-1-4:2005+A1:2010 5.2, net outward normal pressure in kPa.

    Both coefficients are positive towards their respective surface;
    q and c must be independently applicable to the actual pressure zone,
    reference height, wind direction and opposite-surface enclosure.
    No default site pressure, exposure or pressure coefficient.
    """
    qe,ce,qi,ci=(_civil_finite(v,k) for v,k in (
        (q_external_kn_m2,"q external"),(c_external,"c external"),
        (q_opposite_kn_m2,"q opposite"),(c_opposite,"c opposite")))
    if not (qe>=0. and qi>=0.):
        raise ValueError("CIVIL_RESISTANCE: peak velocity pressures must be nonnegative")
    result=qi*ci-qe*ce
    if not math.isfinite(result):
        raise ValueError("CIVIL_RESISTANCE: pressure outside finite range")
    return result

def ec2_aligned_edge_interval_bound(column_width_mm: float, column_height_mm: float,
                                    grid_mm: float, stud_diameter_mm: float,
                                    independent_offset_mm: float, common_offset_mm: float,
                                    hef_lo_mm: float, hef_hi_mm: float,
                                    fck_mpa: float, gamma_mc: float = 1.5) -> dict[str, Any]:
    """Lower resistance bound for the existing aligned-row concrete edge model.

    EN 1992-4:2018 7.2.2.5 Eq 7.40-7.47, same no-uplift factors as the
    nominal comparison. Bound every scalar in the aligned projection
    formula over the specified coordinate and embedment intervals, not
    just the nominal or endpoint capacities. The group projection includes
    at least a single projected rectangle. Here the member is deep enough
    that projected depth is 1.5*c1 throughout. An actual nonaligned group,
    cracked substrate law, redistribution of demand, tolerances of the
    concrete member itself and other failure modes require separate checks.
    The 0.8 opposing-shear screen is retained for every case. Never a rating.
    """
    b,h,g,d,u,v,lo,hi,fck,gamma=(_civil_finite(x,k) for x,k in (
        (column_width_mm,"column width"),(column_height_mm,"column height"),
        (grid_mm,"grid"),(stud_diameter_mm,"stud diameter"),
        (independent_offset_mm,"independent offset"),(common_offset_mm,"common offset"),
        (hef_lo_mm,"minimum embedment"),(hef_hi_mm,"maximum embedment"),
        (fck_mpa,"fck"),(gamma_mc,"gamma_Mc")))
    a=g/2+u+v
    cmin=b/2-a
    cmax=b/2-g/2+u+v
    spacing_max=g+2*u
    lfmin=min(lo,12*d)
    if not (1.<d<=30. and 0.<=u and 0.<=v and g/2>u+v
            and g-2*u>=4*d and 1.<cmin<=cmax
            and spacing_max<=3*cmin and h>=1.5*cmax
            and 1.<lo<=hi<h and 1.<lfmin
            and 12.<=fck<=90. and 1.5<=gamma<=3.):
        raise ValueError("CIVIL_RESISTANCE: outside deep square aligned edge interval domain")
    # A0=4.5*c1**2; V0 includes c1**1.5. The projected depth is
    # 1.5*c1, so these powers combine to sqrt(c1)/3, avoiding an
    # artificial independent variation of the same dimension.
    rmin=1.5*cmin
    width_min=min(b/2-a,rmin)+min(b/2+a,rmin)
    alpha_min=.1*math.sqrt(lfmin/cmax)
    beta_min=.1*(d/cmax)**.2
    psi_s_min=min(1.,.7+.3*cmin/(1.5*cmax))
    psi_ec_min=1./(1.+spacing_max/(3*cmin))
    design=(1.7*d**alpha_min*lfmin**beta_min*math.sqrt(fck)/1000.
            *math.sqrt(cmin)*width_min/3*psi_s_min*psi_ec_min*.8/gamma)
    if not math.isfinite(design) or design<=0.:
        raise ValueError("CIVIL_RESISTANCE: invalid edge interval resistance")
    return {"scope":"aligned_projection_geometry_interval_only",
            "c1_bounds_mm":[cmin,cmax],"minimum_lateral_edge_mm":cmin,
            "maximum_row_spacing_mm":spacing_max,"projected_width_lower_mm":width_min,
            "alpha_lower":alpha_min,"beta_lower":beta_min,
            "psi_s_lower":psi_s_min,"psi_ec_lower":psi_ec_min,
            "torsion_factor":.8,"design_resistance_lower_kn":design,
            "capacity_approval":False}


# Adapted from Lapin ConcreteDesign.MomentResistance and BiaxialA,
# Ciuntuc BIM Studio S.R.L. (2026), MIT, commit 210b8aa830241802bfc6f93d567abf461e2dbd43.
# Full copyright and permission notice: src/docs/outputs/PHASE28I_LAPIN_REFERENCE_20261128.md.
def lapin_rc_moment_resistance(n_kn: float, b_mm: float, h_mm: float,
                               d2_mm: float, as_mm2: float, fck_mpa: float,
                               fyk_mpa: float, alpha_cc: float,
                               gamma_c: float, gamma_s: float) -> float | None:
    """Lapin's indicative rectangular-section method in N, mm, MPa.

    Compression positive, equal symmetric steel layers. Restricted to
    normal-strength concrete. Exact reference stress-block and compression
    pivot assumptions (gross concrete area, no displaced steel deduction).
    This is a comparison screen, not an approved EC2 resistance or a
    complete concrete design; no second-order, anchorage or shear credit.
    """
    n,b,h,d2,area,fc,fy,acc,gc,gs = (_civil_finite(v,k) for v,k in (
        (n_kn,"N"),(b_mm,"b"),(h_mm,"h"),(d2_mm,"d2"),(as_mm2,"As"),
        (fck_mpa,"fck"),(fyk_mpa,"fyk"),(alpha_cc,"alpha_cc"),
        (gamma_c,"gamma_c"),(gamma_s,"gamma_s")))
    if not (100. <= b <= 1200. and 100. <= h <= 1200. and 0. < d2 < h/2
            and 0. < area <= .04*b*h and 12. <= fc <= 50. and 200. <= fy <= 600.
            and .8 <= acc <= 1. and 1.5 <= gc <= 3. and 1.15 <= gs <= 2.):
        raise ValueError("CIVIL_RESISTANCE: outside Lapin normal-strength rectangular screen domain")
    fcd, fyd, es = acc*fc/gc, fy/gs, 200000.
    half = area/2.
    demand = n*1000.
    nmax = b*h*fcd+area*min(fyd,.002*es)
    if not -area*fyd < demand < nmax:
        return None

    def at(x: float) -> tuple[float,float]:
        def stress(y: float) -> float:
            strain = (.0035*(x-y)/x if x <= h
                      else .002*(x-y)/(x-3*h/7))
            return max(-fyd,min(fyd,es*strain))

        block = min(.8*x,h)
        nc = block*b*fcd
        s1,s2 = stress(d2),stress(h-d2)
        return (nc+half*(s1+s2),
                nc*(h/2-block/2)+half*(s1-s2)*(h/2-d2))

    # Reference C# uses metres: lo=1e-6, hi=1e3.
    lo,hi = .001,1e6
    if at(lo)[0] > demand:
        return max(0.,at(lo)[1])/1e6
    for _ in range(200):
        mid = math.sqrt(lo*hi)
        if at(mid)[0] < demand:
            lo = mid
        else:
            hi = mid
        if hi/lo < 1.+1e-12:
            break
    return max(0.,at(math.sqrt(lo*hi))[1])/1e6


def lapin_rc_biaxial_screen(n_kn: float, mx_knm: float, my_knm: float,
                            b_mm: float, h_mm: float, d2_mm: float,
                            as_mm2: float, fck_mpa: float, fyk_mpa: float,
                            alpha_cc: float, gamma_c: float, gamma_s: float) -> dict[str, Any]:
    """Port of the reference's section interaction only, no member verdict."""
    mx = abs(_civil_finite(mx_knm,"Mx"))
    my = abs(_civil_finite(my_knm,"My"))
    args = (d2_mm,as_mm2,fck_mpa,fyk_mpa,alpha_cc,gamma_c,gamma_s)
    rx = lapin_rc_moment_resistance(n_kn,b_mm,h_mm,*args)
    ry = lapin_rc_moment_resistance(n_kn,h_mm,b_mm,*args)
    nrd = (b_mm*h_mm*alpha_cc*fck_mpa/gamma_c+as_mm2*fyk_mpa/gamma_s)/1000.
    r = max(0.,n_kn)/nrd
    exponent = 1. if r <= .1 else 1.+(r-.1)*.5/.6 if r <= .7 else min(2.,1.5+(r-.7)*.5/.3)
    ratio = ((mx/rx)**exponent+(my/ry)**exponent)**(1./exponent) if rx and ry else None
    return {"compression_positive_kn":n_kn,"moments_abs_knm":[mx,my],
            "reference_moment_resistance_knm":[rx,ry],"reference_exponent":exponent,
            "utilization":ratio,"within_reference_section_screen":ratio is not None and ratio <= 1.,
            "capacity_approval":False}


def thai_2567_roof_deflection_limit_mm(span_mm: float, ceiling: str,
                                      effect: str, *, cantilever: bool = False) -> float:
    """MOI notification 30 Aug 2567, clause 8, Table 1, roof members, p.43.
    L is the actual support span, or twice the actual cantilever length.
    Does not select the ceiling type or establish the load combinations.
    """
    span = _civil_finite(span_mm, "actual support span")
    limits = {"plastered": {"live": 360, "wind": 360, "dead_plus_live": 240},
              "unplastered": {"live": 240, "wind": 240, "dead_plus_live": 180},
              "none": {"live": 180, "wind": 180, "dead_plus_live": 120}}
    if span <= 0 or ceiling not in limits or effect not in limits[ceiling] or type(cantilever) is not bool:
        raise ValueError("CIVIL_RESISTANCE: invalid roof deflection basis")
    return span * (2 if cantilever else 1) / limits[ceiling][effect]
