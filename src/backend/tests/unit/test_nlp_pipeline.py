"""Unit tests for NlpPipeline — pure Python, no DB, no Gemini API required."""

from __future__ import annotations

from typing import Any

import pytest

from src.ai.nlp import thai_preprocess
from src.ai.nlp.pipeline import (
    NlpPipeline,
    _merge_tier2,
    _merge_tier3,
    _needs_escalation,
    _recalculate_unresolved,
)
from src.ai.nlp.thai_preprocess import _parse_thai_word_number


# ---------------------------------------------------------------------------
# seed_roles override — prevents parent conftest from requiring a live DB
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def pipeline() -> NlpPipeline:
    """A pipeline with Gemini disabled (no API key needed in tests)."""
    return NlpPipeline(enable_gemini=False)


def make_base_mapping() -> dict[str, Any]:
    """Create a base mapping dict for test use."""
    return {
        "source": {"input_type": "text", "mode": "brief"},
        "program": {
            "floor_count": None,
            "bedroom_count": None,
            "bathroom_count": None,
            "occupant_count": None,
            "parking_count": None,
            "budget_million_thb": None,
        },
        "site": {
            "land_area_sqw": None,
            "front_orientation": None,
            "plot_width_m": None,
            "plot_depth_m": None,
        },
        "catalog": {},
        "defaults": {},
    }


# ---------------------------------------------------------------------------
# Tests: Tier 1 only
# ---------------------------------------------------------------------------


class TestTier1Only:
    """When enable_gemini=False and text is clean Thai, Tier 1 resolves most fields."""

    @pytest.mark.asyncio
    async def test_clean_thai_resolves_program_and_site(self, pipeline: NlpPipeline) -> None:
        text = "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. งบ 2.5 ล้าน"
        result = await pipeline.process(text)

        assert result.mode == "brief"
        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 3
        assert result.mapping["program"]["bathroom_count"] == 2
        assert result.mapping["program"]["budget_million_thb"] == 2.5
        assert result.mapping["site"]["land_area_sqw"] == 50

    @pytest.mark.asyncio
    async def test_clean_thai_with_orientation(self, pipeline: NlpPipeline) -> None:
        text = "ที่ดิน 60 ตร.ว. หันทิศตะวันออก 3 ห้องนอน"
        result = await pipeline.process(text)

        assert result.mapping["site"]["land_area_sqw"] == 60
        assert result.mapping["site"]["front_orientation"] == "east"
        assert result.mapping["program"]["bedroom_count"] == 3

    @pytest.mark.asyncio
    async def test_clean_thai_with_occupants(self, pipeline: NlpPipeline) -> None:
        text = "อยู่ 4 คน จอดรถ 2 คัน งบ 3 ล้าน"
        result = await pipeline.process(text)

        assert result.mapping["program"]["occupant_count"] == 4
        assert result.mapping["program"]["parking_count"] == 2
        assert result.mapping["program"]["budget_million_thb"] == 3

    @pytest.mark.asyncio
    async def test_pipeline_preserves_roof_and_structure_source_data(
        self, pipeline: NlpPipeline,
    ) -> None:
        """Live evidence reads mapping from NlpPipeline, not Tier 1 directly.

        Regression guard for A6/A7 post-deploy proof: Tier 1 derives
        structure and roof source data, and the pipeline deep-copy step must
        not drop those sections before the Brief API returns mapping.
        """
        text = (
            "two-story detached house, 3 bedrooms, 2 bathrooms, facing north, "
            "50 square wah lot, 2.5 million THB budget, solar-ready roof, "
            "4 occupants, 1 parking space"
        )
        result = await pipeline.process(text)

        roof = result.mapping["roof"]
        structure = result.mapping["structure"]

        assert roof["roof_type"] == "gable_roof"
        assert roof["roof_slope"] == 25.0
        assert roof["roof_material"] == "metal_sheet_solar_ready"
        assert structure["wall_layers"]
        assert structure["wall_thickness"] == 200.0
        assert structure["floor_thickness"] == 150.0

    @pytest.mark.asyncio
    async def test_explicit_tier1_pinned(self, pipeline: NlpPipeline) -> None:
        """Explicit tier="tier1" should return Tier 1 result only."""
        text = "บ้าน 2 ชั้น 3 ห้องนอน"
        result = await pipeline.process(text, explicit_tier="tier1")

        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 3
        # Make sure it's a BriefMappingResult (Tier 1 returns immediately)
        assert hasattr(result, "mapping")
        assert hasattr(result, "unresolved")


