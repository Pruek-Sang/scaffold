"""Real captured calculator locations survive missing CAD projections."""
from __future__ import annotations

from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

import pytest

from app.services.generators.base import GeneratorInput
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.mep_dxf_mapper import (
    _map_electrical_devices, synchronize_dxf_composition_with_mep,
)


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_expanded_sanitary_source_20261025.json"


def _actual_source():
    body = FIXTURE.read_bytes()
    assert sha256(body).hexdigest() == "308fd51a230aee7424b347b6261fbf67abefa5de513f1127fa3a4fd59a64bd7b"
    return GeneratorInput.from_dict(json.loads(body))


def _encoded(source):
    return json.dumps(asdict(source), sort_keys=True, default=str)


@pytest.mark.parametrize("missing_projection", (False, True))
def test_actual_site_pump_keeps_frozen_location_identity_and_single_quantity(missing_projection):
    source = _actual_source()
    before = _encoded(source)
    topology, _ = build_electrical_models(source)
    topology_before = topology.to_payload()
    raw, = [row for row in source.calc_results["electrical"]["circuits"] if row["type"] == "pump"]
    location, = raw["spatial_placements"]
    persisted, = [row for row in source.dxf_composition.devices if row.device_type == "pump"]
    assert raw["quantity"] == raw["source_ref"]["quantity"] == 1
    assert raw["room_ids"] == [] and len(location["service_room_ids"]) == 2
    composition = replace(source.dxf_composition, devices=[
        row for row in source.dxf_composition.devices if not missing_projection or row.id != persisted.id])
    actual = _map_electrical_devices(source, composition, topology, topology_before["model_hash"])
    pump, = [row for row in actual if row.circuit_id == raw["circuit_id"] and row.device_type == "pump"]
    assert (pump.x_mm, pump.y_mm) == (location["x_m"]*1000, location["y_m"]*1000), "SITE_FALLBACK_FROZEN_POSITION"
    assert pump.id == persisted.id and pump.label == persisted.label
    assert pump.floor_number == location["floor_number"] and pump.room_id is None
    assert pump.mounting == "floor" and pump.properties["floor_id"] == location["floor_id"]
    assert all(pump.properties[key] == value for key, value in location.items())
    normal = _map_electrical_devices(source, source.dxf_composition, topology, topology_before["model_hash"])
    assert [row for row in actual if row.id != pump.id] == [row for row in normal if row.id != persisted.id]
    assert len({row.id for row in actual}) == len(actual)
    assert actual == _map_electrical_devices(source, replace(composition, devices=actual), topology, topology_before["model_hash"])
    assert topology.to_payload() == topology_before and _encoded(source) == before
    projected_source = replace(source, dxf_composition=composition)
    projected_before = _encoded(projected_source)
    synchronized = synchronize_dxf_composition_with_mep(projected_source)
    assert synchronized.devices == actual, "SITE_FALLBACK_PUBLIC_PROJECTION_DIFFERS"
    assert _encoded(projected_source) == projected_before
    if missing_projection:
        pump.properties["service_room_ids"].append("unit-alias-negative-control")
        assert _encoded(source) == before, "SITE_FALLBACK_ALIASED_IMMUTABLE_SOURCE"


@pytest.mark.parametrize("mutation,error", (
    ("schema", "ELECTRICAL_PLACEMENT_SPATIAL_SOURCE_INVALID"),
    ("floor_number", "ELECTRICAL_PLACEMENT_SPATIAL_SOURCE_INVALID"),
    ("floor_id", "CAD_SOURCE_SPATIAL_FLOOR_MISMATCH"),
    ("nonfinite", "CAD_SOURCE_SPATIAL_POSITION_INVALID"),
    ("boolean", "CAD_SOURCE_SPATIAL_POSITION_INVALID"),
    ("quantity", "CAD_SOURCE_SPATIAL_QUANTITY_MISMATCH"),
))
def test_actual_site_fallback_rejects_corrupted_frozen_locations_instead_of_grid(mutation, error):
    source = _actual_source()
    topology, _ = build_electrical_models(source)
    raw, = [row for row in source.calc_results["electrical"]["circuits"] if row["type"] == "pump"]
    location = raw["spatial_placements"][0]
    if mutation == "schema":
        location["schema"] = "invalid-schema"
    elif mutation == "floor_number":
        location["floor_number"] += 1
    elif mutation == "floor_id":
        location["floor_id"] = "00000000-0000-0000-0000-000000000000"
    elif mutation == "nonfinite":
        location["x_m"] = float("nan")
    elif mutation == "boolean":
        location["y_m"] = True
    elif mutation == "quantity":
        raw["spatial_placements"].append(dict(location))
    before = _encoded(source)
    composition = replace(source.dxf_composition, devices=[
        row for row in source.dxf_composition.devices if row.circuit_id != raw["circuit_id"]])
    with pytest.raises(ValueError, match=error):
        _map_electrical_devices(source, composition, topology, topology.to_payload()["model_hash"])
    assert _encoded(source) == before
