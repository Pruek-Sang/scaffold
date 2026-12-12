from copy import deepcopy

import pytest

from app.services.calculators.orchestrator import (
    HouseCalculationResult,
    _calc_electrical,
    _calc_hvac,
)
from app.services.mep_design_basis import effective_mep_rules
from src.ai.rag.brief_contract import _follow_up_questions, map_brief_text


def _house(electrical, profile):
    return {
        "rooms": [{"id": "r1", "name": "Bedroom", "type": "bedroom", "floor_number": 1,
                   "area_m2": 10.5, "width": 3.0, "length": 3.5}],
        "electrical": electrical,
        "standard_profile": {"version": "2026-v1", "rules": {"electrical": profile}},
    }


@pytest.mark.parametrize(("electrical", "profile", "expected_v", "pf"), [
    ({}, {"voltage": 220, "voltage_ln": 230}, 230, 0.85),
    ({"supply": {"phases": 3, "line_voltage": 400, "voltage": 231}}, {}, 231, 0.85),
    ({"supply.voltage": {"source": "engineer", "value": 225, "unit": "V"},
      "load_calc.power_factor": {"source": "engineer", "value": 0.9}}, {}, 225, 0.9),
    ({"voltage": 220, "pf": 0.8}, {"voltage_ln": 230}, 220, 0.8),
    ({"voltage_ln": 232}, {"power_factor": 0.9}, 232, 0.9),
    ({"supply.voltage": {"value": 230, "source": "system_default"}}, {"voltage_ln": 235}, 235, 0.85),
    ({"supply": {"voltage": 220}, "supply.voltage": {"value": 230, "source": "system_default"}}, {}, 220, 0.85),
])
def test_ac_load_uses_same_ln_and_pf_as_branch(electrical, profile, expected_v, pf):
    spec = _house(electrical, profile)
    before = deepcopy(spec)
    first = HouseCalculationResult()
    first.hvac = _calc_hvac(spec)
    panel = _calc_electrical(spec, first)
    load = first.hvac["ac_rooms"][0]["circuit_load"]
    branch, = [row for row in panel["circuits"] if row["type"] == "air_conditioner"]
    assert panel["voltage_ln"] == load["voltage"] == expected_v
    assert load["pf"] == pf
    assert branch["current_a"] == load["current_a"] == round(load["power_w"] / (expected_v * pf), 2)
    assert branch["conductor_count"] == 3
    assert spec == before


@pytest.mark.parametrize("override", [
    {"voltage_ln": 231, "supply": {"voltage": 230}},
    {"supply.voltage": {"value": 230, "unit": "kV", "source": "engineer"}},
    {"supply.voltage": {"value": 0, "source": "user"}},
    {"load_calc.power_factor": True},
    {"voltage_ln": float("nan")},
])
def test_bad_or_conflicting_basis_is_never_silently_substituted(override):
    spec = _house(override, {})
    with pytest.raises(ValueError, match="design basis"):
        _calc_hvac(spec)
    with pytest.raises(ValueError, match="design basis"):
        _calc_electrical(spec, HouseCalculationResult())


def test_missing_profile_conductors_use_frozen_branch_rules():
    spec = _house({}, {"phase": "single", "voltage": 220, "voltage_ln": 230})
    rules = effective_mep_rules(spec, "electrical")
    assert (rules["branch_conductor_count_1ph"], rules["branch_conductor_count_3ph"]) == (3, 5)


@pytest.mark.parametrize("count", [0, -1, 2, 3.5, True])
def test_invalid_explicit_conductors_cannot_fall_back_or_truncate(count):
    spec = _house({"loads": [{"name": "Outlet", "type": "power_outlets", "power_w": 150,
                              "quantity": 1, "conductor_count": count}]}, {})
    with pytest.raises(ValueError, match="conductor_count"):
        _calc_electrical(spec, HouseCalculationResult())


def test_engineering_review_remains_internal_without_customer_confirmation():
    result = map_brief_text("บ้านชั้นเดียว 2 ห้องนอน 1 ห้องน้ำ อยู่ 3 คน ที่ดิน 60 ตร.ว. งบ 1.8 ล้าน")
    assert "engineer_default_confirmation" in result.unresolved
    assert _follow_up_questions(["engineer_default_confirmation"], result.mapping) == []
    assert _follow_up_questions(["north_direction", "engineer_default_confirmation"]) == (
        _follow_up_questions(["north_direction"])
    )
    assert not any("engineer" in q.lower() for q in result.follow_up_questions)


@pytest.mark.parametrize("decision", ["accepted", "declined"])
def test_customer_choice_is_not_an_engineering_signoff(decision):
    from src.ai.contracts.brief_state_contract import apply_engineer_confirmation_decision
    from src.ai.rag.brief_contract import _compute_source_status

    data = map_brief_text("บ้านชั้นเดียว").mapping
    apply_engineer_confirmation_decision(data, decision)
    status = _compute_source_status(data, [])
    assert status["engineering.engineer_confirmation_status"] == "preliminary"
    assert status["engineering.engineer_ack"] == "preliminary"
    assert data["defaults"]["soil_bearing"]["status"] == "engineer_review"


def test_engineering_only_response_does_not_ask_for_a_customer_reply():
    from app.api.brief import _compose_response_text

    text = _compose_response_text(["engineer_default_confirmation"], 2)
    assert "รอวิศวกร" in text
    assert "กรุณา" not in text
    assert "กรุณา" in _compose_response_text(["north_direction", "engineer_default_confirmation"], 2)


def test_typed_supply_survives_the_runtime_adapter():
    from types import SimpleNamespace

    from app.services.runtime_spec import compile_runtime_house_spec

    def adapt(volts, unit, source):
        data = {"electrical": {"supply": {"voltage": {"value": volts, "unit": unit, "source": source}}}}
        model = compile_runtime_house_spec(SimpleNamespace(spec_json=data), [], standard_profile={
            "rules": {"electrical": {"voltage_ln": 235}},
        })
        return model.to_calculator_payload()

    default = adapt(230, "V", "system_default")
    assert _calc_electrical(default, HouseCalculationResult())["voltage_ln"] == 235
    override = adapt(220, "V", "engineer")
    assert _calc_electrical(override, HouseCalculationResult())["voltage_ln"] == 220
    with pytest.raises(ValueError, match="design basis"):
        _calc_electrical(adapt(230, "kV", "user"), HouseCalculationResult())


def test_ac_and_lighting_use_one_declared_power_factor():
    spec = _house({"load_calc.power_factor": {"value": 0.9, "source": "engineer"}}, {})
    panel = _calc_electrical(spec, HouseCalculationResult())
    lights = [c for c in panel["circuits"] if c["type"] == "lighting"]
    assert lights
    for circuit in lights:
        assert circuit["load_va"] == round(circuit["power_w"] / 0.9, 2)


def test_technical_values_from_customer_text_are_not_certified():
    result = map_brief_text("บ้านชั้นเดียว pump head = 27 m")
    assert result.mapping["engineering"]["pump_head_m"] == 27
    assert result.source_status["engineering.pump_head_m"] == "preliminary"
    assert result.source_status["defaults.pump_head_m"] == "preliminary"
