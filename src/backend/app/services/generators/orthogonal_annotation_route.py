"""Bounded paper-space routing; no model, database or calculation access."""

from __future__ import annotations

import heapq
import math
from bisect import bisect_left
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from time import monotonic
from typing import Literal, TypedDict

Point = tuple[float, float]
Bounds = tuple[float, float, float, float]
State = tuple[int, int, int, bool]
Route = tuple[Point, ...]
Reservations = tuple[tuple[int, Route], ...]
RailSide = Literal["left", "right", "top", "bottom"]

_MAX_ROUTE_EXPLORATIONS = 100_000
# Below the retained actual-sheet meter (3,829,440 states / 64.75 seconds).
# Static rail measurement and joint retries now share this same ceiling.
_MAX_SHEET_EXPLORATIONS = 3_800_000
_MAX_SHEET_SEARCH_SECONDS = 64.0
_MAX_COMPLETED_ROUTE_CACHE_ENTRIES = 256


@dataclass(frozen=True)
class CircularAnnotationObstacle:
    center: Point
    radius: float
    clearance_mm: float | None = None

    def clearance(self, default: float) -> float:
        return default if self.clearance_mm is None else self.clearance_mm


@dataclass(frozen=True)
class CircularAnnotationSource:
    """Owned physical ring, not another symbol's buffered obstacle."""

    center: Point
    radius: float

    def __post_init__(self) -> None:
        if (not isinstance(self.center, tuple) or len(self.center) != 2
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                       for v in (*self.center, self.radius)) or self.radius <= 0.):
            raise ValueError("Invalid paper annotation source outline")


@dataclass(frozen=True)
class AnnotationRouteRequest:
    source_id: str
    anchors: tuple[Point, ...]
    landing: Point
    obstacles: tuple[Bounds, ...]
    landing_start: Point | None = None
    preferred_routes: tuple[tuple[Point, ...], ...] = ()
    circular_obstacles: tuple[CircularAnnotationObstacle, ...] = ()
    # Optional measured glyph edges, each (landing_start, landing). The source
    # anchor remains fixed; a complete route chooses its own actual landing.
    alternative_landings: tuple[tuple[Point, Point], ...] = ()
    source_outline: CircularAnnotationSource | None = None
    # Fixed linework may be crossed, but a leader must not run along it.
    parallel_obstacles: tuple[Bounds, ...] = ()


class AnnotationRoutingBudgetExceeded(ValueError):
    """Search is inconclusive; never treat it as a clear or proven blocked path."""


class AnnotationSheetBudgetExceeded(ValueError):
    """Fatal whole-sheet exhaustion, not a retryable individual-path limit."""


class AnnotationJointPlanningExceeded(ValueError):
    """Completed bounded joint failure with source-owned layout feedback."""

    def __init__(self, message: str, *, source_id: str, attempts_used: int,
                 conflicts: tuple[tuple[str, tuple[str, ...]], ...]) -> None:
        super().__init__(message)
        self.source_id = source_id
        self.attempts_used = attempts_used
        self.conflicts = conflicts

    @property
    def feedback_source_ids(self) -> tuple[str, ...]:
        victims: dict[str, set[str]] = {}
        for source, blockers in self.conflicts:
            for blocker in blockers:
                victims.setdefault(blocker, set()).add(source)
        # Count distinct fenced sources, not repeated retries of one cut.
        ranked_blockers = sorted(victims, key=lambda key: -len(victims[key]))
        return tuple(dict.fromkeys((*ranked_blockers, self.source_id,
            *(identity for source, blocked_by in reversed(self.conflicts)
              for identity in (source, *blocked_by)))))


@dataclass(frozen=True)
class AnnotationSearchBudget:
    max_expansions: int = _MAX_SHEET_EXPLORATIONS
    timeout_seconds: float = _MAX_SHEET_SEARCH_SECONDS
    expansions: int = field(default=0, init=False)
    _started: float = field(default_factory=lambda: monotonic(), init=False, repr=False)

    def __post_init__(self) -> None:
        if (type(self.max_expansions) is not int or not 0 < self.max_expansions <= _MAX_SHEET_EXPLORATIONS
                or isinstance(self.timeout_seconds, bool)
                or not isinstance(self.timeout_seconds, (int, float))
                or not math.isfinite(self.timeout_seconds)
                or not 0 < self.timeout_seconds <= _MAX_SHEET_SEARCH_SECONDS):
            raise ValueError("Invalid sheet annotation search budget")

    def check(self, phase: str, source_id: str) -> None:
        elapsed = monotonic() - self._started
        if elapsed >= self.timeout_seconds or self.expansions >= self.max_expansions:
            raise AnnotationSheetBudgetExceeded(
                f"CAD_TEXT_LAYOUT_OVERFLOW: source {source_id} sheet search budget exhausted; phase={phase}; "
                f"sheet_expansions={self.expansions}; sheet_expansion_limit={self.max_expansions}; "
                f"sheet_elapsed_seconds={elapsed:.3f}; sheet_time_limit_seconds={self.timeout_seconds}; "
                "search_inconclusive=True"
            )

    def consume(self, phase: str, source_id: str) -> None:
        self.check(phase, source_id)
        object.__setattr__(self, "expansions", self.expansions + 1)


class _BudgetOptions(TypedDict, total=False):
    search_budget: AnnotationSearchBudget
    source_id: str


class _PathOptions(_BudgetOptions, total=False):
    parallel_obstacles: tuple[Bounds, ...]
    parallel_clearance_mm: float
    source_outline: CircularAnnotationSource
    goal_directed_ties: bool
    estimate_bends: bool
    landing_exit: Point


class _SelectionOptions(TypedDict, total=False):
    search_budget: AnnotationSearchBudget
    allow_leader_crossings: bool
    leader_trunk_tolerance_mm: float


def measure_annotation_rail_travel(
    anchors: Sequence[Point], *, viewport_bounds: Bounds, bounds: Bounds,
    obstacles: Sequence[Bounds],
    circular_obstacles: Sequence[CircularAnnotationObstacle] = (),
    source_outline: CircularAnnotationSource | None = None,
    search_budget: AnnotationSearchBudget | None = None, source_id: str = "",
) -> dict[RailSide, float]:
    """Measure static clear travel to four rails, not joint routing feasibility.

    The owner supplies actual fixed ink before its new labels exist. A missing
    route disables that rail; an exhausted search remains an explicit error.
    Final labels, landings and every other leader still need the joint gate.
    """
    left, bottom, right, top = viewport_bounds
    if (not anchors or not all(math.isfinite(v) for v in viewport_bounds)
            or left >= right or bottom >= top):
        raise ValueError("Invalid static annotation rail viewport or anchors")
    costs: dict[RailSide, float] = {}
    sides: tuple[RailSide, ...] = ("left", "right", "top", "bottom")
    for side in sides:
        if search_budget is not None:
            search_budget.check(f"static_rail_{side}", source_id)
        anchor = min(anchors, key=lambda p: {
            "left": p[0] - left, "right": right - p[0],
            "top": top - p[1], "bottom": p[1] - bottom,
        }[side])
        target = {"left": (left - 3., anchor[1]), "right": (right + 3., anchor[1]),
                  "top": (anchor[0], top + 3.), "bottom": (anchor[0], bottom - 3.)}[side]
        route_options: _BudgetOptions = {}
        if search_budget is not None:
            route_options["search_budget"] = search_budget
            route_options["source_id"] = source_id
        path = route_orthogonal_annotation(
            anchors, target, bounds=bounds, obstacles=obstacles,
            circular_obstacles=circular_obstacles, goal_directed_ties=True,
            source_outline=source_outline,
            **route_options,
        )
        costs[side] = sum(math.dist(a, b) for a, b in zip(path, path[1:])) if path is not None else math.inf
    return costs


def _validate_route_geometry(anchors: Sequence[Point], landing: Point, bounds: Bounds,
                             obstacles: Sequence[Bounds], clearance_mm: float,
                             circular_obstacles: Sequence[CircularAnnotationObstacle] = ()) -> None:
    left, bottom, right, top = bounds
    if (not all(math.isfinite(value) for value in (*bounds, *landing, clearance_mm))
            or left >= right or bottom >= top or clearance_mm < 0):
        raise ValueError("Invalid paper annotation routing bounds or clearance")
    if any(not all(math.isfinite(value) for value in point) for point in anchors):
        raise ValueError("Invalid paper annotation anchor")
    if any(not all(math.isfinite(value) for value in box)
           or box[0] > box[2] or box[1] > box[3] for box in obstacles):
        raise ValueError("Invalid paper annotation obstacle")
    if any(not all(math.isfinite(value) for value in (*circle.center, circle.radius))
           or circle.radius <= 0
           or (circle.clearance_mm is not None and (
               isinstance(circle.clearance_mm, bool)
               or not isinstance(circle.clearance_mm, (int, float))
               or not math.isfinite(circle.clearance_mm) or circle.clearance_mm < .5))
           for circle in circular_obstacles):
        raise ValueError("Invalid paper annotation circular obstacle")


