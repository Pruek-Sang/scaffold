"""Perpendicular annotation departures must not turn leaders into solid walls."""
import pytest
from shapely.geometry import LineString, box

from app.services.generators.orthogonal_annotation_route import (
    AnnotationJointPlanningExceeded, AnnotationRouteRequest, AnnotationSearchBudget,
    CircularAnnotationObstacle, route_orthogonal_annotation, route_orthogonal_annotations,
)


def _rotate(point, turns):
    x, y = point
    for _ in range(turns):
        x, y = -y, x
    return x, y


def _scene(turns):
    paths = (((10., 10.), (50., 10.)), ((30., 10.), (40., 10.), (40., 30.)))
    corners = [_rotate(point, turns) for point in ((0., 10.), (60., 30.))]
    bounds = (min(p[0] for p in corners), min(p[1] for p in corners),
              max(p[0] for p in corners), max(p[1] for p in corners))
    requests = tuple(AnnotationRouteRequest(str(i), (path[0],), path[-1], (),
                     landing_start=path[0] if i == 0 else None,
                     preferred_routes=(path,)) for i, original in enumerate(paths)
                     for path in (tuple(_rotate(p, turns) for p in original),))
    return requests, bounds


@pytest.mark.parametrize("turns", range(4))
def test_anchor_on_other_leader_can_depart_perpendicularly_without_shared_ink(turns):
    requests, bounds = _scene(turns)
    budget = AnnotationSearchBudget()
    routes = route_orthogonal_annotations(requests, bounds=bounds,
        repair_future_conflicts=True, allow_leader_crossings=True,
        leader_trunk_tolerance_mm=.5, search_budget=budget)
    assert set(routes) == {"0", "1"}
    for row in requests:
        path = routes[row.source_id]
        assert path[0] == row.anchors[0] and path[-1] == row.landing
        assert all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(path, path[1:]))
        assert all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in path)
    # Independent geometric oracle: crossings are points, never common ink.
    first, second = (LineString(routes[key]) for key in ("0", "1"))
    assert first.intersection(second).length == 0.
    for a, b in zip(routes["0"], routes["0"][1:]):
        for c, d in zip(routes["1"], routes["1"][1:]):
            if a[0] == b[0] and c[0] == d[0]:
                overlap = min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1]))
                assert overlap <= .01 or abs(a[0]-c[0]) >= .5-1e-9
            elif a[1] == b[1] and c[1] == d[1]:
                overlap = min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0]))
                assert overlap <= .01 or abs(a[1]-c[1]) >= .5-1e-9
    assert budget.max_expansions == 3800000 and budget.timeout_seconds == 64.


def test_default_strict_routing_does_not_allow_crossing_fixed_source_fence():
    requests, bounds = _scene(0)
    with pytest.raises(AnnotationJointPlanningExceeded, match="joint leader planning exhausted"):
        route_orthogonal_annotations(requests, bounds=bounds,
            repair_future_conflicts=True, search_budget=AnnotationSearchBudget())


def test_crossing_permission_does_not_allow_fixed_text_fence():
    fence = (29., 10., 31., 30.)
    requests = (AnnotationRouteRequest("fixed-ink", ((10., 20.),), (50., 20.), (fence,)),)
    with pytest.raises(AnnotationJointPlanningExceeded, match="no clear static leader path"):
        route_orthogonal_annotations(requests, bounds=(0., 10., 60., 30.),
            repair_future_conflicts=True, allow_leader_crossings=True,
            leader_trunk_tolerance_mm=.5, search_budget=AnnotationSearchBudget())
    assert LineString(((10., 20.), (50., 20.))).intersection(box(*fence)).length == 2.


@pytest.mark.parametrize("span", (40., .005))
def test_parallel_search_detours_without_grid_subdivision_bypassing_ink(span):
    ink = (10., 10., 10.+span, 10.)
    path = route_orthogonal_annotation(((10., 10.),), (50., 10.),
        bounds=(0., 0., 60., 40.), obstacles=(),
        parallel_obstacles=(ink,), parallel_clearance_mm=.5)
    assert path[0] == (10., 10.) and path[-1] == (50., 10.)
    assert LineString(path).intersection(LineString(((ink[0], ink[1]), (ink[2], ink[3])))).length == 0.
    for a, b in zip(path, path[1:]):
        if a[1] == b[1] and min(max(a[0], b[0]), ink[2])-max(min(a[0], b[0]), ink[0]) > 1e-9:
            assert abs(a[1]-10.) >= .5-1e-9


@pytest.mark.parametrize("committed", ("landing_exit", "departure_entry"))
def test_committed_legs_cannot_share_parallel_ink(committed):
    anchors, landing = (((10., 10.),), (40., 10.))
    path = route_orthogonal_annotation(anchors, landing, bounds=(0., 0., 60., 40.), obstacles=(),
        parallel_obstacles=((0., 10., 60., 10.),), parallel_clearance_mm=.5,
        **{committed: (50., 10.) if committed == "landing_exit" else (0., 10.)})
    assert path is None


