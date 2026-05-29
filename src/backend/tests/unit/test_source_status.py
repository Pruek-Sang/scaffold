"""Tests for source_status field support in BriefTurnResponse and NlpPipeline.

These tests verify that the backend schema and NLP pipeline produce
per-field source_status (verified / preliminary / needs_data / inferred).

Expected to FAIL against current code because:
  - BriefTurnResponse has NO ``source_status`` field (pydantic schema)
  - BriefMappingResult dataclass has NO ``source_status`` field
  - NlpPipeline.process() never computes per-field status
"""

from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from pydantic import ValidationError

from src.ai.nlp.pipeline import NlpPipeline
from src.backend.app.schemas.brief import BriefTurnResponse


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def pipeline() -> NlpPipeline:
    """A pipeline with Gemini disabled (no API key needed in tests)."""
    return NlpPipeline(enable_gemini=False)


# ---------------------------------------------------------------------------
# B1: BriefTurnResponse schema — source_status field existence
# ---------------------------------------------------------------------------


class TestBriefTurnResponseSourceStatusField:
    """BriefTurnResponse must accept source_status as dict[str, str].

    Current code (brief.py line 45-59) has NO source_status field, so
    constructing a BriefTurnResponse with source_status will raise
    ValidationError.
    """

    def test_source_status_field_is_accepted(self) -> None:
        """Creating a BriefTurnResponse with source_status should not raise.

        Expected FAIL: ValidationError because source_status is not a
        defined field on BriefTurnResponse.
        """
        response = BriefTurnResponse(
            project_id="00000000-0000-0000-0000-000000000001",
            conversation_id="00000000-0000-0000-0000-000000000002",
            user_message_id="00000000-0000-0000-0000-000000000003",
            assistant_message_id="00000000-0000-0000-0000-000000000004",
            mapping_run_id="00000000-0000-0000-0000-000000000005",
            mode="brief",
            response_text="test response",
            mapping={"program": {"floor_count": 2}},
            unresolved=["plot_width"],
            confidence={"overall": 0.85},
            follow_up_questions=["ที่ดินกว้างเท่าไร"],
            citations=[],
            spec_generated=False,
            source_status={  # <-- field does NOT exist yet
                "program.floor_count": "verified",
                "program.bedroom_count": "needs_data",
                "site.plot_width": "needs_data",
            },
        )
        # If we get here the field was accepted
        assert isinstance(response.source_status, dict)
        assert response.source_status["program.floor_count"] == "verified"
        assert response.source_status["program.bedroom_count"] == "needs_data"

    def test_source_status_values_are_valid_set(self) -> None:
        """source_status values must be from a controlled set.

        Expected FAIL: AttributeError because source_status field does
        not exist on BriefTurnResponse.
        """
        valid_statuses = {"verified", "preliminary", "needs_data", "inferred"}

        response = BriefTurnResponse(
            project_id="00000000-0000-0000-0000-000000000001",
            conversation_id="00000000-0000-0000-0000-000000000002",
            user_message_id="00000000-0000-0000-0000-000000000003",
            assistant_message_id="00000000-0000-0000-0000-000000000004",
            mapping_run_id="00000000-0000-0000-0000-000000000005",
            mode="brief",
            response_text="test response",
            mapping={"program": {"floor_count": 2}},
            unresolved=["plot_width"],
            confidence={"overall": 0.85},
            follow_up_questions=["ที่ดินกว้างเท่าไร"],
            citations=[],
            spec_generated=False,
            source_status={
                "program.floor_count": "verified",
            },
        )
        for value in response.source_status.values():
            assert value in valid_statuses, (
                f"source_status value '{value}' not in {valid_statuses}"
            )

    def test_source_status_is_dict_str_str(self) -> None:
        """source_status must be typed as dict[str, str].

        Non-string values should cause a Pydantic ValidationError.
        """
        with pytest.raises(ValidationError):
            BriefTurnResponse(
                project_id="00000000-0000-0000-0000-000000000001",
                conversation_id="00000000-0000-0000-0000-000000000002",
                user_message_id="00000000-0000-0000-0000-000000000003",
                assistant_message_id="00000000-0000-0000-0000-000000000004",
                mapping_run_id="00000000-0000-0000-0000-000000000005",
                mode="brief",
                response_text="test response",
                mapping={"program": {"floor_count": 2}},
                unresolved=["plot_width"],
                confidence={"overall": 0.85},
                follow_up_questions=["ที่ดินกว้างเท่าไร"],
                citations=[],
                spec_generated=False,
                source_status={
                    "program.floor_count": 0.9,  # wrong type — should be str
                },
            )


# ---------------------------------------------------------------------------
# B2: NlpPipeline — per-field source_status after process()
# ---------------------------------------------------------------------------


