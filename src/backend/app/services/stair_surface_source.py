"""Validate frozen stair surfaces and project them without solving a new stair."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any, SupportsFloat, SupportsIndex

from typing_extensions import Buffer

Point = tuple[float, float, float]
TOL = 0.001  # millimetres, not a construction tolerance


class StairSurfaceError(ValueError):
    """A path-specific source error that must prevent drawing invalid ink."""


def _require(condition: bool, path: str, message: str) -> None:
    if not condition:
        raise StairSurfaceError(f"{path}: {message}")


def _number(value: object, path: str) -> float:
    try:
        if not isinstance(value, (str, Buffer, SupportsFloat, SupportsIndex)):
            raise TypeError("unsupported numeric source")
        result = float(value) if not isinstance(value, bool) else math.nan
    except (ValueError, TypeError, OverflowError) as exc:
        raise StairSurfaceError(f"{path}: expected finite number") from exc
    _require(math.isfinite(result), path, "expected finite number")
    return result


def _points(value: object, path: str, count: int | None = None) -> list[Point]:
    if not isinstance(value, list) or not 2 <= len(value) <= 128:
        raise StairSurfaceError(f"{path}: invalid vertex list")
    if count is not None:
        _require(len(value) == count, path, f"expected {count} vertices")
    result: list[Point] = []
    for index, point in enumerate(value):
        if not isinstance(point, (list, tuple)) or len(point) != 3:
            raise StairSurfaceError(f"{path}[{index}]: expected XYZ in mm")
        px, py, pz = (_number(v, f"{path}[{index}][{axis}]") for axis, v in enumerate(point))
        result.append((px, py, pz))
    return result


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= TOL


def _same_points(a: list[Point], b: list[Point]) -> bool:
    return len(a) == len(b) and all(any(math.dist(p, q) <= TOL for q in b) for p in a)


def _edge_at(points: list[Point], z: float) -> list[Point]:
    return [p for p in points if _near(p[2], z)]


def _on_boundary(point: Point, polygon: list[Point]) -> bool:
    for a, b in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        if abs(math.dist(a, point) + math.dist(point, b) - math.dist(a, b)) <= TOL:
            return True
    return False


def validate_stair_surfaces(
    shaft: Mapping[str, Any], *, bottom_level_mm: float | None, top_level_mm: float | None,
) -> Mapping[str, Any] | None:
    """Check serialized geometry independently of the calculator's construction.

    Legacy shaft-only sources remain a gap. Supplied but corrupt surfaces never
    fall back to a rectangle, even when a caller recomputes their checksum.
    """
    properties = shaft.get("properties")
    properties = {} if properties is None else properties
    _require(isinstance(properties, Mapping), "properties", "expected mapping")
    source_value = properties.get("stair_geometry")
    if source_value is None:
        return None
    if not isinstance(source_value, Mapping):
        raise StairSurfaceError("stair_geometry: expected mapping")
    source: Mapping[str, Any] = source_value
    _require(source.get("schema") == "scaffold.stair_surface_source/1"
             and source.get("units") == "mm", "stair_geometry.schema", "unsupported surface schema/units")
    _require(source.get("solver_id") == "SCAFFOLD-PARALLEL-U-STAIR/1"
             and source.get("profile_id") == "SCAFFOLD-RESIDENTIAL-PRELIMINARY-STAIR/1"
             and source.get("source_status") == "derived_preliminary",
             "stair_geometry.profile_id", "unsupported or falsely approved source recipe")
    try:
        encoded = json.dumps({k: v for k, v in source.items() if k != "geometry_sha256"},
                             sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (ValueError, TypeError, OverflowError) as exc:
        raise StairSurfaceError("stair_geometry: non-JSON or non-finite source") from exc
    _require(hashlib.sha256(encoded).hexdigest() == source.get("geometry_sha256"),
             "stair_geometry.geometry_sha256", "checksum mismatch")
    bottom = _number(source.get("bottom_level_mm"), "bottom_level_mm")
    top = _number(source.get("top_level_mm"), "top_level_mm")
    _require(bottom_level_mm is not None and top_level_mm is not None
             and _near(bottom, bottom_level_mm) and _near(top, top_level_mm) and top > bottom,
             "levels", "surface levels differ from served source floors")
    _require(_number(source.get("rotation_deg"), "rotation_deg") in (0, 90, 180, 270),
             "rotation_deg", "only rigid cardinal rotations are supported")
    count = _number(source.get("riser_count"), "riser_count")
    _require(count.is_integer() and 4 <= count <= 128, "riser_count", "invalid count")
    count = int(count)
    rise = _number(source.get("rise_mm"), "rise_mm")
    going = _number(source.get("net_going_mm"), "net_going_mm")
    _require(0 < rise <= 200 + TOL and going >= 220 - TOL and _near(count * rise, top - bottom),
             "rise_mm", "rise sum does not reach upper FFL")
    profile = source.get("profile")
    if not isinstance(profile, Mapping):
        raise StairSurfaceError("profile: missing source profile")
    width = _number(profile.get("clear_width_mm"), "profile.clear_width_mm")
    _require(width >= 800 - TOL and _near(going, _number(profile.get("net_going_mm"), "profile.net_going_mm")),
             "profile", "width/going mismatch")
    guard = _number(profile.get("guard_intrusion_allowance_mm", 0.0), "profile.guard_intrusion_allowance_mm")
    setback = _number(profile.get("guard_post_setback_mm", 0.0), "profile.guard_post_setback_mm")
    tread_width = width + 2 * guard
    _require(guard >= 0 and (
        not guard or 4 * (guard - setback) <= _number(profile.get("flight_gap_mm"), "profile.flight_gap_mm")
    ),
             "profile.guard_intrusion_allowance_mm", "allowance leaves no room for the paired flights")
    _require(setback == 0 or (setback >= 25 and setback + 25 <= guard and 2 * setback < going),
             "profile.guard_post_setback_mm", "posts cannot fit inside the verified clear width")
    reservation = source.get("reservation_mm")
    if not isinstance(reservation, Mapping):
        raise StairSurfaceError("reservation_mm: missing reservation")
    x, y, w, length = [_number(reservation.get(k), f"reservation_mm.{k}")
                       for k in ("x", "y", "width", "length")]
    _require(w > 0 and length > 0, "reservation_mm", "non-positive envelope")
    sx, sy, sw, sl = [_number(shaft.get(k), k) for k in ("x_mm", "y_mm", "width_mm", "length_mm")]
    _require(x >= sx - TOL and y >= sy - TOL and x + w <= sx + sw + TOL
             and y + length <= sy + sl + TOL, "reservation_mm", "outside actual shaft envelope")

    def surface(row: object, path: str, *, horizontal: bool) -> list[Point]:
        if not isinstance(row, Mapping):
            raise StairSurfaceError(f"{path}: expected surface mapping")
        vertices = _points(row.get("vertices_mm"), f"{path}.vertices_mm", 4)
        for point in vertices:
            _require(x - TOL <= point[0] <= x + w + TOL
                     and y - TOL <= point[1] <= y + length + TOL
                     and bottom - TOL <= point[2] <= top + TOL,
                     path, "surface outside reservation/levels")
        edges = [tuple(b[i] - a[i] for i in range(3))
                 for a, b in zip(vertices, [*vertices[1:], vertices[0]], strict=True)]
        _require(all(sum(abs(v) > TOL for v in edge) == 1 for edge in edges),
                 path, "surface is not an ordered cardinal rectangle")
        _require(all(_near(edges[0][i], -edges[2][i]) and _near(edges[1][i], -edges[3][i])
                     for i in range(3))
                 and abs(sum(a * b for a, b in zip(edges[0], edges[1], strict=True))) <= TOL,
                 path, "surface is not a non-degenerate rectangle")
        _require((max(p[2] for p in vertices) - min(p[2] for p in vertices) <= TOL) == horizontal,
                 path, "wrong surface plane")
        return vertices

    landings = source.get("landings")
    if not isinstance(landings, list) or len(landings) != 3:
        raise StairSurfaceError("landings: expected three landings")
    landing_vertices = []
    for index, (row, identity) in enumerate(zip(landings, ("LANDING-BOTTOM", "LANDING-TURN", "LANDING-TOP"), strict=True)):
        path = f"landings[{index}]"
        vertices = surface(row, path, horizontal=True)
        _require(row.get("id") == identity and all(_near(p[2], _number(row.get("level_mm"), path)) for p in vertices),
                 path, "landing identity/level mismatch")
        landing_vertices.append(vertices)
    _require(_near(landing_vertices[0][0][2], bottom) and _near(landing_vertices[2][0][2], top),
             "landings", "access landing differs from source FFL")
    flights = source.get("flights")
    if not isinstance(flights, list) or len(flights) != 2:
        raise StairSurfaceError("flights: expected two flights")
    step_index = 0
    flight_directions = []
    for flight_index, flight in enumerate(flights):
        path = f"flights[{flight_index}]"
        _require(isinstance(flight, Mapping), path, "expected mapping")
        risers, treads = flight.get("risers"), flight.get("treads")
        _require(isinstance(risers, list) and 2 <= len(risers) <= 64
                 and isinstance(treads, list) and len(treads) == len(risers) - 1,
                 path, "missing/extra riser or tread")
        _require(flight.get("riser_count") == len(risers) and flight.get("id") == f"FLIGHT-{flight_index + 1}",
                 path, "flight count/identity mismatch")
        start = bottom + step_index * rise
        _require(_near(_number(flight.get("start_level_mm"), path), start), path, "wrong start FFL")
        checked = []
        for local_index, row in enumerate(risers):
            rp = f"{path}.risers[{local_index}]"
            vertices = surface(row, rp, horizontal=False)
            step_index += 1
            low, high = bottom + (step_index - 1) * rise, bottom + step_index * rise
            _require(row.get("index") == step_index and row.get("id") == f"R-{step_index:03d}",
                     rp, "missing/reordered step index")
            lower, upper = _edge_at(vertices, low), _edge_at(vertices, high)
            _require(len(lower) == len(upper) == 2 and _near(math.dist(*lower), tread_width)
                     and _same_points([(p[0], p[1], high) for p in lower], upper),
                     rp, "wrong width/rise or detached vertical edge")
            checked.append((lower, upper))
        _require(_near(_number(flight.get("end_level_mm"), path), bottom + step_index * rise),
                 path, "wrong flight end FFL")
        for index, tread in enumerate(treads):
            tp = f"{path}.treads[{index}]"
            vertices = surface(tread, tp, horizontal=True)
            expected = [*checked[index][1], *checked[index + 1][0]]
            _require(_same_points(vertices, expected), tp, "tread does not connect adjacent risers")
            expected_index = step_index - len(risers) + index + 1
            _require(tread.get("riser_index") == expected_index and tread.get("id") == f"T-{expected_index:03d}",
                     tp, "tread identity mismatch")
            _require(_same_points(_points(tread.get("nosing_mm"), f"{tp}.nosing_mm", 2), checked[index][1]),
                     tp, "nosing detached from its riser")
            a, b = checked[index][1], checked[index + 1][0]
            center_a = tuple(sum(p[i] for p in a) / 2 for i in range(3))
            center_b = tuple(sum(p[i] for p in b) / 2 for i in range(3))
            delta = tuple(center_b[i] - center_a[i] for i in range(2))
            _require(_near(math.hypot(*delta), going), tp, "wrong net going")
            if index == 0:
                flight_directions.append(delta)
            _require(all(_near(delta[i], flight_directions[-1][i]) for i in range(2)),
                     tp, "flight direction changed")
        lower_landing = landing_vertices[flight_index]
        upper_landing = landing_vertices[flight_index + 1]
        _require(all(_on_boundary(p, lower_landing) for p in checked[0][0])
                 and all(_on_boundary(p, upper_landing) for p in checked[-1][1]),
                 path, "flight does not connect its actual landings")
        if guard:
            rail_height = _number(profile.get("rail_centreline_height_mm"), "profile.rail_centreline_height_mm")
            outer_rail = _points(flight.get("outer_rail_centreline_mm"), f"{path}.outer_rail", len(risers))
            inner_rail = _points(flight.get("inner_rail_centreline_mm"), f"{path}.inner_rail", len(risers))
            dx, dy = (value / going for value in flight_directions[-1])
            for index, (outer, inner, (_, edge)) in enumerate(zip(outer_rail, inner_rail, checked, strict=True)):
                expected = []
                for point, opposite in (edge, tuple(reversed(edge))):
                    expected.append((
                        point[0] + setback * (dx + (opposite[0] - point[0]) / tread_width),
                        point[1] + setback * (dy + (opposite[1] - point[1]) / tread_width),
                        point[2] + rail_height,
                    ))
                _require(_same_points([outer, inner], expected),
                         path, "rail centreline does not follow both seated post positions")
                if setback:
                    support = treads[index]["vertices_mm"] if index < len(treads) else upper_landing
                    _require(all(
                        min(p[axis] for p in support) + 22.5 - TOL <= post[axis]
                        <= max(p[axis] for p in support) - 22.5 + TOL
                        for axis in (0, 1) for post in (outer, inner)
                    ), path, "post base extends beyond the host tread or landing")
    _require(step_index == count and all(_near(flight_directions[0][i], -flight_directions[1][i]) for i in range(2)),
             "flights", "riser count or parallel return mismatch")
    void = _points(source.get("upper_void_vertices_mm"), "upper_void_vertices_mm", 6)
    _require(all(_near(p[2], top) and x - TOL <= p[0] <= x + w + TOL
                 and y - TOL <= p[1] <= y + length + TOL for p in void),
             "upper_void_vertices_mm", "void differs from upper FFL/envelope")
    travel = _points(source.get("travel_path_mm"), "travel_path_mm", 7)

    def center(vertices: list[Point]) -> Point:
        cx, cy, cz = (sum(p[i] for p in vertices) / len(vertices) for i in range(3))
        return cx, cy, cz

    turn_level = landing_vertices[1][0][2]
    first_end = center(_edge_at(_points(flights[0]["risers"][-1]["vertices_mm"], "travel.first"), turn_level))
    second_start = center(_edge_at(_points(flights[1]["risers"][0]["vertices_mm"], "travel.second"), turn_level))
    second_end = center(_edge_at(_points(flights[1]["risers"][-1]["vertices_mm"], "travel.last"), top))
    # The upper reservation is the shaft minus the floor-access corner beyond
    # the final riser. Check its ordered boundary from actual flight geometry,
    # not from a checksum or a second invocation of the stair solver.
    return_axis = 0 if abs(flight_directions[1][0]) > TOL else 1
    last_edge = _edge_at(_points(flights[1]["risers"][-1]["vertices_mm"], "void.last"), top)
    envelope_lower, envelope_upper = [x, y], [x + w, y + length]
    cut_lower, cut_upper = list(envelope_lower), list(envelope_upper)
    if flight_directions[1][return_axis] > 0:
        cut_lower[return_axis] = second_end[return_axis]
    else:
        cut_upper[return_axis] = second_end[return_axis]
    cross_axis = 1 - return_axis
    margin = _number(profile.get("framing_edge_allowance_mm", 0.0), "profile.framing_edge_allowance_mm")
    _require(margin >= 0, "profile.framing_edge_allowance_mm", "negative allowance")
    runner_ends = sorted(p[cross_axis] for p in last_edge)
    access_ends = [min(p[cross_axis] for p in landing_vertices[2]),
                   max(p[cross_axis] for p in landing_vertices[2])]
    _require(access_ends[0] <= runner_ends[0] + TOL and runner_ends[1] <= access_ends[1] + TOL
             and _near(access_ends[1] - access_ends[0], tread_width + margin),
             "landings[2]", "access width differs from the flight and its edge allowance")
    cut_lower[cross_axis], cut_upper[cross_axis] = access_ends
    shaft_corners = [(x, y, top), (x + w, y, top), (x + w, y + length, top), (x, y + length, top)]
    cut = [(cut_lower[0], cut_lower[1], top), (cut_upper[0], cut_lower[1], top),
           (cut_upper[0], cut_upper[1], top), (cut_lower[0], cut_upper[1], top)]
    corner_indices = [i for i, p in enumerate(shaft_corners) if any(math.dist(p, q) <= TOL for q in cut)]
    _require(len(corner_indices) == 1, "upper_void_vertices_mm", "floor access is not one shaft corner")
    corner_index = corner_indices[0]
    corner = shaft_corners[corner_index]
    remaining = [p for p in cut if math.dist(p, corner) > TOL]
    before = [p for p in remaining if _on_boundary(p, [shaft_corners[corner_index - 1], corner])]
    after = [p for p in remaining if _on_boundary(p, [corner, shaft_corners[(corner_index + 1) % 4]])]
    _require(len(before) == len(after) == 1, "upper_void_vertices_mm", "invalid floor-access notch")
    notch_corners = [p for p in remaining if p not in before and p not in after]
    _require(len(notch_corners) == 1, "upper_void_vertices_mm", "degenerate floor-access notch")
    expected_void = [*shaft_corners[:corner_index], before[0], notch_corners[0], after[0], *shaft_corners[corner_index + 1:]]
    ordered_void = any(all(math.dist(p, candidate[(index + offset) % 6]) <= TOL
                           for index, p in enumerate(void))
                       for candidate in (expected_void, list(reversed(expected_void))) for offset in range(6))
    _require(ordered_void, "upper_void_vertices_mm", "ordered boundary differs from actual return-flight access")
    if "upper_slab_opening" in source:
        opening = source["upper_slab_opening"]
        _require(isinstance(opening, Mapping), "upper_slab_opening", "expected explicit proposal mapping")
        _require(opening.get("boundary_ref") == "upper_void_vertices_mm"
                 and opening.get("source_rule") == source["solver_id"]
                 and opening.get("source_status") == "derived_preliminary"
                 and opening.get("coordination_status") == "needs_engineer_review"
                 and _near(_number(opening.get("floor_level_mm"), "upper_slab_opening.floor_level_mm"), top),
                 "upper_slab_opening", "unsupported boundary, level or falsely approved proposal")
    axis = 0 if abs(flight_directions[0][0]) > TOL else 1
    turn_center = center(landing_vertices[1])
    bend_a, bend_b = list(first_end), list(second_start)
    bend_a[axis] = bend_b[axis] = turn_center[axis]
    expected_travel = [center(landing_vertices[0]), first_end, tuple(bend_a), tuple(bend_b),
                       second_start, second_end, center(landing_vertices[2])]
    _require(all(math.dist(a, b) <= TOL for a, b in zip(travel, expected_travel, strict=True)),
             "travel_path_mm", "travel centreline does not follow actual flight/landing sequence")
    return source
