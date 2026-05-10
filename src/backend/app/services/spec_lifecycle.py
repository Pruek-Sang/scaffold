"""
Assumption lifecycle state machine and transition validation.

Defines the allowed state transitions for the Assumption status field
and provides validation helpers used by the assumption service layer.

Transition diagram (from 08B-RESEARCH.md section 2.2)::

    UNKNOWN ──→ DEFAULT    (System applies default value)
    UNKNOWN ──→ CONFIRMED  (User confirms directly)
    DEFAULT ──→ CONFIRMED  (User accepts the default)
    CONFIRMED ──→ ENGINEER_ONLY  (Engineer marks field as engineer-only)
    CONFIRMED ──→ SIGNED   (Engineer signs off — Phase 18)
    ENGINEER_ONLY ──→ SIGNED  (Engineer signs off — Phase 18)

    SIGNED is the only terminal state.
    ENGINEER_ONLY is NOT terminal — ENGINEER_ONLY → SIGNED is allowed.
"""

from __future__ import annotations

from enum import Enum


class AssumptionStatus(str, Enum):
    """Valid assumption lifecycle states.

    Values match the database VARCHAR(20) ``status`` column on the
    ``bim.assumptions`` table.
    """

    UNKNOWN = "unknown"
    DEFAULT = "default"
    CONFIRMED = "confirmed"
    ENGINEER_ONLY = "engineer_only"
    SIGNED = "signed"


# ── Transition table ─────────────────────────────────────────────────────
# {from_state: {to_state1, to_state2, ...}}
ALLOWED_TRANSITIONS: dict[AssumptionStatus, set[AssumptionStatus]] = {
    AssumptionStatus.UNKNOWN: {AssumptionStatus.DEFAULT, AssumptionStatus.CONFIRMED},
    AssumptionStatus.DEFAULT: {AssumptionStatus.CONFIRMED},
    AssumptionStatus.CONFIRMED: {AssumptionStatus.ENGINEER_ONLY, AssumptionStatus.SIGNED},
    AssumptionStatus.ENGINEER_ONLY: {AssumptionStatus.SIGNED},
    AssumptionStatus.SIGNED: set(),  # terminal — no outgoing transitions
}

TERMINAL_STATES: frozenset[AssumptionStatus] = frozenset(
    {AssumptionStatus.SIGNED}
)


# ── Helpers ──────────────────────────────────────────────────────────────


def validate_transition(current: str, target: str) -> None:
    """Validate an assumption status transition.

    Args:
        current: The current status string (e.g. ``"unknown"``).
        target:  The desired target status string.

    Raises:
        ValueError: If the transition is not allowed (invalid source state,
                    invalid target state, or the transition is not in the
                    allowed graph).
    """
    try:
        current_enum = AssumptionStatus(current)
    except ValueError:
        raise ValueError(
            f"Invalid current status: '{current}'. "
            f"Must be one of: {', '.join(s.value for s in AssumptionStatus)}"
        )

    try:
        target_enum = AssumptionStatus(target)
    except ValueError:
        raise ValueError(
            f"Invalid target status: '{target}'. "
            f"Must be one of: {', '.join(s.value for s in AssumptionStatus)}"
        )

    allowed = ALLOWED_TRANSITIONS.get(current_enum, set())
    if target_enum not in allowed:
        if current_enum in TERMINAL_STATES:
            raise ValueError(
                f"Cannot transition from '{current}' — it is a terminal state. "
                f"No further transitions allowed."
            )
        raise ValueError(
            f"Transition from '{current}' to '{target}' is not allowed. "
            f"Allowed targets from '{current}': "
            f"{', '.join(s.value for s in allowed) if allowed else '<none>'}"
        )


def is_terminal(status: str) -> bool:
    """Check if a status is terminal (no further transitions allowed).

    Args:
        status: The status string to check.

    Returns:
        ``True`` if the status is SIGNED (the only terminal state).
    """
    try:
        return AssumptionStatus(status) in TERMINAL_STATES
    except ValueError:
        return False
