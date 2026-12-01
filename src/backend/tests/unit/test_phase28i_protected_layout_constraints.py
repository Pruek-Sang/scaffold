"""Actual joint solver output replayed as fixed source, never a replaced solver."""
from copy import deepcopy

import pytest

from app.services.brief_materialization import _plan_brief_stairs, _stair_reservations
from app.services.calculators.residential_site_program import select_site_room_program


def test_joint_solver_keeps_actual_fixed_room_when_envelope_changes():
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.calculators import protected_layout_constraints as constraints

    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)
    stairs = _plan_brief_stairs({}, 2, 3.)
    original = select_site_room_program(program, bounds=(8.85, 18.85), variant="area_rows",
        reservations={n: _stair_reservations(stairs, n) for n in (1, 2)}, stair_plans=stairs,
        movable_stairs=True, allow_stair_reversal=True)
    pinned = next(room for room in original.layouts[0].rooms if room.room_type == "living_room")
    source = constraints.ProtectedLayoutConstraints(
        fixed_rooms={pinned.room_id: (pinned.x, pinned.y, pinned.width, pinned.length)})
    before = deepcopy(source)
    selected_stairs = _plan_brief_stairs({}, 2, 3., default_origin_m=original.stair_origin_m,
        default_rotation_deg=original.stair_rotation_deg)
    selected = select_site_room_program(program, bounds=(12., 22.), variant="area_rows",
        reservations={n: _stair_reservations(selected_stairs, n) for n in (1, 2)}, stair_plans=selected_stairs,
        protected_layout=source)
    actual = next(room for room in selected.layouts[0].rooms if room.room_id == pinned.room_id)
    assert (actual.x, actual.y, actual.width, actual.length) == (pinned.x, pinned.y, pinned.width, pinned.length)
    assert selected.stair_origin_m == original.stair_origin_m
    assert source == before


def test_dimension_conflict_cannot_be_fixed_by_resizing_locked_source():
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.calculators import protected_layout_constraints as constraints

    source = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)
    stairs = _plan_brief_stairs({}, 2, 3.)
    identity = constraints.program_room_id(1, "LIV-01")
    locked = constraints.ProtectedLayoutConstraints(fixed_rooms={identity: (0., 0., 3.2, 4.)})
    before = deepcopy((source, locked))
    with pytest.raises(ValueError, match="protected.*dimension|fixed.*dimension"):
        select_site_room_program(source, bounds=(12., 22.), variant="area_rows",
            reservations={n: _stair_reservations(stairs, n) for n in (1, 2)}, stair_plans=stairs,
            protected_layout=locked)
    assert (source, locked) == before


def test_packing_variant_cannot_move_actual_protected_wet_room():
    from app.services.calculators.bounded_room_layout import BoundedLayoutInfeasible
    from app.services.calculators.room_program import build_residential_room_program
    from app.services.calculators import protected_layout_constraints as constraints

    program = build_residential_room_program(floor_count=2, bedroom_count=3, bathroom_count=2, car_count=1)
    stairs = _plan_brief_stairs({}, 2, 3.)
    original = select_site_room_program(program, bounds=(8.85, 18.85), variant="wet_core_left",
        reservations={n: _stair_reservations(stairs, n) for n in (1, 2)}, stair_plans=stairs,
        movable_stairs=True, allow_stair_reversal=True)
    pinned = next(room for room in original.layouts[0].rooms if room.room_type == "kitchen")
    selected_stairs = _plan_brief_stairs({}, 2, 3., default_origin_m=original.stair_origin_m,
        default_rotation_deg=original.stair_rotation_deg)
    reservations = {n: _stair_reservations(selected_stairs, n) for n in (1, 2)}
    protected = constraints.ProtectedLayoutConstraints(fixed_rooms={pinned.room_id: (
        pinned.x, pinned.y, pinned.width, pinned.length)})
    before = deepcopy(protected)
    with pytest.raises(BoundedLayoutInfeasible, match="fixed room/stair public contact layout infeasible"):
        select_site_room_program(program, bounds=(12., 22.), variant="wet_core_right",
            reservations=reservations, stair_plans=selected_stairs, protected_layout=protected)

    selected = select_site_room_program(program, bounds=(12., 22.), variant="wet_core_right",
        reservations=reservations, stair_plans=selected_stairs, protected_layout=protected,
        movable_stairs=True, allow_stair_reversal=True)
    actual = next(room for room in selected.layouts[0].rooms if room.room_id == pinned.room_id)
    assert (actual.x, actual.y, actual.width, actual.length) == (pinned.x, pinned.y, pinned.width, pinned.length)
    assert selected.stair_origin_m != original.stair_origin_m
    assert protected == before
