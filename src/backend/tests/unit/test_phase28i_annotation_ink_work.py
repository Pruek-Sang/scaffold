"""Actual captured ink: deterministic work guard, no fake clock/core replacement."""

import hashlib
import io
import json
import math
from pathlib import Path
import sys
import zipfile

import pytest

from app.services.generators import orthogonal_annotation_route as routing


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_joint_ink_20261021.zip"
FIXTURE_SHA = "a5da8cb83d6cf22f9e709d0ba42b076d2d155c3a0f0c3a68608dc6c7fd85fc0e"


def test_interval_union_cache_snapshots_mutable_input_and_retains_exact_endpoints():
    cache = routing._cached_axis_interval_index
    cache.cache_clear()
    captured = actual_requests()
    rows = captured["requests"][0]["obstacles"]
    intervals = [[left-1., right+1.] for left, _, right, _ in rows]
    original = tuple(tuple(interval) for interval in intervals)
    first = routing._axis_interval_index(intervals)
    cold = cache.cache_info()
    assert cold.misses == 1 and cold.currsize == 1 and cold.maxsize == 2048
    assert routing._axis_interval_index(original) == first
    assert cache.cache_info().hits == cold.hits+1
    outermost = max(range(len(intervals)), key=lambda index: intervals[index][1])
    edge = intervals[outermost][1]
    intervals[outermost][1] = math.nextafter(edge, math.inf)
    changed = routing._axis_interval_index(intervals)
    assert cache.cache_info().misses == cold.misses+1
    assert not routing._axis_interval_clear(changed, intervals[outermost][1], intervals[outermost][1])
    assert routing._axis_interval_clear(first, intervals[outermost][1], intervals[outermost][1])
    for ink, source in ((first, original), (changed, intervals)):
        edges = {value for interval in source for value in interval}
        probes = {value for edge_value in edges
                  for value in (edge_value, math.nextafter(edge_value, -math.inf), math.nextafter(edge_value, math.inf))}
        for point in probes:
            assert routing._axis_interval_clear(ink, point, point) == all(
                point < left or point > right for left, right in source)
    assert tuple(tuple(interval) for interval in intervals) != original
    assert routing._axis_interval_index(original) == first


def test_interval_union_cache_is_bounded_and_cannot_reuse_a_translated_source_union():
    cache = routing._cached_axis_interval_index
    cache.cache_clear()
    captured = actual_requests()
    source = captured["requests"][0]["obstacles"][0]
    left, right = source[0]-1., source[2]+1.
    baseline = routing._axis_interval_index(((left, right),))
    for index in range(2050):
        shift = (index+1)*.125
        current = routing._axis_interval_index(((left+shift, right+shift),))
        assert current == ((left+shift,), (right+shift,))
    assert cache.cache_info().maxsize == cache.cache_info().currsize == 2048
    misses = cache.cache_info().misses
    assert routing._axis_interval_index(((left, right),)) == baseline == ((left,), (right,))
    assert cache.cache_info().misses == misses+1


def actual_requests():
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == FIXTURE_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        captured = json.loads(archive.read("requests.json"))
    assert captured["scope"] == "ACTUAL_EXCEPTION_INK_NOT_FULL_SHEET_ACCEPTANCE"
    assert len(captured["requests"]) == 50
    assert sum(len(row["preferred_routes"]) for row in captured["requests"]) == 7815
    return captured


