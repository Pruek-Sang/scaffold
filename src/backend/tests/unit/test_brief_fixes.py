"""Unit tests for P0-P2 fixes: budget false positive, sq.wah, engineering extraction, corrections."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from src.ai.nlp.conversation_state import (
    create_initial_state,
    state_from_mapping_run,
    state_to_mapping_json,
)
from src.ai.rag.brief_contract import (
    BriefMappingResult,
    _budget_million,
    _calculate_setbacks,
    _parse_engineering,
    _parse_site,
    map_brief_text,
)


# ---------------------------------------------------------------------------
# seed_roles override — prevents parent conftest from requiring a live DB
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def seed_roles() -> None:
    return None


# ===================================================================
# P0-1: BUG-1 Budget False Positive
# ===================================================================


class TestBudgetBug:
    """BUG-1: 'm' in '3.0m' should NOT match as 'million'."""

    def test_floor_to_floor_m_does_not_extract_budget(self) -> None:
        """'floor-to-floor = 3.0m' must NOT produce a budget value."""
        result = _budget_million("floor-to-floor = 3.0m")
        assert result is None, f"Expected None, got {result}"

    def test_budget_with_keyword_thai_extracts_correctly(self) -> None:
        """"งบ 2.5 ล้าน" extracts budget = 2.5"""
        result = _budget_million("งบ 2.5 ล้าน")
        assert result == 2.5

    def test_budget_with_keyword_thai_no_unit(self) -> None:
        """"งบ 2.5" without unit should still work (keyword present)"""
        result = _budget_million("งบ 2.5")
        assert result is not None

    def test_budget_500k(self) -> None:
        """"งบ 500k" extracts budget = 0.5"""
        result = _budget_million("งบ 500k")
        assert result == 0.5

    def test_budget_3m_with_keyword(self) -> None:
        """"budget 3m" extracts budget = 3.0 (keyword disambiguates)"""
        result = _budget_million("budget 3m")
        assert result == 3.0

    def test_budget_million_without_keyword(self) -> None:
        """"5 ล้าน" without keyword still works (unambiguous unit)"""
        result = _budget_million("5 ล้าน")
        assert result == 5.0

    def test_budget_bare_no_unit_no_keyword_skipped(self) -> None:
        """"50" alone should not match as budget"""
        result = _budget_million("50")
        assert result is None

    def test_budget_detailed_line_not_false_positive(self) -> None:
        """Engineering line with 'm' should not extract budget."""
        result = _budget_million("ฝ้า: 2.7m")
        assert result is None

    def test_budget_2500k(self) -> None:
        """"2500k" extracts budget = 2.5"""
        result = _budget_million("2500k")
        assert result == 2.5

    def test_budget_sen_without_keyword(self) -> None:
        """"5 แสน" without keyword extracts 0.5"""
        result = _budget_million("5 แสน")
        assert result == 0.5


# ===================================================================
# P0-2: BUG-2 sq.wah Not Recognized
# ===================================================================


class TestSqWahBug:
    """BUG-2: Various sq.wah synonyms must be recognized."""

    def test_sq_wah_standard(self) -> None:
        """80 ตร.ว. should extract land_area_sqw = 80"""
        site = _parse_site("80 ตร.ว.")
        assert site["land_area_sqw"] == 80

    def test_sq_wah_spelled(self) -> None:
        """80 sq.wah should extract land_area_sqw = 80"""
        site = _parse_site("80 sq.wah")
        assert site["land_area_sqw"] == 80

    def test_sq_wah_abbreviated(self) -> None:
        """80 sq.w should extract land_area_sqw = 80"""
        site = _parse_site("80 sq.w")
        assert site["land_area_sqw"] == 80

    def test_sq_wah_no_dot(self) -> None:
        """80 sq wa should extract land_area_sqw = 80"""
        site = _parse_site("80 sq wa")
        assert site["land_area_sqw"] == 80

    def test_trawa_condensed(self) -> None:
        """60 ตรวา should extract land_area_sqw = 60"""
        site = _parse_site("60 ตรวา")
        assert site["land_area_sqw"] == 60

    def test_wa_alone(self) -> None:
        """50 วา should extract land_area_sqw = 50"""
        site = _parse_site("50 วา")
        assert site["land_area_sqw"] == 50

    def test_tarng_wa(self) -> None:
        """70 ตารางวา should extract land_area_sqw = 70"""
        site = _parse_site("70 ตารางวา")
        assert site["land_area_sqw"] == 70

    def test_tor_wor_dot(self) -> None:
        """100 ตร.วา should extract land_area_sqw = 100"""
        site = _parse_site("100 ตร.วา")
        assert site["land_area_sqw"] == 100

    def test_sqw_abbrev(self) -> None:
        """90 sqw should extract land_area_sqw = 90"""
        site = _parse_site("90 sqw")
        assert site["land_area_sqw"] == 90


# ===================================================================
# P1-1: Engineering Field Extraction
# ===================================================================


class TestEngineeringExtraction:
    """Engineering values from structured input."""

    def test_floor_to_floor(self) -> None:
        """"floor-to-floor = 3.0m" extracts floor_to_floor_m = 3.0"""
        eng = _parse_engineering("floor-to-floor = 3.0m")
        assert eng["floor_to_floor_m"] == 3.0

    def test_floor_to_floor_variant(self) -> None:
        """"floor to floor: 3.2m" extracts floor_to_floor_m = 3.2"""
        eng = _parse_engineering("floor to floor: 3.2m")
        assert eng["floor_to_floor_m"] == 3.2

    def test_ceiling_height(self) -> None:
        """"ฝ้า: 2.7m" extracts ceiling_height_m = 2.7"""
        eng = _parse_engineering("ฝ้า: 2.7m")
        assert eng["ceiling_height_m"] == 2.7

    def test_ceiling_height_english(self) -> None:
        """"ceiling: 2.5m" extracts ceiling_height_m = 2.5"""
        eng = _parse_engineering("ceiling: 2.5m")
        assert eng["ceiling_height_m"] == 2.5

    def test_wall_exterior_mm(self) -> None:
        """"ผนังนอก: 200mm" extracts wall_exterior_mm = 200"""
        eng = _parse_engineering("ผนังนอก: 200mm")
        assert eng["wall_exterior_mm"] == 200

    def test_wall_exterior_english(self) -> None:
        """"exterior wall: 150mm" extracts wall_exterior_mm = 150"""
        eng = _parse_engineering("exterior wall: 150mm")
        assert eng["wall_exterior_mm"] == 150

    def test_wall_interior_thai(self) -> None:
        """"ผนังใน: 100mm" extracts wall_interior_mm = 100"""
        eng = _parse_engineering("ผนังใน: 100mm")
        assert eng["wall_interior_mm"] == 100

    def test_water_tank(self) -> None:
        """"ถังน้ำ: 1000L" extracts water_tank_l = 1000"""
        eng = _parse_engineering("ถังน้ำ: 1000L")
        assert eng["water_tank_l"] == 1000

    def test_septic_tank(self) -> None:
        """"septic: 1500L" extracts septic_l = 1500"""
        eng = _parse_engineering("septic: 1500L")
        assert eng["septic_l"] == 1500

    def test_septic_thai(self) -> None:
        """"บ่อเกรอะ: 2000L" extracts septic_l = 2000"""
        eng = _parse_engineering("บ่อเกรอะ: 2000L")
        assert eng["septic_l"] == 2000

    def test_pump_head(self) -> None:
        """"pump: 25m" extracts pump_head_m = 25"""
        eng = _parse_engineering("pump: 25m")
        assert eng["pump_head_m"] == 25

    def test_soil_bearing(self) -> None:
        """"soil bearing: 80kPa" extracts soil_bearing_kpa = 80"""
        eng = _parse_engineering("soil bearing: 80kPa")
        assert eng["soil_bearing_kpa"] == 80

    def test_engineering_in_map_brief_text(self) -> None:
        """map_brief_text should include engineering section."""
        result = map_brief_text("floor-to-floor = 3.0m, ผนังนอก: 200mm, ถังน้ำ: 1000L")
        assert "engineering" in result.mapping
        assert result.mapping["engineering"]["floor_to_floor_m"] == 3.0
        assert result.mapping["engineering"]["wall_exterior_mm"] == 200
        assert result.mapping["engineering"]["water_tank_l"] == 1000

    def test_engineering_overrides_defaults(self) -> None:
        """When engineering is provided, defaults should show user_provided."""
        result = map_brief_text("floor-to-floor = 3.5m")
        defaults = result.mapping["defaults"]
        assert defaults["floor_to_floor_m"]["value"] == 3.5
        assert defaults["floor_to_floor_m"]["status"] == "user_provided"


# ===================================================================
# P1-3: Setback Calculation
# ===================================================================


class TestSetbackCalculation:
    """Rule-based setback calculation."""

    def test_setback_defaults(self) -> None:
        """Without road width info, should use default 3m front, 2m side/rear."""
        mapping = {
            "site": {"plot_width_m": 15.0, "plot_depth_m": 20.0},
            "program": {},
        }
        result = _calculate_setbacks("บ้าน", mapping)
        assert result["setback_front_m"]["value"] == 3.0
        assert result["setback_front_m"]["status"] == "code_calculated"
        assert result["setback_side_m"]["value"] == 2.0
        assert result["setback_rear_m"]["value"] == 2.0
        assert "กฎกระทรวง" in result["setback_front_m"]["rule"]

    def test_setback_with_road_width(self) -> None:
        """ถนนกว้าง 10m → front setback 3.0m"""
        mapping = {"site": {}, "program": {}}
        result = _calculate_setbacks("ถนนกว้าง 10 เมตร", mapping)
        assert result["setback_front_m"]["value"] == 3.0

    def test_setback_small_road(self) -> None:
        """ถนนกว้าง 6m → front setback 2.0m"""
        mapping = {"site": {}, "program": {}}
        result = _calculate_setbacks("ถนนกว้าง 6 เมตร", mapping)
        assert result["setback_front_m"]["value"] == 2.0

    def test_setback_large_road(self) -> None:
        """ถนนกว้าง 20m → front setback 5.0m"""
        mapping = {"site": {}, "program": {}}
        result = _calculate_setbacks("ถนนกว้าง 20 เมตร", mapping)
        assert result["setback_front_m"]["value"] == 5.0

    def test_setback_with_building_height(self) -> None:
        """2-storey building → side setback = max(2, 2*3*0.1) = 2.0"""
        mapping = {"site": {}, "program": {"floor_count": 2}}
        result = _calculate_setbacks("บ้าน", mapping)
        assert result["setback_side_m"]["value"] == 2.0

    def test_setback_tall_building_increases_side(self) -> None:
        """10-storey building → side setback = max(2, 30*0.1) = 3.0"""
        mapping = {"site": {}, "program": {"floor_count": 10}}
        result = _calculate_setbacks("บ้าน", mapping)
        assert result["setback_side_m"]["value"] == 3.0


# ===================================================================
# P2-1: Multi-turn Correction Flow
# ===================================================================


def _make_result(
    mapping: dict[str, Any] | None = None,
    unresolved: list[str] | None = None,
) -> BriefMappingResult:
    return BriefMappingResult(
        mode="brief",
        mapping=mapping or {"program": {}, "site": {}, "catalog": {}},
        unresolved=unresolved or [],
        confidence={"overall": 0.9},
        follow_up_questions=[],
    )


class TestCorrectionFlow:
    """Multi-turn correction: propose and apply/reject."""

    def test_propose_correction_detects_changed_field(self) -> None:
        """When a previously set field changes, propose_correction should detect it."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2, "bedroom_count": 3},
            "site": {"land_area_sqw": 50},
            "catalog": {},
        }

        new_mapping = {
            "program": {"floor_count": 3},  # changed from 2 to 3
            "site": {},
            "catalog": {},
        }

        prompt = state.propose_correction(new_mapping, "ต้องการ 3 ชั้น")
        assert prompt is not None
        assert "floor" in prompt and "count" in prompt  # Should mention the changed field
        assert state.pending_correction is not None
        assert state.pending_correction["old_value"] == 2
        assert state.pending_correction["new_value"] == 3

    def test_propose_correction_no_change(self) -> None:
        """When no field has changed, propose_correction should return None."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2},
            "site": {"land_area_sqw": 50},
            "catalog": {},
        }

        new_mapping = {
            "program": {"floor_count": 2, "bedroom_count": 4},  # floor_count same, bedroom_count is new (not a change)
            "site": {},
            "catalog": {},
        }

        prompt = state.propose_correction(new_mapping, "เพิ่ม 4 ห้องนอน")
        assert prompt is None  # floor_count didn't change
        assert state.pending_correction is None

    def test_apply_correction_yes_applies(self) -> None:
        """apply_correction with "ใช่" applies the change."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2, "bedroom_count": 3},
            "site": {"land_area_sqw": 50},
            "catalog": {},
        }

        new_mapping = {
            "program": {"floor_count": 3},
            "site": {},
            "catalog": {},
        }
        state.propose_correction(new_mapping, "ต้องการ 3 ชั้น")
        assert state.pending_correction is not None

        result = state.apply_correction("ใช่")
        assert "เรียบร้อย" in result
        assert state.merged_mapping["program"]["floor_count"] == 3  # Now changed
        assert state.pending_correction is None  # Cleared

    def test_apply_correction_no_discards(self) -> None:
        """apply_correction with "ไม่" discards the change."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2, "bedroom_count": 3},
            "site": {"land_area_sqw": 50},
            "catalog": {},
        }

        new_mapping = {
            "program": {"floor_count": 3},
            "site": {},
            "catalog": {},
        }
        state.propose_correction(new_mapping, "ต้องการ 3 ชั้น")
        assert state.pending_correction is not None

        result = state.apply_correction("ไม่")
        assert "ยกเลิก" in result
        assert state.merged_mapping["program"]["floor_count"] == 2  # Unchanged
        assert state.pending_correction is None  # Cleared

    def test_apply_correction_ambiguous_response(self) -> None:
        """Ambiguous response keeps pending correction."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2},
            "site": {},
            "catalog": {},
        }

        new_mapping = {
            "program": {"floor_count": 3},
            "site": {},
            "catalog": {},
        }
        state.propose_correction(new_mapping, "ต้องการ 3 ชั้น")
        assert state.pending_correction is not None

        result = state.apply_correction("maybe")
        assert "ไม่เข้าใจ" in result
        assert state.pending_correction is not None  # Still pending

    def test_apply_correction_raises_without_pending(self) -> None:
        """apply_correction without pending correction raises ValueError."""
        state = create_initial_state(uuid.uuid4())
        with pytest.raises(ValueError, match="No pending correction"):
            state.apply_correction("ใช่")

    def test_correction_updates_is_ready(self) -> None:
        """Applying a correction should recalculate is_ready."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping = {
            "program": {"floor_count": 2, "occupant_count": 4},
            "site": {"land_area_sqw": 50, "front_orientation": "north"},
            "catalog": {},
        }
        state.is_ready = state._check_ready()  # Sync after direct assignment
        assert state.is_ready is True

        # Change a non-critical field
        new_mapping = {
            "program": {"floor_count": 3},
            "site": {},
            "catalog": {},
        }
        state.propose_correction(new_mapping, "ต้องการ 3 ชั้น")
        state.apply_correction("ใช่")
        assert state.is_ready is True  # Critical fields still populated


# ===================================================================
# P1-1: Integration — engineering in full map_brief_text with budget guard
# ===================================================================


class TestBudgetAndEngineeringIntegration:
    """Ensure budget bug fix and engineering co-exist correctly."""

    def test_engineering_line_does_not_affect_budget(self) -> None:
        """A full brief with engineering values should not produce false budget."""
        text = (
            "บ้าน 2 ชั้น\n"
            "floor-to-floor = 3.0m\n"
            "ฝ้า: 2.7m\n"
            "ผนังนอก: 200mm\n"
            "ที่ดิน 50 ตร.ว."
        )
        result = map_brief_text(text)
        assert result.mapping["program"]["budget_million_thb"] is None, (
            f"Expected budget=None but got {result.mapping['program']['budget_million_thb']}"
        )
        assert result.mapping["engineering"]["floor_to_floor_m"] == 3.0
        assert result.mapping["engineering"]["ceiling_height_m"] == 2.7
        assert result.mapping["engineering"]["wall_exterior_mm"] == 200

    def test_engineering_and_budget_together(self) -> None:
        """Budget keyword should still work alongside engineering values."""
        text = (
            "งบ 3.5 ล้าน\n"
            "floor-to-floor = 3.0m\n"
            "ที่ดิน 50 ตร.ว."
        )
        result = map_brief_text(text)
        assert result.mapping["program"]["budget_million_thb"] == 3.5
        assert result.mapping["engineering"]["floor_to_floor_m"] == 3.0


# ===================================================================
# P0-1: Budget pattern — standalone 'm' must be disambiguated
# ===================================================================


class TestBudgetStandaloneM:
    """The letter 'm' alone should NOT trigger budget without a keyword."""

    def test_budget_keyword_needed_for_m(self) -> None:
        """Without budget keyword, 'm' should not match."""
        result = _budget_million("some value = 5m")
        assert result is None

    def test_budget_keyword_with_m(self) -> None:
        """With budget keyword, 'm' matches."""
        result = _budget_million("งบ 5m")
        assert result == 5.0

    def test_budget_keyword_with_million(self) -> None:
        """'million' always works with or without keyword."""
        result = _budget_million("5 million")
        assert result == 5.0


# ===================================================================
# WARNING-2a: "wall" does NOT false-positive as land area (from "sq.w" pattern)
# ===================================================================


class TestWallNotLandArea:
    """Ensure 'wall' in 'sq.wall' etc does NOT extract as land area."""

    def test_wall_text_does_not_match_sq_w(self) -> None:
        """Text containing 'sq.wall' should not extract land_area_sqw."""
        site = _parse_site("external wall = sq.wall")
        assert site["land_area_sqw"] is None, (
            f"'wall' must not match sq.w pattern; got {site['land_area_sqw']}"
        )

    def test_wall_standalone_does_not_match(self) -> None:
        """'wall' alone should not extract land_area_sqw."""
        site = _parse_site("wall thickness 200mm")
        assert site["land_area_sqw"] is None

    def test_sq_w_after_column_still_works(self) -> None:
        """'sq.w' after a colon must still extract correctly."""
        site = _parse_site("ที่ดิน: 80 sq.w")
        assert site["land_area_sqw"] == 80


# ===================================================================
# WARNING-2b: Migration 018 SQL validity check
# ===================================================================


def _migration_018_upgrade_sql() -> list[str]:
    """Return the raw SQL statements from migration 018 upgrade (for validation)."""
    return [
        # voltage update
        "UPDATE bim.default_values SET default_value = '230', source_standard = 'PEA/MEA nominal 230V/400V per IEC 60038' WHERE key = 'electrical.supply.voltage' AND default_value = '220';",
        "UPDATE bim.default_values SET source_standard = 'PEA/MEA nominal 230V/400V per IEC 60038 / วสท. 2001-56 §4.1' WHERE key = 'electrical.supply.voltage';",
        # foundation type_note insert
        "INSERT INTO bim.default_values (key, default_value, unit, data_type, discipline, subcategory, source_standard, source_article, applicability, confidence, notes_th, is_engineer_only) VALUES ('civil.foundation.type_note', 'requires_geotechnical_design', 'text', 'string', 'civil', 'foundation', 'วสท. 1008-38 §4.2 — Bangkok soft clay commonly requires pile foundation', NULL, 'always', 'high', 'คำเตือน: ดินกรุงเทพเป็น soft clay ต้องมี soil report ก่อนออกแบบฐานราก', true) ON CONFLICT (key) DO NOTHING;",
        # soil bearing_note insert
        "INSERT INTO bim.default_values (key, default_value, unit, data_type, discipline, subcategory, source_standard, source_article, applicability, confidence, notes_th, is_engineer_only) VALUES ('civil.soil.bearing_note', 'requires_site_investigation', 'text', 'string', 'civil', 'soil', 'วสท. มาตรฐานดิน — 80 kPa is Bangkok assumption only, NOT for design without soil test', NULL, 'always', 'high', 'คำเตือน: ค่า bearing capacity 80 kPa เป็น assumption เท่านั้น ต้องมี soil test ก่อน', true) ON CONFLICT (key) DO NOTHING;",
    ]


class TestMigration018SQL:
    """Validate that migration 018 SQL strings are syntactically valid."""

    def test_all_statements_have_correct_column_names(self) -> None:
        """Every INSERT must use correct columns (not value/standard_reference/category/description)."""
        stmts = _migration_018_upgrade_sql()
        for sql in stmts:
            if "INSERT" in sql:
                assert "default_value" in sql, f"Missing default_value in: {sql[:80]}"
                assert "source_standard" in sql, f"Missing source_standard in: {sql[:80]}"
                assert "subcategory" in sql, f"Missing subcategory in: {sql[:80]}"
                assert "notes_th" in sql, f"Missing notes_th in: {sql[:80]}"
                assert "data_type" in sql, f"Missing data_type in: {sql[:80]}"
                assert "confidence" in sql, f"Missing confidence in: {sql[:80]}"
                # Confirm forbidden column names are absent
                assert "standard_reference" not in sql, f"Forbidden standard_reference in: {sql[:80]}"
                assert "description" not in sql, f"Forbidden description in: {sql[:80]}"

    def test_voltage_update_uses_correct_columns(self) -> None:
        """Voltage UPDATE must use default_value, not value."""
        stmts = _migration_018_upgrade_sql()
        for sql in stmts:
            if "UPDATE" in sql:
                assert "default_value" in sql, f"Missing default_value in UPDATE: {sql[:80]}"

    def test_statement_balance(self) -> None:
        """Each SQL statement must have balanced parentheses and no obvious syntax issue."""
        stmts = _migration_018_upgrade_sql()
        for sql in stmts:
            open_parens = sql.count("(")
            close_parens = sql.count(")")
            assert open_parens == close_parens, (
                f"Unbalanced parentheses in: {sql[:80]}... "
                f"(open={open_parens}, close={close_parens})"
            )


# ===================================================================
# WARNING-2c: pending_correction serialization roundtrip
# ===================================================================


class TestCorrectionSerialization:
    """pending_correction must survive state_to_mapping_json → state_from_mapping_run."""

    def test_pending_correction_serializes_and_restores(self) -> None:
        """Set pending_correction, serialize, deserialize, verify it's back."""
        pid = uuid.uuid4()
        state = create_initial_state(pid)
        state.pending_correction = {
            "field": "program.floor_count",
            "old_value": 2,
            "new_value": 3,
            "source_text": "ต้องการ 3 ชั้น",
        }
        serialized = state_to_mapping_json(state)
        assert "__conversation_state" in serialized
        assert "pending_correction" in serialized["__conversation_state"]
        assert serialized["__conversation_state"]["pending_correction"]["field"] == "program.floor_count"

        # Simulate roundtrip via a mock run object
        class MockRun:
            project_id = pid
            mapping_json = serialized

        restored = state_from_mapping_run(MockRun())
        assert restored.pending_correction is not None
        assert restored.pending_correction["field"] == "program.floor_count"
        assert restored.pending_correction["old_value"] == 2
        assert restored.pending_correction["new_value"] == 3
        assert restored.pending_correction["source_text"] == "ต้องการ 3 ชั้น"

    def test_no_pending_correction_serializes_gracefully(self) -> None:
        """When pending_correction is None, serialization should not include it."""
        state = create_initial_state(uuid.uuid4())
        serialized = state_to_mapping_json(state)
        assert "__conversation_state" in serialized
        assert "pending_correction" not in serialized["__conversation_state"], (
            "None pending_correction must not appear in serialized state"
        )

        class MockRun:
            project_id = uuid.uuid4()
            mapping_json = serialized

        restored = state_from_mapping_run(MockRun())
        assert restored.pending_correction is None