# ---------------------------------------------------------------------------
# Tests: Thai numeral conversion via preprocess
# ---------------------------------------------------------------------------


class TestThaiNumeralConversion:
    @pytest.mark.asyncio
    async def test_thai_digits_converted(self, pipeline: NlpPipeline) -> None:
        """Thai numerals (๑๒๓) should be converted to ASCII digits (123)."""
        text = "บ้าน ๒ ชั้น ๓ ห้องนอน ๑ จอดรถ"
        result = await pipeline.process(text)

        assert result.mapping["program"]["floor_count"] == 2
        # bedroom_count might not match "๓" since Tier 1 regex looks for "X ห้องนอน"
        # The Thai numerals get converted in Tier 2 preprocessing
        # Tier 1 regex on raw text won't match Thai digits
        # Tier 2 would preprocess and convert, but Tier 1 runs first
        # So we check the overall flow still works

    @pytest.mark.asyncio
    async def test_mixed_thai_and_arabic_digits(self, pipeline: NlpPipeline) -> None:
        text = "ที่ดิน ๑๐๐ ตร.ว. 2 ชั้น 4 ห้องนอน"
        result = await pipeline.process(text)

        assert result.mapping["site"]["land_area_sqw"] == 100.0
        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 4


# ---------------------------------------------------------------------------
# Tests: _parse_thai_word_number
# ---------------------------------------------------------------------------


class TestParseThaiWordNumber:
    def test_single_digit(self) -> None:
        assert _parse_thai_word_number("หนึ่ง") == 1
        assert _parse_thai_word_number("สอง") == 2
        assert _parse_thai_word_number("เก้า") == 9

    def test_compound_tens(self) -> None:
        assert _parse_thai_word_number("สิบ") == 10
        assert _parse_thai_word_number("ยี่สิบ") == 20
        assert _parse_thai_word_number("สามสิบ") == 30

    def test_compound_eleven_to_nineteen(self) -> None:
        assert _parse_thai_word_number("สิบเอ็ด") == 11
        assert _parse_thai_word_number("สิบสอง") == 12
        assert _parse_thai_word_number("สิบเก้า") == 19

    def test_compound_twenty_one(self) -> None:
        assert _parse_thai_word_number("ยี่สิบเอ็ด") == 21
        assert _parse_thai_word_number("สามสิบสอง") == 32
        assert _parse_thai_word_number("เก้าสิบเก้า") == 99

    def test_hundreds(self) -> None:
        assert _parse_thai_word_number("หนึ่งร้อย") == 100
        assert _parse_thai_word_number("สองร้อยสามสิบห้า") == 235

    def test_thousands(self) -> None:
        assert _parse_thai_word_number("หนึ่งพัน") == 1000
        assert _parse_thai_word_number("สองพันสามร้อย") == 2300
        assert _parse_thai_word_number("หนึ่งพันสองร้อยสามสิบสี่") == 1234

    def test_known_tokens(self) -> None:
        assert _parse_thai_word_number("ศูนย์") == 0
        assert _parse_thai_word_number("ล้าน") == 1000000
        assert _parse_thai_word_number("แสน") == 100000


# ---------------------------------------------------------------------------
# Tests: pipeline with enable_gemini=False
# ---------------------------------------------------------------------------


