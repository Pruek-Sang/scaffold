"""3-tier NLP pipeline orchestrator for Thai construction brief processing.

Architecture::

    User Thai Input
         │
         ▼
    ┌─────────────────────────┐
    │ Tier 1: Regex           │  ← brief_contract.map_brief_text()
    │ (85-90% clean Thai)     │  → Fast, deterministic, testable
    └─────┬───────────────────┘
          │ unresolved critical fields?
          ▼
    ┌─────────────────────────┐
    │ Tier 2: Thai Preprocess │  ← thai_preprocess.preprocess_thai()
    │ pythainlp tokenization  │  → Thai numeral conversion, synonym expansion,
    │ + enhanced extraction   │    better number extraction from continuous Thai
    └─────┬───────────────────┘
          │ still unresolved?
          ▼
    ┌─────────────────────────┐
    │ Tier 3: Gemini Flash    │  ← gemini_extractor.GeminiExtractor
    │ Lite structured extract │  → Only for "ภาษาขยะ" (messy Thai)
    └─────────────────────────┘

Merge logic: Tier 1 (confidence 0.9) takes precedence, then Tier 2 (0.75),
then Tier 3 (0.6). Follow-up questions are generated for any fields that
remain unresolved after all tiers.
"""

from __future__ import annotations

import copy
from typing import Any

from src.ai.nlp.gemini_extractor import GeminiExtractor
from src.ai.nlp.thai_preprocess import extract_thai_numbers, preprocess_thai
from src.ai.rag.brief_contract import (
    BriefMappingResult,
    RESIDENTIAL_BRIEF_PROFILE,
    _ROAD_WIDTH,
    _compute_source_status,
    _follow_up_questions,
    _unresolved_fields,
    map_brief_text,
)

# ---------------------------------------------------------------------------
# Confidence weighting per tier
# ---------------------------------------------------------------------------
_TIER_CONFIDENCE: dict[str, float] = {
    "tier1": 0.9,  # regex — high confidence
    "tier2": 0.75,  # pythainlp-enhanced — medium-high
    "tier3": 0.6,  # Gemini fallback — medium, needs user confirmation
}

# Fields that trigger escalation to higher tiers when unresolved
_CRITICAL_SITE_FIELDS: set[str] = {
    "plot_width",
    "plot_depth",
    "road_orientation",
    "land_area_sqw",
}

# Mapping from unresolved field names (as returned by brief_contract) to
# the keys used in mapping["site"] / mapping["program"]
_FIELD_TO_SECTION: dict[str, str] = {
    "plot_width": "site.plot_width_m",
    "plot_depth": "site.plot_depth_m",
    "road_orientation": "site.front_orientation",
    "land_area_sqw": "site.land_area_sqw",
    "parking_count": "program.parking_count",
    "number_of_users": "program.occupant_count",
    "budget_range": "program.budget_million_thb",
}

# Mapping from unresolved field names to the keys used in the mapping dict
_FIELD_TO_MAPPING_KEY: dict[str, tuple[str, str]] = {
    "plot_width": ("site", "plot_width_m"),
    "plot_depth": ("site", "plot_depth_m"),
    "road_orientation": ("site", "front_orientation"),
    "land_area_sqw": ("site", "land_area_sqw"),
    "parking_count": ("program", "parking_count"),
    "number_of_users": ("program", "occupant_count"),
    "budget_range": ("program", "budget_million_thb"),
    "north_direction": ("site", "north_direction"),
}

# Fields that can be extracted by Tier 3 (Gemini)
_TIER3_EXTRACTABLE_FIELDS: set[str] = {
    "plot_width",
    "plot_depth",
    "road_orientation",
    "land_area_sqw",
    "parking_count",
    "number_of_users",
    "budget_range",
    "style_profile",
    "lifestyle_profile",
    "kitchen_profile",
    "layout_variant",
}


# ===================================================================
# Helper: extract integer/float from Gemini result
# ===================================================================


