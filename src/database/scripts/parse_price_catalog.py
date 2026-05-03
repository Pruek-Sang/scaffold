"""
Price Catalog Parser — reads price_material_central.md → price_catalog_seed.json
==============================================================================
Parses the Ministry of Commerce construction material price document
(markdown with embedded tables) and produces a structured JSON seed file.

Usage:
    python src/database/scripts/parse_price_catalog.py
    # Produces src/database/seeds/price_catalog_seed.json
"""

import json
import os
import re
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
OUTPUT_PATH = OUTPUT_DIR / "price_catalog_seed.json"

# ---------------------------------------------------------------------------
# Code prefix → kind / discipline mapping
# ---------------------------------------------------------------------------
CODE_PREFIX_MAP: dict[str, tuple[str, str]] = {
    "01": ("concrete_material", "civil"),
    "02": ("brick_block_stone", "architectural"),
    "03": ("pile_material", "civil"),
    "04": ("steel_material", "civil"),
    "05": ("timber_material", "architectural"),
    "06": ("roof_material", "architectural"),
    "07": ("door_window_material", "architectural"),
    "08": ("finishing_material", "architectural"),
    "09": ("plumbing_material", "sanitary"),
    "10": ("electrical_material", "electrical"),
    "11": ("paint_material", "architectural"),
    "12": ("hardware_material", "architectural"),
    "13": ("glass_material", "architectural"),
    "14": ("insulation_material", "architectural"),
}

DEFAULT_KIND = "construction_material"
DEFAULT_DISCIPLINE = "architectural"

# ---------------------------------------------------------------------------
# Thai unit → standard unit mapping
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
    "ม้วน": "ea",
    "แผ่น": "ea",
    "ยาว": "m",
    "คู่": "ea",
    "เส้น": "ea",
    "ชุด": "set",
    "100 ก้อน/ถุง": "ea",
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


def _classify_kind(code: str) -> tuple[str, str]:
    """Return (kind, discipline) based on the first 2 characters of the code."""
    prefix = code[:2]
    if prefix in CODE_PREFIX_MAP:
        return CODE_PREFIX_MAP[prefix]
    return (DEFAULT_KIND, DEFAULT_DISCIPLINE)


def _map_unit(unit_th: str) -> str:
    """Map Thai unit string to standard unit."""
    cleaned = unit_th.strip()
    # Exact match first
    if cleaned in UNIT_MAP:
        return UNIT_MAP[cleaned]
    # Try prefix matching for composite units
    for th_pattern, std_unit in UNIT_MAP.items():
        if cleaned.startswith(th_pattern):
            return std_unit
    logger.warning("unknown_unit", unit=cleaned)
    return cleaned


def _extract_brand(name_th: str) -> str | None:
    """Extract brand name from Thai item name, e.g. 'ตราXXXXX' or 'ตรา XXXXX' or 'รุ่นXXXX'."""
    # Pattern: ตรา followed by brand name
    brand_match = re.search(r"ตรา\s*([ก-ฮ\w][ก-ฮ\w\s.()]+?)(?:\s|$|,|รุ่น|ขนาด|สี|น้ำ)", name_th)
    if brand_match:
        brand = brand_match.group(1).strip()
        # Filter out generic words that follow ตรา but aren't brands
        if brand and len(brand) >= 2 and brand not in ("ที่มี", "ที่ใช้", "และ"):
            return brand
    # Pattern: รุ่น followed by model (sometimes contains brand context)
    return None


def _clean_price(price_str: str) -> float | None:
    """Clean price string: remove commas, whitespace, convert to float.
    Returns None for invalid prices (instead of silently returning 0.0).
    """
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


def _is_table_header_row(line: str) -> bool:
    """Check if a pipe-delimited row is a markdown table header."""
    stripped = line.strip()
    # Header rows contain Thai header keywords or are separator rows (| --- |)
    if re.search(r"รหสั|รหัส|---|รายการ|ราคา|หน่วย", stripped):
        return True
    return False


