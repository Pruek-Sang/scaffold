"""
Price Catalog Parser v2 — reads price_material_central.md → price_catalog_seed_v2.json
====================================================================================
Fixes two critical bugs from v1:
1. Parses BOTH pipe-delimited tables AND raw text sequences (was missing ~4,464 raw-text items)
2. Uses 4-digit prefix classification with content-based electrical fallback detection

Usage:
    python src/database/scripts/parse_price_catalog_v2.py
    # Produces src/database/seeds/price_catalog_seed_v2.json
"""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent  # src/
DOC_PATH = PROJECT_ROOT / "docs" / "price_material_central.md"
OUTPUT_DIR = PROJECT_ROOT / "database" / "seeds"
OUTPUT_PATH = OUTPUT_DIR / "price_catalog_seed_v2.json"
BOQ_MATERIAL_TEXT_KINDS = frozenset({"concrete_material", "brick_block_stone"})
TABLE_UNIT_TEXT = {
    "อนั": "อัน", "ชด": "ชุด", "ถงั": "ถัง", "แผน่": "แผ่น",
    "เครอื่ ง": "เครื่อง", "ชนิ้": "ชิ้น", "ลงั": "ลัง", "กลอ่ ง": "กล่อง",
    "กอ้ น": "ก้อน", "ทอ่ น": "ท่อน", "100 กอ้ น/": "100 ก้อน/ถุง",
    "ตนั": "ตัน", "มว้ น": "ม้วน", "ถง": "ถุง",
    "60 แผน่": "60 แผ่น", "100 แผน่": "100 แผ่น", "144 แผน่": "144 แผ่น",
}
BOQ_MATERIAL_UNITS = {"ลบ.ม.": "m³", "ตร.ม.": "m²", "ก้อน": "ea", "ท่อน": "ea"}

