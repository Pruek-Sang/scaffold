"""Civil Level 2 Profile & Thai Ministerial Regulation B.E. 2566 Load Basis.

Single source of truth for:
- Thai residential concrete/steel material constants (TIS 24-2559 / TIS 20-2559)
- Thai Ministerial Regulation B.E. 2566 (พ.ศ. 2566) occupancy live loads
  (specifically passenger car parking = 300 kgf/m² = 2.942 kN/m² -> 48.543 kN for 16.50 m²)
- Water tank empty vs full service loads without ad-hoc 1.3x double-factoring
- Explicit provenance status (``site_verified`` | ``profile_assumed`` | ``needs_site_data``)
  shared identically by C3, C4, STR-CALC, REBAR-SCHEDULE, and BOQ-CONC.
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from typing import Any

CIVIL_METHOD_VERSION_V2 = "TH_RESIDENTIAL_RC_LEVEL2/2"
CIVIL_V2_PROFILE_SCHEMA = "scaffold.civil_v2_profile/2"

# Standard gravity for converting Thai kgf/m² statutory values to kN/m².
# Ministerial Reg. B.E. 2566 Clause 11 passenger car parking = 300 kgf/m².
# Using 300 * 9.80665 / 1000 = 2.941995 -> canonical 3-decimal statutory value 2.942 kN/m²
# so 16.50 m² * 2.942 kN/m² = 48.543 kN exact.
PASSENGER_PARKING_LL_KN_M2 = 2.942

# Thai Ministerial Regulation B.E. 2566 Clauses 9–14 (kN/m², SI)
THAI_2566_LIVE_LOADS_KN_M2: dict[str, dict[str, Any]] = {
    "bedroom": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential dwelling rooms, 200 kgf/m²)",
    },
    "living_room": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential living/dining, 200 kgf/m²)",
    },
    "dining_room": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential living/dining, 200 kgf/m²)",
    },
    "bathroom": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential sanitary room, 200 kgf/m²)",
    },
    "kitchen": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential kitchen, 200 kgf/m²)",
    },
    "utility": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Residential utility/laundry, 200 kgf/m²)",
    },
    "hallway": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Private residential hallway, 200 kgf/m²)",
    },
    "corridor": {
        "live_load_kn_m2": 3.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 10 (Public/shared corridor, 300 kgf/m²)",
    },
    "stair": {
        "live_load_kn_m2": 3.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 10 (Residential stair/landing, 300 kgf/m²)",
    },
    "balcony": {
        "live_load_kn_m2": 2.5,
        "clause": "Ministerial Reg. B.E. 2566 Clause 10 (Residential balcony, 250 kgf/m²)",
    },
    "parking": {
        "live_load_kn_m2": PASSENGER_PARKING_LL_KN_M2,
        "clause": "Ministerial Reg. B.E. 2566 Clause 11 (Passenger car parking, 300 kgf/m² = 2.942 kN/m²)",
    },
    "roof": {
        "live_load_kn_m2": 0.5,
        "clause": "Ministerial Reg. B.E. 2566 Clause 12 (Inaccessible pitched roof, 50 kgf/m²)",
    },
    "roof_flat": {
        "live_load_kn_m2": 1.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 12 (Accessible/flat roof slab, 100 kgf/m²)",
    },
    "canopy": {
        "live_load_kn_m2": 1.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 12 (Canopy/awning, 100 kgf/m²)",
    },
    "terrace": {
        "live_load_kn_m2": 2.0,
        "clause": "Ministerial Reg. B.E. 2566 Clause 12 (Usable roof deck/terrace, 200 kgf/m²)",
    },
}

DEFAULT_CIVIL_V2_PROFILE: dict[str, Any] = {
    "schema": CIVIL_V2_PROFILE_SCHEMA,
    "method_version": CIVIL_METHOD_VERSION_V2,
    "design_code": "Thai Ministerial Reg. B.E. 2566 + EIT 1008-38 + ACI 318-19",
    "materials": {
        "structural_system": "Reinforced Concrete (RC) Frame",
        "concrete_grade_ksc": 240.0,
        "fc_mpa": round(240.0 * 0.0980665, 3),  # 23.536 MPa cylinder
        "concrete_unit_weight_kn_m3": 24.0,
        "masonry_unit_weight_kn_m3": 18.0,
        "main_rebar_grade": "SD40",
        "fy_main_mpa": 390.0,  # TIS 24-2559 SD40 min yield 390 MPa
        "tie_rebar_grade": "SR24",
        "fy_tie_mpa": 235.0,  # TIS 20-2559 SR24 min yield 235 MPa
        "es_mpa": 200_000.0,
        "steel_unit_weight_kg_m3": 7850.0,
    },
    "covers_mm": {
        "footing_earth": 75.0,
        "grade_beam_formed": 50.0,
        "beam_column": 40.0,
        "slab": 25.0,
    },
    "superimposed_dead_load_kn_m2": {
        "floor_finish": 1.0,
        "ceiling_mep": 0.5,
        "partition_allowance": 1.0,
    },
    "soil": {
        "allowable_bearing_kpa": 80.0,
        "basis": "gross",
        "source_status": "profile_assumed",
        "soil_test_required": True,
        "soft_clay_pile_threshold_kpa": 50.0,
        "default_pile_safe_load_kn": 200.0,
        "default_pile_diameter_mm": 220.0,
        "note": "Default 80 kPa gross allowable bearing — soil boring log required before construction.",
    },
    "seismic": {
        "standard": "DPT 1301/1302-61 (TIS 1301-2562)",
        "status": "NEEDS_SITE_DATA",
        "province": None,
        "soil_class": None,
        "sds_g": None,
        "sd1_g": None,
        "note": "Site province and soil class not provided — seismic base shear pending site data.",
    },
    "framing_policy": {
        "target_min_span_m": 2.5,
        "target_max_span_m": 5.5,
        "default_column_section_m": 0.20,
        "default_beam_width_m": 0.20,
        "default_slab_thickness_m": 0.15,
        "parking_slab_mode": "slab_on_ground",
        "foundation_mode": "auto",  # auto | isolated | combined | pile_cap
    },
    "roof_purlin_defaults": {
        "section_name": "C150x50x20x2.3",
        "fy_mpa": 450.0,
        "fu_mpa": 480.0,
        "e_mpa": 203_000.0,
        "purlin_spacing_m": 1.2,
        "deflection_limit_ratio": 180.0,
    },
}

# Representative Thai DPT 1301/1302-61 provincial Ss/S1 table (g) when user explicitly
# specifies a province in Brief/Prompt. Always flagged as preliminary site-class check.
THAI_SEISMIC_PROVINCE_PRESETS: dict[str, dict[str, float | str]] = {
    "bangkok": {"zone": "Bangkok Basin (Soft Clay)", "sds_g": 0.30, "sd1_g": 0.24, "soil_class": "E"},
    "chiang_mai": {"zone": "Northern High Seismic", "sds_g": 0.65, "sd1_g": 0.32, "soil_class": "D"},
    "chiang_rai": {"zone": "Northern High Seismic", "sds_g": 0.85, "sd1_g": 0.40, "soil_class": "D"},
    "kanchanaburi": {"zone": "Western Fault Zone", "sds_g": 0.60, "sd1_g": 0.30, "soil_class": "D"},
    "phuket": {"zone": "Southern Andaman", "sds_g": 0.35, "sd1_g": 0.18, "soil_class": "D"},
    "chonburi": {"zone": "Eastern Low Seismic", "sds_g": 0.15, "sd1_g": 0.08, "soil_class": "D"},
    "khon_kaen": {"zone": "Northeastern Low Seismic", "sds_g": 0.12, "sd1_g": 0.06, "soil_class": "D"},
    "nakhon_ratchasima": {"zone": "Northeastern Low Seismic", "sds_g": 0.14, "sd1_g": 0.07, "soil_class": "D"},
}


def _finite_positive(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if math.isfinite(f) and f > 0 else None


def resolve_civil_v2_profile(spec: dict[str, Any]) -> dict[str, Any]:
    """Build a frozen, deterministic Civil Level 2 profile from spec + optional Prompt/Brief fields."""
    profile = deepcopy(DEFAULT_CIVIL_V2_PROFILE)
    civil_spec = spec.get("civil")
    civil_spec = civil_spec if isinstance(civil_spec, dict) else {}

    # 1. Soil bearing & pile parameters (optional Prompt/Brief fields)
    explicit_qa = _finite_positive(
        civil_spec.get("soil_bearing_kpa")
        if civil_spec.get("soil_bearing_kpa") is not None
        else spec.get("soil_bearing_kpa")
    )
    if explicit_qa is not None:
        profile["soil"]["allowable_bearing_kpa"] = round(explicit_qa, 3)
        # The input is untyped JSON. A truthy string such as "false" is not verification.
        verified = civil_spec.get("soil_report_verified") is True
        profile["soil"]["source_status"] = "site_verified" if verified else "user_specified"
        profile["soil"]["soil_test_required"] = not verified
        profile["soil"]["note"] = (
            f"User/spec allowable bearing {explicit_qa:g} kPa "
            f"({'verified' if not profile['soil']['soil_test_required'] else 'confirm with boring log'})."
        )

    elif (regional_qa := _finite_positive(civil_spec.get("regional_bearing_kpa"))) is not None:
        profile["soil"].update({
            "allowable_bearing_kpa": regional_qa,
            "source_status": "profile_assumed",
            "soil_test_required": True,
            "note": f"Regional draft soil bearing {regional_qa:g} kPa. Site bearing not verified.",
        })

    explicit_pile_q = _finite_positive(
        civil_spec.get("pile_capacity_kn")
        if civil_spec.get("pile_capacity_kn") is not None
        else spec.get("pile_capacity_kn")
    )
    if explicit_pile_q is not None:
        profile["soil"]["default_pile_safe_load_kn"] = round(explicit_pile_q, 3)

    # 2. Foundation & parking slab modes (optional Prompt/Brief fields)
    foundation_mode = str(
        civil_spec.get("foundation_mode")
        or spec.get("foundation_mode")
        or "auto"
    ).strip().lower()
    if foundation_mode in {"auto", "isolated", "combined", "pile_cap"}:
        profile["framing_policy"]["foundation_mode"] = foundation_mode

    parking_mode = str(
        civil_spec.get("parking_slab_mode")
        or spec.get("parking_slab_mode")
        or "slab_on_ground"
    ).strip().lower()
    if parking_mode in {"slab_on_ground", "suspended"}:
        profile["framing_policy"]["parking_slab_mode"] = parking_mode

    slab_t = _finite_positive(civil_spec.get("slab_thickness_m"))
    if slab_t is not None:
        profile["framing_policy"]["default_slab_thickness_m"] = round(slab_t, 4)

    # 3. Seismic provenance (explicitly synchronized across C3 and STR-CALC)
    province_raw = (
        civil_spec.get("seismic_province")
        or spec.get("seismic_province")
        or (civil_spec.get("seismic", {}).get("province") if isinstance(civil_spec.get("seismic"), dict) else None)
    )
    if isinstance(province_raw, str) and province_raw.strip():
        key = province_raw.strip().lower().replace(" ", "_").replace("-", "_")
        preset = THAI_SEISMIC_PROVINCE_PRESETS.get(key)
        if preset is not None:
            profile["seismic"] = {
                "standard": "DPT 1301/1302-61 (TIS 1301-2562)",
                "status": "PRELIMINARY_PROVINCE_BASIS",
                "province": province_raw.strip(),
                "zone": preset["zone"],
                "soil_class": preset["soil_class"],
                "sds_g": float(preset["sds_g"]),
                "sd1_g": float(preset["sd1_g"]),
                "note": f"Preliminary DPT 1301/1302-61 preset for {province_raw.strip()}; confirm site class.",
            }
        else:
            profile["seismic"]["province"] = province_raw.strip()
            profile["seismic"]["note"] = (
                f"Province '{province_raw.strip()}' not in preset table — site Ss/S1 and soil class required."
            )
    elif isinstance(civil_spec.get("seismic"), dict):
        s_in = civil_spec["seismic"]
        sds = _finite_positive(s_in.get("sds_g"))
        sd1 = _finite_positive(s_in.get("sd1_g"))
        if sds is not None and sd1 is not None:
            profile["seismic"] = {
                "standard": "DPT 1301/1302-61 (TIS 1301-2562)",
                "status": "SITE_SPECIFIED",
                "province": str(s_in.get("province") or "Custom"),
                "soil_class": str(s_in.get("soil_class") or "D"),
                "sds_g": round(sds, 4),
                "sd1_g": round(sd1, 4),
                "note": "Explicit site seismic parameters supplied in spec.",
            }

    # 4. Roof purlin section override
    purlin_sec = civil_spec.get("roof_purlin_section") or spec.get("roof_purlin_section")
    if isinstance(purlin_sec, str) and purlin_sec.strip():
        profile["roof_purlin_defaults"]["section_name"] = purlin_sec.strip()
        profile["roof_purlin_defaults"]["source_status"] = "user_specified"

    encoded = json.dumps(profile, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    profile["profile_hash"] = hashlib.sha256(encoded).hexdigest()
    return profile


def resolve_room_occupancy_load(
    *,
    room_id: str,
    room_code: str,
    room_type: str,
    area_m2: float,
    floor_number: int,
    parking_slab_mode: str = "slab_on_ground",
) -> dict[str, Any]:
    """Compute unrounded service live load with full statutory provenance."""
    if area_m2 < 0 or not math.isfinite(area_m2):
        raise ValueError(f"Room {room_id} area must be non-negative finite float.")
    normalized = str(room_type or "living_room").strip().lower()
    entry = THAI_2566_LIVE_LOADS_KN_M2.get(
        normalized,
        {
            "live_load_kn_m2": 2.0,
            "clause": "Ministerial Reg. B.E. 2566 Clause 9 (Default residential room, 200 kgf/m²)",
        },
    )
    ll_kpa = float(entry["live_load_kn_m2"])
    # Preserve full exact floating-point product (e.g. 16.50 * 2.942 = 48.543 kN)
    ll_exact_kn = area_m2 * ll_kpa

    support_path = "suspended_slab"
    if normalized == "parking" and floor_number == 1 and parking_slab_mode == "slab_on_ground":
        support_path = "slab_on_ground"

    return {
        "room_id": room_id,
        "room_code": room_code,
        "room_type": normalized,
        "floor_number": floor_number,
        "area_m2": area_m2,
        "live_load_kn_m2": ll_kpa,
        "live_load_exact_kn": ll_exact_kn,
        "live_load_display_kn": round(ll_exact_kn, 3),
        "support_path": support_path,
        "clause_ref": str(entry["clause"]),
        "unit": "kN",
    }


def resolve_equipment_loads(
    *,
    water_tank_volume_l: float,
    water_tank_empty_kn: float = 0.5,
    water_tank_placement: str = "ground_pad",
    dynamic_factor_override: float | None = None,
    dynamic_factor_reason: str | None = None,
    solar_panel_count: int = 0,
    solar_panel_mass_kg: float = 22.0,
    solar_rail_mass_kg_per_panel: float = 3.0,
    hvac_outdoor_units: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Resolve unfactored service equipment loads with explicit empty/full states.

    Unlike legacy V1 (which silently multiplied water tank load by 1.3 before 1.4D),
    V2 stores exact unfactored service dead/fluid weights and only applies a dynamic
    multiplier when an explicit engineering justification is provided.
    """
    if water_tank_volume_l < 0 or water_tank_empty_kn < 0:
        raise ValueError("Water tank volume and empty weight must be non-negative.")

    water_weight_kn = (water_tank_volume_l / 1000.0) * 9.80665
    tank_empty_service_kn = water_tank_empty_kn if water_tank_volume_l > 0 else 0.0
    tank_full_service_kn = tank_empty_service_kn + water_weight_kn

    if dynamic_factor_override is not None:
        if dynamic_factor_override < 1.0 or not (dynamic_factor_reason and dynamic_factor_reason.strip()):
            raise ValueError(
                "Equipment dynamic_factor_override >= 1.0 requires an explicit dynamic_factor_reason."
            )
        applied_factor = float(dynamic_factor_override)
        factor_note = dynamic_factor_reason.strip()
    else:
        applied_factor = 1.0
        factor_note = "Unfactored service mass (factored once in ULS load combinations; no ad-hoc 1.3x)."

    tank_effective_service_kn = tank_full_service_kn * applied_factor

    # Solar PV arrays on roof
    solar_panels_kg = max(0, int(solar_panel_count)) * max(0.0, float(solar_panel_mass_kg))
    solar_rails_kg = max(0, int(solar_panel_count)) * max(0.0, float(solar_rail_mass_kg_per_panel))
    solar_service_dead_kn = (solar_panels_kg + solar_rails_kg) * 9.80665 / 1000.0

    # HVAC outdoor condensing units
    units = hvac_outdoor_units or []
    hvac_items: list[dict[str, Any]] = []
    hvac_total_kn = 0.0
    for idx, unit in enumerate(units, start=1):
        mass_kg = max(0.0, float(unit.get("mass_kg", 0.0)))
        weight_kn = mass_kg * 9.80665 / 1000.0
        placement = str(unit.get("placement") or "ground_bracket")
        hvac_total_kn += weight_kn
        hvac_items.append(
            {
                "unit_id": str(unit.get("id") or f"CDU-{idx:02d}"),
                "model": str(unit.get("model") or "residential_split_cdu"),
                "mass_kg": mass_kg,
                "service_dead_kn": weight_kn,
                "placement": placement,
            }
        )

    return {
        "water_tank": {
            "volume_l": water_tank_volume_l,
            "placement": water_tank_placement,  # ground_pad | roof_frame
            "empty_service_kn": tank_empty_service_kn,
            "water_fluid_kn": water_weight_kn,
            "full_service_kn": tank_full_service_kn,
            "dynamic_factor": applied_factor,
            "dynamic_factor_note": factor_note,
            "effective_service_kn": tank_effective_service_kn,
            "transfers_to_building_footings": water_tank_placement != "ground_pad",
        },
        "solar": {
            "panel_count": max(0, int(solar_panel_count)),
            "panel_mass_kg": solar_panel_mass_kg,
            "rail_mass_kg_per_panel": solar_rail_mass_kg_per_panel,
            "service_dead_kn": solar_service_dead_kn,
            "placement": "roof_framing",
        },
        "hvac": {
            "units": hvac_items,
            "service_dead_kn": hvac_total_kn,
        },
    }
