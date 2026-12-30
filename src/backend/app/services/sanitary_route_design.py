"""Design separate pipe axes for the one-storey and two-storey fixed pilots.

The plan draft runs every fixture to the same stack in XY only, so pipes lie on top of each
other and no point has a level. This step rebuilds those drafts as one drain network under the
ground beams and separate upper drains, vents and supply lines at measured levels. Each branch
ends on the pipe it joins. A path is accepted only when it clears the modelled structure and
every other pipe. The result is a preliminary design for an engineer to review. Routes that a
project supplies are never changed, and a house without a complete solution keeps its draft.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import pairwise
from typing import Any

from shapely import STRtree
from shapely.geometry import LineString, MultiPoint, Point, Polygon

from app.services.bim_lapin.axis_distances import XYZ, segment_distance
from app.services.bim_lapin.pipe_route_review import FITTING_M, SLEEVED, body_distance, cut_at_joint, route_solids
from app.services.device_fronts import front_bodies
from app.services.generators.sanitary_route_model import (
    SanitaryFixture,
    SanitaryRouteModel,
    SanitarySegment,
    _assign_display_ids,
    _build_annotations,
    _validate_route_connectivity,
)

VERSION = "scaffold.sanitary_route_design/1"
HIP_VERSION = "scaffold.sanitary_route_design_hip/1"
XY = tuple[float, float]
# Space kept beyond the nominal radius. PVC-U outside diameters exceed DN by up to 14 mm.
CLEARANCE_M = 0.01
VENT_ABOVE_ROOF_M = 0.30
# The drain main starts at its shallowest clear level and goes deeper until every branch fits.
MAIN_DEPTH_STEP_M, MAIN_DEPTH_STEPS = 0.01, 40
# A main that must go deeper than this, to pass under a footing, is a decision for an engineer.
MAIN_DEPTH_LIMIT_M = 1.50
# Upper drains may be hidden between the lower ceilings and the upper slab. Spacing of the levels tried.
CONCEALED_STEP_M = 0.02
# A header may start this far off the wall face when the wall carries a beam.
HEADER_INSETS_M = (0.05, 0.10, 0.15, 0.20)
# A drain branch may be this much longer than its draft, which ran straight to the stack.
DETOUR_M = 0.30
# Connection heights above the finished floor. They are drafting assumptions, not product data.
SUPPLY_HEIGHT_M = {"water_closet": 0.20, "lavatory": 0.55, "kitchen_sink": 0.55, "shower": 1.00}
ASSUMPTIONS = {
    "clearance_beyond_nominal_radius_m": CLEARANCE_M,
    "vent_end_above_roof_m": VENT_ABOVE_ROOF_M,
    "supply_connection_above_floor_m": SUPPLY_HEIGHT_M,
    "deepest_main_below_floor_m": MAIN_DEPTH_LIMIT_M,
    "drain_start": "finished floor at the fixture anchor",
    "source_status": "derived_preliminary",
    "required_review": ["engineer_invert_levels", "outside_diameters_and_fittings", "slab_and_ceiling_sleeves",
                        "fixture_outlet_positions", "main_supply_entry_and_pressure", "roof_flashing"],
}


class NoRoute(Exception):
    """No path on the searched lanes clears the structure and the other pipes."""


class NoBranch(NoRoute):
    def __init__(self, segment_id: str) -> None:
        super().__init__(f"{segment_id} has no clear drain path")
        self.segment_id = segment_id


@dataclass
class _Pipe:
    segment: SanitarySegment
    group: str
    points: list[XYZ]
    radius: float


def _legs(points: list[XYZ]) -> list[tuple[XYZ, XYZ]]:
    return list(pairwise(points))


def _clean(points: Iterable[XYZ]) -> list[XYZ]:
    """Round XY to the stored precision and drop repeated points. Keep every bend."""
    result: list[XYZ] = []
    for x, y, z in points:
        point = (round(x, 4), round(y, 4), round(z, 9))
        if not result or math.dist(point, result[-1]) > 1e-4:
            result.append(point)
    return result


def _length(points: Iterable[tuple[float, ...]]) -> float:
    return sum(math.dist(a, b) for a, b in pairwise(points))


def _slope(label: str | None) -> float:
    from app.services.mep_materializer import _slope_percent

    percent = _slope_percent(label)
    if percent is None:
        raise NoRoute(f"Unreadable slope {label}")
    return percent / 100 * (1 + 1e-7)  # Float rounding must not read as a smaller fall.


class _Router:
    def __init__(self, scene: dict[str, Any], panel: dict[str, Any] | None, *, reserve_hot: bool = False) -> None:
        self.reserve_hot = reserve_hot
        self.scene = scene
        self.solids = route_solids(scene, panel)
        self._index = STRtree([body.footprint for body in self.solids])
        self.pipes: list[_Pipe] = []
        # Bodies that stand on a wall, by floor. Only a layout with its own connection points provides them.
        self.standing: dict[int, list[Polygon]] = {}
        self.basin_inlets: set[str] = set()
        # Space in front of switches, outlets and fans. A path beside it comes first, see `_beside_devices`.
        self.fronts = front_bodies(scene.get("device_fronts") or [])
        self.keep_fronts = False
        # The roof of one Run does not move while its pipes are designed.
        self._roof: dict[XY, float | None] = {}

    def nearby(self, path: LineString | Point, radius: float) -> list[Any]:
        # Index only the immutable frame of this Run. Preserve source order for
        # reproducible diagnostics. Pipe-to-pipe tests read the current route.
        indices = self._index.query(path, predicate="dwithin", distance=radius + CLEARANCE_M + 1e-9)
        return [self.solids[int(i)] for i in sorted(indices)]

    def radius(self, segment: SanitarySegment) -> float:
        if self.scene.get("pipe_dimension_profile"):
            from app.services.calculators.pipe_dimensions import pipe_size

            return pipe_size(segment.material, segment.diameter_mm).outside_mm / 2000
        return segment.diameter_mm / 2000

    def before_device(self, point: XYZ, radius: float) -> bool:
        """A fixed connection inside the kept space. No path from it can leave that space free."""
        gap = radius + CLEARANCE_M
        return any(body.bottom - gap < point[2] < body.top + gap and body.footprint.distance(Point(point[:2])) <= gap
                   for body in self.fronts)

    def blocked_by(self, points: list[XYZ], radius: float, group: str, join: XYZ | None = None,
                   *, take_off: XYZ | None = None) -> str | None:
        """Name the first obstacle of a path, or None."""
        for a, b in _legs(points):
            vertical = a[:2] == b[:2]
            path = Point(a[:2]) if vertical else LineString([a[:2], b[:2]])
            for body in (*self.nearby(path, radius), *(self.fronts if self.keep_fronts else ())):
                if vertical and body.category in SLEEVED:
                    continue  # A planned sleeve, reported as a penetration.
                if (min(a[2], b[2]) > body.top + radius + CLEARANCE_M
                        or max(a[2], b[2]) < body.bottom - radius - CLEARANCE_M
                        or path.distance(body.footprint) > radius + CLEARANCE_M):
                    continue
                gap, _, _ = body_distance(a, b, body)
                if gap < radius + CLEARANCE_M - 1e-6:
                    return f"{body.category}:{body.identity}"
        # Only the two pipes being joined can share a fitting. Never shorten the candidate
        # against a third pipe, even if it passes within the radius of the fitting.
        for other in self.pipes:
            need = radius + other.radius + CLEARANCE_M
            margin = radius + other.radius + FITTING_M
            own = points
            legs = _legs(other.points)
            if other.group == group and join is not None and math.dist(join, points[-1]) <= 1e-3:
                if any(segment_distance(join, join, a, b)[0] <= 1e-3 for a, b in legs):
                    # Only the final arm can enter the fitting. A short drop or turn
                    # here would place the previous leg inside the receiver's envelope.
                    if any(1e-3 < math.dist(p, join) < need - 1e-6 for p in (*points[:-1], *other.points)):
                        return f"pipe:{other.segment.segment_id}"
                    own = cut_at_joint(points, join, margin)
            if group == "vent" and other.group == "drain" and take_off is not None:
                if any(segment_distance(take_off, take_off, a, b)[0] <= 1e-3 for a, b in legs):
                    own = cut_at_joint(own[::-1], take_off, margin)[::-1]
            for a, b in _legs(own):
                (ax, ay, az), (bx, by, bz) = a, b
                x0, x1 = (ax - need, bx + need) if ax < bx else (bx - need, ax + need)
                y0, y1 = (ay - need, by + need) if ay < by else (by - need, ay + need)
                z0, z1 = (az - need, bz + need) if az < bz else (bz - need, az + need)
                for c, d in legs:
                    # Disjoint expanded bounding boxes give a strict lower bound
                    # even on sloped legs. Keep exact distances for every candidate.
                    if ((c[0] > x1 and d[0] > x1) or (c[0] < x0 and d[0] < x0)
                            or (c[1] > y1 and d[1] > y1) or (c[1] < y0 and d[1] < y0)
                            or (c[2] > z1 and d[2] > z1) or (c[2] < z0 and d[2] < z0)):
                        continue
                    if segment_distance(a, b, c, d)[0] < need - 1e-6:
                        return f"pipe:{other.segment.segment_id}"
        return None

    def add(self, segment: SanitarySegment, group: str, points: list[XYZ], join: XYZ | None = None) -> None:
        """Store a pipe and give the pipe it joins an explicit vertex there."""
        if join is not None:
            join = _clean([join])[0]
            for other in self.pipes:
                if other.group != group and not (group == "vent" and other.group == "drain"):
                    continue
                if any(math.dist(join, p) <= 1e-3 for p in other.points):
                    break
                index = next((i for i, (a, b) in enumerate(_legs(other.points))
                              if segment_distance(join, join, a, b)[0] <= 1e-3), None)
                if index is not None:
                    other.points.insert(index + 1, join)
                    break
            else:
                raise NoRoute(f"{segment.segment_id} has no pipe at its joint")
        self.pipes.append(_Pipe(segment, group, points, self.radius(segment)))

    def roof_underside(self, x: float, y: float) -> float:
        from app.services.bim_lapin.scene_compiler import _roof_elevation_at_xy

        if (x, y) not in self._roof:
            self._roof[x, y] = _roof_elevation_at_xy(x, y, self.scene.get("roof_planes") or [])
        level = self._roof[x, y]
        if level is None:
            raise NoRoute("The roof height above a pipe is unknown")
        return level

    def under_roof(self, points: list[XYZ], radius: float) -> bool:
        try:
            return all(z + radius + CLEARANCE_M <= self.roof_underside(x, y) for x, y, z in points)
        except NoRoute:
            # A detour outside the roof rejects this candidate, not all remaining routes.
            return False


def _plan_paths(start: XY, end: XY) -> list[list[XY]]:
    """Orthogonal plan paths, shortest first. The detours use a fixed grid beside both ends."""
    steps = (0.0, 0.15, -0.15, 0.3, -0.3, 0.45, -0.45, 0.6, -0.6, 0.9, -0.9)
    found: dict[tuple[XY, ...], float] = {}
    for dx in steps:
        for base in (start[0], end[0]):
            path = [start, (base + dx, start[1]), (base + dx, end[1]), end]
            found[_corners(path)] = 0.0
    for dy in steps:
        for base in (start[1], end[1]):
            path = [start, (start[0], base + dy), (end[0], base + dy), end]
            found[_corners(path)] = 0.0
    return [list(path) for path in sorted((p for p in found if not _turns_back(p)), key=lambda p: (
        round(sum(math.dist(a, b) for a, b in pairwise(p)), 4), len(p), p))]


def _turns_back(path: tuple[XY, ...]) -> bool:
    return any((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0
               for a, b, c in zip(path, path[1:], path[2:], strict=False))


def _corners(points: list[XY]) -> tuple[XY, ...]:
    """Remove repeated points and points inside a straight run."""
    result: list[XY] = []
    for x, y in points:
        point = (round(x, 4), round(y, 4))
        if result and point == result[-1]:
            continue
        if len(result) > 1 and any(result[-2][k] == result[-1][k] == point[k] for k in (0, 1)):
            k = 0 if result[-2][0] == result[-1][0] == point[0] else 1
            if (point[1 - k] - result[-1][1 - k]) * (result[-1][1 - k] - result[-2][1 - k]) > 0:
                result[-1] = point
                continue
        result.append(point)
    return tuple(result)


def _graded(path: list[XY], end_z: float, slope: float) -> list[XYZ]:
    """Levels of a drain that falls to its end."""
    left = sum(math.dist(a, b) for a, b in pairwise(path))
    result = [(*path[0], end_z + left * slope)]
    for a, b in pairwise(path):
        left -= math.dist(a, b)
        result.append((*b, end_z + left * slope))
    return result


def _joints(router: _Router, group: str, start: XY, *, minimum_dn: int = 0,
            level: float | None = None) -> list[XYZ]:
    """Points of a network a branch may end on, nearest first."""
    found: set[XYZ] = set()
    for pipe in router.pipes:
        if pipe.group != group or pipe.segment.diameter_mm < minimum_dn:
            continue
        for a, b in _legs(pipe.points):
            if a[:2] == b[:2]:
                if level is None:
                    found.add((a[0], a[1], min(a[2], b[2])))
                elif level in (a[2], b[2]):
                    found.add((a[0], a[1], level))
                continue
            if level is not None and not a[2] == b[2] == level:
                continue
            length = math.dist(a[:2], b[:2]) ** 2
            near = sum((start[k] - a[k]) * (b[k] - a[k]) for k in (0, 1)) / length
            for t in {0.0, 1.0, min(1.0, max(0.0, near))}:
                found.add((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2])))
    return sorted(found, key=lambda p: (round(abs(p[0] - start[0]) + abs(p[1] - start[1]), 4), p))


def _drains(router: _Router, main: SanitarySegment, branches: list[SanitarySegment], floor: float,
            deeper: float, *, riser: tuple[SanitarySegment, float] | None = None) -> None:
    slab = min((s.bottom for s in router.solids if s.category == "slabs"), default=None)
    if slab is None:
        raise NoRoute("No ground slab")
    slope, radius = _slope(main.slope_label), router.radius(main)
    path = list(_corners(main.points))
    flat = _graded(path, 0.0, slope)  # Highest point first, falling to the terminal.
    flat = [(x, y, z - flat[0][2]) for x, y, z in flat]
    tops = [slab - radius - CLEARANCE_M]
    for a, b in _legs(flat):
        leg = LineString([a[:2], b[:2]])
        for body in router.nearby(leg, radius):
            if body.bottom < slab + 1e-6 and leg.distance(body.footprint) <= radius + CLEARANCE_M - 1e-6:
                high = max(
                    a[2] + (b[2] - a[2]) * leg.project(Point(*xy[:2]), normalized=True)
                    for xy in body.footprint.exterior.coords)
                tops.append(body.bottom - radius - CLEARANCE_M - high)
    level = min(tops) - deeper - 1e-4  # A sloping axis is a few microns nearer than its level difference.
    points = _clean((x, y, z + level) for x, y, z in flat)
    if floor - points[-1][2] > MAIN_DEPTH_LIMIT_M:
        raise NoRoute(f"{main.segment_id} would lie {floor - points[-1][2]:.2f} m below the floor")
    if reason := router.blocked_by(points, radius, "drain"):
        raise NoRoute(f"{main.segment_id} meets {reason}")
    router.add(main, "drain", points)
    if riser is None:
        _drain_branches(router, main, branches, floor, slab)
        return
    # Keep the place of the riser free while the branches choose their way round it.
    held = _Pipe(riser[0], "drain", [(*points[0][:2], riser[1]), points[0]], router.radius(riser[0]))
    router.pipes.append(held)
    _drain_branches(router, main, branches, floor, slab)
    router.pipes = [pipe for pipe in router.pipes if pipe is not held]


def _drain_branches(router: _Router, main: SanitarySegment, branches: list[SanitarySegment],
                    floor: float, slab: float, *, upper_stack: XYZ | None = None, vent_radius: float = 0.0,
                    first: Sequence[str] = ()) -> None:
    # A toilet branch never empties into a smaller pipe, and small branches join a DN100 pipe.
    stack = main.points[0]
    order = sorted(branches, key=lambda s: (-s.diameter_mm, round(math.dist(s.points[0], stack), 4), s.points[0]))
    order.sort(key=lambda s: first.index(s.segment_id) if s.segment_id in first else len(first))
    for segment in order:
        radius, slope = router.radius(segment), _slope(segment.slope_label)
        anchor = segment.points[0]
        # The vent leaves the vertical part of its drain under the slab. The first bend stays below that joint.
        ceiling = slab - radius - CLEARANCE_M - (2 * vent_radius + .0001 if vent_radius else 0.0)
        longest = _length(segment.points) + DETOUR_M
        route = None
        targets = _joints(router, "drain", anchor, minimum_dn=main.diameter_mm)
        if upper_stack is not None:
            # A second-floor branch must drain on its own floor to the top of the common stack.
            targets = [upper_stack, *(p for p in targets if p[2] >= upper_stack[2] and p != upper_stack)]
        for joint in targets:
            for plan in _plan_paths(anchor, joint[:2]):
                # Orthogonal XY vertices are stored at 0.1 mm. Compare integer ticks so a
                # mirrored 150 mm jog out and back meets the same 300 mm limit on both hands.
                if round(_length(plan) * 10000) > round(longest * 10000):
                    break  # Paths are sorted by length. A deeper main is better than a long way round.
                rise = _length(plan) * slope
                # Arrive level with the pipe, or above an obstacle and then drop into the pipe.
                line = LineString(plan) if len(plan) > 1 else Point(plan[0])
                levels = {joint[2]} | {
                    body.top + radius + CLEARANCE_M + 1e-4 for body in router.nearby(line, radius)
                    if body.bottom < slab and line.distance(body.footprint) <= radius + CLEARANCE_M}
                # Allow a final vertical drop even where there is no intervening solid.
                # A short plan offset can otherwise put its bend inside the receiving pipe.
                if len(plan) > 1:
                    levels.add(joint[2] + radius + router.radius(main) + FITTING_M + 1e-4)
                low = _graded(plan, joint[2], slope)
                options = []
                for end_z in sorted(z for z in levels if joint[2] - 1e-9 <= z <= ceiling - rise + 1e-9):
                    raised = end_z - joint[2]
                    # The drop stands at the pipe it joins, or at an earlier bend.
                    for bend in range(len(plan) - 1, 0 if raised > 1e-9 else len(plan) - 2, -1):
                        high = [(x, y, z + raised) for x, y, z in low[:bend + 1]]
                        options.append(_clean([(*anchor, floor), *high, *low[bend:]]))
                candidate = next((p for p in options if router.blocked_by(p, radius, "drain", joint) is None), None)
                if candidate:
                    route = candidate, joint
                    break
            if route:
                break
        if route is None:
            raise NoBranch(segment.segment_id)
        router.add(segment, "drain", *route)


def _wall_points(router: _Router, anchor: XY, rooms: list[dict[str, Any]], *, floor: int | None = None,
                 radius: float = 0.0, on_wall: bool = False) -> list[XY]:
    """Places for a vertical pipe against a wall of the fixture's room, nearest first."""
    room = next((r for r in rooms if Polygon(r["polygon_m"]).covers(Point(anchor))), None)
    if room is None:
        raise NoRoute("A fixture stands outside every room")
    outline = Polygon(room["polygon_m"])
    walls = [(LineString([w["start_m"][:2], w["end_m"][:2]]), w["thickness_m"], w["id"]) for w in router.scene["walls"]
             if not w.get("floor_id") or w["floor_id"] == room.get("floor_id")]
    # A supply line on the wall face may touch the back of a body. No pipe may pass through one.
    bodies = router.standing.get(floor, []) if floor is not None else []

    def free(point: XY) -> bool:
        return all(body.distance(Point(point)) >= (0.0 if on_wall and point == anchor else radius) - 1e-6 for body in bodies)

    found: set[XY] = set()
    if on_wall and free(anchor) and not _at_opening(router.scene, anchor, room.get("floor_id")):
        found.add(anchor)  # The connection is already on the wall face.
    for a, b in pairwise([*room["polygon_m"], room["polygon_m"][0]]):
        length = math.dist(a, b)
        if length < 0.3:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        station = (anchor[0] - a[0]) * ux + (anchor[1] - a[1]) * uy
        for shift in (0.0, 0.1, -0.1, 0.2, -0.2, 0.3, -0.3, 0.45, -0.45, 0.6, -0.6, 0.8, -0.8, 1.0, -1.0):
            s = min(length - 0.06, max(0.06, station + shift))
            for inset in (0.05, 0.08, 0.11, 0.15, 0.2):
                for side in (1, -1):
                    point = (a[0] + ux * s - side * uy * inset, a[1] + uy * s + side * ux * inset)
                    if not outline.covers(Point(point)):
                        continue
                    host = next((w for w in walls if w[0].distance(Point(point)) <= w[1] / 2 + 0.2), None)
                    if host is None or not free(point) or _at_opening(router.scene, point, room.get("floor_id")):
                        continue
                    found.add((round(point[0], 4), round(point[1], 4)))
    return sorted(found, key=lambda p: (round(abs(p[0] - anchor[0]) + abs(p[1] - anchor[1]), 4), p))