# ---------------------------------------------------------------------------
# 4-digit prefix → (kind, discipline) mapping
# ---------------------------------------------------------------------------
PREFIX_4_MAP: dict[str, tuple[str, str]] = {
    # ── Civil ─────────────────────────────────────────────────────────────────
    "0101": ("concrete_material", "civil"),
    "0102": ("concrete_material", "civil"),
    "0201": ("brick_block_stone", "architectural"),
    "0203": ("brick_block_stone", "architectural"),
    "0204": ("brick_block_stone", "architectural"),
    "0205": ("brick_block_stone", "architectural"),
    "0208": ("brick_block_stone", "architectural"),
    "0209": ("brick_block_stone", "architectural"),
    "0210": ("brick_block_stone", "architectural"),
    "0301": ("pile_material", "civil"),
    "0303": ("pile_material", "civil"),
    "0304": ("pile_material", "civil"),
    "0307": ("pile_material", "civil"),
    "0308": ("pile_material", "civil"),
    "0401": ("steel_material", "civil"),
    "0402": ("steel_material", "civil"),
    "0403": ("steel_material", "civil"),
    "0404": ("steel_material", "civil"),
    "0405": ("steel_material", "civil"),
    # ── Architectural — Timber / Wood ────────────────────────────────────────
    "0502": ("timber_material", "architectural"),
    "0503": ("timber_material", "architectural"),
    "0504": ("timber_material", "architectural"),
    "0505": ("timber_material", "architectural"),
    "0506": ("timber_material", "architectural"),
    "0507": ("timber_material", "architectural"),
    "0508": ("timber_material", "architectural"),
    "0510": ("timber_material", "architectural"),
    "0511": ("timber_material", "architectural"),
    "0513": ("timber_material", "architectural"),  # Ceiling / ฝ้า (garbled OCR)
    "0517": ("timber_material", "architectural"),
    "0518": ("timber_material", "architectural"),
    "0521": ("timber_material", "architectural"),
    "0522": ("timber_material", "architectural"),
    "0523": ("timber_material", "architectural"),
    "0527": ("timber_material", "architectural"),
    "0528": ("timber_material", "architectural"),
    # ── Electrical (under timber prefix — cable/wiring accessories) ──────────
    "0514": ("electrical_material", "electrical"),
    "0515": ("electrical_material", "electrical"),
    "0524": ("electrical_material", "electrical"),
    # ── Architectural — Doors, Glass ─────────────────────────────────────────
    "0701": ("door_window_material", "architectural"),
    "0801": ("glass_material", "architectural"),
    "0804": ("glass_material", "architectural"),
    "0807": ("glass_material", "architectural"),
    # ── Sanitary / Plumbing ──────────────────────────────────────────────────
    "0902": ("plumbing_material", "sanitary"),
    "0906": ("plumbing_material", "sanitary"),
    "0907": ("plumbing_material", "sanitary"),
    "0908": ("plumbing_material", "sanitary"),
    "0909": ("plumbing_material", "sanitary"),
    "0912": ("plumbing_material", "sanitary"),
    "0914": ("plumbing_material", "sanitary"),
    "0916": ("plumbing_material", "sanitary"),
    "0921": ("plumbing_material", "sanitary"),
    "0922": ("plumbing_material", "sanitary"),
    "0923": ("plumbing_material", "sanitary"),
    "0926": ("plumbing_material", "sanitary"),
    "0927": ("plumbing_material", "sanitary"),
    "0928": ("plumbing_material", "sanitary"),
    # ── Architectural — Hardware / Finishes ──────────────────────────────────
    "1202": ("hardware_material", "architectural"),
    "1204": ("hardware_material", "architectural"),
    "1205": ("hardware_material", "architectural"),
    "1206": ("hardware_material", "architectural"),
    "1207": ("hardware_material", "architectural"),
    "1208": ("hardware_material", "architectural"),
    "1209": ("hardware_material", "architectural"),
    "1210": ("hardware_material", "architectural"),
    "1211": ("hardware_material", "architectural"),
    "1212": ("hardware_material", "architectural"),
    "1213": ("hardware_material", "architectural"),
    "1402": ("insulation_material", "architectural"),
    "1411": ("insulation_material", "architectural"),
    "1414": ("insulation_material", "architectural"),
    "1417": ("insulation_material", "architectural"),
    "1419": ("insulation_material", "architectural"),
    "1421": ("insulation_material", "architectural"),
    "1422": ("insulation_material", "architectural"),
    "1801": ("waterproof_material", "architectural"),
    "1802": ("waterproof_material", "architectural"),
    "1803": ("waterproof_material", "architectural"),
    "1804": ("waterproof_material", "architectural"),
    "1805": ("waterproof_material", "architectural"),
    "1806": ("waterproof_material", "architectural"),
    "1807": ("waterproof_material", "architectural"),
    "1808": ("waterproof_material", "architectural"),
    "1901": ("construction_material", "architectural"),
    "1905": ("construction_material", "architectural"),
    "1907": ("construction_material", "architectural"),
    "1908": ("construction_material", "architectural"),
    "1909": ("construction_material", "architectural"),
    # ── ELECTRICAL ───────────────────────────────────────────────────────────
    "2001": ("electrical_material", "electrical"),
    "2002": ("electrical_material", "electrical"),
    "2003": ("electrical_material", "electrical"),
    "2006": ("electrical_material", "electrical"),
    "2007": ("electrical_material", "electrical"),
}

# ---------------------------------------------------------------------------
# 2-digit prefix fallback (used when 4-digit not found)
# ---------------------------------------------------------------------------
PREFIX_2_MAP: dict[str, tuple[str, str]] = {
    "01": ("concrete_material", "civil"),
    "02": ("brick_block_stone", "architectural"),
    "03": ("pile_material", "civil"),
    "04": ("steel_material", "civil"),
    "05": ("timber_material", "architectural"),
    "07": ("door_window_material", "architectural"),
    "08": ("glass_material", "architectural"),
    "09": ("plumbing_material", "sanitary"),
    "10": ("electrical_material", "electrical"),
    "12": ("hardware_material", "architectural"),
    "14": ("insulation_material", "architectural"),
    "18": ("waterproof_material", "architectural"),
    "19": ("construction_material", "architectural"),
    "20": ("electrical_material", "electrical"),
}

DEFAULT_KIND = "construction_material"
DEFAULT_DISCIPLINE = "architectural"