def _route_bounds(points: Sequence[Point]) -> tuple[Bounds, ...]:
    return tuple((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                 for a, b in zip(points, points[1:]) if math.dist(a, b) > .01)


def _axis_interval_index(intervals: Sequence[tuple[float, float]]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Index the exact union of closed ink intervals without rounding endpoints."""
    return _cached_axis_interval_index(tuple((start, end) for start, end in intervals))


@lru_cache(maxsize=2048)
def _cached_axis_interval_index(intervals: tuple[tuple[float, float], ...]) -> tuple[tuple[float, ...], tuple[float, ...]]:
    # Hints and A* queries share exact unions,not source identity or rounded ink.
    merged: list[tuple[float, float]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return tuple(start for start, _ in merged), tuple(end for _, end in merged)


def _axis_interval_clear(index: tuple[tuple[float, ...], tuple[float, ...]], low: float, high: float) -> bool:
    starts, ends = index
    candidate = bisect_left(ends, low)
    return candidate == len(starts) or starts[candidate] > high


def _circle_segment_clear(a: Point, b: Point, circle: CircularAnnotationObstacle, clearance: float) -> bool:
    closest = (min(max(circle.center[0], min(a[0], b[0])), max(a[0], b[0])),
               min(max(circle.center[1], min(a[1], b[1])), max(a[1], b[1])))
    return math.dist(circle.center, closest) > circle.radius + circle.clearance(clearance) + 1e-9


def _validate_source_anchors(anchors: Sequence[Point], outline: CircularAnnotationSource | None) -> None:
    if outline is None:
        return
    if not isinstance(outline, CircularAnnotationSource):
        raise ValueError("Invalid paper annotation source outline type")
    for point in anchors:
        distance = math.dist(point, outline.center)
        if (any(isinstance(value, bool) for value in point)
                or not (distance <= 1e-9 or math.isclose(distance, outline.radius, rel_tol=0., abs_tol=1e-9))):
            raise ValueError("Invalid paper annotation source anchor: expected center or boundary")


def _source_segment_clear(a: Point, b: Point, outline: CircularAnnotationSource) -> bool:
    dx, dy = b[0] - a[0], b[1] - a[1]
    norm = dx * dx + dy * dy
    t = max(0., min(1., ((outline.center[0]-a[0])*dx + (outline.center[1]-a[1])*dy) / norm)) if norm else 0.
    closest = (a[0] + t*dx, a[1] + t*dy)
    return math.dist(outline.center, closest) >= outline.radius - 1e-9


def _source_route_clear(points: Sequence[Point], outline: CircularAnnotationSource | None) -> bool:
    # Legacy center-origin leaders intentionally start inside their own symbol.
    # Ring-origin leaders may touch/tangent, never enter/reenter its interior.
    return (outline is None or not points or math.dist(points[0], outline.center) <= 1e-9
            or all(_source_segment_clear(a, b, outline) for a, b in zip(points, points[1:])))


def _route_is_clear(points: Sequence[Point], obstacles: Sequence[Bounds], clearance: float,
                    circular_obstacles: Sequence[CircularAnnotationObstacle] = ()) -> bool:
    return (all(x1 < bx0 - clearance or x0 > bx1 + clearance
               or y1 < by0 - clearance or y0 > by1 + clearance
               for x0, y0, x1, y1 in _route_bounds(points)
               for bx0, by0, bx1, by1 in obstacles)
            and all(_circle_segment_clear(a, b, circle, clearance)
                    for a, b in zip(points, points[1:]) for circle in circular_obstacles))


class _FixedInkIndex:
    """Exact closed-axis queries; retain the naive predicate as an independent oracle."""

    def __init__(self, obstacles: Sequence[Bounds], clearance: float,
                 circles: Sequence[CircularAnnotationObstacle] = ()) -> None:
        self._obstacles = tuple(obstacles)
        self._clearance = clearance
        self._circles = tuple(circles)
        expanded = tuple(sorted(set((x0-clearance, y0-clearance, x1+clearance, y1+clearance)
                                    for x0, y0, x1, y1 in obstacles)))

        @lru_cache(maxsize=2048)
        def horizontal(y: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
            return _axis_interval_index(tuple((x0, x1) for x0, y0, x1, y1 in expanded if y0 <= y <= y1))

        @lru_cache(maxsize=2048)
        def vertical(x: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
            return _axis_interval_index(tuple((y0, y1) for x0, y0, x1, y1 in expanded if x0 <= x <= x1))

        circular = self._circles

        @lru_cache(maxsize=2048)
        def circle_axis(axis: int, coordinate: float) -> tuple[CircularAnnotationObstacle, ...]:
            return tuple(circle for circle in circular
                         if abs(circle.center[axis]-coordinate) <= circle.radius+circle.clearance(clearance)+1e-9)

        self._horizontal = horizontal
        self._vertical = vertical
        self._circle_axis = circle_axis

    def clear(self, points: Sequence[Point]) -> bool:
        if any(a[0] != b[0] and a[1] != b[1] for a, b in zip(points, points[1:])):
            return _route_is_clear(points, self._obstacles, self._clearance, self._circles)
        for a, b in zip(points, points[1:]):
            horizontal = a[1] == b[1]
            # The existing route predicate ignores rectangle ink on <=0.01mm
            # legs, but still checks every circle. Preserve both semantics.
            if math.dist(a, b) > .01:
                index = self._horizontal(a[1]) if horizontal else self._vertical(a[0])
                low, high = sorted((a[0], b[0]) if horizontal else (a[1], b[1]))
                if not _axis_interval_clear(index, low, high):
                    return False
        for a, b in zip(points, points[1:]):
            horizontal = a[1] == b[1]
            circles = self._circle_axis(1 if horizontal else 0, a[1] if horizontal else a[0])
            if not all(_circle_segment_clear(a, b, circle, self._clearance) for circle in circles):
                return False
        return True


def _route_is_simple(points: Sequence[Point]) -> bool:
    reduced = tuple(point for index, point in enumerate(points) if not index or point != points[index - 1])
    if any((b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0
           for a, b, c in zip(reduced, reduced[1:], reduced[2:])):
        return False
    boxes = _route_bounds(reduced)
    return all(a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3]
               for index, a in enumerate(boxes) for b in boxes[index + 2:])


def _protected_leg_strip(endpoint: Point, other: Point, clearance: float) -> Bounds:
    """Reserve leg ink perpendicular to its interior, leaving its active junction open."""
    if endpoint[1] == other[1]:
        low, high = sorted((endpoint[0], other[0]))
        if other[0] < endpoint[0]:
            high = math.nextafter(endpoint[0], other[0])
        else:
            low = math.nextafter(endpoint[0], other[0])
        return (low, endpoint[1]-clearance, high, endpoint[1]+clearance)
    low, high = sorted((endpoint[1], other[1]))
    if other[1] < endpoint[1]:
        high = math.nextafter(endpoint[1], other[1])
    else:
        low = math.nextafter(endpoint[1], other[1])
    return (endpoint[0]-clearance, low, endpoint[0]+clearance, high)


def horizontal_landing_route_hints(
    anchor: Point, landing_start: Point, landing: Point, *, bounds: Bounds,
    obstacles: Sequence[Bounds], circular_obstacles: Sequence[CircularAnnotationObstacle] = (),
    clearance_mm: float = 1., max_hints: int = 4,
    search_budget: AnnotationSearchBudget | None = None, source_id: str = "",
    source_outline: CircularAnnotationSource | None = None,
) -> tuple[Route, ...]:
    """Supply a bounded set of measured doglegs; joint routing still owns acceptance."""
    _validate_route_geometry((anchor, landing_start), landing, bounds, obstacles, clearance_mm, circular_obstacles)
    _validate_source_anchors((anchor,), source_outline)
    if (type(max_hints) is not int or not 1 <= max_hints <= 4
            or landing_start[1] != landing[1] or not math.isclose(math.dist(landing_start, landing), 4., abs_tol=1e-9)):
        raise ValueError("Invalid horizontal annotation landing or hint budget")
    if search_budget is not None:
        search_budget.check("horizontal_hint_generation", source_id)
    margin = clearance_mm + .5
    ys = {anchor[1], landing_start[1] - margin, landing_start[1] + margin,
          *(edge + delta for box in obstacles for edge in (box[1], box[3]) for delta in (-margin, margin)),
          *(circle.center[1] + delta * (circle.radius + circle.clearance(clearance_mm) + .5)
            for circle in circular_obstacles for delta in (-1, 1))}
    xs = {anchor[0], landing_start[0] - margin, landing_start[0] + margin,
          *(edge + delta for box in obstacles for edge in (box[0], box[2]) for delta in (-margin, margin)),
          *(circle.center[0] + delta * (circle.radius + circle.clearance(clearance_mm) + .5)
            for circle in circular_obstacles for delta in (-1, 1))}
    if source_outline is not None:
        xs.update(source_outline.center[0] + delta * (source_outline.radius + .5) for delta in (-1, 1))
        ys.update(source_outline.center[1] + delta * (source_outline.radius + .5) for delta in (-1, 1))
    strip = (_protected_leg_strip(landing_start, landing, clearance_mm),)
    ink = _FixedInkIndex(obstacles, clearance_mm, circular_obstacles)
    candidates = (
        *((anchor, (anchor[0], y), (landing_start[0], y), landing_start, landing) for y in ys),
        *((anchor, (x, anchor[1]), (x, landing_start[1]), landing_start, landing) for x in xs),
    )
    normalized = {tuple(point for index, point in enumerate(points)
                        if not index or point != points[index - 1]) for points in candidates}
    ordered = sorted(normalized, key=lambda path: (
        sum(math.dist(a, b) for a, b in zip(path, path[1:])), path))

    def clear_hint(points: Route) -> bool:
        return (all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in points)
                and ink.clear(points)
                and _route_is_simple(points)
                and _source_route_clear(points, source_outline)
                and _route_is_clear(points[:-1], strip, 0.))

    def departure(points: Route) -> tuple[int, int]:
        return ((1 if points[1][0] > anchor[0] else -1), 0) if points[1][1] == anchor[1] else (
            0, (1 if points[1][1] > anchor[1] else -1))

    result = []
    corridors: list[tuple[str, float]] = []
    for points in ordered:
        if search_budget is not None:
            search_budget.check("horizontal_hint_generation", source_id)
        if clear_hint(points):
            corridor = ("x", points[1][0]) if points[1][1] == anchor[1] else ("y", points[1][1])
            # Nearby edge offsets represent the same clearance corridor. Do
            # not spend all four hints on sub-mm copies of one possible fence.
            if any(axis == corridor[0] and abs(value - corridor[1]) <= 2 * clearance_mm
                   for axis, value in corridors):
                continue
            result.append(points)
            corridors.append(corridor)
            if len(result) == max_hints:
                break
    if result and max_hints > 1:
        direction = departure(result[0])
        opposite = (-direction[0], -direction[1])
        if not any(departure(points) == opposite for points in result):
            # Keep the cheapest route, but reserve one bounded alternative for
            # escaping over the other side of a fixed dimension/symbol fence.
            for points in ordered:
                if search_budget is not None:
                    search_budget.check("horizontal_opposite_hint", source_id)
                if departure(points) != opposite or not clear_hint(points):
                    continue
                corridor = ("x", points[1][0]) if points[1][1] == anchor[1] else ("y", points[1][1])
                retained = corridors[:-1] if len(result) == max_hints else corridors
                if any(axis == corridor[0] and abs(value - corridor[1]) <= 2 * clearance_mm
                       for axis, value in retained):
                    continue
                if len(result) == max_hints:
                    result[-1] = points
                else:
                    result.append(points)
                break
    return tuple(result)


def orthogonal_landing_route_hints(
    anchor: Point, landing_start: Point, landing: Point, *, bounds: Bounds,
    obstacles: Sequence[Bounds], circular_obstacles: Sequence[CircularAnnotationObstacle] = (),
    clearance_mm: float = 1., max_hints: int = 4,
    search_budget: AnnotationSearchBudget | None = None, source_id: str = "",
    source_outline: CircularAnnotationSource | None = None,
) -> tuple[Route, ...]:
    """Select in a tail-owned frame; world-axis tie ordering cannot choose a fence."""
    if landing_start[0] != landing[0] and landing_start[1] != landing[1]:
        raise ValueError("Invalid orthogonal annotation landing")
    axis = 0 if landing_start[1] == landing[1] else 1
    forward = 1. if landing[axis] > landing_start[axis] else -1.
    source_side = 1. if anchor[1-axis] >= landing_start[1-axis] else -1.

    def local(point: Point) -> Point:
        return point[axis]*forward, point[1-axis]*source_side

    def world(point: Point) -> Point:
        x, y = point[0]*forward, point[1]*source_side
        return (x, y) if axis == 0 else (y, x)

    def local_bounds(box: Bounds) -> Bounds:
        a, b = local((box[0], box[1])), local((box[2], box[3]))
        return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])

    hints = horizontal_landing_route_hints(local(anchor), local(landing_start), local(landing),
        bounds=local_bounds(bounds), obstacles=tuple(map(local_bounds, obstacles)),
        circular_obstacles=tuple(CircularAnnotationObstacle(local(c.center), c.radius, c.clearance_mm)
                                 for c in circular_obstacles),
        source_outline=(CircularAnnotationSource(local(source_outline.center), source_outline.radius)
                        if source_outline is not None else None),
        clearance_mm=clearance_mm, max_hints=max_hints, search_budget=search_budget, source_id=source_id)
    return tuple(tuple(map(world, path)) for path in hints)


def _replace_conflicting_reservations(index: int, path: Route, reservations: Reservations,
                                     clearance: float) -> Reservations:
    """Replace only provisional hints; displaced requests still need real routes."""
    retained = tuple((key, points) for key, points in reservations
                     if key != index and _route_is_clear(path, _route_bounds(points), clearance))
    return tuple(sorted((*retained, (index, path))))


@dataclass(frozen=True)
class _RouteSelection:
    routes: dict[int, Route] | None
    blocked_selections: tuple[tuple[int, tuple[tuple[int, Route], ...]], ...]
    search_steps: int
    search_exhausted: bool = False


def _shared_leader_trunk(a: Bounds, b: Bounds, tolerance: float = .01) -> bool:
    """An annotation crossing is not a shared indistinguishable line segment."""
    # Lateral clearance is independent of common-span length: a short
    # parallel leg can still print merged; a perpendicular crossing cannot.
    minimum_span = min(tolerance, .01)
    return ((a[1] == a[3] and b[1] == b[3] and abs(a[1] - b[1]) < tolerance - 1e-9
             and min(a[2], b[2]) - max(a[0], b[0]) > minimum_span)
            or (a[0] == a[2] and b[0] == b[2] and abs(a[0] - b[0]) < tolerance - 1e-9
                and min(a[3], b[3]) - max(a[1], b[1]) > minimum_span))


def _parallel_ink_clear(points: Sequence[Point], segments: Sequence[Bounds], tolerance: float) -> bool:
    # Search edges can be shorter than the final common-span threshold. Reject
    # every positive parallel span so grid subdivision cannot hide merged ink.
    for a, b in zip(points, points[1:]):
        if a == b:
            continue
        for x0, y0, x1, y1 in segments:
            if (a[1] == b[1] and y0 == y1 and abs(a[1]-y0) < tolerance-1e-9
                    and min(max(a[0], b[0]), x1)-max(min(a[0], b[0]), x0) > 1e-9):
                return False
            if (a[0] == b[0] and x0 == x1 and abs(a[0]-x0) < tolerance-1e-9
                    and min(max(a[1], b[1]), y1)-max(min(a[1], b[1]), y0) > 1e-9):
                return False
    return True


def _candidate_route_conflicts(
    candidates: Sequence[Sequence[Route]], clearance: float, *,
    search_budget: AnnotationSearchBudget | None = None,
    allow_leader_crossings: bool = False,
    leader_trunk_tolerance_mm: float = .01,
) -> dict[tuple[int, int, int], int]:
    """Build symmetric exact-ink masks with one geometry pass per route."""
    geometry: list[list[tuple[tuple[Bounds, ...], Bounds | None]]] = []
    for index, routes in enumerate(candidates):
        if search_budget is not None:
            search_budget.check("candidate_conflicts", str(index))
        group = []
        for route in routes:
            segments = _route_bounds(route)
            envelope = (min(box[0] for box in segments), min(box[1] for box in segments),
                        max(box[2] for box in segments), max(box[3] for box in segments)) if segments else None
            group.append((segments, envelope))
        geometry.append(group)

    envelope_clearance = max(clearance, leader_trunk_tolerance_mm) if allow_leader_crossings else clearance

    def disjoint(a: Bounds, b: Bounds) -> bool:
        return (a[2] < b[0]-envelope_clearance or a[0] > b[2]+envelope_clearance
                or a[3] < b[1]-envelope_clearance or a[1] > b[3]+envelope_clearance)

    def mutually_disjoint(a: Bounds, b: Bounds) -> bool:
        # Subtraction/addition can disagree by one representable float. Both
        # independently checked owners must clear; never relax either direction.
        return disjoint(a, b) and disjoint(b, a)

    conflicts = {(left, option, right): 0 for left, routes in enumerate(candidates)
                 for option in range(len(routes)) for right in range(len(candidates)) if left != right}
    if allow_leader_crossings:
        # Retain every option bit while comparing identical owned ink once.
        axes: tuple[dict[int, dict[Bounds, int]], ...] = ({}, {})
        for owner, route_geometry in enumerate(geometry):
            for option, (segments, _) in enumerate(route_geometry):
                for segment in segments:
                    if segment[1] == segment[3]:
                        axis = 0
                    elif segment[0] == segment[2]:
                        axis = 1
                    else:
                        continue
                    owned = axes[axis].setdefault(owner, {})
                    owned[segment] = owned.get(segment, 0) | (1 << option)
        for axis, owners in enumerate(axes):
            indexed = {owner: sorted((segment[1] if axis == 0 else segment[0], segment, mask)
                                    for segment, mask in segments.items())
                       for owner, segments in owners.items()}
            identities = sorted(indexed)
            for left_index, owner in enumerate(identities):
                for other_owner in identities[left_index+1:]:
                    if search_budget is not None:
                        search_budget.check("candidate_conflicts", str(owner))
                    peers = indexed[other_owner]
                    first = 0
                    for coordinate, segment, mask in indexed[owner]:
                        if search_budget is not None:
                            search_budget.check("candidate_conflicts", str(owner))
                        while first < len(peers) and coordinate-peers[first][0] >= leader_trunk_tolerance_mm-1e-9:
                            first += 1
                        for other_index in range(first, len(peers)):
                            other_coordinate, other_segment, other_mask = peers[other_index]
                            if other_coordinate-coordinate >= leader_trunk_tolerance_mm-1e-9:
                                break
                            if search_budget is not None and other_index % 128 == 0:
                                search_budget.check("candidate_conflicts", str(owner))
                            if not _shared_leader_trunk(segment, other_segment, leader_trunk_tolerance_mm):
                                continue
                            bits = mask
                            while bits:
                                bit = bits & -bits
                                conflicts[owner, bit.bit_length()-1, other_owner] |= other_mask
                                bits ^= bit
                            bits = other_mask
                            while bits:
                                bit = bits & -bits
                                conflicts[other_owner, bit.bit_length()-1, owner] |= mask
                                bits ^= bit
        return conflicts
    for left, route_geometry in enumerate(geometry):
        for right in range(left+1, len(geometry)):
            for option, (segments, envelope) in enumerate(route_geometry):
                if search_budget is not None:
                    search_budget.check("candidate_conflicts", str(left))
                for other, (other_segments, other_envelope) in enumerate(geometry[right]):
                    if envelope is None or other_envelope is None or mutually_disjoint(envelope, other_envelope):
                        continue
                    if any((_shared_leader_trunk(a, b, leader_trunk_tolerance_mm) if allow_leader_crossings else not mutually_disjoint(a, b))
                           for a in segments for b in other_segments):
                        conflicts[left, option, right] |= 1 << other
                        conflicts[right, other, left] |= 1 << option
    return conflicts


def _select_nonintersecting_routes(candidates: Sequence[Sequence[Route]], clearance: float,
                                 max_search_steps: int, *,
                                 search_budget: AnnotationSearchBudget | None = None,
                                 allow_leader_crossings: bool = False,
                                 leader_trunk_tolerance_mm: float = .01) -> _RouteSelection:
    """Forward-check proven path candidates; never accept a partial inventory."""
    if any(not routes for routes in candidates):
        return _RouteSelection(None, (), 0)
    conflicts = _candidate_route_conflicts(candidates, clearance, search_budget=search_budget,
                                          allow_leader_crossings=allow_leader_crossings,
                                          leader_trunk_tolerance_mm=leader_trunk_tolerance_mm)
    planned: dict[int, int] = {}
    steps = 0
    search_exhausted = False
    blocked_selections: set[tuple[int, tuple[tuple[int, Route], ...]]] = set()

    def search(domains: dict[int, int]) -> bool:
        nonlocal steps, search_exhausted
        if search_budget is not None:
            search_budget.check("candidate_selection", ",".join(map(str, domains)))
        if not domains:
            return True
        current = min(domains, key=lambda key: (domains[key].bit_count(), key))
        options = [index for index in range(len(candidates[current])) if domains[current] & (1 << index)]
        options.sort(key=lambda index: (
            sum((mask & conflicts[current, index, key]).bit_count()
                for key, mask in domains.items() if key != current),
            sum(math.dist(a, b) for a, b in zip(candidates[current][index], candidates[current][index][1:])),
            candidates[current][index],
        ))
        for option in options:
            if steps >= max_search_steps:
                search_exhausted = True
                return False
            steps += 1
            remaining = {key: mask & ~conflicts[current, option, key]
                         for key, mask in domains.items() if key != current}
            if any(not mask for mask in remaining.values()):
                chosen = {**planned, current: option}
                for victim, mask in remaining.items():
                    if mask:
                        continue
                    blockers = tuple((key, candidates[key][value]) for key, value in sorted(chosen.items())
                                     if conflicts[key, value, victim])
                    blocked_selections.add((victim, blockers))
                continue
            planned[current] = option
            if search(remaining):
                return True
            del planned[current]
        return False

    complete = search({key: (1 << len(routes)) - 1 for key, routes in enumerate(candidates)})
    return _RouteSelection(
        {key: candidates[key][option] for key, option in planned.items()} if complete else None,
        tuple(sorted(blocked_selections, key=lambda row: (len(row[1]), row))), steps, search_exhausted,
    )


def route_orthogonal_annotations(
    requests: Sequence[AnnotationRouteRequest], *, bounds: Bounds,
    clearance_mm: float = 1.0, max_plan_attempts: int = 24,
    leader_clearance_mm: float | None = None,
    repair_future_conflicts: bool = False,
    search_budget: AnnotationSearchBudget | None = None,
    allow_leader_crossings: bool = False,
    leader_trunk_tolerance_mm: float = .01,
) -> dict[str, tuple[Point, ...]]:
    """Plan a complete set before emitting ink, with bounded conflict-directed retries.

    A clear source and landing are insufficient: an earlier leader can fence
    off a later target. On failure, find the earlier routes crossing that
    target's independent path and retry it before those blockers. If greedy
    orders cycle, reserve a proven path so earlier leaders must choose another
    geometry. Approved annotation crossings may bypass mutual leader clearance,
    never fixed text/symbol obstacles, source truth or shared trunks. Defaults
    remain strict for other drawing callers, including engineering connections.
    """
    if len({row.source_id for row in requests}) != len(requests):
        raise ValueError("Duplicated paper annotation source")
    if not isinstance(repair_future_conflicts, bool):
        raise ValueError("Invalid joint annotation retry policy")
    if leader_clearance_mm is not None and (not math.isfinite(leader_clearance_mm) or leader_clearance_mm < 0):
        raise ValueError("leader clearance must be finite nonnegative paper mm")
    leader_gap = max(clearance_mm, leader_clearance_mm or 0.)

    def leader_bounds(points: Route) -> tuple[Bounds, ...]:
        # Static obstacles retain the original clearance. Only previous and
        # reserved leaders get the additional separation in paper space.
        extra = leader_gap - clearance_mm
        return tuple((x0-extra, y0-extra, x1+extra, y1+extra)
                     for x0, y0, x1, y1 in _route_bounds(points))

    if not isinstance(allow_leader_crossings, bool):
        raise ValueError("Invalid annotation crossing policy")
    if (isinstance(leader_trunk_tolerance_mm, bool) or not isinstance(leader_trunk_tolerance_mm, (int, float))
            or not math.isfinite(leader_trunk_tolerance_mm) or leader_trunk_tolerance_mm <= 0.):
        raise ValueError("Invalid annotation trunk tolerance")
    if repair_future_conflicts and search_budget is None:
        search_budget = AnnotationSearchBudget()
    if search_budget is not None:
        search_budget.check("joint_start", requests[0].source_id if requests else "empty")
    if isinstance(max_plan_attempts, bool) or not isinstance(max_plan_attempts, int) or max_plan_attempts < 1:
        raise ValueError("Invalid paper annotation planning limit")
    _validate_route_geometry((), (bounds[0], bounds[1]), bounds, (), clearance_mm)
    for row in requests:
        _validate_route_geometry(row.anchors, row.landing, bounds, row.obstacles, clearance_mm, row.circular_obstacles)
        if row.parallel_obstacles:
            _validate_route_geometry((), row.landing, bounds, row.parallel_obstacles, leader_trunk_tolerance_mm)
            if any((x0 != x1 and y0 != y1) or (x0 == x1 and y0 == y1)
                   for x0, y0, x1, y1 in row.parallel_obstacles):
                raise ValueError("Invalid parallel annotation ink obstacle")
        _validate_source_anchors(row.anchors, row.source_outline)
        if row.landing_start is not None:
            _validate_route_geometry((), row.landing_start, bounds, (), clearance_mm)
            if row.landing_start[0] != row.landing[0] and row.landing_start[1] != row.landing[1]:
                raise ValueError("Invalid paper annotation diagonal landing")
        if len(row.alternative_landings) > 1:
            raise ValueError("Invalid paper annotation alternative landing count")
        for start, landing in row.alternative_landings:
            _validate_route_geometry((), landing, bounds, (), clearance_mm)
            _validate_route_geometry((), start, bounds, (), clearance_mm)
            if (math.dist(start, landing) <= .01
                    or start[0] != landing[0] and start[1] != landing[1]
                    or any(not (bounds[0] <= point[0] <= bounds[2]
                                and bounds[1] <= point[1] <= bounds[3]) for point in (start, landing))):
                raise ValueError("Invalid paper annotation alternative landing")
        for points in row.preferred_routes:
            _validate_route_geometry(points, row.landing, bounds, (), clearance_mm)
    initial = tuple(range(len(requests)))
    initial_plan: tuple[tuple[int, ...], Reservations] = (initial, ())
    pending, seen = deque([initial_plan]), {initial_plan}
    attempted = 0
    last_source = ""
    failures: list[tuple[str, tuple[str, ...]]] = []
    static_routes: dict[int, Route | None] = {}
    candidate_replans = 0
    candidate_extra_routes = 0
    selection_search_exhausted = False
    selection_step_limit = max_plan_attempts * len(requests)
    selection_budget = selection_step_limit
    selection_options: _SelectionOptions = {}
    if search_budget is not None:
        selection_options["search_budget"] = search_budget
    if allow_leader_crossings:
        selection_options["allow_leader_crossings"] = True
        selection_options["leader_trunk_tolerance_mm"] = leader_trunk_tolerance_mm
    path_search_exhaustions: list[str] = []

    def complete_result(routes: dict[str, Route]) -> dict[str, Route]:
        if set(routes) != {row.source_id for row in requests}:
            raise ValueError("CAD_TEXT_LAYOUT_OVERFLOW: final joint source inventory differs")
        geometry = {identity: _route_bounds(path) for identity, path in routes.items()}
        for index, row in enumerate(requests):
            if search_budget is not None:
                search_budget.check("joint_output_validation", row.source_id)
            points = routes[row.source_id]
            ending = next(((start, end) for start, end in ((row.landing_start, row.landing), *row.alternative_landings)
                           if points and points[-1] == end and (start is None or len(points) >= 2 and points[-2] == start)), None)
            if (len(points) < 2 or points[0] not in row.anchors or ending is None
                    or any(not (bounds[0] <= point[0] <= bounds[2] and bounds[1] <= point[1] <= bounds[3]) for point in points)
                    or any(a == b or a[0] != b[0] and a[1] != b[1] for a, b in zip(points, points[1:]))
                    or not _route_is_simple(points)
                    or not _source_route_clear(points, row.source_outline)
                    or not _parallel_ink_clear(points, row.parallel_obstacles, leader_trunk_tolerance_mm)
                    or not _route_is_clear(points, row.obstacles, clearance_mm, row.circular_obstacles)
                    or ending[0] is not None and not _route_is_clear(points[:-1],
                        (_protected_leg_strip(ending[0], ending[1], clearance_mm),), 0.)):
                raise ValueError(f"CAD_TEXT_LAYOUT_OVERFLOW: source {row.source_id} final source geometry violation")
            for other in requests[index+1:]:
                conflict = (any(_shared_leader_trunk(a, b, leader_trunk_tolerance_mm) for a in geometry[row.source_id]
                                for b in geometry[other.source_id]) if allow_leader_crossings else
                            not _route_is_clear(routes[row.source_id], geometry[other.source_id], leader_gap)
                            or not _route_is_clear(routes[other.source_id], geometry[row.source_id], leader_gap))
                if conflict:
                    raise ValueError(f"CAD_TEXT_LAYOUT_OVERFLOW: sources {row.source_id}/{other.source_id} "
                                     "final leader clearance violation")
        return routes

    @lru_cache(maxsize=_MAX_COMPLETED_ROUTE_CACHE_ENTRIES)
    def completed_fixed_path(
        anchors: tuple[Point, ...], target: Point, obstacle_bounds: tuple[Bounds, ...],
        circles: tuple[CircularAnnotationObstacle, ...], exit_point: Point | None, source_id: str,
        source_outline: CircularAnnotationSource | None = None,
        parallel_obstacles: tuple[Bounds, ...] = (),
    ) -> Route | None:
        # Scope is one joint invocation. lru_cache retains completed returns,
        # including NO_PATH, but never an inconclusive budget exception.
        return route_orthogonal_annotation(anchors, target, bounds=bounds,
            obstacles=obstacle_bounds, clearance_mm=clearance_mm, circular_obstacles=circles,
            search_budget=search_budget, source_id=source_id, goal_directed_ties=True,
            estimate_bends=repair_future_conflicts,
            source_outline=source_outline,
            parallel_obstacles=parallel_obstacles, parallel_clearance_mm=leader_trunk_tolerance_mm,
            **({"landing_exit": exit_point} if exit_point is not None else {}))

    @lru_cache(maxsize=_MAX_COMPLETED_ROUTE_CACHE_ENTRIES)
    def fixed_ink_index(obstacles: tuple[Bounds, ...], circles: tuple[CircularAnnotationObstacle, ...]) -> _FixedInkIndex:
        return _FixedInkIndex(obstacles, clearance_mm, circles)

    def preferred_options(row: AnnotationRouteRequest, obstacles: Sequence[Bounds],
                          parallel_obstacles: Sequence[Bounds] = ()) -> tuple[Route, ...]:
        if search_budget is not None:
            search_budget.check("preferred_validation", row.source_id)
        target = row.landing_start or row.landing
        own_strip = (_protected_leg_strip(target, row.landing, clearance_mm),) if target != row.landing else ()
        ink = fixed_ink_index(tuple(tuple(box) for box in obstacles), tuple(row.circular_obstacles))
        parallel_obstacles = (*row.parallel_obstacles, *parallel_obstacles)
        return tuple(points for points in row.preferred_routes
                     if len(points) >= 2 and points[0] in row.anchors and points[-1] == row.landing
                     and (row.landing_start is None or points[-2] == row.landing_start)
                     and all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in points)
                     and all(a != b for a, b in zip(points, points[1:]))
                     and all(a[0] == b[0] or a[1] == b[1] for a, b in zip(points, points[1:]))
                     and _route_is_simple(points)
                     and _source_route_clear(points, row.source_outline)
                     and _route_is_clear(points[:-1], own_strip, 0.)
                     and _parallel_ink_clear(points, parallel_obstacles, leader_trunk_tolerance_mm)
                     and ink.clear(points))

    def plan_fixed_landing(row: AnnotationRouteRequest, obstacles: Sequence[Bounds], *,
                           checked_preferred: tuple[Route, ...] | None = None,
                           parallel_obstacles: tuple[Bounds, ...] = ()) -> Route | None:
        target = row.landing_start or row.landing
        own_strip = (_protected_leg_strip(target, row.landing, clearance_mm),) if target != row.landing else ()
        if target != row.landing and not _route_is_clear((target, row.landing), obstacles, clearance_mm, row.circular_obstacles):
            return None
        preferred = (preferred_options(row, obstacles, parallel_obstacles) if checked_preferred is None else checked_preferred)
        parallel_obstacles = (*row.parallel_obstacles, *parallel_obstacles)
        if not _parallel_ink_clear((target, row.landing), parallel_obstacles, leader_trunk_tolerance_mm):
            return None
        if preferred:
            return min(preferred, key=lambda points: (sum(math.dist(a, b) for a, b in zip(points, points[1:])), points))
        if repair_future_conflicts and max_plan_attempts > 1:
            if search_budget is not None:
                search_budget.check("completed_path_lookup", row.source_id)
            route = completed_fixed_path(row.anchors, target, tuple(sorted(set(obstacles))),
                tuple(sorted(row.circular_obstacles, key=lambda circle: (
                    circle.center, circle.radius, circle.clearance(1.)))),
                row.landing if target != row.landing else None, row.source_id, row.source_outline, parallel_obstacles)
        else:
            route_options: _PathOptions = {}
            if parallel_obstacles:
                route_options["parallel_obstacles"] = parallel_obstacles
                route_options["parallel_clearance_mm"] = leader_trunk_tolerance_mm
            if row.source_outline is not None:
                route_options["source_outline"] = row.source_outline
            if search_budget is not None:
                route_options["search_budget"] = search_budget
                route_options["source_id"] = row.source_id
            if repair_future_conflicts:
                route_options["goal_directed_ties"] = True
                route_options["estimate_bends"] = True
            if target != row.landing:
                route_options["landing_exit"] = row.landing
            route = route_orthogonal_annotation(row.anchors, target, bounds=bounds,
                                            obstacles=obstacles, clearance_mm=clearance_mm,
                                            circular_obstacles=row.circular_obstacles,
                                            **route_options)
        result = (*route, row.landing) if route is not None and target != row.landing else route
        return result if result is None or (_route_is_simple(result)
                                           and _source_route_clear(result, row.source_outline)
                                           and _route_is_clear(result[:-1], own_strip, 0.)) else None

    def plan_options(row: AnnotationRouteRequest, obstacles: Sequence[Bounds], *,
                     parallel_obstacles: tuple[Bounds, ...] = ()) -> tuple[Route, ...]:
        variants = (row, *(replace(row, landing=landing, landing_start=start,
                                  alternative_landings=()) for start, landing in row.alternative_landings))
        if repair_future_conflicts and len(row.anchors) > 1:
            # Multi-source A* returns only its cheapest room edge. Keep each
            # declared edge in the joint domain so one early room route cannot
            # fence another; devices still have their single fixed anchor.
            variants = tuple(replace(variant, anchors=(anchor,))
                             for variant in variants for anchor in row.anchors)
        routes: list[Route] = []
        uncertainty = None
        for variant in variants:
            checked_preferred = None
            if repair_future_conflicts:
                # Every declared clear hint belongs to the joint domain. A
                # locally shortest one can fence another required source.
                preferred = preferred_options(variant, obstacles, parallel_obstacles)
                checked_preferred = preferred
                if preferred:
                    routes.extend(path for path in preferred if path not in routes)
                    continue
            try:
                route = plan_fixed_landing(variant, obstacles, checked_preferred=checked_preferred,
                                           parallel_obstacles=parallel_obstacles)
            except AnnotationRoutingBudgetExceeded as error:
                path_search_exhaustions.append(row.source_id)
                uncertainty = error
                continue
            if route is not None and route not in routes:
                routes.append(route)
        if not routes and uncertainty is not None:
            raise uncertainty
        return tuple(sorted(routes, key=lambda path: (
            sum(math.dist(a, b) for a, b in zip(path, path[1:])), path)))

    def plan_one(row: AnnotationRouteRequest, obstacles: Sequence[Bounds]) -> Route | None:
        routes = plan_options(row, obstacles)
        return routes[0] if routes else None

    static_options: dict[int, tuple[Route, ...]] = {}

    def plan_approved_one(index: int, dynamic: Sequence[Bounds], reserved_path: Route | None) -> Route | None:
        nonlocal attempted, candidate_replans
        row = requests[index]
        options = static_options.get(index)
        if options is None:
            options = plan_options(row, row.obstacles)
            static_options[index] = options
        if (reserved_path is not None and _source_route_clear(reserved_path, row.source_outline)
                and _route_is_clear(reserved_path, row.obstacles, clearance_mm, row.circular_obstacles)):
            options = (*options, reserved_path)
        fences: set[Bounds] = set()
        repairs = 0
        while options:
            if search_budget is not None:
                search_budget.check("approved_greedy_validation", row.source_id)
            clear = tuple(path for path in options if not any(
                _shared_leader_trunk(segment, box, leader_trunk_tolerance_mm)
                for segment in _route_bounds(path) for box in dynamic))
            if clear:
                return min(clear, key=lambda path: (sum(math.dist(a, b) for a, b in zip(path, path[1:])), path))
            new_fences = {box for box in dynamic if any(
                _shared_leader_trunk(segment, box, leader_trunk_tolerance_mm)
                for path in options for segment in _route_bounds(path))} - fences
            if not new_fences:
                break
            fences.update(new_fences)
            # The current order already budgets one route per source. Further
            # repairs spend its existing shared plan limit, never a new budget.
            if repairs:
                if attempted >= max_plan_attempts:
                    break
                attempted += 1
            repairs += 1
            candidate_replans += 1
            options = plan_options(row, row.obstacles, parallel_obstacles=tuple(sorted(dynamic)))
        return None

    if (repair_future_conflicts and allow_leader_crossings and max_plan_attempts > 1
            and any(len(row.anchors) > 1 for row in requests)
            and any(len(row.anchors) == 1 for row in requests)):
        # Reserve one existing plan for a constrained-first pass. Power devices
        # often have just one exit while rooms have many measured edge ports.
        # Avoid enumerating a full grid per unused port or rebuilding global
        # conflict masks for every individual pair of parallel leaders.
        attempted += 1
        quick: dict[str, Route] = {}
        occupied: list[Bounds] = []
        for index in sorted(initial, key=lambda i: (
                len(requests[i].anchors), len(requests[i].preferred_routes), i)):
            row = requests[index]
            try:
                ranked = sorted(preferred_options(row, row.obstacles), key=lambda path: (
                    sum(math.dist(a, b) for a, b in zip(path, path[1:])), path))
                candidate = next((path for path in ranked if _parallel_ink_clear(
                    path, occupied, leader_trunk_tolerance_mm)), None)
                if candidate is None:
                    candidate = plan_fixed_landing(row, row.obstacles, checked_preferred=(),
                                                   parallel_obstacles=tuple(occupied))
            except AnnotationRoutingBudgetExceeded:
                break
            if candidate is None:
                break
            quick[row.source_id] = candidate
            occupied.extend(_route_bounds(candidate))
        else:
            return complete_result(quick)

    if repair_future_conflicts and requests:
        # Choose compatible routes jointly before committing a greedy fence.
        # Every option is a real bounded route against its owner's fixed ink;
        # alternatives avoid the most coupled independent paths, not UUIDs.
        proven_routes: dict[int, Route] = {}
        for index, row in enumerate(requests):
            options = plan_options(row, row.obstacles)
            if not options:
                # A completed fixed-layout rejection may move its label under
                # the caller's existing budget; validation/uncertainty already
                # raised above and must never be converted into reflow.
                raise AnnotationJointPlanningExceeded(
                    f"CAD_TEXT_LAYOUT_OVERFLOW: source {row.source_id} has no clear static leader path",
                    source_id=row.source_id, attempts_used=0, conflicts=(),
                )
            static_options[index] = options
            proven_routes[index] = options[0]
        static_routes.update(proven_routes)
        cached_selection = None
        # A complete compatible domain needs no blocker detours. Spend the
        # existing shared CSP budget on proven options before more A* work.
        if (allow_leader_crossings or any(len(preferred_options(row, row.obstacles)) > 1 for row in requests)
                or max_plan_attempts > 1 and any(len(options) > 1 for options in static_options.values())):
            hint_selection = _select_nonintersecting_routes(tuple(static_options.values()), leader_gap,
                selection_budget if allow_leader_crossings else max(1, selection_budget // 2),
                **selection_options)
            selection_budget -= hint_selection.search_steps
            selection_search_exhausted |= hint_selection.search_exhausted
            if hint_selection.routes is not None:
                return complete_result({row.source_id: hint_selection.routes[index] for index, row in enumerate(requests)})
            cached_selection = hint_selection
        neighbours = {key: [other for other, path in proven_routes.items()
                           if other != key and not _route_is_clear(proven_routes[key], _route_bounds(path), leader_gap)]
                      for key in proven_routes}
        candidates = []
        for index, row in enumerate(requests):
            paths = list(static_options[index])
            blockers = sorted(neighbours[index], key=lambda key: (
                -len(neighbours[key]), requests[key].anchors, requests[key].landing))
            # A failed proven domain already identifies a simultaneous cut.
            # Repair that cut before spending A* work on every eager pair.
            for blocker in (() if cached_selection is not None else blockers[:3]):
                try:
                    alternatives = plan_options(row, (*row.obstacles, *leader_bounds(proven_routes[blocker])))
                except AnnotationRoutingBudgetExceeded:
                    continue
                # These measured-edge/room-port routes are already computed.
                # Do not discard a clear option just because another is shorter.
                paths.extend(path for path in alternatives if path not in paths)
            candidates.append(tuple(paths))
        tried_cuts: set[tuple[int, tuple[tuple[int, Route], ...]]] = set()
        while selection_budget > 0:
            if cached_selection is not None:
                selection, cached_selection = cached_selection, None
            else:
                selection = _select_nonintersecting_routes(candidates, leader_gap, selection_budget,
                    **selection_options)
                selection_budget -= selection.search_steps
                selection_search_exhausted |= selection.search_exhausted
            if selection.routes is not None:
                return complete_result({row.source_id: selection.routes[index] for index, row in enumerate(requests)})
            expanded = False
            # A pair-compatible domain can still fail jointly. Replan against
            # the simultaneous selected blockers, using the existing attempt
            # budget and one shared CSP step budget rather than growing retries.
            for victim, cut_blockers in selection.blocked_selections:
                cut = (victim, cut_blockers)
                if cut in tried_cuts:
                    continue
                if attempted >= max_plan_attempts:
                    break
                tried_cuts.add(cut)
                attempted += 1
                candidate_replans += 1
                row = requests[victim]
                last_source = row.source_id
                failures.append((last_source, tuple(requests[key].source_id for key, _ in cut_blockers)))
                fences = tuple(box for _, path in cut_blockers for box in leader_bounds(path))
                if allow_leader_crossings:
                    # Only shared ink requires a detour under the approved
                    # annotation policy; crossing segments must not seal it.
                    fences = tuple(box for box in fences if any(
                        _shared_leader_trunk(box, segment, leader_trunk_tolerance_mm)
                        for path in candidates[victim] for segment in _route_bounds(path)))
                try:
                    alternatives = (plan_options(row, row.obstacles, parallel_obstacles=fences)
                                    if allow_leader_crossings else plan_options(row, (*row.obstacles, *fences)))
                except AnnotationRoutingBudgetExceeded:
                    alternatives = ()
                new_paths = tuple(path for path in alternatives if path not in candidates[victim])
                if new_paths:
                    candidates[victim] = (*candidates[victim], *new_paths)
                    candidate_extra_routes += len(new_paths)
                    expanded = True
                if expanded or attempted >= max_plan_attempts:
                    break
            if not expanded:
                break

    while pending and attempted < max_plan_attempts:
        order, reservations = pending.popleft()
        reserved = dict(reservations)
        attempted += 1
        planned: dict[int, tuple[Point, ...]] = {}
        for index in order:
            row = requests[index]
            prior = tuple(box for points in planned.values() for box in leader_bounds(points))
            future = tuple(box for key, points in reservations if key != index and key not in planned
                           for box in leader_bounds(points))
            obstacles = (*row.obstacles, *prior, *future)
            try:
                route = (plan_approved_one(index, (*prior, *future), reserved.get(index)) if allow_leader_crossings else
                         reserved[index] if index in reserved else plan_one(row, obstacles))
                if (not allow_leader_crossings and route is not None
                        and not _route_is_clear(route, obstacles, clearance_mm, row.circular_obstacles)):
                    # A reservation guides earlier routes; it is not immutable
                    # ink. Re-route against actual prior/future paths rather than
                    # retaining a stale constraint that can deadlock retries.
                    route = plan_one(row, obstacles) if index in reserved else None
            except AnnotationRoutingBudgetExceeded:
                if not prior and not future:
                    raise
                # A prior leader can fence off a valid target and exhaust the
                # grid search. Prove a static route before retrying its blockers;
                # an inconclusive static search still propagates as failure.
                route = None
            if route is not None:
                planned[index] = route
                continue
            last_source = row.source_id
            if index not in static_routes:
                static_routes[index] = plan_one(row, row.obstacles)
            independent = static_routes[index]
            if independent is None:
                raise AnnotationJointPlanningExceeded(
                    f"CAD_TEXT_LAYOUT_OVERFLOW: source {last_source} has no clear static leader path",
                    source_id=last_source, attempts_used=attempted, conflicts=tuple(failures),
                )
            blockers = [key for key, points in planned.items()
                        if (any(_shared_leader_trunk(a, b, leader_trunk_tolerance_mm)
                                for a in _route_bounds(independent) for b in _route_bounds(points))
                            if allow_leader_crossings else
                            not _route_is_clear(independent, _route_bounds(points), leader_gap))]
            failures.append((last_source, tuple(requests[key].source_id for key in blockers)))
            # Geometry-derived blockers, not shuffled UUIDs or random retries.
            reordered_plans: list[tuple[tuple[int, ...], Reservations]] = []
            for blocker in blockers:
                remaining = [key for key in order if key != index]
                remaining.insert(remaining.index(blocker), index)
                alternative = tuple(remaining)
                next_plan = (alternative, reservations)
                if next_plan not in seen:
                    seen.add(next_plan)
                    reordered_plans.append(next_plan)
            # FIFO retries prevent a growing reorder branch from starving
            # already-proven reserved geometry within the fixed attempt budget.
            # Conflicting future hints cannot be treated as fixed ink forever:
            # reserve this proven path and let displaced requests route afresh.
            if repair_future_conflicts:
                replacement = _replace_conflicting_reservations(index, independent, reservations, leader_gap)
                if any(key != index and key not in dict(replacement) for key, _ in reservations):
                    next_plan = (order, replacement)
                    if next_plan not in seen:
                        seen.add(next_plan)
                        pending.append(next_plan)
                pending.extend(reordered_plans)
            if index not in reserved:
                protected: Route | None = independent
                if not _route_is_clear(independent, future, clearance_mm):
                    try:
                        protected = plan_one(row, (*row.obstacles, *future))
                    except AnnotationRoutingBudgetExceeded:
                        protected = None
                if protected is not None:
                    next_plan = (order, tuple(sorted((*reservations, (index, protected)))))
                    if next_plan not in seen:
                        seen.add(next_plan)
                        pending.append(next_plan)
            if not repair_future_conflicts:
                pending.extendleft(reversed(reordered_plans))
            break
        else:
            return complete_result({row.source_id: planned[index] for index, row in enumerate(requests)})
    # Report dependency evidence, not a claim that bounded search proves the
    # sheet impossible. Source IDs identify the actual fenced target/blockers.
    conflicts = "; ".join(f"{source} blocked_by=[{','.join(blockers)}]"
                          for source, blockers in failures[-4:])
    exhausted_sources = sorted(set(path_search_exhaustions))
    raise AnnotationJointPlanningExceeded(
        f"CAD_TEXT_LAYOUT_OVERFLOW: source {last_source} joint leader planning exhausted {attempted} attempts; "
        f"pending_plans={len(pending)}; candidate_replans={candidate_replans}; "
        f"candidate_extra_routes={candidate_extra_routes}; "
        f"candidate_search_exhausted={selection_search_exhausted}; "
        f"joint_plan_limit={max_plan_attempts}; "
        f"joint_selection_steps={selection_step_limit-selection_budget}; joint_selection_limit={selection_step_limit}; "
        f"path_search_exhausted={bool(path_search_exhaustions)}; path_search_exhaustions={len(path_search_exhaustions)}; "
        f"path_search_limit={'pooled' if search_budget is not None else _MAX_ROUTE_EXPLORATIONS}; "
        f"standalone_path_limit={_MAX_ROUTE_EXPLORATIONS}; "
        f"sheet_expansions={search_budget.expansions if search_budget is not None else 0}; "
        f"sheet_expansion_limit={search_budget.max_expansions if search_budget is not None else 0}; "
        f"path_exhausted_source_count={len(exhausted_sources)}; "
        f"path_exhausted_sources=[{','.join(exhausted_sources[:4])}]; recent_conflicts={conflicts}",
        source_id=last_source, attempts_used=attempted, conflicts=tuple(failures),
    )


def route_orthogonal_annotation(
    anchors: Sequence[Point],
    landing: Point,
    *,
    bounds: Bounds,
    obstacles: Sequence[Bounds],
    clearance_mm: float = 1.0,
    circular_obstacles: Sequence[CircularAnnotationObstacle] = (),
    source_outline: CircularAnnotationSource | None = None,
    landing_exit: Point | None = None,
    departure_entry: Point | None = None,
    parallel_obstacles: Sequence[Bounds] = (),
    parallel_clearance_mm: float = .01,
    goal_directed_ties: bool = False,
    estimate_bends: bool = False,
    search_budget: AnnotationSearchBudget | None = None, source_id: str = "",
) -> tuple[Point, ...] | None:
    """Find a short rectilinear route from an actual source edge to its label.

    A lazy visibility grid uses only source/target and expanded obstacle-edge
    coordinates. A* prefers short paths with few bends. The fixed exploration
    ceiling fails closed instead of allowing a pathological sheet to hang.
    """

    left, bottom, right, top = bounds
    if search_budget is not None:
        search_budget.check("path_start", source_id)
    _validate_route_geometry(anchors, landing, bounds, obstacles, clearance_mm, circular_obstacles)
    _validate_route_geometry((), landing, bounds, parallel_obstacles, parallel_clearance_mm)
    if (isinstance(parallel_clearance_mm, bool) or parallel_clearance_mm <= 0.
            or any((x0 != x1 and y0 != y1) or (x0 == x1 and y0 == y1)
                   for x0, y0, x1, y1 in parallel_obstacles)):
        raise ValueError("Invalid parallel annotation ink obstacle")
    _validate_source_anchors((departure_entry,) if departure_entry is not None else anchors, source_outline)
    if not isinstance(goal_directed_ties, bool) or not isinstance(estimate_bends, bool):
        raise ValueError("Invalid paper annotation search policy")
    if departure_entry is not None:
        _validate_route_geometry((), departure_entry, bounds, (), clearance_mm)
        if (len(anchors) != 1 or math.dist(anchors[0], departure_entry) <= .01
                or (anchors[0][0] != departure_entry[0] and anchors[0][1] != departure_entry[1])
                or not (left <= departure_entry[0] <= right and bottom <= departure_entry[1] <= top)):
            raise ValueError("Invalid paper annotation departure entry")
        if not _route_is_clear((departure_entry, anchors[0]), obstacles, clearance_mm, circular_obstacles):
            return None
        if not _parallel_ink_clear((departure_entry, anchors[0]), parallel_obstacles, parallel_clearance_mm):
            return None
    if landing_exit is not None:
        _validate_route_geometry((), landing_exit, bounds, (), clearance_mm)
        if (math.dist(landing, landing_exit) <= .01
                or (landing[0] != landing_exit[0] and landing[1] != landing_exit[1])
                or not (left <= landing_exit[0] <= right and bottom <= landing_exit[1] <= top)):
            raise ValueError("Invalid paper annotation landing exit")
        if not _route_is_clear((landing, landing_exit), obstacles, clearance_mm, circular_obstacles):
            return None
        if not _parallel_ink_clear((landing, landing_exit), parallel_obstacles, parallel_clearance_mm):
            return None
    protected_legs: tuple[tuple[Point, Point], ...] = ((landing, landing_exit),) if landing_exit is not None else ()
    if departure_entry is not None:
        protected_legs = (*protected_legs, (anchors[0], departure_entry))
    protected_strips = tuple(_protected_leg_strip(endpoint, other, clearance_mm)
                             for endpoint, other in protected_legs)
    protected_extents = tuple((endpoint, min(endpoint[0], other[0]), min(endpoint[1], other[1]),
                               max(endpoint[0], other[0]), max(endpoint[1], other[1]))
                              for endpoint, other in protected_legs)
    expanded = sorted(set((x0 - clearance_mm, y0 - clearance_mm,
                           x1 + clearance_mm, y1 + clearance_mm)
                          for x0, y0, x1, y1 in obstacles))
    circle_limits = tuple((circle.center, circle.radius + circle.clearance(clearance_mm) + 1e-9)
                          for circle in circular_obstacles)

    def in_bounds(point: Point) -> bool:
        return left <= point[0] <= right and bottom <= point[1] <= top

    @lru_cache(maxsize=2048)
    def horizontal_obstacles(y: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return _axis_interval_index(tuple((x0, x1) for x0, y0, x1, y1 in expanded if y0 <= y <= y1))

    @lru_cache(maxsize=2048)
    def vertical_obstacles(x: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
        return _axis_interval_index(tuple((y0, y1) for x0, y0, x1, y1 in expanded if x0 <= x <= x1))

    @lru_cache(maxsize=2048)
    def circles_on_axis(axis: int, coordinate: float) -> tuple[tuple[Point, float], ...]:
        return tuple((center, limit) for center, limit in circle_limits if abs(center[axis] - coordinate) <= limit)

    @lru_cache(maxsize=2048)
    def parallel_on_axis(axis: int, coordinate: float) -> tuple[Bounds, ...]:
        # Filter only by the exact perpendicular distance used by the final
        # parallel-ink test. Never collapse the endpoints of short segments.
        return tuple(box for box in parallel_obstacles
                     if box[axis] == box[axis + 2]
                     and abs(coordinate - box[axis]) < parallel_clearance_mm - 1e-9)

    def clear_edge(a: Point, b: Point) -> bool:
        if parallel_obstacles and a != b:
            axis = 1 if a[1] == b[1] else 0
            if not _parallel_ink_clear((a, b), parallel_on_axis(axis, a[axis]), parallel_clearance_mm):
                return False
        # Point checks and lattice misses supply ordered orthogonal endpoints.
        x0, y0 = a
        x1, y1 = b
        for bx0, by0, bx1, by1 in protected_strips:
            if x1 >= bx0 and x0 <= bx1 and y1 >= by0 and y0 <= by1:
                return False
        # Committed source and label legs are real ink. Search may touch only
        # the active endpoint, not undo the departure or traverse either leg.
        for endpoint, bx0, by0, bx1, by1 in protected_extents:
            ix0, ix1 = max(x0, bx0), min(x1, bx1)
            iy0, iy1 = max(y0, by0), min(y1, by1)
            if ix0 <= ix1 and iy0 <= iy1 and not (ix0 == ix1 == endpoint[0] and iy0 == iy1 == endpoint[1]):
                return False
        # Closed-axis filtering is exactly the full rectangle predicate;
        # tangencies remain blocked.
        if y0 == y1:
            if not _axis_interval_clear(horizontal_obstacles(y0), x0, x1):
                return False
            for center, limit in circles_on_axis(1, y0):
                if math.dist(center, (min(max(center[0], x0), x1), y0)) <= limit:
                    return False
            return True
        if not _axis_interval_clear(vertical_obstacles(x0), y0, y1):
            return False
        for center, limit in circles_on_axis(0, x0):
            if math.dist(center, (x0, min(max(center[1], y0), y1))) <= limit:
                return False
        return True

    def clear(a: Point, b: Point) -> bool:
        # Initial point checks precede lattice construction.
        return clear_edge(a, b) if a <= b else clear_edge(b, a)

    starts = sorted(set(point for point in anchors if in_bounds(point) and clear(point, point)))
    if not starts or not in_bounds(landing) or not clear(landing, landing):
        return None
    if len(starts) == 1:
        start = starts[0]
        origin = departure_entry if departure_entry is not None else start
        center_origin = source_outline is not None and math.dist(origin, source_outline.center) <= 1e-9
        # One clear axial segment is the unique compact zero-bend shortest path.
        if (start != landing and (start[0] == landing[0] or start[1] == landing[1])
                and clear(start, landing)
                and (source_outline is None or center_origin or (
                    _source_segment_clear(origin, start, source_outline)
                    and _source_segment_clear(start, landing, source_outline)
                    and (landing_exit is None or _source_segment_clear(landing, landing_exit, source_outline))))):
            if search_budget is not None:
                search_budget.check("direct_path", source_id)
            return (start, landing)
    grid_bounds = (*expanded, *protected_strips, *((circle.center[0] - circle.radius - circle.clearance(clearance_mm),
                                circle.center[1] - circle.radius - circle.clearance(clearance_mm),
                                circle.center[0] + circle.radius + circle.clearance(clearance_mm),
                                circle.center[1] + circle.radius + circle.clearance(clearance_mm)) for circle in circular_obstacles))
    if source_outline is not None:
        cx, cy = source_outline.center
        radius = source_outline.radius
        grid_bounds = (*grid_bounds, (cx-radius, cy-radius, cx+radius, cy+radius))
    if parallel_obstacles:
        # These coordinates offer detours; they are NOT solid rectangles.
        grid_bounds = (*grid_bounds, *((x0-parallel_clearance_mm, y0-parallel_clearance_mm,
                                       x1+parallel_clearance_mm, y1+parallel_clearance_mm)
                                      for x0, y0, x1, y1 in parallel_obstacles))
    tail_grid = tuple(point for point in (landing_exit, departure_entry) if point is not None)
    xs = sorted({left, right, landing[0], *(point[0] for point in starts),
                 *(point[0] + delta for point in tail_grid for delta in (-.05, 0., .05)
                   if left <= point[0] + delta <= right),
                 *(edge + delta for box in grid_bounds for edge in (box[0], box[2])
                   for delta in (-.05, .05) if left <= edge + delta <= right)})
    ys = sorted({bottom, top, landing[1], *(point[1] for point in starts),
                 *(point[1] + delta for point in tail_grid for delta in (-.05, 0., .05)
                   if bottom <= point[1] + delta <= top),
                 *(edge + delta for box in grid_bounds for edge in (box[1], box[3])
                   for delta in (-.05, .05) if bottom <= edge + delta <= top)})
    x_indices, y_indices = {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
    x_count, y_count = len(xs), len(ys)
    x_to_target = [abs(x - landing[0]) for x in xs]
    y_to_target = [abs(y - landing[1]) for y in ys]

    @lru_cache(maxsize=100_000)
    def clear_grid_edge(edge_id: int) -> bool:
        # Each undirected adjacent edge has one integer identity. Decode the
        # original coordinates only on misses, not on every axis/direction hit.
        vertex, vertical = divmod(edge_id, 2)
        row, column = divmod(vertex, x_count)
        start = (xs[column], ys[row])
        end = (xs[column], ys[row+1]) if vertical else (xs[column+1], ys[row])
        return clear_edge(start, end)

    target = (x_indices[landing[0]], y_indices[landing[1]])
    parents: dict[State, State | None] = {}
    costs: dict[State, float] = {}
    pending: list[tuple[float, float, State]] = []

    for point in starts:
        origin = departure_entry if departure_entry is not None else point
        center_origin = source_outline is not None and math.dist(origin, source_outline.center) <= 1e-9
        if (source_outline is not None and not center_origin
                and (not _source_segment_clear(origin, point, source_outline)
                     or landing_exit is not None and not _source_segment_clear(landing, landing_exit, source_outline))):
            continue
        state = (x_indices[point[0]], y_indices[point[1]], 0, center_origin)
        costs[state], parents[state] = 0., None
        estimate = x_to_target[state[0]] + y_to_target[state[1]]
        heapq.heappush(pending, (round(estimate, 9) if goal_directed_ties else estimate, 0., state))
    explored = 0
    bend_cost = .25
    while pending:
        # Joint power routing advances on equal estimates; legacy RCP/sanitary
        # owners retain their proven path ordering.
        _, negative_cost, state = heapq.heappop(pending)
        cost = -negative_cost if goal_directed_ties else negative_cost
        if cost != costs[state]:
            continue
        if search_budget is not None:
            search_budget.consume("path_expansion", source_id)
        explored += 1
        if search_budget is None and explored > _MAX_ROUTE_EXPLORATIONS:
            raise AnnotationRoutingBudgetExceeded(
                f"CAD_TEXT_LAYOUT_OVERFLOW: annotation routing exploration limit={_MAX_ROUTE_EXPLORATIONS}; explored={explored}"
            )
        ix, iy, axis, center_origin = state
        if (ix, iy) == target:
            points = []
            cursor: State | None = state
            while cursor is not None:
                points.append((xs[cursor[0]], ys[cursor[1]]))
                cursor = parents[cursor]
            points.reverse()
            compact: list[Point] = []
            for point in points:
                while len(compact) >= 2 and (
                    compact[-2][0] == compact[-1][0] == point[0]
                    or compact[-2][1] == compact[-1][1] == point[1]
                ):
                    compact.pop()
                compact.append(point)
            return tuple(compact)
        current = (xs[ix], ys[iy])
        vertex = iy*x_count + ix
        for nx, ny, next_axis, edge_id in ((ix - 1, iy, 1, 2*(vertex-1)),
                                          (ix + 1, iy, 1, 2*vertex),
                                          (ix, iy - 1, 2, 2*(vertex-x_count)+1),
                                          (ix, iy + 1, 2, 2*vertex+1)):
            if not (0 <= nx < x_count and 0 <= ny < y_count):
                continue
            length = abs(xs[nx] - xs[ix]) if next_axis == 1 else abs(ys[ny] - ys[iy])
            candidate = cost + length + (bend_cost if axis and axis != next_axis else 0.)
            neighbor = (nx, ny, next_axis, center_origin)
            # Most neighbors already have a cheaper way in. Compare the cost
            # before the ink: a rejected step has no other effect.
            known = costs.get(neighbor)
            if known is not None and candidate >= known:
                continue
            if not clear_grid_edge(edge_id):
                continue
            if (source_outline is not None and not center_origin
                    and not _source_segment_clear(current, (xs[nx], ys[ny]), source_outline)):
                continue
            costs[neighbor], parents[neighbor] = candidate, state
            # Float accumulation must not split mathematically equal
            # estimates after rotation; only heap priority is normalized.
            estimate = candidate + (x_to_target[nx] + y_to_target[ny])
            # A straight continuation cannot reach a different row (or column).
            # Charge only the one inevitable turn, even if obstacles force more.
            if estimate_bends and ((next_axis == 1 and ny != target[1])
                                   or (next_axis == 2 and nx != target[0])):
                estimate += bend_cost
            heapq.heappush(pending, (round(estimate, 9) if goal_directed_ties else estimate,
                                     -candidate if goal_directed_ties else candidate, neighbor))
    return None
