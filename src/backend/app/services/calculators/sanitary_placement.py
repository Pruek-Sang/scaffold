"""Bounded preliminary fixture packing, not installation clearance approval."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any

from ortools.sat.python import cp_model
from shapely.affinity import rotate
from shapely.geometry import Polygon, box
from app.services.calculators.sanitary_wall_layout import (
    RULE as WALL_LAYOUT_RULE, draft_body, draft_ports, layout_room,
)
from app.services.sanitary_fixture_profile import PROFILE_ID, PRELIMINARY_ENVELOPES, resolve_fixture_presentation


PLACEMENT_POLICY = {
    "profile_id": "residential-sanitary-footprint-placement/1",
    "coordinate_units": "m",
    "grid_mm": 50,
    "max_deterministic_time": 1.0,
    "max_wall_seconds": 5.0,
    "walkable_types": ["shower", "floor_drain"],
    "anchors": {"water_closet": [0.76, 0.74], "lavatory": [0.28, 0.72],
                "shower": [0.76, 0.24], "floor_drain": [0.48, 0.44],
                "kitchen_sink": [0.24, 0.58]},
    "footprints_mm": {k: [int(w), int(d)] for k, (w, d) in PRELIMINARY_ENVELOPES.items()},
}


def _number(row: dict[str, Any], key: str) -> float:
    value = row.get(key)
    if isinstance(value, bool) or value is None or not math.isfinite(float(value)):
        raise ValueError(f"NEEDS_ENGINEER_INPUT: sanitary placement invalid {key}")
    return float(value)


def _door_sectors(source: dict[str, Any]) -> dict[str, list[Polygon]]:
    walls = {str(wall["id"]): wall for wall in source["walls"]}
    by_floor: dict[str, list[Polygon]] = {}
    for opening in source["openings"]:
        if opening["opening_type"] != "door":
            continue
        wall = walls.get(str(opening["wall_segment_id"]))
        if wall is None or wall["floor_id"] != opening["floor_id"] or wall["room_id"] != opening["room_id"]:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary door host identity conflict")
        side, direction = opening.get("swing_side"), opening.get("swing_direction")
        if side not in {"left", "right"} or direction not in {"inward", "outward"}:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary door swing source missing")
        x, y = _number(wall, "start_x_m"), _number(wall, "start_y_m")
        dx, dy = _number(wall, "end_x_m")-x, _number(wall, "end_y_m")-y
        length = math.hypot(dx, dy)
        width, offset = _number(opening, "width_m"), _number(opening, "position_along_wall_m")
        if length <= 0 or width <= 0 or offset < 0 or offset+width > length+1e-8:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary door span exceeds host")
        ux, uy = dx/length, dy/length
        first, second = (x+ux*offset, y+uy*offset), (x+ux*(offset+width), y+uy*(offset+width))
        hinge, closed = (first, second) if side == "left" else (second, first)
        sign = 1 if direction == "inward" else -1
        a = math.atan2(closed[1]-hinge[1], closed[0]-hinge[0])
        b = math.atan2(ux*sign, -uy*sign)
        turn = (b-a+math.pi) % (2*math.pi)-math.pi
        count = max(1, math.ceil(abs(math.degrees(turn))/0.25))
        points = [hinge] + [(hinge[0]+width*math.cos(a+turn*i/count),
                            hinge[1]+width*math.sin(a+turn*i/count)) for i in range(count+1)]
        # Buffer the inscribed chord error so candidate filtering cannot miss
        # a tiny collision with the actual circular sweep.
        sector = Polygon(points).buffer(width*(1-math.cos(abs(turn)/(2*count)))+1e-9)
        by_floor.setdefault(str(wall["floor_id"]), []).append(sector)
    return by_floor


def _against_walls(owned: list[dict[str, Any]], source: dict[str, Any], polygon: Polygon, half_wall_m: float,
                   doors: list[Polygon], mirror: bool, policy: dict[str, Any]) -> bool:
    """Apply the frozen wall rule to one rectangular room. Leave every other room to the first rule."""
    kinds = [row["fixture_type"] for row in owned]
    if (len(set(kinds)) != len(kinds) or not polygon.equals(polygon.envelope)
            or any(row.get(key) is not None for row in owned for key in ("x_m", "y_m", "presentation"))):
        return False
    x0, y0, x1, y1 = polygon.bounds
    sizes: dict[str, dict[str, Any]] = {}
    for kind in kinds:
        width, depth = policy["footprints_mm"][kind]
        sizes[kind] = deepcopy((source.get("fixture_reservations") or {}).get(kind)) or {
            "width_mm": width, "depth_mm": depth, "profile_id": PROFILE_ID, "status": "derived_preliminary"}

    def local(x: float, y: float) -> tuple[float, float]:
        return ((x1 - x if mirror else x - x0) * 1000, (y - y0) * 1000)

    solved = layout_room(sizes, (x1 - x0) * 1000, (y1 - y0) * 1000, half_wall_m * 1000,
                         [Polygon([local(x, y) for x, y in door.exterior.coords]) for door in doors],
                         policy["anchors"], source["layout_rule"])
    if solved is None:
        return False
    for row in owned:
        u, v = solved["centres"][row["fixture_type"]]
        row["x_m"] = round((x1 - u / 1000) if mirror else x0 + u / 1000, 4)
        row["y_m"] = round(y0 + v / 1000, 4)
        row["presentation"] = resolve_fixture_presentation(row["fixture_type"], {"presentation": sizes[row["fixture_type"]]})
        row["source_ref"] = {
            **row.get("source_ref", {}), "placement_policy_id": source["layout_rule"]["rule_id"],
            "placement_status": "derived_preliminary_not_installation_approval",
            "placement_basis": "mirror_x" if mirror else "original", "layout_check": solved["check"],
            "layout_body_m": draft_body(sizes[row["fixture_type"]], (row["x_m"], row["y_m"])),
            "layout_ports": draft_ports(row["fixture_type"], (row["x_m"], row["y_m"]), row["presentation"],
                                        (x0, y0, x1, y1), half_wall_m, source["layout_rule"])}
    return True


def place_sanitary_fixtures(fixtures: list[dict[str, Any]], source: dict[str, Any],
                            policy: dict[str, Any]) -> list[dict[str, Any]]:
    if source.get("schema") != "scaffold.sanitary_spatial_source/1" or source.get("coordinate_units") != "m":
        raise ValueError("NEEDS_ENGINEER_INPUT: sanitary placement source schema/units invalid")
    if policy != PLACEMENT_POLICY:
        raise ValueError("NEEDS_ENGINEER_INPUT: unsupported sanitary placement policy")
    if "layout_rule" in source and source["layout_rule"] != WALL_LAYOUT_RULE:
        raise ValueError("NEEDS_ENGINEER_INPUT: unsupported sanitary wall layout rule")
    pilot = source.get("pilot_layout") or {}
    if not isinstance(pilot, dict):
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid sanitary pilot orientation")
    mirror = pilot.get("mirror_x", False)
    if type(mirror) is not bool or (pilot and (
            not isinstance(pilot.get("archetype_id"), str) or not pilot["archetype_id"].strip())):
        raise ValueError("NEEDS_ENGINEER_INPUT: invalid sanitary pilot orientation")
    rooms = {str(room["id"]): room for room in source["rooms"]}
    doors = _door_sectors(source)
    output = deepcopy(fixtures)
    for room_id in sorted({str(row["room_id"]) for row in output}):
        room = rooms.get(room_id)
        if room is None:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary fixture room source missing")
        vertices = sorted((v for v in source["boundaries"] if str(v["room_id"]) == room_id),
                          key=lambda v: v["vertex_order"])
        polygon = Polygon([(_number(v, "x_m"), _number(v, "y_m")) for v in vertices])
        if polygon.is_empty or not polygon.is_valid or polygon.area <= 0:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary source boundary invalid")
        walls = [wall for wall in source["walls"] if str(wall["room_id"]) == room_id]
        if not walls:
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary room walls missing")
        if any(_number(wall, "thickness_m") <= 0 for wall in walls):
            raise ValueError("NEEDS_ENGINEER_INPUT: sanitary wall thickness invalid")
        inside = polygon.buffer(-max(_number(w, "thickness_m") for w in walls)/2)
        x0, y0, x1, y1 = polygon.bounds
        # Solve pilot X in room-local template ticks. Validate footprints and
        # real door sectors in world coordinates, including explicit anchors.
        direction = -1 if mirror else 1
        origin = (x1 if mirror else x0) if pilot else 0.0
        origin_tick = round(origin * 10000)
        owned = sorted((row for row in output if str(row["room_id"]) == room_id),
                       key=lambda row: (row["fixture_type"], row["fixture_id"]))
        if "layout_rule" in source and _against_walls(
                owned, source, polygon, max(_number(w, "thickness_m") for w in walls) / 2,
                doors.get(str(room["floor_id"]), []), mirror, policy):
            continue
        model = cp_model.CpModel()
        intervals_x, intervals_y, costs, choices, candidate_counts = [], [], [], [], []
        for index, row in enumerate(owned):
            kind = row["fixture_type"]
            reservation = (source.get("fixture_reservations") or {}).get(kind)
            if reservation and row.get("presentation") is None:
                row["presentation"] = deepcopy(reservation)
            if row.get("presentation") is None:
                width, depth = policy["footprints_mm"][kind]
                row["presentation"] = {"width_mm": width, "depth_mm": depth,
                    "profile_id": PROFILE_ID, "status": "derived_preliminary"}
            presentation = resolve_fixture_presentation(kind, row)
            width, depth = presentation["width_mm"], presentation["depth_mm"]
            if reservation:
                product = reservation["product"]
                if width < product["width_mm"] or depth < product["depth_mm"] + product["rear_mm"]:
                    raise ValueError(f"Fixture reservation too small for {row['fixture_id']}/{product['model']}")
            ax, ay = policy["anchors"][kind]
            start = x1 if mirror else x0
            desired = (start + direction * ax * (x1 - x0), y0 + ay * (y1 - y0))
            explicit = row.get("x_m") is not None or row.get("y_m") is not None
            if explicit:
                locations = [(_number(row, "x_m"), _number(row, "y_m"))]
            else:
                step = policy["grid_mm"]/1000
                locations = [desired] + [(start + direction * i * step, y0 + j * step)
                    for i in range(math.floor((x1-x0)/step)+1)
                    for j in range(math.floor((y1-y0)/step)+1)]
            candidates = []
            rotation = presentation["rotation_deg"]
            radians = math.radians(rotation)
            extent_x = math.ceil((abs(width*math.cos(radians))+abs(depth*math.sin(radians)))*10-1e-8)
            extent_y = math.ceil((abs(width*math.sin(radians))+abs(depth*math.cos(radians)))*10-1e-8)
            for x, y in locations:
                shape = rotate(box(x-width/2000, y-depth/2000, x+width/2000, y+depth/2000),
                               rotation, origin=(x, y))
                if not inside.covers(shape):
                    continue
                if kind not in policy["walkable_types"] and any(
                        shape.intersection(door).area > 1e-12 for door in doors.get(str(room["floor_id"]), [])):
                    continue
                candidates.append((direction * (round(x * 10000) - origin_tick), round(y * 10000)))
            candidates = sorted(set(candidates))
            if not candidates:
                raise ValueError(f"NEEDS_ENGINEER_INPUT: no sanitary placement candidates for {row['fixture_id']}")
            candidate_counts.append(len(candidates))
            attributes = []
            for column in range(2):
                values = [candidate[column] for candidate in candidates]
                variable = model.new_int_var(min(values), max(values), f"attribute{index}_{column}")
                attributes.append(variable)
                desired_tick = round(desired[column]*10000)
                if column == 0:
                    desired_tick = direction * (desired_tick - origin_tick)
                distance = model.new_int_var(0, max(abs(min(values)-desired_tick), abs(max(values)-desired_tick)),
                                             f"distance{index}_{column}")
                # OR-Tools9.12 negates affine coefficients but not their offset
                # in add_abs_equality. A zero-offset delta avoids that defect.
                delta = model.new_int_var(min(values)-desired_tick, max(values)-desired_tick,
                                          f"delta{index}_{column}")
                model.add(delta == variable-desired_tick)
                model.add_abs_equality(distance, delta)
                costs.append(distance)
            model.add_allowed_assignments(attributes, candidates)
            if kind != "floor_drain":
                intervals_x.append(model.new_fixed_size_interval_var(attributes[0]-extent_x//2, extent_x, f"fx{index}"))
                intervals_y.append(model.new_fixed_size_interval_var(attributes[1]-extent_y//2, extent_y, f"fy{index}"))
            choices.append((row, attributes, presentation, explicit))
        model.add_no_overlap_2d(intervals_x, intervals_y)
        model.minimize(sum(costs))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        solver.parameters.max_deterministic_time = policy["max_deterministic_time"]
        solver.parameters.max_time_in_seconds = policy["max_wall_seconds"]
        status = solver.solve(model)
        if status != cp_model.OPTIMAL:
            raise ValueError(f"NEEDS_ENGINEER_INPUT: sanitary candidate layout unresolved for {room_id}; "
                             f"solver={solver.status_name(status)}; candidates={candidate_counts}; "
                             f"wall_seconds={solver.wall_time}")
        final_shapes: list[Polygon] = []
        for row, attributes, presentation, explicit in choices:
            if not explicit:
                row["x_m"] = (origin_tick + direction * solver.value(attributes[0])) / 10000
                row["y_m"] = solver.value(attributes[1]) / 10000
            row["presentation"] = presentation
            row["source_ref"] = {**row.get("source_ref", {}),
                "placement_policy_id": policy["profile_id"],
                "placement_status": "derived_preliminary_not_installation_approval"}
            if pilot:
                row["source_ref"]["placement_basis"] = (
                    "explicit_world" if explicit else "mirror_x" if mirror else "original"
                )
            x, y = float(row["x_m"]), float(row["y_m"])
            width, depth = presentation["width_mm"]/1000, presentation["depth_mm"]/1000
            shape = rotate(box(x-width/2, y-depth/2, x+width/2, y+depth/2),
                           presentation["rotation_deg"], origin=(x, y))
            if not inside.buffer(1e-9).covers(shape):
                raise ValueError("NEEDS_ENGINEER_INPUT: solved sanitary footprint exceeds source room")
            if row["fixture_type"] not in policy["walkable_types"] and any(
                    shape.intersection(door).area > 1e-10 for door in doors.get(str(room["floor_id"]), [])):
                raise ValueError("NEEDS_ENGINEER_INPUT: solved sanitary footprint intersects door sweep")
            if row["fixture_type"] != "floor_drain":
                if any(shape.intersection(other).area > 1e-10 for other in final_shapes):
                    raise ValueError("NEEDS_ENGINEER_INPUT: solved sanitary footprints overlap")
                final_shapes.append(shape)
    return output
