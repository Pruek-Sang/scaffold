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


def test_stair_side_correction_persists_without_changing_wet_core_intent() -> None:
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = ConversationState(conversation_id=uuid.uuid4(), project_id=uuid.uuid4())
    state.merge_turn(map_brief_text("บ้าน 2 ชั้น ครัวอยู่ฝั่งขวา\nบันไดฝั่งซ้าย"))
    assert state.merged_mapping["program"]["stair_side"] == "left"
    state.merge_turn(map_brief_text("บันไดฝั่งขวา"))
    state.merge_turn(map_brief_text("จอดรถ 1 คัน"))
    compiler = SpecCompiler([])
    spec = compiler.compile(state.merged_mapping, {})
    assert spec["program"]["stair_side"]["value"] == "right"
    assert spec["program"]["stair_side"]["source"] == "user"
    assert spec["program"]["layout_variant"]["value"] == "wet_core_right"
    revised = compiler.compile(map_brief_text("ใช้หลังคาทรงจั่ว").mapping, {}, previous_spec=spec)
    assert revised["program"]["stair_side"] == spec["program"]["stair_side"]


def test_vehicle_access_side_survives_follow_up_and_drives_site_intent():
    from src.ai.rag.brief_contract import VEHICLE_ACCESS_QUESTION, map_brief_text
    from app.services.brief_materialization import _site_design_intent
    from src.ai.nlp.spec_compiler import SpecCompiler

    state = ConversationState(conversation_id=uuid.uuid4(), project_id=uuid.uuid4())
    state.merge_turn(map_brief_text("บ้านสองชั้น อยากให้รถเข้าข้างบ้านได้ ไม่อยากให้เสาขวาง"))
    assert "vehicle_access_side" in state.unresolved and not state.is_ready
    answer = "เว้นทางรถเข้าฝั่งซ้าย"
    state.merge_turn(map_brief_text(answer))
    assert "vehicle_access_side" not in state.unresolved
    assert state.merged_mapping["site"]["vehicle_access_side"] == "left"
    assert map_brief_text("บ้านสองชั้น " + answer).mapping["site"]["vehicle_access_side"] == "left"
    assert VEHICLE_ACCESS_QUESTION in map_brief_text("อยากให้รถเข้าข้างบ้าน").follow_up_questions
    assert "vehicle_access_side" not in map_brief_text("บ้านสองชั้น จอดรถ 2 คัน").unresolved
    assert "vehicle_access_side" in map_brief_text("เว้นทางรถเข้าฝั่งซ้ายหรือขวา").unresolved
    assert "vehicle_access_side" not in map_brief_text("ห้ามรถเข้าข้างบ้าน").unresolved
    from src.ai.nlp.conversation_state import advance_turn
    another = ConversationState(conversation_id=uuid.uuid4(), project_id=uuid.uuid4())
    another.merge_turn(map_brief_text("อยากให้รถเข้าข้างบ้าน"))
    advance_turn(another,map_brief_text("ฝั่งขวา"),"ฝั่งขวา")
    assert another.merged_mapping["site"]["vehicle_access_side"] == "right"
    compiler = SpecCompiler([])
    compiled = compiler.compile(another.merged_mapping, {})
    revised = compiler.compile({"program":{"bedroom_count":4}}, {}, previous_spec=compiled)
    assert revised["site"]["vehicle_access_side"] == compiled["site"]["vehicle_access_side"]
    neutral = _site_design_intent({},20.,30.)
    for side,x in (("left",5.), ("right",15.)):
        intent = _site_design_intent({"site":{"vehicle_access_side":{"value":side,"source":"user"}}},20.,30.)
        assert intent["access_points"][0]["x_m"] == x
        assert intent["access_points"][0]["requested_side_from_road"] == side
        assert {k:v for k,v in intent.items() if k != "access_points"} == {
            k:v for k,v in neutral.items() if k != "access_points"}
    assert neutral["access_points"][0]["x_m"] == 10.


