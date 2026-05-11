"""Multi-turn conversation state for the brief NLP pipeline.

Accumulates extracted fields across multiple conversation turns.
Each turn produces a ``BriefMappingResult``; this module merges them
together using a "first-wins" strategy (previously confirmed values
are never overridden by later turns).

State is persisted inside the ``mapping_run.mapping_json`` under a
``"__conversation_state"`` key, so it survives across API calls.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field
from typing import Any

from src.ai.rag.brief_contract import BriefMappingResult


# ===================================================================
# Critical fields that determine is_ready
# ===================================================================
_CRITICAL_READY_FIELDS: list[tuple[str, str]] = [
    ("site", "land_area_sqw"),
    ("program", "occupant_count"),
    ("site", "front_orientation"),
]

# Fields that the user can provide in a turn (merged sections)
_MERGE_SECTIONS: list[str] = ["program", "site", "catalog"]


# ===================================================================
# ConversationState dataclass
# ===================================================================


@dataclass
class ConversationState:
    """Mutable state for a multi-turn brief conversation.

    Each turn's ``BriefMappingResult`` is merged into ``merged_mapping``
    using a first-wins strategy — once a value is set, later turns cannot
    override it.  ``unresolved`` is recalculated after each merge.

    Attributes:
        conversation_id: The DB conversation UUID (``None`` before first turn).
        project_id: The project UUID.
        merged_mapping: Accumulated mapping dict with ``program``, ``site``,
            ``catalog`` sub-dicts.
        unresolved: Currently unresolved field name list.
        confidence: Per-field confidence dict.
        turn_count: Number of turns merged so far.
        is_ready: ``True`` when all critical fields are resolved.
    """

    conversation_id: uuid.UUID | None
    project_id: uuid.UUID
    merged_mapping: dict[str, Any] = field(default_factory=lambda: _empty_mapping())
    unresolved: list[str] = field(default_factory=list)
    confidence: dict[str, float] = field(default_factory=dict)
    turn_count: int = 0
    is_ready: bool = False

    def merge_turn(self, result: BriefMappingResult) -> None:
        """Merge a new turn's ``BriefMappingResult`` into accumulated state.

        Rules:
        - User-provided values (non-``None``) from this turn fill in fields
          that are currently ``None`` in ``merged_mapping``.
        - Previously confirmed values are NOT overridden (first-wins).
        - ``unresolved`` is recalculated after merge.
        - ``is_ready`` is recalculated after merge.
        - ``turn_count`` is incremented by 1.

        Args:
            result: The ``BriefMappingResult`` from this turn's pipeline run.
        """
        self.turn_count += 1

        mapping = result.mapping

        # Merge each section using first-wins
        for section in _MERGE_SECTIONS:
            turn_section = mapping.get(section, {})
            merged_section = self.merged_mapping.setdefault(section, {})
            for key, value in turn_section.items():
                if merged_section.get(key) is None and value is not None:
                    merged_section[key] = value

        # Recalculate unresolved from the accumulated merged_mapping.
        # Using result.unresolved directly would reflect only the latest turn
        # and could allow previously resolved fields to reappear.
        from src.ai.rag.brief_contract import _unresolved_fields

        self.unresolved = _unresolved_fields(self.merged_mapping)

        # Update confidence: new turn values win only if current is missing
        for key, value in result.confidence.items():
            if key not in self.confidence:
                self.confidence[key] = value

        # Recalculate is_ready
        self.is_ready = self._check_ready()

    def to_brief_result(self) -> BriefMappingResult:
        """Convert current state back to a ``BriefMappingResult``.

        Returns:
            A frozen ``BriefMappingResult`` representing the accumulated
            state. Follow-up questions are generated from unresolved fields.
        """
        from src.ai.rag.brief_contract import _follow_up_questions, _unresolved_fields

        return BriefMappingResult(
            mode="brief",
            mapping=copy.deepcopy(self.merged_mapping),
            unresolved=list(self.unresolved),
            confidence=dict(self.confidence),
            follow_up_questions=_follow_up_questions(self.unresolved),
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _check_ready(self) -> bool:
        """Check whether all critical fields are populated.

        Returns:
            ``True`` when all fields in ``_CRITICAL_READY_FIELDS``
            have non-``None`` values in ``merged_mapping``.
        """
        for section, key in _CRITICAL_READY_FIELDS:
            section_data = self.merged_mapping.get(section, {})
            if section_data.get(key) is None:
                return False
        return True


# ===================================================================
# Module-level helpers
# ===================================================================


def _empty_mapping() -> dict[str, Any]:
    """Create an empty mapping dict with the expected sections and all sub-keys.

    Returns:
        Dict with ``program``, ``site``, ``catalog`` sub-dicts populated
        with all recognised keys initialised to ``None``.  This ensures
        ``_unresolved_fields()`` does not encounter ``KeyError``.
    """
    return {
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
    }


def create_initial_state(project_id: uuid.UUID) -> ConversationState:
    """Create a fresh ``ConversationState`` for a new conversation.

    Args:
        project_id: The project UUID.

    Returns:
        A new ``ConversationState`` with no conversation ID, empty
        mapping, and ``is_ready=False``.
    """
    return ConversationState(
        conversation_id=None,
        project_id=project_id,
        merged_mapping=_empty_mapping(),
        unresolved=[],
        confidence={},
        turn_count=0,
        is_ready=False,
    )


def state_from_mapping_run(run: object) -> ConversationState:
    """Load a ``ConversationState`` from an existing ``BriefMappingRun`` row.

    The state is embedded in ``mapping_json`` under the
    ``"__conversation_state"`` key.  If the key is missing, returns
    a fresh state for the run's project.

    Args:
        run: A ``BriefMappingRun`` ORM instance (or any object with
             ``project_id``, ``mapping_json`` attributes).

    Returns:
        A reconstructed ``ConversationState``.
    """
    from src.ai.rag.brief_contract import _unresolved_fields

    mapping_json: dict[str, Any] = getattr(run, "mapping_json", {}) or {}
    state_data: dict[str, Any] = mapping_json.get("__conversation_state", {})

    project_id: uuid.UUID = getattr(run, "project_id", uuid.UUID(int=0))

    # Extract merged mapping from the raw mapping_json (without the state key).
    # Start with the empty mapping (which has all sub-keys) then overlay any
    # stored values so we never end up with missing keys.
    merged_mapping = _empty_mapping()
    for section in _MERGE_SECTIONS:
        stored = mapping_json.get(section, {})
        base = merged_mapping.setdefault(section, {})
        for key, value in stored.items():
            base[key] = value

    unresolved = state_data.get("unresolved", [])
    if not unresolved:
        unresolved = _unresolved_fields(merged_mapping)

    confidence: dict[str, float] = state_data.get("confidence", {})
    turn_count: int = state_data.get("turn_count", 1)
    conv_id_str: str | None = state_data.get("conversation_id")
    conversation_id: uuid.UUID | None = (
        uuid.UUID(conv_id_str) if conv_id_str else None
    )

    state = ConversationState(
        conversation_id=conversation_id,
        project_id=project_id,
        merged_mapping=merged_mapping,
        unresolved=unresolved,
        confidence=confidence,
        turn_count=turn_count,
        is_ready=False,
    )
    state.is_ready = state._check_ready()
    return state


def state_to_mapping_json(state: ConversationState) -> dict[str, Any]:
    """Encode a ``ConversationState`` into a mapping_json dict for persistence.

    The state is stored under the ``"__conversation_state"`` key,
    alongside the regular mapping fields.

    Args:
        state: The conversation state to persist.

    Returns:
        A dict suitable for ``BriefMappingRun.mapping_json``.
    """
    result = copy.deepcopy(state.merged_mapping)
    result["__conversation_state"] = {
        "conversation_id": str(state.conversation_id) if state.conversation_id else None,
        "unresolved": list(state.unresolved),
        "confidence": dict(state.confidence),
        "turn_count": state.turn_count,
        "is_ready": state.is_ready,
    }
    return result