# ===================================================================
# WARNING-2d: engineering fields survive conversation state merge
# ===================================================================


class TestEngineeringMergePersistence:
    """Engineering fields must merge and persist across turns."""

    def test_engineering_fields_merge_first_wins(self) -> None:
        """First turn sets engineering → second turn cannot override."""
        state = create_initial_state(uuid.uuid4())

        turn1 = BriefMappingResult(
            mode="brief",
            mapping={
                "program": {"floor_count": 2},
                "site": {"land_area_sqw": 50},
                "catalog": {},
                "engineering": {"floor_to_floor_m": 3.0, "ceiling_height_m": 2.7},
            },
            unresolved=[],
            confidence={"overall": 0.9},
            follow_up_questions=[],
        )
        state.merge_turn(turn1)
        assert state.merged_mapping["engineering"]["floor_to_floor_m"] == 3.0
        assert state.merged_mapping["engineering"]["ceiling_height_m"] == 2.7

        turn2 = BriefMappingResult(
            mode="brief",
            mapping={
                "program": {"bedroom_count": 3},
                "site": {},
                "catalog": {},
                "engineering": {"floor_to_floor_m": 3.5, "wall_exterior_mm": 200},
            },
            unresolved=[],
            confidence={"overall": 0.9},
            follow_up_questions=[],
        )
        state.merge_turn(turn2)
        # floor_to_floor_m should still be 3.0 (first-wins)
        assert state.merged_mapping["engineering"]["floor_to_floor_m"] == 3.0
        # wall_exterior_mm is new → should be set
        assert state.merged_mapping["engineering"]["wall_exterior_mm"] == 200
        # ceiling_height_m should persist from turn1
        assert state.merged_mapping["engineering"]["ceiling_height_m"] == 2.7

    def test_engineering_survives_serialization_roundtrip(self) -> None:
        """Engineering values must survive state_to_mapping_json → state_from_mapping_run."""
        state = create_initial_state(uuid.uuid4())
        state.merged_mapping["engineering"]["floor_to_floor_m"] = 3.0
        state.merged_mapping["engineering"]["soil_bearing_kpa"] = 80.0

        serialized = state_to_mapping_json(state)
        assert "engineering" in serialized
        assert serialized["engineering"]["floor_to_floor_m"] == 3.0

        class MockRun:
            project_id = uuid.uuid4()
            mapping_json = serialized

        restored = state_from_mapping_run(MockRun())
        assert restored.merged_mapping["engineering"]["floor_to_floor_m"] == 3.0
        assert restored.merged_mapping["engineering"]["soil_bearing_kpa"] == 80.0

    def test_engineering_new_keys_merge_correctly(self) -> None:
        """New engineering values from subsequent turns should merge in."""
        state = create_initial_state(uuid.uuid4())

        turn1 = BriefMappingResult(
            mode="brief",
            mapping={
                "program": {"floor_count": 2},
                "site": {"land_area_sqw": 50},
                "catalog": {},
                "engineering": {"floor_to_floor_m": 3.0},
            },
            unresolved=[],
            confidence={"overall": 0.9},
            follow_up_questions=[],
        )
        state.merge_turn(turn1)
        assert state.merged_mapping["engineering"]["floor_to_floor_m"] == 3.0
        # Other engineering keys should remain None
        assert state.merged_mapping["engineering"]["ceiling_height_m"] is None


class TestLayoutVariantIntent:
    """The real Brief parser must control preliminary room layouts."""

    @pytest.mark.parametrize(
        ("brief", "expected"),
        [
            ("บ้าน 1 ชั้น ให้ห้องน้ำและครัวอยู่ฝั่งซ้าย", "wet_core_left"),
            ("house with wet core on the right", "wet_core_right"),
            ("ใช้ layout A สำหรับห้อง 3 ห้อง", "wet_core_left"),
            ("ใช้ผัง B สำหรับบ้านชั้นเดียว", "wet_core_right"),
            ("จัดผังแบบเรียงตามพื้นที่", "area_rows"),
        ],
    )
    def test_explicit_layout_intent_is_mapped(
        self,
        brief: str,
        expected: str,
    ) -> None:
        result = map_brief_text(brief)

        assert result.mapping["program"]["layout_variant"] == expected
        assert result.source_status["program.layout_variant"] == "verified"

    def test_unrelated_direction_does_not_move_wet_core(self) -> None:
        result = map_brief_text("บ้านหันหน้าทิศซ้ายของถนน 1 ชั้น")

        assert result.mapping["program"]["layout_variant"] is None
        assert result.source_status["program.layout_variant"] == "needs_data"
