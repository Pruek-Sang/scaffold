"""Real joint layout and independent necessary landing contact, not route approval."""
from copy import deepcopy

import pytest
from shapely.geometry import Polygon, box

from app.services.brief_materialization import _plan_brief_stairs, _stair_design_is_explicit, _stair_reservations
from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
from app.services.calculators.layout_engine import LayoutReservation
from app.services.calculators.opening_layout import PRIVATE_TRANSIT_TYPES
from app.services.calculators.residential_site_program import select_site_room_program
from app.services.calculators.room_program import build_residential_room_program
from tests.helpers.report_stair_approach import measure_landing_contact


def select_program(floors=2, *, rotation=0, movable=True, origin=(0., 0.), variant="area_rows", bounds=(8.85, 18.85)):
    spec = {} if rotation == 0 else {"program": {"stair_design": {"rotation_deg": rotation}}}
    stairs = _plan_brief_stairs(spec, floors, 3., default_origin_m=origin)
    program = build_residential_room_program(floor_count=floors, bedroom_count=3,
        bathroom_count=2, car_count=1)
    before = deepcopy((program, stairs))
    selected = select_site_room_program(program, bounds=bounds, variant=variant,
        reservations={i: _stair_reservations(stairs, i) for i in range(1, floors+1)},
        stair_plans=stairs, movable_stairs=movable, allow_stair_reversal=movable and rotation == 0)
    assert (program, stairs) == before, "JOINT_LAYOUT_MUTATED_SOURCE_INPUTS"
    chosen = _plan_brief_stairs(spec, floors, 3., default_origin_m=origin,
        default_rotation_deg=selected.stair_rotation_deg)
    return selected, chosen


@pytest.mark.parametrize("variant", ["area_rows", "wet_core_left", "wet_core_right"])
@pytest.mark.parametrize("floors,bounds", [(2, (5.85, 14.85)), (2, (8.85, 18.85)), (3, (8.85, 18.85))])
def test_joint_source_has_actual_public_landing_contact(floors, bounds, variant):
    selected, stairs = select_program(floors, variant=variant, bounds=bounds)
    assert selected.stair_origin_m is not None
    ox, oy = selected.stair_origin_m
    for layout, definitions in zip(selected.layouts, selected.program, strict=True):
        by_name = {row["name"]: row for row in definitions}
        public = {}
        for room in layout.rooms:
            row = by_name[room.name]
            assert (room.width, room.length, room.area_m2) == (
                row["width_m"], row["length_m"], row["width_m"]*row["length_m"])
            polygon = box(room.x*1000, room.y*1000,
                (room.x+room.width)*1000, (room.y+room.length)*1000)
            assert box(0, 0, bounds[0]*1000, bounds[1]*1000).covers(polygon)
            for reservation in layout.reservations:
                obstacle = box(reservation.x*1000, reservation.y*1000,
                    (reservation.x+reservation.width)*1000, (reservation.y+reservation.length)*1000)
                assert polygon.intersection(obstacle).area < .01, "ROOM_OVERLAPS_STAIR_SHAFT"
            if room.room_type not in PRIVATE_TRANSIT_TYPES:
                public[str(room.room_id)] = polygon
        contacts = []
        for stair in stairs:
            if layout.floor_number not in (stair["bottom_floor_number"], stair["top_floor_number"]):
                continue
            geometry = stair["geometry"]
            expected_z = (layout.floor_number-1)*3000
            for landing in geometry["landings"]:
                if landing["role"] != "floor_access" or landing["level_mm"] != expected_z:
                    continue
                moved = Polygon([(x+ox*1000, y+oy*1000) for x, y, _z in landing["vertices_mm"]])
                contact = measure_landing_contact(moved, public, geometry["profile"]["clear_width_mm"])
                assert contact["has_necessary_surface_contact"], (layout.floor_number, landing["id"], contact)
                contacts.append(contact)
        assert len(contacts) == (2 if 1 < layout.floor_number < floors else 1)


def test_joint_layout_is_deterministic_not_uuid_or_attempt_dependent():
    first, _ = select_program()
    second, _ = select_program()
    assert first == second


def test_landing_contact_readback_rejects_a_persistable_gap():
    landing = box(0, 0, 1000, 1000)
    contact_room = box(0, 1000 + 1e-12, 1000, 2000)
    separated_room = box(0, 1000.1, 1000, 2000)
    assert measure_landing_contact(landing, {"room": contact_room}, 1000)["has_necessary_surface_contact"]
    assert not measure_landing_contact(landing, {"room": separated_room}, 1000)["has_necessary_surface_contact"]


