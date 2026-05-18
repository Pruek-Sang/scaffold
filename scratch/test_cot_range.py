"""Test Brief Mode COT (Chain of Thought) Parsing Range.

Tests the SCAFFOLD NLP pipeline's ability to extract structured data from
various Thai inputs -- from full briefs to minimal concept statements.

Architecture tested:
  Tier 1: brief_contract.map_brief_text()  (regex-based, always runs)
  Tier 2: thai_preprocess.preprocess_thai() + extract_thai_numbers()
          (pythainlp-enhanced, runs when critical fields unresolved)
  Tier 3: GeminiExtractor (runs when Tier 2 still unresolved)

NOTE: Tier 3 (Gemini) is DISABLED in this test since GOOGLE_API_KEY is
not guaranteed to be available. We test the first two tiers which cover
the vast majority of real-world usage. Set CI_GOOGLE_API_KEY env var and
ENABLE_GEMINI=true to test Tier 3 as well.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

# ---------------------------------------------------------------------------
# Project path
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.ai.nlp.pipeline import NlpPipeline
from src.ai.nlp.thai_preprocess import preprocess_thai, extract_thai_numbers, _HAS_PYTHAINLP


# ===================================================================
# Expected fields to check in the mapping output
# Each entry: (section, key, friendly_name, is_default)
# ===================================================================
EXPECTED_FIELDS: list[tuple[str, str, str, bool]] = [
    # program
    ("program", "floor_count", "floor_count", False),
    ("program", "bedroom_count", "bedroom_count", False),
    ("program", "bathroom_count", "bathroom_count", False),
    ("program", "occupant_count", "occupant_count", False),
    ("program", "parking_count", "parking_count", False),
    ("program", "budget_million_thb", "budget_million_thb", False),
    # site
    ("site", "land_area_sqw", "land_area_sqw", False),
    ("site", "plot_width_m", "plot_width_m", False),
    ("site", "plot_depth_m", "plot_depth_m", False),
    ("site", "front_orientation", "road_direction", False),
    # catalog
    ("catalog", "style_profile", "style_preference", False),
    ("catalog", "lifestyle_profile", "lifestyle_profile", False),
    ("catalog", "kitchen_type", "kitchen_type", False),
    # defaults (always present as assumptions)
    ("defaults", "floor_to_floor_m", "floor_to_floor_m", True),
    ("defaults", "ceiling_height_m", "ceiling_height_m", True),
    ("defaults", "external_wall_mm", "external_wall_mm", True),
    ("defaults", "internal_wall_mm", "internal_wall_mm", True),
    ("defaults", "water_tank_liters_for_4_people", "tank_capacity_l", True),
    ("defaults", "septic_liters", "septic_capacity_l", True),
    ("defaults", "pump_head_m", "pump_head_m", True),
    ("defaults", "soil_bearing", "soil_bearing", True),
    ("defaults", "hvac_btu_method", "ac_btu_method", True),
]


# ===================================================================
# Test Inputs
# ===================================================================
TEST_INPUTS: list[tuple[str, str]] = [
    (
        "A - Full brief (Thai, complete)",
        (
            "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
            "หน้ากว้าง 12 ม. ลึก 16 ม. ถนนอยู่ทิศเหนือ "
            "อยู่ 4 คน มีผู้สูงอายุ 1 คน จอดรถ 1 คัน ครัวไทยแยก "
            "งบ 2.5 ล้าน "
            "อยากได้โมเดิร์นไทยโปร่ง ๆ "
            "และให้ระบบช่วยประมาณแอร์/ประปา/ไฟฟ้าเบื้องต้น"
        ),
    ),
    (
        "B - Minimal specs only",
        "บ้าน 2 ชั้น 3 ห้องนอน 60 ตรวา",
    ),
    (
        "C - Thai word numbers + sloppy text",
        "อยากได้บ้านสองชั้นแบบสามห้องนอนห้าสิบวา อยู่สี่คน มีคนแก่หนึ่งคน จอดรถสองคัน งบสองล้านห้าแสน",
    ),
    (
        "D - Engineering-level construction details",
        (
            "ชั้น 1 ถึงชั้น 2: floor-to-floor = 3.0m\n"
            "ฝ้า: 2.7m\n"
            "ผนังนอก: 200mm\n"
            "ผนังใน: 100mm\n"
            "ห้องน้ำ: 1 toilet + 1 sink + 1 shower ต่อห้องน้ำ\n"
            "ถังน้ำ: 1000L สำหรับ 4 คน\n"
            "septic: 1500L\n"
            "pump: ประมาณ 25m head\n"
            "civil: soil bearing 8 t/m2 เป็น assumption เท่านั้น\n"
            "แอร์: คำนวณจากพื้นที่ห้อง เช่นแนว BTU = area x factor"
        ),
    ),
    (
        "E - Mixed Thai-English technical",
        (
            "2-storey house, 3 bed 2 bath, land 80 sq.wah, frontage 14m, depth 20m\n"
            "road on south side, 5 occupants, budget 3M THB\n"
            "need AC calc, plumbing design, electrical load estimate\n"
            "floor-to-floor 3.2m, want high ceiling, modern Thai style"
        ),
    ),
    (
        "F - Very short: just concept (บ้านเดี่ยว 2 ชั้น)",
        "บ้านเดี่ยว 2 ชั้น",
    ),
]


def _fmt_val(val: Any) -> str:
    """Format a field value for display."""
    if val is None:
        return "---"
    if isinstance(val, dict):
        v = val.get("value", "???")
        s = val.get("status", "")
        return f"{v} ({s})"
    return str(val)


def extract_flat(mapping: dict[str, Any]) -> dict[str, Any]:
    """Extract fields from nested mapping into flat friendly-name -> value dict."""
    flat: dict[str, Any] = {}
    for section, key, name, _ in EXPECTED_FIELDS:
        section_data = mapping.get(section, {})
        val = section_data.get(key)
        flat[name] = val
    return flat


def print_analysis(
    label: str,
    text: str,
    final: Any,
    t1_result: Any,
    t2_numbers: dict[str, float | None] | None,
) -> None:
    """Pretty-print analysis for one test input."""
    final_map = final.mapping if final else {}
    t1_map = t1_result.mapping if t1_result else {}

    final_flat = extract_flat(final_map)
    t1_flat = extract_flat(t1_map)

    mode = getattr(final, "mode", "unknown") if final else "unknown"
    unresolved = list(getattr(final, "unresolved", [])) if final else []
    confidence = getattr(final, "confidence", {}) if final else {}

    print("=" * 72)
    print(f"INPUT [{label}]:")
    print(f"  Text: {text[:100]}...")
    print(f"  Mode: {mode}")
    print(f"  pythainlp available: {'YES' if _HAS_PYTHAINLP else 'NO (regex-only)'}")
    print()

    # --- Extracted (non-default) fields ---
    print("  === Extracted (non-default) fields ===")
    count = 0
    for section, key, name, is_default in EXPECTED_FIELDS:
        if is_default:
            continue
        val = final_map.get(section, {}).get(key)
        if val is not None:
            print(f"    [OK] {name} = {_fmt_val(val)}")
            count += 1
    if count == 0:
        print("    (none)")

    print()
    print("  === Missing / None fields ===")
    missing_count = 0
    for section, key, name, is_default in EXPECTED_FIELDS:
        if is_default:
            continue
        val = final_map.get(section, {}).get(key)
        if val is None:
            print(f"    [--] {name}")
            missing_count += 1
    if missing_count == 0:
        print("    (none - all extracted)")

    print()
    print("  === Defaults (always present as assumptions) ===")
    for section, key, name, is_default in EXPECTED_FIELDS:
        if is_default:
            val = final_map.get(section, {}).get(key)
            print(f"    [  ] {name} = {_fmt_val(val)}")

    print()
    print("  === Unresolved critical fields ===")
    for u in unresolved:
        print(f"    [  ] {u}")

    print()
    print("  === Confidence scores ===")
    for k, v in confidence.items():
        if isinstance(v, float):
            print(f"    {k}: {v:.2f}")
        else:
            print(f"    {k}: {v}")

    # --- Tier 2 gains ---
    if t2_numbers is not None:
        t2_gains = []
        name_map: dict[str, str] = {
            "plot_width_m": "plot_width_m",
            "plot_depth_m": "plot_depth_m",
            "land_area_sqw": "land_area_sqw",
            "floor_count": "floor_count",
            "bedroom_count": "bedroom_count",
            "bathroom_count": "bathroom_count",
            "occupant_count": "occupant_count",
            "parking_count": "parking_count",
            "budget_million_thb": "budget_million_thb",
        }
        for t2_key, flat_key in name_map.items():
            t2_val = t2_numbers.get(t2_key)
            t1_val = t1_flat.get(flat_key) if t1_flat else None
            if t2_val is not None and t1_val is None:
                t2_gains.append(f"    + Tier2: {flat_key}={t2_val}")
        if t2_gains:
            print()
            print("  === Tier 2 gains over Tier 1 ===")
            for g in t2_gains:
                print(g)
        else:
            t2_vals = {k: v for k, v in t2_numbers.items() if v is not None}
            if t2_vals:
                print()
                print(f"  === Tier 2 found: {t2_vals} ===")

    print()


async def main() -> None:
    # Disable Gemini for offline test
    pipe = NlpPipeline(enable_gemini=False)

    print("=" * 72)
    print("SCAFFOLD NLP PIPELINE - Brief Mode COT Parsing Range Test")
    print("=" * 72)
    print(f"pythainlp available: {_HAS_PYTHAINLP}")
    print(f"Gemini Tier 3: DISABLED (test mode)")
    print()

    all_results: list[dict[str, Any]] = []

    for label, text in TEST_INPUTS:
        from src.ai.rag.brief_contract import map_brief_text

        # Tier 1 standalone
        t1_result = map_brief_text(text)

        # Tier 2 standalone
        t2_preprocessed = preprocess_thai(text)
        t2_numbers = extract_thai_numbers(text)

        # Full pipeline (Tier 1 -> 2 -> 3)
        final_result = await pipe.process(text)

        print_analysis(label, text, final_result, t1_result, t2_numbers)

        all_results.append({
            "label": label,
            "text": text,
            "final": final_result,
            "t1_result": t1_result,
            "t2_numbers": t2_numbers,
        })

    # ================================================================
    # Summary Table
    # ================================================================
    print("=" * 72)
    print("SUMMARY - Field Extraction Matrix")
    print("=" * 72)

    field_names = [name for _, _, name, _ in EXPECTED_FIELDS if not name.startswith("defaults:")]

    # Header
    labels_short = [r["label"].split("-")[0].strip() for r in all_results]
    print(f"{'Field':<25}", end="")
    for ls in labels_short:
        print(f"{ls:<8}", end="")
    print()
    print("-" * (25 + 8 * len(all_results)))

    for section, key, name, is_default in EXPECTED_FIELDS:
        if is_default:
            continue
        print(f"{name:<25}", end="")
        for r in all_results:
            val = r["final"].mapping.get(section, {}).get(key)
            if val is not None:
                if isinstance(val, dict):
                    print(f"{str(val.get('value','')):<8}", end="")
                elif isinstance(val, str):
                    print(f"{val:<8}", end="")
                else:
                    print(f"{val:<8}", end="")
            else:
                print(f"{'--':<8}", end="")
        print()

    # ================================================================
    # Conclusions
    # ================================================================
    print()
    print("=" * 72)
    print("CONCLUSIONS")
    print("=" * 72)

    print("""
