"""A connected historical real door graph must not certify public access."""
from hashlib import sha256
import json
from pathlib import Path
from copy import deepcopy
import uuid

import pytest

from app.services.generators.base import DXFFloorInput
from app.services.generators.dxf_generator import _floor_circulation_evidence
from app.services.calculators.layout_engine import RoomLayout
from app.services.calculators.opening_layout import (
    derive_preliminary_openings,
    evaluate_public_circulation_connections,
)


@pytest.mark.parametrize("number,blocked_names", [(1, {"Utility Room"}), (2, {"Bedroom 3", "Bathroom 2"})])
def test_real_private_transit_is_not_reported_as_complete(number, blocked_names):
    raw = (Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json").read_bytes()
    assert sha256(raw).hexdigest() == "a9b119ff1ebf86ca1ee500abd9fc3bdef14fd16cba1bfd8472dc8c7b00615915"
    architecture = json.loads(raw)["runtime_snapshot"]["architecture_geometry"]
    source = next(row for row in architecture["floors"] if row["floor_number"] == number)
    rooms = [row for row in architecture["rooms"] if row["floor_id"] == source["id"]]
    floor = DXFFloorInput.from_dict({
        "floor_id": source["id"], "floor_number": number, "level_z_mm": source["level_z_m"] * 1000,
        "rooms": rooms, "wall_segments": [], "openings": [row for row in architecture["openings"]
                                                            if row["floor_id"] == source["id"]],
    })
    evidence = _floor_circulation_evidence(floor)
    assert evidence["status"] == "incomplete", "PRIVATE_TRANSIT_FALSE_COMPLETE"
    assert evidence["public_access_status"] == "incomplete"
    assert set(evidence["blocked_room_ids"]) == {row["id"] for row in rooms if row["name"] in blocked_names}
    assert evidence["scope"] == "door_graph_not_physical_clearance"


@pytest.mark.parametrize("floor_number", [1, 2])
def test_public_source_geometry_has_complete_door_paths_without_mutation(floor_number):
    floor_id = uuid.uuid5(uuid.NAMESPACE_URL, f"public-circulation/floor/{floor_number}")
    definitions = [("Public", "living_room" if floor_number == 1 else "hallway", 0, 0, 4, 4),
                   ("Bedroom", "bedroom", 4, 0, 3, 4),
                   ("Bathroom", "bathroom", 0, 4, 2, 2.5)]
    rooms = [RoomLayout(uuid.uuid5(floor_id, name), name, x, y, width, length,
                        width * length, kind, floor_id)
             for name, kind, x, y, width, length in definitions]
    before = deepcopy(rooms)
    openings = derive_preliminary_openings(rooms)
    connections = [(row.room_id, row.connects_to_room_id) for row in openings
                   if row.opening_type == "door"]
    assert len(connections) == (3 if floor_number == 1 else 2)
    room_types = {room.room_id: room.room_type for room in rooms}
    inputs = deepcopy((room_types, connections))
    verdict = evaluate_public_circulation_connections(room_types, connections, floor_number=floor_number)
    assert verdict.status == "complete"
    assert verdict.blocked_room_ids == ()
    assert verdict.scope == "door_graph_not_physical_clearance"
    assert rooms == before
    assert (room_types, connections) == inputs
    assert verdict == evaluate_public_circulation_connections(
        dict(reversed(list(room_types.items()))), list(reversed(connections)), floor_number=floor_number)


@pytest.mark.parametrize("floor_number,room_type", [(1, "living_room"), (2, "bedroom")])
def test_absent_public_root_is_needs_data_not_complete(floor_number, room_type):
    room_id = uuid.uuid5(uuid.NAMESPACE_URL, "public-circulation/no-root")
    verdict = evaluate_public_circulation_connections({room_id: room_type}, [], floor_number=floor_number)
    assert verdict.status == "needs_data"
    assert verdict.blocked_room_ids == ()


@pytest.mark.parametrize("foreign_endpoint", [0, 1])
def test_foreign_door_endpoint_is_rejected(foreign_endpoint):
    local = uuid.uuid5(uuid.NAMESPACE_URL, "public-circulation/local")
    foreign = uuid.uuid5(uuid.NAMESPACE_URL, "public-circulation/foreign")
    connection = (foreign, local) if foreign_endpoint == 0 else (local, foreign)
    with pytest.raises(ValueError, match="CIRCULATION_UNKNOWN_ROOM_SOURCE"):
        evaluate_public_circulation_connections({local: "living_room"}, [connection], floor_number=1)


@pytest.mark.parametrize("number", [0, -1, True, 1.5, float("nan"), float("inf"), "1", None])
def test_floor_identity_requires_a_positive_integer(number):
    room_id = uuid.uuid5(uuid.NAMESPACE_URL, "public-circulation/invalid-floor")
    with pytest.raises(ValueError, match="CIRCULATION_FLOOR_SOURCE_INVALID"):
        evaluate_public_circulation_connections({room_id: "living_room"}, [(room_id, None)], floor_number=number)
