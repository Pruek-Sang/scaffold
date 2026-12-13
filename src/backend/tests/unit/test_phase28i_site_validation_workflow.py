"""Real parser/state/materializer predicates for explicit site consistency."""
from __future__ import annotations

from copy import deepcopy
import math
import uuid

import pytest

from app.services.brief_materialization import _derive_lot_dimensions, _site_design_intent
from src.ai.nlp.conversation_state import ConversationState, advance_turn
from src.ai.nlp.pipeline import NlpPipeline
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
    assert state.is_ready is False and state.unresolved == ["engineer_default_confirmation"]
    advance_turn(state, map_brief_text("yes"), "yes")
    assert state.is_ready is True
    site = state.merged_mapping["site"]
    assert site["land_area_sqw"] == site["lot_area"] == site["area_sqwah"] == 48.
    assert site["plot_width_m"] == site["lot_width"] == 12.
    assert site["plot_depth_m"] == site["lot_depth"] == 16.
    compiled = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert _derive_lot_dimensions(compiled) == (12., 16., "user_provided")


def test_consistent_rectangular_input_only_needs_engineer_review_acknowledgement():
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(brief(48))
    assert state.is_ready is False and state.unresolved == ["engineer_default_confirmation"]
    advance_turn(state, map_brief_text("yes"), "yes")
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


@pytest.mark.parametrize("text", [
    "single floor house 2 bedrooms 1 bathroom land 60 sq.wah width 12 m depth 20 m "
    "facing south budget 1.8 million THB 3 people parking 1 car gable roof 25 degrees",
    "บ้าน 1 ชั้น 2 ห้องนอน 1 ห้องน้ำ ที่ดิน 60 ตร.ว. กว้าง 12 เมตร ลึก 20 เมตร "
    "หันหน้าทิศใต้ งบ 1.8 ล้านบาท อยู่ 3 คน จอดรถ 1 คัน",
])
def test_inferred_setbacks_are_not_user_claims(text):
    from app.models.bim_core import ProjectSpec
    from app.services.runtime_spec import compile_runtime_house_spec

    result = map_brief_text(text)
    compiled = SpecCompiler([]).compile(result.mapping, result.confidence)
    spec = ProjectSpec(id=uuid.uuid4(), spec_json=compiled, version=1)
    runtime = compile_runtime_house_spec(spec, [])
    assert runtime.occupants.value == 3
    assert runtime.car_count.value == 1
    assert not runtime.occupants.provenance.is_assumption
    assert not runtime.car_count.provenance.is_assumption
    for value in (runtime.front_setback_m, runtime.side_setback_m, runtime.back_setback_m):
        assert value.provenance.source.value == "inferred"
        assert value.provenance.is_assumption
        assert value.provenance.source_ref.endswith(".code_calculated")


def _compile_lot(mapping):
    from app.models.bim_core import ProjectSpec
    from app.services.runtime_spec import compile_runtime_house_spec

    compiled = SpecCompiler([]).compile(mapping, {})
    return compiled, compile_runtime_house_spec(ProjectSpec(spec_json=compiled), [])


@pytest.mark.parametrize(("text", "area"), [
    ("บ้านชั้นเดียว 2 ห้องนอน ที่ดิน 12x20 เมตร งบ 1.8 ล้าน", 60.0),
    ("บ้านรูปตัวแอล ที่ดิน 12x20 เมตร ห้องนอน 3x4 หรือ 4x5 เมตร", 60.0),
    ("ที่ดิน 12×20 เมตร บ้านทรงสามเหลี่ยม", 60.0),
    ("ที่ดิน 12.5 × 16 เมตร", 50.0),
    ("house on a lot 10 x 18 m", 45.0),
])
def test_rectangle_area_is_calculated_not_a_customer_statement(text, area):
    brief_result = map_brief_text(text)
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(brief_result)
    before = deepcopy(state.merged_mapping)
    compiled, runtime = _compile_lot(state.merged_mapping)
    assert state.merged_mapping == before
    assert runtime.land_area_sqw.value == area
    assert runtime.land_area_sqw.provenance.source.value == "calculation"
    assert runtime.land_area_sqw.provenance.source_ref == "brief.site.rectangle_m"
    assert compiled["site"]["land_area_sqw"]["value"] == area
    assert "land_area_sqw" not in brief_result.unresolved + state.unresolved
    assert brief_result.source_status["site.land_area_sqw"] == "inferred"
    assert _derive_lot_dimensions(compiled)[2] == "user_provided"


@pytest.mark.parametrize("lot", [
    "ที่ดิน 12x20 เมตร รูปตัวแอล", "ที่ดิน 12x20 เมตร หรือ 10x24 เมตร",
    "land 12x20 m or lot 10x24 m", "ที่ดิน 2 แปลง 12x20 เมตร",
    "ที่ดิน 12x20 หรือ 10x24 เมตร",
])
async def test_ambiguous_site_blocks_a_full_draft_until_one_rectangle_is_selected(lot):
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    pipeline = NlpPipeline(enable_gemini=False)
    state.merge_turn(await pipeline.process("บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ หน้าบ้านทิศใต้ ถนนกว้าง 6 เมตร " + lot))
    assert state.merged_mapping["site"].get("plot_width_m") is None
    assert {"site_shape", "land_area_sqw"} <= set(state.unresolved) and not state.is_ready
    state.merge_turn(map_brief_text("ที่ดิน 60 ตารางวา"))
    assert "site_shape" in state.unresolved and not state.is_ready
    state.merge_turn(map_brief_text("เลือกที่ดิน 12x20 เมตร"))
    assert "site_shape" not in state.unresolved and state.is_ready
    assert state.merged_mapping["site"]["road_width_m"] == 6


