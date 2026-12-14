"""Actual recorded engine/placement checks for site-owned electrical equipment."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
import uuid

import pytest
from shapely.geometry import Point, Polygon

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.site_equipment import site_equipment_locations
from app.services.electrical_placement_model import build_electrical_placement_model
from app.services.mep_design_basis import build_mep_design_basis
from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry


_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/phase28i_site_equipment_api_input_20261023.json"


def _record() -> dict[str, Any]:
    raw = _FIXTURE.read_bytes()
    assert sha256(raw).hexdigest() == "bc6fb1f603510de5e952eb8e9dfbac4ac7f28fed6498b9c879051610c5b0c07a"
    # Exact pre-fix real API readback; consume ONLY immutable input, never its
    # cached calculations/BOQ. Keep the historical16Oct input unmodified.
    run = json.loads(raw)["run"]
    snapshot = run["input_snapshot"]
    architecture = snapshot["architecture_geometry"]
    assert (architecture["project_id"], architecture["design_run_id"]) == (
        run["project_id"], run["id"],
    )
    assert {row["source_spec_id"] for row in architecture["rooms"] + architecture["floors"]} == {architecture["spec_id"]}
    floors = {row["id"]: row["floor_number"] for row in architecture["floors"]}
    return {"runtime_snapshot": snapshot, "provenance": {"design_run_id": run["id"]},
            "room_payload": [{**row, "type": row["room_type"], "floor_number": floors[row["floor_id"]]}
                             for row in architecture["rooms"]],
            "geometry_input": {"room_boundary_vertices": architecture["boundaries"]}}


def _calculator_spec(record: dict[str, Any]) -> dict[str, Any]:
    snapshot = record["runtime_snapshot"]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    spec["electrical_spatial_source"] = build_mep_design_basis(snapshot)["electrical_spatial_source"]
    return spec


def _placement_context(record: dict[str, Any]) -> dict[str, Any]:
    """Use the same frozen wall geometry and mounting units as mep_materializer."""
    snapshot = record["runtime_snapshot"]
    geometry = snapshot["architecture_geometry"]
    outlet = snapshot["electrical"]["outlets.height_default"]
    switch = snapshot["electrical"]["lighting.switch_height"]
    assert outlet["unit"] == switch["unit"] == "mm"
    return {
        "rooms": _placement_rooms(record), "walls": geometry["walls"], "openings": geometry["openings"],
        "outlet_mounting_height_m": outlet["value"] / 1000,
        "switch_mounting_height_m": switch["value"] / 1000,
    }


def _placement_rooms(record: dict[str, Any]) -> list[dict[str, Any]]:
    rooms = deepcopy(record["room_payload"])
    vertices = record["geometry_input"]["room_boundary_vertices"]
    for room in rooms:
        room["boundary_points"] = [{"x_m": row["x_m"], "y_m": row["y_m"]}
                                  for row in sorted(vertices, key=lambda row: row["vertex_order"])
                                  if row["room_id"] == room["id"]]
    return rooms


@pytest.mark.asyncio
@pytest.mark.parametrize("audit", ["source_location", "route_membership", "actual_placement"])
async def test_actual_recorded_pump_is_site_owned_through_engine_and_placement(audit: str) -> None:
    record = _record()
    spec = _calculator_spec(record)
    before = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [] and set(result.discipline_results.values()) == {"ok"}
    assert spec == before
    raw = result.to_dict()
    pump_source = [row for row in raw["electrical"]["circuits"] if row["type"] == "pump"]
    assert len(pump_source) == 1 and pump_source[0]["quantity"] == 1
    pump = pump_source[0]
    assert pump["power_w"] == raw["sanitary"]["pump_power_w"] > 0
    assert pump["room_ids"] == pump["source_room_ids"] == []
    enriched = enrich_mep_calculations_with_geometry(raw, rooms=record["room_payload"],
                                                    geom_data=record["geometry_input"])
    routed = next(row for row in enriched["electrical"]["circuits"] if row["circuit_id"] == pump["circuit_id"])
    if audit == "source_location":
        locations = pump.get("spatial_placements", [])
        assert len(locations) == pump["quantity"], "ES3: real engine has no source-owned exterior pump location"
        location = locations[0]
        source = spec["electrical_spatial_source"]
        ground = min(source["floors"], key=lambda row: row["floor_number"])
        assert location["floor_id"] == ground["id"] and location["floor_number"] == ground["floor_number"]
        assert location["owner_kind"] == "site" and location["source_status"] == "derived_preliminary"
        assert location["physical_clearance_status"] == "needs_data"
        point = Point(location["x_m"], location["y_m"])
        site = sorted(source["site_boundary_vertices"], key=lambda row: row["vertex_order"])
        assert Polygon([(row["x_m"], row["y_m"]) for row in site]).contains(point)
        for room in source["rooms"]:
            if room["floor_id"] != ground["id"]:
                continue
            vertices = sorted((row for row in source["boundaries"] if row["room_id"] == room["id"]),
                              key=lambda row: row["vertex_order"])
            assert not Polygon([(row["x_m"], row["y_m"]) for row in vertices]).covers(point)
    elif audit == "route_membership":
        assert routed["room_ids"] == pump["room_ids"], "ES2: route estimate invented pump room membership"
        location = pump.get("spatial_placements", [])
        assert len(location) == 1, "ES2: cannot measure actual site route without source location"
        vertices = record["geometry_input"]["room_boundary_vertices"]
        panel = (min(row["x_m"] for row in vertices), min(row["y_m"] for row in vertices))
        expected = abs(location[0]["x_m"] - panel[0]) + abs(location[0]["y_m"] - panel[1])
        assert routed["route_length_m"] == round(max(1., expected), 2)
        assert routed["source_ref"]["route_target_room_ids"] == []
    else:
        model = build_electrical_placement_model(
            design_run_id=uuid.UUID(record["provenance"]["design_run_id"]),
            circuits=enriched["electrical"]["circuits"], **_placement_context(record),
            source_model_hash=sha256(json.dumps(enriched["electrical"], sort_keys=True).encode()).hexdigest(),
        )
        assert model.issues == ()
        actual = [row for row in model.placements if row.device_type == "pump"]
        assert len(actual) == pump["quantity"]
        assert actual[0].room_id is None, "ES3: physical pump still uses invented Room owner"
        location = pump["spatial_placements"][0]
        assert getattr(actual[0], "floor_id", None) == location["floor_id"]
        assert (actual[0].x_m, actual[0].y_m) == (location["x_m"], location["y_m"])


@pytest.mark.asyncio
async def test_original_report_frontage_conflict_is_not_silently_guessed() -> None:
    raw = (_FIXTURE.parent / "phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    original = json.loads(raw)
    result = await calculate_house(_calculator_spec(original))
    assert result.discipline_results["electrical"] == "error"
    assert result.errors == [{"discipline": "electrical",
                              "error": "ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: single source frontage"}]


def _translate_source(source: dict[str, Any], dx: float, dy: float) -> dict[str, Any]:
    translated = deepcopy(source)
    for key in ("boundaries", "site_boundary_vertices"):
        for row in translated[key]:
            row["x_m"] += dx
            row["y_m"] += dy
    for row in translated["walls"]:
        for prefix in ("start", "end"):
            row[f"{prefix}_x_m"] += dx
            row[f"{prefix}_y_m"] += dy
    for row in translated["stair_shafts"]:
        box = row["properties"]["stair_geometry"]["reservation_mm"]
        box["x"] += dx * 1000
        box["y"] += dy * 1000
    return translated


@pytest.mark.parametrize("quantity", [1, 2, 3])
def test_real_source_site_recipe_count_order_repeatability_and_translation(quantity: int) -> None:
    spec = _calculator_spec(_record())
    source = spec["electrical_spatial_source"]
    before = deepcopy(source)
    policy = build_mep_design_basis(_record()["runtime_snapshot"])["effective_rules"]["electrical"]["site_equipment_placement_policy"]
    first = site_equipment_locations(source, policy, quantity=quantity)
    assert len(first) == quantity
    assert len({(row["x_m"], row["y_m"]) for row in first}) == quantity
    reversed_rows = deepcopy(source)
    for key in ("floors", "rooms", "boundaries", "walls", "openings", "stair_shafts", "site_boundary_vertices"):
        reversed_rows[key].reverse()
    assert site_equipment_locations(reversed_rows, policy, quantity=quantity) == first
    dx, dy = 1.125, -0.25
    moved = site_equipment_locations(_translate_source(source, dx, dy), policy, quantity=quantity)
    assert [(row["x_m"], row["y_m"]) for row in moved] == [
        (round(row["x_m"] + dx, 4), round(row["y_m"] + dy, 4)) for row in first
    ], "ES3: moving the same source changed site anchor selection instead of translating it"
    assert source == before


@pytest.mark.asyncio
async def test_explicit_pump_room_quantity_power_and_circuit_id_override_site_default() -> None:
    record = _record()
    spec = _calculator_spec(record)
    kitchen = next(row for row in spec["rooms"] if row["type"] == "kitchen")
    spec["electrical"]["loads"] = [{"circuit_id": "OWNER-PUMP", "name": "Selected indoor pump",
        "type": "pump", "quantity": 2, "power_w": 750., "power_factor": .75,
        "room_id": kitchen["id"], "source_status": "user_provided"}]
    result = await calculate_house(spec)
    assert result.errors == []
    pumps = [row for row in result.electrical["circuits"] if row["type"] == "pump"]
    assert len(pumps) == 1
    pump = pumps[0]
    assert pump["circuit_id"] == "OWNER-PUMP" and pump["quantity"] == 2
    assert pump["power_w"] == 1500. and pump["connected_load_va"] == 2000.
    assert pump["source_status"] == "user_provided"
    assert pump["room_ids"] == pump["source_room_ids"] == [kitchen["id"]]
    assert pump.get("spatial_placements", []) == []
    placement = build_electrical_placement_model(design_run_id=uuid.UUID(record["provenance"]["design_run_id"]),
        circuits=result.electrical["circuits"], source_model_hash="actual-explicit-input", **_placement_context(record))
    assert placement.issues == ()
    assert sum(row.device_type == "pump" and row.room_id == kitchen["id"] for row in placement.placements) == 2