def test_perpendicular_dynamic_crossing_keeps_real_circle_clearance():
    path = route_orthogonal_annotation(((30., 10.),), (30., 30.),
        bounds=(0., 0., 60., 40.), obstacles=(),
        circular_obstacles=(CircularAnnotationObstacle((30., 20.), 2.),),
        parallel_obstacles=((10., 10., 50., 10.),), parallel_clearance_mm=.5)
    assert path[0] == (30., 10.) and path[-1] == (30., 30.)
    from shapely.geometry import Point
    assert LineString(path).distance(Point(30., 20.)) >= 3.-1e-9


@pytest.mark.parametrize("ink", ((1., 1., 2., 2.), (1., 1., 1., 1.),
                                  (2., 1., 1., 1.), (float("nan"), 1., 2., 1.)))
def test_invalid_dynamic_segment_fails_closed(ink):
    with pytest.raises(ValueError, match="Invalid"):
        route_orthogonal_annotation(((10., 10.),), (50., 10.),
            bounds=(0., 0., 60., 40.), obstacles=(), parallel_obstacles=(ink,))


@pytest.mark.parametrize("reverse", [False, True])
def test_mixed_room_device_reserves_single_exit_before_multi_port_selection(reverse, monkeypatch):
    from app.services.generators import orthogonal_annotation_route as routing

    device = AnnotationRouteRequest("lamp", ((1., 4.),), (11., 4.),
                                    preferred_routes=(((1., 4.), (11., 4.)),), obstacles=())
    room = AnnotationRouteRequest("room", ((3., 4.), (3., 8.)), (9., 8.),
        preferred_routes=(((3., 4.), (9., 4.), (9., 8.)), ((3., 8.), (9., 8.))), obstacles=())
    order = [room, device] if reverse else [device, room]

    def unexpected_grid(*args, **kwargs):
        pytest.fail("The compatible measured ports should need no visibility grid")

    monkeypatch.setattr(routing, "route_orthogonal_annotation", unexpected_grid)
    routes = route_orthogonal_annotations(order, bounds=(0., 0., 12., 12.),
        repair_future_conflicts=True, allow_leader_crossings=True,
        leader_trunk_tolerance_mm=.5, max_plan_attempts=2)
    assert routes == {"lamp": device.preferred_routes[0], "room": room.preferred_routes[1]}


def test_mixed_routes_must_still_reject_blocked_landing_and_expired_budget():
    from app.services.generators import orthogonal_annotation_route as routing

    pinned = AnnotationRouteRequest("device", ((1., 4.),), (11., 4.), obstacles=())
    blocked = AnnotationRouteRequest("room", ((3., 4.), (3., 8.)), (9., 8.),
        preferred_routes=(((3., 8.), (9., 8.)),), obstacles=((8., 7., 10., 9.),))
    with pytest.raises(AnnotationJointPlanningExceeded, match="room"):
        route_orthogonal_annotations([pinned, blocked], bounds=(0., 0., 12., 12.),
            repair_future_conflicts=True, allow_leader_crossings=True, max_plan_attempts=2)
    expired = AnnotationSearchBudget(max_expansions=1)
    expired.consume("fixture", "device")
    with pytest.raises(routing.AnnotationSheetBudgetExceeded):
        route_orthogonal_annotations([pinned, blocked], bounds=(0., 0., 12., 12.),
            repair_future_conflicts=True, allow_leader_crossings=True, search_budget=expired)


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("distance", [.499, .5, .501])
def test_parallel_axis_index_retains_each_exact_clearance_boundary(axis, distance):
    def point(x, y):
        return (x, y) if axis == 0 else (y, x)

    a, b = point(1., 3.), point(11., 3.)
    fence = (*point(4., 3.+distance), *point(6., 3.+distance))
    route = route_orthogonal_annotation((a,), b, bounds=(0., 0., 12., 12.),
        obstacles=(), parallel_obstacles=(fence,), parallel_clearance_mm=.5)
    assert route is not None
    assert (route == (a, b)) == (distance >= .5)
    assert LineString(route).distance(LineString([fence[:2], fence[2:]])) >= .5-1e-9


def test_parallel_rails_keep_extra_space_without_enlarging_fixed_obstacles():
    first = AnnotationRouteRequest("a", ((0., 4.),), (40., 4.), ((1., 2., 39., 2.),))
    second = AnnotationRouteRequest("b", ((0., 6.), (0., 10.)), (40., 10.), (),
        preferred_routes=(((0., 6.), (24., 6.), (24., 10.), (40., 10.)), ((0., 10.), (40., 10.))))
    for joint in (False, True):
        routes = route_orthogonal_annotations(
            (first, second), bounds=(0., 0., 45., 20.), clearance_mm=1.,
            leader_clearance_mm=3.4, repair_future_conflicts=joint,
        )
        assert LineString(routes["a"]).distance(LineString(routes["b"])) >= 3.4
        assert routes["a"][0] == (0., 4.)
    with pytest.raises(ValueError, match="leader clearance"):
        route_orthogonal_annotations((first,), bounds=(0., 0., 45., 20.), leader_clearance_mm=-1.)