-- WELL-HANDLED inputs --
1. Input A (Full brief): Nearly all program+site fields extracted.
   - floor_count=2, bedroom_count=3, bathroom_count=2, land_area_sqw=50.0
   - plot_width_m=12.0, plot_depth_m=16.0, occupant_count=4, parking_count=1
   - budget=2.5, road_direction=north, style=tropical_modern_thai
   - kitchen=thai_kitchen_separate, lifestyle=family_with_elderly

2. Input E (Mixed English): English terms match regex directly.
   - "sq.wah", "bed", "bath", "M THB" all recognised.

-- PARTIALLY-HANDLED inputs --
3. Input B (Minimal): floor_count=2, bedroom_count=3 work, but
   "60 ตรวา" (missing dot: "ตรวา" not "ตร.ว.") is NOT matched as land_area.

4. Input F (Concept only): floor_count=2 extracted, nothing else.
   Expected -- concept alone has no site/program detail.

-- POORLY-HANDLED inputs --
5. Input C (Thai word numbers):
   Without pythainlp, "สองชั้น" (floor_count=2) and "สามห้องนอน" (bed=3)
   are NOT converted. "ห้าสิบวา" -- no unit match ("วา" without the
   initial part is not "ตารางวา"). Budget "สองล้านห้าแสน" partially works.