def test_direct_coupled_solver_preserves_actual_selected_program_and_landing_contact():
    from app.services.calculators.stair_room_layout import place_stair_connected_floors

    selected, plans = select_program()
    before = deepcopy((selected.layouts, plans))
    arguments = dict(bounds=(8.85, 18.85), variant="area_rows", world_origin_m=(0., 0.),
                     movable=True, allow_reversal=True)
    actual = place_stair_connected_floors(selected.layouts, plans, **arguments)
    assert actual == place_stair_connected_floors(selected.layouts, plans, **arguments)
    assert (selected.layouts, plans) == before
    layouts, (ox, oy), rotation = actual
    assert len(layouts) == len(selected.layouts) == 2
    sources = _plan_brief_stairs({}, 2, 3., default_rotation_deg=rotation)
    for floor, original in zip(layouts, selected.layouts, strict=True):
        assert {row.room_id: (row.width, row.length, row.area_m2) for row in floor.rooms} == {
            row.room_id: (row.width, row.length, row.area_m2) for row in original.rooms}
        public = {str(row.room_id): box(row.x*1000, row.y*1000,
                  (row.x+row.width)*1000, (row.y+row.length)*1000)
                  for row in floor.rooms if row.room_type not in PRIVATE_TRANSIT_TYPES}
        contacts = []
        for plan in sources:
            geometry = plan["geometry"]
            for landing in geometry["landings"]:
                if landing["role"] == "floor_access" and landing["level_mm"] == (floor.floor_number-1)*3000:
                    polygon = Polygon([(x+ox*1000, y+oy*1000) for x, y, _z in landing["vertices_mm"]])
                    contacts.append(measure_landing_contact(polygon, public, geometry["profile"]["clear_width_mm"]))
        assert len(contacts) == 1
        assert all(row["has_necessary_surface_contact"] for row in contacts)


@pytest.mark.parametrize("selection", [{}, {"origin_x_mm": 5000}, {"rotation_deg": 0},
    {"profile": {"clear_width_mm": 1200}}, {"value": {}}, {"value": {"origin_y_mm": 6000}}])
def test_structured_explicit_stair_selection_cannot_be_treated_as_a_missing_scalar(selection):
    spec = {"program": {"stair_design": selection}}
    before = deepcopy(spec)
    assert _stair_design_is_explicit(spec)
    assert spec == before


@pytest.mark.parametrize("spec", [{}, {"program": {}}, {"program": {"stair_design": None}},
    {"program": {"stair_design": {"value": None}}}])
def test_only_absent_stair_design_allows_default_placement(spec):
    assert not _stair_design_is_explicit(spec)


def test_locked_front_corner_stair_is_rejected_not_silently_moved():
    with pytest.raises(BoundedLayoutInfeasible, match="infeasible|protected|contact"):
        select_program(movable=False)


def test_joint_stair_mode_cannot_silently_drop_another_reserved_obstacle():
    stairs = _plan_brief_stairs({}, 2, 3.)
    source = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)
    reservations = {i: (*_stair_reservations(stairs, i), LayoutReservation("protected-shaft", 7, 7, 1, 1))
                    for i in (1, 2)}
    with pytest.raises(ValueError, match="no obstacle omitted"):
        select_site_room_program(source, bounds=(8.85, 18.85), reservations=reservations,
            variant="area_rows", stair_plans=stairs, movable_stairs=True)


def test_default_stack_turns_alternate_but_explicit_rotation_stays_locked():
    default = _plan_brief_stairs({}, 4, 3.)
    assert [row["geometry"]["rotation_deg"] for row in default] == [0, 180, 0]
    explicit = _plan_brief_stairs({"program": {"stair_design": {"rotation_deg": 90}}}, 4, 3.)
    assert [row["geometry"]["rotation_deg"] for row in explicit] == [90, 90, 90]


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_source_rotation_is_not_changed_to_make_contact(rotation):
    selected, stairs = select_program(rotation=rotation)
    assert [plan["geometry"]["rotation_deg"] for plan in stairs] == [rotation]
    assert selected.stair_origin_m is not None
    reservation = selected.layouts[0].reservations[0]
    rectangle = stairs[0]["geometry"]["reservation_mm"]
    assert (reservation.width, reservation.length) == (rectangle["width"]/1000, rectangle["length"]/1000)
