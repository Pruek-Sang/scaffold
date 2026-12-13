"""RED-first report regressions using recorded inputs and real calculators.

No cached calculation output, fake engine, mocked geometry or database response
is loaded. API/database/native/live verification is separate from these tests.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any
import uuid

import networkx as nx
import pytest
import pytest_asyncio

from app.schemas.runtime_house_spec import RuntimeHouseSpec
from app.services.calculators.electrical_document import (
    ElectricalCalculationEvidenceError,
    resolve_electrical_document_source,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import derive_preliminary_openings
from app.services.calculators.wire_sizer import AMPACITY_TABLE
from app.services.mep_geometry_enrichment import enrich_mep_calculations_with_geometry
from app.services.electrical_placement_model import build_electrical_placement_model
from app.services.mep_design_basis import build_mep_design_basis
from tests.helpers.report_stair_lighting import stair_floor_coverage


_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
_FIXTURE_SHA256 = "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"


@pytest.fixture
def recorded_input() -> dict[str, Any]:
    raw = _FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == _FIXTURE_SHA256, "Recorded API input changed without provenance review"
    record = json.loads(raw)
    assert record["schema"] == "scaffold.recorded_engineering_test_input/1"
    assert set(record) == {"schema", "provenance", "prompt", "runtime_snapshot", "room_payload", "geometry_input"}
    assert record["runtime_snapshot"]["architecture_geometry"]["design_run_id"] == record["provenance"]["design_run_id"]
    assert set(record["geometry_input"]) == {"room_boundary_vertices"}
    return record


@pytest.fixture
def current_input(recorded_input: dict[str, Any]) -> dict[str, Any]:
    path = _FIXTURE.with_name("phase28i_report_current_api_3p_input_20261029.json")
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "0e64f437b22c8e83231d7f8e8a78ae5bbab90ea545f95ba3500ba67ad04386ba"
    record = json.loads(raw)
    assert record["prompt"] == recorded_input["prompt"]
    assert record["provenance"]["historical_input_sha256"] == _FIXTURE_SHA256
    assert record["provenance"]["replay_edits"] == {
        "electrical.phases": 3, "electrical.voltage": 230., "electrical.voltage_ll": 400.}
    snapshot = record["runtime_snapshot"]
    architecture = snapshot["architecture_geometry"]
    assert architecture["design_run_id"] == record["provenance"]["design_run_id"]
    assert architecture["spec_id"] == record["provenance"]["spec_id"]
    assert architecture["project_id"] == record["provenance"]["project_id"]
    assert snapshot["electrical"]["phases"] == 3
    return record


@pytest_asyncio.fixture
async def real_execution(current_input: dict[str, Any]) -> dict[str, Any]:
    before_record = deepcopy(current_input)
    snapshot = current_input["runtime_snapshot"]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    basis = build_mep_design_basis(snapshot)
    spec["electrical_spatial_source"] = deepcopy(basis["electrical_spatial_source"])
    before_spec = deepcopy(spec)
    result = await calculate_house(spec)
    assert result.errors == [], f"REAL_ENGINE_EXECUTION_ERROR (not report assertion RED): {result.errors}"
    expected_disciplines = {"architecture", "electrical", "sanitary", "civil", "boq",
                            "solar", "hvac", "earthing", "rcd_compliance"}
    assert result.discipline_results == dict.fromkeys(expected_disciplines, "ok")
    raw_results = result.to_dict()
    before_raw = deepcopy(raw_results)
    enriched = enrich_mep_calculations_with_geometry(
        raw_results, rooms=current_input["room_payload"], geom_data=current_input["geometry_input"],
    )
    assert raw_results == before_raw, "Geometry enrichment mutated original calculator results"
    assert spec == before_spec, "Calculation mutated immutable runtime inputs"
    assert current_input == before_record, "Execution changed actual current replay inputs"
    return {"spec": spec, "raw": raw_results, "enriched": enriched, "snapshot": snapshot}


def test_calculated_integral_protection_reaches_boq_without_mcb_substitution(real_execution):
    result = real_execution["raw"]
    circuits = [c for c in result["electrical"]["circuits"] if c["rcd_type"].startswith("RCBO ")]
    assert circuits
    for circuit in circuits:
        assert circuit["breaker_type"] == "RCBO"
        items = [row for row in result["boq"]["items"] if row.get("item") == f"Branch breaker {circuit['circuit_id']}"]
        assert len(items) == 1
        assert items[0]["required_protection"]["type"] == circuit["rcd_type"]
        assert items[0]["required_protection"]["ic_ka"] == circuit["ic_ka"]
        assert any(ref["source_field"].endswith(".ic_ka") for ref in items[0]["quantity_source_refs"])
        assert items[0]["pricing_hold"] and items[0]["quantity"] == 1


@pytest.fixture
def real_placements(real_execution: dict[str, Any], current_input: dict[str, Any]) -> list[dict[str, Any]]:
    """Run the actual placement producer using recorded boundaries in metres."""
    rooms = deepcopy(current_input["room_payload"])
    vertices = current_input["geometry_input"]["room_boundary_vertices"]
    for room in rooms:
        room["boundary_points"] = [{"x_m": row["x_m"], "y_m": row["y_m"]}
            for row in sorted(vertices, key=lambda row: row["vertex_order"]) if row["room_id"] == room["id"]]
        assert len(room["boundary_points"]) == 4
    circuits = real_execution["enriched"]["electrical"]["circuits"]
    before = deepcopy(circuits)
    digest = hashlib.sha256(json.dumps(circuits, sort_keys=True).encode()).hexdigest()
    # The digest identifies this real recomputation input, not a persisted export.
    architecture = real_execution["snapshot"]["architecture_geometry"]
    columns = ((real_execution["enriched"].get("civil") or {}).get("civil_v2") or {}).get("columns") or []
    settings = real_execution["snapshot"]["electrical"]
    assert settings["outlets.height_default"]["unit"] == settings["lighting.switch_height"]["unit"] == "mm"
    model = build_electrical_placement_model(
        outlet_mounting_height_m=settings["outlets.height_default"]["value"] / 1000,
        switch_mounting_height_m=settings["lighting.switch_height"]["value"] / 1000,
        design_run_id=uuid.UUID(current_input["provenance"]["design_run_id"]),
        circuits=circuits, rooms=rooms, source_model_hash=digest,
        walls=architecture["walls"], openings=architecture["openings"],
        column_coords=[(float(c["x_m"]), float(c["y_m"])) for c in columns],
    )
    assert circuits == before
    assert model.issues == (), f"Placement execution error, not stair assertion RED: {model.issues}"
    floors_by_room = {row["id"]: row["floor_id"] for row in rooms}
    return [{"id": str(row.id), "device_type": row.device_type, "room_id": row.room_id,
             "floor_id": row.floor_id if row.room_id is None else floors_by_room[row.room_id], "x_m": row.x_m, "y_m": row.y_m,
             "properties": row.properties} for row in model.placements]


@pytest.mark.asyncio
@pytest.mark.parametrize("floor_number", [1, 2])
@pytest.mark.parametrize("criterion", ["light_ids", "controlled_stair_light_ids"])
async def test_r16_e101_e102_actual_stair_lights_and_control_targets(
    real_execution: dict[str, Any], real_placements: list[dict[str, Any]],
    floor_number: int, criterion: str,
) -> None:
    coverage = stair_floor_coverage(real_execution["snapshot"]["architecture_geometry"],
                                    real_placements, floor_number)
    missing = [row for row in coverage if not row[criterion]]
    assert missing == [], f"R16-E101-1/R16-E102-1: actual stair {criterion} missing: {missing}"


@pytest.mark.asyncio
@pytest.mark.parametrize("room_type", ["bedroom", "bathroom"])
async def test_r16_e101_stair_work_preserves_one_light_room_lock(
    real_execution: dict[str, Any], real_placements: list[dict[str, Any]], room_type: str,
) -> None:
    rooms = [row for row in real_execution["spec"]["rooms"] if row["type"] == room_type]
    assert len(rooms) == (3 if room_type == "bedroom" else 2)
    counts = {row["id"]: sum(device["device_type"] == "light" and device["room_id"] == row["id"]
                              for device in real_placements) for row in rooms}
    assert set(counts.values()) == {1}, f"R16-E101-1: {room_type} one-light lock changed: {counts}"


@pytest.mark.asyncio
@pytest.mark.parametrize("load_type", ["receptacle", "air_conditioner", "pump"])
async def test_r16_e601_e602_routed_wire_retains_profile_lower_bound(
    real_execution: dict[str, Any], load_type: str,
) -> None:
    raw_rows = {row["circuit_id"]: row for row in real_execution["raw"]["electrical"]["circuits"]}
    targets = [row for row in real_execution["enriched"]["electrical"]["circuits"] if row["type"] == load_type]
    assert len(targets) == sum(row["type"] == load_type for row in raw_rows.values()) > 0
    violations = []
    for row in targets:
        original = raw_rows[row["circuit_id"]]
        minimum = float(original["minimum_wire_size_mm2"])
        assert float(original["wire_mm2"]) >= minimum, (
            "R16-E601-1: minimum already lost in calculator before geometry", original,
        )
        if float(row["wire_mm2"]) < minimum:
            violations.append({"circuit_id": row["circuit_id"], "load_type": load_type,
                "minimum_mm2": minimum, "before_mm2": original["wire_mm2"],
                "after_mm2": row["wire_mm2"], "route_length_m": row["route_length_m"]})
    assert violations == [], f"R16-E601-1/R16-E602-1: routed sizing lost declared wire minimum: {violations}"


@pytest.mark.asyncio
async def test_r16_e201_geometry_route_targets_do_not_become_equipment_room_membership(
    real_execution: dict[str, Any],
) -> None:
    raw_rows = {row["circuit_id"]: row for row in real_execution["raw"]["electrical"]["circuits"]}
    changed = [{"circuit_id": row["circuit_id"], "type": row["type"],
                "source_room_ids": raw_rows[row["circuit_id"]].get("room_ids", []),
                "after_room_ids": row.get("room_ids", [])}
        for row in real_execution["enriched"]["electrical"]["circuits"]
        if row.get("room_ids", []) != raw_rows[row["circuit_id"]].get("room_ids", [])]
    assert changed == [], f"R16-E201-2: route-length estimation invented equipment room membership: {changed}"


@pytest.mark.asyncio
@pytest.mark.parametrize("room_type", ["parking", "utility", "hallway", "kitchen"])
async def test_r16_e201_e202_unconditioned_room_does_not_get_implicit_ac(
    real_execution: dict[str, Any], room_type: str,
) -> None:
    rooms = [room for room in real_execution["spec"]["rooms"] if room["type"] == room_type]
    assert len(rooms) > 0, f"Recorded case no longer contains {room_type}"
    identities = {str(room["id"]) for room in rooms}
    unexpected = [{"room_id": row["room_id"], "room_type": row["room_type"],
                   "selected_btu": row["ac_size"]["recommended_btu"],
                   "occupant_load_btu": row["btu"]["occupant_load_btu"]}
        for row in real_execution["raw"]["hvac"]["ac_rooms"] if str(row["room_id"]) in identities]
    assert unexpected == [], (
        f"R16-E201-1/R16-E202-1: no explicit AC selection; occupant default activated {room_type}: {unexpected}"
    )


@pytest.mark.asyncio
async def test_r16_e601_evidence_gate_rejects_wire_below_declared_minimum(
    real_execution: dict[str, Any],
) -> None:
    basis = real_execution["snapshot"]["mep_design_basis"]
    # An isolated real-output corruption keeps the reader test sensitive after
    # fixing the producer; it is never exported or presented as actual output.
    invalid = deepcopy(real_execution["enriched"]["electrical"])
    target = next(row for row in invalid["circuits"] if row["type"] == "receptacle")
    target["minimum_wire_size_mm2"] = min(
        size for size in AMPACITY_TABLE if size > float(target["wire_mm2"])
    )
    assert float(target["wire_mm2"]) < float(target["minimum_wire_size_mm2"])
    with pytest.raises(ElectricalCalculationEvidenceError, match=r"(?i)(minimum.*wire|wire.*minimum)"):
        resolve_electrical_document_source(
            invalid, basis["effective_rules"]["electrical"],
            design_basis_hash=basis["design_basis_hash"],
        )


def _derive_recorded_floor_openings(
    record: dict[str, Any], floor_number: int,
) -> tuple[list[RoomLayout], nx.Graph]:
    rows = [row for row in record["room_payload"] if row["floor_number"] == floor_number]
    assert rows, f"Recorded input missing floor {floor_number}"
    rooms = [RoomLayout(
        room_id=uuid.UUID(row["id"]), name=row["name"], room_type=row["type"],
        floor_id=uuid.UUID(row["floor_id"]), x=row["x"], y=row["y"],
        width=row["width_m"], length=row["length_m"], area_m2=row["area_m2"],
    ) for row in rows]
    graph = nx.Graph()
    graph.add_nodes_from(room.room_id for room in rooms)
    graph.add_node("exterior")
    for opening in derive_preliminary_openings(rooms):
        if opening.opening_type == "door":
            graph.add_edge(opening.room_id, opening.connects_to_room_id or "exterior")
    return rooms, graph


@pytest.mark.parametrize("number,kind,names", [
    (1, "utility", {"Utility Room"}), (2, "bedroom", {"Bedroom 3"}), (2, "bathroom", {"Bathroom 2"}),
])
def test_historical_recorded_private_transit_remains_negative_evidence(recorded_input, number, kind, names):
    before = deepcopy(recorded_input)
    rooms, graph = _derive_recorded_floor_openings(recorded_input, number)
    roots = ["exterior"] if number == 1 else [room.room_id for room in rooms
        if room.room_type in {"hallway", "corridor", "landing"}]
    blocked = set()
    for target in (room for room in rooms if room.room_type == kind):
        allowed = {room.room_id for room in rooms if room.room_type not in {"bedroom", "bathroom"}
                   or room.room_id == target.room_id} | set(roots)
        public = graph.subgraph(allowed)
        if not any(nx.has_path(public, root, target.room_id) for root in roots):
            blocked.add(target.name)
    assert blocked == names, "Historical defective geometry must not be presented as a current passing source"
    assert recorded_input == before


@pytest.mark.asyncio
async def test_historical_ambiguous_frontage_is_rejected_without_inventing_site_ownership(recorded_input):
    before = deepcopy(recorded_input)
    snapshot = recorded_input["runtime_snapshot"]
    basis = build_mep_design_basis(snapshot)
    spatial = basis["electrical_spatial_source"]
    assert [row["vertex_order"] for row in spatial["site_boundary_vertices"]
            if row.get("properties", {}).get("is_road_frontage")] == [1, 2]
    spec = RuntimeHouseSpec.model_validate(snapshot).to_calculator_payload()
    spec["openings"] = deepcopy(snapshot["architecture_geometry"]["openings"])
    spec["electrical_spatial_source"] = deepcopy(spatial)
    result = await calculate_house(spec)
    assert result.errors == [{"discipline": "electrical",
        "error": "ELECTRICAL_SITE_EQUIPMENT_NEEDS_DATA: single source frontage"}]
    assert recorded_input == before


def test_r16_a201_utility_access_does_not_require_bathroom_transit(
    current_input: dict[str, Any],
) -> None:
    rooms, graph = _derive_recorded_floor_openings(current_input, 1)
    targets = [room for room in rooms if room.room_type in {"utility", "utility_room"}]
    assert len(targets) > 0, "Recorded report case must retain service rooms"
    assert all(nx.has_path(graph, "exterior", room.room_id) for room in targets), (
        "R16-A201-2: utility already disconnected before private-transit filtering"
    )
    public_graph = graph.subgraph([
        "exterior", *(room.room_id for room in rooms if room.room_type not in {"bedroom", "bathroom"}),
    ])
    blocked = [{"room_id": str(room.room_id), "room_name": room.name,
                "existing_path": [str(key) for key in nx.shortest_path(graph, "exterior", room.room_id)]}
        for room in targets if not nx.has_path(public_graph, "exterior", room.room_id)]
    assert blocked == [], f"R16-A201-2: generated utility access requires private-room transit: {blocked}"


@pytest.mark.parametrize("target_type", ["bedroom", "bathroom"])
def test_r16_a202_upper_rooms_reachable_without_other_bedroom_transit(
    current_input: dict[str, Any], target_type: str,
) -> None:
    rooms, graph = _derive_recorded_floor_openings(current_input, 2)
    roots = [room.room_id for room in rooms if room.room_type in {"hallway", "corridor", "landing"}]
    targets = [room for room in rooms if room.room_type == target_type]
    assert len(roots) > 0 and len(targets) > 0, "Report case needs public circulation and private targets"
    blocked = []
    for target in targets:
        allowed = {room.room_id for room in rooms
            if room.room_type not in {"bedroom", "bathroom"} or room.room_id == target.room_id}
        public_graph = graph.subgraph(allowed)
        if not any(nx.has_path(public_graph, root, target.room_id) for root in roots):
            blocked.append({"room_id": str(target.room_id), "room_name": target.name,
                "current_paths": [[str(key) for key in nx.shortest_path(graph, root, target.room_id)]
                    for root in roots if nx.has_path(graph, root, target.room_id)]})
    assert blocked == [], f"R16-A202-1: generated upper access requires another private room: {blocked}"
