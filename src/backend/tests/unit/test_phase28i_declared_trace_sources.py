"""Independent integrity controls for the legacy positive UNIT source inputs."""
from dataclasses import asdict
import hashlib
from importlib import import_module
import json
import uuid

import pytest
from shapely.geometry import LineString, Point, box


FACTORIES = [
    ("tests.generators.test_batch_b_source_dims", "_make_input"),
    ("tests.generators.test_batch_c_cross_artifact", "_make_2floor_input"),
    ("tests.generators.test_wave_d_dim_traceability", "_make_input"),
]


@pytest.mark.parametrize("module,factory", FACTORIES)
def test_declared_positive_trace_source_has_unique_room_ids_and_correct_equipment_ownership(module, factory):
    data = getattr(import_module(module), factory)()
    composition = data.dxf_composition
    room_map = {}
    walls = {}
    for floor in composition.floors:
        for room in floor.rooms:
            assert room.get("id"), f"Missing Room ID: {module}/{room['name']}"
            identity = str(uuid.UUID(str(room["id"])))
            assert identity not in room_map, f"Duplicated Room ID: {module}/{identity}"
            polygon = box(room["x"]*1000., room["y"]*1000.,
                          (room["x"]+room["width_m"])*1000., (room["y"]+room["length_m"])*1000.)
            assert polygon.is_valid and polygon.area > 0
            room_map[identity] = (floor.floor_number, room, polygon)
        for wall in floor.wall_segments:
            assert wall["id"] not in walls
            walls[wall["id"]] = (floor.floor_number, wall)
    devices = {str(row.id): row for row in composition.devices}
    assert len(devices) == len(composition.devices)
    for device in composition.devices:
        assert device.room_id in room_map
        floor, _, polygon = room_map[device.room_id]
        assert device.floor_number == floor and polygon.covers(Point(device.x_mm, device.y_mm))
        assert device.source_ref["source_id"] == str(device.id)
        if device.mounting == "wall":
            assert device.host_wall_segment_id in walls
            host_floor, wall = walls[device.host_wall_segment_id]
            assert host_floor == floor and wall["room_id"] == device.room_id
            edge = LineString(((wall["start_x_mm"], wall["start_y_mm"]), (wall["end_x_mm"], wall["end_y_mm"])))
            assert edge.distance(Point(device.x_mm, device.y_mm)) <= 1e-6
        for target_id in device.properties.get("controlled_device_ids", []):
            assert target_id in devices
            assert (devices[target_id].room_id, devices[target_id].floor_number) == (device.room_id, floor)
    for fixture in composition.fixtures:
        assert fixture.room_id in room_map, f"Missing fixture host Room: {module}/{fixture.room_id}"
        floor, room, polygon = room_map[fixture.room_id]
        assert floor == fixture.floor_number and polygon.covers(Point(fixture.x_mm, fixture.y_mm))
        assert room["room_type"] == "bathroom"
        assert fixture.source_ref["source_id"] == str(fixture.id)


def test_declared_batch_b_placement_hash_binds_actual_source_not_an_unrelated_string():
    data = import_module(FACTORIES[0][0])._make_input()
    composition = data.dxf_composition
    devices = []
    for device in composition.devices:
        row = asdict(device)
        row["source_ref"].pop("source_model_hash", None)
        devices.append(row)
    payload = {"schema": "scaffold.unit.declared_trace_source/1",
        "floors": [{"floor_id": str(f.floor_id), "floor_number": f.floor_number,
                    "rooms": f.rooms, "wall_segments": f.wall_segments} for f in composition.floors],
        "devices": devices}
    expected = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
    assert devices and all(device.source_ref["source_model_hash"] == expected for device in composition.devices)


def test_declared_wave_d_architecture_summary_matches_its_actual_room_dimensions():
    data = import_module(FACTORIES[2][0])._make_input()
    floors = data.dxf_composition.floors
    rooms = [room for floor in floors for room in floor.rooms]
    summary = data.calc_results["architecture"]
    assert summary["floor_count"] == len(floors)
    assert summary["gfa_m2"] == sum(room["width_m"]*room["length_m"] for room in rooms)
    assert {row["name"]: row["area_m2"] for row in summary["rooms"]} == {
        room["name"]: room["width_m"]*room["length_m"] for room in rooms}


@pytest.mark.parametrize("module,factory", FACTORIES)
def test_declared_unit_identity_replay_is_exact_and_does_not_share_mutable_source(module, factory):
    create = getattr(import_module(module), factory)
    first, second = create(), create()
    assert asdict(first) == asdict(second), "Identical declared unit case must have deterministic source IDs"
    first.dxf_composition.floors[0].rooms[0]["width_m"] += .25
    assert first.dxf_composition.floors[0].rooms[0]["width_m"] != second.dxf_composition.floors[0].rooms[0]["width_m"]