@pytest.mark.parametrize("selection,expected_count", [("first_device", 4), ("largest_room", 0)])
def test_actual_hints_do_not_distance_test_circles_outside_the_segment_axis(selection, expected_count):
    captured = actual_requests()
    rows = captured["requests"]
    row = rows[0] if selection == "first_device" else max(rows, key=lambda value: len(value["preferred_routes"]))
    anchor = tuple(row["anchors"][0])
    start, landing = tuple(row["landing_start"]), tuple(row["landing"])
    obstacles = tuple(map(tuple, row["obstacles"]))
    circles = tuple(routing.CircularAnnotationObstacle(**{**circle, "center": tuple(circle["center"])})
                    for circle in row["circular_obstacles"])
    calls = {"total": 0, "unnecessary": 0}
    code = routing._circle_segment_clear.__code__

    def observe(frame, event, arg):
        if event != "call" or frame.f_code is not code:
            return
        values = frame.f_locals
        a, b, circle, clearance = (values[name] for name in ("a", "b", "circle", "clearance"))
        calls["total"] += 1
        axis = 1 if a[1] == b[1] else 0 if a[0] == b[0] else None
        if axis is not None and abs(a[axis]-circle.center[axis]) > circle.radius+circle.clearance(clearance)+1e-9:
            calls["unnecessary"] += 1

    assert sys.getprofile() is None, "Do not replace an existing diagnostic observer"
    sys.setprofile(observe)
    try:
        hints = routing.horizontal_landing_route_hints(anchor, start, landing,
            bounds=tuple(captured["options"]["bounds"]), obstacles=obstacles, circular_obstacles=circles)
    finally:
        sys.setprofile(None)
    print(json.dumps({"selection": selection, "circle_distance_tests": calls["total"],
                      "unnecessary_circle_distance_tests": calls["unnecessary"]}))
    assert len(hints) == expected_count, "CHANGED_PRE_REPAIR_ACTUAL_HINT_INVENTORY"
    for path in hints:
        assert path[0] == anchor and path[-2:] == (start, landing)
        assert routing._route_is_simple(path)
        assert routing._route_is_clear(path, obstacles, 1., circles), "INDEPENDENT_NAIVE_INK_REJECTION"
    assert calls["unnecessary"] == 0, f"REDUNDANT_OFF_AXIS_CIRCLE_DISTANCE_TESTS: {selection}: {calls}"


@pytest.mark.parametrize("turns", range(4))
@pytest.mark.parametrize("shift", [(0., 0.), (37.125, -19.75)])
def test_exact_index_matches_naive_on_all_7815_actual_paths_after_rigid_transform(turns, shift):
    captured = actual_requests()

    def transform(point):
        x, y = point
        for _ in range(turns):
            x, y = -y, x
        return x+shift[0], y+shift[1]

    def box(bounds):
        corners = [transform((x,y)) for x in (bounds[0], bounds[2]) for y in (bounds[1], bounds[3])]
        return (min(x for x,y in corners), min(y for x,y in corners),
                max(x for x,y in corners), max(y for x,y in corners))

    total, clear = 0, 0
    for row in captured["requests"]:
        obstacles = tuple(box(bounds) for bounds in row["obstacles"])
        circles = tuple(routing.CircularAnnotationObstacle(**{**circle, "center": transform(circle["center"])})
                        for circle in row["circular_obstacles"])
        index = routing._FixedInkIndex(obstacles, 1., circles)
        for raw in row["preferred_routes"]:
            path = tuple(map(transform, raw))
            expected = routing._route_is_clear(path, obstacles, 1., circles)
            assert index.clear(path) == expected, (row["source_id"], path)
            total += 1
            clear += expected
    assert total == 7815
    if turns == 0 and shift == (0., 0.):
        assert clear == 4128


@pytest.mark.parametrize("path,expected", [
    (((-2.,5.),(-1.,5.)), False),
    (((-2.,5.),(math.nextafter(-1., -math.inf),5.)), True),
    (((20.,22.),(25.,22.)), True),
    (((20.,21.5),(23.,21.5)), False),
    ((), True),
    (((0.,5.),(0.,5.)), True),
    (((0.,5.),(.01,5.)), True),
    (((0.,5.),(.010000001,5.)), False),
    (((-2.,-2.),(12.,12.)), False),
    (((-2.,20.),(20.,40.)), False),
    (((-20.,30.),(-10.,40.)), True),
])
def test_index_preserves_closed_tangency_custom_clearance_and_short_leg_semantics(path, expected):
    obstacles = ((0.,0.,10.,10.),)
    circles = (routing.CircularAnnotationObstacle((20.,20.), 1., .5),)
    assert routing._route_is_clear(path, obstacles, 1., circles) == expected
    assert routing._FixedInkIndex(obstacles, 1., circles).clear(path) == expected


@pytest.mark.parametrize("x,expected", [(11., False), (11.000005, True), (11.00001, False)])
def test_exact_interval_union_never_coalesces_a_real_submillimetre_clear_gap(x, expected):
    obstacles = ((0.,0.,10.,10.), (12.00001,0.,20.,10.))
    path = ((x,2.), (x,8.))
    assert routing._route_is_clear(path, obstacles, 1.) == expected
    assert routing._FixedInkIndex(obstacles, 1.).clear(path) == expected
