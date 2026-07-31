"""State-machine contract helpers for Brief Mode conversations.

The brief parser emits both user-entered values and values derived by the
system.  Conversation correction logic must not treat those classes the same:
only user-editable fields can trigger a correction prompt.  This module keeps
that taxonomy explicit and provides the short-answer resolver used by the
conversation state machine.
"""

from __future__ import annotations

from typing import Any, Literal

EngineerDecision = Literal["accepted", "declined"]

ENGINEER_CONFIRMATION_UNRESOLVED = "engineer_default_confirmation"

USER_EDITABLE_FIELDS: dict[str, frozenset[str]] = {
    "program": frozenset(
        {
            "floor_count",
            "bedroom_count",
            "bathroom_count",
            "occupant_count",
            "parking_count",
            "budget_million_thb",
            "layout_variant",
        }
    ),
    "site": frozenset(
        {
            "land_area_sqw",
            "front_orientation",
            "plot_width_m",
            "plot_depth_m",
            "north_direction",
        }
    ),
    "engineering": frozenset(
        {
            "floor_to_floor_m",
            "ceiling_height_m",
            "wall_exterior_mm",
            "wall_interior_mm",
            "water_tank_l",
            "septic_l",
            "pump_head_m",
            "soil_bearing_kpa",
        }
    ),
}

DERIVED_ALIAS_FIELDS: dict[str, frozenset[str]] = {
    "site": frozenset(
        {
            "lot_area",
            "area_sqwah",
            "lot_width",
            "lot_depth",
            "site_boundary_vertices",
        }
    ),
    "structure": frozenset(
        {
            "wall_layers",
            "wall_thickness",
            "external_wall_mm",
            "internal_wall_mm",
            "floor_thickness",
            "slab_thickness_mm",
        }
    ),
}

STATUS_SYSTEM_FIELDS: dict[str, frozenset[str]] = {
    "site": frozenset({"lot_dimension_status"}),
    "roof": frozenset({"source_status"}),
    "structure": frozenset({"source_status"}),
}

GENERATED_DEFAULT_FIELDS: dict[str, frozenset[str]] = {
    "site": frozenset(
        {
            "setback_front_m",
            "setback_side_m",
            "setback_rear_m",
            "setback_front",
            "setback_side",
            "setback_rear",
        }
    ),
    "defaults": frozenset(
        {
            "floor_to_floor_m",
            "ceiling_height_m",
            "external_wall_mm",
            "internal_wall_mm",
            "water_tank_l",
            "septic_l",
            "pump_head_m",
            "soil_bearing_kpa",
        }
    ),
}

REVIEW_DECISION_FIELDS: dict[str, frozenset[str]] = {
    "engineering": frozenset({"engineer_ack", "engineer_confirmation_status"}),
}

CORRECTION_CANDIDATE_FIELDS = USER_EDITABLE_FIELDS

AFFIRMATIVE_ACK_TOKENS = frozenset(
    {
        "\u0e43\u0e0a\u0e48",  # ใช่
        "\u0e22\u0e37\u0e19\u0e22\u0e31\u0e19",  # ยืนยัน
        "\u0e23\u0e31\u0e1a\u0e17\u0e23\u0e32\u0e1a",  # รับทราบ
        "\u0e15\u0e01\u0e25\u0e07",  # ตกลง
        "\u0e42\u0e2d\u0e40\u0e04",  # โอเค
        "\u0e44\u0e14\u0e49",  # ได้
        "yes",
        "y",
        "ok",
        "okay",
        "confirm",
        "ack",
        "acknowledge",
    }
)

NEGATIVE_ACK_TOKENS = frozenset(
    {
        "\u0e44\u0e21\u0e48",  # ไม่
        "\u0e44\u0e21\u0e48\u0e43\u0e0a\u0e48",  # ไม่ใช่
        "\u0e44\u0e21\u0e48\u0e15\u0e49\u0e2d\u0e07",  # ไม่ต้อง
        "\u0e22\u0e31\u0e07\u0e44\u0e21\u0e48",  # ยังไม่
        "\u0e1b\u0e0f\u0e34\u0e40\u0e2a\u0e18",  # ปฏิเสธ
        "no",
        "n",
        "nope",
        "decline",
        "declined",
        "reject",
        "rejected",
        "cancel",
    }
)

