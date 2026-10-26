"""Real recorded-input calculations for explicit and preliminary AC eligibility."""
from __future__ import annotations

from copy import deepcopy
import json
from typing import Any

import pytest

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import _calc_hvac, calculate_house
from app.services.mep_design_basis import build_mep_design_basis, hash_mep_design_basis
from tests.calculators.test_phase28i_report_source_regressions import (
    recorded_input as recorded_input,
)


POLICY = {"profile_id": "residential-conditioned-room-intent/1",
          "room_types": ["bedroom", "living_room", "dining_room"]}


@pytest.fixture
def source_spec(recorded_input: dict[str, Any]) -> dict[str, Any]:
    return RuntimeHouseSpec.model_validate(recorded_input["runtime_snapshot"]).to_calculator_payload()


def test_actual_basis_hash_survives_json_keys_without_rounding_or_losing_values(source_spec):
    basis = build_mep_design_basis(source_spec)
    before = deepcopy(basis)
    transported = json.loads(json.dumps(basis, ensure_ascii=False))
    assert hash_mep_design_basis(transported) == basis["design_basis_hash"], "MEP_BASIS_JSON_KEY_HASH_DRIFT"
    assert basis["hash_profile"] == "json-string-keys-sorted/1"
    table = transported["calculation_profiles"]["electrical"]["resistance_table_ohm_per_km"]
    key = next(iter(table))
    table[key] = float(table[key]) + .000001
    assert hash_mep_design_basis(transported) != basis["design_basis_hash"]
    assert basis == before


def test_basis_hash_rejects_duplicate_serialized_keys_instead_of_dropping_a_value(source_spec):
    basis = build_mep_design_basis(source_spec)
    basis["calculation_profiles"]["electrical"]["ambiguous_table"] = {1.5: 10., "1.5": 20.}
    with pytest.raises(ValueError, match="MEP_DESIGN_BASIS_DUPLICATE_JSON_KEY:1.5"):
        hash_mep_design_basis(basis)


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_basis_hash_rejects_non_json_engineering_numbers(source_spec, invalid):
    basis = build_mep_design_basis(source_spec)
    basis["electrical"]["voltage"] = invalid
    with pytest.raises(ValueError):
        hash_mep_design_basis(basis)


@pytest.mark.asyncio
@pytest.mark.parametrize("aliases", [False, True])
async def test_recorded_default_ac_inventory_is_exactly_five_eligible_rooms(source_spec, aliases):
    if aliases:
        aliases_by_type = {"living_room": " Living ", "dining_room": "DINING", "bedroom": "BEDROOM"}
        for room in source_spec["rooms"]:
            room["type"] = aliases_by_type.get(room["type"], room["type"])
    before = deepcopy(source_spec)
    wanted = {str(row["id"]) for row in source_spec["rooms"]
              if str(row["type"]).strip().lower() in {"bedroom", "living", "living_room", "dining", "dining_room"}}
    assert len(wanted) == 5
    result = await calculate_house(source_spec)
    assert result.errors == []
    actual = {str(row["room_id"]) for row in result.hvac["ac_rooms"]}
    assert actual == wanted, f"R16_AC_DEFAULT_WRONG_ROOMS:{actual - wanted}"
    assert len(result.hvac["ac_rooms"]) == 5
    ac = [row for row in result.electrical["circuits"] if row["type"] == "air_conditioner"]
    assert len(ac) == 5 and all(row["quantity"] == 1 for row in ac)
    assert {room_id for row in ac for room_id in row["source_room_ids"]} == wanted
    assert result.hvac["conditioning_policy"] == POLICY
    assert all(row["source_ref"]["conditioning_policy"] == POLICY for row in ac)
    assert all(row["conditioning_basis"] == "preliminary_room_policy" for row in result.hvac["ac_rooms"])
    assert result.electrical["total_connected_va"] == pytest.approx(
        sum(row["connected_load_va"] for row in result.electrical["circuits"]), abs=.02)
    assert result.electrical["total_demand_va"] == pytest.approx(
        sum(row["demand_load_va"] for row in result.electrical["circuits"]), abs=.02)
    assert source_spec == before


