"""Real recorded input exercises stair inventory before downstream placement."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.mep_design_basis import build_mep_design_basis


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit_room_light", [False, True])
async def test_stair_engine_inventory_survives_explicit_room_lighting(explicit_room_light):
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_site_equipment_api_input_20261023.json").read_bytes()
    assert sha256(raw).hexdigest() == "bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a"
    snapshot = json.loads(raw)["run"]["input_snapshot"]
    basis = build_mep_design_basis(snapshot)
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    spec["electrical_spatial_source"] = deepcopy(basis["electrical_spatial_source"])
    profile = basis["effective_rules"]["electrical"]
    if explicit_room_light:
        room = next(row for row in spec["rooms"] if row["type"] == "bedroom")
        spec["electrical"].setdefault("loads", []).append({
            "name": "Explicit bedroom light", "type": "lighting", "quantity": 1,
            "power_w": profile["watt_per_point"],
            "connected_load_va": profile["watt_per_point"] / profile["power_factor"],
            "floor_number": room["floor_number"], "room_ids": [room["id"]],
            "device_counts_by_room": {room["id"]: 1},
        })
    before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [], result.errors
    assert spec == before
    circuits = result.to_dict()["electrical"]["circuits"]
    shafts = spec["electrical_spatial_source"]["stair_shafts"]
    for shaft in shafts:
        matches = [row for row in circuits
                   if row["source_ref"].get("stair_shaft_id") == shaft["id"]]
        assert len(matches) == 1, (
            f"ST3_ENGINE_STAIR_CIRCUIT_MISSING: shaft={shaft['id']} "
            f"explicit_room_light={explicit_room_light} actual={len(matches)}")
        circuit = matches[0]
        count = shaft["top_floor_number"] - shaft["bottom_floor_number"] + 1
        assert circuit["quantity"] == count
        assert circuit["floor_number"] == shaft["bottom_floor_number"]
        assert circuit["room_ids"] == []
        assert circuit["power_w"] == pytest.approx(count * profile["watt_per_point"], abs=.005)
        assert circuit["connected_load_va"] == pytest.approx(
            round(count * profile["watt_per_point"] / profile["power_factor"], 2), abs=.005)
    if explicit_room_light:
        explicit = [row for row in circuits if row["name"] == "Explicit bedroom light"]
        assert len(explicit) == 1
        assert explicit[0]["quantity"] == 1
