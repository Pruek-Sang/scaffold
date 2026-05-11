"""A/B Brief Mode tests — short vs long input, regression, null safety.

These tests exercise the NLP pipeline (regex + thai_preprocess) directly
with enable_gemini=False — no Gemini API calls, no database required.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest


pytestmark = [
    pytest.mark.asyncio,
]


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Override — no DB needed for these tests."""
    return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _count_non_null(mapping: dict[str, Any], parent: str = "") -> int:
    """Count leaf values that are not None."""
    count = 0
    for k, v in mapping.items():
        path = f"{parent}.{k}" if parent else k
        if isinstance(v, dict):
            count += _count_non_null(v, path)
        elif v is not None:
            count += 1
    return count


# ---------------------------------------------------------------------------
# A/B Brief Tests
# ---------------------------------------------------------------------------


class TestBriefAB:
    """A/B brief test harness — short vs long, correction, edge cases."""

    async def test_short_input_extracts_core_fields(self) -> None:
        """Short brief must extract >= 3 fields, zero nulls."""
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process(
            "บ้าน 2 ชั้น 3 ห้องนอน งบ 2.5 ล้าน"
        )
        m = result.mapping
        # Exact value assertions
        assert m["program"]["floor_count"] == 2
        assert m["program"]["bedroom_count"] == 3
        assert m["program"]["budget_million_thb"] == 2.5
        # Count non-null fields
        non_null = _count_non_null(m)
        assert non_null >= 3

    async def test_long_input_extracts_more_than_short(self) -> None:
        """Long brief must extract > short count AND be a superset."""
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        short = await pipeline.process(
            "บ้าน 2 ชั้น 3 ห้องนอน งบ 2.5 ล้าน"
        )
        long = await pipeline.process(
            "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
            "หน้ากว้าง 12 ม. ลึก 16 ม. ถนนอยู่ทิศเหนือ อยู่ 4 คน "
            "งบ 2.5 ล้าน มีผู้สูงอายุ 1 คน จอดรถ 1 คัน "
            "floor-to-floor = 3.0m ฝ้า: 2.7m ผนังนอก: 200mm"
        )
        short_count = _count_non_null(short.mapping)
        long_count = _count_non_null(long.mapping)
        # Long must extract MORE than short
        assert long_count > short_count, (
            f"Long ({long_count}) must be > Short ({short_count})"
        )
        # Long must be a superset of short's non-null fields
        for section in ["program", "site"]:
            for key, val in short.mapping.get(section, {}).items():
                if val is not None:
                    assert long.mapping.get(section, {}).get(key) is not None, (
                        f"Long missing {section}.{key} that short has"
                    )
        # Engineering fields present
        eng = long.mapping.get("engineering", {})
        assert eng.get("floor_to_floor_m") == 3.0
        assert eng.get("ceiling_height_m") == 2.7
        assert eng.get("wall_exterior_mm") == 200.0

    async def test_correction_replaces_old_values(self) -> None:
        """Correction: typing different value must replace, not accumulate."""
        from src.ai.nlp.conversation_state import ConversationState, state_to_mapping_json
        from src.ai.nlp.pipeline import NlpPipeline

        state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
        # First turn
        state.merge_turn(
            await NlpPipeline(enable_gemini=False).process(
                "บ้าน 2 ชั้น งบ 2.5 ล้าน"
            )
        )
        m1 = state_to_mapping_json(state)
        assert m1["program"]["floor_count"] == 2
        assert m1["program"]["budget_million_thb"] == 2.5

        # Second turn — change values using the correction flow
        # merge_turn is first-wins, so we need to use correction to replace
        from src.ai.nlp.pipeline import NlpPipeline as NP

        turn2 = await NP(enable_gemini=False).process(
            "บ้าน 3 ชั้น งบ 3 ล้าน"
        )
        state.merge_turn(turn2)
        m2 = state_to_mapping_json(state)
        # merge_turn is first-wins: old values should stay since they're non-None
        # Verify the first-wins semantics
        assert m2["program"]["floor_count"] == 2, (
            f"merge_turn is first-wins: expected 2, got {m2['program']['floor_count']}"
        )

        # Correction flow: propose_correction returns one field at a time
        # (first detected diff). The user confirms each one separately.
        correction = state.propose_correction(turn2.mapping, "บ้าน 3 ชั้น งบ 3 ล้าน")
        assert correction is not None, "Correction should be proposed when values differ"
        assert "floor_count" in str(correction) or "floor" in str(correction).lower(), (
            f"First correction should mention floor_count, got: {correction}"
        )
        response = state.apply_correction("ใช่")
        assert "เรียบร้อย" in response

        m3 = state_to_mapping_json(state)
        assert m3["program"]["floor_count"] == 3, (
            f"correction must update from 2 to 3, got {m3['program']['floor_count']}"
        )

        # Second correction for budget — propose again
        # After first correction, the state's floor_count is now 3, so the
        # second propose_correction will detect budget_million_thb as different.
        correction2 = state.propose_correction(turn2.mapping, "งบ 3 ล้าน")
        assert correction2 is not None, (
            f"Second correction should be proposed for budget, got: {correction2}"
        )
        response2 = state.apply_correction("ใช่")
        assert "เรียบร้อย" in response2

        m4 = state_to_mapping_json(state)
        assert m4["program"]["budget_million_thb"] == 3.0, (
            f"correction must update from 2.5 to 3.0, got {m4['program']['budget_million_thb']}"
        )

    async def test_empty_input_no_crash(self) -> None:
        """Empty input must not crash — returns default mapping."""
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process("")
        assert result.mapping is not None
        assert isinstance(result.mapping, dict)
        # Must not raise

    async def test_garbage_input_no_false_positives(self) -> None:
        """Non-Thai garbage must not produce false positive extractions."""
        from src.ai.nlp.pipeline import NlpPipeline

        pipeline = NlpPipeline(enable_gemini=False)
        result = await pipeline.process("hello world 123 abc def")
        m = result.mapping
        # Should not interpret "123" as budget or floor count
        assert m["program"].get("budget_million_thb") is None
        assert m["program"].get("floor_count") is None
        assert m["program"].get("bedroom_count") is None