def _is_data_row(line: str) -> bool:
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
    """Reconstruct table rows that are split across multiple physical lines.

    In the PDF extract, long item names get line-broken, producing continuation
    lines that look like:
        | 0101010107200000 | คอนกรีตผสมเสร็จ...ตราซแี พค
        ู ู ู | 2,543.4 | ลบ.ม. |

    This function merges the continuation line back into the parent row.
    """
    merged: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n")
        stripped = line.strip()

        # Skip non-pipe lines (they can't start a table row)
        if not stripped.startswith("|"):
            i += 1
            continue

        # If it's a header/separator row, keep as-is
        if _is_table_header_row(stripped):
            merged.append(line)
            i += 1
            continue

        # Check if this is a data row (starts with a code)
        columns = [col.strip() for col in stripped.split("|")]
        if columns and columns[0] == "":
            columns = columns[1:]

        if columns and re.match(r"^\d{10,20}$", columns[0].strip()):
            # This is a data row — check if it's complete (has 4+ columns and ends with |)
            # A complete row has: | code | name | price | unit |
            # An incomplete row has: | code | name... (split across lines)

            # Count how many non-empty trailing columns we have after the name
            full_line = line

            # Heuristic: if the line has < 4 non-empty columns or the last non-empty
            # column doesn't look like a Thai unit, it's probably incomplete
            non_empty = [c for c in columns if c]
            is_complete = len(non_empty) >= 4

            if not is_complete:
                # Merge subsequent continuation lines
                j = i + 1
                while j < len(lines):
                    next_line = lines[j].rstrip("\n")
                    next_stripped = next_line.strip()

                    # Stop merging if we hit a new table row, page header, or raw text block
                    if not next_stripped or next_stripped.startswith("#") or next_stripped.startswith("```"):
                        break
                    # Stop if next line starts a new data row
                    if next_stripped.startswith("|") and _is_data_row(next_line):
                        break

                    # Merge this continuation line
                    full_line = full_line.rstrip("\n").rstrip() + " " + next_stripped.lstrip("|").strip()
                    j += 1

                    # Check if we now have enough columns
                    test_cols = [c.strip() for c in full_line.split("|")]
                    test_non_empty = [c for c in test_cols if c]
                    if len(test_non_empty) >= 4:
                        break

                i = j  # Skip the lines we merged
            else:
                i += 1

            merged.append(full_line)
        else:
            # Not a data row — could be a continuation of a previous row
            # Check if the previous merged row is incomplete
            if merged:
                prev = merged[-1]
                prev_cols = [c.strip() for c in prev.split("|")]
                prev_non_empty = [c for c in prev_cols if c]
                if len(prev_non_empty) < 4:
                    # Merge this line into the previous row
                    merged[-1] = prev.rstrip() + " " + stripped.lstrip("|").strip()
                    i += 1
                    continue

            merged.append(line)
            i += 1

    return merged


def parse_price_document() -> list[dict[str, Any]]:
    """Parse the markdown price document and return a list of item dicts."""
    logger.info("parsing_start", path=str(DOC_PATH))
    items: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    duplicate_count = 0
    invalid_price_count = 0

    with open(DOC_PATH, encoding="utf-8") as f:
        raw_lines = f.readlines()

    # Step 1: Merge multiline rows
    merged_lines = _merge_multiline_rows(raw_lines)
    logger.info("lines_merged", raw_lines=len(raw_lines), merged_lines=len(merged_lines))

    # Step 2: Parse merged lines
    for line in merged_lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        if _is_table_header_row(stripped):
            continue

        # Split pipe-delimited row
        columns = [col.strip() for col in stripped.split("|")]
        # Remove the empty first/last columns if the line starts/ends with |
        if columns and columns[0] == "":
            columns = columns[1:]
        if columns and columns[-1] == "":
            columns = columns[:-1]

        # Expect at least 4 columns: code, name, price, unit
        if len(columns) < 4:
            continue

        code = columns[0].strip()
        # Validate code: should be a numeric string of reasonable length
        if not re.match(r"^\d{10,20}$", code):
            continue

        # Skip duplicates
        if code in seen_codes:
            duplicate_count += 1
            continue
        seen_codes.add(code)

        name_th = columns[1].strip()
        # Clean up Thai garbled characters from PDF extraction:
        name_th = name_th.replace("ู", "ู").replace(" ู", "ู")
        name_th = name_th.replace(" ิ", "ิ").replace(" ี", "ี")
        # Consolidate multiple spaces
        name_th = re.sub(r"\s+", " ", name_th).strip()

        price_str = columns[2].strip()
        unit_th = columns[3].strip() if len(columns) > 3 else ""

        unit_price = _clean_price(price_str)
        if unit_price is None:
            invalid_price_count += 1
            continue

        unit = _map_unit(unit_th)
        kind, discipline = _classify_kind(code)
        manufacturer = _extract_brand(name_th)

        item: dict[str, Any] = {
            "code": code,
            "name_th": name_th,
            "unit_price": unit_price,
            "unit_th": unit_th,
            "unit": unit,
            "kind": kind,
            "discipline": discipline,
            "manufacturer": manufacturer,
            "source_meta": {
                "source": "government_official",
                "confidence": "medium",
                "status": "unverified",
                "source_name": "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์",
            },
        }
        items.append(item)

    logger.info(
        "parsing_complete",
        total_items=len(items),
        duplicates_skipped=duplicate_count,
        invalid_prices_skipped=invalid_price_count,
    )
    return items


def write_seed_json(items: list[dict[str, Any]]) -> None:
    """Write parsed items to price_catalog_seed.json."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = {
        "source": "กระทรวงพาณิชย์ - ราคาวัสดุก่อสร้าง",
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
    print(f"\n✅ Parsed {len(items)} items → {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