@pytest.mark.parametrize("road", ["ถนนหน้าบ้านกว้าง 6 เมตร", "ถนนหน้าแปลง มีความกว้าง 6 เมตร", "ถนนกว้าง 6 เมตร"])
def test_road_width_is_not_a_plot_dimension(road: str) -> None:
    from src.ai.rag.brief_contract import map_brief_text

    lot = "ที่ดินกว้าง 10 เมตร ลึก 20 เมตร 50 ตารางวา"
    for text in (f"{road} {lot}", f"{lot} {road}"):
        result = map_brief_text(text)
        site = result.mapping["site"]
        assert (site["plot_width_m"], site["plot_depth_m"], site["road_width_m"]) == (10, 20, 6)
        assert result.source_status["site.plot_width_m"] == "verified"
    assert map_brief_text(road).mapping["site"]["plot_width_m"] is None


def test_access_cancellation_clears_selected_side_even_when_revising_a_spec() -> None:
    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    initial = "ทางรถเข้าอยู่ฝั่งซ้าย"
    advance_turn(state, map_brief_text(initial), initial)
    assert state.merged_mapping["site"]["vehicle_access_side"] == "left"
    compiler = SpecCompiler([])
    previous = compiler.compile(state.merged_mapping, {})
    for text in ("ไม่ต้องเว้นทางรถเข้าฝั่งซ้าย", "ไม่เอาทางรถเข้าข้างบ้านแล้ว"):
        result = map_brief_text(text)
        assert result.mapping["site"]["vehicle_access_requested"] is False
        assert "vehicle_access_side" not in result.mapping["site"]
        advance_turn(state, result, text)
        assert state.merged_mapping["site"]["vehicle_access_requested"] is False
        assert "vehicle_access_side" not in state.merged_mapping["site"]
        assert "vehicle_access_side" not in state.unresolved
    assert "vehicle_access_side" not in compiler.compile(
        state.merged_mapping, {}, previous_spec=previous,
    )["site"]
    advance_turn(state, map_brief_text(initial), initial)
    assert state.merged_mapping["site"]["vehicle_access_requested"] is True
    assert state.merged_mapping["site"]["vehicle_access_side"] == "left"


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
# Tests: roof and structure preservation in merge_turn
# ---------------------------------------------------------------------------