class TestPipelineNoGemini:
    @pytest.mark.asyncio
    async def test_no_ac_then_declining_solar_resolves_target_load(self, pipeline: NlpPipeline) -> None:
        from uuid import uuid4

        from src.ai.nlp.conversation_state import ConversationState, advance_turn

        state = ConversationState(None, uuid4())
        prompt = (
            "two floor house 3 bedrooms 2 bathrooms land 100 sq.wah width 16 m depth 25 m "
            "facing south budget 3.8 million THB 4 people parking 1 car architecture "
            "electrical sanitary structural BOQ solar-ready ไม่ติดแอร์"
        )
        advance_turn(state, await pipeline.process(prompt), prompt)
        assert "solar_target_load" in state.unresolved
        for answer in ("ไม่ติดโซลาร์", "ติดแอร์เฉพาะห้องนอน"):
            advance_turn(state, await pipeline.process(answer), answer)
            assert state.is_ready
            assert "solar_target_load" not in state.unresolved
            assert state.merged_mapping["solar"]["intent"] == "none"
        assert state.merged_mapping["program"]["ac_target_rooms"] == ["bedroom"]

    @pytest.mark.asyncio
    async def test_never_calls_gemini(self) -> None:
        """With enable_gemini=False, pipeline should never attempt Gemini calls."""
        pipeline = NlpPipeline(enable_gemini=False)

        text = "ต้องการบ้าน"
        result = await pipeline.process(text)

        # Should still return a valid result, just with many unresolved fields
        assert result.mapping is not None
        assert result.unresolved is not None
        # Gemini was never called — nothing to assert about it except that
        # the pipeline completed without error.

    @pytest.mark.asyncio
    async def test_falls_back_gracefully_without_gemini(self) -> None:
        pipeline = NlpPipeline(enable_gemini=False)
        text = ""
        result = await pipeline.process(text)

        assert result.mapping is not None
        assert isinstance(result.unresolved, list)


# ---------------------------------------------------------------------------
# Tests: pipeline merge precedence (Tier 1 > Tier 2 > Tier 3)
# ---------------------------------------------------------------------------


class TestMergePrecedence:
    def test_tier1_takes_precedence_over_tier2(self) -> None:
        """Tier 1 values should NOT be overwritten by Tier 2."""
        mapping = make_base_mapping()
        mapping["program"]["floor_count"] = 3  # Tier 1 set this

        tier2_mapping = {"program": {"floor_count": 5}}
        unresolved = ["plot_width", "plot_depth"]

        _merge_tier2(mapping, unresolved, tier2_mapping)

        # Tier 1 value should remain (3, not 5)
        assert mapping["program"]["floor_count"] == 3

    def test_tier2_fills_none_fields(self) -> None:
        """Tier 2 should fill fields that are None."""
        mapping = make_base_mapping()
        # Tier 1 set floor_count, but not bedroom_count
        mapping["program"]["floor_count"] = 3

        tier2_mapping = {"program": {"floor_count": 5, "bedroom_count": 4}}
        unresolved = ["plot_width", "plot_depth"]

        _merge_tier2(mapping, unresolved, tier2_mapping)

        # Tier 1 values stay
        assert mapping["program"]["floor_count"] == 3
        # Tier 2 fills empty fields
        assert mapping["program"]["bedroom_count"] == 4

    def test_tier3_fills_none_fields(self) -> None:
        """Tier 3 should fill fields that are None, but not override Tier 1/2."""
        mapping = make_base_mapping()
        mapping["program"]["floor_count"] = 3  # Tier 1/2 set this

        tier3_mapping = {"floor_count": 5, "plot_width_m": 15.0}
        unresolved = ["plot_width", "plot_depth"]

        _merge_tier3(mapping, unresolved, tier3_mapping)

        # Tier 1/2 values stay
        assert mapping["program"]["floor_count"] == 3
        # Tier 3 fills empty fields
        assert mapping["site"]["plot_width_m"] == 15.0


# ---------------------------------------------------------------------------
# Tests: _recalculate_unresolved
# ---------------------------------------------------------------------------


class TestRecalculateUnresolved:
    def test_removes_resolved_fields(self) -> None:
        mapping = make_base_mapping()
        mapping["site"]["plot_width_m"] = 15.0
        mapping["site"]["plot_depth_m"] = 25.0

        unresolved = ["plot_width", "plot_depth", "land_area_sqw", "parking_count"]

        _recalculate_unresolved(mapping, unresolved)

        assert "plot_width" not in unresolved
        assert "plot_depth" not in unresolved
        assert "land_area_sqw" in unresolved
        assert "parking_count" in unresolved

    def test_keeps_north_direction_unresolved(self) -> None:
        """north_direction stays unresolved even when front_orientation is set."""
        mapping = make_base_mapping()
        mapping["site"]["front_orientation"] = "east"

        unresolved = ["plot_width", "north_direction", "road_orientation"]

        _recalculate_unresolved(mapping, unresolved)

        # road_orientation should be removed (front_orientation is set)
        assert "road_orientation" not in unresolved
        # north_direction should remain even though front_orientation is set
        assert "north_direction" in unresolved