ENGINEER_CONTEXT_TOKENS = frozenset(
    {
        "engineer",
        "\u0e27\u0e34\u0e28\u0e27\u0e01\u0e23",  # วิศวกร
        "assumption",
        "assumptions",
        "default",
        "defaults",
        "lock",
        "\u0e22\u0e37\u0e19\u0e22\u0e31\u0e19",  # ยืนยัน
        "\u0e20\u0e32\u0e22\u0e2b\u0e25\u0e31\u0e07",  # ภายหลัง
        "\u0e17\u0e35\u0e2b\u0e25\u0e31\u0e07",  # ทีหลัง
    }
)


def is_correction_candidate(section: str, key: str) -> bool:
    """Return true only for fields the user can intentionally edit."""

    return key in CORRECTION_CANDIDATE_FIELDS.get(section, frozenset())


def classify_short_answer(user_text: str) -> EngineerDecision | None:
    """Classify a yes/no style answer without assuming its target."""

    tokens = _tokens(user_text)
    if not tokens:
        return None

    first = tokens[0]
    last = tokens[-1]
    has_negative = first in NEGATIVE_ACK_TOKENS or last in NEGATIVE_ACK_TOKENS
    has_positive = first in AFFIRMATIVE_ACK_TOKENS or last in AFFIRMATIVE_ACK_TOKENS

    if has_negative and not has_positive:
        return "declined"
    if has_positive and not has_negative:
        return "accepted"
    return None


def is_bare_short_answer(user_text: str) -> bool:
    """Return true when the turn is only a short yes/no acknowledgement."""

    tokens = _tokens(user_text)
    if not tokens or len(tokens) > 3:
        return False
    return classify_short_answer(user_text) is not None


def text_has_engineer_confirmation_context(user_text: str) -> bool:
    """Return true when text explicitly refers to engineer/default confirmation."""

    lower = user_text.lower()
    confirmation_action_token = "\u0e22\u0e37\u0e19\u0e22\u0e31\u0e19"
    return any(
        token in lower
        for token in ENGINEER_CONTEXT_TOKENS
        if token != confirmation_action_token
    )


def can_resolve_engineer_followup(unresolved: list[str], user_text: str) -> bool:
    """Decide whether a short answer can safely target the engineer follow-up.

    A bare yes/no is safe only when the engineer confirmation is the only
    unresolved item. If other fields are still open, the turn needs explicit
    engineer/default wording to avoid guessing the user's target.
    """

    if ENGINEER_CONFIRMATION_UNRESOLVED not in unresolved:
        return False
    if classify_short_answer(user_text) is None:
        return False
    unresolved_set = set(unresolved)
    if unresolved_set == {ENGINEER_CONFIRMATION_UNRESOLVED}:
        return True
    return text_has_engineer_confirmation_context(user_text)


def is_ambiguous_engineer_short_answer(unresolved: list[str], user_text: str) -> bool:
    """Return true for a bare yes/no while several unresolved fields remain."""

    return (
        ENGINEER_CONFIRMATION_UNRESOLVED in unresolved
        and len(set(unresolved)) > 1
        and is_bare_short_answer(user_text)
        and not text_has_engineer_confirmation_context(user_text)
    )


def apply_engineer_confirmation_decision(
    mapping: dict[str, Any],
    decision: EngineerDecision,
) -> None:
    """Persist a resolved engineer-default decision in the mapping."""

    engineering = mapping.setdefault("engineering", {})
    engineering["engineer_confirmation_status"] = decision
    engineering["engineer_ack"] = decision == "accepted"


def normalize_engineer_confirmation(mapping: dict[str, Any]) -> None:
    """Backfill the tri-state decision from legacy engineer_ack when possible."""

    engineering = mapping.setdefault("engineering", {})
    status = engineering.get("engineer_confirmation_status")
    if status in {"accepted", "declined"}:
        engineering["engineer_ack"] = status == "accepted"
        return
    if engineering.get("engineer_ack") is True:
        engineering["engineer_confirmation_status"] = "accepted"


def engineer_confirmation_is_resolved(engineering: dict[str, Any]) -> bool:
    """Return true when the engineer follow-up has an explicit decision."""

    status = engineering.get("engineer_confirmation_status")
    return status in {"accepted", "declined"} or engineering.get("engineer_ack") is True


def _tokens(user_text: str) -> list[str]:
    return [
        cleaned
        for token in user_text.lower().replace("?", " ").split()
        if (cleaned := _clean_response_token(token))
    ]


def _clean_response_token(token: str) -> str:
    cleaned = token.strip(" \t\r\n.,!?;:()[]{}\"'")
    for suffix in ("\u0e04\u0e48\u0e30", "\u0e04\u0e30"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned
