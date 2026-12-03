"""Rule-based brief parsing and controlled-catalog mapping.

This layer intentionally does not call an LLM. It gives the backend a stable,
testable contract before RAG or future LLM enrichment runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal
from src.shared.utils.site_dimensions import SQM_PER_SQWAH, rectangular_area_conflict

from src.ai.contracts.brief_state_contract import (
    apply_engineer_confirmation_decision,
    classify_short_answer,
    engineer_confirmation_is_resolved,
    text_has_engineer_confirmation_context,
)

_SourceStatus = Literal["verified", "inferred", "needs_data", "preliminary"]


CRITICAL_FIELDS = [
    "plot_width",
    "plot_depth",
    "road_orientation",
    "north_direction",
    "parking_count",
    "budget_range",
    "number_of_users",
]


_ROAD_WIDTH = re.compile(
    r"(?:ถนน(?:\s*กว้าง)?|\broad(?:\s+width)?\b)\s*(?:is\s+|[=:]\s*)?"
    r"(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class BriefMappingResult:
    """Structured mapping result saved to bim.brief_mapping_runs."""

    mode: str
    mapping: dict[str, Any]
    unresolved: list[str] = field(default_factory=list)
    confidence: dict[str, float] = field(default_factory=dict)
    follow_up_questions: list[str] = field(default_factory=list)
    source_status: dict[str, _SourceStatus] = field(default_factory=dict)


def detect_input_mode(content: str, explicit_tier: str | None = None, input_type: str = "text") -> str:
    """Apply the documented Brief/Detailed/Structured mode detection contract."""

    if explicit_tier in {"brief", "detailed", "structured"}:
        return explicit_tier
    if input_type in {"json", "form", "file_upload"}:
        return "structured"
    marker_count = sum(content.count(marker) for marker in ["\n-", "\n*", ":", "{", "["])
    if len(content) < 200:
        return "brief"
    if marker_count >= 3 and len(content) > 500:
        return "detailed"
    return "brief"


def map_brief_text(content: str, *, explicit_tier: str | None = None, input_type: str = "text") -> BriefMappingResult:
    """Map natural language into controlled keys and unresolved fields."""

    mode = detect_input_mode(content, explicit_tier, input_type)
    text = content.strip()
    program = _parse_program_wide(text)
    site = _parse_site_wide(text)
    # Capture the access requirement only when the brief actually mentions
    # vehicle access. An unrelated direction elsewhere must not set its side.
    access_terms = r"(?:ทางรถเข้า|ทางเข้ารถ|รถเข้า(?:ออก)?(?:ข้างบ้าน|ด้านข้าง|ฝั่ง|ด้าน|ทาง))"
    excluded = re.search(r"(?:ไม่เอา|ไม่ต้องการ|ห้าม|ไม่ให้)\s*(?:ทาง)?รถเข้า", text)
    if re.search(access_terms, text) and not excluded:
        site["vehicle_access_requested"] = True
        choices = set(re.findall(
            rf"{access_terms}\s*(?:บ้าน|ข้างบ้าน|ด้านข้าง)?\s*(?:ทาง|ฝั่ง|ด้าน|ข้าง)?\s*(ซ้าย|ขวา)", text,
        ))
        both_sides = re.search(r"(ซ้าย|ขวา)\s*(?:หรือ|และ|/)\s*(?:ฝั่ง|ด้าน)?(?:ขวา|ซ้าย)", text)
        if len(choices) == 1 and not both_sides:
            site["vehicle_access_side"] = {"ซ้าย": "left", "ขวา": "right"}[choices.pop()]
    engineering = _parse_engineering(text)
    defaults = _baseline_defaults()
    mapping: dict[str, Any] = {
        "source": {"input_type": input_type, "mode": mode},
        "program": program,
        "site": site,
        "engineering": engineering,
        "catalog": _map_catalog_keys(text),
        "defaults": defaults,
        "roof": _parse_roof(text),
        "solar": _parse_solar(text),
    }
    # Override baseline defaults with explicit engineering values
    _merge_engineering_defaults(mapping)
    mapping["structure"] = _derive_structure(mapping)
    # Calculate setbacks from site/program data and add to the mapping
    mapping["site"].update(_calculate_setbacks(mapping))
    mapping["site"].update(_derive_site_aliases(mapping["site"]))
    # Resolve north_direction (Bug #2) and engineer acknowledgement (Bug #3) so
    # these fields can leave `unresolved` when the user actually answers them.
    north_dir = _parse_north_direction(text, mapping["site"])
    if north_dir is not None:
        mapping["site"]["north_direction"] = north_dir
    engineer_decision = _parse_engineer_decision(text)
    if engineer_decision is not None:
        apply_engineer_confirmation_decision(mapping, engineer_decision)
    unresolved = _unresolved_fields(mapping)
    confidence = _confidence(mapping, unresolved)
    questions = _follow_up_questions(unresolved)
    source_status = _compute_source_status(mapping, unresolved)
    return BriefMappingResult(
        mode=mode,
        mapping=mapping,
        unresolved=unresolved,
        confidence=confidence,
        follow_up_questions=questions,
        source_status=source_status,
    )


_NUMBER_WORDS: dict[str, float] = {
    "zero": 0,
    "one": 1,
    "single": 1,
    "a": 1,
    "an": 1,
    "two": 2,
    "double": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}
_NUMBER_TOKEN = (
    r"(\d+(?:\.\d+)?|zero|one|single|two|double|three|four|five|six|"
    r"seven|eight|nine|ten|eleven|twelve)"
)


def _parse_program(text: str) -> dict[str, Any]:
    return {
        "floor_count": _first_int(text, [r"(\d+)\s*(?:ชั้น|floor)"]),
        "bedroom_count": _first_int(text, [r"(\d+)\s*(?:ห้องนอน|bed(?:room)?s?)"]),
        "bathroom_count": _first_int(text, [r"(\d+)\s*(?:ห้องน้ำ|bath(?:room)?s?)"]),
        "occupant_count": _first_int(text, [r"(?:อยู่|ผู้อยู่อาศัย)?\s*(\d+)\s*คน"]),
        "parking_count": _first_int(text, [r"(?:จอดรถ|ที่จอดรถ)\s*(\d+)\s*คัน", r"(\d+)\s*คัน"]),
        "budget_million_thb": _budget_million(text),
        "layout_variant": _layout_variant(text),
    }


def _layout_variant(text: str) -> str | None:
    """Extract an explicit preliminary room-layout intent.

    Left/right is accepted only with a layout or wet-room term so unrelated
    directions in the site brief cannot silently move the room program.
    """

    lower = text.casefold()
    left_patterns = (
        r"(?:wet[\s_-]*core|bathrooms?|kitchens?|ห้องน้ำ|ห้องครัว|ครัว).{0,32}(?:left|ฝั่งซ้าย|ด้านซ้าย)",
        r"(?:left|ฝั่งซ้าย|ด้านซ้าย).{0,32}(?:wet[\s_-]*core|bathrooms?|kitchens?|ห้องน้ำ|ห้องครัว|ครัว)",
        r"(?:layout|แบบผัง|ผัง)\s*(?:a|เอ)\b",
    )
    right_patterns = (
        r"(?:wet[\s_-]*core|bathrooms?|kitchens?|ห้องน้ำ|ห้องครัว|ครัว).{0,32}(?:right|ฝั่งขวา|ด้านขวา)",
        r"(?:right|ฝั่งขวา|ด้านขวา).{0,32}(?:wet[\s_-]*core|bathrooms?|kitchens?|ห้องน้ำ|ห้องครัว|ครัว)",
        r"(?:layout|แบบผัง|ผัง)\s*(?:b|บี)\b",
    )
    if any(re.search(pattern, lower, flags=re.IGNORECASE) for pattern in left_patterns):
        return "wet_core_left"
    if any(re.search(pattern, lower, flags=re.IGNORECASE) for pattern in right_patterns):
        return "wet_core_right"
    if re.search(r"(?:layout|แบบผัง|ผัง).{0,16}(?:area[\s_-]*rows?|เรียงตามพื้นที่)", lower):
        return "area_rows"
    return None


def _parse_site(text: str) -> dict[str, Any]:
    return {
        "land_area_sqw": _first_float(text, [
            r"(\d+(?:\.\d+)?)\s*(?:ตร\.ว\.|ตารางวา|ตรวา|ตร\.วา|ตาราง\s*วา)",
            r"(\d+(?:\.\d+)?)\s*(?:sqw\b|sq\.?\s*w(?:ah|a)?|วา)\b",
        ]),
        "front_orientation": _orientation(text),
        "plot_width_m": _first_float(text, [r"(?:กว้าง|หน้ากว้าง)\s*(\d+(?:\.\d+)?)\s*(?:ม\.|เมตร|m)"]),
        "plot_depth_m": _first_float(text, [r"(?:ลึก|ยาว)\s*(\d+(?:\.\d+)?)\s*(?:ม\.|เมตร|m)"]),
    }


def _parse_program_wide(text: str) -> dict[str, Any]:
    """Parse common Thai/English brief variants into the canonical program map."""

    program = _parse_program(text)
    program["floor_count"] = program.get("floor_count") or _first_int(text, [
        rf"{_NUMBER_TOKEN}\s*[- ]?(?:story|stories|storey|storeys|floor|floors)\b",
        rf"(?:house|home)\s*(?:with|of)?\s*{_NUMBER_TOKEN}\s*[- ]?(?:story|stories|storey|storeys)\b",
    ])
    program["bedroom_count"] = program.get("bedroom_count") or _first_int(text, [
        rf"{_NUMBER_TOKEN}\s*(?:bedrooms?|beds?)\b",
    ])
    program["bathroom_count"] = program.get("bathroom_count") or _first_int(text, [
        rf"{_NUMBER_TOKEN}\s*(?:bathrooms?|baths?)\b",
    ])
    program["occupant_count"] = program.get("occupant_count") or _first_int(text, [
        rf"{_NUMBER_TOKEN}\s*(?:people|persons|occupants?)\b",
    ])
    program["parking_count"] = program.get("parking_count") or _first_int(text, [
        rf"{_NUMBER_TOKEN}\s*(?:cars?|parking\s*spaces?|car\s*parks?)\b",
    ])
    return program


def _parse_site_wide(text: str) -> dict[str, Any]:
    """Parse site data and expose aliases used by live artifact evidence."""

    road_widths = {float(value) for value in _ROAD_WIDTH.findall(text)}
    lot_text = _ROAD_WIDTH.sub(" ", text)
    site = _parse_site(lot_text)
    if len(road_widths) == 1:
        road_width, = road_widths
        if 0 < road_width < float("inf"):
            site["road_width_m"] = road_width
    site["land_area_sqw"] = site.get("land_area_sqw") or _first_float(text, [
        r"(?:lot|land|site)\s*(?:area)?\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:square\s*wah|sq\.?\s*wah|sqw)\b",
        r"(\d+(?:\.\d+)?)\s*(?:square\s*wah|sq\.?\s*wah|sqw)\b",
    ])
    site["plot_width_m"] = site.get("plot_width_m") or _first_float(lot_text, [
        r"(?:lot|plot|site)?\s*(?:width|frontage)\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b",
        r"(\d+(?:\.\d+)?)\s*m\s*(?:wide|frontage)\b",
    ])
    site["plot_depth_m"] = site.get("plot_depth_m") or _first_float(text, [
        r"(?:lot|plot|site)?\s*(?:depth|length)\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b",
        r"(\d+(?:\.\d+)?)\s*m\s*(?:deep|long)\b",
    ])
    return site


def _parse_roof(text: str) -> dict[str, Any]:
    lower = text.lower()
    mentioned = any(term in lower for term in ["roof", "gable", "hip", "flat", "skillion", "solar"])
    if not mentioned:
        return {}

    roof_type = "gable_roof"
    if "hip" in lower:
        roof_type = "hip_roof"
    elif "flat" in lower:
        roof_type = "flat_roof"
    elif "skillion" in lower or "shed roof" in lower:
        roof_type = "skillion_roof"

    slope = _first_float(text, [
        r"(?:roof\s*)?slope\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:deg|degree|degrees)?\b",
        r"(\d+(?:\.\d+)?)\s*(?:deg|degree|degrees)\s*(?:roof\s*)?slope\b",
    ]) or 25.0
    material = "metal_sheet_solar_ready" if "solar" in lower else "metal_sheet"
    return {
        "type": roof_type,
        "roof_type": roof_type,
        "slope": slope,
        "roof_slope": slope,
        "material": material,
        "roof_material": material,
        "solar_ready": "solar" in lower,
        "source_status": "user_provided" if "roof" in lower else "assumption",
    }


def _parse_solar(text: str) -> dict[str, Any]:
    """Extract explicit Solar intent and sizing inputs without inventing defaults."""

    lower = text.casefold()
    if not re.search(r"\bsolar\b|โซลาร์|โซลาเซลล์|โซล่าเซลล์", lower):
        return {}

    explicit_none = bool(
        re.search(
            r"\b(?:no|without)\s+solar\b|\bsolar\s+(?:none|excluded)\b|"
            r"(?:ไม่ติด|ไม่เอา|ไม่มี)\s*(?:solar|โซลาร์|โซลาเซลล์|โซล่าเซลล์)",
            lower,
        )
    )
    explicit_ready = bool(
        re.search(
            r"\bsolar[\s-]*ready\b|(?:เผื่อ|เตรียม|รองรับ).{0,24}"
            r"(?:solar|โซลาร์|โซลาเซลล์|โซล่าเซลล์)",
            lower,
        )
    )
    intent = "none" if explicit_none else "ready" if explicit_ready else "installed"
    system_type = (
        "off_grid"
        if re.search(r"\boff[\s-]*grid\b|ออฟกริด", lower)
        else "on_grid"
    )
    result: dict[str, Any] = {
        "intent": intent,
        "system_type": system_type,
    }

    numeric_patterns: tuple[tuple[str, tuple[str, ...]], ...] = (
        (
            "ac_hours_per_day",
            (
                (
                    r"(?:\bAC\b|air\s*condition(?:er|ing)?s?).{0,20}?"
                    r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\s*/?\s*day"
                ),
            ),
        ),
        (
            "ev_kwh_per_day",
            (
                r"\bEV\b.{0,20}?(\d+(?:\.\d+)?)\s*kWh\s*/?\s*day",
            ),
        ),
        (
            "peak_sun_hours",
            (
                r"peak\s*sun\s*hours?.{0,8}?(\d+(?:\.\d+)?)",
                r"(\d+(?:\.\d+)?)\s*(?:PSH|peak\s*sun\s*hours?)",
            ),
        ),
        (
            "panel_watt",
            (
                r"(\d+(?:\.\d+)?)\s*W(?:att)?\s*(?:PV\s*)?panels?",
                r"panels?.{0,8}?(\d+(?:\.\d+)?)\s*W(?:att)?",
            ),
        ),
        (
            "roof_area_m2",
            (
                (
                    r"(?:usable\s*)?(?:solar\s*)?roof\s*area.{0,8}?"
                    r"(\d+(?:\.\d+)?)\s*(?:m2|m²|sqm)"
                ),
            ),
        ),
        (
            "autonomy_hours",
            (
                r"autonomy.{0,8}?(\d+(?:\.\d+)?)\s*(?:hours?|hrs?)",
            ),
        ),
    )
    for key, patterns in numeric_patterns:
        value = _first_float(text, list(patterns))
        if value is not None:
            result[key] = value

    derate = _first_float(
        text,
        [r"derate.{0,8}?(\d+(?:\.\d+)?)\s*%?"],
    )
    if derate is not None:
        result["derate"] = derate / 100.0 if derate > 1 else derate

    battery_kwh = _first_float(
        text,
        [r"battery.{0,12}?(\d+(?:\.\d+)?)\s*kWh"],
    )
    if battery_kwh is not None:
        result["battery"] = {"capacity_kwh": battery_kwh}
    return result


def _map_catalog_keys(text: str) -> dict[str, Any]:
    lower = text.lower()
    catalog: dict[str, Any] = {}
    if any(term in lower for term in ["โมเดิร์นไทย", "modern thai", "tropical"]):
        catalog["style_profile"] = "tropical_modern_thai"
    elif any(term in lower for term in ["minimal", "มินิมอล"]):
        catalog["style_profile"] = "warm_minimal"

    if any(term in lower for term in ["ผู้สูงอายุ", "elder", "wheelchair", "รถเข็น"]):
        catalog["lifestyle_profile"] = "family_with_elderly"
        catalog["accessibility_profile"] = "elder_friendly"
    elif any(term in lower for term in ["อยู่ 4 คน", "4 คน", "ครอบครัว"]):
        catalog["lifestyle_profile"] = "young_family"

    if any(term in lower for term in ["ครัวไทย", "ทำอาหารหนัก", "heavy cooking"]):
        catalog["kitchen_profile"] = "thai_kitchen_separate"
    elif any(term in lower for term in ["ครัวเปิด", "open kitchen"]):
        catalog["kitchen_profile"] = "open_kitchen"

    if any(term in lower for term in ["ผู้รับเหมา", "contractor", "handoff"]):
        catalog["output_intent"] = "contractor_handoff_pack"
    else:
        catalog["output_intent"] = "owner_concept_pack"

    return catalog


def _baseline_defaults() -> dict[str, Any]:
    return {
        "floor_to_floor_m": {"value": 3.0, "status": "assumption"},
        "ceiling_height_m": {"value": 2.7, "status": "assumption"},
        "external_wall_mm": {"value": 200, "status": "assumption"},
        "internal_wall_mm": {"value": 100, "status": "assumption"},
        "bathroom_fixture_set": {"value": "toilet_sink_shower", "status": "assumption"},
        "water_tank_liters_for_4_people": {"value": 1000, "status": "assumption"},
        "septic_liters": {"value": 1500, "status": "assumption"},
        "pump_head_m": {"value": 25, "status": "assumption"},
        "soil_bearing": {"value": "engineering_review_required", "status": "engineer_review"},
        "hvac_btu_method": {"value": "room_area_x_factor", "status": "assumption"},
    }


def _value_leaf(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def _as_float(value: Any) -> float | None:
    value = _value_leaf(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _derive_structure(mapping: dict[str, Any]) -> dict[str, Any]:
    defaults = mapping.get("defaults", {})
    external_mm = _as_float(defaults.get("external_wall_mm")) or 200.0
    internal_mm = _as_float(defaults.get("internal_wall_mm")) or 100.0
    return {
        "wall_layers": [
            {"name": "exterior_wall", "thickness_mm": external_mm, "status": "assumption"},
            {"name": "interior_partition", "thickness_mm": internal_mm, "status": "assumption"},
        ],
        "wall_thickness": external_mm,
        "external_wall_mm": external_mm,
        "internal_wall_mm": internal_mm,
        "floor_thickness": 150.0,
        "slab_thickness_mm": 150.0,
        "source_status": "assumption",
    }


def _derive_site_aliases(site: dict[str, Any]) -> dict[str, Any]:
    aliases: dict[str, Any] = {}
    land_sqw = _as_float(site.get("land_area_sqw"))
    width_m = _as_float(site.get("plot_width_m"))
    depth_m = _as_float(site.get("plot_depth_m"))

    if width_m is None or depth_m is None:
        if land_sqw is not None:
            area_m2 = land_sqw * SQM_PER_SQWAH
            width_m = width_m or round((area_m2 * 2.0 / 3.0) ** 0.5, 2)
            depth_m = depth_m or round(area_m2 / width_m, 2)
            aliases["lot_dimension_status"] = "assumed_from_area"
        else:
            aliases["lot_dimension_status"] = "needs_data"
    else:
        aliases["lot_dimension_status"] = "user_provided"

    if land_sqw is not None:
        aliases["lot_area"] = land_sqw
        aliases["area_sqwah"] = land_sqw
    if width_m is not None:
        aliases["lot_width"] = width_m
    if depth_m is not None:
        aliases["lot_depth"] = depth_m

    aliases["setback_front"] = site.get("setback_front_m")
    aliases["setback_side"] = site.get("setback_side_m")
    aliases["setback_rear"] = site.get("setback_rear_m")

    if width_m is not None and depth_m is not None:
        aliases["site_boundary_vertices"] = [
            {"vertex_order": 1, "x_m": 0.0, "y_m": 0.0, "properties": {"is_road_frontage": True}},
            {"vertex_order": 2, "x_m": width_m, "y_m": 0.0, "properties": {"is_road_frontage": True}},
            {"vertex_order": 3, "x_m": width_m, "y_m": depth_m, "properties": {"is_road_frontage": False}},
            {"vertex_order": 4, "x_m": 0.0, "y_m": depth_m, "properties": {"is_road_frontage": False}},
        ]
    return aliases


def _parse_engineering(text: str) -> dict[str, Any]:
    """Extract engineering-level fields from structured input."""
    return {
        "floor_to_floor_m": _first_float(text, [
            r"floor[- ]to[- ]floor\s*[=:]\s*(\d+(?:\.\d+)?)\s*m",
            r"ชั้น\s*(?:1|หนึ่ง)\s*ถึง\s*ชั้น\s*(?:2|สอง)\s*[=:]\s*(\d+(?:\.\d+)?)\s*m",
        ]),
        "ceiling_height_m": _first_float(text, [
            r"(?:ฝ้า|เพดาน|ceiling)\s*[=:]\s*(\d+(?:\.\d+)?)\s*m",
        ]),
        "wall_exterior_mm": _first_float(text, [
            r"(?:ผนังนอก|exterior\s*wall|wall\s*ext)\s*[=:]\s*(\d+(?:\.\d+)?)\s*mm",
        ]),
        "wall_interior_mm": _first_float(text, [
            r"(?:ผนังใน|interior\s*wall|wall\s*int)\s*[=:]\s*(\d+(?:\.\d+)?)\s*mm",
        ]),
        "water_tank_l": _first_float(text, [
            r"(?:ถังน้ำ|tank)\s*[=:]\s*(\d+(?:\.\d+)?)\s*[lL]",
        ]),
        "septic_l": _first_float(text, [
            r"(?:septic|บ่อเกรอะ)\s*[=:]\s*(\d+(?:\.\d+)?)\s*[lL]",
        ]),
        "pump_head_m": _first_float(text, [
            r"(?:pump|ปั๊ม)\s*[=: ]*(?:ประมาณ\s*)?(\d+(?:\.\d+)?)\s*m\s*(?:head)?",
        ]),
        "soil_bearing_kpa": _first_float(text, [
            r"(?:soil\s*bearing|bearing\s*capacity|กำลังดิน)\s*[=:]\s*(\d+(?:\.\d+)?)\s*(?:t/m²|kpa|kPa)",
        ]),
    }


def _merge_engineering_defaults(mapping: dict[str, Any]) -> None:
    """Override baseline defaults with explicit engineering values when provided."""
    eng = mapping.get("engineering", {})
    defaults = mapping.get("defaults", {})

    # Map engineering keys → defaults keys
    eng_to_default: dict[str, str] = {
        "floor_to_floor_m": "floor_to_floor_m",
        "ceiling_height_m": "ceiling_height_m",
        "wall_exterior_mm": "external_wall_mm",
        "wall_interior_mm": "internal_wall_mm",
        "water_tank_l": "water_tank_liters_for_4_people",
        "septic_l": "septic_liters",
        "pump_head_m": "pump_head_m",
        "soil_bearing_kpa": "soil_bearing",
    }

    for eng_key, default_key in eng_to_default.items():
        value = eng.get(eng_key)
        if value is not None and default_key in defaults:
            defaults[default_key] = {"value": value, "status": "user_provided"}


def _calculate_setbacks(mapping: dict[str, Any]) -> dict[str, Any]:
    """Calculate legal setbacks based on Thai building regulations.

    Simplified rules:
    - Front: depends on road width (min 3m for roads >= 10m, min 2m for smaller roads)
    - Side: min 2m or 10% of building height, whichever is greater
    - Rear: min 2m
    - Corner lot: front setback follows road width rule for BOTH streets
    """
    program = mapping.get("program", {})

    road_width = mapping["site"].get("road_width_m")

    building_height_m: float | None = None
    if program.get("floor_count"):
        building_height_m = float(program["floor_count"]) * 3.0  # rough estimate

    # Front setback
    front_min = 3.0  # default
    if road_width is not None:
        if road_width < 10:
            front_min = 2.0
        elif road_width < 18:
            front_min = 3.0
        else:
            front_min = 5.0

    # Side setback
    side_min = 2.0
    if building_height_m is not None:
        side_min = max(2.0, building_height_m * 0.10)

    return {
        "setback_front_m": {"value": front_min, "status": "code_calculated", "rule": "กฎกระทรวง ฉ.55 ข้อ 41"},
        "setback_side_m": {"value": side_min, "status": "code_calculated", "rule": "กฎกระทรวง ฉ.55 ข้อ 41"},
        "setback_rear_m": {"value": 2.0, "status": "code_calculated", "rule": "กฎกระทรวง ฉ.55 ข้อ 41"},
    }


def _site_area_conflict(mapping: dict[str, Any]) -> dict[str, float] | None:
    site = mapping.get("site", {})
    return rectangular_area_conflict(_as_float(site.get("plot_width_m")),
        _as_float(site.get("plot_depth_m")), _as_float(site.get("land_area_sqw")))


def _unresolved_fields(mapping: dict[str, Any]) -> list[str]:
    unresolved: list[str] = []
    site = mapping.get("site", {})
    if site.get("vehicle_access_requested") and site.get("vehicle_access_side") not in ("left", "right"):
        unresolved.append("vehicle_access_side")
    program = mapping.get("program", {})
    if site.get("plot_width_m") is None:
        unresolved.append("plot_width")
    if site.get("plot_depth_m") is None:
        unresolved.append("plot_depth")
    if site.get("land_area_sqw") is None:
        unresolved.append("land_area_sqw")
    if _site_area_conflict(mapping) is not None:
        unresolved.append("site_area_consistency")
    if site.get("front_orientation") is None:
        unresolved.append("road_orientation")
    # north_direction is resolvable (Bug #2): ask only while orientation is known
    # AND no explicit north value has been derived/provided. Once resolved it
    # leaves `unresolved` instead of being asked forever.
    if site.get("front_orientation") is not None and site.get("north_direction") is None:
        unresolved.append("north_direction")
    if program.get("parking_count") is None:
        unresolved.append("parking_count")
    if program.get("budget_million_thb") is None:
        unresolved.append("budget_range")
    if program.get("occupant_count") is None:
        unresolved.append("number_of_users")
    # engineer_default_confirmation is dismissible once acknowledged (Bug #3):
    # was previously hard-coded into every response with no way to clear it.
    engineering = mapping.get("engineering", {})
    if not engineer_confirmation_is_resolved(engineering):
        unresolved.append("engineer_default_confirmation")
    return list(dict.fromkeys(unresolved))


def _confidence(mapping: dict[str, Any], unresolved: list[str]) -> dict[str, float]:
    catalog = mapping.get("catalog", {})
    program = mapping.get("program", {})
    site = mapping.get("site", {})
    return {
        "style_profile": 0.84 if "style_profile" in catalog else 0.0,
        "lifestyle_profile": 0.82 if "lifestyle_profile" in catalog else 0.0,
        "accessibility_profile": 0.9 if "accessibility_profile" in catalog else 0.0,
        "program": 0.9 if program.get("floor_count") and program.get("bedroom_count") else 0.58,
        "site": 0.72 if site.get("land_area_sqw") else 0.35,
        "overall": max(0.35, 0.9 - (len(unresolved) * 0.04)),
    }


VEHICLE_ACCESS_QUESTION = "เมื่อมองจากถนนเข้าหาบ้าน ต้องเว้นทางรถเข้าฝั่งไหนคะ"


def _follow_up_questions(unresolved: list[str]) -> list[str]:
    templates = {
        "vehicle_access_side": VEHICLE_ACCESS_QUESTION,
        "plot_width": "ที่ดินหน้ากว้างกี่เมตรคะ",
        "plot_depth": "ที่ดินลึกกี่เมตรคะ",
        "land_area_sqw": "ที่ดินกี่ตารางวาคะ",
        "site_area_consistency": "พื้นที่ที่ดินไม่ตรงกับหน้ากว้างคูณความลึก กรุณายืนยันพื้นที่หรือขนาดด้านที่ถูกต้องค่ะ",
        "road_orientation": "ถนนอยู่ทิศไหนของแปลงคะ",
        "north_direction": "ทิศเหนือจริงของแปลงตรงกับหน้าบ้านหรือไม่คะ",
        "engineer_default_confirmation": "ค่า assumption งานโครงสร้าง สุขาภิบาล และแอร์ให้ engineer ยืนยันก่อน lock แบบใช่ไหมคะ",
    }
    return [templates[field] for field in unresolved if field in templates][:5]


def _compute_source_status(
    mapping: dict[str, Any],
    unresolved: list[str],
) -> dict[str, _SourceStatus]:
    """Compute per-field source_status based on extraction source.

    Rules:
    - Fields extracted from user input (non-None in program/site/catalog) → "verified"
    - Fields from defaults section → "inferred"
    - Fields in unresolved list → "needs_data"
    - Other sections (roof, structure) → "preliminary"
    """
    source_status: dict[str, _SourceStatus] = {}

    # ── Program fields ──────────────────────────────────────────────
    program = mapping.get("program", {})
    for key in ("floor_count", "bedroom_count", "bathroom_count",
                 "occupant_count", "parking_count", "budget_million_thb",
                 "layout_variant"):
        path = f"program.{key}"
        if program.get(key) is not None:
            source_status[path] = "verified"
        else:
            source_status[path] = "needs_data"

    # ── Site fields ──────────────────────────────────────────────────
    site = mapping.get("site", {})
    for key in ("land_area_sqw", "front_orientation", "plot_width_m",
                 "plot_depth_m", "road_width_m"):
        path = f"site.{key}"
        if site.get(key) is not None:
            source_status[path] = "verified"
        else:
            source_status[path] = "needs_data"

    # ── Catalog fields ───────────────────────────────────────────────
    catalog = mapping.get("catalog", {})
    for key in ("style_profile", "lifestyle_profile", "kitchen_profile",
                 "accessibility_profile", "output_intent"):
        path = f"catalog.{key}"
        if catalog.get(key) is not None:
            source_status[path] = "preliminary"
        else:
            source_status[path] = "needs_data"

    # ── Defaults (engineer defaults) → always "inferred" ────────────
    defaults = mapping.get("defaults", {})
    for key in defaults:
        path = f"defaults.{key}"
        source_status[path] = "inferred"

    # ── Engineering fields ───────────────────────────────────────────
    engineering = mapping.get("engineering", {})
    for key, value in engineering.items():
        path = f"engineering.{key}"
        if value is not None:
            source_status[path] = "verified"
        else:
            source_status[path] = "needs_data"

    # ── Roof fields ──────────────────────────────────────────────────
    roof = mapping.get("roof", {})
    for key in roof:
        path = f"roof.{key}"
        source_status[path] = "preliminary"

    # ── Structure fields ─────────────────────────────────────────────
    structure = mapping.get("structure", {})
    for key in structure:
        path = f"structure.{key}"
        source_status[path] = "preliminary"

    # ── Site aliases (derived site values) ───────────────────────────
    aliases = ("lot_area", "area_sqwah", "lot_width", "lot_depth",
               "lot_dimension_status")
    for key in aliases:
        if key in mapping.get("site", {}):
            source_status[f"site.{key}"] = "preliminary"

    # ── Override unresolved fields → "needs_data" ────────────────────
    # Map unresolved short names to their full paths
    unresolved_to_path: dict[str, str] = {
        "plot_width": "site.plot_width_m",
        "plot_depth": "site.plot_depth_m",
        "land_area_sqw": "site.land_area_sqw",
        "road_orientation": "site.front_orientation",
        "north_direction": "site.north_direction",
        "parking_count": "program.parking_count",
        "budget_range": "program.budget_million_thb",
        "number_of_users": "program.occupant_count",
        "engineer_default_confirmation": "engineering.engineer_confirmation_status",
    }
    for unresolved_field in unresolved:
        if unresolved_field in unresolved_to_path:
            source_status[unresolved_to_path[unresolved_field]] = "needs_data"

    if "site_area_consistency" in unresolved:
        for key in ("land_area_sqw", "plot_width_m", "plot_depth_m"):
            source_status[f"site.{key}"] = "needs_data"

    return source_status


def _first_int(text: str, patterns: list[str]) -> int | None:
    value = _first_float(text, patterns)
    return int(value) if value is not None else None


def _first_float(text: str, patterns: list[str]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return _parse_number_token(match.group(1))
    return None


# Budget unit synonyms — all the ways users express money amounts
_BUDGET_UNITS_THAI: set[str] = {"ล้าน", "แสน", "พัน", "หมื่น", "ร้อย", "สิบ"}
_BUDGET_UNITS_EN: set[str] = {"million", "k", "m", "kwb", "thb"}
_BUDGET_UNITS_SCI: set[str] = {"10^3", "10^6", "10^9"}


def _parse_number_token(value: str) -> float:
    token = value.strip().lower()
    if token in _NUMBER_WORDS:
        return float(_NUMBER_WORDS[token])
    return float(token)


def _budget_million(text: str) -> float | None:
    """Extract budget in millions of THB from a line of text.

    Prevents false positives on 'm' used as meters (e.g. ``floor-to-floor = 3.0m``)
    by requiring an explicit budget keyword for ambiguous units.
    """
    # Pattern 1: keyword + number + unit (safest)
    match = re.search(
        r"(?:งบ|budget)\s*(\d+(?:\.\d+)?)\s*(ล้าน|แสน|หมื่น|พัน|m\b|million|k\b|10\^[36])?",
        text, flags=re.IGNORECASE,
    )
    if match is None:
        # Pattern 2: number + unambiguous unit (no 'm' alone)
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(ล้านบาท|ล้าน|แสนบาท|แสน|หมื่นบาท|หมื่น|พันบาท|พัน|million|10\^[36])",
            text, flags=re.IGNORECASE,
        )
    if match is None:
        # Pattern 3: number + k (e.g. "2500k" = 2.5M, "500k" = 0.5M)
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*k\b",
            text, flags=re.IGNORECASE,
        )
        if match:
            value = float(match.group(1))
            return value / 1000  # k = thousands → millions
        return None
    if not match:
        return None

    value = float(match.group(1))
    unit = (match.group(2) or "").lower().strip()

    if "แสน" in unit:
        return value / 10  # 5 แสน = 0.5 ล้าน
    if "หมื่น" in unit:
        return value / 100  # 25 หมื่น = 0.25 ล้าน
    if "พัน" in unit:
        return value / 1000  # 500 พัน = 0.5 ล้าน
    if unit in {"m", "million"} or "ล้าน" in unit:
        return value
    if unit == "k":
        return value / 1000  # 500k = 0.5M
    if "10^6" in unit:
        return value
    if "10^3" in unit:
        return value / 1000
    if value > 100_000:
        return value / 1_000_000  # bare large number → assume THB
    return value


def _orientation(text: str) -> str | None:
    orientations = {
        "เหนือ": "north",
        "north": "north",
        "ใต้": "south",
        "south": "south",
        "ตะวันออก": "east",
        "east": "east",
        "ตะวันตก": "west",
        "west": "west",
    }
    for key, value in orientations.items():
        if key in text.lower():
            return value
    return None


# ===================================================================
# Bug #2 / #3 resolvers — let north_direction and the engineer-default
# confirmation leave `unresolved` once the user actually answers them.
# ===================================================================

_ORIENTATION_DEGREES: dict[str, float] = {
    "north": 0.0,
    "east": 90.0,
    "south": 180.0,
    "west": 270.0,
}

_NORTH_ALIGN_PHRASES: tuple[str, ...] = (
    "ตรงกับหน้าบ้าน",
    "ตรงหน้าบ้าน",
    "ตรงกับหน้า",
    "ตรงหน้า",
    "ตรงกับถนน",
    "matches front",
    "aligns with front",
    "same as front",
    "align with road",
)


def _parse_north_direction(text: str, site: dict[str, Any]) -> float | None:
    """Resolve ``north_direction`` (degrees) for Bug #2.

    Resolvable two ways:
      1. an explicit bearing — "ทิศเหนือ 30 องศา" / "north 30 deg", or
      2. an alignment phrase tying true north to the already-extracted front
         orientation — "ทิศเหนือตรงกับหน้าบ้าน" ⇒ north == front bearing.

    Returns ``None`` when neither is present, so the field stays unresolved and
    the locked design contract (north is independent of orientation) holds.
    """
    deg = _first_float(
        text,
        [r"(?:ทิศเหนือ|north)\s*(\d+(?:\.\d+)?)\s*(?:องศา|deg|degree|degrees|°)"],
    )
    if deg is not None:
        return deg
    lower = text.lower()
    if any(phrase in lower for phrase in _NORTH_ALIGN_PHRASES):
        front = site.get("front_orientation")
        if front in _ORIENTATION_DEGREES:
            return _ORIENTATION_DEGREES[front]
    return None


_ENGINEER_TOKENS: tuple[str, ...] = ("engineer", "วิศวกร")
_ENGINEER_CONFIRM_TOKENS: tuple[str, ...] = (
    "ยืนยัน",
    "confirm",
    "ทีหลัง",
    "later",
    "ยอมรับ",
    "รับทราบ",
    "acknowledge",
)


def _parse_engineer_ack(text: str) -> bool:
    """True when the user explicitly defers/accepts the engineer-default
    confirmation (Bug #3).

    Requires explicit engineer context ("engineer"/"วิศวกร") so a bare "ยืนยัน"
    or "confirm" used to confirm a *correction* does not silently dismiss it.
    """
    return _parse_engineer_decision(text) == "accepted"


def _parse_engineer_decision(text: str) -> Literal["accepted", "declined"] | None:
    """Return the explicit engineer-default decision from text, if present."""

    lower = text.lower()
    has_engineer = any(tok in lower for tok in _ENGINEER_TOKENS)
    has_confirm = any(tok in lower for tok in _ENGINEER_CONFIRM_TOKENS)
    if not has_engineer and not text_has_engineer_confirmation_context(text):
        return None

    decision = classify_short_answer(text)
    if decision is not None:
        return decision
    if has_engineer and has_confirm:
        return "accepted"
    return None