# ---------------------------------------------------------------------------
# Electrical content detection keywords (secondary classifier)
# ---------------------------------------------------------------------------
ELECTRICAL_KEYWORDS: list[str] = [
    "ไฟฟ้า",  # electrical (general)
    "สายไฟ",  # electric wire
    "หลอดไฟ",  # light bulb
    "เบรกเกอร์",  # breaker
    "เต้ารับ",  # socket outlet
    "สวิตช์",  # switch
    "คอนดิวิต",  # conduit
    "ท่อร้อยสาย",  # cable conduit pipe
]

# ---------------------------------------------------------------------------
# Thai unit → standard unit mapping (from v1, with additions)
# ---------------------------------------------------------------------------
UNIT_MAP: dict[str, str] = {
    "ลบ.ม.": "m³",
    "ตร.ม.": "m²",
    "ก้อน": "ea",
    "ท่อน": "ea",
    "ม.": "m",
    "ม": "m",
    "กก.": "kg",
    "ชิ้น": "ea",
    "ม้วน": "ม้วน",
    "มว้ น": "ม้วน",
    "ตนั": "ตัน",
    "ตัน": "ตัน",
    "เมตร": "m",
    "แผ่น": "ea",
    "ยาว": "m",
    "คู่": "ea",
    "เส้น": "ea",
    "ชุด": "set",
    "100 ก้อน/ถุง": "100 ก้อน/ถุง",
    "ถุง": "ea",
    "กล่อง": "ea",
    "ตลับ": "ea",
    "กระป๋อง": "ea",
    "แกลลอน": "ea",
    "ลูก": "ea",
    "ใบ": "ea",
    "อัน": "ea",
    "มัด": "ea",
    "หีบ": "ea",
    "ลัง": "ea",
    "โหล": "ea",
}

# Pattern to match 16-digit numeric codes
CODE_16_RE = re.compile(r"^\d{16}$")
# Pattern to match price strings (numeric, possibly with commas and decimal)
PRICE_RE = re.compile(r"^[\d,]+\.?\d*$")
# Pattern for page numbers like "1/321", "290/321"
PAGE_NO_RE = re.compile(r"^\d+/\d+$")
# Timestamp pattern like "5/3/26, 8:57 PM"
TIMESTAMP_RE = re.compile(r"^\d+/\d+/\d+,\s*\d+:\d+")


def _classify_kind(code: str, name_th: str = "") -> tuple[str, str]:
    """Return (kind, discipline) using 4-digit prefix, with fallbacks.

    Priority:
    1. 4-digit prefix in PREFIX_4_MAP
    2. 2-digit prefix in PREFIX_2_MAP
    3. Content-based electrical detection on name
    4. Default
    """
    # These series include abrasives, cements, asphalt and sealants. The code
    # alone does not establish a roof or paint specification.
    if code.startswith(("13", "15")):
        return DEFAULT_KIND, DEFAULT_DISCIPLINE
    prefix4 = code[:4]
    if prefix4 in PREFIX_4_MAP:
        return PREFIX_4_MAP[prefix4]

    # Content-based electrical detection (secondary classifier)
    if name_th:
        for kw in ELECTRICAL_KEYWORDS:
            if kw in name_th:
                logger.debug("electrical_detected_by_content", code=code, keyword=kw, name=name_th[:60])
                return ("electrical_material", "electrical")

    # 2-digit fallback
    prefix2 = code[:2]
    if prefix2 in PREFIX_2_MAP:
        return PREFIX_2_MAP[prefix2]

    logger.warning("unknown_prefix", code=code, prefix2=prefix2, prefix4=prefix4)
    return (DEFAULT_KIND, DEFAULT_DISCIPLINE)


def _map_unit(unit_th: str) -> str:
    """Map Thai unit string to standard unit."""
    cleaned = unit_th.strip()
    if cleaned in UNIT_MAP:
        return UNIT_MAP[cleaned]
    # A partial match (notably ม) can turn a packaged price into a length.
    logger.warning("unknown_unit", unit=cleaned)
    return cleaned


