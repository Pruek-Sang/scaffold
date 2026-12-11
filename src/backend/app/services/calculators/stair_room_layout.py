"""Couple actual stair landings and fixed-size public room placement."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping, Sequence
import uuid

from ortools.sat.python import cp_model

from app.services.calculators.bounded_room_layout import (
    BoundedLayoutInfeasible, DETERMINISTIC_TIME_LIMIT, TICKS_PER_M,
    WALL_TIME_LIMIT_SECONDS, _constrain_public_access, _ticks,
)
from app.services.calculators.layout_engine import FloorLayout, LayoutReservation, WET_ROOM_TYPES
from app.services.calculators.opening_layout import (
    PRIVATE_TRANSIT_TYPES, derive_preliminary_openings, evaluate_derived_circulation,
    evaluate_public_circulation_connections,
)
from app.services.calculators.stair_geometry import StairDesignProfile, solve_u_stair
from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints, constrain_protected_layout
from app.services.calculators.room_program import ROOM_DIMENSION_DECIMAL_PLACES


# Room dimensions persist as Numeric(6,2) metres; coordinates still use0.1mm.
ROOM_DIMENSION_TICKS = TICKS_PER_M // 10**ROOM_DIMENSION_DECIMAL_PLACES


def place_stair_connected_floors(
    floors: Sequence[FloorLayout], plans: Sequence[Mapping[str, Any]], *,
    bounds: tuple[float, float], variant: str, world_origin_m: tuple[float, float],
    movable: bool, allow_reversal: bool = False, protected_layout: ProtectedLayoutConstraints | None = None,
    extensible_hallways: frozenset[uuid.UUID] = frozenset(),
    parking_side: str | None = None,
    stair_side: str | None = None,
) -> tuple[tuple[FloorLayout, ...], tuple[float, float], int]:
    """Pool existing per-floor limits; never solve different stair/room dimensions."""
    width, depth = (_ticks(value) for value in bounds)
    if min(width, depth) <= 0 or not plans or not floors:
        raise ValueError("NEEDS_ENGINEER_INPUT: missing stair/floor bounds")
    rectangles = [plan["geometry"]["reservation_mm"] for plan in plans]
    first = rectangles[0]
    if any(rectangle != first for rectangle in rectangles):
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: nonaligned stair stack source requires coordination")
    sw, sh = _ticks(first["width"]/1000), _ticks(first["length"]/1000)
    initial_x = _ticks(first["x"]/1000-world_origin_m[0])
    initial_y = _ticks(first["y"]/1000-world_origin_m[1])
    error = "NEEDS_CLARIFICATION: fixed room/stair public contact layout infeasible; no source dimensions reduced"
    if sw > width or sh > depth:
        raise BoundedLayoutInfeasible(error)
    if not movable and not (0 <= initial_x <= width-sw and 0 <= initial_y <= depth-sh):
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: explicit stair is outside layout bounds")
    model = cp_model.CpModel()
    reverse = model.new_bool_var("reverse_default_stair_stack")
    if not allow_reversal:
        model.add(reverse == 0)
    sx = model.new_int_var(0, width-sw, "stair_x")
    sy = model.new_int_var(0, depth-sh, "stair_y")
    if not movable:
        model.add(sx == initial_x)
        model.add(sy == initial_y)
    variables = []
    actual_ids = {room.room_id for floor in floors for room in floor.rooms}
    if not extensible_hallways.issubset(actual_ids):
        raise ValueError("NEEDS_ENGINEER_INPUT: unknown extensible hallway source")
    for floor in floors:
        minimum_sizes = [(_ticks(room.width), _ticks(room.length)) for room in floor.rooms]
        if (any(w <= 0 or h <= 0 or w > width or h > depth for w, h in minimum_sizes)
                or sum(w*h for w, h in minimum_sizes)+sw*sh > width*depth):
            raise BoundedLayoutInfeasible(error)
        sizes: list[tuple[int, int | cp_model.IntVar]] = []
        for index, (room, (w, minimum_h)) in enumerate(zip(floor.rooms, minimum_sizes, strict=True)):
            h: int | cp_model.IntVar = minimum_h
            if room.room_id in extensible_hallways:
                if (room.room_type.lower() != "hallway" or (protected_layout is not None
                        and room.room_id in protected_layout.fixed_rooms)):
                    raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: only unowned preliminary hallway may extend")
                prefix = f"hall_length_f{floor.floor_number}r{index}"
                centimeters = model.new_int_var((minimum_h+ROOM_DIMENSION_TICKS-1)//ROOM_DIMENSION_TICKS,
                    depth//ROOM_DIMENSION_TICKS, prefix+"_cm")
                hall_length = model.new_int_var(minimum_h, depth, prefix)
                model.add(hall_length == centimeters*ROOM_DIMENSION_TICKS)
                h = hall_length
            sizes.append((w, h))
        xs, ys, ix, iy = [], [], [], []
        for index, (room, (w, h)) in enumerate(zip(floor.rooms, sizes, strict=True)):
            prefix = f"f{floor.floor_number}r{index}"
            x = model.new_int_var(0, width-w, prefix+"x")
            y = model.new_int_var(0, depth-minimum_sizes[index][1], prefix+"y")
            if not isinstance(h, int):
                model.add(y+h <= depth)
            xs.append(x)
            ys.append(y)
            ix.append(model.new_fixed_size_interval_var(x, w, prefix+"ix"))
            if isinstance(h, int):
                iy.append(model.new_fixed_size_interval_var(y, h, prefix+"iy"))
            else:
                end_y = model.new_int_var(minimum_sizes[index][1], depth, prefix+"end_y")
                iy.append(model.new_interval_var(y, h, end_y, prefix+"iy"))
            if not extensible_hallways and room.room_type.lower() in WET_ROOM_TYPES and not (
                    protected_layout is not None and room.room_id in protected_layout.bound_room_ids):
                if variant == "wet_core_left":
                    model.add(2*x+w <= width)
                elif variant == "wet_core_right":
                    model.add(2*x+w >= width)
            separate: list[cp_model.IntVar] = []
            for left, right in ((x+w, sx), (sx+sw, x), (y+h, sy), (sy+sh, y)):
                flag = model.new_bool_var(prefix+f"shaft_sep{len(separate)}")
                model.add(left <= right).only_enforce_if(flag)
                separate.append(flag)
            model.add_bool_or(separate)
        ix.append(model.new_fixed_size_interval_var(sx, sw, f"shaft_ix{floor.floor_number}"))
        iy.append(model.new_fixed_size_interval_var(sy, sh, f"shaft_iy{floor.floor_number}"))
        model.add_no_overlap_2d(ix, iy)
        if stair_side is not None:
            # Measure the occupied house width including the shaft, without an
            # attached parking bay moving the reference for left and right.
            house_left = model.new_int_var(0, width, f"house_left_f{floor.floor_number}")
            house_right = model.new_int_var(0, width, f"house_right_f{floor.floor_number}")
            room_spans = [(x, x + w) for room, x, (w, _) in zip(floor.rooms, xs, sizes, strict=True)
                          if room.room_type != "parking"]
            model.add_min_equality(house_left, [sx, *(left for left, _ in room_spans)])
            model.add_max_equality(house_right, [sx + sw, *(right for _, right in room_spans)])
            if stair_side == "left":
                model.add(2 * sx + sw < house_left + house_right)
            else:
                model.add(2 * sx + sw > house_left + house_right)
        constrain_protected_layout(model, floor.rooms, xs, ys, sizes, protected_layout)
        _constrain_public_access(model, floor.rooms, xs, ys, sizes, (width, depth), floor.floor_number,
            source_entry_rooms=protected_layout.exterior_entry_rooms if protected_layout is not None else frozenset(),
            source_fixed_room_ids=frozenset(protected_layout.fixed_rooms) if protected_layout is not None else frozenset(),
            minimum_sizes=minimum_sizes, parking_side=parking_side)
        applicable = [plan for plan in plans if floor.floor_number in (
            plan["bottom_floor_number"], plan["top_floor_number"])]
        if not applicable:
            raise ValueError("NEEDS_ENGINEER_INPUT: floor has no served stair source")
        for plan in applicable:
            geometry = plan["geometry"]
            level = geometry["bottom_level_mm"] if floor.floor_number == plan["bottom_floor_number"] else geometry["top_level_mm"]
            reversed_geometry = solve_u_stair(bottom_level_mm=geometry["bottom_level_mm"],
                top_level_mm=geometry["top_level_mm"], origin_x_mm=first["x"], origin_y_mm=first["y"],
                rotation_deg=(geometry["rotation_deg"]+180) % 360,
                profile=StairDesignProfile(**geometry["profile"]))
            for option, option_geometry in enumerate((geometry, reversed_geometry)):
                active = reverse if option else reverse.Not()
                landings = [row for row in option_geometry["landings"]
                    if row["role"] == "floor_access" and abs(row["level_mm"]-level) <= 1e-7]
                if len(landings) != 1:
                    raise ValueError("NEEDS_ENGINEER_INPUT: ambiguous actual floor landing")
                vertices = landings[0]["vertices_mm"]
                lx, ly = (_ticks((min(point[axis] for point in vertices)-first[key])/1000)
                          for axis, key in ((0, "x"), (1, "y")))
                lw, lh = (_ticks((max(point[axis] for point in vertices)-min(point[axis] for point in vertices))/1000)
                          for axis in (0, 1))
                span = _ticks(geometry["profile"]["clear_width_mm"]/1000)
                contacts: list[cp_model.IntVar] = []
                for index, (room, (w, h)) in enumerate(zip(floor.rooms, sizes, strict=True)):
                    if room.room_type.lower() in PRIVATE_TRANSIT_TYPES:
                        continue
                    for primary, secondary, landing_primary, landing_secondary, length, reach, room_length, room_reach in (
                        (xs[index], ys[index], sx+lx, sy+ly, lw, lh, w, h),
                        (ys[index], xs[index], sy+ly, sx+lx, lh, lw, h, w),
                    ):
                        if min(reach, room_reach if isinstance(room_reach, int) else max(width, depth)) < span:
                            continue
                        for contact_left, contact_right in ((primary+room_length, landing_primary),
                                            (landing_primary+length, primary)):
                            contact = model.new_bool_var(f"landing_f{floor.floor_number}_{option}_{len(contacts)}")
                            model.add_implication(contact, active)
                            model.add(contact_left == contact_right).only_enforce_if(contact)
                            model.add(secondary+span <= landing_secondary+reach).only_enforce_if(contact)
                            model.add(landing_secondary+span <= secondary+room_reach).only_enforce_if(contact)
                            contacts.append(contact)
                model.add_bool_or(contacts).only_enforce_if(active)
        variables.append((xs, ys, sizes))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_deterministic_time = DETERMINISTIC_TIME_LIMIT*len(floors)
    solver.parameters.max_time_in_seconds = WALL_TIME_LIMIT_SECONDS*len(floors)
    if extensible_hallways:
        model.minimize(sum(h for _xs, _ys, sizes in variables for _w, h in sizes if not isinstance(h, int)))
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        raise BoundedLayoutInfeasible(error)
    if status != cp_model.OPTIMAL:
        raise ValueError("NEEDS_ENGINEER_INPUT: joint stair layout unproven within pooled floor budget")
    ox, oy = solver.value(sx)/TICKS_PER_M, solver.value(sy)/TICKS_PER_M
    results = []
    for floor, (xs, ys, sizes) in zip(floors, variables, strict=True):
        rooms = [replace(room, x=solver.value(x)/TICKS_PER_M, y=solver.value(y)/TICKS_PER_M,
                    length=solver.value(h)/TICKS_PER_M,
                    area_m2=room.area_m2 if isinstance(h, int) else room.width*(solver.value(h)/TICKS_PER_M))
                 for room, x, y, (_w, h) in zip(floor.rooms, xs, ys, sizes, strict=True)]
        openings = derive_preliminary_openings(rooms)
        public = evaluate_public_circulation_connections(
            {room.room_id: room.room_type for room in rooms},
            [(row.room_id, row.connects_to_room_id) for row in openings if row.opening_type == "door"],
            floor_number=floor.floor_number)
        if public.status != "complete" or evaluate_derived_circulation(rooms, openings).status != "complete":
            raise ValueError("NEEDS_ENGINEER_INPUT: joint stair layout cannot materialize public door graph")
        # Store one physical reservation per shared footprint, not one per landing.
        reservations = (LayoutReservation(str(plans[0]["shaft_label"]), ox, oy, sw/TICKS_PER_M, sh/TICKS_PER_M),)
        results.append(replace(floor, rooms=rooms, reservations=reservations,
            total_width=max([room.x+room.width for room in rooms]+[ox+sw/TICKS_PER_M]),
            total_length=max([room.y+room.length for room in rooms]+[oy+sh/TICKS_PER_M])))
    rotation = (plans[0]["geometry"]["rotation_deg"]+180*solver.value(reverse)) % 360
    return tuple(results), (ox, oy), rotation