def _at_opening(scene: dict[str, Any], point: XY, floor_id: str | None = None) -> bool:
    for opening in scene.get("openings") or []:
        if floor_id and opening.get("floor_id") and opening["floor_id"] != floor_id:
            continue
        centre, angle = opening["center_m"], math.radians(opening["angle_deg"])
        dx, dy = point[0] - centre[0], point[1] - centre[1]
        along = dx * math.cos(angle) + dy * math.sin(angle)
        across = -dx * math.sin(angle) + dy * math.cos(angle)
        if abs(along) <= opening["width_m"] / 2 + 0.05 and abs(across) <= 0.45:
            return True
    return False


def _toward(start: XY, terminal: XYZ, inset: float) -> XY:
    """Move a plan point off its wall, toward the riser, by at most the distance to it on each axis."""
    x, y = (round(p + max(-inset, min(inset, q - p)), 4) for p, q in zip(start, terminal[:2], strict=True))
    return x, y


def _beside_devices(router: _Router, search: Callable[[], Any], otherwise: Callable[[], Any] | None = None) -> Any:
    """Search for a path that leaves the front of every wall device free, then for any path."""
    if router.fronts:
        router.keep_fronts = True
        try:
            if (found := search()) is not None:
                return found
        finally:
            router.keep_fronts = False
    return (otherwise or search)()


