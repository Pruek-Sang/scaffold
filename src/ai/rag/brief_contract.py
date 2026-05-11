"""Rule-based brief parsing and controlled-catalog mapping.

This layer intentionally does not call an LLM. It gives the backend a stable,
testable contract before RAG or future LLM enrichment runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


CRITICAL_FIELDS = [
    "plot_width",
    "plot_depth",
    "road_orientation",
    "north_direction",
    "parking_count",
    "budget_range",
    "number_of_users",
]


@dataclass(frozen=True)
class BriefMappingResult:
    """Structured mapping result saved to bim.brief_mapping_runs."""

    mode: str
    mapping: dict[str, Any]
    unresolved: list[str] = field(default_factory=list)
    confidence: dict[str, float] = field(default_factory=dict)
    follow_up_questions: list[str] = field(default_factory=list)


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
    mapping: dict[str, Any] = {
        "source": {"input_type": input_type, "mode": mode},
        "program": _parse_program(text),
        "site": _parse_site(text),
        "engineering": _parse_engineering(text),
        "catalog": _map_catalog_keys(text),
        "defaults": _baseline_defaults(),
    }
    # Override baseline defaults with explicit engineering values
    _merge_engineering_defaults(mapping)
    # Calculate setbacks from site/program data and add to the mapping
    mapping["site"].update(_calculate_setbacks(text, mapping))
    unresolved = _unresolved_fields(mapping)
    confidence = _confidence(mapping, unresolved)
    questions = _follow_up_questions(unresolved)
    return BriefMappingResult(
        mode=mode,
        mapping=mapping,
        unresolved=unresolved,
        confidence=confidence,
        follow_up_questions=questions,
    )


def _parse_program(text: str) -> dict[str, Any]:
    return {
        "floor_count": _first_int(text, [r"(\d+)\s*(?:ชั้น|floor)"]),
        "bedroom_count": _first_int(text, [r"(\d+)\s*(?:ห้องนอน|bed(?:room)?s?)"]),
        "bathroom_count": _first_int(text, [r"(\d+)\s*(?:ห้องน้ำ|bath(?:room)?s?)"]),
        "occupant_count": _first_int(text, [r"(?:อยู่|ผู้อยู่อาศัย)?\s*(\d+)\s*คน"]),
        "parking_count": _first_int(text, [r"(?:จอดรถ|ที่จอดรถ)\s*(\d+)\s*คัน", r"(\d+)\s*คัน"]),
        "budget_million_thb": _budget_million(text),
    }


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


def _calculate_setbacks(text: str, mapping: dict[str, Any]) -> dict[str, Any]:
    """Calculate legal setbacks based on Thai building regulations.

    Simplified rules:
    - Front: depends on road width (min 3m for roads >= 10m, min 2m for smaller roads)
    - Side: min 2m or 10% of building height, whichever is greater
    - Rear: min 2m
    - Corner lot: front setback follows road width rule for BOTH streets
    """
    _site = mapping.get("site", {})  # noqa: F841 — reserved for future site-aware setback rules
    program = mapping.get("program", {})

    # Try to detect road width from text
    road_width = _first_float(text, [
        r"(?:ถนน|road)\s*(?:กว้าง|width)?\s*(\d+(?:\.\d+)?)\s*(?:m|เมตร|ม\.)?",
    ])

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


def _unresolved_fields(mapping: dict[str, Any]) -> list[str]:
    unresolved: list[str] = []
    site = mapping.get("site", {})
    program = mapping.get("program", {})
    if site.get("plot_width_m") is None:
        unresolved.append("plot_width")
    if site.get("plot_depth_m") is None:
        unresolved.append("plot_depth")
    if site.get("land_area_sqw") is None:
        unresolved.append("land_area_sqw")
    if site.get("front_orientation") is None:
        unresolved.append("road_orientation")
    if site.get("front_orientation") is not None:
        unresolved.append("north_direction")
    if program.get("parking_count") is None:
        unresolved.append("parking_count")
    if program.get("budget_million_thb") is None:
        unresolved.append("budget_range")
    if program.get("occupant_count") is None:
        unresolved.append("number_of_users")
    unresolved.extend(["engineer_default_confirmation"])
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


def _follow_up_questions(unresolved: list[str]) -> list[str]:
    templates = {
        "plot_width": "ที่ดินหน้ากว้างกี่เมตรคะ",
        "plot_depth": "ที่ดินลึกกี่เมตรคะ",
        "land_area_sqw": "ที่ดินกี่ตารางวาคะ",
        "road_orientation": "ถนนอยู่ทิศไหนของแปลงคะ",
        "north_direction": "ทิศเหนือจริงของแปลงตรงกับหน้าบ้านหรือไม่คะ",
        "engineer_default_confirmation": "ค่า assumption งานโครงสร้าง สุขาภิบาล และแอร์ให้ engineer ยืนยันก่อน lock แบบใช่ไหมคะ",
    }
    return [templates[field] for field in unresolved if field in templates][:5]


def _first_int(text: str, patterns: list[str]) -> int | None:
    value = _first_float(text, patterns)
    return int(value) if value is not None else None


def _first_float(text: str, patterns: list[str]) -> float | None:
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return float(match.group(1))
    return None


# Budget unit synonyms — all the ways users express money amounts
_BUDGET_UNITS_THAI: set[str] = {"ล้าน", "แสน", "พัน", "หมื่น", "ร้อย", "สิบ"}
_BUDGET_UNITS_EN: set[str] = {"million", "k", "m", "kwb", "thb"}
_BUDGET_UNITS_SCI: set[str] = {"10^3", "10^6", "10^9"}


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
