"""Actual source programs must pack for public access, not rectangle fit alone."""
from copy import deepcopy
import uuid

import networkx as nx
import pytest

from app.services.calculators.layout_engine import LayoutReservation, RoomLayout
from app.services.calculators.opening_layout import derive_preliminary_openings
from app.services.calculators.residential_site_program import select_site_room_program
from app.services.calculators.room_program import build_residential_room_program


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
@pytest.mark.parametrize("floor_count", [1, 2])
def test_new_ground_floor_parking_contacts_canonical_source_front(variant, floor_count):
    from app.services.brief_materialization import _plan_brief_stairs, _stair_reservations

    programme = build_residential_room_program(floor_count=floor_count, bedroom_count=2 if floor_count == 1 else 3,
        bathroom_count=floor_count, car_count=1)
    original = deepcopy(programme)
    origin = (2.075, 3.075)
    stairs = _plan_brief_stairs({}, floor_count, 3., default_origin_m=origin)
    reservations = {number: tuple(LayoutReservation(row.source_id, round(row.x-origin[0], 4),
        round(row.y-origin[1], 4), row.width, row.length) for row in _stair_reservations(stairs, number))
        for number in range(1, floor_count+1)}
    selection = select_site_room_program(programme, bounds=(5.85, 14.85), reservations=reservations, variant=variant,
        stair_plans=stairs, stair_world_origin_m=origin, movable_stairs=True, allow_stair_reversal=True)
    parking, = [room for room in selection.layouts[0].rooms if room.room_type == "parking"]
    assert parking.y == 0., "VEHICLE_FRONTAGE: unowned parking must contact the actual local front"
    source_parking, = [row for row in selection.program[0] if row["room_type"] == "parking"]
    assert (parking.width, parking.length) == (source_parking["width_m"], source_parking["length_m"])
    assert programme == original


def test_actual_protected_parking_rectangle_is_not_moved_to_force_frontage():
    from app.services.calculators.bounded_room_layout import place_fixed_rooms
    from app.services.calculators.layout_engine import WET_ROOM_TYPES
    from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints

    programme = build_residential_room_program(floor_count=1, bedroom_count=2, bathroom_count=1, car_count=1)
    selection = select_site_room_program(programme, bounds=(5.85, 14.85), reservations={}, variant="area_rows")
    rooms = selection.layouts[0].rooms
    parking, = [room for room in rooms if room.room_type == "parking"]
    # Explicit protected-input variation, not permission to relocate user data.
    rectangle = (parking.x, parking.y+1., parking.width, parking.length)
    locked = ProtectedLayoutConstraints(fixed_rooms={parking.room_id: rectangle})
    before = deepcopy(rooms)
    locations = place_fixed_rooms(rooms, (), (5.85, 15.85), "area_rows", WET_ROOM_TYPES,
        public_access_floor=1, protected_layout=locked)
    assert locations[rooms.index(parking)] == rectangle[:2]
    assert rooms == before


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
@pytest.mark.parametrize("floor_count", [1, 2])
def test_actual_source_profile_provides_public_door_paths(floor_count, variant):
    program = build_residential_room_program(floor_count=floor_count,
        bedroom_count=2 if floor_count == 1 else 3, bathroom_count=floor_count, car_count=1)
    before = deepcopy(program)
    reservations = {} if floor_count == 1 else {
        number: (LayoutReservation("actual-preliminary-shaft", 0, 0, 2.2, 4.08),)
        for number in (1, 2)}
    selected = select_site_room_program(program, bounds=(5.85, 14.85),
        reservations=reservations, variant=variant)
    assert program == before
    assert len(selected.layouts) == floor_count
    for definitions, layout in zip(selected.program, selected.layouts, strict=True):
        rooms = {room.room_id: room for room in layout.rooms}
        by_name = {row["name"]: row for row in definitions}
        assert len(rooms) == len(definitions)
        for room in rooms.values():
            row = by_name[room.name]
            assert (room.width, room.length, room.area_m2) == (
                row["width_m"], row["length_m"], row["width_m"] * row["length_m"])
        openings = derive_preliminary_openings(layout.rooms)
        graph = nx.Graph()
        graph.add_nodes_from(["exterior", *rooms])
        graph.add_edges_from((row.room_id, row.connects_to_room_id or "exterior")
                             for row in openings if row.opening_type == "door")
        roots = ["exterior"] if layout.floor_number == 1 else [
            key for key, room in rooms.items() if room.room_type == "hallway"]
        assert roots, "PUBLIC_SOURCE_ROOT_MISSING"
        blocked = []
        for target, room in rooms.items():
            allowed = {"exterior", target, *(key for key, other in rooms.items()
                        if other.room_type not in {"bedroom", "bathroom"})}
            if not any(nx.has_path(graph.subgraph(allowed), root, target) for root in roots):
                blocked.append(room.name)
        assert blocked == [], f"PUBLIC_PACKING_PRIVATE_TRANSIT floor={layout.floor_number}: {blocked}"


@pytest.mark.parametrize("overlap", [.9, .9006, 1.0006, 1.1])
def test_derived_door_keeps_actual_minimum_and_edge_clearance(overlap):
    floor_id = uuid.uuid5(uuid.NAMESPACE_URL, "public-door-float-threshold")
    rooms = [RoomLayout(uuid.uuid5(floor_id, name), name, x, y, width, length,
                        width*length, kind, floor_id)
             for name, kind, x, y, width, length in [
                 ("Utility", "utility", 1.5, 9.5, 1.5, 2),
                 ("Bathroom", "bathroom", .6, 11.5, .9+overlap, 2.2)]]
    doors = [row for row in derive_preliminary_openings(rooms)
             if row.opening_type == "door" and row.connects_to_room_id is not None]
    assert len(doors) == 1, "SOURCE_THRESHOLD_DOOR_MISSING"
    assert doors[0].width_m >= .7
    assert doors[0].width_m + 2*.1 <= overlap + 1e-9, "DERIVED_DOOR_EXCEEDS_SOURCE_APERTURE"


def test_actual_shorter_than_minimum_aperture_stays_rejected():
    floor_id = uuid.uuid5(uuid.NAMESPACE_URL, "public-door-under-threshold")
    rooms = [RoomLayout(uuid.uuid5(floor_id, name), name, x, y, width, length,
                        width*length, kind, floor_id)
             for name, kind, x, y, width, length in [
                 ("Utility", "utility", 1.5, 9.5, 1.5, 2),
                 ("Bathroom", "bathroom", .5999, 11.5, 1.8, 2.2)]]
    assert [row for row in derive_preliminary_openings(rooms)
            if row.opening_type == "door" and row.connects_to_room_id is not None] == []
