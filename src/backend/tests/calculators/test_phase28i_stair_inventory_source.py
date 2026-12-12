"""Real immutable API input -> engine -> placement stair-control acceptance."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
import uuid

import pytest
import pytest_asyncio

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.electrical_placement_model import build_electrical_placement_model
from app.services.mep_design_basis import build_mep_design_basis
from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry
from tests.helpers.report_stair_lighting import stair_floor_coverage


@pytest_asyncio.fixture
async def actual_stair_source() -> dict[str, Any]:
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_site_equipment_api_input_20261023.json").read_bytes()
    assert sha256(raw).hexdigest() == "bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a"
    run = json.loads(raw)["run"]
    snapshot = run["input_snapshot"]
    before = deepcopy(snapshot)
    architecture = snapshot["architecture_geometry"]
    assert (architecture["project_id"], architecture["design_run_id"]) == (run["project_id"], run["id"])
    assert {r["source_spec_id"] for r in architecture["rooms"] + architecture["floors"]} == {architecture["spec_id"]}
    floors = {row["id"]: row["floor_number"] for row in architecture["floors"]}
    rooms = [{**row, "type": row["room_type"], "floor_number": floors[row["floor_id"]]}
             for row in architecture["rooms"]]
    vertices = architecture["boundaries"]
    for room in rooms:
        room["boundary_points"] = [{"x_m": row["x_m"], "y_m": row["y_m"]}
                                   for row in sorted(vertices, key=lambda row: row["vertex_order"])
                                   if row["room_id"] == room["id"]]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(architecture["openings"])
    basis = build_mep_design_basis(snapshot)
    spec["electrical_spatial_source"] = deepcopy(basis["electrical_spatial_source"])
    spec_before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [] and set(result.discipline_results.values()) == {"ok"}, result.errors
    results = result.to_dict()
    columns = ((results.get("civil") or {}).get("civil_v2") or {}).get("columns") or []
    circuits = enrich_mep_calculations_with_geometry(
        results, rooms=rooms, geom_data={"room_boundary_vertices": vertices},
    )["electrical"]["circuits"]
    settings = snapshot["electrical"]
    assert settings["outlets.height_default"]["unit"] == settings["lighting.switch_height"]["unit"] == "mm"
    model = build_electrical_placement_model(
        outlet_mounting_height_m=settings["outlets.height_default"]["value"] / 1000,
        switch_mounting_height_m=settings["lighting.switch_height"]["value"] / 1000,
        design_run_id=uuid.UUID(run["id"]), circuits=circuits, rooms=rooms,
        walls=architecture["walls"], openings=architecture["openings"],
        column_coords=[(float(c["x_m"]), float(c["y_m"])) for c in columns],
        source_model_hash=sha256(json.dumps(circuits, sort_keys=True).encode()).hexdigest(),
    )
    assert model.issues == (), f"Placement producer failed before stair assertion: {model.issues}"
    assert snapshot == before and spec == spec_before
    by_room = {row["id"]: row["floor_id"] for row in rooms}
    devices = [{"id": str(row.id), "device_type": row.device_type, "room_id": row.room_id,
                "floor_id": row.floor_id if row.room_id is None else by_room[row.room_id],
                "x_m": row.x_m, "y_m": row.y_m, "properties": row.properties,
                "circuit_id": row.circuit_key} for row in model.placements]
    assert len(devices) == len({row["id"] for row in devices})
    return {"architecture": architecture, "devices": devices, "circuits": circuits,
            "profile": basis["effective_rules"]["electrical"]}


@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("criterion", ["light_ids", "controlled_stair_light_ids"])
def test_current_actual_source_has_stair_lights_and_control_targets(actual_stair_source, floor_number, criterion):
    actual = actual_stair_source
    coverage = stair_floor_coverage(actual["architecture"], actual["devices"], floor_number)
    assert all(len(row[criterion]) == 1 for row in coverage), f"ST1/ST2 missing actual stair {criterion}: {coverage}"


def test_current_actual_stair_controls_share_one_circuit_and_exact_cross_floor_targets(actual_stair_source):
    actual = actual_stair_source
    floors = {row["id"]: row["floor_number"] for row in actual["architecture"]["floors"]}
    for shaft in actual["architecture"]["ancillary_geometry"]["stair_shafts"]:
        served = set(range(shaft["bottom_floor_number"], shaft["top_floor_number"] + 1))
        lights = {identity for number in served
                  for coverage in stair_floor_coverage(actual["architecture"], actual["devices"], number)
                  if coverage["shaft_id"] == shaft["id"] for identity in coverage["light_ids"]}
        assert len(lights) == len(served), "ST2: no source-complete stair light group"
        switches = [row for row in actual["devices"] if row["device_type"] == "switch"
                    and set(row["properties"].get("controlled_device_ids", [])) == lights]
        assert len(switches) == 2 and {floors[row["floor_id"]] for row in switches} == served
        assert all(row["properties"].get("switch_topology") == "two_location" for row in switches), (
            "ST2: shared target IDs do not by themselves prove two-location switching")
        members = switches + [row for row in actual["devices"] if row["id"] in lights]
        assert len({row["circuit_id"] for row in members}) == 1, "ST2: switch joins independent circuits"
        assert all(row["room_id"] is None for row in members), "ST2: borrowed Room is not stair ownership"
        groups = {row["properties"].get("control_group_id") for row in members}
        assert len(groups) == 1 and None not in groups
        assert all(row["properties"].get("stair_shaft_id") == shaft["id"] for row in members)


def test_current_actual_stair_loads_count_real_lights_in_engine_w_and_va(actual_stair_source):
    actual = actual_stair_source
    expected = sum(shaft["top_floor_number"] - shaft["bottom_floor_number"] + 1
                   for shaft in actual["architecture"]["ancillary_geometry"]["stair_shafts"])
    stair = [row for row in actual["circuits"] if row["type"] == "lighting"
             and row["source_ref"].get("stair_shaft_id")]
    assert sum(row["quantity"] for row in stair) == expected, "ST3: stair lights absent from calculated load inventory"
    profile = actual["profile"]
    for circuit in stair:
        assert circuit["room_ids"] == circuit["source_room_ids"] == []
        assert circuit["power_w"] == pytest.approx(circuit["quantity"] * profile["watt_per_point"], abs=.005)
        assert circuit["connected_load_va"] == pytest.approx(
            round(circuit["quantity"] * profile["watt_per_point"] / profile["power_factor"], 2), abs=.005)
        assert sum(row["device_type"] == "light" and row["circuit_id"] == circuit["circuit_id"]
                   for row in actual["devices"]) == circuit["quantity"]


def test_actual_calculated_stair_description_uses_source_label_and_keeps_full_identity(actual_stair_source):
    actual = actual_stair_source
    shafts = {row["id"]: row for row in actual["architecture"]["ancillary_geometry"]["stair_shafts"]}
    stair = [row for row in actual["circuits"] if row["source_ref"].get("stair_shaft_id")]
    assert len(stair) == len(shafts) == 1
    for circuit in stair:
        shaft = shafts[circuit["source_ref"]["stair_shaft_id"]]
        assert circuit["name"] == f"Stair Lighting {shaft['shaft_label']}", "STAIR_VISIBLE_NAME_IS_TECHNICAL_UUID"
        group = circuit["stair_lighting_group"]
        assert group["stair_label"] == shaft["shaft_label"]
        assert group["stair_shaft_id"] == shaft["id"]
        assert circuit["source_ref"]["control_group_id"] == group["control_group_id"]
        assert circuit["source_ref"]["stair_geometry_sha256"] == shaft["properties"]["stair_geometry"]["geometry_sha256"]


def test_current_actual_stair_work_preserves_real_room_locks_and_total_count(actual_stair_source):
    actual = actual_stair_source
    for kind, expected_rooms in (("bedroom", 3), ("bathroom", 2)):
        rooms = [row for row in actual["architecture"]["rooms"] if row["room_type"] == kind]
        assert len(rooms) == expected_rooms
        assert all(sum(row["device_type"] == "light" and row["room_id"] == room["id"]
                       for row in actual["devices"]) == 1 for room in rooms)
    assert sum(row["device_type"] == "light" for row in actual["devices"]) == sum(
        row["quantity"] for row in actual["circuits"] if row["type"] == "lighting")


def test_stair_reader_rejects_literal_none_room_without_discarding_actual_site_pump(actual_stair_source):
    actual = actual_stair_source
    devices = deepcopy(actual["devices"])
    pumps = [row for row in devices if row["device_type"] == "pump"]
    assert len(pumps) == 1 and pumps[0]["room_id"] is None
    pumps[0]["room_id"] = "None"
    with pytest.raises(KeyError) as stopped:
        stair_floor_coverage(actual["architecture"], devices, 1)
    assert stopped.value.args == ("None",)


@pytest.mark.parametrize("corruption", ["quantity", "foreign_group", "outside_landing", "borrowed_room"])
def test_stair_placement_rejects_corrupted_calculated_scope(actual_stair_source, corruption):
    from app.services.electrical_placement_model import _stair_placements

    circuit = deepcopy(next(row for row in actual_stair_source["circuits"]
                            if row.get("stair_lighting_group")))
    if corruption == "quantity":
        circuit["quantity"] += 1
    elif corruption == "foreign_group":
        circuit["stair_lighting_group"]["control_group_id"] = str(uuid.uuid4())
    elif corruption == "outside_landing":
        circuit["stair_lighting_group"]["floor_locations"][0]["light_anchor_m"]["x_m"] += 100
    else:
        circuit["room_ids"] = [actual_stair_source["architecture"]["rooms"][0]["id"]]
    with pytest.raises(ValueError, match="ELECTRICAL_STAIR_PLACEMENT_SOURCE_INVALID"):
        _stair_placements(circuit, design_run_id=uuid.uuid4(), source_model_hash="corrupted-scope")
