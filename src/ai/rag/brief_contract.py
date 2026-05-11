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
    "setback",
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
        "catalog": _map_catalog_keys(text),
        "defaults": _baseline_defaults(),
    }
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
        "land_area_sqw": _first_float(text, [r"(\d+(?:\.\d+)?)\s*(?:ตร\.ว\.|ตารางวา|sqw)"]),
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


def _unresolved_fields(mapping: dict[str, Any]) -> list[str]:
    unresolved: list[str] = []
    site = mapping["site"]
    program = mapping["program"]
    if site["plot_width_m"] is None:
        unresolved.append("plot_width")
    if site["plot_depth_m"] is None:
        unresolved.append("plot_depth")
    if site["land_area_sqw"] is None:
        unresolved.append("land_area_sqw")
    if site["front_orientation"] is None:
        unresolved.append("road_orientation")
    if site["front_orientation"] is not None:
        unresolved.append("north_direction")
    if program["parking_count"] is None:
        unresolved.append("parking_count")
    if program["budget_million_thb"] is None:
        unresolved.append("budget_range")
    if program["occupant_count"] is None:
        unresolved.append("number_of_users")
    unresolved.extend(["setback", "engineer_default_confirmation"])
    return list(dict.fromkeys(unresolved))


def _confidence(mapping: dict[str, Any], unresolved: list[str]) -> dict[str, float]:
    catalog = mapping["catalog"]
    return {
        "style_profile": 0.84 if "style_profile" in catalog else 0.0,
        "lifestyle_profile": 0.82 if "lifestyle_profile" in catalog else 0.0,
        "accessibility_profile": 0.9 if "accessibility_profile" in catalog else 0.0,
        "program": 0.9 if mapping["program"]["floor_count"] and mapping["program"]["bedroom_count"] else 0.58,
        "site": 0.72 if mapping["site"]["land_area_sqw"] else 0.35,
        "overall": max(0.35, 0.9 - (len(unresolved) * 0.04)),
    }


def _follow_up_questions(unresolved: list[str]) -> list[str]:
    templates = {
        "plot_width": "ที่ดินหน้ากว้างกี่เมตรคะ",
        "plot_depth": "ที่ดินลึกกี่เมตรคะ",
        "land_area_sqw": "ที่ดินกี่ตารางวาคะ",
        "road_orientation": "ถนนอยู่ทิศไหนของแปลงคะ",
        "north_direction": "ทิศเหนือจริงของแปลงตรงกับหน้าบ้านหรือไม่คะ",
        "setback": "มีข้อกำหนด setback หรือระยะร่นจากโครงการ/เทศบาลไหมคะ",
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


def _budget_million(text: str) -> float | None:
    match = re.search(
        r"(?:งบ|budget)\s*(\d+(?:\.\d+)?)\s*(ล้าน|แสน|m\b|million)?",
        text,
        flags=re.IGNORECASE,
    )
    if match is None:
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(ล้านบาท|ล้าน|แสนบาท|แสน|million|m\b)",
            text,
            flags=re.IGNORECASE,
        )
    if not match:
        return None
    value = float(match.group(1))
    unit = (match.group(2) or "").lower()
    if "แสน" in unit:
        return value / 10
    if unit in {"m", "million"} or "ล้าน" in unit:
        return value
    if value > 100_000:
        return value / 1_000_000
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