def _extract_brand(name_th: str) -> str | None:
    """Extract brand name from Thai item name."""
    brand_match = re.search(r"ตรา\s*([ก-ฮ\w][ก-ฮ\w\s.()]+?)(?:\s|$|,|รุ่น|ขนาด|สี|น้ำ)", name_th)
    if brand_match:
        brand = brand_match.group(1).strip()
        if brand and len(brand) >= 2 and brand not in ("ที่มี", "ที่ใช้", "และ"):
            return brand
    return None


def _clean_price(price_str: str) -> float | None:
    """Clean price string: remove commas, whitespace, convert to float."""
    cleaned = price_str.strip().replace(",", "").replace(" ", "")
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        if val < 0:
            logger.warning("negative_price", raw=price_str)
            return None
        return val
    except ValueError:
        logger.warning("invalid_price", raw=price_str, cleaned=cleaned)
        return None


def _clean_name(name_th: str) -> str:
    """Clean up Thai garbled characters and consolidate whitespace."""
    name = name_th.replace("ู", "ู").replace(" ู", "ู")
    name = name.replace(" ิ", "ิ").replace(" ี", "ี")
    name = re.sub(r"\s+", " ", name).strip()
    return name


# ============================================================================
# Table format parsing helpers (from v1)
# ============================================================================

def _is_table_header_row(line: str) -> bool:
    """Check if a pipe-delimited row is a markdown table header."""
    stripped = line.strip()
    if re.search(r"รหสั|รหัส|---|รายการ|ราคา|หน่วย", stripped):
        return True
    return False


def _is_table_data_row(line: str) -> bool:
    """Check if a pipe-delimited line is a data row (starts with | and has a numeric code)."""
    stripped = line.strip()
    if not stripped.startswith("|"):
        return False
    if _is_table_header_row(stripped):
        return False
    columns = [col.strip() for col in stripped.split("|")]
    if columns and columns[0] == "":
        columns = columns[1:]
    if not columns:
        return False
    return bool(re.match(r"^\d{10,20}$", columns[0].strip()))


def _merge_multiline_rows(lines: list[str]) -> list[str]:
    """Reconstruct table rows that are split across multiple physical lines."""
    merged: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n")
        stripped = line.strip()

        if not stripped.startswith("|"):
            i += 1
            continue

        if _is_table_header_row(stripped):
            merged.append(line)
            i += 1
            continue

        columns = [col.strip() for col in stripped.split("|")]
        if columns and columns[0] == "":
            columns = columns[1:]

        if columns and re.match(r"^\d{10,20}$", columns[0].strip()):
            full_line = line
            non_empty = [c for c in columns if c]
            is_complete = len(non_empty) >= 4

            if not is_complete:
                j = i + 1
                while j < len(lines):
                    next_line = lines[j].rstrip("\n")
                    next_stripped = next_line.strip()

                    if not next_stripped or next_stripped.startswith("#") or next_stripped.startswith("```"):
                        break
                    if next_stripped.startswith("|") and _is_table_data_row(next_line):
                        break

                    full_line = full_line.rstrip("\n").rstrip() + " " + next_stripped.lstrip("|").strip()
                    j += 1

                    test_cols = [c.strip() for c in full_line.split("|")]
                    test_non_empty = [c for c in test_cols if c]
                    if len(test_non_empty) >= 4:
                        break

                i = j
            else:
                i += 1

            merged.append(full_line)
        else:
            if merged:
                prev = merged[-1]
                prev_cols = [c.strip() for c in prev.split("|")]
                prev_non_empty = [c for c in prev_cols if c]
                if len(prev_non_empty) < 4:
                    merged[-1] = prev.rstrip() + " " + stripped.lstrip("|").strip()
                    i += 1
                    continue

            merged.append(line)
            i += 1

    return merged