_DEVICES_ON_ONE_LINE = 3


def _steps_beside(router: _Router, path: Sequence[XY], lane: float, radius: float) -> list[list[XY]]:
    """The same plan path with a step around each device front that it meets, shortest first."""
    found: dict[tuple[XY, ...], None] = {}
    frontier = [tuple(path)]
    # One wall can carry a fan of each of two rooms, so a stepped path may still meet the next device.
    for _ in range(_DEVICES_ON_ONE_LINE):
        frontier = [p for p in dict.fromkeys(q for line in frontier for q in _one_step_beside(router, line, lane, radius))
                    if p not in found and not _turns_back(p)]
        found.update(dict.fromkeys(frontier))
    return [list(p) for p in sorted(found, key=lambda p: (
        round(sum(math.dist(a, b) for a, b in pairwise(p)), 4), len(p), p))]


def _one_step_beside(router: _Router, path: Sequence[XY], lane: float, radius: float) -> list[tuple[XY, ...]]:
    """The path with one step, for each device front that it meets. A step never enters the wall behind the device."""
    gap = radius + CLEARANCE_M + 1e-4
    found: dict[tuple[XY, ...], None] = {}
    for index, (a, b) in enumerate(pairwise(path)):
        axis = 0 if a[1] == b[1] else 1  # The direction of this leg in plan.
        for body in router.fronts:
            if not body.bottom - gap < lane < body.top + gap or body.footprint.distance(LineString([a, b])) >= gap:
                continue
            bounds = body.footprint.bounds
            low, high = (bounds[axis] - gap, bounds[axis + 2] + gap), (bounds[1 - axis] - gap, bounds[3 - axis] + gap)
            near, far = low if a[axis] < b[axis] else low[::-1]

            def at(along: float, across: float, axis: int = axis) -> XY:
                x, y = (along, across) if axis == 0 else (across, along)
                return round(x, 4), round(y, 4)

            # The first edge of a front leads from the wall axis into the room, see `device_fronts`.
            wall, room = list(body.footprint.exterior.coords)[:2]

            def behind(p: XY, wall: tuple[float, ...] = wall, room: tuple[float, ...] = room) -> bool:
                return sum((p[k] - wall[k]) * (room[k] - wall[k]) for k in (0, 1)) < 0

            for side in high:
                # A bend of the path beside the device can move with the step instead of adding two more bends.
                enters = [[a, at(near, a[1 - axis]), at(near, side)], *([[at(a[axis], side)]] if index else [])]
                leaves = [[at(far, side), at(far, b[1 - axis]), b], *([[at(b[axis], side)]] if index + 2 < len(path) else [])]
                for middle in ([*enter, *leave] for enter in enters for leave in leaves):
                    if not any(behind(p) for p in middle if p not in (a, b)):
                        found[_corners([*path[:index], *middle, *path[index + 2:]])] = None
    return list(found)