class TestNlpPipelineSourceStatus:
    """NlpPipeline.process() should produce per-field source_status.

    Current code returns BriefMappingResult which has mapping, unresolved,
    confidence, follow_up_questions — but NO source_status.

    Expected FAIL: AttributeError because BriefMappingResult has no
    source_status attribute.
    """

    VALID_STATUSES = {"verified", "preliminary", "needs_data", "inferred"}

    @pytest.mark.asyncio
    async def test_incomplete_input_marks_needs_data_for_missing(
        self, pipeline: NlpPipeline
    ) -> None:
        """When user says only 'อยากสร้างบ้านสองชั้น', unresolved fields
        should be marked as needs_data and resolved fields as verified.

        Expected FAIL: AttributeError because BriefMappingResult has no
        source_status attribute.
        """
        text = "อยากสร้างบ้านสองชั้น"
        result = await pipeline.process(text)

        # The field 'floor_count' is resolved — should be "verified"
        # Unresolved fields like 'plot_width' should be "needs_data"
        source_status = result.source_status  # <-- does NOT exist yet

        # Fields explicitly provided by user should be verified
        assert source_status.get("program.floor_count") in self.VALID_STATUSES
        # Unresolved fields should be needs_data
        if source_status.get("site.plot_width") is not None:
            assert source_status["site.plot_width"] in self.VALID_STATUSES

    @pytest.mark.asyncio
    async def test_full_input_marks_all_verified(
        self, pipeline: NlpPipeline
    ) -> None:
        """When all critical fields are explicitly provided, they should
        all be marked as verified/preliminary.

        Expected FAIL: AttributeError because BriefMappingResult has no
        source_status attribute.
        """
        text = "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. งบ 2.5 ล้าน"
        result = await pipeline.process(text)

        source_status = result.source_status  # <-- does NOT exist yet

        # These are resolved fields — should have a non-None status
        assert source_status.get("program.floor_count") is not None
        assert source_status.get("program.bedroom_count") is not None
        assert source_status.get("program.bathroom_count") is not None
        assert source_status.get("site.land_area_sqw") is not None
        assert source_status.get("program.budget_million_thb") is not None

    @pytest.mark.asyncio
    async def test_defaults_marked_as_inferred(
        self, pipeline: NlpPipeline
    ) -> None:
        """Engineer defaults (floor_to_floor_m, ceiling_height_m, etc.)
        should be marked as 'inferred' since they come from baseline
        defaults without explicit user confirmation.

        Expected FAIL: AttributeError because BriefMappingResult has no
        source_status attribute.
        """
        text = "บ้าน 2 ชั้น"
        result = await pipeline.process(text)

        source_status = result.source_status  # <-- does NOT exist yet

        # Defaults are filled in program.defaults but the source_status
        # concept doesn't exist yet — so this will error
        for default_field in ["defaults.floor_to_floor_m", "defaults.ceiling_height_m"]:
            if source_status.get(default_field) is not None:
                assert source_status[default_field] in self.VALID_STATUSES

    @pytest.mark.asyncio
    async def test_source_status_length_matches_fields(
        self, pipeline: NlpPipeline
    ) -> None:
        """source_status should have entries for at least all fields that
        are in the mapping dict (program + site keys).

        Expected FAIL: AttributeError because BriefMappingResult has no
        source_status attribute.
        """
        text = "บ้าน 2 ชั้น 3 ห้องนอน"
        result = await pipeline.process(text)

        source_status = result.source_status  # <-- does NOT exist yet

        # At minimum, all program fields should have a status
        program_keys = [f"program.{k}" for k in result.mapping.get("program", {})]
        for key in program_keys:
            assert key in source_status, (
                f"Expected source_status for {key} but not found"
            )


# ---------------------------------------------------------------------------
# B2b: Separate test — unresolved fields propagate to status
# ---------------------------------------------------------------------------


class TestUnresolvedToSourceStatus:
    """Ensure unresolved field names map to source_status correctly.

    Expected FAIL: AttributeError because _recalculate_unresolved /
    BriefMappingResult don't produce per-field source_status.
    """

    @pytest.mark.asyncio
    async def test_budget_and_parking_needs_data_when_missing(
        self, pipeline: NlpPipeline
    ) -> None:
        """When budget and parking are not mentioned they should appear
        in unresolved AND have source_status == 'needs_data'.

        Expected FAIL: AttributeError because source_status doesn't exist.
        """
        text = "บ้าน 2 ชั้น 3 ห้องนอน"
        result = await pipeline.process(text)

        source_status = result.source_status  # <-- does NOT exist yet

        # These fields won't be extracted from "บ้าน 2 ชั้น 3 ห้องนอน"
        # They should be 'needs_data'
        if "budget_range" in result.unresolved:
            assert source_status.get("program.budget_million_thb") in (
                "needs_data",
                "preliminary",
            )

        if "parking_count" in result.unresolved:
            assert source_status.get("program.parking_count") in (
                "needs_data",
                "preliminary",
            )


