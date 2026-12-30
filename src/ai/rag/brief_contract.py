"""Rule-based brief parsing and controlled-catalog mapping.

This layer intentionally does not call an LLM. It gives the backend a stable,
testable contract before RAG or future LLM enrichment runs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal
from src.shared.residential_defaults import PRELIMINARY_PUMP_HEAD_M, RESIDENTIAL_BRIEF_PROFILE
from src.shared.utils.site_dimensions import SQM_PER_SQWAH, rectangle_area_sqw, rectangular_area_conflict
from src.shared.utils.thai_provinces import PROVINCE_REGION, find_province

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
    r"(?:ถนน\s*(?:(?:หน้า|ด้านหน้า|ข้าง|ด้านข้าง)\s*(?:บ้าน|ที่ดิน|แปลง)?\s*)?"
    r"(?:มีความกว้าง|ความกว้าง|กว้าง)?|\broad(?:\s+width)?\b)\s*(?:is\s+|[=:]\s*)?"
    r"(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)",
    re.IGNORECASE,
)
_VEHICLE_ACCESS = r"(?:ทางรถเข้า|ทางเข้ารถ|รถเข้า(?:ออก)?(?:ข้างบ้าน|ด้านข้าง|ฝั่ง|ด้าน|ทาง))"
_ACCESS_NEGATION = re.compile(
    rf"(?:ไม่(?:ต้องการ|ต้อง|เอา|อยาก|ให้)|ห้าม)\s*"
    rf"(?:ให้\s*)?(?:เว้น|เผื่อ|ทำ|มี)?\s*{_VEHICLE_ACCESS}"
)
_ACCESS_SIDE = re.compile(
    rf"{_VEHICLE_ACCESS}\s*(?:อยู่|ให้อยู่|ต้องอยู่)?\s*"
    r"(?:บ้าน|ข้างบ้าน|ด้านข้าง)?\s*(?:ทาง|ฝั่ง|ด้าน|ข้าง)?\s*(ซ้าย|ขวา)"
)
# Land beside the sea or in open fields takes a higher wind. A sea view, a style or a denial does not count.
_OPEN_LAND = re.compile(
    r"(?<!ไม่)(?<!ไม่ได้)(?<!ไม่อยู่)(?<!สไตล์)(?<!สไตล์บ้าน)(?<!แบบ)(?<!เหมือน)(?:ติด|ริม|ชาย)(?:ทะเล|ชายหาด|หาด)"
    r"|กลางทุ่ง|ที่ดินโล่ง|ที่โล่งแจ้ง"
)
_WASTEWATER_SIDE = re.compile(
    r"(?:บ่อส้วม|บ่อน้ำทิ้ง|บ่อบำบัด|ถังบำบัด)\s*(?:อยู่|ไว้|ติดตั้ง)?\s*(?:ฝั่ง|ด้าน|ข้าง)?"
    r"\s*(ซ้าย|ขวา|หน้า(?:บ้าน)?|หลัง(?:บ้าน)?)"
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
    site.update(_parse_vehicle_access(text))
    if (province := find_province(text)) is not None:
        site["province"] = province
        # Prices and soil follow the province unless the brief also names a region.
        program.setdefault("region_code", PROVINCE_REGION[province])
    if _OPEN_LAND.search(text):
        site["wind_exposure"] = "open_coastal"
    for location in _WASTEWATER_SIDE.finditer(text):
        label = location[1]
        site["wastewater_tank_side"] = (
            "left" if label == "ซ้าย" else "right" if label == "ขวา"
            else "front" if label.startswith("หน้า") else "rear"
        )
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
    questions = _follow_up_questions(unresolved, mapping)
    source_status = _compute_source_status(mapping, unresolved)
    return BriefMappingResult(
        mode=mode,
        mapping=mapping,
        unresolved=unresolved,
        confidence=confidence,
        follow_up_questions=questions,
        source_status=source_status,
    )


def _parse_vehicle_access(text: str) -> dict[str, Any]:
    """Treat an explicit cancellation as a value, separately from an absent request."""
    result: dict[str, Any] = {}
    for clause in re.split(r"[,;\n]|แต่", text):
        if _ACCESS_NEGATION.search(clause):
            result = {"vehicle_access_requested": False}
            continue
        if not re.search(_VEHICLE_ACCESS, clause):
            continue
        choices = set(_ACCESS_SIDE.findall(clause))
        both_sides = re.search(r"(ซ้าย|ขวา)\s*(?:หรือ|และ|/)\s*(?:ฝั่ง|ด้าน)?(?:ขวา|ซ้าย)", clause)
        side = {"ซ้าย": "left", "ขวา": "right"}[choices.pop()] if len(choices) == 1 and not both_sides else None
        if result.get("vehicle_access_requested") is not True:
            result = {"vehicle_access_requested": True}
        if side is not None:
            result["vehicle_access_side"] = side
    return result


_HOUSE_REQUEST = re.compile(
    r"^(?:บ้าน|ออกแบบบ้าน|อยาก(?:ได้|สร้าง)บ้าน|ช่วย(?:ออกแบบ|ทำ)บ้าน)|\b(?:house|home|bungalow)\b",
    re.IGNORECASE,
)
_PARKING = r"(?:โรงจอดรถ|ที่จอดรถ|จอดรถ|\b(?:garage|carport|parking)\b)"
_NO_PARKING = re.compile(rf"(?:ไม่มี|ไม่ต้องการ|ไม่ต้องมี|ไม่ต้องทำ|ไม่เอา|ไม่ทำ|\bno\s+)\s*{_PARKING}", re.I)
_AREA_UNIT = r"(?:ตารางเมตร|ตร\.?\s*ม\.?|ม²|m²|m2\b|sq\.?\s*m\b)"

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
        "stair_side": _stair_side(text),
    }


_STAIR_SIDE = re.compile(
    r"บันได[^\S\r\n]*(?:อยู่[^\S\r\n]*)?(?:ฝั่ง|ด้าน)?[^\S\r\n]*(ซ้าย|ขวา)"
    r"|\bstairs?[ \t]+(?:(?:on|at|to)[ \t]+(?:the[ \t]+)?)?(left|right)\b",
    re.IGNORECASE,
)


def _stair_side(text: str) -> str | None:
    matches: list[tuple[str, str]] = _STAIR_SIDE.findall(text)
    if not matches:
        return None
    thai, english = matches[-1]
    return {"ซ้าย": "left", "ขวา": "right"}.get(thai, english.lower())


# Requests that the house generator cannot draw yet. Each one waits for a supported choice, because a plan that
# quietly drops the request would show the customer another house.
_STAIR_WORD = r"บันได[^\S\r\n]*(?:แบบ|ทรง|รูป|ตัว)*[^\S\r\n]*"
_REFUSED = r"(?<!ไม่เอา)(?<!ไม่ใช้)(?<!ไม่ต้องการ)(?<!ไม่ทำ)(?<!ไม่มี)(?<!ยกเลิก)"
_OTHER_STAIR = re.compile(
    _REFUSED + _STAIR_WORD + r"(?:แอล|L(?![A-Za-z])|ตรง(?:ช่วงเดียว|ยาว)?(?=[\s,.;]|$)|ช่วงเดียว|วน|เวียน|เกลียว|โค้ง)"
    r"|\b(?:L[- ]?shaped?|straight|spiral|curved|winder)[ \t]+stair(?:s|case)?\b", re.I,
)
_LEVEL_WORD = r"(?:ชั้นลอย|เล่นระดับ|บ้านต่างระดับ|\bmezzanine\b|\bsplit[- ]level\b)"
_OTHER_LEVEL = re.compile(_REFUSED + _LEVEL_WORD, re.I)
_GROUND_WORD = (r"(?:ยก(?:พื้น|บ้าน|ระดับ)(?:บ้าน|ชั้นล่าง)?[^\S\r\n]*(?:สูง|ขึ้น)?[^\S\r\n]*(?:จากดิน)?[^\S\r\n]*"
                r"\d+(?:\.\d+)?[^\S\r\n]*(?:ซม|เซน|ม\.|เมตร|cm\b|m\b)|ใต้ถุน|ทางลาด|"
                r"ธรณี(?:ประตู)?|ประตู[^\n,.;]{0,20}?(?:ต่างระดับ|(?:ต่ำ|สูง)กว่า(?:พื้น|ดิน|ใน|นอก))|"
                r"\b(?:wheelchair|access)[ \t]+ramp\b)")
_OTHER_GROUND = re.compile(_REFUSED + _GROUND_WORD, re.I)
STAIR_SHAPE_CHOICE = "ใช้บันไดสองช่วงมีชานพัก"
HOUSE_LEVEL_CHOICE = "ใช้พื้นระดับเดียวในแต่ละชั้น"
GROUND_LEVEL_CHOICE = "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐาน"
_UNSUPPORTED_REQUESTS = {
    "supported_stair_shape": (_OTHER_STAIR, STAIR_SHAPE_CHOICE,
                              "ระบบวางได้เฉพาะบันไดสองช่วงมีชานพักค่ะ ใช้แบบนี้แทนบันไดที่ระบุได้ไหมคะ?"),
    "supported_house_level": (_OTHER_LEVEL, HOUSE_LEVEL_CHOICE,
                              "ระบบยังวางชั้นลอยหรือพื้นเล่นระดับไม่ได้ค่ะ ใช้พื้นระดับเดียวในแต่ละชั้นได้ไหมคะ?"),
    "supported_ground_level": (_OTHER_GROUND, GROUND_LEVEL_CHOICE,
                               "ระบบยังออกแบบใต้ถุน ทางลาด ธรณีประตู ประตูต่างระดับ หรือยกพื้นตามความสูงที่ระบุไม่ได้ค่ะ "
                               "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐานของระบบก่อนได้ไหมคะ?"),
}


def _unsupported_requests(text: str) -> dict[str, bool]:
    """True keeps a request open. False records that the customer took the supported choice."""
    found: dict[str, bool] = {}
    for name, (pattern, choice, _question) in _UNSUPPORTED_REQUESTS.items():
        if choice in text:
            found[name] = False
        elif pattern.search(text):
            found[name] = True
    return found


def _layout_variant(text: str) -> str | None:
    """Extract an explicit preliminary room-layout intent.

    Left/right is accepted only with a layout or wet-room term so unrelated
    directions in the site brief cannot silently move the room program.
    """

    lower = _WASTEWATER_SIDE.sub("\n", text).casefold()
    lower = _STAIR_SIDE.sub("\n", lower)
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


_THAI_COUNTS = {
    "ศูนย์": 0, "หนึ่ง": 1, "สอง": 2, "สาม": 3, "สี่": 4, "ห้า": 5, "หก": 6,
    "เจ็ด": 7, "แปด": 8, "เก้า": 9, "สิบ": 10, "สิบเอ็ด": 11, "สิบสอง": 12,
}


def _normalize_house_counts(text: str) -> str:
    # Limit words to whole count tokens followed by a supported unit. Never
    # consume the tail of a larger number or convert a dimension into a count.
    units = r"(?:ชั้น|ห้องนอน|ห้องน้ำ|คน|คัน)"
    pattern = rf"(?<![\d.])(?:ศูนย์|หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า|สิบ|เอ็ด|ยี่|ร้อย|พัน)+(?=\s*{units})"
    text = re.sub(pattern, lambda m: str(_THAI_COUNTS.get(m[0], m[0])), text)
    return re.sub(r"(?:บ้าน|อาคาร)\s*ชั้นเดียว", "บ้าน 1 ชั้น", text)


def _parse_program_wide(text: str) -> dict[str, Any]:
    """Parse common Thai/English brief variants into the canonical program map."""

    text = _normalize_house_counts(text)
    program = _parse_program(text)
    program.update(_unsupported_requests(text))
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
    if program["parking_count"] is None:
        program["parking_count"] = _first_int(text, [
            rf"{_NUMBER_TOKEN}\s*(?:cars?|parking\s*spaces?|car\s*parks?)\b",
        ])
    area = _first_float(text, [
        rf"(?:พื้นที่ใช้สอย(?:บ้าน)?|พื้นที่(?:ตัว)?บ้าน|(?:house|floor|usable)\s*area|บ้าน(?=\s*\d))"
        rf"\s*(?:รวม|ประมาณ|is|=|:)?\s*(\d+(?:\.\d+)?)\s*{_AREA_UNIT}",
    ])
    if area is not None and area > 0:
        program["target_house_area_m2"] = area
    if _HOUSE_REQUEST.search(text) or "target_house_area_m2" in program:
        program["residential_brief_profile"] = RESIDENTIAL_BRIEF_PROFILE
    if re.search(r"ประหยัด|งบจำกัด|\b(?:economical|low[- ]cost|budget-friendly)\b", text, re.I):
        program["economical_design_requested"] = True
    for clause in re.split(r"[,;\n]|แต่", text):
        if _NO_PARKING.search(clause):
            program["parking_count"] = 0
            program.pop("parking_side", None)
            program.pop("parking_integration", None)
            continue
        if not re.search(_PARKING, clause, re.I):
            continue
        location = re.search(
            rf"{_PARKING}(?:\s*\d+\s*คัน)?\s*(?:ในตัวบ้าน|ในบ้าน|นอกตัวบ้าน|นอกบ้าน)?"
            r"\s*(?:อยู่|ไว้|ที่)?\s*(?:ฝั่ง|ด้าน|ข้าง)?"
            r"\s*(ซ้าย|ขวา|หน้า(?:บ้าน)?|left\b|right\b|front\b)", clause, re.I,
        )
        integration = re.search(
            r"(ในตัวบ้าน|ในบ้าน|ใต้ชั้น\s*2|ใต้ห้องนอน|นอกตัวบ้าน|นอกบ้าน|เปิดข้าง|\boutside\b|\bintegrated\b|\battached\s+carport\b|\bopen[- ]side\b)",
            clause, re.I,
        )
        if location:
            label = location[1].lower()
            program["parking_side"] = {"ซ้าย": "left", "ขวา": "right", "หน้าบ้าน": "front", "หน้า": "front"}.get(
                label, label,
            )
        if integration:
            tok = integration[1].lower()
            inside = tok.startswith(("ใน", "ใต้")) or tok == "integrated"
            program["parking_integration"] = "integrated" if inside else "external"
        if (location or integration or re.search(rf"มี\s*{_PARKING}", clause, re.I)) and program["parking_count"] is None:
            program["parking_count"] = 1
    if program["parking_count"] != 0:
        if re.search(rf"(?:ไม่รวม|ไม่นับ|excluding|excludes)\s*{_PARKING}", text, re.I):
            program["parking_included_in_target_area"] = False
        elif re.search(rf"(?:รวม|นับรวม|including|includes)\s*{_PARKING}", text, re.I):
            program["parking_included_in_target_area"] = True
    if program["parking_count"] != 0:
        if re.search(r"รถตู้|รถสูง|รถติด(?:แร็ก|แร็ค)|แร็กหลังคา|\broof[ -]rack\b|\btall vehicle\b", text, re.I):
            program["parking_custom_vehicle"] = True
        vehicle_height = _first_float(text, [
            r"(?:ความสูง(?:รวม)?(?:ของ)?รถ|รถ(?:ตู้)?สูง(?:รวม)?|vehicle(?:\s+overall)?\s+height)"
            r"\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)",
        ])
        if vehicle_height is not None and vehicle_height > 0 and vehicle_height < 10:
            program["parking_vehicle_height_m"] = vehicle_height
        soffit = re.search(r"(?:ที่จอดรถ|โรงจอดรถ)\s*(?:แบบ)?\s*เปิดท้อง(โครง|พื้น)", text)
        if soffit:
            program["parking_ceiling_mode"] = "exposed_roof" if soffit[1] == "โครง" else "exposed_slab"
    # BQ-3: public zone partition preference (default open Living<->Dining + closed Thai kitchen)
    if re.search(r"(?:เปิดโล่งทั้งหมด|open[- ]plan\s*all|ครัวเปิดโล่ง|open\s+kitchen)", text, re.I):
        program["public_zone_partition_mode"] = "full_open_plan"
    elif re.search(r"(?:กั้นห้องแยกทุกห้อง|ผนังทึบทุกห้อง|กั้นผนังทุกห้อง|enclosed\s+rooms\s+all)", text, re.I):
        program["public_zone_partition_mode"] = "enclosed_rooms"
    elif re.search(r"(?:กั้นประตูปิดครัว|ปิดครัวไทย|ครัวไทยแยกปิด|ครัวไทยแบบปิด|closed\s+kitchen)", text, re.I):
        program["public_zone_partition_mode"] = "open_living_dining_closed_kitchen"
    # BQ-6: explicit AC target room selection & 1P/3P phase lock
    # Interpret an explicit scope before looking for room names in the house brief.
    ac_choices = re.findall(
        r"((?:ไม่(?:ต้อง|ต้องการ)?ติด|ไม่เอา)แอร์|(?:ติด)?แอร์[ \t]*(?:เฉพาะ(?:ห้องนอน|ห้องครัว|ครัว)|ห้องนอนและห้องรับแขก|ห้องนอน\s*ทุกห้อง|ทุกห้องนอน))(?!และ|กับ|รวม|[ \t]*[+&])",
        text,
        re.MULTILINE,
    )
    ac_types: list[str] = []
    if ac_choices:
        scope = ac_choices[-1]
        if scope.startswith("ไม่"):
            program["ac_target_rooms"] = []
        elif scope.endswith("ครัว"):
            ac_types = ["kitchen"]
        elif scope.endswith("รับแขก"):
            ac_types = ["bedroom", "living_room"]
        else:
            ac_types = ["bedroom"]
    elif re.search(r"(?:แอร์|air\s*con|\bac\b)", text, re.I):
        if re.search(r"(?:ทุกห้องนอน|ห้องนอน|bedroom)", text, re.I):
            ac_types.append("bedroom")
        if re.search(r"(?:ห้องรับแขก|ห้องนั่งเล่น|living)", text, re.I):
            ac_types.append("living_room")
        if re.search(r"(?:ห้องกินข้าว|ห้องทานข้าว|dining)", text, re.I):
            ac_types.append("dining_room")
        if re.search(r"(?:ทุกห้อง|ทั้งบ้าน|all\s+rooms)", text, re.I):
            ac_types = ["bedroom", "living_room", "dining_room"]
    if ac_types:
        program["ac_target_rooms"] = list(dict.fromkeys(ac_types))
    phase_match = re.search(r"(?:ไฟ(?:ฟ้า)?|ระบบไฟ|phase)\s*(1|3)\s*(?:เฟส|p\b|phase)", text, re.I)
    if not phase_match:
        phase_match = re.search(r"\b(1|3)\s*(?:เฟส|phase|ph)\b", text, re.I)
    if phase_match:
        program["electrical_phases"] = int(phase_match[1])
        # Only explicit cabinet choices lock a 1P profile. Bare phases stay automatic.
        if phase_match[1] == "1":
            cabinet = re.match(r"\s*ตู้\s*(ปลั๊กออน|DIN(?:-Rail)?)", text[phase_match.end():], re.I)
            if cabinet:
                program["panel_profile"] = (
                    "thai_standard_plugon" if cabinet[1] == "ปลั๊กออน" else "full_rcbo_din_rail"
                )
    # A vehicle or parking space alone is not a request for a charging circuit.
    charger = {
        not match[1].startswith("ไม่") for match in re.finditer(
            r"(?:^|[\s,;])(ไม่ติด(?:ตั้ง)?|ไม่มี(?=\s*(?:จุด|ที่)ชาร์จ)|ติด(?:ตั้ง)?|มี(?=\s*(?:จุด|ที่)ชาร์จ))\s*"
            r"(?:(?:จุด|ที่)ชาร์จ\s*(?:รถไฟฟ้า|EV\b)|EV\b)", text, re.I,
        )
    }
    if len(charger) == 1:
        program["has_ev"] = charger.pop()
    elif charger:
        program["ev_conflict"] = True
    region = re.search(r"สร้างที่\s*(?:ภาค)?(กรุงเทพฯ?|กลาง|เหนือ|อีสาน|ตะวันออกเฉียงเหนือ|ตะวันออก|ตะวันตก|ใต้)", text)
    if region:
        program["region_code"] = {
            "เหนือ": "north", "ตะวันออกเฉียงเหนือ": "northeast", "อีสาน": "northeast",
            "ตะวันออก": "east", "ตะวันตก": "west", "ใต้": "south",
        }.get(region[1], "central_bkk")
    # BQ-7: narrow-lot priority (default extend depth)
    if re.search(r"(?:ลดขนาดห้อง|ชุด\s*compact|คงความลึก)", text, re.I):
        program["narrow_lot_priority"] = "compact_rooms"
    elif re.search(r"(?:ยืดตัวบ้านไปด้านหลัง|คงขนาดห้อง)", text, re.I):
        program["narrow_lot_priority"] = "extend_depth"
    return program


def _parse_site_wide(text: str) -> dict[str, Any]:
    """Parse site data and expose aliases used by live artifact evidence."""

    road_widths = {float(value) for value in _ROAD_WIDTH.findall(text)}
    lot_text = _ROAD_WIDTH.sub(" ", text)
    # Shared final unit ("กว้าง 12 ลึก 20 เมตร"). Normalize a lot pair into
    # the existing rectangle path, leaving declared area and shape guards intact.
    lot_text = re.sub(
        r"(?:ถนน|ห้อง|อาคาร|โรงรถ|ตัวบ้าน)[^\s,]{0,12}\s*กว้าง\s*\d+(?:\.\d+)?\s*"
        r"ลึก\s*\d+(?:\.\d+)?\s*(?:เมตร|ม\.|m\b)", " ", lot_text, flags=re.I,
    )
    lot_text = re.sub(
        r"(?:ที่ดิน|แปลง|(?<!\S)|(?<=\.))(?:หน้า)?กว้าง\s*(\d+(?:\.\d+)?)\s*"
        r"ลึก\s*(\d+(?:\.\d+)?)\s*(เมตร(?!\s*ยกกำลัง)|ม\.(?![²2])|m\b)",
        r"ที่ดิน \1×\2 \3", lot_text, flags=re.I,
    )
    site = _parse_site(lot_text)
    rectangles = list(re.finditer(
        r"(?:ที่ดิน|แปลง|ขนาดแปลง|\b(?:lot|plot|land)\b)\s*(?:ขนาด|กว้าง)?\s*"
        r"(?:\d+(?:\.\d+)?\s*(?:ตร\.ว\.|ตารางวา)\s*)?"
        r"(\d+(?:\.\d+)?)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*"
        r"(?:เมตร(?!\s*ยกกำลัง)|ม\.(?![²2])|m\b|(?=(?:หรือ|\bor\b)\s*\d+(?:\.\d+)?\s*[x×*]\s*\d))",
        lot_text, re.I,
    ))
    shape_text = re.sub(
        r"(?:บ้าน|อาคาร|ห้อง|หลังคา)\s*(?:เป็น)?(?:รูป|ทรง)?\s*(?:ตัว\s*(?:แอล|L)|สามเหลี่ยม|คางหมู|หลายเหลี่ยม)|"
        r"\b(?:L[- ]shaped|triangular|trapezoidal|irregular)\s+(?:house|room|roof)\b", " ", lot_text, flags=re.I,
    )
    irregular = re.search(
        r"รูปตัว\s*(?:แอล|L)|ไม่(?:ใช่|เป็น)?\s*(?:รูป)?สี่เหลี่ยม|คางหมู|สามเหลี่ยม|หลายเหลี่ยม|"
        r"\b(?:irregular|trapezoid\w*|triang\w*|L[- ]shaped|non[- ]?rectangular|not rectangular)\b",
        shape_text, re.I,
    )
    # Only an alternative adjacent to a lot is another lot, not room sizes later on.
    alternative = rectangles and re.match(
        r"\s*(?:หรือ|\bor\b)\s*(?:(?:ที่ดิน|แปลง|lot|plot|land)\s*)?\d+(?:\.\d+)?\s*[x×*]\s*\d",
        lot_text[rectangles[0].end():], re.I,
    )
    multiple = len(rectangles) > 1 or alternative or re.search(
        r"(?:หลาย|สอง|[2-9]|\d{2,})\s*แปลง|\b(?:two|multiple|[2-9]|\d{2,})\s+(?:plots|lots)\b", lot_text, re.I,
    )
    if irregular or multiple:
        site["explicit_lot_rectangle"] = False
    elif len(rectangles) == 1 and site["plot_width_m"] is None and site["plot_depth_m"] is None:
        width, depth = map(float, rectangles[0].groups())
        if 0 < width * depth / SQM_PER_SQWAH < float("inf"):
            site["plot_width_m"], site["plot_depth_m"] = width, depth
            # Keep declared area separate so a later survey answer always wins.
            site["explicit_lot_rectangle"] = True
    if len(road_widths) == 1:
        road_width, = road_widths
        if 0 < road_width < float("inf"):
            site["road_width_m"] = road_width
    site["land_area_sqw"] = site.get("land_area_sqw") or _first_float(text, [
        r"(?:lot|land|site)\s*(?:area)?\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:square\s*wah|sq\.?\s*wah|sqw)\b",
        r"(\d+(?:\.\d+)?)\s*(?:square\s*wah|sq\.?\s*wah|sqw)\b",
    ])
    if site["land_area_sqw"] is None:
        area_m2 = _first_float(lot_text, [
            rf"(?:ที่ดิน|lot\s*area|land\s*area)\s*(?:ขนาด|เนื้อที่|ประมาณ|is|=|:)?"
            rf"\s*(\d+(?:\.\d+)?)\s*{_AREA_UNIT}",
        ])
        if area_m2 is not None and area_m2 > 0:
            site["land_area_sqw"] = area_m2 / SQM_PER_SQWAH
    site["plot_width_m"] = site.get("plot_width_m") or _first_float(lot_text, [
        r"(?:lot|plot|site)?\s*(?:width|frontage)\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b",
        r"(\d+(?:\.\d+)?)\s*m\s*(?:wide|frontage)\b",
    ])
    site["plot_depth_m"] = site.get("plot_depth_m") or _first_float(text, [
        r"(?:lot|plot|site)?\s*(?:depth|length)\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*m\b",
        r"(\d+(?:\.\d+)?)\s*m\s*(?:deep|long)\b",
    ])
    return site


ROOF_FIELD_ALIASES = {"type": "roof_type", "slope": "roof_slope", "material": "roof_material"}
_ROOF_FORM = re.compile(
    r"(?P<parapet>โมเดิร์น\s*ซ่อนหลังคา|ซ่อนหลังคา|กระบังหลังคา|\bmodern\s+parapet\b|\bparapet\s+roof\b)|"
    r"(?P<hip>ปั้นหยา|\bhip(?:ped)?\b)|(?P<flat>หลังคา\s*(?:ทรง)?แบน|\bflat\s+roof\b)|"
    r"(?P<mono>เพิงหมาแหงน|\b(?:skillion|shed roof|mono[- ]pitch)\b)|(?P<gable>จั่ว|\bgable(?:d)?\b)",
    re.IGNORECASE,
)
_ROOF_TYPES = {
    "parapet": "mono_pitch",
    "hip": "hip_roof",
    "flat": "flat_roof",
    "mono": "mono_pitch",
    "gable": "gable_roof",
}


def roof_input_fields(roof: dict[str, Any]) -> set[str]:
    """Recover selected fields from a current Brief or a legacy saved mapping."""
    fields = roof.get("input_fields")
    if isinstance(fields, list):
        return set(fields) & ROOF_FIELD_ALIASES.keys()
    return {field for field, alias in ROOF_FIELD_ALIASES.items()
            if roof.get(field, roof.get(alias)) is not None}


def _parse_roof(text: str) -> dict[str, Any]:
    # Mask carport requests before parsing the main roof. A decision can
    # arrive in the same turn as a new roof shape or explicit slope.
    deck_pattern = (
        r"(?P<cancel>ยกเลิก\s*)?"
        r"(?:(?:โรงรถ|โรงจอดรถ|ที่จอดรถ)\s*(?:หลังคา\s*)?แบน"
        r"|หลังคา\s*(?:โรงรถ|โรงจอดรถ|ที่จอดรถ)\s*แบน|\bcarport\s+flat\s+deck\b)"
    )
    decks = list(re.finditer(deck_pattern, text, re.I))
    deck_update: dict[str, Any] = {}
    if decks:
        last = decks[-1]
        negated = re.search(r"(?:ไม่|อย่า)\s*(?:(?:ต้อง|ให้|ขอ|อยาก|ต้องการ)\s*)*$", text[:last.start()])
        if last.group("cancel") and not negated:
            deck_update["cancel_carport_deck"] = True
        else:
            deck_update["carport_roof_style"] = "flat_deck"
        text = re.sub(deck_pattern, " ", text, flags=re.I)
    forms = list(_ROOF_FORM.finditer(text))
    last_group = str(forms[-1].lastgroup) if forms else ""
    roof_type = _ROOF_TYPES[last_group] if forms else "gable_roof"
    has_parapet = last_group == "parapet" or (
        last_group == "mono" and bool(re.search(r"กันตก|ผนังกระบัง|\bparapet\b", text, re.I))
    )
    slope = _first_float(text, [
        r"(?:ความชัน|roof\s*slope|slope)\s*(?:is|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:องศา|°|deg(?:rees?)?)?",
        r"(\d+(?:\.\d+)?)\s*(?:องศา|°|deg(?:rees?)?)\s*(?:roof\s*)?slope",
        r"\broof\s*(?:at\s+)?(\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?)?\b)",
        r"(?:ปั้นหยา|จั่ว|เพิงหมาแหงน)\s*(\d+(?:\.\d+)?)\s*(?:องศา|°)",
    ])
    roof_context = forms or re.search(r"หลังคา|\broof\b|เมทัล\s*ชีท|\bmetal sheet\b|มุง", text, re.I)
    if not roof_context and slope is None:
        return {**deck_update, "input_fields": []} if deck_update else {}

    solar_ready = _parse_solar(text).get("intent") in {"ready", "installed"}
    inputs = []
    if forms:
        inputs.append("type")
    if slope is not None:
        inputs.append("slope")
    assumed_tile = False
    if re.search(r"กระเบื้อง(?:ดินเผา|เซรามิก)|\b(?:clay|ceramic)\s+tiles?\b", text, re.I):
        material = "clay_tile"
        inputs.append("material")
    elif re.search(r"(?:มุง|หลังคา\s*)กระเบื้อง|กระเบื้องคอนกรีต|\b(?:roof|concrete)\s+tiles?\b", text, re.I):
        material = "concrete_tile"
        assumed_tile = not bool(re.search(r"กระเบื้องคอนกรีต|\bconcrete\s+tiles?\b", text, re.I))
        inputs.append("material")
    else:
        material = "metal_sheet_solar_ready" if solar_ready else "metal_sheet"
        if re.search(r"เมทัล\s*ชีท|\bmetal\s+sheet\b", text, re.I):
            inputs.append("material")
    default_slope = 5.0 if has_parapet else 25.0
    values = {"type": roof_type, "slope": default_slope if slope is None else slope, "material": material}
    return {
        **values,
        **{alias: values[field] for field, alias in ROOF_FIELD_ALIASES.items()},
        "solar_ready": solar_ready,
        **({"parapet": True, "roof_style": "modern_parapet"} if has_parapet else {}),
        **deck_update,
        "source_status": "user_provided" if inputs else "assumption",
        "input_fields": inputs,
        "material_selection_assumed": assumed_tile,
    }


def _parse_solar(text: str) -> dict[str, Any]:
    """Extract explicit Solar intent and sizing inputs without inventing defaults."""

    lower = text.casefold()
    if not re.search(r"\bsolar\b|โซลาร์|โซลาเซลล์|โซล่าเซลล์|แผงละ|ต่อแผง", lower):
        return {}

    explicit_none = bool(
        re.search(
            r"\b(?:no|without)\s+solar\b|\bsolar\s+(?:none|excluded)\b|"
            r"(?:ไม่ติด(?:ตั้ง)?|ไม่เอา|ไม่มี)\s*(?:solar|โซลาร์|โซลาเซลล์|โซล่าเซลล์)",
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
                    r"([+-]?\d+(?:\.\d+)?)\s*(?:hours?|hrs?)\s*/?\s*day"
                ),
                r"(?:เปิด|ใช้)?แอร์\s*(?:เฉลี่ย\s*)?(?:วันละ\s*)?([+-]?\d+(?:\.\d+)?)\s*(?:ชั่วโมง|ชม\.?)(?:\s*(?:ต่อ|/)\s*วัน)?",
            ),
        ),
        (
            "ev_kwh_per_day",
            (
                r"\bEV\b.{0,20}?([+-]?\d+(?:\.\d+)?)\s*kWh\s*/?\s*day",
                r"(?:ชาร์จรถไฟฟ้า|EV)\s*(?:วันละ\s*)?([+-]?\d+(?:\.\d+)?)\s*(?:กิโลวัตต์ชั่วโมง|kWh|หน่วย)(?:\s*(?:ต่อ|/)\s*วัน)?",
            ),
        ),
        (
            "peak_sun_hours",
            (
                r"peak\s*sun\s*hours?.{0,8}?([+-]?\d+(?:\.\d+)?)",
                r"(?:แดดเต็มที่|แดดเทียบเท่า|ชั่วโมงแดดเทียบเท่า)\s*(?:วันละ\s*)?([+-]?\d+(?:\.\d+)?)\s*(?:ชั่วโมง|ชม\.?)",
                r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*(?:PSH|peak\s*sun\s*hours?)",
            ),
        ),
        (
            "panel_watt",
            (
                r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*W(?:att)?\s*(?:PV\s*)?panels?",
                r"แผง(?:โซลาร์)?\s*(?:ละ|ขนาด|กำลัง)?\s*([+-]?\d+(?:\.\d+)?)\s*(?:วัตต์|W\b)",
                r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*(?:วัตต์|W)\s*(?:ต่อ|/)\s*แผง",
                r"panels?.{0,8}?([+-]?\d+(?:\.\d+)?)\s*W(?:att)?",
            ),
        ),
        (
            "roof_area_m2",
            (
                (
                    r"(?:usable\s*)?(?:solar\s*)?roof\s*area.{0,8}?"
                    r"([+-]?\d+(?:\.\d+)?)\s*(?:m2|m²|sqm)"
                ),
                r"พื้นที่หลังคา\s*(?:สำหรับ|ที่ใช้|ที่วาง|ติดตั้ง|วาง)\s*(?:ติดตั้ง)?(?:แผง)?โซลาร์\s*"
                r"([+-]?\d+(?:\.\d+)?)\s*(?:ตารางเมตร|ตร\.?ม\.?|m2|m²)",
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

    # A bare capacity next to "solar" could describe a system or one module.
    # Preserve the request separately and never turn totals/counts into a rating.
    if intent != "none":
        total = _first_float(text, [
            r"(?:กำลังรวม|รวมทั้งระบบ|รวม|total)\s*(\d+(?:\.\d+)?)\s*(?:วัตต์|W\b)",
            r"(\d+(?:\.\d+)?)\s*(?:วัตต์|W)\s*(?:รวมทั้งระบบ|total)",
        ])
        count = _first_int(text, [r"(\d+)\s*(?:แผง|panels?\b)"])
        if total is not None:
            result["requested_total_watt"] = total
        if count is not None:
            result["requested_panel_count"] = count
        bare = _first_float(text, [r"(?:โซลาร์|\bsolar)\s*(\d+(?:\.\d+)?)\s*(?:วัตต์|W\b)"])
        if bare is not None and total is None and "panel_watt" not in result:
            result["unconfirmed_watt"] = bare

    if "ev_kwh_per_day" not in result and re.search(r"ไม่ชาร์จรถไฟฟ้า|ไม่ชาร์จ\s*EV\b", text, re.I):
        result["ev_kwh_per_day"] = 0.0
    efficiency = re.search(
        r"(?:\bderate|ประสิทธิผลระบบ(?:โซลาร์)?)\s*(?:[=:]|factor|เท่ากับ)?\s*"
        r"([+-]?\d+(?:\.\d+)?)\s*(%|เปอร์เซ็นต์)?", text, re.I,
    )
    if efficiency:
        derate = float(efficiency[1])
        result["derate"] = derate / 100.0 if efficiency[2] or derate > 1 else derate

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
    if "คอนเทมโพรารีปั้นหยา" in lower or "contemporary hip" in lower:
        catalog["style_profile"] = "contemporary_hip"
    elif any(term in lower for term in ["โมเดิร์นไทย", "โมเดิร์นทรอปิคอล", "modern thai", "tropical"]):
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
        "pump_head_m": {"value": PRELIMINARY_PUMP_HEAD_M, "status": "assumption"},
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


def _soil_bearing_kpa(text: str) -> float | None:
    # The legacy soil notation t/m² means metric tonne-force per square metre.
    # 1 kgf = 9.80665 N (NIST SP 811, Appendix B). Store only kPa.
    match = re.search(
        r"(?:soil\s*bearing|bearing\s*capacity|กำลังดิน)\s*[:=]?\s*([+-]?\d+(?:\.\d+)?)\s*"
        r"(kpa\b|tf?\s*/\s*m(?:²|2|\^2)|ตัน\s*/\s*ตร\.?ม\.?)",
        text, flags=re.IGNORECASE,
    )
    if not match:
        return None
    value = float(match[1])
    return value if match[2].lower() == "kpa" else round(value * 9.80665, 6)


def _parse_engineering(text: str) -> dict[str, Any]:
    """Extract engineering-level fields from structured input."""
    return {
        "floor_to_floor_m": _first_float(text, [
            r"floor[- ]to[- ]floor\s*[=:]\s*(\d+(?:\.\d+)?)\s*m",
            r"ชั้น\s*(?:1|หนึ่ง)\s*ถึง\s*ชั้น\s*(?:2|สอง)\s*[=:]\s*(\d+(?:\.\d+)?)\s*m",
            r"(?:ชั้นล่างสูง|ยกสูงชั้นล่าง|พื้นถึงพื้น)\s*(?:ประมาณ|เป็น|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)",
        ]),
        "ceiling_height_m": _first_float(text, [
            r"(?:ฝ้า(?:เพดาน)?|เพดาน|ceiling)\s*(?:สูง|[=:])?\s*(\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m\b)(?!\s*[/²³23])",
        ]),
        "wall_exterior_mm": _first_float(text, [
            r"(?:ผนัง(?:ภาย)?นอก|exterior\s*wall|wall\s*ext)\s*(?:หนา|[=:])?\s*(\d+(?:\.\d+)?)\s*(?:มิลลิเมตร|มม\.?|mm\b)",
        ]),
        "wall_interior_mm": _first_float(text, [
            r"(?:ผนัง(?:ภาย)?ใน|interior\s*wall|wall\s*int)\s*(?:หนา|[=:])?\s*(\d+(?:\.\d+)?)\s*(?:มิลลิเมตร|มม\.?|mm\b)",
        ]),
        "water_tank_l": _first_float(text, [
            r"(?:ถังน้ำ|tank)\s*[=:]\s*(\d+(?:\.\d+)?)\s*[lL]",
        ]),
        "septic_l": _first_float(text, [
            r"(?:septic|บ่อเกรอะ)\s*[=:]\s*(\d+(?:\.\d+)?)\s*[lL]",
        ]),
        "pump_head_m": _first_float(text, [
            r"(?:\bpump(?:\s+head)?|(?:เฮด|เฮดรวม)?ปั๊ม(?:น้ำ)?)\s*[:=]?\s*(?:ประมาณ\s*)?"
            r"([+-]?\d+(?:\.\d+)?)\s*(?:เมตร|ม\.|m(?:eters?)?\b)(?!\s*[/²³23])",
        ]),
        "soil_bearing_kpa": _soil_bearing_kpa(text),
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


def calculated_lot_area(site: dict[str, Any]) -> float | None:
    """Derive area only for a supplied lot W × D, never from assumed dimensions."""
    if site.get("explicit_lot_rectangle") is not True or site.get("land_area_sqw") is not None:
        return None
    width, depth = site.get("plot_width_m"), site.get("plot_depth_m")
    if width is None or depth is None or site.get("lot_dimension_status") == "assumed_from_area":
        return None
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (width, depth)):
        return None
    try:
        return rectangle_area_sqw(width, depth)
    except (ValueError, OverflowError):
        return None


def _site_area_conflict(mapping: dict[str, Any]) -> dict[str, float] | None:
    site = mapping.get("site", {})
    return rectangular_area_conflict(_as_float(site.get("plot_width_m")),
        _as_float(site.get("plot_depth_m")), _as_float(site.get("land_area_sqw")))


def _unresolved_fields(mapping: dict[str, Any], *, include_optional: bool = False) -> list[str]:
    unresolved: list[str] = []
    site = mapping.get("site", {})
    if site.get("direction_conflict"):
        unresolved.append("direction_conflict")
    if site.get("vehicle_access_requested") and site.get("vehicle_access_side") not in ("left", "right"):
        unresolved.append("vehicle_access_side")
    program = mapping.get("program", {})
    roof = mapping.get("roof", {})
    if program.get("ev_conflict"):
        unresolved.append("ev_conflict")
    # A house of one storey has entry steps only, and those are straight.
    unresolved += [name for name in _UNSUPPORTED_REQUESTS
                   if program.get(name) and not (name == "supported_stair_shape" and program.get("floor_count") == 1)]
    roof_inputs = roof_input_fields(roof)
    if roof.get("carport_roof_style") == "flat_deck":
        unresolved.append("carport_roof_style")
    if (program.get("ac_target_rooms") == [] and (mapping.get("solar") or {}).get("intent") != "none"
            and not program.get("has_ev")):
        unresolved.append("solar_target_load")
    solar = mapping.get("solar") or {}
    if solar.get("intent") in {"installed", "ready"}:
        if "unconfirmed_watt" in solar and "panel_watt" not in solar:
            unresolved.append("solar_input_watt_basis")
        for field, minimum, maximum in (
            ("ac_hours_per_day", 0, 24), ("ev_kwh_per_day", 0, None),
            ("peak_sun_hours", 0, 24), ("panel_watt", 0, None),
            ("roof_area_m2", 0, None), ("derate", 0, 1),
        ):
            if field not in solar:
                continue
            number = _as_float(solar[field])
            if (number is None or not minimum <= number < float("inf")
                    or (maximum is not None and number > maximum)
                    or (number == 0 and field not in {"ac_hours_per_day", "ev_kwh_per_day"})):
                unresolved.append("solar_input_" + field)
    if "type" in roof_inputs and roof.get("type", roof.get("roof_type")) == "flat_roof":
        unresolved.append("supported_roof_type")
    slope = _as_float(roof.get("slope", roof.get("roof_slope")))
    if "slope" in roof_inputs and (slope is None or not 0 < round(slope, 2) < 90):
        unresolved.append("valid_roof_slope")
    area = _as_float(program.get("target_house_area_m2"))
    parking_count = _as_float(program.get("parking_count")) or 0
    if parking_count > 0 and program.get("parking_custom_vehicle") and program.get("parking_vehicle_height_m") is None:
        unresolved.append("parking_vehicle_height_m")
    if (parking_count > 0 and area is not None and area > 0
            and not isinstance(program.get("parking_included_in_target_area"), bool)):
        unresolved.append("parking_area_basis")
    if site.get("explicit_lot_rectangle") is False:
        unresolved.append("site_shape")
    # A concept with no supplied plot can use residential draft defaults.
    # Once the user describes a site, keep its missing facts and any
    # unresolved confirmations visible even when a draft is possible.
    if (not include_optional and program.get("residential_brief_profile") == RESIDENTIAL_BRIEF_PROFILE
            and site.get("explicit_lot_rectangle") is not False
            and all(site.get(k) is None for k in ("land_area_sqw", "plot_width_m", "plot_depth_m"))):
        return unresolved
    if site.get("plot_width_m") is None:
        unresolved.append("plot_width")
    if site.get("plot_depth_m") is None:
        unresolved.append("plot_depth")
    if site.get("land_area_sqw") is None and calculated_lot_area(site) is None:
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


ROOF_TYPE_QUESTION = "ระบบยังสร้างหลังคาแบนไม่ได้ค่ะ เลือกหลังคาจั่ว ปั้นหยา หรือเพิงหมาแหงนแทนได้ไหมคะ?"


def _parking_area_question(mapping: dict[str, Any]) -> str:
    area = float(mapping["program"]["target_house_area_m2"])
    return f"พื้นที่ {area:g} ตร.ม. นี้รวมที่จอดรถแล้วไหม?"


_SOLAR_TARGET_QUESTION = "เมื่อไม่ติดแอร์ ยังไม่มีโหลดสำหรับกำหนดขนาดโซลาร์ ต้องการเลือกไม่ติดโซลาร์ หรือทบทวนโหลดที่ใช้คำนวณคะ"
_CARPORT_STYLE_QUESTION = "ยังไม่รองรับหลังคาโรงรถแบนแยกจากตัวบ้าน ต้องการยกเลิกหลังคาโรงรถแบนหรือไม่คะ"


def _follow_up_choices(unresolved: list[str], mapping: dict[str, Any]) -> dict[str, list[str]]:
    choices: dict[str, list[str]] = {}
    if "solar_target_load" in unresolved:
        choices[_SOLAR_TARGET_QUESTION] = [
            "ไม่ติดโซลาร์", "ติดแอร์เฉพาะห้องนอน", "ติดแอร์ห้องนอนและห้องรับแขก",
        ]
    if "carport_roof_style" in unresolved:
        choices[_CARPORT_STYLE_QUESTION] = ["ยกเลิกหลังคาโรงรถแบน"]
    if "vehicle_access_side" in unresolved:
        choices[VEHICLE_ACCESS_QUESTION] = ["เว้นทางรถเข้าฝั่งซ้าย", "เว้นทางรถเข้าฝั่งขวา"]
    for name, (_pattern, choice, question) in _UNSUPPORTED_REQUESTS.items():
        if name in unresolved:
            choices[question] = [choice]
    if "supported_roof_type" in unresolved:
        choices[ROOF_TYPE_QUESTION] = [
            "หลังคาทรงจั่ว",
            "หลังคาปั้นหยา",
            "หลังคาเพิงหมาแหงน",
            "หลังคาโมเดิร์นซ่อนหลังคา",
        ]
    if "parking_area_basis" in unresolved:
        choices[_parking_area_question(mapping)] = ["ใช่", "ไม่ใช่"]
    return choices


def _follow_up_questions(unresolved: list[str], mapping: dict[str, Any] | None = None) -> list[str]:
    templates = {
        "vehicle_access_side": VEHICLE_ACCESS_QUESTION,
        "supported_roof_type": ROOF_TYPE_QUESTION,
        **{name: question for name, (_pattern, _choice, question) in _UNSUPPORTED_REQUESTS.items()},
        "solar_target_load": _SOLAR_TARGET_QUESTION,
        "solar_input_ac_hours_per_day": "เปิดแอร์วันละกี่ชั่วโมง (0 ถึง 24) โปรดระบุพร้อมคำว่าโซลาร์ค่ะ",
        "solar_input_ev_kwh_per_day": "โปรดระบุพลังงานชาร์จรถไฟฟ้าต่อวันสำหรับโซลาร์ เป็น kWh ตั้งแต่ 0 ขึ้นไปค่ะ",
        "solar_input_peak_sun_hours": "โปรดระบุชั่วโมงแดดเทียบเท่าสำหรับโซลาร์ มากกว่า 0 ถึง 24 ชั่วโมงต่อวันค่ะ",
        "solar_input_watt_basis": "กำลังโซลาร์ที่ระบุเป็นวัตต์ต่อแผงหรือกำลังรวมทั้งระบบคะ",
        "solar_input_panel_watt": "แผงโซลาร์มีกำลังกี่วัตต์ต่อแผง โปรดระบุค่ามากกว่า 0 ค่ะ",
        "solar_input_roof_area_m2": "พื้นที่หลังคาสำหรับโซลาร์กี่ตารางเมตร โปรดระบุค่ามากกว่า 0 ค่ะ",
        "solar_input_derate": "โปรดระบุประสิทธิผลระบบโซลาร์มากกว่า 0 ถึง 100 เปอร์เซ็นต์ค่ะ",
        "carport_roof_style": _CARPORT_STYLE_QUESTION,
        "valid_roof_slope": "กรุณาระบุความชันหลังคามากกว่า 0 และน้อยกว่า 90 องศาค่ะ",
        "parking_vehicle_height_m": "ความสูงรวมรถพร้อมอุปกรณ์บนหลังคากี่เมตรคะ? เช่น 'ความสูงรวมรถ 2.35 เมตร'",
        "plot_width": "ที่ดินหน้ากว้างกี่เมตรคะ",
        "plot_depth": "ที่ดินลึกกี่เมตรคะ",
        "site_shape": "เลือกที่ดินหนึ่งแปลงค่ะ ถ้าเป็นสี่เหลี่ยมผืนผ้าให้ระบุขนาดกว้าง × ลึกเป็นเมตร ถ้าเป็นรูปอื่นต้องตรวจแนวเขตก่อนออกผังค่ะ",
        "land_area_sqw": "ที่ดินกี่ตารางวาคะ",
        "site_area_consistency": "พื้นที่ที่ดินไม่ตรงกับหน้ากว้างคูณความลึก กรุณายืนยันพื้นที่หรือขนาดด้านที่ถูกต้องค่ะ",
        "ev_conflict": "ต้องการติดตั้งจุดชาร์จ EV หรือไม่คะ",
        "direction_conflict": "ทิศหน้าบ้านกับทิศเหนือขัดกัน โปรดยืนยันทั้งสองทิศอีกครั้งค่ะ",
        "road_orientation": "ถนนอยู่ทิศไหนของแปลงคะ",
        "north_direction": "ทิศเหนือจริงของแปลงตรงกับหน้าบ้านหรือไม่คะ",
        # Engineering review stays in the internal status, never a customer question.
    }
    if mapping is not None and "parking_area_basis" in unresolved:
        templates["parking_area_basis"] = _parking_area_question(mapping)
    if "site_shape" in unresolved:
        unresolved = [field for field in unresolved if field not in {"plot_width", "plot_depth"}]
    return [templates[field] for field in unresolved if field in templates][:5]


def _compute_source_status(
    mapping: dict[str, Any],
    unresolved: list[str],
) -> dict[str, _SourceStatus]:
    """Compute per-field source_status based on extraction source.

    Rules:
    - Fields extracted from user input (non-None in program/site/catalog) → "verified"
    - Fields from defaults section → "inferred"
    - Customer-supplied engineering inputs and acknowledgements → "preliminary"
    - Fields in unresolved list → "needs_data"
    - Other sections (roof, structure) → "preliminary"
    """
    source_status: dict[str, _SourceStatus] = {}

    # ── Program fields ──────────────────────────────────────────────
    program = mapping.get("program", {})
    for key, value in program.items():
        source_status[f"program.{key}"] = "preliminary" if value is not None else "needs_data"
    if "residential_brief_profile" in program:
        source_status["program.residential_brief_profile"] = "inferred"
    for key in ("floor_count", "bedroom_count", "bathroom_count",
                 "occupant_count", "parking_count", "budget_million_thb",
                 "layout_variant", "stair_side", "target_house_area_m2", "parking_side", "parking_integration",
                 "parking_included_in_target_area", "parking_vehicle_height_m", "parking_ceiling_mode"):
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
    for key, entry in defaults.items():
        path = f"defaults.{key}"
        if isinstance(entry, dict) and entry.get("status") == "user_provided":
            source_status[path] = "preliminary"
        elif isinstance(entry, dict) and entry.get("status") == "engineer_review":
            source_status[path] = "needs_data"
        else:
            source_status[path] = "inferred"

    # ── Engineering fields ───────────────────────────────────────────
    engineering = mapping.get("engineering", {})
    for key, value in engineering.items():
        path = f"engineering.{key}"
        # The Brief records a declaration or acknowledgement, never a professional signature.
        if value is not None:
            source_status[path] = "preliminary"
        else:
            source_status[path] = "needs_data"

    # ── Roof fields ──────────────────────────────────────────────────
    roof = mapping.get("roof", {})
    selected = roof_input_fields(roof) if "input_fields" in roof else set()
    if roof.get("material_selection_assumed"):
        selected.discard("material")
    verified_keys = selected | {ROOF_FIELD_ALIASES[field] for field in selected}
    for key in roof.keys() - {"input_fields", "material_selection_assumed"}:
        source_status[f"roof.{key}"] = "verified" if key in verified_keys else "preliminary"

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

    if calculated_lot_area(site) is not None:
        source_status["site.land_area_sqw"] = "inferred"
    if "site_area_consistency" in unresolved or "site_shape" in unresolved:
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
    # Resolve a currency amount before considering a shorthand in millions.
    # Invalid grouping must not turn the first digit into a million-baht budget.
    match = re.search(
        r"(?:งบ(?:ประมาณ)?|budget)\s*(?:ไม่เกิน|ประมาณ|[:=])?\s*(THB\b|฿)?\s*"
        r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(ล้าน|แสน|หมื่น|พัน|บาท|thb\b|m\b|million|k\b|10\^[36])?",
        text, flags=re.I,
    )
    if match:
        raw = match[2]
        if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", raw):
            return None
        value = float(raw.replace(",", ""))
        unit = (match[3] or "").lower()
        if unit in {"บาท", "thb"} or (not unit and (match[1] or "," in raw)):
            return value / 1_000_000
    else:
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(ล้าน|แสน|หมื่น|พัน|million|10\^[36]|k\b)",
            text, flags=re.I,
        )
        if not match:
            return None
        value = float(match[1])
        unit = match[2].lower()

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


_NORTH_BEARING = r"(?:ทิศเหนือ(?:จริง)?|(?:true\s+)?north)\s*(\d+(?:\.\d+)?)\s*(?:องศา|degrees?|deg|°)"


_NORTH_BEHIND = re.compile(r"ทิศเหนือ(?:จริง)?\s*อยู่\s*(?:ด้าน)?หลังบ้าน")
_FRONT_FACING = re.compile(
    r"(?:หน้าบ้าน|บ้านหัน|หันหน้า|หันไปทาง)\s*(?:หัน)?(?:ไป)?(?:ทาง)?\s*(?:ทิศ)?\s*"
    r"(เหนือ|ใต้|ตะวัน(?:ออก|ตก)(?:เฉียง(?:เหนือ|ใต้))?)|"
    r"\b(?:facing|faces|front\s+is)\s+((?:north|south)(?:east|west)?|east|west)\b",
)


def _orientation(text: str) -> str | None:
    orientations = {
        "ตะวันออกเฉียงเหนือ": "northeast", "ตะวันออกเฉียงใต้": "southeast",
        "ตะวันตกเฉียงเหนือ": "northwest", "ตะวันตกเฉียงใต้": "southwest",
        "northeast": "northeast", "southeast": "southeast",
        "northwest": "northwest", "southwest": "southwest",
        "เหนือ": "north",
        "north": "north",
        "ใต้": "south",
        "south": "south",
        "ตะวันออก": "east",
        "east": "east",
        "ตะวันตก": "west",
        "west": "west",
    }
    # A survey bearing can coexist with a different house-facing direction.
    directions = re.sub(_NORTH_BEARING, " ", text.lower())
    directions = re.sub(r"\b(north|south)[ -](east|west)\b", r"\1\2", directions)
    directions = re.sub(r"(?:ทิศ)?เหนือ(?:จริง)?\s*ไม่\s*ตรง|(?:true\s+)?north\s+(?:does\s+)?not\b", " ", directions)
    directions = re.sub(r"ใต้\s*(?:ชั้น|ห้อง|บันได|ถุน)|ภาค(?:เหนือ|ใต้|ตะวันออกเฉียงเหนือ|ตะวันออก|ตะวันตก)", " ", directions)
    facing = _FRONT_FACING.search(directions)
    if facing:
        return orientations[facing[1] or facing[2]]
    if _NORTH_BEHIND.search(directions):
        return "south"
    for key, value in orientations.items():
        if (key in directions if not key.isascii() else re.search(rf"\b{key}\b", directions)):
            return value
    return None


# ===================================================================
# Bug #2 / #3 resolvers — let north_direction and the engineer-default
# confirmation leave `unresolved` once the user actually answers them.
# ===================================================================

_ORIENTATION_DEGREES: dict[str, float] = {
    "north": 0.0,
    "northeast": 45.0,
    "east": 90.0,
    "southeast": 135.0,
    "south": 180.0,
    "southwest": 225.0,
    "west": 270.0,
    "northwest": 315.0,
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
        [_NORTH_BEARING],
    )
    behind = _NORTH_BEHIND.search(text)
    if (len({m[1] or m[2] for m in _FRONT_FACING.finditer(text.lower())}) > 1
            or behind and (site.get("front_orientation") != "south" or deg not in (None, 0)
                           or any(p in text for p in _NORTH_ALIGN_PHRASES))):
        site["direction_conflict"] = True
        return None
    if behind:
        return 0.0
    if deg is not None:
        return deg
    lower = text.lower()
    if any(phrase in lower for phrase in _NORTH_ALIGN_PHRASES) and not re.search(
        r"ไม่\s*ตรง(?:กับ)?\s*(?:หน้า|ถนน)|\bnot\s+(?:align|match|same)", lower,
    ):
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