def _overhead(router: _Router, group: str, main: SanitarySegment, branches: list[tuple[SanitarySegment, list[XYZ]]],
              terminal: XYZ, lane: float, rooms: list[dict[str, Any]], *, at_riser: bool = False) -> None:
    """Build a main on its floor and end each branch on a checked joint of that network."""
    ordered = sorted(branches, reverse=True,
                     key=lambda row: (round(math.dist(row[1][0][:2], terminal[:2]), 4), row[0].segment_id))
    radius = router.radius(main)
    # If the furthest fixture projects onto another stack, try a shorter header. Every
    # fixture still needs its own branch to a verified vertex on that header or the stack.
    starts = [row[1][0][:2] for row in ordered]
    if at_riser:
        # A connection on the wall face can lie under the edge beam. Then the header starts beside the beam.
        starts += [_toward(start, terminal, inset) for start in starts for inset in HEADER_INSETS_M]
    else:
        starts = starts[:1]
    connection = terminal if at_riser else None

    def header(plans: Iterable[list[XY]]) -> list[XYZ] | None:
        for plan in plans:
            line = _clean([*((x, y, lane) for x, y in plan), terminal])
            roofed = line if line[-1][2] == lane else line[:-1]
            if router.under_roof(roofed, radius) and router.blocked_by(line, radius, group, connection) is None:
                return line
        return None

    def every_plan() -> Iterable[list[XY]]:
        return (path for start in starts if not at_riser or start != terminal[:2]
                for path in _plan_paths(start, terminal[:2]))

    def beside() -> list[XYZ] | None:
        if router.before_device(terminal, radius):
            return None
        # A small step around the device keeps the network where the later branches expect it.
        plan = list(_corners([p[:2] for p in direct or []]))
        return header([plan]) or header(_steps_beside(router, plan, lane, radius)) or header(every_plan())

    direct = header(every_plan())
    line = _beside_devices(router, beside, lambda: direct) if direct else None
    if line is None:
        raise NoRoute(f"{main.segment_id} has no clear path")
    router.add(main, group, line if group == "vent" else line[::-1], connection)

    def branch(segment: SanitarySegment, take_off: XYZ, radius: float) -> tuple[list[XYZ], XYZ] | None:
        if router.keep_fronts and router.before_device(take_off, radius):
            return None
        standing = bool(router.standing.get(segment.floor_number or 0))
        # The basin inlet is below the bowl. Keep it fixed, but carry the vertical
        # beside the bowl and turn underneath it. There is no approved wall recess.
        basin = group == "supply" and segment.fixture_id in router.basin_inlets
        for x, y in _wall_points(router, take_off[:2], rooms, floor=segment.floor_number, radius=radius,
                                 on_wall=standing and not basin and group in ("supply", "hot")):
            if basin and y + radius > take_off[1] + 1e-6:
                continue
            # The part on the lane is the same for every way to reach this wall point. Reject it once.
            overhead: list[tuple[XYZ, list[XY]]] | None = None
            for low in _plan_paths(take_off[:2], (x, y)):
                base = [(*xy, take_off[2]) for xy in low]
                if router.blocked_by(_clean([*base, (x, y, lane)]), radius, group,
                                     take_off=take_off if group == "vent" else None):
                    continue
                if overhead is None:
                    overhead = [
                        (joint, plan)
                        for joint in _joints(router, group, (x, y), minimum_dn=main.diameter_mm, level=lane)[:6]
                        if joint[2] == lane for plan in _plan_paths((x, y), joint[:2])[:12]
                        if _lane_is_open(router, _clean((*xy, lane) for xy in plan), radius, group, joint)]
                for joint, plan in overhead:
                    points = _clean([*base, *((*xy, lane) for xy in plan)])
                    if (router.under_roof([p for p in points if p[2] == lane], radius)
                            and _clear_at_both_ends(router, points, radius, group, take_off, joint)):
                        return points, joint
        return None

    for segment, foot in branches:
        take_off = foot[0]
        route = _beside_devices(router, partial(branch, segment, take_off, router.radius(segment)))
        if route is None:
            raise NoRoute(f"{segment.segment_id} has no clear path")
        points, joint = route
        if group == "vent":
            router.add(segment, group, points, joint)
            # The vent also leaves the drain of its fixture at an explicit vertex.
            _mark_joint(router, take_off)
        else:
            router.add(segment, group, points[::-1], joint)
    _trim_open_end(router, group, main.segment_id)