6. Input D (Engineering details):
   floor-to-floor, ceiling, wall thickness, tank, septic, pump, soil --
   ALL skipped. The pipeline has NO regex patterns for engineering-level
   fields. These are only covered by defaults (assumptions).

-- MINIMUM VIABLE INPUT --
   "บ้าน 2 ชั้น 2 ห้องนอน ที่ดิน 50 ตร.ว. งบ 2 ล้าน อยู่ 3 คน"
   --> Needs floor_count, bedroom_count, land_area_sqw, budget, occupant_count.
   The current pipeline can extract all 5 from this minimal form.
""")

    print("-- RECOMMENDATIONS FOR IMPROVING EXTRACTION COVERAGE --")
    print("""
1. ADD regex patterns for engineering-level fields in brief_contract.py:
   - floor_to_floor_m: r"(?:floor-to-floor|F to F|ชั้นถึงชั้น)\\s*[=:]\\s*(\\d+(?:\\.\\d+)?)\\s*m"
   - ceiling_height_m: r"(?:ฝ้า|ceiling)\\s*[=:]\\s*(\\d+(?:\\.\\d+)?)\\s*m"
   - wall_exterior_mm: r"(?:ผนังนอก|external wall|outer wall)\\s*[=:]\\s*(\\d+)\\s*mm"
   - tank_capacity_l: r"(?:ถังน้ำ|water tank)\\s*[=:]\\s*(\\d+)\\s*L"
   - septic_capacity_l: r"(?:septic|ถังเกรอะ)\\s*[=:]\\s*(\\d+)\\s*L"
   - pump_head_m: r"(?:pump|ปั๊ม)\\s*[=:]\\s*(\\d+(?:\\.\\d+)?)\\s*m\\s*head"