def _parse_table_items(lines: list[str]) -> dict[str, dict[str, Any]]:
    """Parse pipe-delimited table rows into items dict keyed by code."""
    items: dict[str, dict[str, Any]] = {}
    merged = _merge_multiline_rows(lines)

    for line in merged:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if _is_table_header_row(stripped):
            continue

        columns = [col.strip() for col in stripped.split("|")]
        if columns and columns[0] == "":
            columns = columns[1:]
        if columns and columns[-1] == "":
            columns = columns[:-1]

        if len(columns) < 4:
            continue

        code = columns[0].strip()
        if not re.match(r"^\d{10,20}$", code):
            continue

        if code in items:
            continue  # dedup within table — keep first occurrence

        name_th = _clean_name(columns[1].strip())
        price_str = columns[2].strip()
        unit_th = columns[3].strip() if len(columns) > 3 else ""

        unit_price = _clean_price(price_str)
        if unit_price is None:
            continue

        unit = _map_unit(unit_th)
        kind, discipline = _classify_kind(code, name_th)
        manufacturer = _extract_brand(name_th)

        items[code] = {
            "code": code,
            "name_th": name_th,
            "unit_price": unit_price,
            "unit_th": unit_th,
            "unit": unit,
            "kind": kind,
            "discipline": discipline,
            "manufacturer": manufacturer,
            "source": "table",
            "source_meta": {
                "source": "government_official",
                "confidence": "medium",
                "status": "unverified",
                "source_name": "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์",
            },
        }

    return items


# ============================================================================
# Raw text format parsing
# ============================================================================

def _is_raw_text_boundary(line: str) -> bool:
    """Check if a line marks a raw text block boundary (``` or section markers)."""
    stripped = line.strip()
    if stripped.startswith("```"):
        return True
    if stripped.startswith("##"):
        return True
    if stripped.startswith("---"):
        return True
    return False


def _is_skip_line(line: str) -> bool:
    """Check if a line should be skipped (page numbers, timestamps, blank)."""
    stripped = line.strip()
    if not stripped:
        return True
    if PAGE_NO_RE.match(stripped):
        return True
    if TIMESTAMP_RE.match(stripped):
        return True
    if stripped == "about:blank":
        return True
    if stripped in ("รหัส", "รายการ", "ราคา", "หน่วย"):
        return True
    # Section intro lines
    if stripped.startswith("ส่วนกลาง") or stripped.startswith("ส่วนท้องถิ่น"):
        return True
    return False


def _is_valid_code_line(line: str) -> bool:
    """Check if line is a standalone 16-digit code."""
    return bool(CODE_16_RE.match(line.strip()))


def _is_valid_price_line(line: str) -> bool:
    """Check if line looks like a price (numeric with optional comma/decimal)."""
    return bool(PRICE_RE.match(line.strip()))


def _parse_raw_text_section(lines: list[str], start_idx: int) -> tuple[dict[str, dict[str, Any]], int]:
    """Parse a raw text section starting at start_idx, return (items dict, next index).

    Expects the section is inside ``` fences (already verified by caller).
    The raw text format is:
        รหัส
        รายการ
        ราคา
        หน่วย
        <16-digit-code-1>
        <item-name-1>
        <price-1>
        <unit-1>
        <16-digit-code-2>
        ...
    """
    items: dict[str, dict[str, Any]] = {}
    i = start_idx
    lines_len = len(lines)

    # Skip to first valid 16-digit code within the section
    while i < lines_len:
        stripped = lines[i].strip()
        if _is_raw_text_boundary(lines[i]):
            break
        if _is_valid_code_line(stripped):
            break
        i += 1

    if i >= lines_len:
        return items, i

    # Now parse (code → name → price → unit) sequences
    while i < lines_len:
        stripped = lines[i].strip()

        # Check for section boundary
        if _is_raw_text_boundary(lines[i]):
            break

        # Skip non-code lines
        if not _is_valid_code_line(stripped):
            i += 1
            continue

        code = stripped
        code_line = i + 1

        # Already seen? skip and advance past the 4 lines
        if code in items:
            i += 4
            continue

        # Next line: item name
        i += 1
        if i >= lines_len:
            break
        name_th = lines[i].strip()

        # A model suffix can be numeric. Accept a price only before a unit,
        # and never consume the next product as part of a wrapped name.
        i += 1
        price_str = ""
        for _ in range(3):
            if i + 1 >= lines_len or _is_raw_text_boundary(lines[i]) or _is_valid_code_line(lines[i].strip()):
                break
            candidate, following = lines[i].strip(), lines[i + 1].strip()
            if (_is_valid_price_line(candidate) and following
                    and not _is_valid_price_line(following) and not _is_raw_text_boundary(lines[i + 1])):
                price_str, unit_th = candidate, following
                i += 2
                break
            if not candidate:
                break
            name_th += " " + candidate
            i += 1
        if not price_str:
            continue

        if unit_th == "100 ก้อน/" and i < lines_len and lines[i].strip() == "ถุง":
            unit_th = "100 ก้อน/ถุง"
            i += 1

        # Clean name
        name_th = _clean_name(name_th)

        # Parse price
        unit_price = _clean_price(price_str)
        if unit_price is None:
            continue

        unit = _map_unit(unit_th)
        kind, discipline = _classify_kind(code, name_th)
        manufacturer = _extract_brand(name_th)

        items[code] = {
            "code": code,
            "name_th": name_th,
            "unit_price": unit_price,
            "unit_th": unit_th,
            "unit": unit,
            "kind": kind,
            "discipline": discipline,
            "manufacturer": manufacturer,
            "source": "raw_text",
            "source_meta": {
                "source": "government_official",
                "confidence": "medium",
                "status": "unverified",
                "source_name": "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์",
            },
        }
        if kind in BOQ_MATERIAL_TEXT_KINDS:
            items[code]["unit"] = BOQ_MATERIAL_UNITS.get(unit_th, unit_th)
        items[code]["source_meta"]["raw_code_line"] = code_line

    return items, i