def _trim_open_end(router: _Router, group: str, identity: str) -> None:
    """Drop the header beyond its furthest branch. The first plan starts at a fixture, not at a joint."""
    header, = [p for p in router.pipes if p.segment.segment_id == identity]
    # A vent header ends at its terminal. A supply header starts there.
    line = header.points if group == "vent" else header.points[::-1]
    ends = [end for p in router.pipes if p is not header and p.group == group for end in (p.points[0], p.points[-1])]
    first = next((i for i, point in enumerate(line) if any(math.dist(point, end) <= 1e-3 for end in ends)), 0)
    if 0 < first < len(line) - 1:
        line = line[first:]
        header.points = line if group == "vent" else line[::-1]


def _mark_joint(router: _Router, point: XYZ) -> None:
    point = _clean([point])[0]
    for other in router.pipes:
        if other.group != "drain" or any(math.dist(point, p) <= 1e-3 for p in other.points):
            continue
        for index, (a, b) in enumerate(_legs(other.points)):
            if segment_distance(point, point, a, b)[0] <= 1e-3:
                other.points.insert(index + 1, point)
                return


def _lane_is_open(router: _Router, points: list[XYZ], radius: float, group: str, joint: XYZ) -> bool:
    """A blocked lane also blocks each full branch on it, so this only removes branches that would fail."""
    return router.under_roof(points, radius) and (
        len(points) < 2 or router.blocked_by(points, radius, group, joint) is None)


def _clear_at_both_ends(router: _Router, points: list[XYZ], radius: float, group: str, start: XYZ, end: XYZ) -> bool:
    """A branch touches the network at its joint, and a vent also touches the drain it leaves."""
    return len(points) > 1 and router.blocked_by(
        points, radius, group, end, take_off=start if group == "vent" else None,
    ) is None


def _inlet_height(fixture: SanitaryFixture) -> float:
    """Only Z is fixed by the product without a verified host wall and orientation."""
    connection = fixture.presentation.get("connection_reference")
    if connection:
        return float(connection["supply_above_floor_mm"]) / 1000
    if fixture.fixture_type not in SUPPLY_HEIGHT_M:
        raise NoRoute(f"No supply connection height for {fixture.fixture_type}")
    return SUPPLY_HEIGHT_M[fixture.fixture_type]


def declared_ports(model: SanitaryRouteModel, scene: dict[str, Any]) -> list[dict[str, Any]]:
    """State where each fixture expects its drain and cold water, from the layout and the level rules alone.

    No value comes from a designed pipe, so a pipe that ends elsewhere can be named. Drains use the finished
    floor because the Run holds no trap or outlet drawing. These are drafting points, not coring points.
    """
    levels = {s["floor_number"]: float(s["elevation_m"]) for s in scene["storeys"]}
    slabs = {s["floor_number"]: s.get("slab_thickness_m") for s in scene["storeys"]}
    rows = []
    for fixture in sorted(model.fixtures, key=lambda f: f.fixture_id):
        ports = fixture.source_ref.get("layout_ports") or {}
        for key, system in (("drain", "drainage"), ("supply", "supply_cold")):
            if key not in ports:
                continue
            height = _inlet_height(fixture) if key == "supply" else 0.0
            product = key == "supply" and bool(fixture.presentation.get("connection_reference"))
            rows.append({
                "fixture_id": fixture.fixture_id, "tag": fixture.display_id, "system": system,
                "floor_number": fixture.floor_number, "x_m": float(ports[key][0]), "y_m": float(ports[key][1]),
                "z_m": round(levels[fixture.floor_number] + height, 6), "above_floor_mm": round(height * 1000, 3),
                "level_basis": "PRODUCT" if product else "ASSUMED",
                "slab_mm": round(float(slabs[fixture.floor_number] or 0) * 1000, 3) or None,
            })
    return rows