# ---------------------------------------------------------------------------
# Tests: _needs_escalation
# ---------------------------------------------------------------------------


class TestNeedsEscalation:
    def test_needs_escalation_with_critical_fields(self) -> None:
        """Should return True if any critical site fields are unresolved."""
        assert _needs_escalation(["plot_width", "parking_count"]) is True
        assert _needs_escalation(["plot_depth"]) is True
        assert _needs_escalation(["road_orientation"]) is True
        assert _needs_escalation(["land_area_sqw"]) is True

    def test_no_escalation_without_critical_fields(self) -> None:
        """Should return False if no critical site fields are unresolved."""
        assert _needs_escalation(["parking_count", "budget_range"]) is False
        assert _needs_escalation(["number_of_users", "setback"]) is False
        assert _needs_escalation([]) is False


# ---------------------------------------------------------------------------
# Tests: Integration — clean Thai pipeline
# ---------------------------------------------------------------------------


class TestPipelineIntegration:
    @pytest.mark.asyncio
    async def test_complete_house_brief(self, pipeline: NlpPipeline) -> None:
        """Full realistic Thai brief should resolve most fields."""
        text = (
            "ต้องการบ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ "
            "ที่ดิน 60 ตร.ว. หน้ากว้าง 15 เมตร ลึก 20 เมตร "
            "หันทิศเหนือ งบ 3.5 ล้าน อยู่ 5 คน จอดรถ 2 คัน"
        )
        result = await pipeline.process(text)

        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 3
        assert result.mapping["program"]["bathroom_count"] == 2
        assert result.mapping["program"]["budget_million_thb"] == 3.5
        assert result.mapping["program"]["occupant_count"] == 5
        assert result.mapping["program"]["parking_count"] == 2
        assert result.mapping["site"]["land_area_sqw"] == 60
        assert result.mapping["site"]["front_orientation"] == "north"

    @pytest.mark.asyncio
    async def test_missing_site_facts_do_not_block_short_residential_draft(self, pipeline: NlpPipeline) -> None:
        from uuid import uuid4

        from src.ai.nlp.conversation_state import create_initial_state
        from src.ai.nlp.spec_compiler import SpecCompiler

        result = await pipeline.process("อยากสร้างบ้านหนึ่งชั้น")
        assert {"land_area_sqw", "plot_width", "plot_depth", "budget_range"} <= set(result.unresolved)
        state = create_initial_state(uuid4())
        state.merge_turn(result)
        assert state.is_ready
        spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
        assert spec["program"]["floor_count"]["value"] == 1
        assert spec["program"]["floor_count"]["source"] == "user"
        assert spec["site"]["land_area_sqw"]["value"] is None

    @pytest.mark.asyncio
    async def test_minimal_brief(self, pipeline: NlpPipeline) -> None:
        """Minimal brief should return with many unresolved fields."""
        text = "บ้าน 2 ชั้น"
        result = await pipeline.process(text)

        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] is None
        assert "plot_width" in result.unresolved
        assert "land_area_sqw" in result.unresolved

    # ------------------------------------------------------------------
    # Phase 25 Wave A — Prompt robustness tests (Tier 1, no Gemini)
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_typo_brief_does_not_crash(self, pipeline: NlpPipeline) -> None:
        """Thai text with typos should not crash the pipeline."""
        text = "สร้างบาน 2 ช้น ห้องนอน 3"
        result = await pipeline.process(text)

        # Must not crash
        assert result.mapping is not None
        assert result.unresolved is not None
        # The critical contract is: pipeline does NOT crash, unresolved is honest.
        # Thai typo "ช้น" (missing tone mark) vs "ชั้น" — regex looking for
        # "(\d+)\s*(?:ชั้น|floor)" will NOT match "ช้น", so floor_count stays None.
        # "ห้องนอน" is intact so bedroom_count may extract from "3 ห้องนอน".
        # We do NOT assert exact extraction — only that the pipeline survived
        # and unresolved fields are present.
        assert isinstance(result.unresolved, list), "unresolved must be a list"
        # Values that were not present in the typo prompt must remain missing
        # and unresolved. This catches silent invention while still allowing
        # future typo-tolerant extraction for values that are visibly present.
        assert result.mapping["program"]["budget_million_thb"] is None
        assert result.mapping["site"]["land_area_sqw"] is None
        assert result.mapping["site"]["plot_width_m"] is None
        assert result.mapping["site"]["plot_depth_m"] is None
        for critical_field in (
            "land_area_sqw",
            "plot_width",
            "plot_depth",
            "budget_range",
        ):
            assert critical_field in result.unresolved, (
                f"unresolved must contain '{critical_field}' for typo prompt"
            )

    @pytest.mark.asyncio
    async def test_incomplete_brief_marks_critical_fields_unresolved(
        self, pipeline: NlpPipeline,
    ) -> None:
        """Very incomplete prompt returns unresolved for critical missing fields."""
        text = "อยากสร้างบ้านสองชั้น"
        result = await pipeline.process(text)

        assert result.mapping["program"]["floor_count"] == 2
        # No bedrooms, no bathrooms, no land, no budget provided
        assert result.mapping["program"]["bedroom_count"] is None
        assert result.mapping["program"]["bathroom_count"] is None
        assert result.mapping["program"]["budget_million_thb"] is None
        assert result.mapping["site"]["land_area_sqw"] is None
        # Critical site fields MUST be unresolved — the parser does not fabricate them
        assert "land_area_sqw" in result.unresolved, (
            "land_area_sqw must be unresolved when not provided — "
            "do NOT pretend critical missing data is verified"
        )
        assert "plot_width" in result.unresolved
        assert "plot_depth" in result.unresolved
        # Non-critical unresolved fields should also be present
        assert "parking_count" in result.unresolved or result.mapping["program"]["parking_count"] is None
        assert "budget_range" in result.unresolved

    @pytest.mark.asyncio
    async def test_incomplete_thai_word_number_without_pythainlp(
        self, pipeline: NlpPipeline, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Thai word-number extraction must not depend on optional pythainlp.

        CI Linux may not have pythainlp installed. The dependency-free
        _parse_thai_word_number path must still resolve "สองชั้น" to 2
        floors while leaving missing critical fields unresolved.
        """
        monkeypatch.setattr(thai_preprocess, "_HAS_PYTHAINLP", False)

        result = await pipeline.process("อยากสร้างบ้านสองชั้น")

        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["site"]["land_area_sqw"] is None
        assert "land_area_sqw" in result.unresolved
        assert "plot_width" in result.unresolved
        assert "plot_depth" in result.unresolved

    @pytest.mark.asyncio
    async def test_incomplete_brief_does_not_pretend_verified(
        self, pipeline: NlpPipeline,
    ) -> None:
        """Incomplete prompt must NOT set fields that it could not parse.

        Regression guard: if the parser ever silently invents default values for
        missing critical fields, this test fails.
        """
        text = "ต้องการบ้าน"
        result = await pipeline.process(text)

        # None of the critical program/site fields should be resolved from
        # a completely vague prompt
        assert result.mapping["program"]["floor_count"] is None, (
            "floor_count must be None for vague input — parser must not guess"
        )
        assert result.mapping["program"]["bedroom_count"] is None
        assert result.mapping["program"]["bathroom_count"] is None
        assert result.mapping["site"]["land_area_sqw"] is None
        assert result.mapping["site"]["plot_width_m"] is None
        assert result.mapping["site"]["plot_depth_m"] is None
        # unresolved must reflect the missing fields honestly
        for critical_field in ("land_area_sqw", "plot_width", "plot_depth",
                                "parking_count", "budget_range"):
            assert critical_field in result.unresolved, (
                f"unresolved must contain '{critical_field}' for vague input"
            )

    @pytest.mark.asyncio
    async def test_partial_forgot_brief_preserves_provided_fields(
        self, pipeline: NlpPipeline,
    ) -> None:
        """Partial prompt (has floors+rooms but missing land/budget) extracts
        provided values and leaves missing fields unresolved."""
        text = "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ"
        result = await pipeline.process(text)

        # Provided fields are extracted
        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 3
        assert result.mapping["program"]["bathroom_count"] == 2
        # Missing fields are None
        assert result.mapping["program"]["budget_million_thb"] is None
        assert result.mapping["site"]["land_area_sqw"] is None
        assert result.mapping["site"]["plot_width_m"] is None
        assert result.mapping["site"]["plot_depth_m"] is None
        # Unresolved list honestly reflects missing land, budget, site
        assert "land_area_sqw" in result.unresolved, (
            "land_area_sqw must be unresolved — missing land area is critical"
        )
        assert "budget_range" in result.unresolved, (
            "budget_range must be unresolved — missing budget is critical"
        )
        assert "parking_count" in result.unresolved or result.mapping["program"]["parking_count"] is None
        # Parser should generate follow-up questions for missing critical fields
        assert len(result.follow_up_questions) > 0, (
            "Partial prompt must produce follow-up questions for missing fields"
        )

    @pytest.mark.asyncio
    async def test_partial_forgot_budget_only(self, pipeline: NlpPipeline) -> None:
        """Prompt with floors+rooms+land but missing budget."""
        text = "บ้าน 2 ชั้น 3 ห้องนอน ที่ดิน 50 ตร.ว."
        result = await pipeline.process(text)

        assert result.mapping["program"]["floor_count"] == 2
        assert result.mapping["program"]["bedroom_count"] == 3
        assert result.mapping["site"]["land_area_sqw"] == 50
        # Budget missing
        assert result.mapping["program"]["budget_million_thb"] is None
        assert "budget_range" in result.unresolved, (
            "budget_range must be unresolved when budget is not provided"
        )
        # Follow-up questions should exist for missing critical fields.
        # Note: _follow_up_questions templates do NOT include budget_range directly,
        # but plot_width, plot_depth, land_area_sqw etc. should have questions.
        # At minimum, there should be some follow-up for missing site/program info.
        assert len(result.follow_up_questions) > 0, (
            "Partial prompt must produce follow-up questions for missing fields"
        )


@pytest.mark.asyncio
async def test_choices_roundtrip_with_merged_state_and_keep_explicit_counts() -> None:
    from uuid import uuid4
    from src.ai.nlp.conversation_state import ConversationState, advance_turn
    from src.ai.rag.brief_contract import _follow_up_choices, _follow_up_questions

    pipeline = NlpPipeline(enable_gemini=False)
    for issue, request, count in [
        ("solar_target_load", "ติดตั้งโซลาร์ ไม่ติดแอร์", 3),
        ("carport_roof_style", "หลังคาโรงรถแบน", 1),
    ]:
        for index in range(count):
            state = ConversationState(None, uuid4())
            text = "บ้าน 2 ชั้น 4 ห้องนอน 3 ห้องน้ำ จอดรถ 2 คัน " + request
            advance_turn(state, await pipeline.process(text), text)
            assert issue in state.unresolved and not state.can_generate_preliminary()
            q = _follow_up_questions([issue], state.merged_mapping)[0]
            answers = _follow_up_choices(state.unresolved, state.merged_mapping)[q]
            assert len(answers) == count
            answer = answers[index]
            advance_turn(state, await pipeline.process(answer), answer)
            assert issue not in state.unresolved
            assert state.merged_mapping["program"]["bedroom_count"] == 4
            assert q not in _follow_up_choices(state.unresolved, state.merged_mapping)


@pytest.mark.asyncio
async def test_bad_panel_power_holds_preliminary_until_corrected() -> None:
    from uuid import uuid4
    from src.ai.nlp.conversation_state import ConversationState, advance_turn

    pipeline = NlpPipeline(enable_gemini=False)
    state = ConversationState(None, uuid4())
    text = "บ้าน 2 ชั้น 4 ห้องนอน 3 ห้องน้ำ ติดโซลาร์ แผงละ 0 วัตต์"
    advance_turn(state, await pipeline.process(text), text)
    assert "solar_input_panel_watt" in state.unresolved
    assert not state.can_generate_preliminary()
    answer = "แผงโซลาร์ 575 วัตต์"
    advance_turn(state, await pipeline.process(answer), answer)
    assert "solar_input_panel_watt" not in state.unresolved
    assert state.merged_mapping["solar"]["panel_watt"] == 575
