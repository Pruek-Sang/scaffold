"""Real parser/state/materializer predicates for explicit site consistency."""
from __future__ import annotations

from copy import deepcopy
import math
import uuid

import pytest

from app.services.brief_materialization import _derive_lot_dimensions, _site_design_intent
from src.ai.nlp.conversation_state import ConversationState, advance_turn
from src.ai.nlp.spec_compiler import SpecCompiler
from src.ai.rag.brief_contract import map_brief_text


def brief(area):
    return map_brief_text(f"one floor house 2 bedrooms 1 bathroom land {area} sq.wah width 12 m "
                          "depth 16 m facing north north aligns with front budget 2.5 million "
                          "4 people parking 1 car architecture electrical sanitary structural BOQ")


def test_explicit_area_conflict_remains_unresolved_without_rewriting_inputs():
    result = brief(50)
    original = deepcopy(result.mapping)
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(result)
    assert result.mapping == original
    assert state.merged_mapping["site"]["land_area_sqw"] == 50.
    assert state.merged_mapping["site"]["plot_width_m"] == 12.
    assert state.merged_mapping["site"]["plot_depth_m"] == 16.
    assert "site_area_consistency" in result.unresolved and "site_area_consistency" in state.unresolved
    assert state.is_ready is False
    assert any("พื้นที่" in question for question in state.to_brief_result().follow_up_questions)


def test_confirmed_area_correction_refreshes_aliases_and_preserves_declared_dimensions():
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(brief(50))
    advance_turn(state, map_brief_text("land 48 sq.wah"), "land 48 sq.wah")
    assert state.pending_correction is not None and state.pending_correction["field"] == "site.land_area_sqw"
    advance_turn(state, map_brief_text("confirm"), "confirm")
    site = state.merged_mapping["site"]
    assert state.pending_correction is None and "site_area_consistency" not in state.unresolved
    assert state.is_ready is True
    assert site["land_area_sqw"] == site["lot_area"] == site["area_sqwah"] == 48.
    assert site["plot_width_m"] == site["lot_width"] == 12.
    assert site["plot_depth_m"] == site["lot_depth"] == 16.
    compiled = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert _derive_lot_dimensions(compiled) == (12., 16., "user_provided")


def test_consistent_rectangular_input_remains_ready():
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(brief(48))
    assert state.is_ready is True and "site_area_consistency" not in state.unresolved
    assert state.merged_mapping["site"]["land_area_sqw"] == 48.


def test_conflicting_site_fields_are_not_presented_as_verified():
    result = brief(50)
    assert {key: result.source_status[f"site.{key}"] for key in (
        "land_area_sqw", "plot_width_m", "plot_depth_m")} == {
        "land_area_sqw": "needs_data", "plot_width_m": "needs_data", "plot_depth_m": "needs_data"}


@pytest.mark.parametrize("width,depth,site", [
    (10., 20., {"front_setback_m": 18., "back_setback_m": 3.}),
    (4., 10., {"side_setback_m": 2.5}),
])
def test_nonpositive_site_envelope_is_not_made_drawable_by_clamping(width, depth, site):
    before = deepcopy(site)
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
        _site_design_intent({"site": site}, width, depth)
    assert site == before


def test_default_setbacks_are_source_assumptions_not_geometry_scaled_values():
    rules = _site_design_intent({}, 6., 10.)["setback_rules"]
    assert rules == {"front_m": 3., "rear_m": 2., "left_m": 1.5, "right_m": 1.5}


def test_derived_rounded_dimensions_are_not_mislabeled_explicit_or_rejected():
    result = map_brief_text("one floor house 2 bedrooms 1 bathroom land 50 sq.wah facing north "
                            "north aligns with front 4 people parking 1 car budget 2.5 million")
    compiled = SpecCompiler([]).compile(result.mapping, result.confidence)
    width, depth, status = _derive_lot_dimensions(compiled)
    assert width > 0 and depth > 0 and status == "assumed_from_area"
    assert compiled["site"]["lot_area"]["value"] == 50.


@pytest.mark.parametrize("width,depth,area", [(1e308, 2., 50.), (10., 20., 1e308)])
def test_finite_input_overflow_does_not_create_nonfinite_error_evidence(width, depth, area):
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION") as error:
        _derive_lot_dimensions({"site": {"lot_width": width, "lot_depth": depth, "lot_area": area}})
    detail = error.value.detail
    assert detail["code"] == "NEEDS_CLARIFICATION"
    assert all(not isinstance(value, float) or math.isfinite(value) for value in detail["values"].values())