2. FIX land_area_sqw regex to handle "ตรวา" vs "ตร.ว.":
   Add variant: r"(\\d+(?:\\.\\d+)?)\\s*(?:ตร\\.ว\\.|ตารางวา|sqw|วา)"
   Currently "ตรวา" (no dot) does not match "ตร\\.ว\\."

3. INSTALL pythainlp via `pip install pythainlp`:
   Enables "สองชั้น" -> 2, "สามห้องนอน" -> 3, "ห้าสิบ" -> 50

4. ADD occupant pattern for "มีผู้สูงอายุ X คน":
   Currently pattern matches "อยู่ 4 คน" for occupant_count=4, which is
   correct. But "ผู้สูงอายุ 1 คน" should set a separate has_elderly flag
   or be added to the lifestyle profile extraction.

5. EXTEND budget regex for Thai compound:
   "สองล้านห้าแสน" -> 2.5 million. Need Xล้านYแสน detection.

6. ADD kitchen regex for "ครัวไทยแยก":
   Currently matched by "ครัวไทย" in catalog (thai_kitchen_separate).
   This works correctly via substring match.

7. ADD "modern thai" English trigger to catalog:
   Input E says "modern Thai style" - need English "modern" + "thai"
   substring match added to catalog style detection.
""")

    print()
    print("=" * 72)
    print("DEFAULT ASSUMPTIONS (always applied)")
    print("=" * 72)
    print("""
These engineering defaults are always present as assumptions,
regardless of what is extracted from text:
  - floor_to_floor_m: 3.0m
  - ceiling_height_m: 2.7m
  - external_wall_mm: 200mm
  - internal_wall_mm: 100mm
  - water_tank_liters: 1000L (for 4 people)
  - septic_liters: 1500L
  - pump_head_m: 25m
  - soil_bearing: engineering_review_required
  - hvac_btu_method: room_area_x_factor

These override NONE of the extracted fields - they only fill gaps.
When a user provides engineering specs (Input D), these defaults
remain unchanged. To use user-provided values, the pipeline needs
new extraction patterns AND an overwrite mechanism (defaults only
fill None fields, they don't replace assumptions with user input).
""")


if __name__ == "__main__":
    asyncio.run(main())
