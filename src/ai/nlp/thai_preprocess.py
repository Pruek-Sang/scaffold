"""Thai text preprocessing module with pythainlp integration.

Provides Thai numeral conversion, text normalisation, synonym expansion,
and enhanced number extraction from continuous Thai text.

pythainlp is optional — all functions degrade gracefully to regex-only
behaviour when the library is not installed.
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Optional pythainlp import — graceful degradation if not installed
# ---------------------------------------------------------------------------
_HAS_PYTHAINLP: bool = False
try:
    import pythainlp  # type: ignore[import-not-found]  # noqa: F401

    _HAS_PYTHAINLP = True
except ImportError:
    pass

# ---------------------------------------------------------------------------
# Thai numeral mapping table
# ---------------------------------------------------------------------------
_THAI_DIGITS: dict[str, str] = {
    "๐": "0",
    "๑": "1",
    "๒": "2",
    "๓": "3",
    "๔": "4",
    "๕": "5",
    "๖": "6",
    "๗": "7",
    "๘": "8",
    "๙": "9",
}
_THAI_DIGIT_RE: re.Pattern[str] = re.compile(f"[{''.join(_THAI_DIGITS)}]")

# ---------------------------------------------------------------------------
# Zero-width and invisible Unicode characters to strip
# ---------------------------------------------------------------------------
_ZWS_PATTERN: re.Pattern[str] = re.compile(
    "["
    "\u200b"  # ZERO WIDTH SPACE
    "\u200c"  # ZERO WIDTH NON-JOINER
    "\u200d"  # ZERO WIDTH JOINER
    "\ufeff"  # ZERO WIDTH NO-BREAK SPACE (BOM)
    "\u00ad"  # SOFT HYPHEN
    "\u2060"  # WORD JOINER
    "]"
)

# ---------------------------------------------------------------------------
# Thai-to-English synonym dictionary for common construction terms.
# Used to normalise vocabulary before regex matching.
# ---------------------------------------------------------------------------
_THAI_SYNONYMS: dict[str, str] = {
    # Building / unit
    "บ้าน": "house",
    "หลัง": "house unit",
    "คฤหาสน์": "house mansion",
    "ทาวน์โฮม": "townhome",
    "คอนโด": "condo",
    # Floor
    "ชั้น": "floor",
    "ชั้นลอย": "mezzanine floor",
    "ชั้นใต้ดิน": "basement floor",
    "ดาดฟ้า": "rooftop floor",
    # Rooms
    "ห้องนอน": "bedroom",
    "ห้องน้ำ": "bathroom",
    "ห้องรับแขก": "living room",
    "ห้องครัว": "kitchen",
    "ห้องทำงาน": "home office",
    "ห้องพระ": "prayer room",
    "ห้องซักรีด": "laundry room",
    "ห้องเก็บของ": "storage room",
    "ห้องแม่บ้าน": "maid room",
    "โถง": "hall",
    # Persons / occupants
    "คน": "person occupant",
    "ผู้อยู่อาศัย": "occupant resident",
    "ผู้สูงอายุ": "elderly",
    "เด็ก": "child",
    "ครอบครัว": "family",
    # Vehicles / parking
    "คัน": "car vehicle",
    "รถ": "car vehicle",
    "รถยนต์": "car automobile",
    "มอเตอร์ไซค์": "motorcycle",
    "จอดรถ": "parking",
    "ที่จอดรถ": "parking lot",
    # Budget
    "งบ": "budget",
    "งบประมาณ": "budget",
    "ล้าน": "million",
    "แสน": "hundred thousand",
    "บาท": "thb baht",
    # Dimensions
    "กว้าง": "width",
    "หน้ากว้าง": "width frontage",
    "ลึก": "depth",
    "ยาว": "length",
    "สูง": "height",
    "ตารางวา": "sqw square wa",
    "ตร.ว.": "sqw square wa",
    "ตารางเมตร": "sqm square meter",
    "เมตร": "meter",
    "ม.": "meter",
    "เซนติเมตร": "centimeter",
    "ซม.": "centimeter",
    # Directions / orientation
    "ทิศเหนือ": "north direction north",
    "ทิศใต้": "south direction south",
    "ทิศตะวันออก": "east direction east",
    "ทิศตะวันตก": "west direction west",
    "เหนือ": "north",
    "ใต้": "south",
    "ตะวันออก": "east",
    "ตะวันตก": "west",
    # Materials
    "คอนกรีต": "concrete",
    "เหล็ก": "steel",
    "ไม้": "wood timber",
    "อิฐ": "brick",
    "ปูน": "cement mortar",
    "กระเบื้อง": "tile",
    # Structure
    "เสา": "column pillar",
    "คาน": "beam",
    "พื้น": "floor slab",
    "หลังคา": "roof",
    "ฐานราก": "foundation",
    "กำแพง": "wall",
    "ผนัง": "wall partition",
    # Other common terms
    "แบบบ้าน": "house design plan",
    "แปลน": "plan layout",
    "รูปด้าน": "elevation",
    "รูปตัด": "section",
    "ที่ดิน": "land plot",
    "แปลง": "plot land",
    "โครงการ": "project development",
    "มอก.": "tis thai industrial standard",
    "วสท.": "eit engineering institute of thailand",
    "มยผ.": "dpt public works department",
    "พ.ร.บ.": "act law regulation",
    "กฏหมาย": "law regulation",
    "ข้อบังคับ": "regulation requirement",
    "เทศบัญญัติ": "municipal ordinance",
    # Financial units — make the budget regex match all common variants
    "k": "thousand k",
    "พัน": "thousand",
    "หมื่น": "ten thousand",
    "ร้อย": "hundred",
    "สิบ": "ten",
    # Additional land area variants
    "ตรวา": "sqw square wa",
    "วา": "wa square wa",
    "ไร่": "rai",
    "งาน": "ngan",
    "sq.wah": "sqw square wa",
    "sq.w": "sqw square wa",
    # Engineering shorthand
    "มิล": "mm millimeter",
    "กก.": "kg kilogram",
    "ตร.ม.": "sqm square meter",
    "ตร.ซม.": "sqcm",
    "บาร์": "bar pressure",
    "psi": "psi pressure",
    # Number notation
    "10k": "ten thousand",
    "100k": "hundred thousand",
    "1m": "one million",
    # Existing
    "setback": "setback",
    "ร่น": "setback indent",
    "ระยะร่น": "setback distance",
    "ที่ว่าง": "open space",
    "สระว่ายน้ำ": "swimming pool",
    "สวน": "garden",
    "รั้ว": "fence",
    "ประตู": "gate door",
    "หน้าต่าง": "window",
    "บันได": "stair staircase",
    "ราวบันได": "handrail balustrade",
    "ชาน": "terrace balcony",
    "ระเบียง": "balcony",
    "เฉลียง": "veranda porch",
    "กันสาด": "canopy awning",
    "โรงรถ": "garage carport",
}

# ---------------------------------------------------------------------------
# Pattern to match known Thai synonym keys (longest key first to avoid
# partial-substring replacement).
# ---------------------------------------------------------------------------
_SYNONYM_PATTERN: re.Pattern[str] = re.compile(
    "|".join(
        re.escape(key)
        for key in sorted(_THAI_SYNONYMS, key=len, reverse=True)
    )
)


# ===================================================================
# Public helpers
# ===================================================================


def _convert_thai_digits(text: str) -> str:
    """Replace Thai numerals (๐-๙) with ASCII digits (0-9).

    Args:
        text: Input string possibly containing Thai digits.

    Returns:
        String with all Thai digits replaced by their ASCII equivalents.
    """

    def _replace(match: re.Match[str]) -> str:
        return _THAI_DIGITS[match.group(0)]

    return _THAI_DIGIT_RE.sub(_replace, text)


def _strip_zero_width(text: str) -> str:
    """Remove zero-width and invisible Unicode characters.

    Args:
        text: Input string.

    Returns:
        Cleaned string without zero-width characters.
    """
    return _ZWS_PATTERN.sub("", text)


def _expand_synonyms(text: str) -> str:
    """Replace recognised Thai construction terms with English synonyms.

    Replaces each known Thai token with its English equivalent(s). Multiple
    synonyms are space-separated (e.g. ``"sqw square wa"``) so that downstream
    regex patterns have multiple keywords to match.

    Args:
        text: Input Thai text.

    Returns:
        Text with Thai terms replaced by (or augmented with) English synonyms.
    """

    def _replace(match: re.Match[str]) -> str:
        key = match.group(0)
        return _THAI_SYNONYMS.get(key, key)

    return _SYNONYM_PATTERN.sub(_replace, text)


# ===================================================================
# Primary public functions
# ===================================================================


def preprocess_thai(text: str) -> str:
    """Normalise and enrich Thai text for downstream regex extraction.

    Pipeline:
        1. Strip zero-width / invisible characters.
        2. Convert Thai numerals to ASCII digits.
        3. Expand known Thai construction synonyms to English.
        4. Collapse multiple whitespace.
        5. (If pythainlp available) tokenise + remove tone/vowel marks to
           reduce spelling variation — see ``_deep_normalise``.

    Args:
        text: Raw Thai input string.

    Returns:
        Normalised, English-augmented text suitable for regex matching.
    """
    if not text:
        return ""

    result = _strip_zero_width(text)
    result = _convert_thai_digits(result)
    result = _expand_synonyms(result)

    if _HAS_PYTHAINLP:
        result = _deep_normalise(result)

    # Collapse runs of whitespace
    result = re.sub(r"\s+", " ", result).strip()
    return result


def _deep_normalise(text: str) -> str:
    """Apply pythainlp-based deep normalisation.

    Steps:
        - Tokenise with ``pythainlp.word_tokenize()`` (engine="newmm").
        - Remove tone marks and some vowels via ``pythainlp.util.normalize()``.
        - Rejoin into a space-separated string for regex matching.

    This helps match terms that appear with variant tone marks or
    non-standard spelling (common in user-typed Thai).

    Args:
        text: Preprocessed text string.

    Returns:
        Deep-normalised string.
    """
    # Local import to keep the try/except in module scope sufficient
    import pythainlp  # type: ignore[import-not-found]  # noqa: F811
    import pythainlp.util  # type: ignore[import-not-found]
    import pythainlp.tokenize  # type: ignore[import-not-found]

    # Normalise Thai characters (tone marks, vowel ordering)
    text = pythainlp.util.normalize(text)

    # Tokenise with newmm engine for best accuracy on Thai text
    tokens: list[str] = pythainlp.tokenize.word_tokenize(
        text, engine="newmm", keep_whitespace=False
    )
    return " ".join(tokens)


def extract_thai_numbers(text: str) -> dict[str, float | None]:
    """Enhanced number extraction from Thai construction text.

    Goes beyond ``brief_contract._first_float`` by handling:
      - Numbers written as Thai words (e.g. "สามสิบ" → 30) — standalone
        parser first, with optional pythainlp fallback
      - Implicit units (e.g. "กว้าง 12" without explicit "เมตร")
      - Continuous Thai text where numbers are not space-delimited
        (e.g. "กว้าง12เมตร" → width=12.0)

    The preprocess step (synonym expansion + tokenisation) helps surface
    numbers that were previously hidden inside compound Thai words.

    Args:
        text: Raw or preprocessed Thai text.

    Returns:
        Dictionary with keys matching brief_contract site/program fields::

            {
                "plot_width_m": float | None,
                "plot_depth_m": float | None,
                "land_area_sqw": float | None,
                "floor_count": float | None,
                "bedroom_count": float | None,
                "bathroom_count": float | None,
                "occupant_count": float | None,
                "parking_count": float | None,
                "budget_million_thb": float | None,
            }
    """
    result: dict[str, float | None] = {
        "plot_width_m": None,
        "plot_depth_m": None,
        "land_area_sqw": None,
        "floor_count": None,
        "bedroom_count": None,
        "bathroom_count": None,
        "occupant_count": None,
        "parking_count": None,
        "budget_million_thb": None,
    }

    if not text:
        return result

    # Preprocess to get expanded, tokenised version
    processed = preprocess_thai(text)

    # --- Continuous text patterns (no space between number and unit) ---
    # e.g. "กว้าง12เมตร", "ลึก8ม.", "12ตร.ว."
    continuous_pairs: list[tuple[re.Pattern[str], str]] = [
        (re.compile(r"(?:กว้าง|width|frontage)\s*[:\s]*(\d+(?:\.\d+)?)\s*(?:เมตร|meter|ม\.|m)?", re.IGNORECASE), "plot_width_m"),
        (re.compile(r"(?:ลึก|depth)\s*[:\s]*(\d+(?:\.\d+)?)\s*(?:เมตร|meter|ม\.|m)?", re.IGNORECASE), "plot_depth_m"),
        (re.compile(r"(?:ยาว|length)\s*[:\s]*(\d+(?:\.\d+)?)\s*(?:เมตร|meter|ม\.|m)?", re.IGNORECASE), "plot_depth_m"),
        (re.compile(r"(\d+(?:\.\d+)?)\s*(?:ตร\.ว\.|ตารางวา|sqw|square wa)", re.IGNORECASE), "land_area_sqw"),
        (re.compile(r"(\d+)\s*(?:ชั้น|floor)", re.IGNORECASE), "floor_count"),
        (re.compile(r"(\d+)\s*(?:ห้องนอน|bedroom|bed)", re.IGNORECASE), "bedroom_count"),
        (re.compile(r"(\d+)\s*(?:ห้องน้ำ|bathroom|bath)", re.IGNORECASE), "bathroom_count"),
        (re.compile(r"(\d+)\s*(?:คน|person|occupant)", re.IGNORECASE), "occupant_count"),
        (re.compile(r"(?:จอด|parking)?\s*(\d+)\s*(?:คัน|car|vehicle)", re.IGNORECASE), "parking_count"),
        (re.compile(r"(?:งบ|budget)\s*(\d+(?:\.\d+)?)\s*(?:ล้าน|million|m|แสน)?", re.IGNORECASE), "budget_million_thb"),
    ]

    for pattern, field in continuous_pairs:
        if result[field] is not None:
            continue  # already extracted
        match = pattern.search(processed)
        if match:
            value = float(match.group(1))
            # Apply unit scaling for budget
            if field == "budget_million_thb":
                full_match = match.group(0)
                if "แสน" in full_match:
                    value = value / 10.0
            result[field] = value

    # --- Thai word numeral conversion (standalone + pythainlp fallback) ---
    # Always attempt standalone Thai word parser first; only use pythainlp
    # fallback if the standalone parser could not resolve a match.
    _extract_thai_word_numbers(processed, result, text)

    return result


def _extract_thai_word_numbers(
    processed: str, result: dict[str, float | None], original: str
) -> None:
    """Convert Thai word numerals without requiring pythainlp.

    Handles cases like ``"สามสิบตารางวา"`` (thirty sqw) or ``"สองชั้น"``
    (two floors) where the number is written as Thai words rather than digits.

    Strategy:
        1. Attempt standalone ``_parse_thai_word_number`` directly on the
           matched Thai word — this works without any external dependency.
        2. If that returns ``None`` and pythainlp is available, fall back to
           ``pythainlp.util.thai_digit_to_arabic_digit()`` for edge cases
           the standalone parser may not handle (e.g. non-standard tokens).

    Args:
        processed: Preprocessed text (synonyms expanded, tokenised).
        result: In-out dict to populate with values.
        original: Original text for context.
    """
    # Pattern: Thai word numeral followed by unit keyword.
    # Use number-word tokens only (not arbitrary Thai letters) so synonym
    # expansion cannot accidentally capture surrounding words such as the
    # tail of "สร้างบ้านสองชั้น" before the "floor" synonym.
    thai_number_word = (
        r"(?:ยี่สิบ|ศูนย์|หนึ่ง|เอ็ด|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า|สิบ|ร้อย|พัน|หมื่น|แสน|ล้าน)+"
    )
    thai_num_pairs: list[tuple[re.Pattern[str], str]] = [
        (
            re.compile(
                rf"(?:กว้าง|width|frontage)\s*({thai_number_word})\s*(?:เมตร|meter|ม\.|m)?",
                re.IGNORECASE,
            ),
            "plot_width_m",
        ),
        (
            re.compile(
                rf"(?:ลึก|depth)\s*({thai_number_word})\s*(?:เมตร|meter|ม\.|m)?",
                re.IGNORECASE,
            ),
            "plot_depth_m",
        ),
        (
            re.compile(
                rf"({thai_number_word})\s*(?:ตร\.ว\.|ตารางวา|sqw|square wa)",
                re.IGNORECASE,
            ),
            "land_area_sqw",
        ),
        (
            re.compile(
                rf"({thai_number_word})\s*(?:ชั้น|floor)",
                re.IGNORECASE,
            ),
            "floor_count",
        ),
        (
            re.compile(
                rf"({thai_number_word})\s*(?:ห้องนอน|bedroom|bed)",
                re.IGNORECASE,
            ),
            "bedroom_count",
        ),
        (
            re.compile(
                rf"({thai_number_word})\s*(?:คน|person|occupant)",
                re.IGNORECASE,
            ),
            "occupant_count",
        ),
    ]

    for pattern, field in thai_num_pairs:
        if result.get(field) is not None:
            continue
        match = pattern.search(processed)
        if match:
            thai_word = match.group(1)
            parsed: int | None = None
            # Step 1: standalone parser — works without pythainlp
            try:
                parsed = _parse_thai_word_number(thai_word)
            except (ValueError, TypeError):
                pass
            # Step 2: pythainlp fallback if standalone parser failed
            if parsed is None and _HAS_PYTHAINLP:
                try:
                    import pythainlp.util  # type: ignore[import-not-found]  # noqa: F811
                    numeric = pythainlp.util.thai_digit_to_arabic_digit(thai_word)
                    parsed = _parse_thai_word_number(str(numeric))
                except (ValueError, TypeError, ImportError):
                    pass
            if parsed is not None:
                result[field] = float(parsed)


# Separate from pythainlp's own function to handle compound numbers
_THAI_WORD_NUMBERS: dict[str, int] = {
    "ศูนย์": 0,
    "หนึ่ง": 1,
    "เอ็ด": 1,
    "สอง": 2,
    "สาม": 3,
    "สี่": 4,
    "ห้า": 5,
    "หก": 6,
    "เจ็ด": 7,
    "แปด": 8,
    "เก้า": 9,
    "สิบ": 10,
    "ยี่สิบ": 20,
    "ร้อย": 100,
    "พัน": 1000,
    "หมื่น": 10000,
    "แสน": 100000,
    "ล้าน": 1000000,
}


def _parse_thai_word_number(text: str) -> int | None:
    """Convert a Thai word numeral string to an integer.

    Handles compound numbers formed by concatenation, e.g.::

        "สามสิบสอง" → 32
        "หนึ่งร้อยยี่สิบห้า" → 125
        "สองพันสามร้อย" → 2300

    Algorithm:
        - Values < 10 are digits (additive).
        - Values 10-99 (สิบ, ยี่สิบ) are positional multipliers:
          if preceded by a digit, multiply; otherwise (starting value)
          they're additive.
        - Values >= 100 (ร้อย, พัน, หมื่น, แสน, ล้าน) are always
          multipliers: multiply current accumulator then add.

    This is a standalone parser that does NOT depend on pythainlp, so it
    also works as a fallback when pythainlp is unavailable.

    Args:
        text: Thai word numeral string (e.g. "สามสิบสอง").

    Returns:
        Integer value, or ``None`` if parsing fails.
    """
    # First try: the entire string is a known single token
    if text in _THAI_WORD_NUMBERS:
        return _THAI_WORD_NUMBERS[text]

    _TENS = {10, 20}
    _MAGNITUDES = {100, 1000, 10000, 100000, 1000000}

    total = 0
    current = 0
    # Tokenise by iterating through possible characters (Thai word boundaries)
    # We use a simple greedy scan since Thai has no spaces between words.
    buffer = ""
    for char in text:
        buffer += char
        if buffer in _THAI_WORD_NUMBERS:
            value = _THAI_WORD_NUMBERS[buffer]
            if value in _MAGNITUDES:
                # Magnitude multiplier: e.g. "ร้อย" = 100 → current * 100
                if current == 0:
                    current = 1
                total += current * value
                current = 0
            elif value in _TENS:
                # Tens multiplier: "สิบ" means multiply preceding digit.
                # If no preceding digit, treat as additive (e.g. "สิบสอง" = 12).
                if current == 0:
                    current = value
                else:
                    current *= value
                total += current
                current = 0
            else:
                # Single digit: accumulate
                current = current * 10 + value if current >= 10 else current + value
            buffer = ""

    if buffer:
        # trailing leftover (should not happen with valid input)
        return None

    total += current
    return total if total > 0 else None
