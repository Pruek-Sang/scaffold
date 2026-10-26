"""Actual recorded room inventory resolves explicit equipment labels without invented owners."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.mep_design_basis import build_mep_design_basis


def actual_spec():
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_site_equipment_api_input_20261023.json").read_bytes()
    assert sha256(raw).hexdigest() == "bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a"
    snapshot = json.loads(raw)["run"]["input_snapshot"]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    spec["electrical_spatial_source"] = build_mep_design_basis(snapshot)["electrical_spatial_source"]
    return spec


@pytest.mark.asyncio
@pytest.mark.parametrize("label,room_name", [
    ("AC Living", "Living Room"), ("AC Bedroom 1", "Bedroom 1"),
    ("A/C Bedroom 2", "Bedroom 2"), ("Air Conditioner Kitchen", "Kitchen"),
])
async def test_explicit_ac_label_binds_one_actual_room_and_retains_load(label, room_name):
    spec = actual_spec()
    expected = next(row for row in spec["rooms"] if row["name"] == room_name)
    spec["electrical"]["loads"] = [{"id": "explicit-user-equipment", "name": label,
                                    "type": "air_conditioner", "quantity": 2, "power_w": 1800.}]
    before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [], result.errors
    circuits = [row for row in result.electrical["circuits"] if row["type"] == "air_conditioner"]
    assert len(circuits) == 1
    circuit = circuits[0]
    assert circuit["room_ids"] == circuit["source_room_ids"] == [expected["id"]], "EXPLICIT_AC_OWNER_NOT_RESOLVED"
    assert circuit["floor_number"] == expected["floor_number"]
    assert circuit["quantity"] == 2 and circuit["power_w"] == 3600.
    assert circuit["load_id"] == "explicit-user-equipment" and circuit["name"] == label
    assert circuit["source_ref"]["ownership_status"] == "derived_preliminary"
    assert circuit["source_ref"]["ownership_policy_id"] == "residential-explicit-load-owner/1"
    assert circuit["source_ref"]["source_table"] == "bim.project_specs"
    assert circuit["source_ref"]["source_field"] == "electrical.loads[0]"
    assert expected["id"] in {row["room_id"] for row in result.hvac["ac_rooms"]}
    assert spec == before


@pytest.mark.asyncio
@pytest.mark.parametrize("label", ["AC Bedroom", "AC Unspecified Room", "AC Unit 5000"])
async def test_unresolved_equipment_label_never_borrows_room(label):
    spec = actual_spec()
    spec["electrical"]["loads"] = [{"name": label, "type": "air_conditioner", "power_w": 1800.}]
    result = await calculate_house(spec)
    assert result.errors == []
    circuit = next(row for row in result.electrical["circuits"] if row["type"] == "air_conditioner")
    assert circuit["room_ids"] == [], "Ambiguous/missing source became a fabricated owner"


@pytest.mark.asyncio
async def test_explicit_owner_id_has_priority_over_display_name():
    spec = actual_spec()
    owner = next(row for row in spec["rooms"] if row["name"] == "Bedroom 3")
    spec["electrical"]["loads"] = [{"name": "AC Living", "type": "air_conditioner", "power_w": 1800.,
                                    "room_ids": [owner["id"]], "floor_number": owner["floor_number"]}]
    result = await calculate_house(spec)
    assert result.errors == []
    circuit = next(row for row in result.electrical["circuits"] if row["type"] == "air_conditioner")
    assert circuit["room_ids"] == [owner["id"]]


def test_owner_resolution_is_order_independent_and_ambiguous_names_stay_unassigned():
    from app.services.calculators.electrical_ownership import resolve_explicit_load_owner
    from app.services.mep_design_basis import effective_mep_rules

    spec = actual_spec()
    policy = effective_mep_rules(spec, "electrical")["explicit_load_ownership_policy"]
    load = {"name": "AC Bedroom 1", "type": "air_conditioner", "power_w": 1800.}
    rooms = spec["rooms"]
    resolved = resolve_explicit_load_owner(load, rooms, policy)
    assert resolved == resolve_explicit_load_owner(load, list(reversed(rooms)), policy)
    owner = next(row for row in rooms if row["name"] == "Bedroom 1")
    duplicate = {**owner, "id": "another-source-room", "floor_number": owner["floor_number"] + 1}
    assert not resolve_explicit_load_owner(load, [*rooms, duplicate], policy).get("room_ids")
    restricted = {**load, "floor_number": owner["floor_number"]}
    assert resolve_explicit_load_owner(restricted, [*rooms, duplicate], policy)["room_ids"] == [owner["id"]]
    wrong_floor = {**load, "floor_number": owner["floor_number"] + 4}
    assert not resolve_explicit_load_owner(wrong_floor, rooms, policy).get("room_ids")
    foreign = {**load, "room_ids": ["foreign-room-id"]}
    assert resolve_explicit_load_owner(foreign, rooms, policy) == foreign


def test_owner_resolution_policy_is_frozen_and_hash_sensitive():
    from app.services.mep_design_basis import hash_mep_design_basis

    basis = build_mep_design_basis(actual_spec())
    before = deepcopy(basis)
    assert basis["effective_rules"]["electrical"]["explicit_load_ownership_policy"] == {
        "profile_id": "residential-explicit-load-owner/1",
        "equipment_prefixes": {"air_conditioner": ["air conditioner", "a/c", "ac"]},
        "room_type_aliases": {"living": "living_room", "dining": "dining_room", "utility": "utility_room"},
    }
    changed = deepcopy(basis)
    changed["effective_rules"]["electrical"]["explicit_load_ownership_policy"]["equipment_prefixes"]["air_conditioner"].append("cooling")
    assert hash_mep_design_basis(changed) != basis["design_basis_hash"]
    assert basis == before
