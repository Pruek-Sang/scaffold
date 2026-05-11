"""Unit tests for ConversationState — pure Python, no DB required."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from src.ai.nlp.conversation_state import (
    ConversationState,
    create_initial_state,
    state_from_mapping_run,
    state_to_mapping_json,
)
from src.ai.rag.brief_contract import BriefMappingResult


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
def project_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def conversation_id() -> uuid.UUID:
    return uuid.uuid4()


def make_result(
    mode: str = "brief",
    mapping: dict[str, Any] | None = None,
    unresolved: list[str] | None = None,
    confidence: dict[str, float] | None = None,
    follow_up: list[str] | None = None,
) -> BriefMappingResult:
    """Helper to build a BriefMappingResult with defaults for missing keys."""
    return BriefMappingResult(
        mode=mode,
        mapping=mapping or {"program": {}, "site": {}, "catalog": {}},
        unresolved=unresolved or [],
        confidence=confidence or {"overall": 0.9},
        follow_up_questions=follow_up or [],
    )


# ---------------------------------------------------------------------------
# Tests: create_initial_state
# ---------------------------------------------------------------------------


class TestCreateInitialState:
    def test_creates_empty_state(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        assert state.project_id == project_id
        assert state.conversation_id is None
        assert state.merged_mapping["program"]["floor_count"] is None
        assert state.merged_mapping["site"]["land_area_sqw"] is None
        assert state.merged_mapping["catalog"] == {}
        assert state.unresolved == []
        assert state.confidence == {}
        assert state.turn_count == 0
        assert state.is_ready is False


# ---------------------------------------------------------------------------
# Tests: merge_turn
# ---------------------------------------------------------------------------


class TestMergeTurn:
    def test_merge_turn_fills_missing_fields(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        # First turn provides floor_count and land_area_sqw
        result = make_result(
            mapping={
                "program": {"floor_count": 2, "bedroom_count": 3},
                "site": {"land_area_sqw": 50},
                "catalog": {},
            },
            unresolved=["plot_width", "plot_depth"],
            confidence={"overall": 0.9, "program": 0.9},
        )

        state.merge_turn(result)

        assert state.merged_mapping["program"]["floor_count"] == 2
        assert state.merged_mapping["program"]["bedroom_count"] == 3
        assert state.merged_mapping["site"]["land_area_sqw"] == 50
        assert state.turn_count == 1

    def test_merge_turn_does_not_override_existing(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        # First turn sets floor_count=2
        result1 = make_result(
            mapping={
                "program": {"floor_count": 2, "bedroom_count": 3},
                "site": {},
                "catalog": {},
            },
        )
        state.merge_turn(result1)

        # Second turn tries to set floor_count=3 — should NOT override
        result2 = make_result(
            mapping={
                "program": {"floor_count": 3},
                "site": {},
                "catalog": {},
            },
        )
        state.merge_turn(result2)

        # First-wins: floor_count is still 2
        assert state.merged_mapping["program"]["floor_count"] == 2
        # But new fields from turn 2 should be added
        # (no new ones in this case)
        assert state.turn_count == 2

    def test_merge_turn_only_overwrites_none(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        # First turn sets floor_count=2, leaves bedroom_count=None
        result1 = make_result(
            mapping={
                "program": {"floor_count": 2, "bedroom_count": None},
                "site": {},
                "catalog": {},
            },
        )
        state.merge_turn(result1)

        # Second turn provides bedroom_count — should fill
        result2 = make_result(
            mapping={
                "program": {"bedroom_count": 4, "bathroom_count": 2},
                "site": {},
                "catalog": {},
            },
        )
        state.merge_turn(result2)

        assert state.merged_mapping["program"]["floor_count"] == 2  # first-wins
        assert state.merged_mapping["program"]["bedroom_count"] == 4  # filled from None
        assert state.merged_mapping["program"]["bathroom_count"] == 2  # new field

    def test_merge_turn_recalculates_is_ready(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        # Turn 1: partial
        result1 = make_result(
            mapping={
                "program": {"occupant_count": 4},
                "site": {},
                "catalog": {},
            },
        )
        state.merge_turn(result1)
        assert state.is_ready is False

        # Turn 2: fills remaining critical fields
        result2 = make_result(
            mapping={
                "program": {},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {},
            },
        )
        state.merge_turn(result2)
        assert state.is_ready is True

    def test_merge_turn_confidence_updates(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result1 = make_result(
            mapping={"program": {"floor_count": 2}, "site": {}, "catalog": {}},
            confidence={"overall": 0.9, "program": 0.9},
        )
        state.merge_turn(result1)

        assert state.confidence["overall"] == 0.9
        assert state.confidence["program"] == 0.9

        # Second turn with different confidence — first-wins
        result2 = make_result(
            mapping={"program": {}, "site": {"land_area_sqw": 50}, "catalog": {}},
            confidence={"overall": 0.5},
        )
        state.merge_turn(result2)

        # overall was already set, but land_area_sqw not in confidence yet
        # Actually _recalculate is done on unresolved merge only, not per-field confidence
        assert state.confidence["overall"] == 0.9  # first-wins


# ---------------------------------------------------------------------------
# Tests: is_ready
# ---------------------------------------------------------------------------


class TestIsReady:
    def test_is_ready_true_with_all_critical(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"occupant_count": 4},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {},
            },
        )
        state.merge_turn(result)
        assert state.is_ready is True

    def test_is_ready_false_without_land_area(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"occupant_count": 4},
                "site": {"front_orientation": "east"},
                "catalog": {},
            },
        )
        state.merge_turn(result)
        assert state.is_ready is False

    def test_is_ready_false_without_occupant_count(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {},
            },
        )
        state.merge_turn(result)
        assert state.is_ready is False

    def test_is_ready_false_without_front_orientation(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"occupant_count": 4},
                "site": {"land_area_sqw": 60},
                "catalog": {},
            },
        )
        state.merge_turn(result)
        assert state.is_ready is False

    def test_is_ready_false_empty_state(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)
        assert state.is_ready is False


# ---------------------------------------------------------------------------
# Tests: to_brief_result
# ---------------------------------------------------------------------------


class TestToBriefResult:
    def test_to_brief_result_roundtrip(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {"style_profile": "tropical_modern_thai"},
            },
            unresolved=["plot_width", "plot_depth"],
            confidence={"overall": 0.9, "program": 0.9},
        )
        state.merge_turn(result)

        # Roundtrip
        roundtrip = state.to_brief_result()

        assert roundtrip.mode == "brief"
        assert roundtrip.mapping["program"]["floor_count"] == 2
        assert roundtrip.mapping["program"]["occupant_count"] == 4
        assert roundtrip.mapping["site"]["land_area_sqw"] == 60
        assert roundtrip.mapping["site"]["front_orientation"] == "east"
        assert roundtrip.mapping["catalog"]["style_profile"] == "tropical_modern_thai"
        assert roundtrip.confidence["overall"] == 0.9

    def test_to_brief_result_follow_up_generated(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"floor_count": 2},
                "site": {},
                "catalog": {},
            },
            unresolved=["plot_width", "plot_depth", "land_area_sqw"],
            confidence={"overall": 0.9},
        )
        state.merge_turn(result)
        roundtrip = state.to_brief_result()

        # Follow-up questions should be generated from unresolved fields
        assert len(roundtrip.follow_up_questions) > 0


# ---------------------------------------------------------------------------
# Tests: state_to_mapping_json / state_from_mapping_run roundtrip
# ---------------------------------------------------------------------------


class TestMappingJsonRoundtrip:
    def test_roundtrip_preserves_all_state(self, project_id: uuid.UUID) -> None:
        original_state = create_initial_state(project_id)

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {},
            },
            unresolved=["plot_width", "plot_depth"],
            confidence={"overall": 0.9},
        )
        original_state.merge_turn(result)
        original_state.conversation_id = uuid.uuid4()

        # Serialize
        mapping_json = state_to_mapping_json(original_state)
        assert "__conversation_state" in mapping_json
        assert mapping_json["__conversation_state"]["turn_count"] == 1
        assert mapping_json["__conversation_state"]["is_ready"] is True

        # Deserialize via a mock run
        mock = type("MockRun", (), {"project_id": original_state.project_id,
                                     "mapping_json": mapping_json})()

        restored = state_from_mapping_run(mock)

        assert restored.project_id == original_state.project_id
        assert restored.merged_mapping["program"]["floor_count"] == 2
        assert restored.merged_mapping["program"]["occupant_count"] == 4
        assert restored.merged_mapping["site"]["land_area_sqw"] == 60
        assert restored.merged_mapping["site"]["front_orientation"] == "east"
        assert restored.turn_count == 1
        assert restored.is_ready is True

    def test_roundtrip_empty_state(self, project_id: uuid.UUID) -> None:
        original = create_initial_state(project_id)

        mapping_json = state_to_mapping_json(original)
        assert mapping_json["__conversation_state"]["turn_count"] == 0
        assert mapping_json["__conversation_state"]["is_ready"] is False

        mock = type("MockRun", (), {"project_id": original.project_id,
                                     "mapping_json": mapping_json})()

        restored = state_from_mapping_run(mock)
        assert restored.turn_count == 0
        assert restored.is_ready is False
        assert all(restored.merged_mapping["program"][k] is None for k in
                   ("floor_count", "bedroom_count", "bathroom_count",
                    "occupant_count", "parking_count", "budget_million_thb"))

    def test_state_from_mapping_run_handles_missing_state_key(self, project_id: uuid.UUID) -> None:
        """If __conversation_state is missing, should create fresh state from mapping fields."""
        mapping_json: dict[str, Any] = {
            "program": {"floor_count": 2},
            "site": {"land_area_sqw": 50},
            "catalog": {},
        }

        mock = type("MockRun", (), {"project_id": project_id,
                                     "mapping_json": mapping_json})()

        restored = state_from_mapping_run(mock)
        assert restored.merged_mapping["program"]["floor_count"] == 2
        assert restored.merged_mapping["site"]["land_area_sqw"] == 50
        # turn_count defaults to 1 since there's mapping data
        assert restored.turn_count == 1
