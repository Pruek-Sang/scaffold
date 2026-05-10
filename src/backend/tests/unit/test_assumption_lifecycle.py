"""
Unit tests for assumption state machine transitions.

Tests the pure-logic functions in :mod:`app.services.spec_lifecycle`:
  - ``validate_transition(current, target)`` — raises ValueError on invalid
  - ``is_terminal(status)`` — returns True only for SIGNED

No database access is required for these tests.
"""

from __future__ import annotations

import pytest

from app.services.spec_lifecycle import (
    ALLOWED_TRANSITIONS,
    AssumptionStatus,
    is_terminal,
    validate_transition,
)


# ── Valid transitions ────────────────────────────────────────────────


class TestValidTransitions:
    """Every entry in ALLOWED_TRANSITIONS must pass validation."""

    @pytest.mark.parametrize(
        "current, target",
        [
            (AssumptionStatus.UNKNOWN, AssumptionStatus.DEFAULT),
            (AssumptionStatus.UNKNOWN, AssumptionStatus.CONFIRMED),
            (AssumptionStatus.DEFAULT, AssumptionStatus.CONFIRMED),
            (AssumptionStatus.CONFIRMED, AssumptionStatus.ENGINEER_ONLY),
            (AssumptionStatus.CONFIRMED, AssumptionStatus.SIGNED),
            (AssumptionStatus.ENGINEER_ONLY, AssumptionStatus.SIGNED),
        ],
    )
    def test_valid_transition(self, current: AssumptionStatus, target: AssumptionStatus) -> None:
        """Valid transitions should not raise."""
        validate_transition(current.value, target.value)

    def test_valid_transition_uses_raw_strings(self) -> None:
        """Calling with plain strings works identically to enums."""
        validate_transition("unknown", "default")
        validate_transition("unknown", "confirmed")
        validate_transition("default", "confirmed")
        validate_transition("confirmed", "engineer_only")
        validate_transition("confirmed", "signed")
        validate_transition("engineer_only", "signed")


# ── Invalid transitions ──────────────────────────────────────────────


class TestInvalidTransitions:
    """Transitions not in ALLOWED_TRANSITIONS must raise ValueError."""

    def test_signed_to_anything(self) -> None:
        """SIGNED is terminal — no outgoing transitions allowed."""
        for target in AssumptionStatus:
            with pytest.raises(ValueError, match="terminal state"):
                validate_transition("signed", target.value)

    def test_unknown_to_engineer_only(self) -> None:
        """Cannot skip directly from unknown to engineer_only."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("unknown", "engineer_only")

    def test_unknown_to_signed(self) -> None:
        """Cannot skip directly from unknown to signed."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("unknown", "signed")

    def test_default_to_unknown(self) -> None:
        """Cannot go backwards from default to unknown."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("default", "unknown")

    def test_default_to_engineer_only(self) -> None:
        """Cannot skip from default directly to engineer_only."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("default", "engineer_only")

    def test_default_to_signed(self) -> None:
        """Cannot skip from default directly to signed."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("default", "signed")

    def test_confirmed_to_unknown(self) -> None:
        """Cannot go backwards from confirmed to unknown."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("confirmed", "unknown")

    def test_confirmed_to_default(self) -> None:
        """Cannot go backwards from confirmed to default."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("confirmed", "default")

    def test_engineer_only_to_confirmed(self) -> None:
        """Cannot go backwards from engineer_only to confirmed."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("engineer_only", "confirmed")

    def test_engineer_only_to_unknown(self) -> None:
        """Cannot go backwards from engineer_only to unknown."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("engineer_only", "unknown")

    def test_engineer_only_to_default(self) -> None:
        """Cannot go backwards from engineer_only to default."""
        with pytest.raises(ValueError, match="not allowed"):
            validate_transition("engineer_only", "default")


# ── Invalid status strings ───────────────────────────────────────────


class TestInvalidStatusStrings:
    """Non-existent status values should raise ValueError."""

    def test_invalid_current_status(self) -> None:
        """Bogus current status raises ValueError."""
        with pytest.raises(ValueError, match="Invalid current status"):
            validate_transition("nonexistent", "confirmed")

    def test_invalid_target_status(self) -> None:
        """Bogus target status raises ValueError."""
        with pytest.raises(ValueError, match="Invalid target status"):
            validate_transition("unknown", "bogus")

    def test_empty_current_status(self) -> None:
        """Empty current status raises ValueError."""
        with pytest.raises(ValueError, match="Invalid current status"):
            validate_transition("", "confirmed")

    def test_empty_target_status(self) -> None:
        """Empty target status raises ValueError."""
        with pytest.raises(ValueError, match="Invalid target status"):
            validate_transition("unknown", "")


# ── Terminal state ───────────────────────────────────────────────────


class TestTerminalState:
    """SIGNED is the only terminal state."""

    def test_signed_is_terminal(self) -> None:
        """SIGNED should be recognised as terminal."""
        assert is_terminal("signed") is True

    def test_unknown_is_not_terminal(self) -> None:
        """unknown should not be terminal."""
        assert is_terminal("unknown") is False

    def test_default_is_not_terminal(self) -> None:
        """default should not be terminal."""
        assert is_terminal("default") is False

    def test_confirmed_is_not_terminal(self) -> None:
        """confirmed should not be terminal."""
        assert is_terminal("confirmed") is False

    def test_engineer_only_is_not_terminal(self) -> None:
        """engineer_only should not be terminal."""
        assert is_terminal("engineer_only") is False

    def test_invalid_status_is_not_terminal(self) -> None:
        """Bogus status returns False (does not raise)."""
        assert is_terminal("nonexistent") is False


# ── ALLOWED_TRANSITIONS structural integrity ─────────────────────────


class TestTransitionStructure:
    """Structural invariants of the transition table."""

    def test_all_statuses_have_entry(self) -> None:
        """Every AssumptionStatus must appear as a key in ALLOWED_TRANSITIONS."""
        for status in AssumptionStatus:
            assert status in ALLOWED_TRANSITIONS, (
                f"Missing transition entry for {status}"
            )

    def test_signed_has_no_outgoing(self) -> None:
        """SIGNED's outgoing set must be empty (terminal)."""
        assert ALLOWED_TRANSITIONS[AssumptionStatus.SIGNED] == set()

    def test_no_self_transitions(self) -> None:
        """No status should allow a transition to itself."""
        for from_status, targets in ALLOWED_TRANSITIONS.items():
            assert from_status not in targets, (
                f"Self-transition not allowed for {from_status}"
            )

    def test_all_targets_are_valid_statuses(self) -> None:
        """Every target in ALLOWED_TRANSITIONS must be a valid AssumptionStatus."""
        for targets in ALLOWED_TRANSITIONS.values():
            for target in targets:
                assert isinstance(target, AssumptionStatus)
