"""Finite, deterministic fixed-size packing when a sourced site bounds the sketch."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence

from ortools.sat.python import cp_model

if TYPE_CHECKING:
    from app.services.calculators.layout_engine import LayoutReservation, RoomLayout
    from app.services.calculators.protected_layout_constraints import ProtectedLayoutConstraints

TICKS_PER_M = 10_000
DETERMINISTIC_TIME_LIMIT = 1.0
WALL_TIME_LIMIT_SECONDS = 5.0
MAX_PATTERN_COORDINATES = 4096


class BoundedLayoutInfeasible(ValueError):
    """The fixed-size source program is proven unable to fit, not timed out."""


def _ticks(value: float) -> int:
    if isinstance(value, bool) or not math.isfinite(value):
        raise ValueError("NEEDS_ENGINEER_INPUT: bounded layout requires finite source coordinates")
    result = round(value*TICKS_PER_M)
    if abs(result/TICKS_PER_M-value) > 1e-8:
        raise ValueError("NEEDS_ENGINEER_INPUT: bounded layout exceeds source0.1mm precision; no dimensions rounded")
    return result


def _normal_starts(sizes: Sequence[int], bound: int, anchors: set[int]) -> list[int] | None:
    # A left/bottom-stable rectangle touches a lower bound, a fixed obstacle,
    # or a chain of other rectangles. Preserve those exact subset-sum positions.
    # If expansion is too large, use the unrestricted integer domain instead.
    sums = {0}
    for size in sizes:
        sums |= {value+size for value in sums if value+size <= bound}
        if len(sums) > MAX_PATTERN_COORDINATES:
            return None
    starts: set[int] = set()
    for anchor in sorted(anchors):
        starts.update(anchor+value for value in sums if 0 <= anchor+value <= bound)
        if len(starts) > MAX_PATTERN_COORDINATES:
            return None
    return sorted(starts)


def _constrain_public_access(model: cp_model.CpModel, rooms: Sequence[RoomLayout],
                             xs: list[cp_model.IntVar], ys: list[cp_model.IntVar],
                             sizes: Sequence[tuple[int, int | cp_model.IntVar]],
                             bounds: tuple[int, int], floor_number: int, *,
                             source_entry_rooms: frozenset = frozenset(),
                             source_fixed_room_ids: frozenset = frozenset(),
                             minimum_sizes: Sequence[tuple[int, int]] | None = None,
                             parking_side: str | None = None) -> None:
    from app.services.calculators.opening_layout import (
        ENTRY_ROOM_TYPES, MIN_DOOR_CLEAR_WIDTH_M, OPENING_EDGE_CLEARANCE_M,
        PRIVATE_TRANSIT_TYPES, PUBLIC_ACCESS_ROOT_TYPES,
    )

    if not rooms:
        return
    if floor_number == 1:
        for index, room in enumerate(rooms):
            if room.room_type.lower() in {"parking", "garage"} and room.room_id not in source_fixed_room_ids:
                model.add(ys[index] == 0)
                if parking_side == "left":
                    model.add(2 * (xs[index] + sizes[index][0]) <= bounds[0])
                elif parking_side == "right":
                    model.add(2 * xs[index] >= bounds[0])
    lower_sizes = minimum_sizes if minimum_sizes is not None else sizes
    private = {i for i, room in enumerate(rooms) if room.room_type.lower() in PRIVATE_TRANSIT_TYPES}
    public = [i for i in range(len(rooms)) if i not in private]
    root_types = ENTRY_ROOM_TYPES if floor_number == 1 else PUBLIC_ACCESS_ROOT_TYPES
    candidates = [i for i in public if rooms[i].room_type.lower() in root_types]
    if not candidates:
        raise BoundedLayoutInfeasible("NEEDS_CLARIFICATION: public room/root source missing; no room invented")
    span = _ticks(MIN_DOOR_CLEAR_WIDTH_M + 2 * OPENING_EDGE_CLEARANCE_M)
    edges = {}
    for i, (wi, hi) in enumerate(sizes):
        for j in range(i + 1, len(rooms)):
            wj, hj = sizes[j]
            separations = []
            for axis, left, right in ((0, i, j), (0, j, i), (1, i, j), (1, j, i)):
                if lower_sizes[left][axis] + lower_sizes[right][axis] > bounds[axis]:
                    continue
                separation = model.new_bool_var(f"room_separation_{axis}_{left}_{right}")
                primary = xs if axis == 0 else ys
                model.add(primary[left] + sizes[left][axis] <= primary[right]).only_enforce_if(separation)
                separations.append(separation)
            model.add_bool_or(separations)
            if i in private and j in private:
                continue
            contacts = []
            for axis, left, right in ((0, i, j), (0, j, i), (1, i, j), (1, j, i)):
                # Variable draft lengths are constrained by the model, not by
                # Python comparisons against a CP-SAT expression.
                possible_reach = [value if isinstance(value, int) else bounds[1-axis]
                    for value in (sizes[left][1-axis], sizes[right][1-axis])]
                if (min(possible_reach) < span
                        or lower_sizes[left][axis] + lower_sizes[right][axis] > bounds[axis]):
                    continue
                contact = model.new_bool_var(f"public_contact_{axis}_{left}_{right}")
                primary, secondary = (xs, ys) if axis == 0 else (ys, xs)
                model.add(primary[left] + sizes[left][axis] == primary[right]).only_enforce_if(contact)
                model.add(secondary[left] + span <= secondary[right] + sizes[right][1-axis]).only_enforce_if(contact)
                model.add(secondary[right] + span <= secondary[left] + sizes[left][1-axis]).only_enforce_if(contact)
                contacts.append(contact)
            edge = model.new_bool_var(f"public_edge_{i}_{j}")
            model.add(sum(contacts) == edge)
            edges[i, j] = edge
    roots = {i: model.new_bool_var(f"public_root_{i}") for i in candidates}
    model.add(sum(roots.values()) == 1)
    depths = {i: model.new_int_var(0, len(public)-1, f"public_depth_{i}") for i in public}
    for i in public:
        parents = []
        for j in public:
            if i == j:
                continue
            first_index, second_index = sorted((i, j))
            adjacent_edge = edges.get((first_index, second_index))
            if adjacent_edge is None:
                continue
            parent = model.new_bool_var(f"public_parent_{i}_{j}")
            model.add(parent <= adjacent_edge)
            model.add(depths[i] == depths[j] + 1).only_enforce_if(parent)
            parents.append(parent)
        root = roots.get(i, 0)
        model.add(sum(parents) + root == 1)
        if i in roots:
            root_variable = roots[i]
            model.add(depths[i] == 0).only_enforce_if(root_variable)
            model.add(depths[i] >= 1).only_enforce_if(root_variable.Not())
            if floor_number == 1 and rooms[i].room_id not in source_entry_rooms:
                boundary: list[cp_model.IntVar] = []
                for coordinate, value in ((xs[i], 0), (ys[i], 0),
                        (xs[i] + sizes[i][0], bounds[0]), (ys[i] + sizes[i][1], bounds[1])):
                    contact = model.new_bool_var(f"public_exterior_{i}_{len(boundary)}")
                    model.add(coordinate == value).only_enforce_if(contact)
                    boundary.append(contact)
                model.add(sum(boundary) >= 1).only_enforce_if(root)
    for i in private:
        model.add(sum(edge for pair, edge in edges.items() if i in pair) >= 1)


def place_fixed_rooms(rooms: Sequence[RoomLayout], reservations: Sequence[LayoutReservation],
                      bounds: tuple[float, float], variant: str, wet_types: frozenset[str], *,
                      public_access_floor: int | None = None,
                      protected_layout: ProtectedLayoutConstraints | None = None,
                      parking_side: str | None = None) -> list[tuple[float, float]]:
    """Solve only placement, never dimensions, rotation, room inventory or obstacles."""
    width, depth = (math.floor(value*TICKS_PER_M+1e-7) for value in bounds)
    sizes = [(_ticks(room.width), _ticks(room.length)) for room in rooms]
    fixed = [(_ticks(row.x), _ticks(row.y), _ticks(row.width), _ticks(row.length)) for row in reservations]
    error = "NEEDS_ENGINEER_INPUT: room/stair layout exceeds sourced hard bounds; no dimensions reduced"
    if (width <= 0 or depth <= 0 or any(w <= 0 or h <= 0 for w, h in sizes)
            or any(x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > width or y+h > depth for x, y, w, h in fixed)):
        raise ValueError(error)
    if (any(w > width or h > depth for w, h in sizes)
            or sum(w*h for w, h in sizes)+sum(w*h for _, _, w, h in fixed) > width*depth):
        raise BoundedLayoutInfeasible(error)
    model = cp_model.CpModel()
    x_anchors = {0, *(x+w for x, _, w, _ in fixed)}
    if variant == "wet_core_right":
        x_anchors.update((width-w+1)//2 for room, (w, _) in zip(rooms, sizes, strict=True)
            if room.room_type.lower() in wet_types)
    x_starts = _normal_starts([w for w, _ in sizes], width, x_anchors)
    y_starts = _normal_starts([h for _, h in sizes], depth, {0, *(y+h for _, y, _, h in fixed)})
    # Rectangle-stability domains need not preserve required contact topology.
    if public_access_floor is not None or protected_layout is not None:
        x_starts = y_starts = None
    xs: list[cp_model.IntVar] = []
    ys: list[cp_model.IntVar] = []
    x_intervals: list[cp_model.IntervalVar] = []
    y_intervals: list[cp_model.IntervalVar] = []
    for index, (room, (w, h)) in enumerate(zip(rooms, sizes, strict=True)):
        x = (model.new_int_var(0, width-w, f"x{index}") if x_starts is None else
             model.new_int_var_from_domain(cp_model.Domain.from_values([value for value in x_starts if value <= width-w]), f"x{index}"))
        y = (model.new_int_var(0, depth-h, f"y{index}") if y_starts is None else
             model.new_int_var_from_domain(cp_model.Domain.from_values([value for value in y_starts if value <= depth-h]), f"y{index}"))
        xs.append(x)
        ys.append(y)
        x_intervals.append(model.new_fixed_size_interval_var(x, w, f"ix{index}"))
        y_intervals.append(model.new_fixed_size_interval_var(y, h, f"iy{index}"))
        if public_access_floor is not None:
            for coordinate, value, limit in ((x, room.x, width-w), (y, room.y, depth-h)):
                hint = _ticks(value)
                if 0 <= hint <= limit:
                    model.add_hint(coordinate, hint)
        if room.room_type.lower() in wet_types and not (
                protected_layout is not None and room.room_id in protected_layout.bound_room_ids):
            if variant == "wet_core_left":
                model.add(2*x+w <= width)
            elif variant == "wet_core_right":
                model.add(2*x+w >= width)
    for index, (fixed_x, fixed_y, w, h) in enumerate(fixed):
        x_intervals.append(model.new_fixed_size_interval_var(fixed_x, w, f"fx{index}"))
        y_intervals.append(model.new_fixed_size_interval_var(fixed_y, h, f"fy{index}"))
    model.add_no_overlap_2d(x_intervals, y_intervals)
    if protected_layout is not None:
        from app.services.calculators.protected_layout_constraints import constrain_protected_layout
        constrain_protected_layout(model, rooms, xs, ys, sizes, protected_layout)
    if public_access_floor is not None:
        _constrain_public_access(model, rooms, xs, ys, sizes, (width, depth), public_access_floor,
            source_entry_rooms=protected_layout.exterior_entry_rooms if protected_layout is not None else frozenset(),
            source_fixed_room_ids=frozenset(protected_layout.fixed_rooms) if protected_layout is not None else frozenset(),
            parking_side=parking_side)
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.search_branching = cp_model.AUTOMATIC_SEARCH
    solver.parameters.max_deterministic_time = DETERMINISTIC_TIME_LIMIT
    solver.parameters.max_time_in_seconds = WALL_TIME_LIMIT_SECONDS
    status = solver.solve(model)
    if status == cp_model.INFEASIBLE:
        raise BoundedLayoutInfeasible(error)
    if status != cp_model.OPTIMAL:
        raise ValueError("NEEDS_ENGINEER_INPUT: bounded layout unproven within finite search budget; no dimensions reduced")
    coordinates = [(solver.value(x), solver.value(y)) for x, y in zip(xs, ys, strict=True)]
    rectangles = [(x, y, w, h) for (x, y), (w, h) in zip(coordinates, sizes, strict=True)]+fixed
    for index, (rect_x, rect_y, w, h) in enumerate(rectangles):
        if rect_x < 0 or rect_y < 0 or rect_x+w > width or rect_y+h > depth:
            raise ValueError("NEEDS_ENGINEER_INPUT: bounded layout solution failed source containment")
        for ax, ay, aw, ah in rectangles[index+1:]:
            if min(rect_x+w, ax+aw) > max(rect_x, ax) and min(rect_y+h, ay+ah) > max(rect_y, ay):
                raise ValueError("NEEDS_ENGINEER_INPUT: bounded layout solution has overlapping source rectangles")
    return [(x/TICKS_PER_M, y/TICKS_PER_M) for x, y in coordinates]