class TestMergeRoofAndStructure:
    """Verify that roof and structure sections survive merge_turn.

    brief_contract.map_brief_text() produces mapping["roof"] and
    mapping["structure"] as derived fields. ConversationState.merge_turn()
    must preserve them so live tests (A6, A7) can read e.g.
    mapping.structure.wall_layers from the brief API response.
    """

    def test_merge_turn_preserves_roof(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        roof_data = {
            "type": "gable_roof",
            "roof_type": "gable_roof",
            "slope": 25.0,
            "roof_slope": 25.0,
            "material": "metal_sheet_solar_ready",
            "roof_material": "metal_sheet_solar_ready",
            "solar_ready": True,
            "source_status": "user_provided",
        }

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 50, "front_orientation": "north"},
                "catalog": {},
                "roof": roof_data,
            },
        )
        state.merge_turn(result)

        merged_roof = state.merged_mapping.get("roof", {})
        assert merged_roof.get("roof_type") == "gable_roof"
        assert merged_roof.get("roof_slope") == 25.0
        assert merged_roof.get("roof_material") == "metal_sheet_solar_ready"
        assert merged_roof.get("source_status") == "user_provided"

    def test_merge_turn_preserves_structure(self, project_id: uuid.UUID) -> None:
        state = create_initial_state(project_id)

        structure_data = {
            "wall_layers": [
                {"name": "exterior_wall", "thickness_mm": 200, "status": "assumption"},
                {"name": "interior_partition", "thickness_mm": 100, "status": "assumption"},
            ],
            "wall_thickness": 200.0,
            "external_wall_mm": 200.0,
            "internal_wall_mm": 100.0,
            "floor_thickness": 150.0,
            "slab_thickness_mm": 150.0,
            "source_status": "assumption",
        }

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 50, "front_orientation": "north"},
                "catalog": {},
                "structure": structure_data,
            },
        )
        state.merge_turn(result)

        merged_struct = state.merged_mapping.get("structure", {})
        assert merged_struct.get("wall_layers") == structure_data["wall_layers"]
        assert merged_struct.get("wall_thickness") == 200.0
        assert merged_struct.get("floor_thickness") == 150.0
        assert merged_struct.get("source_status") == "assumption"

    def test_merge_turn_preserves_both_roof_and_structure(
        self, project_id: uuid.UUID,
    ) -> None:
        """Simulate a real brief turn: roof + structure from brief_contract."""
        state = create_initial_state(project_id)

        roof_data = {
            "roof_type": "gable_roof",
            "roof_slope": 25.0,
            "roof_material": "metal_sheet",
        }
        structure_data = {
            "wall_layers": [
                {"name": "exterior_wall", "thickness_mm": 200, "status": "assumption"},
                {"name": "interior_partition", "thickness_mm": 100, "status": "assumption"},
            ],
            "wall_thickness": 200.0,
            "floor_thickness": 150.0,
        }

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 50, "front_orientation": "north"},
                "catalog": {},
                "roof": roof_data,
                "structure": structure_data,
            },
        )
        state.merge_turn(result)

        r = state.merged_mapping.get("roof", {})
        assert r.get("roof_type") == "gable_roof"
        assert r.get("roof_slope") == 25.0
        assert r.get("roof_material") == "metal_sheet"

        s = state.merged_mapping.get("structure", {})
        assert s.get("wall_thickness") == 200.0
        assert s.get("floor_thickness") == 150.0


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

    def test_roundtrip_preserves_roof_and_structure(self, project_id: uuid.UUID) -> None:
        """state_to_mapping_json / state_from_mapping_run round-trips roof and structure."""
        original_state = create_initial_state(project_id)

        roof_data = {
            "roof_type": "gable_roof",
            "roof_slope": 25.0,
            "roof_material": "metal_sheet_solar_ready",
            "source_status": "user_provided",
        }
        structure_data = {
            "wall_layers": [
                {"name": "exterior_wall", "thickness_mm": 200, "status": "assumption"},
            ],
            "wall_thickness": 200.0,
            "floor_thickness": 150.0,
        }

        result = make_result(
            mapping={
                "program": {"floor_count": 2, "occupant_count": 4},
                "site": {"land_area_sqw": 60, "front_orientation": "east"},
                "catalog": {},
                "roof": roof_data,
                "structure": structure_data,
            },
            unresolved=[],
            confidence={"overall": 0.9},
        )
        original_state.merge_turn(result)

        # Serialize
        mapping_json = state_to_mapping_json(original_state)

        # Deserialize
        mock = type("MockRun", (), {"project_id": original_state.project_id,
                                     "mapping_json": mapping_json})()

        restored = state_from_mapping_run(mock)

        # Check roof
        r = restored.merged_mapping.get("roof", {})
        assert r.get("roof_type") == "gable_roof"
        assert r.get("roof_slope") == 25.0
        assert r.get("roof_material") == "metal_sheet_solar_ready"

        # Check structure
        s = restored.merged_mapping.get("structure", {})
        assert s.get("wall_thickness") == 200.0
        assert s.get("floor_thickness") == 150.0
        assert len(s.get("wall_layers", [])) == 1


def test_short_residential_brief_compiles_draft_without_inventing_site() -> None:
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    state.merge_turn(map_brief_text("ออกแบบบ้านเรียบ ๆ"))
    assert state.is_ready
    assert state.unresolved == []
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert spec["program"]["floor_count"] == {"value": 2, "source": "system_default", "confidence": 0.6}
    assert spec["program"]["target_house_area_m2"]["value"] == 120
    assert spec["program"]["parking_count"]["value"] == 0
    assert spec["roof"]["type"]["value"] == "hip_roof"
    assert spec["electrical"]["protect_all_branch_circuits"]["value"] is True
    assert spec["site"]["land_area_sqw"]["value"] is None