def _standing_bodies(model: SanitaryRouteModel) -> dict[int, list[Polygon]]:
    result: dict[int, list[Polygon]] = {}
    for fixture in model.fixtures:
        body = fixture.source_ref.get("layout_body_m")
        if body and fixture.fixture_type in ("water_closet", "lavatory", "kitchen_sink"):
            x0, y0, x1, y1 = body
            result.setdefault(fixture.floor_number, []).append(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
    return result


def _port_scope(segment: SanitarySegment, by_fixture: dict[str, dict]) -> dict[str, str]:
    """Classify each branch separately in runs with partial product data."""
    if not by_fixture or not segment.fixture_id or segment.system_class == "vent":
        return {}
    key = "supply" if segment.system_class == "supply" else "drain"
    point = by_fixture.get(segment.fixture_id, {}).get(key)
    return {"port_scope": ("DRAFT_XY_FROM_ASSUMED_FINISH_NOT_A_CORING_POINT" if point
                           else "SYMBOL_CENTRE_ONLY_NOT_A_CORING_POINT")}


def hot_points(model: SanitaryRouteModel, scene: dict[str, Any]) -> dict[str, XYZ]:
    """Hot connection of each mixer: the mirror of its cold inlet, on the left of a person who faces the wall."""
    levels = {s["floor_number"]: float(s["elevation_m"]) for s in scene["storeys"]}
    result: dict[str, XYZ] = {}
    for fixture in model.fixtures:
        cold = (fixture.source_ref.get("layout_ports") or {}).get("supply")
        if cold is None or fixture.fixture_type not in ("shower", "lavatory", "kitchen_sink"):
            continue
        x, y = cold
        if fixture.fixture_type == "shower":
            y = 2 * fixture.y_m - y
        else:
            x = 2 * fixture.x_m - x
        result[fixture.fixture_id] = (round(x, 4), round(y, 4), round(levels[fixture.floor_number] + _inlet_height(fixture), 4))
    return result


def _hold_hot_points(router: _Router, model: SanitaryRouteModel, scene: dict[str, Any]) -> None:
    """Keep the place of each hot connection and 150 mm above it free of vents and cold pipes."""
    if not router.reserve_hot:
        return
    owners = {s.fixture_id: s for s in model.segments if s.system_class == "supply" and s.fixture_id}
    for key, (x, y, z) in hot_points(model, scene).items():
        segment = replace(owners[key], segment_id=f"HOLD-HOT-{key}")
        router.pipes.append(_Pipe(segment, "hold", [(x, y, z), (x, y, z + 0.15)], router.radius(segment)))


def design_routes(
    model: SanitaryRouteModel, scene: dict[str, Any], panel: dict[str, Any] | None = None, *, reserve_hot: bool = False,
) -> SanitaryRouteModel:
    """Return the model with designed XYZ routes, or the unchanged draft with a reason in its notes.

    `reserve_hot` keeps the hot connections free. Only a Run with a hot-water study asks for it.
    """
    two = scene.get("sanitary_route_design_version") == HIP_VERSION
    if len(scene["storeys"]) != (2 if two else 1) or any(
        s.source_status != "derived_preliminary" or any(z is not None for z in s.elevations_m) for s in model.segments
    ):
        return model
    floor = scene["storeys"][0]["elevation_m"]
    try:
        router = _Router(scene, panel, reserve_hot=reserve_hot)
        router.basin_inlets = {
            f.fixture_id for f in model.fixtures if f.fixture_type == "lavatory"
            and f.source_ref.get("layout_body_m") and (f.source_ref.get("layout_ports") or {}).get("supply")
        }
        pipes = _two_storeys(model, scene, router) if two else _design(model, scene, floor, router)
        pipes = [pipe for pipe in pipes if pipe.group != "hold"]
    except NoRoute as reason:
        return replace(model, source_notes=[*model.source_notes, f"Pipe levels are not designed: {reason}."])
    basis = ASSUMPTIONS.copy()
    products = {f.fixture_id: f.presentation["connection_reference"]
                for f in model.fixtures if f.presentation.get("connection_reference")}
    if products:
        # Keep legacy kind defaults separate from model-specific values in mixed runs.
        basis["default_supply_connection_above_floor_m"] = basis.pop("supply_connection_above_floor_m")
        basis["supply_connection_by_fixture_m"] = {
            f.fixture_id: _inlet_height(f) for f in model.fixtures if f.supply_diameter_mm > 0}
        basis["fixture_connection_references"] = products
        basis["port_scope"] = "INLET_Z_ONLY_XY_AND_ROUGH_IN_REQUIRE_HOST_WALL"
    ports = {f.fixture_id: f.source_ref["layout_ports"] for f in model.fixtures if "layout_ports" in f.source_ref}
    if ports:
        basis.pop("port_scope", None)
    if scene.get("pipe_dimension_profile"):
        basis["clearance_beyond_outside_radius_m"] = basis.pop("clearance_beyond_nominal_radius_m")
        basis["pipe_dimension_profile"] = scene["pipe_dimension_profile"]
    segments = [replace(
        pipe.segment, points=[p[:2] for p in pipe.points], elevations_m=[p[2] for p in pipe.points],
        source_ref={**pipe.segment.source_ref, "route_design": {
            "version": HIP_VERSION if two else VERSION, **basis, **_port_scope(pipe.segment, ports)}},
    ) for pipe in pipes]
    vent = None if two else next((s for s in segments if s.segment_id == "VENT-MAIN-01"), None)
    terminals = [replace(n, x_m=vent.points[-1][0], y_m=vent.points[-1][1])
                 if vent is not None and n.node_type == "vent_to_roof" else n for n in model.nodes]
    check = _validate_route_connectivity(model.fixtures, segments, terminals)
    if not check["is_complete"]:
        raise ValueError("Designed pipe routes are not connected: " + "; ".join(check["errors"]))
    fixtures, segments = _assign_display_ids(model.fixtures, segments)
    nodes = {kind: [n for n in terminals if n.node_type == kind] for kind in {n.node_type for n in terminals}}
    vents = [n for n in terminals if n.node_type in {"vent_riser", "vent_to_roof"}
             and not n.node_id.endswith("-RISER")]
    annotations = _build_annotations(fixtures, nodes["main_stack"], vents, nodes["cleanout"][0], segments)
    return replace(model, fixtures=fixtures, nodes=terminals, segments=segments, annotations=annotations, source_notes=[
        *model.source_notes, "Pipe levels and branches are a preliminary design clear of the modelled structure."])


def _design(
    model: SanitaryRouteModel, scene: dict[str, Any], floor: float, router: _Router,
) -> list[_Pipe]:
    router.standing = _standing_bodies(model)
    by_class = {kind: [s for s in model.segments if s.system_class in kinds] for kind, kinds in {
        "drain": {"drain", "soil", "waste"}, "vent": {"vent"}, "supply": {"supply"}}.items()}
    if sum(map(len, by_class.values())) != len(model.segments):
        raise NoRoute("The draft includes an unsupported pipe system")
    mains = [s for s in by_class["drain"] if s.fixture_id is None]
    if len(mains) != 1 or any(s.fixture_id is None for s in (*by_class["vent"], *by_class["supply"])):
        raise NoRoute("The draft has no single drain main")
    branches = [s for s in by_class["drain"] if s.fixture_id]
    for step in range(MAIN_DEPTH_STEPS):
        router.pipes = []
        try:
            _drains(router, mains[0], branches, floor, step * MAIN_DEPTH_STEP_M)
            break
        except NoRoute as reason:
            failed = reason
    else:
        raise failed

    _hold_hot_points(router, model, scene)
    slab = min(s.bottom for s in router.solids if s.category == "slabs")
    top = max((s.top for s in router.solids if s.category in {"roof_tie_beams", "ceilings"}), default=None)
    if top is None:
        raise NoRoute("No roof tie beam or ceiling level")
    rooms = [s for s in scene["spaces"] if s["floor_id"] == scene["storeys"][0]["id"]]
    fixtures = {f.fixture_id: f for f in model.fixtures}
    nodes = {n.node_type: n for n in model.nodes}

    supply_dn = max((s.diameter_mm for s in by_class["supply"]), default=0)
    vent_dn = max((s.diameter_mm for s in by_class["vent"]), default=0)
    if by_class["supply"] and scene.get("pipe_dimension_profile"):
        # The input role is nominal (011_lod_level_and_defaults: one inch DN25).
        # PPR distribution is ordered by outside size. Preserve the input on the header.
        nominal = scene["supply_main_nominal_mm"]
        if nominal not in (20, 25, 32):
            raise NoRoute(f"No PPR header series for main {nominal} mm")
        supply_dn = max(supply_dn, 32 if nominal == 25 else nominal)
    supply_radius = max((router.radius(replace(s, diameter_mm=supply_dn)) for s in by_class["supply"]), default=0.)
    vent_radius = max((router.radius(s) for s in by_class["vent"]), default=0.)
    supply_lane = round(top + CLEARANCE_M + supply_radius, 4)
    if by_class["vent"]:
        node = nodes["vent_to_roof"]
        lane = round(top + 2 * CLEARANCE_M + 2 * supply_radius + vent_radius, 4)
        thick = max(p["thickness_m"] / max(0.15, abs((p.get("normal") or [0, 0, 1])[2]))
                    for p in scene["roof_planes"])
        template = by_class["vent"][0]
        main = replace(template, segment_id="VENT-MAIN-01", label=f"Vent main DN{vent_dn}", diameter_mm=vent_dn,
                       fixture_id=None, display_id="", source_ref={"calculation": VERSION})
        foot = [(s, [(*s.points[0], round(slab - router.radius(s) - CLEARANCE_M, 4))]) for s in by_class["vent"]]
        offsets = [(0., 0.)]
        if node.source_status == "derived_preliminary":
            # Keep the proposed penetration if clear. Search nearest stations only for a derived outlet.
            offsets.extend(sorted(((x * .15, y * .15) for x in range(-4, 5) for y in range(-4, 5)
                                   if 0 < x*x + y*y <= 16), key=lambda d: (math.hypot(*d), d)))
        saved = router.pipes
        blocked = "no covered position"
        for dx, dy in offsets:
            x, y = round(node.x_m + dx, 4), round(node.y_m + dy, 4)
            if (dx or dy) and not any(Polygon(r["polygon_m"]).covers(Point(x, y)) for r in rooms):
                continue
            try:
                roof = router.roof_underside(x, y)
                end = (x, y, round(roof + thick + VENT_ABOVE_ROOF_M, 4))
                router.pipes = [replace(pipe, points=list(pipe.points)) for pipe in saved]
                if obstruction := router.blocked_by([(x, y, lane), end], vent_radius, "vent"):
                    blocked = obstruction
                    continue
                _overhead(router, "vent", main, foot, end, lane, rooms)
                break
            except NoRoute as exc:
                blocked = str(exc)
        else:
            raise NoRoute(f"No clear roof vent. Last obstacle: {blocked}")
    if by_class["supply"]:
        node = nodes["water_supply"]
        template = by_class["supply"][0]
        main = replace(template, segment_id="SUPPLY-MAIN-01", label=f"Supply main DN{supply_dn}",
                       diameter_mm=supply_dn, fixture_id=None, display_id="", direction_label="from main supply",
                       source_ref={"calculation": VERSION, **(
                           {"main_nominal_mm": scene["supply_main_nominal_mm"]} if scene.get("pipe_dimension_profile") else {}
                       )})
        foot = []
        for s in by_class["supply"]:
            inlet = _inlet_height(fixtures[s.fixture_id or ""])
            foot.append((s, [(*s.points[-1], floor + inlet)]))
        _overhead(router, "supply", main, foot, (node.x_m, node.y_m, supply_lane), supply_lane, rooms)
    return router.pipes


def _two_storeys(
    model: SanitaryRouteModel, scene: dict[str, Any], router: _Router,
) -> list[_Pipe]:
    """Connect the two fixed wet cores without measuring the offset strokes of the riser symbols."""
    floors = sorted(scene["storeys"], key=lambda storey: storey["floor_number"])
    if [s["floor_number"] for s in floors] != [1, 2]:
        raise NoRoute("Expected a ground floor and one upper floor")
    base, upper = (float(s["elevation_m"]) for s in floors)
    router.standing = _standing_bodies(model)
    by_id = {segment.segment_id: segment for segment in model.segments}
    stacks = {s.system_class: s for s in model.segments if s.is_interfloor_riser}
    if (set(stacks) != {"soil", "vent", "supply"} or len(by_id) != len(model.segments)
            or any(s.points[0] != s.points[-1] or (s.start_floor_number, s.end_floor_number) != (1, 2)
                   for s in stacks.values())):
        raise NoRoute("No aligned set of three risers")
    main, outlet = by_id.get("STACK-OUT-01"), by_id.get("VENT-ROOF-OFFSET")
    if not main or not outlet or outlet.points[0] != stacks["vent"].points[0] or main.points[0] != stacks["soil"].points[0]:
        raise NoRoute("Missing or displaced stack terminal")
    slabs, heads, soffits = {}, {}, {}
    for f in floors:
        number, level = f["floor_number"], f["elevation_m"]
        slab = [body.bottom for body in router.solids if body.category == "slabs" and abs(body.top - level) < .25]
        doors = [o["z_bottom_m"] + o["height_m"] for o in scene["openings"]
                 if o["floor_id"] == f["id"] and o["opening_type"] == "door"]
        # A member that ends below the door heads, such as a half landing beam, is an obstacle and not the soffit.
        caps = [body.bottom for body in router.solids if body.category in {"beams", "roof_tie_beams", "ceilings", "slabs"}
                and level < body.bottom <= level + f["storey_height_m"] and body.top > max(doors, default=level)]
        if not slab or not caps or not doors:
            raise NoRoute(f"Floor {number} lacks a slab, head or overhead level")
        slabs[number], heads[number], soffits[number] = min(slab), max(doors), min(caps)

    def branches(kind: str, number: int) -> list[SanitarySegment]:
        systems = {"soil", "drain", "waste"} if kind == "drain" else {kind}
        return [s for s in model.segments if s.fixture_id and s.floor_number == number and s.system_class in systems]

    def ground(riser: tuple[SanitarySegment, float] | None = None) -> None:
        for step in range(MAIN_DEPTH_STEPS):
            router.pipes = []
            try:
                _drains(router, main, branches("drain", 1), base, step * MAIN_DEPTH_STEP_M, riser=riser)
                return
            except NoRoute as reason:
                if step == MAIN_DEPTH_STEPS - 1 or "below the floor" in str(reason):
                    raise

    stack = stacks["soil"]
    clearance = router.radius(stack) + CLEARANCE_M
    supply_radius, vent_radius = router.radius(stacks["supply"]), router.radius(stacks["vent"])
    separation = supply_radius + vent_radius + CLEARANCE_M + .005
    # Reserve the rise of the upper branches to their fixtures.
    rises = [_slope(s.slope_label) * (_length(s.points) + DETOUR_M) + router.radius(s)
             for s in branches("drain", 2)]
    if not rises:
        raise NoRoute("No upper drain branches")

    def visible() -> tuple[float, float, float]:
        """Every pipe under the lowest beam, the vent header just above the doors."""
        level = round(soffits[1] - max(rises) - CLEARANCE_M - .001, 5)
        if level <= heads[1] + clearance:
            raise NoRoute("No below-beam gravity corridor above the lower doors")
        # A lower lane can pass on a solid wall beside an opening, never through its clear area.
        # Put the larger header below the falling DN100 branches. Only use the lower supply
        # lane if the space above the door cannot fit both pipes under the stack inlet.
        vent = round(heads[1] + CLEARANCE_M + vent_radius + .005, 5)
        supply = round(vent + separation, 5)
        if supply + supply_radius + clearance > level:
            supply = round(vent - separation, 5)
        return level, vent, supply

    def concealed() -> list[tuple[float, float, float]]:
        """Levels between the lower ceilings and the upper slab.

        The first ones also pass under the vents, which leave each upper branch just below the slab.
        Above those, the lowest level comes first. No beam is assumed to be passable. A house whose
        beams cross this space finds no clear path here and keeps the corridor under the beams.
        """
        # Only the rooms the drafted pipes cross set the lanes. A path that leaves them meets the other boards as solids.
        crossed = MultiPoint([p for s in model.segments if s.fixture_id or s in stacks.values() for p in s.points]).envelope
        boards = [body.top for body in router.solids if body.category == "ceilings" and base < body.bottom
                  and body.top < slabs[2] and body.footprint.intersects(crossed)]
        if not boards:
            return []
        vent = round(max(boards) + CLEARANCE_M + vent_radius + .005, 5)
        supply = round(vent + separation, 5)
        highest = round(slabs[2] - max(rises) - CLEARANCE_M - .001, 5)
        lowest = round(supply + supply_radius + clearance + .0001, 5)
        room = highest - lowest
        if room < 0:
            return []
        under_vents = highest - 2 * vent_radius - CLEARANCE_M
        levels = {round(highest - i * CONCEALED_STEP_M, 5) for i in range(int(room / CONCEALED_STEP_M) + 1)} | {lowest}
        return [(level, vent, supply) for level in sorted(
            levels, key=lambda z: (z > under_vents, z if z > under_vents else -z))]

    ground()
    grounded = [replace(pipe, points=list(pipe.points)) for pipe in router.pipes]

    def upper_drains(top: XYZ, retry: bool) -> None:
        """Route the upper drains. With `retry`, a branch that finds no path goes first in a new attempt."""
        held = router.pipes
        first: list[str] = []
        vent_radius = max((router.radius(s) for s in branches("vent", 2)), default=0.0)
        while True:
            router.pipes = [replace(pipe, points=list(pipe.points)) for pipe in held]
            try:
                _drain_branches(router, main, branches("drain", 2), upper, slabs[2], upper_stack=top,
                                vent_radius=vent_radius, first=first)
                return
            except NoBranch as reason:
                if not retry or reason.segment_id in first:
                    raise
                first.insert(0, reason.segment_id)

    def finish(level: float, lower_vent: float, lower_supply: float, retry: bool = False) -> list[_Pipe]:
        router.pipes = [replace(pipe, points=list(pipe.points)) for pipe in grounded]
        foot = router.pipes[0].points[0]
        top = (*foot[:2], level)
        obstruction = router.blocked_by([top, foot], router.radius(stack), "drain", foot)
        if obstruction and obstruction.startswith("pipe:"):
            # A ground branch took the place of the riser. Route the branches again with that place held.
            ground((stack, level))
            foot = router.pipes[0].points[0]
            obstruction = router.blocked_by([top, foot], router.radius(stack), "drain", foot)
        if obstruction:
            raise NoRoute(f"Upper soil riser blocked by {obstruction}")
        router.add(stack, "drain", [top, foot], foot)

        _hold_hot_points(router, model, scene)
        # Each floor has its own headers. Use the upper attic only where it fits under the actual roof.
        upper_supply = round(soffits[2] - supply_radius - CLEARANCE_M - .005, 5)
        upper_vent = round(upper_supply - supply_radius - vent_radius - CLEARANCE_M - .005, 5)
        lanes = {"supply": (lower_supply, upper_supply), "vent": (lower_vent, upper_vent)}
        for group, (low, high) in lanes.items():
            riser = stacks[group]
            axis = [(*riser.points[0], low), (*riser.points[0], high)]
            if low >= high or low <= base or high <= upper:
                raise NoRoute(f"Invalid {group} lane elevations")
            if obstruction := router.blocked_by(axis, router.radius(riser), group):
                raise NoRoute(f"{riser.segment_id} blocked by {obstruction}")
            router.add(riser, group, axis)

        # The three stack positions are fixed. Branches can turn, stacks cannot move aside.
        upper_drains(top, retry)

        # Keep the source penetration chosen for this roof, including the complete outlet offset.
        target = outlet.points[-1]
        thick = max(p["thickness_m"] / max(.15, abs((p.get("normal") or [0, 0, 1])[2])) for p in scene["roof_planes"])
        end = (*target, round(router.roof_underside(*target) + thick + VENT_ABOVE_ROOF_M, 4))
        origin = (*outlet.points[0], upper_vent)
        for plan in _plan_paths(origin[:2], target):
            path = _clean([*((*p, upper_vent) for p in plan), end])
            if (router.under_roof(path[:-1], vent_radius)
                    and not router.blocked_by(path[::-1], vent_radius, "vent", origin)):
                router.add(outlet, "vent", path, origin)
                break
        else:
            raise NoRoute("Roof vent offset has no clear path to its selected penetration")

        fixtures = {f.fixture_id: f for f in model.fixtures}
        for floor in floors:
            number = floor["floor_number"]
            rooms = [room for room in scene["spaces"] if room["floor_id"] == floor["id"]]
            for group in ("vent", "supply"):
                riser = stacks[group]
                lane = lanes[group][number - 1]
                terminal = (*riser.points[0], lane)
                header = replace(riser, segment_id=f"{group.upper()}-MAIN-{number:02d}", floor_number=number,
                                 start_floor_number=None, end_floor_number=None, display_id="",
                                 label=f"{group.title()} main DN{riser.diameter_mm}",
                                 direction_label="toward roof vent" if group == "vent" else "from main supply",
                                 source_ref={"calculation": HIP_VERSION})
                connections = []
                for branch in branches(group, number):
                    if group == "vent":
                        take = (*branch.points[0], round(slabs[number] - router.radius(branch) - CLEARANCE_M, 4))
                    else:
                        inlet = _inlet_height(fixtures[branch.fixture_id or ""])
                        take = (*branch.points[-1], floor["elevation_m"] + inlet)
                    connections.append((branch, [take]))
                if not connections:
                    raise NoRoute(f"No {group} connections at floor {number}")
                _overhead(router, group, header, connections, terminal, lane, rooms, at_riser=True)
        if not by_id.keys() <= {p.segment.segment_id for p in router.pipes}:
            raise NoRoute("A two-storey source route lost its identity")
        return router.pipes

    # Pipes that hang in the rooms are the last choice. Try every hidden level in another order first.
    for retry in (False, True):
        for levels in concealed():
            try:
                return finish(*levels, retry=retry)
            except NoRoute:
                continue
    return finish(*visible())