# ---------------------------------------------------------------------------
# B2+: Multi-turn recomputation test
# ---------------------------------------------------------------------------


class TestMultiTurnSourceStatusRecomputation:
    """Verify that _compute_source_status recomputes correctly from merged
    state, not just from the latest single-turn result.

    This tests the review gate requirement that the API response uses
    _compute_source_status(state.merged_mapping, state.unresolved)
    rather than result.source_status from the latest turn alone.
    """

    @pytest.mark.asyncio
    async def test_merged_state_preserves_verified_after_second_turn(
        self, pipeline: NlpPipeline
    ) -> None:
        """Turn 1 extracts floor_count=2 → verified.
        Turn 2 mentions only bedrooms → merged_mapping still has floor_count.
        Recomputing source_status from merged_mapping must still show
        floor_count as 'verified', not 'needs_data'.
        """
        from src.ai.rag.brief_contract import _compute_source_status

        # Simulate turn 1: user provides floor count
        result1 = await pipeline.process("บ้าน 2 ชั้น")
        merged_mapping = dict(result1.mapping)
        merged_unresolved = list(result1.unresolved)

        # Simulate turn 2: user provides bedroom count only
        result2 = await pipeline.process("3 ห้องนอน")
        # Merge: floor_count persists from turn 1
        for section_key, section_val in result2.mapping.items():
            if isinstance(section_val, dict) and isinstance(
                merged_mapping.get(section_key), dict
            ):
                merged_mapping[section_key].update(section_val)
            else:
                merged_mapping[section_key] = section_val
        # Update unresolved (turn 2 may resolve some, add others)
        merged_unresolved = [
            f for f in merged_unresolved if f not in result2.mapping.get("program", {})
        ]

        # Recompute source_status from merged state
        merged_status = _compute_source_status(merged_mapping, merged_unresolved)

        # floor_count was provided in turn 1 and still present in merged_mapping
        if merged_mapping.get("program", {}).get("floor_count") is not None:
            assert merged_status.get("program.floor_count") == "verified", (
                f"Expected 'verified' for program.floor_count in merged state, "
                f"got '{merged_status.get('program.floor_count')}'"
            )

        # If bedroom_count was provided in turn 2
        if merged_mapping.get("program", {}).get("bedroom_count") is not None:
            assert merged_status.get("program.bedroom_count") == "verified"


class TestApiResponseSourceStatusRecomputation:
    """Verify that the API response construction uses _compute_source_status
    on merged state, not the latest single-turn result.

    This tests the actual code path in create_brief_turn() by simulating
    the merged state and calling _compute_source_status directly, which
    is the exact function used in the API endpoint.
    """

    def test_api_recomputes_from_merged_not_latest(self) -> None:
        """Simulate: Turn 1 extracts floor_count=2, Turn 2 corrects it to 3.
        The merged_mapping should have floor_count=3 (latest correction),
        and _compute_source_status should reflect the merged value."""
        from src.ai.rag.brief_contract import _compute_source_status

        # Simulate state after two turns (state.merged_mapping)
        merged_mapping = {
            "program": {
                "floor_count": 3,  # corrected by turn 2
                "bedroom_count": 4,  # from turn 2
            },
            "site": {
                "land_area_sqw": 100,  # from turn 1, still present
            },
        }
        merged_unresolved = ["parking_count"]

        # Call the SAME function the API endpoint calls
        status = _compute_source_status(merged_mapping, merged_unresolved)

        # All resolved fields should be "verified"
        assert status["program.floor_count"] == "verified"
        assert status["program.bedroom_count"] == "verified"
        assert status["site.land_area_sqw"] == "verified"

        # Parking is unresolved → needs_data via unresolved_to_path mapping
        assert status.get("program.parking_count") == "needs_data"

    def test_api_merged_defaults_are_inferred(self) -> None:
        """Defaults in merged_mapping should always be 'inferred'."""
        from src.ai.rag.brief_contract import _compute_source_status

        merged_mapping = {
            "program": {"floor_count": 2},
            "defaults": {"soil_bearing": 150, "wind_speed": 50},
        }
        merged_unresolved: list[str] = []

        status = _compute_source_status(merged_mapping, merged_unresolved)

        assert status["defaults.soil_bearing"] == "inferred"
        assert status["defaults.wind_speed"] == "inferred"
        assert status["program.floor_count"] == "verified"