def test_residential_brief_keeps_house_area_parking_and_access_separate() -> None:
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    state.merge_turn(map_brief_text(
        "บ้าน 2 ชั้น 2 ห้องนอน พื้นที่ใช้สอย 105 ตร.ม. ที่ดิน 240 ตร.ม. "
        "โรงจอดรถ 1 คัน อยู่ฝั่งขวาในตัวบ้าน เว้นทางรถเข้าฝั่งซ้าย หลังคาปั้นหยา"
    ))
    compiler = SpecCompiler([])
    spec = compiler.compile(state.merged_mapping, state.confidence)
    assert spec["program"]["target_house_area_m2"]["value"] == 105
    assert spec["program"]["bedroom_count"]["value"] == 2
    assert spec["site"]["land_area_sqw"]["value"] == 60
    assert spec["program"]["parking_side"]["value"] == "right"
    assert spec["program"]["parking_integration"]["value"] == "integrated"
    assert spec["site"]["vehicle_access_side"]["value"] == "left"
    assert spec["roof"]["type"]["value"] == "hip_roof"
    state.merge_turn(map_brief_text("ไม่มีโรงจอดรถ"))
    revised = compiler.compile(state.merged_mapping, state.confidence, previous_spec=spec)
    assert revised["program"]["parking_count"]["value"] == 0
    assert "parking_side" not in revised["program"]
    assert "parking_integration" not in revised["program"]
    assert revised["site"]["vehicle_access_side"]["value"] == "left"


def test_bathroom_relocation_keeps_the_original_wastewater_side() -> None:
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    initial = map_brief_text("บ้าน 2 ชั้น มีห้องน้ำ 2 ห้อง บ่อบำบัดอยู่ฝั่งขวา")
    assert initial.mapping["program"].get("layout_variant") is None
    state.merge_turn(initial)
    compiler = SpecCompiler([])
    spec = compiler.compile(state.merged_mapping, state.confidence)

    state.merge_turn(map_brief_text("ย้ายห้องน้ำไปฝั่งซ้าย"))
    revised = compiler.compile(state.merged_mapping, state.confidence, previous_spec=spec)
    assert revised["program"]["layout_variant"]["value"] == "wet_core_left"
    assert revised["site"]["wastewater_tank_side"]["value"] == "right"

def test_roof_intent_survives_followups_and_explicit_revisions() -> None:
    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    for text in ("บ้าน 2 ชั้น หลังคา", "หลังคาปั้นหยา ความชัน 30 องศา มุงกระเบื้อง"):
        advance_turn(state, map_brief_text(text), text)
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert spec["roof"]["type"]["value"] == "hip_roof"
    assert spec["roof"]["slope"]["value"] == 30.0
    assert spec["roof"]["material"]["value"] == "concrete_tile"
    assert spec["roof"]["material"]["source"] == "inferred"

    text = "เปลี่ยนเป็นหลังคาเพิงหมาแหงน"
    advance_turn(state, map_brief_text(text), text)
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert spec["roof"]["type"]["value"] == "mono_pitch"
    assert spec["roof"]["slope"]["value"] == 30.0
    assert spec["roof"]["material"]["value"] == "concrete_tile"


def test_unsupported_flat_roof_waits_for_a_supported_choice() -> None:
    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    text = "บ้าน 2 ชั้น หลังคาทรงแบน"
    advance_turn(state, map_brief_text(text), text)
    assert state.merged_mapping["roof"]["type"] == "flat_roof"
    assert "supported_roof_type" in state.unresolved
    assert not state.is_ready
    assert any("ยังสร้างหลังคาแบนไม่ได้" in question for question in state.to_brief_result().follow_up_questions)

    text = "หลังคาทรงจั่ว"
    advance_turn(state, map_brief_text(text), text)
    assert state.is_ready
    assert state.merged_mapping["roof"]["type"] == "gable_roof"


@pytest.mark.parametrize(("answer", "included"), [("ใช่", True), ("ไม่ใช่", False)])
def test_parking_area_answer_survives_reopening(answer: str, included: bool) -> None:
    from types import SimpleNamespace

    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    text = "บ้าน 120 ตร.ม. มีที่จอดรถ"
    advance_turn(state, map_brief_text(text), text)
    assert not state.is_ready
    assert "พื้นที่ 120 ตร.ม. นี้รวมที่จอดรถแล้วไหม?" in state.to_brief_result().follow_up_questions

    reopened = state_from_mapping_run(SimpleNamespace(project_id=state.project_id, mapping_json=state_to_mapping_json(state)))
    advance_turn(reopened, map_brief_text(answer), answer)
    assert reopened.is_ready
    spec = SpecCompiler([]).compile(reopened.merged_mapping, reopened.confidence)
    assert spec["program"]["parking_included_in_target_area"]["value"] is included

    text = "ไม่มีที่จอดรถ"
    advance_turn(reopened, map_brief_text(text), text)
    assert reopened.is_ready
    spec = SpecCompiler([]).compile(reopened.merged_mapping, reopened.confidence, previous_spec=spec)
    assert "parking_included_in_target_area" not in spec["program"]