def _as_number(value: object) -> float | int | None:
    """Safely convert a Gemini-extracted value to a number.

    Args:
        value: Arbitrary value from parsed JSON (may be int, float, str, or None).

    Returns:
        Number if convertible, ``None`` otherwise.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        value = value.strip()
        try:
            if "." in value:
                return float(value)
            return int(value)
        except (ValueError, TypeError):
            return None
    return None


# ===================================================================
# NlpPipeline class
# ===================================================================


class NlpPipeline:
    """3-tier NLP pipeline for Thai construction brief processing.

    Usage::

        pipeline = NlpPipeline()
        result = await pipeline.process("ต้องการบ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ")

    The pipeline automatically escalates through tiers when critical fields
    remain unresolved. Callers can pin to a specific tier with
    ``explicit_tier`` for debugging or A/B testing.

    Attributes:
        enable_gemini: Whether Tier 3 (Gemini) is allowed.
        _gemini_extractor: Lazy-initialised GeminiExtractor instance.
    """

    def __init__(
        self,
        gemini_api_key: str | None = None,
        enable_gemini: bool = True,
    ) -> None:
        """Initialise the pipeline.

        Args:
            gemini_api_key: Optional API key for Gemini. Falls back to
                ``GOOGLE_API_KEY`` environment variable.
            enable_gemini: Set to ``False`` to disable Tier 3 (Gemini)
                entirely, e.g. for offline or test environments.
        """
        self.enable_gemini: bool = enable_gemini
        self._gemini_api_key: str | None = gemini_api_key
        self._gemini_extractor: GeminiExtractor | None = None

    # ------------------------------------------------------------------
    # Lazy GeminiExtractor initialisation
    # ------------------------------------------------------------------

    def _get_gemini_extractor(self) -> GeminiExtractor | None:
        """Get or create the GeminiExtractor instance.

        Returns:
            GeminiExtractor instance, or ``None`` if Gemini is disabled.
        """
        if not self.enable_gemini:
            return None
        if self._gemini_extractor is None:
            self._gemini_extractor = GeminiExtractor(
                api_key=self._gemini_api_key
            )
        return self._gemini_extractor

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def process(
        self,
        text: str,
        *,
        explicit_tier: str | None = None,
        input_type: str = "text",
    ) -> BriefMappingResult:
        """Run the 3-tier NLP pipeline on a Thai construction brief.

        Args:
            text: Raw user input (Thai or mixed Thai/English).
            explicit_tier: Pin to a specific tier for debugging.
                One of ``"tier1"``, ``"tier2"``, ``"tier3"``, or ``None``
                (auto-escalate).
            input_type: Input format — ``"text"``, ``"json"``, ``"form"``,
                or ``"file_upload"``. Passed through to ``map_brief_text``.

        Returns:
            A ``BriefMappingResult`` with merged mapping, updated confidence
            scores, and follow-up questions for remaining unresolved fields.
        """
        # ── Tier 1: Regex (always runs first) ──────────────────────────
        tier1_result: BriefMappingResult = map_brief_text(
            text, explicit_tier=None, input_type=input_type
        )
        if explicit_tier == "tier1":
            return tier1_result

        # Deep-copy the mapping so we can merge without mutating the original
        merged_mapping: dict[str, Any] = _deep_copy_mapping(
            tier1_result.mapping
        )
        merged_unresolved: list[str] = list(tier1_result.unresolved)
        merged_confidence: dict[str, float] = dict(tier1_result.confidence)

        # Draft readiness and extraction completeness differ. Report missing
        # site/program facts to callers while ConversationState independently
        # decides which answers must block a preliminary residential draft.
        residential = merged_mapping["program"].get("residential_brief_profile") == RESIDENTIAL_BRIEF_PROFILE
        if residential:
            merged_unresolved = _unresolved_fields(merged_mapping, include_optional=True)

        needs_tier2 = _needs_escalation(merged_unresolved)
        # Tier 1 has already recorded the road. It is not a missing plot width.
        fallback_text = _ROAD_WIDTH.sub(" ", text)

        # ── Tier 2: Thai preprocess + enhanced regex ──────────────────
        if needs_tier2 or explicit_tier == "tier2":
            tier2_mapping = await _run_tier2(fallback_text, merged_unresolved)
            _merge_tier2(merged_mapping, merged_unresolved, tier2_mapping)
            _update_overall_confidence(
                merged_confidence, merged_unresolved, "tier2"
            )

            if explicit_tier == "tier2":
                # Regenerate follow-up questions based on remaining unresolved
                merged_follow_up = _follow_up_questions(merged_unresolved, merged_mapping)
                merged_source_status = _compute_source_status(
                    merged_mapping, merged_unresolved
                )
                return BriefMappingResult(
                    mode=tier1_result.mode,
                    mapping=merged_mapping,
                    unresolved=merged_unresolved,
                    confidence=merged_confidence,
                    follow_up_questions=merged_follow_up,
                    source_status=merged_source_status,
                )

        # ── Tier 3: Gemini Flash Lite fallback ────────────────────────
        # Optional draft omissions must not start remote inference.
        needs_tier3 = not residential and _needs_escalation(merged_unresolved)
        if needs_tier3 and self.enable_gemini:
            tier3_mapping = await _run_tier3(
                self._get_gemini_extractor(), fallback_text, merged_unresolved
            )
            _merge_tier3(merged_mapping, merged_unresolved, tier3_mapping)
            _update_overall_confidence(
                merged_confidence, merged_unresolved, "tier3"
            )

        # ── Regenerate follow-up questions ────────────────────────────
        merged_follow_up = _follow_up_questions(merged_unresolved, merged_mapping)

        merged_source_status = _compute_source_status(
            merged_mapping, merged_unresolved
        )

        return BriefMappingResult(
            mode=tier1_result.mode,
            mapping=merged_mapping,
            unresolved=merged_unresolved,
            confidence=merged_confidence,
            follow_up_questions=merged_follow_up,
            source_status=merged_source_status,
        )


# ===================================================================
# Module-level helpers
# ===================================================================


def _deep_copy_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    """Create a deep copy of the brief mapping dict.

    Args:
        mapping: Original mapping from ``BriefMappingResult``.

    Returns:
        Independent deep copy.
    """
    # Keep all parsed sections, including explicit opt-outs such as solar.intent.
    return copy.deepcopy(mapping)


def _needs_escalation(unresolved: list[str]) -> bool:
    """Check whether critical site fields remain unresolved.

    Args:
        unresolved: List of unresolved field names.

    Returns:
        ``True`` if any critical field (plot_width, plot_depth,
        road_orientation, land_area_sqw) is still unresolved.
    """
    return any(field in _CRITICAL_SITE_FIELDS for field in unresolved)


def _extract_program_numbers(
    numbers: dict[str, float | None]
) -> dict[str, Any]:
    """Extract program values from the number extraction result.

    Args:
        numbers: Output of ``extract_thai_numbers``.

    Returns:
        Sub-dict with only program-related fields.
    """
    result: dict[str, Any] = {}
    for key in ("floor_count", "bedroom_count", "bathroom_count",
                 "occupant_count", "parking_count", "budget_million_thb"):
        if numbers.get(key) is not None:
            result[key] = numbers[key]
    return result


def _extract_site_numbers(
    numbers: dict[str, float | None]
) -> dict[str, Any]:
    """Extract site values from the number extraction result.

    Args:
        numbers: Output of ``extract_thai_numbers``.

    Returns:
        Sub-dict with only site-related fields.
    """
    result: dict[str, Any] = {}
    for key in ("plot_width_m", "plot_depth_m", "land_area_sqw"):
        if numbers.get(key) is not None:
            result[key] = numbers[key]
    return result


async def _run_tier2(
    text: str, unresolved: list[str]
) -> dict[str, Any]:
    """Run Tier 2: preprocess text and extract numbers.

    Args:
        text: Raw input text.
        unresolved: Current list of unresolved fields.

    Returns:
        Dict with ``"program"`` and ``"site"`` keys containing extracted
        values from the preprocessed text.
    """
    preprocessed = preprocess_thai(text)
    numbers = extract_thai_numbers(preprocessed)

    tier2_mapping: dict[str, Any] = {}
    program_values = _extract_program_numbers(numbers)
    if program_values:
        tier2_mapping["program"] = program_values
    site_values = _extract_site_numbers(numbers)
    if site_values:
        tier2_mapping["site"] = site_values

    return tier2_mapping


async def _run_tier3(
    extractor: GeminiExtractor | None,
    text: str,
    unresolved: list[str],
) -> dict[str, Any]:
    """Run Tier 3: Gemini Flash Lite extraction.

    Args:
        extractor: GeminiExtractor instance (may be ``None`` if disabled).
        text: Raw input text.
        unresolved: Current list of unresolved fields.

    Returns:
        Dict of extracted field → value from Gemini.
    """
    if extractor is None:
        return {}

    # Filter to fields that Gemini can realistically extract
    gemini_fields = [
        field for field in unresolved if field in _TIER3_EXTRACTABLE_FIELDS
    ]
    if not gemini_fields:
        return {}

    return await extractor.extract(text, gemini_fields)


def _merge_tier2(
    mapping: dict[str, Any],
    unresolved: list[str],
    tier2_mapping: dict[str, Any],
) -> None:
    """Merge Tier 2 extraction results into the main mapping.

    Only fills fields that are currently ``None`` in the mapping
    (Tier 1 takes precedence).

    Args:
        mapping: Current merged mapping (mutated in-place).
        unresolved: Current unresolved field list (mutated in-place).
        tier2_mapping: Result from ``_run_tier2``.
    """
    # Merge program fields
    t2_program = tier2_mapping.get("program", {})
    for key, value in t2_program.items():
        if mapping["program"].get(key) is None and value is not None:
            mapping["program"][key] = value

    # Merge site fields
    t2_site = tier2_mapping.get("site", {})
    for key, value in t2_site.items():
        if mapping["site"].get(key) is None and value is not None:
            mapping["site"][key] = value

    # Recalculate unresolved
    _recalculate_unresolved(mapping, unresolved)


def _merge_tier3(
    mapping: dict[str, Any],
    unresolved: list[str],
    tier3_mapping: dict[str, Any],
) -> None:
    """Merge Tier 3 Gemini extraction results into the main mapping.

    Maps Gemini's flat field names (e.g. ``plot_width_m``) to the
    nested mapping structure (``mapping["site"]["plot_width_m"]``).

    Args:
        mapping: Current merged mapping (mutated in-place).
        unresolved: Current unresolved field list (mutated in-place).
        tier3_mapping: Flat dict from ``GeminiExtractor.extract()``.
    """
    # Map Gemini output keys to (section, key) pairs
    gemini_to_mapping: dict[str, tuple[str, str]] = {
        "plot_width_m": ("site", "plot_width_m"),
        "plot_depth_m": ("site", "plot_depth_m"),
        "land_area_sqw": ("site", "land_area_sqw"),
        "front_orientation": ("site", "front_orientation"),
        "floor_count": ("program", "floor_count"),
        "bedroom_count": ("program", "bedroom_count"),
        "bathroom_count": ("program", "bathroom_count"),
        "occupant_count": ("program", "occupant_count"),
        "parking_count": ("program", "parking_count"),
        "budget_million_thb": ("program", "budget_million_thb"),
        "layout_variant": ("program", "layout_variant"),
    }

    # Numeric fields that should be coerced through _as_number()
    _NUMERIC_GEMINI_KEYS: set[str] = {
        "plot_width_m", "plot_depth_m", "land_area_sqw",
        "floor_count", "bedroom_count", "bathroom_count",
        "occupant_count", "parking_count", "budget_million_thb",
    }

    for gemini_key, (section, map_key) in gemini_to_mapping.items():
        if gemini_key not in tier3_mapping:
            continue
        value = tier3_mapping[gemini_key]
        # Coerce numeric values through _as_number()
        if gemini_key in _NUMERIC_GEMINI_KEYS:
            value = _as_number(value)
        # Only fill if still None in the mapping
        if mapping.get(section, {}).get(map_key) is None and value is not None:
            mapping[section][map_key] = value

    # Merge catalog fields
    for cat_key in ("style_profile", "lifestyle_profile", "kitchen_profile"):
        if (
            cat_key in tier3_mapping
            and tier3_mapping[cat_key] is not None
            and cat_key not in mapping.get("catalog", {})
        ):
            mapping["catalog"][cat_key] = tier3_mapping[cat_key]

    # Recalculate unresolved
    _recalculate_unresolved(mapping, unresolved)


def _recalculate_unresolved(
    mapping: dict[str, Any],
    unresolved: list[str],
) -> None:
    """Remove fields from unresolved if they are now populated.

    Args:
        mapping: Current merged mapping.
        unresolved: Current unresolved field list (mutated in-place).
    """
    check_map: dict[str, bool] = {
        "plot_width": mapping["site"].get("plot_width_m") is not None,
        "plot_depth": mapping["site"].get("plot_depth_m") is not None,
        "road_orientation": mapping["site"].get("front_orientation") is not None,
        "land_area_sqw": mapping["site"].get("land_area_sqw") is not None,
        "parking_count": mapping["program"].get("parking_count") is not None,
        "number_of_users": mapping["program"].get("occupant_count") is not None,
        "budget_range": mapping["program"].get("budget_million_thb") is not None,
        # north_direction is independent of front_orientation — knowing the road
        # face does NOT establish true north. It is resolved only once an explicit
        # value has been derived/provided (Bug #2); otherwise it stays unresolved.
        "north_direction": mapping["site"].get("north_direction") is not None,
    }

    for field, is_resolved in check_map.items():
        if is_resolved and field in unresolved:
            unresolved.remove(field)

    # Remove duplicates while preserving order
    seen: set[str] = set()
    i = 0
    while i < len(unresolved):
        if unresolved[i] in seen:
            unresolved.pop(i)
        else:
            seen.add(unresolved[i])
            i += 1


def _update_overall_confidence(
    confidence: dict[str, float],
    unresolved: list[str],
    tier: str,
) -> None:
    """Update overall confidence after merging a tier's results.

    Args:
        confidence: Current confidence dict (mutated in-place).
        unresolved: Current unresolved field list (for penalty calculation).
        tier: One of ``"tier2"`` or ``"tier3"``.
    """
    tier_base = _TIER_CONFIDENCE.get(tier, 0.75)
    # Penalise by 0.04 per remaining unresolved field
    penalty = len(unresolved) * 0.04
    new_overall = max(0.25, tier_base - penalty)
    confidence["overall"] = min(confidence.get("overall", 1.0), new_overall)
