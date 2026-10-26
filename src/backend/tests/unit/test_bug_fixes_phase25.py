"""Phase 25 post-deploy bug fixes — TDD tests written BEFORE the product fix.

Source: `src/docs/testing/manual-test/2026-05-30-brief-mode-bugs.md` (owner live
test 2026-05-30) + the verification pass findings report. These tests assert the
*intended* behaviour and must FAIL on current code, then PASS after the fix.

Anti-fake-green contract (see FINDINGS-REPORT §4.3): every test asserts a real
**value / outcome** (merged field present, `unresolved` actually empties, a
resolver removes a field), never just JSON *shape*.

Coverage
--------
Bug #1A : a correction-confirm turn must still merge the new fields it carries.
Bug #1B : follow-ups derive from accumulated state, never the sparse last turn.
Bug #2  : `north_direction` is *resolvable* (derived from orientation + alignment),
          not asked forever — while the locked design (north stays unresolved until
          explicitly provided) is preserved.
Bug #3  : `engineer_default_confirmation` is dismissible via an acknowledgement.
Bug A6  : `apply_correction` recognises the UI button strings
          ("Confirm <f> = <v>" / "Keep <f> = <v>" / "Confirm all extracted ...").
Class-guard : every field that can appear in `unresolved` has a resolver
          (kills the whole "phantom unresolved" family, not just #2/#3).

Isolation: pure Python, no DB. `seed_roles` overridden to None so the session
DB-seeding fixture never runs.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from src.ai.nlp.conversation_state import (
    advance_turn,
    create_initial_state,
)
from src.ai.rag.brief_contract import (
    BriefMappingResult,
    _follow_up_questions,
    _unresolved_fields,
    map_brief_text,
)

YES_TH = "\u0e43\u0e0a\u0e48"
NO_TH = "\u0e44\u0e21\u0e48"
EXPLICIT_ENGINEER_YES_TH = (
    "\u0e43\u0e2b\u0e49 engineer "
    "\u0e22\u0e37\u0e19\u0e22\u0e31\u0e19"
    "\u0e17\u0e35\u0e2b\u0e25\u0e31\u0e07 "
    f"{YES_TH}"
)

COMPLETE_OWNER_BRIEF = (
    "2 floor house 3 bedrooms 2 bathrooms land 48 sq.wah width 12 m "
    "depth 16 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural BOQ"
)
CONFLICTING_OWNER_BRIEF = (
    "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah width 12 m "
    "depth 16 m facing north north aligns with front budget 2.5 million "
    "4 people parking 1 car architecture electrical sanitary structural BOQ"
)
PARTIAL_OWNER_BRIEF = "2 floor house 3 bedrooms 2 bathrooms land 50 sq.wah"


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


def _make_result(mapping: dict[str, Any] | None = None) -> BriefMappingResult:
    return BriefMappingResult(
        mode="brief",
        mapping=mapping or {"program": {}, "site": {}, "catalog": {}},
        unresolved=[],
        confidence={"overall": 0.9},
        follow_up_questions=[],
    )


# ===================================================================
# Bug #1A — correction-confirm turn must still merge new fields
# ===================================================================


class TestBug1CorrectionMerge:
    def test_confirm_correction_still_merges_new_fields(self) -> None:
        state = create_initial_state(uuid.uuid4())

        # Turn 1 — baseline house (no pending correction).
        advance_turn(
            state,
            _make_result(
                {
                    "program": {"floor_count": 2, "occupant_count": 4},
                    "site": {
                        "land_area_sqw": 50,
                        "front_orientation": "north",
                        "plot_width_m": 8.0,
                        "plot_depth_m": 25.0,
                    },
                    "catalog": {},
                }
            ),
            "บ้าน 2 ชั้น ที่ดิน 50 ตร.ว. หน้ากว้าง 8 ลึก 25 ทิศเหนือ อยู่ 4 คน",
        )
        assert state.merged_mapping["site"]["plot_width_m"] == 8.0

        # Turn 2 — change plot_width (8 → 12) AND add a new field (bedroom_count).
        out2 = advance_turn(
            state,
            _make_result(
                {"program": {"bedroom_count": 3}, "site": {"plot_width_m": 12.0}, "catalog": {}}
            ),
            "หน้ากว้าง 12 เพิ่ม 3 ห้องนอน",
        )
        assert out2.correction_proposed is True
        assert state.pending_correction is not None
        assert state.merged_mapping["program"]["bedroom_count"] == 3  # new field merged in turn 2

        # Turn 3 — confirm "ใช่" AND supply one more new field (bathroom_count).
        out3 = advance_turn(
            state,
            _make_result({"program": {"bathroom_count": 2}, "site": {}, "catalog": {}}),
            "ใช่",
        )
        assert out3.correction_applied is True
        assert "เรียบร้อย" in (out3.response_override or "")
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0  # correction applied
        # BUG #1A FIX: the new field carried on the confirm turn is NOT dropped.
        assert state.merged_mapping["program"]["bathroom_count"] == 2

    def test_ambiguous_correction_discards_and_merges(self) -> None:
        """Ambiguous response to correction prompt discards the correction
        and merges the turn normally so data is not silently dropped.

        Previously ambiguous kept pending and skipped merge — this caused
        multi-turn data loss (ordering tests: plot_width, plot_depth, etc.
        were dropped because every turn after a correction was "ambiguous").
        """
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 2}, "site": {}, "catalog": {}}),
            "บ้าน 2 ชั้น",
        )
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 3}, "site": {}, "catalog": {}}),
            "เปลี่ยนเป็น 3 ชั้น",
        )
        assert state.pending_correction is not None

        out = advance_turn(
            state,
            _make_result({"program": {"bedroom_count": 9}, "site": {}, "catalog": {}}),
            "เอ่อ ไม่แน่ใจ",
        )
        assert out.correction_applied is False
        assert state.pending_correction is None  # discarded — user moved on
        assert state.merged_mapping["program"]["floor_count"] == 2  # not applied
        assert state.merged_mapping["program"].get("bedroom_count") == 9  # merged normally

    def test_reject_correction_keeps_old_value(self) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 2}, "site": {}, "catalog": {}}),
            "บ้าน 2 ชั้น",
        )
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 3}, "site": {}, "catalog": {}}),
            "เปลี่ยนเป็น 3 ชั้น",
        )
        out = advance_turn(
            state, _make_result({"program": {}, "site": {}, "catalog": {}}), "ไม่"
        )
        assert out.correction_applied is True  # resolved (discarded)
        assert state.pending_correction is None
        assert state.merged_mapping["program"]["floor_count"] == 2  # kept old


# ===================================================================
# Bug #1B — follow-ups reflect accumulated state, not the last turn
# ===================================================================


class TestBug1FollowUpSource:
    @pytest.mark.parametrize("area_sqw", [48, 50], ids=["consistent", "conflicting"])
    def test_followups_do_not_reask_answered_fields(self, area_sqw: int) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            map_brief_text(
                f"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน {area_sqw} ตร.ว. "
                "หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือ อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน"
            ),
            "full brief",
        )
        # Sparse turn that only acknowledges the engineer question.
        advance_turn(
            state, map_brief_text("ให้ engineer ยืนยันทีหลัง"), "ให้ engineer ยืนยันทีหลัง"
        )
        questions = _follow_up_questions(state.unresolved)
        expected = (["site_area_consistency"] if area_sqw == 50 else []) + ["north_direction"]
        assert state.unresolved == expected
        assert questions == _follow_up_questions(expected)
        assert "plot_width" not in state.unresolved and "plot_depth" not in state.unresolved
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 16.0
        assert state.merged_mapping["site"]["land_area_sqw"] == area_sqw
        assert all("engineer" not in q.lower() for q in questions), questions  # ack honoured


# ===================================================================
# Bug #2 — north_direction resolvable, not asked forever
# ===================================================================


class TestBug2NorthDirection:
    def test_unresolved_when_front_set_but_no_north_value(self) -> None:
        # Locked design preserved: only orientation set, no north value → still asked.
        mapping = {"site": {"front_orientation": "north"}, "program": {}, "engineering": {}}
        assert "north_direction" in _unresolved_fields(mapping)

    def test_resolved_when_north_value_present(self) -> None:
        mapping = {
            "site": {"front_orientation": "north", "north_direction": 0.0},
            "program": {},
            "engineering": {},
        }
        assert "north_direction" not in _unresolved_fields(mapping)

    def test_zero_degrees_is_a_real_value_not_missing(self) -> None:
        mapping = {
            "site": {"front_orientation": "east", "north_direction": 0.0},
            "program": {},
            "engineering": {},
        }
        assert "north_direction" not in _unresolved_fields(mapping)

    def test_map_brief_text_derives_north_from_alignment_phrase(self) -> None:
        result = map_brief_text(
            "บ้าน 2 ชั้น ที่ดิน 50 ตร.ว. ทิศเหนือตรงกับหน้าบ้าน อยู่ 4 คน"
        )
        assert result.mapping["site"].get("north_direction") is not None
        assert "north_direction" not in result.unresolved


# ===================================================================
# Bug #3 — engineer_default_confirmation dismissible
# ===================================================================


class TestBug3EngineerAck:
    def test_asked_by_default(self) -> None:
        mapping = {"site": {}, "program": {}, "engineering": {}}
        assert "engineer_default_confirmation" in _unresolved_fields(mapping)

    def test_resolved_when_acked(self) -> None:
        mapping = {
            "site": {},
            "program": {},
            "engineering": {
                "engineer_ack": True,
                "engineer_confirmation_status": "accepted",
            },
        }
        assert "engineer_default_confirmation" not in _unresolved_fields(mapping)

    def test_resolved_when_declined(self) -> None:
        mapping = {
            "site": {},
            "program": {},
            "engineering": {
                "engineer_ack": False,
                "engineer_confirmation_status": "declined",
            },
        }
        assert "engineer_default_confirmation" not in _unresolved_fields(mapping)

    def test_map_brief_text_detects_engineer_ack(self) -> None:
        result = map_brief_text(
            "บ้าน 2 ชั้น ที่ดิน 50 ตร.ว. ให้ engineer ยืนยันทีหลัง อยู่ 4 คน"
        )
        assert result.mapping["engineering"].get("engineer_ack") is True
        assert "engineer_default_confirmation" not in result.unresolved

    def test_bare_confirm_does_not_trigger_engineer_ack(self) -> None:
        result = map_brief_text("ยืนยัน")
        assert result.mapping.get("engineering", {}).get("engineer_ack") is not True

    def test_bare_yes_resolves_active_engineer_followup_without_lot_downgrade(self) -> None:
        """Regression for the live 2026-06-05 loop.

        The first turn already contains plot dimensions, so a later bare
        acknowledgement must resolve the active engineer follow-up. It must not
        propose a fake correction from user_provided -> needs_data for the
        derived lot_dimension_status alias.
        """
        state = create_initial_state(uuid.uuid4())
        prompt = (
            "บ้านพักอาศัย 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 48 ตร.ว. "
            "หน้ากว้าง 12 ม. ลึก 16 ม. หันหน้าทิศเหนือ "
            "ทิศเหนือตรงกับหน้าบ้าน งบประมาณ 2.5 ล้านบาท อยู่ 4 คน "
            "จอดรถ 1 คัน ต้องการแบบสถาปัตย์ ไฟฟ้า ประปา โครงสร้าง "
            "และเอกสาร BOQ"
        )
        advance_turn(state, map_brief_text(prompt), prompt)
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 16.0
        assert state.merged_mapping["site"]["land_area_sqw"] == 48.0
        assert state.merged_mapping["site"]["lot_dimension_status"] == "user_provided"
        assert "engineer_default_confirmation" in state.unresolved

        outcome = advance_turn(state, map_brief_text("ใช่"), "ใช่")

        assert outcome.response_override is None
        assert outcome.correction_proposed is False
        assert state.pending_correction is None
        assert state.merged_mapping["engineering"]["engineer_ack"] is True
        assert (
            state.merged_mapping["engineering"]["engineer_confirmation_status"]
            == "accepted"
        )
        assert state.merged_mapping["site"]["lot_dimension_status"] == "user_provided"
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 16.0
        assert "engineer_default_confirmation" not in state.unresolved

    def test_bare_no_resolves_active_engineer_followup_as_declined_without_lot_downgrade(self) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(state, map_brief_text(COMPLETE_OWNER_BRIEF), COMPLETE_OWNER_BRIEF)
        assert state.merged_mapping["site"]["lot_dimension_status"] == "user_provided"
        assert state.unresolved == ["engineer_default_confirmation"]

        outcome = advance_turn(state, map_brief_text(NO_TH), NO_TH)

        assert outcome.turn_intent == "engineer_confirmation_resolved"
        assert outcome.correction_proposed is False
        assert state.pending_correction is None
        assert state.merged_mapping["engineering"]["engineer_ack"] is False
        assert (
            state.merged_mapping["engineering"]["engineer_confirmation_status"]
            == "declined"
        )
        assert state.merged_mapping["site"]["lot_dimension_status"] == "user_provided"
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 16.0
        assert state.unresolved == []

    @pytest.mark.parametrize("answer", [YES_TH, NO_TH], ids=["yes", "no"])
    def test_bare_answer_never_resolves_conflicting_site_area(self, answer: str) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(state, map_brief_text(CONFLICTING_OWNER_BRIEF), CONFLICTING_OWNER_BRIEF)
        before = dict(state.merged_mapping["site"])
        assert state.unresolved == ["site_area_consistency", "engineer_default_confirmation"]

        outcome = advance_turn(state, map_brief_text(answer), answer)

        assert outcome.turn_intent == "ambiguous_followup_short_answer"
        assert outcome.response_override is not None
        assert outcome.correction_proposed is False and state.pending_correction is None
        assert state.merged_mapping["site"] == before
        assert state.merged_mapping["site"]["land_area_sqw"] == 50.0
        assert state.merged_mapping["site"]["plot_width_m"] == 12.0
        assert state.merged_mapping["site"]["plot_depth_m"] == 16.0
        assert state.merged_mapping["engineering"]["engineer_confirmation_status"] is None
        assert state.unresolved == ["site_area_consistency", "engineer_default_confirmation"]
        assert state.is_ready is False

    def test_bare_yes_with_multiple_unresolved_does_not_guess_engineer_target(self) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(state, map_brief_text(PARTIAL_OWNER_BRIEF), PARTIAL_OWNER_BRIEF)
        assert "plot_width" in state.unresolved
        assert "engineer_default_confirmation" in state.unresolved

        outcome = advance_turn(state, map_brief_text(YES_TH), YES_TH)

        assert outcome.turn_intent == "ambiguous_followup_short_answer"
        assert outcome.response_override is not None
        assert outcome.correction_proposed is False
        assert state.pending_correction is None
        assert state.merged_mapping["engineering"]["engineer_ack"] is not True
        assert state.merged_mapping["engineering"]["engineer_confirmation_status"] is None
        assert "engineer_default_confirmation" in state.unresolved
        assert "plot_width" in state.unresolved

    def test_explicit_engineer_yes_can_resolve_even_when_other_fields_remain(self) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(state, map_brief_text(PARTIAL_OWNER_BRIEF), PARTIAL_OWNER_BRIEF)
        assert "plot_width" in state.unresolved
        assert "engineer_default_confirmation" in state.unresolved

        outcome = advance_turn(
            state,
            map_brief_text(EXPLICIT_ENGINEER_YES_TH),
            EXPLICIT_ENGINEER_YES_TH,
        )

        assert outcome.correction_proposed is False
        assert state.merged_mapping["engineering"]["engineer_ack"] is True
        assert (
            state.merged_mapping["engineering"]["engineer_confirmation_status"]
            == "accepted"
        )
        assert "engineer_default_confirmation" not in state.unresolved
        assert "plot_width" in state.unresolved

    def test_sparse_turn_does_not_offer_correction_for_derived_site_status(self) -> None:
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            _make_result(
                {
                    "program": {},
                    "site": {
                        "plot_width_m": 12.0,
                        "plot_depth_m": 16.0,
                        "lot_dimension_status": "user_provided",
                    },
                    "catalog": {},
                }
            ),
            "plot dimensions",
        )

        outcome = advance_turn(
            state,
            _make_result(
                {
                    "program": {},
                    "site": {"lot_dimension_status": "needs_data"},
                    "catalog": {},
                }
            ),
            YES_TH,
        )

        assert outcome.correction_proposed is False
        assert state.pending_correction is None
        assert state.merged_mapping["site"]["lot_dimension_status"] == "user_provided"


# ===================================================================
# Bug A6 — apply_correction recognises the UI button strings
# ===================================================================


class TestBugA6CorrectionButtons:
    def _pending_state(self):
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 2}, "site": {}, "catalog": {}}),
            "บ้าน 2 ชั้น",
        )
        advance_turn(
            state,
            _make_result({"program": {"floor_count": 3}, "site": {}, "catalog": {}}),
            "เปลี่ยนเป็น 3 ชั้น",
        )
        assert state.pending_correction is not None
        return state

    def test_confirm_button_string_applies(self) -> None:
        """Frontend sends 'Confirm <field> = <value>' — must be treated as YES."""
        state = self._pending_state()
        msg = state.apply_correction("Confirm program.floor_count = 3")
        assert "เรียบร้อย" in msg
        assert state.pending_correction is None
        assert state.merged_mapping["program"]["floor_count"] == 3

    def test_keep_button_string_discards(self) -> None:
        """Frontend sends 'Keep <field> = <value>' — must be treated as NO (keep old)."""
        state = self._pending_state()
        msg = state.apply_correction("Keep program.floor_count = 2")
        assert "ยกเลิก" in msg
        assert state.pending_correction is None
        assert state.merged_mapping["program"]["floor_count"] == 2

    def test_confirm_all_button_string_applies(self) -> None:
        state = self._pending_state()
        msg = state.apply_correction("Confirm all extracted BIM parameters")
        assert "เรียบร้อย" in msg
        assert state.merged_mapping["program"]["floor_count"] == 3

    def test_existing_thai_tokens_still_work(self) -> None:
        # Regression guard for the original token path.
        state = self._pending_state()
        assert "เรียบร้อย" in state.apply_correction("ใช่")


# ===================================================================
# Class-guard — every field that can appear in `unresolved` is resolvable
# ===================================================================


class TestUnresolvedClassGuard:
    """Invariant: a fully-answered mapping yields ZERO unresolved fields.

    This kills the whole 'phantom unresolved' family (Bug #2/#3 and any future
    field added without a resolver). If someone adds a new unresolved field with
    no resolver, this test goes red.
    """

    @pytest.mark.parametrize("area_sqw", [48.0, 50.0], ids=["consistent", "conflicting"])
    def test_complete_mapping_has_no_unresolved(self, area_sqw: float) -> None:
        complete = {
            "site": {
                "plot_width_m": 12.0,
                "plot_depth_m": 16.0,
                "land_area_sqw": area_sqw,
                "front_orientation": "north",
                "north_direction": 0.0,
            },
            "program": {
                "parking_count": 1,
                "budget_million_thb": 2.5,
                "occupant_count": 4,
            },
            "engineering": {
                "engineer_ack": True,
                "engineer_confirmation_status": "accepted",
            },
        }
        assert _unresolved_fields(complete) == ([] if area_sqw == 48.0 else ["site_area_consistency"])
        assert complete["site"]["land_area_sqw"] == area_sqw
        assert (complete["site"]["plot_width_m"], complete["site"]["plot_depth_m"]) == (12.0, 16.0)

    @pytest.mark.parametrize("area_sqw", [48, 50], ids=["consistent", "conflicting"])
    def test_full_brief_text_converges_to_empty_unresolved(self, area_sqw: int) -> None:
        """North and engineer replies do not reconcile contradictory dimensions."""
        state = create_initial_state(uuid.uuid4())
        advance_turn(
            state,
            map_brief_text(
                f"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน {area_sqw} ตร.ว. "
                "หน้ากว้าง 12 ม. ลึก 16 ม. ทิศเหนือตรงกับหน้าบ้าน "
                "อยู่ 4 คน จอดรถ 1 คัน งบ 2.5 ล้าน ให้ engineer ยืนยันทีหลัง"
            ),
            "complete brief + north + engineer",
        )
        assert state.unresolved == ([] if area_sqw == 48 else ["site_area_consistency"])
        assert state.is_ready is (area_sqw == 48)
        assert state.merged_mapping["site"]["land_area_sqw"] == area_sqw
        assert (state.merged_mapping["site"]["plot_width_m"],
                state.merged_mapping["site"]["plot_depth_m"]) == (12.0, 16.0)
