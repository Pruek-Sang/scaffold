"""
Unit tests for ``compile_runtime_house_spec`` — no DB required.
========================================================================
Tests:
  1. User values preserved (north orientation, 50 sqw land area, 2 floors).
  2. Defaults applied when missing (orientation -> south with is_assumption=True).
  3. assumptions() method returns expected fields.
  4. Full round-trip with canonical brief values.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from app.models.bim_core import Floor, ProjectSpec, Room
from app.schemas.runtime_house_spec import FieldSource, RuntimeHouseSpec
from app.services.runtime_spec import compile_runtime_house_spec


# ── Helpers ─────────────────────────────────────────────────────────────────


def _make_stub_spec(spec_json: dict) -> ProjectSpec:
    """Create a minimal stubbed ProjectSpec with the given spec_json."""
    spec = MagicMock(spec=ProjectSpec)
    spec.id = uuid.uuid4()
    spec.version = 1
    spec.spec_json = spec_json
    return spec


def _make_stub_room(
    room_code: str,
    name: str,
    room_type: str,
    floor_number: int = 1,
    area_sqm: float | None = None,
) -> Room:
    """Create a minimal stubbed Room with a stubbed Floor."""
    floor = MagicMock(spec=Floor)
    floor.id = uuid.uuid4()
    floor.project_id = uuid.uuid4()
    floor.floor_number = floor_number
    floor.name = f"Floor {floor_number}"
    floor.created_at = datetime.now(UTC)

    room = MagicMock(spec=Room)
    room.id = uuid.uuid4()
    room.room_code = room_code
    room.name = name
    room.room_type = room_type
    room.floor = floor
    room.floor_id = floor.id
    room.area_sqm = area_sqm
    room.name_th = None
    room.width_m = None
    room.length_m = None
    return room


# ── Tests ────────────────────────────────────────────────────────────────────


class TestRuntimeSpecAdapter:
    def test_roof_leaf_uses_the_same_precedence_as_materialized_geometry(self) -> None:
        for roof in (
            {"type": {"value": "gable_roof", "source": "user", "confidence": 0.87}},
            {"type": {"value": None}, "roof_type": {"value": "gable_roof", "source": "user", "confidence": 0.87}},
        ):
            spec = _make_stub_spec({"program": {"roof_type": "hip_roof"}, "roof": roof})
            runtime = compile_runtime_house_spec(spec, [])
            assert runtime.roof_type.value == "gable_roof"
            assert runtime.roof_type.provenance.source == FieldSource.USER
            assert runtime.roof_type.provenance.confidence == 0.87
            assert not runtime.roof_type.provenance.is_assumption
        legacy = compile_runtime_house_spec(_make_stub_spec({"program": {"roof_type": "mono_pitch"}}), [])
        assert legacy.roof_type.value == "mono_pitch"


    """Suite: compile_runtime_house_spec() behaviour."""

    def test_user_values_preserved(self) -> None:
        """User-provided values should be preserved with source=user."""
        spec_json: dict = {
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 4, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "occupants": {"value": 5, "source": "user", "confidence": 1.0},
                "has_solar": {"value": True, "source": "user", "confidence": 1.0},
                "has_ev": {"value": True, "source": "user", "confidence": 1.0},
                "structure_type": {"value": "steel_frame", "source": "user", "confidence": 1.0},
                "roof_type": {"value": "gable_roof", "source": "user", "confidence": 1.0},
                "wall_type": {"value": "lightweight_concrete", "source": "user", "confidence": 1.0},
                "budget_thb": {"value": 3000000.0, "source": "user", "confidence": 1.0},
            },
            "site": {
                "area_sqw": {"value": 50, "source": "user", "confidence": 1.0},
                "front_orientation": {"value": "north", "source": "user", "confidence": 1.0},
                "front_setback_m": {"value": 5.0, "source": "user", "confidence": 1.0},
                "back_setback_m": {"value": 3.0, "source": "user", "confidence": 1.0},
                "side_setback_m": {"value": 2.0, "source": "user", "confidence": 1.0},
                "car_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
        }
        rooms = [
            _make_stub_room("R01", "Master Bedroom", "bedroom", floor_number=1),
            _make_stub_room("R02", "Living Room", "living_room", floor_number=1),
        ]
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        # Check values preserved
        assert result.floors.value == 2
        assert result.bedroom_count.value == 4
        assert result.bathroom_count.value == 3
        assert result.occupants.value == 5
        assert result.has_solar.value is True
        assert result.has_ev.value is True
        assert result.orientation.value == "north"
        assert result.land_area_sqw.value == 50
        assert result.front_setback_m.value == 5.0
        assert result.structure_type.value == "steel_frame"

        # Check provenance is USER (not system_default)
        assert result.floors.provenance.source == FieldSource.USER
        assert result.orientation.provenance.source == FieldSource.USER
        assert result.floors.provenance.is_assumption is False

        # Check rooms preserved
        assert len(result.rooms) == 2
        assert result.rooms[0].name == "Master Bedroom"
        assert result.rooms[1].room_type == "living_room"

    def test_system_defaults_applied_when_missing(self) -> None:
        """Missing fields should fall back to system defaults with assumption flag."""
        spec_json: dict = {"program": {"floor_count": {"value": 1, "source": "user", "confidence": 1.0}}, "site": {}}
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        # User values
        assert result.floors.value == 1
        assert result.floors.provenance.source == FieldSource.USER

        # System defaults
        assert result.orientation.value == "south"
        assert result.orientation.provenance.source == FieldSource.SYSTEM_DEFAULT
        assert result.orientation.provenance.is_assumption is True
        assert result.orientation.provenance.standard_ref is not None

        assert result.occupants.value == 4
        assert result.occupants.provenance.is_assumption is True

        assert result.land_area_sqw.value == 80.0
        assert result.land_area_sqw.provenance.is_assumption is True

        assert result.has_solar.value is False
        assert result.has_ev.value is False
        assert result.budget_thb.value == 0.0

    def test_assumptions_method(self) -> None:
        """assumptions() should return only fields with is_assumption=True."""
        spec_json: dict = {"program": {"floor_count": {"value": 2, "source": "user", "confidence": 1.0}, "occupants": {"value": 6, "source": "user", "confidence": 1.0}}, "site": {}}
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        assumed = result.assumptions()

        # floors=2 and occupants=6 are user-provided — NOT assumptions
        assert "floors" not in assumed
        assert "occupants" not in assumed

        # The rest should be assumptions
        for field in (
            "bedroom_count",
            "bathroom_count",
            "has_solar",
            "has_ev",
            "car_count",
            "land_area_sqw",
            "orientation",
            "front_setback_m",
            "back_setback_m",
            "side_setback_m",
            "budget_thb",
            "structure_type",
            "roof_type",
            "wall_type",
        ):
            assert field in assumed, f"{field} should be in assumptions"

    def test_full_round_trip_with_canonical_brief_values(self) -> None:
        """Full round-trip: compile -> to_calculator_payload() -> flat dict."""
        spec_json: dict = {
            "program": {
                "floor_count": {"value": 2, "source": "user", "confidence": 1.0},
                "bedroom_count": {"value": 3, "source": "user", "confidence": 1.0},
                "bathroom_count": {"value": 2, "source": "user", "confidence": 1.0},
                "occupants": {"value": 4, "source": "user", "confidence": 1.0},
                "has_solar": {"value": True, "source": "user", "confidence": 1.0},
                "has_ev": {"value": False, "source": "user", "confidence": 1.0},
                "structure_type": {"value": "concrete_frame", "source": "user", "confidence": 1.0},
                "roof_type": {"value": "hip_roof", "source": "user", "confidence": 1.0},
                "wall_type": {"value": "brick_plaster", "source": "user", "confidence": 1.0},
                "budget_thb": {"value": 2500000.0, "source": "user", "confidence": 1.0},
            },
            "site": {
                "area_sqw": {"value": 100, "source": "user", "confidence": 1.0},
                "front_orientation": {"value": "east", "source": "user", "confidence": 1.0},
                "front_setback_m": {"value": 4.0, "source": "user", "confidence": 1.0},
                "back_setback_m": {"value": 2.5, "source": "user", "confidence": 1.0},
                "side_setback_m": {"value": 1.5, "source": "user", "confidence": 1.0},
                "car_count": {"value": 2, "source": "user", "confidence": 1.0},
            },
        }
        rooms = [
            _make_stub_room("R01", "Living Room", "living_room", 1),
            _make_stub_room("R02", "Bedroom 1", "bedroom", 2),
        ]
        spec = _make_stub_spec(spec_json)
        runtime = compile_runtime_house_spec(spec, rooms)

        # Round-trip to flat payload
        payload = runtime.to_calculator_payload()
        assert isinstance(payload, dict)
        assert payload["floors"] == 2
        assert payload["bedroom_count"] == 3
        assert payload["orientation"] == "east"
        assert payload["land_area_sqw"] == 100
        assert payload["has_solar"] is True
        assert payload["has_ev"] is False
        assert payload["budget_thb"] == 2500000.0

        # Rooms in payload (calculator expects "type" key)
        assert len(payload["rooms"]) == 2
        assert payload["rooms"][0]["name"] == "Living Room"
        assert payload["rooms"][1]["type"] == "bedroom"

        # model_dump round-trip
        dumped = runtime.model_dump(mode="json")
        assert "orientation" in dumped
        assert dumped["orientation"]["value"] == "east"
        assert dumped["orientation"]["provenance"]["source"] == "user"

        restored = RuntimeHouseSpec.model_validate(dumped)
        assert restored.orientation.value == "east"
        assert restored.assumptions() == runtime.assumptions()

    def test_backward_compat_flat_scalars(self) -> None:
        """Backward compatible: raw scalars (without value dict) still work."""
        spec_json: dict = {
            "program": {
                "floor_count": 2,
                "bedroom_count": 3,
            },
            "site": {
                "area_sqw": 75,
                "front_orientation": "west",
            },
        }
        rooms: list[Room] = []
        spec = _make_stub_spec(spec_json)
        result = compile_runtime_house_spec(spec, rooms)

        assert result.floors.value == 2
        assert result.bedroom_count.value == 3
        assert result.land_area_sqw.value == 75.0
        assert result.orientation.value == "west"

        # Provenance from wrapper should be USER, confidence 1.0
        assert result.floors.provenance.source == FieldSource.USER
        assert result.floors.provenance.confidence == 1.0


@pytest.mark.parametrize("residents,parking", [(3, 1), (2, 0), (5, 2), ("3", "0"), (3.0, 1.0)])
def test_brief_program_counts_survive_runtime(residents, parking):
    program = {
        "occupant_count": {"value": residents, "source": "user", "confidence": 0.82},
        "parking_count": {"value": parking, "source": "user"},
    }
    result = compile_runtime_house_spec(_make_stub_spec({"program": program}), [])
    assert result.occupants.value == int(residents)
    assert result.car_count.value == int(parking)
    assert result.occupants.provenance.source == FieldSource.USER
    assert result.occupants.provenance.confidence == 0.82
    assert not result.car_count.provenance.is_assumption
    assert program["occupant_count"]["value"] == residents


def test_user_input_beats_assumptions_in_either_direction():
    result = compile_runtime_house_spec(_make_stub_spec({
        "program": {"occupant_count": {"value": 4, "source": "system_default"},
                    "occupants": 3, "parking_count": 0},
        "site": {"car_count": {"value": 1, "source": "inferred"}},
    }), [])
    assert result.occupants.value == 3
    assert result.car_count.value == 0


def test_missing_counts_remain_explicit_assumptions():
    result = compile_runtime_house_spec(_make_stub_spec({}), [])
    assert (result.occupants.value, result.car_count.value) == (4, 1)
    assert result.occupants.provenance.is_assumption and result.car_count.provenance.is_assumption


@pytest.mark.parametrize("program", [
    {"occupant_count": 3, "occupants": 4}, {"occupant_count": True},
    {"occupant_count": 0}, {"parking_count": -1}, {"parking_count": 1.5},
])
def test_invalid_counts_are_not_replaced_by_house_defaults(program):
    with pytest.raises(ValueError, match="count"):
        compile_runtime_house_spec(_make_stub_spec({"program": program}), [])


@pytest.mark.parametrize("text", [
    "บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ อยู่ 3 คน จอดรถ 1 คัน ที่ดิน 60 ตารางวา "
    "กว้าง 12 เมตร ลึก 20 เมตร หันใต้ งบ 1,800,000 บาท หลังคาจั่ว 25 องศา",
    "บ้านหนึ่งชั้น สองห้องนอน หนึ่งห้องน้ำ อยู่สามคน จอดรถหนึ่งคัน ที่ดิน 60 ตร.ว. "
    "12 × 20 ม. หันหน้าทิศใต้ งบประมาณ 1800000 บาท หลังคาจั่ว 25 องศา",
    "บ้าน ๑ ชั้น ๒ ห้องนอน ๑ ห้องน้ำ อยู่ ๓ คน จอดรถ ๑ คัน ที่ดิน ๖๐ ตารางวา "
    "กว้าง ๑๒ เมตร ลึก ๒๐ เมตร หันใต้ งบ ๑.๘ ล้านบาท หลังคาจั่ว ๒๕ องศา",
])
def test_t2_thai_brief_matches_english_runtime(text):
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text
    from app.services.runtime_spec import FIELD_MAP, SYSTEM_DEFAULTS

    def compile_text(sentence):
        result = map_brief_text(sentence)
        spec = SpecCompiler([]).compile(result.mapping, result.confidence)
        assert "engineer_default_confirmation" in result.unresolved
        assert spec["roof"]["slope"]["value"] == 25
        assert spec["site"]["plot_width_m"]["value"] == 12
        assert spec["site"]["plot_depth_m"]["value"] == 20
        return compile_runtime_house_spec(_make_stub_spec(spec), [])

    english = compile_text("single floor house 2 bedrooms 1 bathroom land 60 sq.wah width 12 m "
                           "depth 20 m facing south budget 1.8 million THB 3 people parking 1 car "
                           "architecture electrical sanitary structural BOQ gable roof 25 degrees")
    thai = compile_text(text)
    assert set(FIELD_MAP) == set(SYSTEM_DEFAULTS)
    for key in FIELD_MAP:
        a, b = getattr(thai, key), getattr(english, key)
        assert (a.value, a.provenance.source, a.provenance.is_assumption) == (
            b.value, b.provenance.source, b.provenance.is_assumption), key
    assert thai.floors.value == 1 and thai.budget_thb.value == 1_800_000
    assert thai.occupants.value == 3 and thai.car_count.value == 1


@pytest.mark.parametrize("key,value", [
    ("floor_count", 1.9), ("floor_count", True), ("bedroom_count", -1),
    ("bathroom_count", 1.2), ("budget_thb", float("nan")), ("budget_million_thb", True),
    ("has_ev", "maybe"), ("has_solar", "unconfirmed"),
])
def test_runtime_rejects_lossy_scalar_coercion(key, value):
    with pytest.raises(ValueError):
        compile_runtime_house_spec(_make_stub_spec({"program": {key: value}}), [])


def test_budget_and_boolean_aliases_keep_explicit_values():
    program = {"budget_thb": {"source": "system_default", "value": 0},
               "budget_million_thb": {"source": "user", "value": 1.8},
               "has_solar": "false", "has_ev": "false"}
    result = compile_runtime_house_spec(_make_stub_spec({"program": program}), [])
    assert result.budget_thb.value == 1_800_000
    assert result.budget_thb.provenance.source == FieldSource.USER
    assert result.has_solar.value is False and result.has_ev.value is False
    assert result.solar_intent.value == "none"
    program["budget_thb"] = {"source": "engineer", "value": 2_000_000}
    with pytest.raises(ValueError, match="budget"):
        compile_runtime_house_spec(_make_stub_spec({"program": program}), [])


def test_budget_unit_and_thai_words_guard():
    from src.ai.rag.brief_contract import _budget_million, map_brief_text
    assert _budget_million("งบประมาณ 80,000 บาท") == .08
    assert _budget_million("งบ 1.8 ล้านบาท") == 1.8
    assert _budget_million("budget THB 1,800,000") == 1.8
    assert _budget_million("งบ 1,80,000 บาท") is None
    assert _budget_million("บ้าน 12x20 เมตร") is None
    assert map_brief_text("บ้านสองชั้น ที่จอดรถใต้ชั้น 2").mapping["program"]["floor_count"] == 2
    assert map_brief_text("บ้านชั้นเดียว อยู่สิบสองคน").mapping["program"]["occupant_count"] == 12
    assert map_brief_text("บ้านชั้นเดียว อยู่ยี่สิบสองคน").mapping["program"]["occupant_count"] != 2


def _brief_runtime(text, *, previous=None, head=20):
    from src.ai.nlp.spec_compiler import SpecCompiler
    from src.ai.rag.brief_contract import map_brief_text

    result = map_brief_text(text)
    spec = SpecCompiler([]).compile(result.mapping, result.confidence, previous_spec=previous)
    profile = {"version": "test", "rules": {"sanitary": {"pump_head_m": head}}}
    runtime = compile_runtime_house_spec(_make_stub_spec(spec), [], standard_profile=profile)
    return result, spec, runtime


@pytest.mark.parametrize(("text", "value"), [
    ("บ้านชั้นเดียว pump: 28m", 28),
    ("บ้านชั้นเดียว เฮดปั๊ม 27 เมตร", 27),
    ("บ้านชั้นเดียว pump head 22.5 m", 22.5),
    ("บ้านชั้นเดียว ปั๊ม 23 ม.", 23),
])
def test_pump_head_preserved_in_basis_calculation_and_revision(text, value):
    from app.services.calculators.orchestrator import _calc_sanitary
    from app.services.mep_design_basis import build_mep_design_basis

    result, spec, runtime = _brief_runtime(text)
    assert result.mapping["defaults"]["pump_head_m"] == {"value": value, "status": "user_provided"}
    assert spec["engineering"]["pump_head_m"]["source"] == "user"
    payload = runtime.to_calculator_payload()
    assert build_mep_design_basis(payload)["sanitary"]["storage"]["pump_head_m"] == value
    assert _calc_sanitary(payload)["pump_basis"]["head_m"] == value
    _, _, revised = _brief_runtime("งบ 2 ล้าน", previous=spec)
    assert revised.sanitary["storage"]["pump_head_m"] == value
    _, _, changed = _brief_runtime("pump: 26m", previous=spec)
    assert changed.sanitary["storage"]["pump_head_m"] == 26


@pytest.mark.parametrize("suffix", ["", "pump 250 mm", "pump 30 m³/h", "ปั๊ม 250 วัตต์"])
def test_head_default_does_not_override_frozen_profile(suffix):
    from app.services.calculators.orchestrator import _calc_sanitary
    from app.services.mep_design_basis import MEP_EFFECTIVE_DEFAULTS

    result, _, runtime = _brief_runtime("บ้านชั้นเดียว " + suffix, head=24)
    assert result.mapping["defaults"]["pump_head_m"] == {
        "value": MEP_EFFECTIVE_DEFAULTS["sanitary"]["pump_head_m"], "status": "assumption"
    }
    assert _calc_sanitary(runtime.to_calculator_payload())["pump_basis"]["head_m"] == 24


@pytest.mark.parametrize("bad", [0, -1, True, "nan", float("inf"), "25m", {"value": 25, "unit": "bar"}])
def test_invalid_head_is_not_silently_replaced(bad):
    with pytest.raises(ValueError, match="pump_head_m"):
        compile_runtime_house_spec(_make_stub_spec({"engineering": {"pump_head_m": bad}}), [])


@pytest.mark.parametrize("bad", [0, -1, False, float("inf"), "nan", None])
def test_invalid_frozen_head_cannot_fall_back_to_twenty(bad):
    from app.services.calculators.orchestrator import _calc_sanitary

    _, _, runtime = _brief_runtime("บ้านชั้นเดียว", head=bad)
    with pytest.raises(ValueError, match="pump_head_m"):
        _calc_sanitary(runtime.to_calculator_payload())


@pytest.mark.parametrize("phrase,value", [
    ("soil bearing: 8 t/m²", 78.4532), ("กำลังดิน 15 ตัน/ตร.ม.", 147.09975), ("กำลังดิน: 115 kPa", 115),
])
def test_brief_soil_units_and_explicit_value_survive_an_unrelated_revision(phrase, value):
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile

    _, spec, runtime = _brief_runtime("บ้านชั้นเดียว " + phrase)
    assert runtime.civil["soil_bearing_kpa"] == pytest.approx(value)
    _, _, revised = _brief_runtime("งบ 2 ล้าน", previous=spec)
    civil = revised.to_calculator_payload()["civil"]
    assert civil["soil_bearing_kpa"] == pytest.approx(value)
    soil = resolve_civil_v2_profile({"civil": {**civil, "regional_bearing_kpa": 120}})["soil"]
    assert soil["soil_test_required"] and soil["source_status"] == "user_specified"
    # A display rounding must never change the threshold used to accept a footing.
    assert soil["allowable_bearing_kpa"] == civil["soil_bearing_kpa"]
    assert soil["allowable_bearing_kpa"] == pytest.approx(value, rel=0, abs=1e-10)
    _, _, changed = _brief_runtime("soil bearing: 105 kPa", previous=spec)
    assert changed.civil["soil_bearing_kpa"] == 105


@pytest.mark.parametrize("entry", [True, 0, -1, float("inf"), {"value": 50, "unit": "MPa"}, 125])
def test_ambiguous_or_invalid_soil_values_never_fall_back(entry):
    from app.services.runtime_spec import _bind_soil_bearing

    with pytest.raises(ValueError, match="soil_bearing_kpa"):
        _bind_soil_bearing({"engineering": {"soil_bearing_kpa": entry}, "civil": {"soil_bearing_kpa": 110}}, {})


def test_equal_priority_pump_aliases_require_agreement():
    from copy import deepcopy

    spec = {"engineering": {"pump_head_m": {"value": 27, "source": "user"}},
            "sanitary": {"storage.pump_head_m": {"value": 20, "source": "system_default"},
                         "storage": {"pump_head_m": {"value": 27, "source": "engineer"}, "other": 2}}}
    before = deepcopy(spec)
    runtime = compile_runtime_house_spec(_make_stub_spec(spec), [])
    assert spec == before
    assert runtime.sanitary["storage"] == {"pump_head_m": 27, "other": 2}
    assert runtime.sanitary["storage.pump_head_m"] == 27
    spec["sanitary"]["storage"]["pump_head_m"]["value"] = 19
    with pytest.raises(ValueError, match="pump_head_m"):
        compile_runtime_house_spec(_make_stub_spec(spec), [])


@pytest.mark.parametrize("profile", ["residential_brief_v1", "legacy", None])
def test_sparse_and_compiled_program_use_same_profile(profile):
    from src.ai.nlp.spec_compiler import SpecCompiler

    mapping = {"program": {"residential_brief_profile": profile}} if profile else {"program": {}}
    compiled = SpecCompiler([]).compile(mapping, {})
    expected = (2, 0) if profile == "residential_brief_v1" else (1, 1)
    for data in (compiled, mapping):
        rt = compile_runtime_house_spec(_make_stub_spec(data), [])
        assert (rt.floors.value, rt.car_count.value) == expected
        for field in (rt.car_count, rt.floors):
            assert field.provenance.is_assumption
            assert field.provenance.source == FieldSource.SYSTEM_DEFAULT
            if profile == "residential_brief_v1":
                assert field.provenance.source_ref == profile


def test_residential_revision_keeps_explicit_zero_and_storeys():
    _, old, _ = _brief_runtime("บ้านชั้นเดียว ไม่เอาที่จอดรถ")
    _, _, changed = _brief_runtime("งบ 2 ล้าน", previous=old)
    assert (changed.floors.value, changed.car_count.value) == (1, 0)
    assert not changed.car_count.provenance.is_assumption
    assert not changed.floors.provenance.is_assumption


def test_explicit_roof_and_slope_beat_profile_for_geometry_and_runtime():
    from app.services.runtime_spec import roof_spec_input
    spec = {"roof": {"type": {"value": "hip_roof", "source": "profile"},
                     "slope": {"value": 25, "source": "system_default"}, "roof_slope": 32},
            "program": {"roof_type": "mono_pitch"}}
    runtime = compile_runtime_house_spec(_make_stub_spec(spec), [])
    assert runtime.roof_type.value == "mono_pitch"
    assert roof_spec_input(spec, "type", "roof_type")[0] == ("program", "roof_type")
    assert roof_spec_input(spec, "slope", "roof_slope")[1]["value"] == 32
    defaults = compile_runtime_house_spec(_make_stub_spec({}), [])
    assert defaults.roof_type.value == "gable_roof"
    assert defaults.roof_type.provenance.is_assumption


@pytest.mark.parametrize(("spec", "requested", "region", "source", "mode"), [
    ({"site": {"province": "เชียงใหม่"}}, None, "north", "province", "isolated"),
    ({"site": {"province": "เชียงใหม่"}}, "central_bkk", "north", "province", "isolated"),
    ({"site": {"province": "กรุงเทพมหานคร"}}, "south", "central_bkk", "province", "pile_cap"),
    ({"site": {}}, "south", "south", "requested_region", "isolated"),
    ({"program": {"region_code": {"value": "east"}}}, None, "east", "requested_region", "isolated"),
    ({}, None, "central_bkk", "reference_region", "pile_cap"),
    (None, None, "central_bkk", "reference_region", "pile_cap"),
])
def test_draft_soil_follows_the_site_and_never_exceeds_the_limit_without_a_report(spec, requested, region, source, mode):
    from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
    from app.services.runtime_spec import apply_draft_soil, draft_soil_basis

    basis = draft_soil_basis(spec, requested)
    assert (basis["region_code"], basis["source"]) == (region, source)
    house: dict = {}
    note = apply_draft_soil(house, basis)
    soil = resolve_civil_v2_profile(house)["soil"]
    assert soil["allowable_bearing_kpa"] == 50 and soil["source_status"] == "profile_assumed" and soil["soil_test_required"]
    assert house["civil"]["foundation_mode"] == mode
    assert "50 kPa" in note and "ยังไม่มีผลเจาะสำรวจดิน" in note
    assert ("จังหวัดเชียงใหม่" in note) is (basis["province"] == "เชียงใหม่")
    # A value from the project stays, whether it is higher or lower than the draft value.
    for given in (35, 140):
        declared = {"civil": {"soil_bearing_kpa": given, "soil_report_verified": True}}
        assert apply_draft_soil(declared, basis) is None
        assert resolve_civil_v2_profile(declared)["soil"]["allowable_bearing_kpa"] == given
    with pytest.raises(ValueError, match="draft soil rule"):
        apply_draft_soil({}, {**basis, "rule": "other"})