def test_conditioning_policy_is_frozen_hash_visible_and_not_shared_mutable_state(source_spec):
    before = deepcopy(source_spec)
    basis = build_mep_design_basis(source_spec)
    assert basis["effective_rules"].get("hvac", {}).get("conditioning_policy") == POLICY
    assert hash_mep_design_basis(basis) == basis["design_basis_hash"]
    changed = deepcopy(source_spec)
    changed.setdefault("standard_profile", {}).setdefault("rules", {})["hvac"] = {
        "conditioning_policy": {"profile_id": "explicit-kitchen-policy/1",
                                "room_types": [*POLICY["room_types"], "kitchen"]}}
    overridden = build_mep_design_basis(changed)
    assert overridden["design_basis_hash"] != basis["design_basis_hash"]
    expected = {str(room["id"]) for room in changed["rooms"]
                if room["type"] in {"bedroom", "living_room", "dining_room", "kitchen"}}
    assert {str(row["room_id"]) for row in _calc_hvac(changed)["ac_rooms"]} == expected
    assert len(expected) == 6
    overridden["effective_rules"]["hvac"]["conditioning_policy"]["room_types"].clear()
    assert build_mep_design_basis(source_spec)["effective_rules"]["hvac"]["conditioning_policy"] == POLICY
    assert source_spec == before


@pytest.mark.asyncio
@pytest.mark.parametrize("room_link", ["room_id", "room_ids"])
async def test_explicit_kitchen_equipment_is_not_removed_or_replaced(source_spec, room_link):
    kitchen = next(row for row in source_spec["rooms"] if row["type"] == "kitchen")
    selected = str(kitchen["id"])
    source_spec["electrical"]["loads"] = [{"circuit_id": "AC-OWNER-KITCHEN",
        "name": "Owner kitchen AC", "type": "air_conditioner", "power_w": 1800.,
        "quantity": 2, "power_factor": .8, "demand_factor": .75,
        room_link: selected if room_link == "room_id" else [selected]}]
    before = deepcopy(source_spec)
    result = await calculate_house(source_spec)
    assert result.errors == []
    ac = [row for row in result.electrical["circuits"] if row["type"] == "air_conditioner"]
    assert len(ac) == 1
    assert ac[0]["circuit_id"] == "AC-OWNER-KITCHEN"
    assert ac[0]["source_room_ids"] == [selected] and ac[0]["quantity"] == 2
    assert ac[0]["unit_power_w"] == 1800. and ac[0]["power_w"] == 3600.
    assert ac[0]["connected_load_va"] == 4500. and ac[0]["demand_load_va"] == 3375.
    explicit = [row for row in result.hvac["ac_rooms"] if str(row["room_id"]) == selected]
    assert len(explicit) == 1 and explicit[0].get("conditioning_basis") == "explicit_load_room"
    assert source_spec == before


def test_empty_frozen_policy_disables_default_ac_without_rewriting_rooms(source_spec):
    source_spec.setdefault("standard_profile", {}).setdefault("rules", {})["hvac"] = {
        "conditioning_policy": {"profile_id": "no-default-conditioning/1", "room_types": []}}
    before = deepcopy(source_spec)
    hvac = _calc_hvac(source_spec)
    assert hvac["ac_rooms"] == [] and hvac["total_btu"] == 0
    assert source_spec == before


@pytest.mark.parametrize("policy", [None, {}, {"profile_id": "", "room_types": ["bedroom"]},
    {"profile_id": "invalid/1", "room_types": "bedroom"},
    {"profile_id": "invalid/1", "room_types": ["bedroom", False]},
    {"profile_id": "invalid/1", "room_types": [""]}])
def test_malformed_frozen_policy_cannot_silently_enable_ac(source_spec, policy):
    source_spec.setdefault("standard_profile", {}).setdefault("rules", {})["hvac"] = {
        "conditioning_policy": policy}
    with pytest.raises(ValueError, match="HVAC_CONDITIONING_POLICY_INVALID"):
        _calc_hvac(source_spec)