def _parse_raw_text_sections(lines: list[str]) -> dict[str, dict[str, Any]]:
    """Locate all raw text code-fence sections and parse them."""
    all_items: dict[str, dict[str, Any]] = {}

    i = 0
    while i < len(lines):
        stripped = lines[i].strip()

        # Look for opening ```
        if stripped == "```":
            # Check if the following lines contain the raw text pattern
            # (รหัส header followed by 16-digit codes)
            peek = i + 1
            header_found = False
            while peek < len(lines) and peek < i + 8:
                peek_stripped = lines[peek].strip()
                if peek_stripped == "```":
                    break  # empty code fence, skip
                if peek_stripped == "รหัส":
                    header_found = True
                    # Skip lines until past header
                    peek += 1
                    break
                peek += 1

            if header_found:
                # Skip remaining header lines (รายการ, ราคา, หน่วย)
                while peek < len(lines):
                    ps = lines[peek].strip()
                    if ps in ("รายการ", "ราคา", "หน่วย"):
                        peek += 1
                        continue
                    break

                section_items, end_idx = _parse_raw_text_section(lines, peek)

                # Merge: prefer table items over raw text items for same code
                for code, item in section_items.items():
                    if code not in all_items:
                        all_items[code] = item
                    else:
                        # Merge raw text info if code already exists from table
                        # (table has priority for name/price, but raw text may have
                        #  cleaner text — we keep table version)
                        pass

                # Find the closing ``` to continue after
                i = end_idx
                while i < len(lines):
                    if lines[i].strip() == "```":
                        i += 1
                        break
                    i += 1
                continue

        i += 1

    return all_items


# ============================================================================
# Main parse function
# ============================================================================

def _reconcile_boq_material_text(table_item: dict[str, Any], raw_item: dict[str, Any]) -> dict[str, Any]:
    """Prefer the raw label only when it describes the same priced unit."""
    table_unit = table_item["unit_th"]
    raw_unit = raw_item["unit_th"]
    review_kind = table_item["code"].startswith(("13", "15"))
    material = table_item["kind"] in BOQ_MATERIAL_TEXT_KINDS
    if (table_item["code"] != raw_item["code"] or table_item["unit_price"] != raw_item["unit_price"]
            or raw_item["kind"] != table_item["kind"] or not raw_item["name_th"]
            or TABLE_UNIT_TEXT.get(table_unit, table_unit) != raw_unit):
        logger.warning("boq_material_text_conflict", code=table_item["code"])
        return table_item

    source_text: dict[str, Any] = {
        "document": "src/docs/price_material_central.md",
        "code_line": raw_item["source_meta"]["raw_code_line"],
        "table_name_th": table_item["name_th"],
        "table_unit_th": table_unit,
        "raw_unit_th": raw_unit,
        "unit_state": "mapped" if raw_unit in BOQ_MATERIAL_UNITS or raw_unit in {"ตัน", "ม้วน"} else "unresolved",
    }
    if raw_unit == "100 ก้อน/ถุง":
        source_text["units_per_package"] = 100
        source_text["unit_state"] = "package"
    if review_kind:
        source_text["classification_review_required"] = True
    # Keep commercial units distinct outside the established BOQ mappings.
    unit = table_item["unit"]
    if material:
        unit = BOQ_MATERIAL_UNITS.get(raw_unit, raw_unit)
    elif table_unit in {"ตนั", "มว้ น"} or review_kind:
        unit = raw_item["unit"]
    elif table_unit in TABLE_UNIT_TEXT:
        unit = raw_unit
    return {
        **table_item,
        "name_th": raw_item["name_th"],
        "manufacturer": (raw_item["manufacturer"] if material or review_kind or table_unit in {"ตนั", "มว้ น"}
                         else table_item["manufacturer"]),
        "unit_th": raw_unit,
        "unit": unit,
        "source": "raw_text",
        "source_meta": {**raw_item["source_meta"], "source_text": source_text},
    }