def test_tall_vehicle_height_is_an_independent_required_input() -> None:
    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    state = create_initial_state(uuid.uuid4())
    text = "บ้าน 2 ชั้น มีที่จอดรถนอกบ้าน 1 คัน สำหรับรถตู้ติดแร็ค"
    advance_turn(state, map_brief_text(text), text)
    assert state.unresolved == ["parking_vehicle_height_m"]
    assert not state.is_ready
    text = "ความสูงรวมรถ 2.35 เมตร"
    advance_turn(state, map_brief_text(text), text)
    assert state.is_ready
    spec = SpecCompiler([]).compile(state.merged_mapping, state.confidence)
    assert spec["program"]["parking_vehicle_height_m"]["value"] == 2.35
    assert spec["architecture"]["ceiling_targets_m"] == {"living_room": 2.70, "bedroom": 2.70, "parking": 3.00}


@pytest.mark.parametrize(("request_text", "field", "choice"), [
    ("บันไดตัวแอล", "supported_stair_shape", "ใช้บันไดสองช่วงมีชานพัก"),
    ("บันไดตรง", "supported_stair_shape", "ใช้บันไดสองช่วงมีชานพัก"),
    ("บันไดวน", "supported_stair_shape", "ใช้บันไดสองช่วงมีชานพัก"),
    ("with a spiral staircase", "supported_stair_shape", "ใช้บันไดสองช่วงมีชานพัก"),
    ("มีชั้นลอย", "supported_house_level", "ใช้พื้นระดับเดียวในแต่ละชั้น"),
    ("ยกพื้นสูง 60 ซม.", "supported_ground_level", "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐาน"),
    ("มีทางลาดเข้าบ้าน", "supported_ground_level", "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐาน"),
    ("ทำธรณีประตูครัว", "supported_ground_level", "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐาน"),
    ("ประตูหลังบ้านสูงกว่าดิน 30 ซม.", "supported_ground_level", "ใช้ระดับพื้นและขั้นทางเข้าตามมาตรฐาน"),
])
def test_a_request_that_cannot_be_drawn_waits_for_a_supported_choice(request_text: str, field: str, choice: str) -> None:
    from src.ai.nlp.conversation_state import advance_turn
    from src.ai.rag.brief_contract import _follow_up_choices, map_brief_text

    state = create_initial_state(uuid.uuid4())
    text = f"บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ {request_text}"
    advance_turn(state, map_brief_text(text), text)
    assert field in state.unresolved and not state.is_ready and not state.can_generate_preliminary()
    question = state.to_brief_result().follow_up_questions[0]
    assert _follow_up_choices(state.unresolved, state.merged_mapping)[question] == [choice]

    advance_turn(state, map_brief_text(choice), choice)
    assert field not in state.unresolved and state.can_generate_preliminary()


@pytest.mark.parametrize("text", [
    "บ้าน 2 ชั้น บันไดฝั่งซ้าย", "บ้าน 2 ชั้น บันไดตรงกลางบ้าน", "บ้าน 2 ชั้น ไม่เอาบันไดวน", "บ้าน 2 ชั้น ไม่มีชั้นลอย",
    "บ้านชั้นเดียว บันไดตรง", "บ้าน 2 ชั้น พื้นห้องน้ำต่างระดับ 5 ซม.", "บ้าน 2 ชั้น ไม่มีธรณีประตู", "บ้าน 2 ชั้น ประตูครัวสูงกว่า 2 เมตร",
])
def test_an_ordinary_stair_brief_is_not_held(text: str) -> None:
    from src.ai.rag.brief_contract import map_brief_text

    assert not [name for name in map_brief_text(text).unresolved if name.startswith("supported_")]