@pytest.mark.parametrize(("text", "front", "north"), [
    ("หน้าบ้านหันไปทางทิศใต้ ทิศเหนือ 30 องศา", "south", 30),
    ("facing west true north 20 degrees", "west", 20),
    ("ทิศเหนือไม่ตรงกับหน้าบ้าน แต่หน้าบ้านหันไปทางทิศใต้", "south", None),
    ("ทิศเหนือ 0 องศา", None, 0),
    ("ทิศเหนือไม่ตรงกับหน้าบ้าน", None, None),
    ("หน้าบ้านทิศตะวันออกเฉียงเหนือ", "northeast", None),
    ("facing south-west true north 0 degrees", "southwest", 0),
])
def test_front_and_north_are_independent(text, front, north):
    site = map_brief_text(text).mapping["site"]
    assert (site["front_orientation"], site.get("north_direction")) == (front, north)


def test_rectangle_area_does_not_override_later_explicit_site_answer():
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(map_brief_text("บ้านชั้นเดียว ที่ดิน 12x20 เมตร"))
    state.merge_turn(map_brief_text("ที่ดิน 61 ตารางวา"))
    assert "site_area_consistency" in state.unresolved
    assert not state.is_ready
    compiled = SpecCompiler([]).compile(state.merged_mapping, {})
    assert compiled["site"]["land_area_sqw"]["value"] == 61
    assert compiled["site"]["land_area_sqw"]["source"] == "user"
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
        _derive_lot_dimensions(compiled)


@pytest.mark.parametrize("text", [
    "บ้าน 12x20 เมตร", "ที่ดินกว้าง 12 เมตร", "ที่ดิน 12x20 เมตร รูปตัวแอล",
    "ที่ดิน 12x20 เมตร ไม่ใช่สี่เหลี่ยม", "ที่ดิน 12x20 เมตร หรือที่ดิน 10x12 เมตร",
    "ที่ดิน 0x20 เมตร", "irregular lot 12x20 m", "lot 12x20 m²",
])
def test_ambiguous_dimensions_do_not_generate_a_calculated_lot_area(text):
    result = map_brief_text(text)
    _, runtime = _compile_lot(result.mapping)
    assert runtime.land_area_sqw.provenance.source.value == "system_default"


@pytest.mark.parametrize("correction", ["ที่ดินเป็นรูปตัวแอล", "ที่ดิน 10x20 เมตร"])
def test_incompatible_follow_up_revokes_area_calculation(correction):
    state = ConversationState(conversation_id=None, project_id=uuid.uuid4())
    state.merge_turn(map_brief_text("ที่ดิน 12x20 เมตร"))
    state.merge_turn(map_brief_text(correction))
    assert "land_area_sqw" in state.unresolved
    assert not state.is_ready


def test_revision_keeps_declared_area():
    from app.services.spec_service import reconcile_site_dimension_edits

    spec, _ = _compile_lot(map_brief_text("ที่ดิน 12x20 เมตร").mapping)
    spec["site"]["area_sqw"] = {"value": 60., "source": "engineer"}
    reconcile_site_dimension_edits(spec, {"site.area_sqw": 60.})
    spec["site"]["plot_width_m"] = {"value": 10., "source": "engineer"}
    reconcile_site_dimension_edits(spec, {"site.plot_width_m": 10.})
    assert spec["site"]["land_area_sqw"] == {"value": 60., "source": "engineer"}
    with pytest.raises(ValueError, match="NEEDS_CLARIFICATION"):
        _derive_lot_dimensions(spec)


def test_rectangle_area_refreshes_on_dimension_revision():
    from app.services.spec_service import reconcile_site_dimension_edits

    spec, _ = _compile_lot(map_brief_text("ที่ดิน 12x20 เมตร").mapping)
    spec["site"]["plot_width_m"] = {"value": 10., "source": "engineer"}
    reconcile_site_dimension_edits(spec, {"site.plot_width_m": 10.})
    assert spec["site"]["land_area_sqw"]["value"] == 50.
    assert spec["site"]["land_area_sqw"]["source"] == "calculation"
    assert _derive_lot_dimensions(spec)[:2] == (10., 20.)


def test_explicit_setback_wins_over_inferred_alias():
    from app.services.site_spec_fields import resolve_site_numeric_leaf

    compiled = SpecCompiler([]).compile({"site": {
        "setback_front_m": {"value": 3.0, "status": "code_calculated"},
        "front_setback_m": 4.0,
    }}, {})
    alias, field = resolve_site_numeric_leaf(compiled, "front_setback_m")
    assert alias == "front_setback_m"
    assert field["value"] == 4.0 and field["source"] == "user"