def parse_price_document() -> list[dict[str, Any]]:
    """Parse the markdown price document and return a list of item dicts."""
    logger.info("parsing_start", path=str(DOC_PATH))

    with open(DOC_PATH, encoding="utf-8") as f:
        raw_lines = f.readlines()

    # Phase 1: Parse pipe-delimited tables
    logger.info("parsing_tables")
    table_items = _parse_table_items(raw_lines)
    logger.info("table_parse_complete", count=len(table_items))

    # Phase 2: Parse raw text sections
    logger.info("parsing_raw_text")
    raw_text_items = _parse_raw_text_sections(raw_lines)
    logger.info("raw_text_parse_complete", count=len(raw_text_items))

    # Phase 3: Merge; reconcile material text against the raw source where both agree.
    merged: dict[str, dict[str, Any]] = {}
    table_only = 0
    raw_text_only = 0
    both = 0

    for code, item in table_items.items():
        merged[code] = item
        table_only += 1

    for code, item in raw_text_items.items():
        if code in merged:
            both += 1
            table_only -= 1
            merged[code] = _reconcile_boq_material_text(merged[code], item)
        else:
            merged[code] = _reconcile_boq_material_text(item, item)
            raw_text_only += 1

    logger.info(
        "merge_complete",
        table_only=table_only,
        raw_text_only=raw_text_only,
        both_overlap=both,
        total=len(merged),
    )

    # Phase 4: Build final list
    items: list[dict[str, Any]] = list(merged.values())
    items.sort(key=lambda x: x["code"])

    # Statistics
    disc_counts: Counter = Counter()
    kind_counts: Counter = Counter()
    for item in items:
        disc_counts[item["discipline"]] += 1
        kind_counts[item["kind"]] += 1

    logger.info(
        "parsing_complete",
        total_items=len(items),
        disciplines=dict(disc_counts),
        kinds=dict(kind_counts),
    )

    # Print summary
    print(f"\n{'='*60}")
    print("  Price Catalog Parser v2 — Summary")
    print(f"{'='*60}")
    print(f"  Total items:       {len(items)}")
    print(f"  From tables:       {table_only}")
    print(f"  From raw text:     {raw_text_only}")
    print(f"  In both (overlap): {both}")
    print("\n  By discipline:")
    for disc, cnt in sorted(disc_counts.items()):
        print(f"    {disc}: {cnt}")
    print("\n  By kind:")
    for kind, cnt in sorted(kind_counts.items()):
        print(f"    {kind}: {cnt}")
    print(f"{'='*60}")

    return items


def write_seed_json(items: list[dict[str, Any]]) -> None:
    """Write parsed items to price_catalog_seed_v2.json."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = {
        "source": "กระทรวงพาณิชย์ - ราคาวัสดุก่อสร้าง",
        "parser_version": "v2",
        "parsed_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(items),
        "items": items,
    }
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    logger.info("seed_json_written", path=str(OUTPUT_PATH), item_count=len(items))


def main() -> None:
    """Entry point: parse and write."""
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )
    items = parse_price_document()
    write_seed_json(items)
    print(f"\n[OK] Parsed {len(items)} items -> {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
