"""Actual15request regression, source immutability and four-sided landing recipe."""

from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point, box

from app.services.generators import orthogonal_annotation_route as routing
from app.services.generators import sanitary_annotation_layout as sanitary


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_sanitary_landing_requests_20261025.json"


def _captured():
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "5631942783480458cb384f12f4263bef4839dc3b0559ee5e6ded095b9d7eac3e"
    data = json.loads(raw)
    assert data["source_sha256"] == "208c52cdec86027633b2e13c63e487a8f884a01550ce0d631aac2d93ee45fdb5"
    assert data["context_sha256"] == "0261db226200c2b6c181f102e5333ac9640f4bf0d427728a01fa6ebe4bb8a7cc"
    assert len(data["requests"]) == 15
    return data, hashlib.sha256(raw).hexdigest()


def _request(item):
    return routing.AnnotationRouteRequest(
        item["source_id"], tuple(map(tuple, item["anchors"])), tuple(item["landing"]),
        tuple(map(tuple, item["obstacles"])), preferred_routes=tuple(tuple(map(tuple, p)) for p in item["preferred_routes"]))


def test_original_actual_two_elbow_domain_needs_real_detours_without_accepting_shared_ink():
    data, before = _captured()
    assert all(row["landing_start"] is None and row["source_outline"] is None
               and row["circular_obstacles"] == [] and row["alternative_landings"] == [] for row in data["requests"])
    requests = tuple(map(_request, data["requests"]))
    domain = routing._select_nonintersecting_routes(
        tuple(row.preferred_routes for row in requests), 1., 100000,
        allow_leader_crossings=True, leader_trunk_tolerance_mm=.5)
    assert domain.routes is None and not domain.search_exhausted, "Original hints must remain incompatible"
    paths = routing.route_orthogonal_annotations(requests, **data["options"])
    assert set(paths) == {row.source_id for row in requests}
    assert any(paths[row.source_id] not in row.preferred_routes for row in requests)
    for row in requests:
        path = paths[row.source_id]
        assert path[0] in row.anchors and path[-1] == row.landing
        assert all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(path, path[1:]))
        assert LineString(path).is_simple
        assert all(LineString(path).distance(box(*obstacle)) >= 1.-1e-9 for obstacle in row.obstacles)
    for index, row in enumerate(requests):
        for other in requests[index+1:]:
            first, second = paths[row.source_id], paths[other.source_id]
            assert LineString(first).intersection(LineString(second)).length == 0.
            for a, b in zip(first, first[1:]):
                for c, d in zip(second, second[1:]):
                    if a[1] == b[1] and c[1] == d[1] and abs(a[1]-c[1]) < .5-1e-9:
                        assert min(max(a[0], b[0]), max(c[0], d[0]))-max(min(a[0], b[0]), min(c[0], d[0])) <= .01
                    if a[0] == b[0] and c[0] == d[0] and abs(a[0]-c[0]) < .5-1e-9:
                        assert min(max(a[1], b[1]), max(c[1], d[1]))-max(min(a[1], b[1]), min(c[1], d[1])) <= .01
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("swap,sx,sy", [(s, x, y) for s in (False, True) for x in (-1, 1) for y in (-1, 1)])
def test_actual_sanitary_domain_gets_feasible_distinct_leaders_at_all_rotations(swap, sx, sy):
    data, before = _captured()
    assert hasattr(sanitary, "sanitary_leader_request"), "missing side-owned sanitary landing recipe"
    def transform(point):
        x, y = point[::-1] if swap else point
        return x*sx, y*sy
    def bounds(value):
        corners = [transform((x, y)) for x in (value[0], value[2]) for y in (value[1], value[3])]
        return min(p[0] for p in corners), min(p[1] for p in corners), max(p[0] for p in corners), max(p[1] for p in corners)
    vectors = {"bottom": (0., 1.), "top": (0., -1.), "left": (1., 0.), "right": (-1., 0.)}
    budget = routing.AnnotationSearchBudget()
    requests = []
    low = min(row["landing"][1] for row in data["requests"])
    high = max(row["landing"][1] for row in data["requests"])
    # Actual retained names occupy two horizontal bands and one right rail.
    # This reconstructs paper-side inputs; the real API must prove the caller.
    for row in data["requests"]:
        side = "bottom" if row["landing"][1] == low else "top" if row["landing"][1] == high else "right"
        direction = transform(vectors[side])
        side = next(key for key, vector in vectors.items() if vector == direction)
        requests.append(sanitary.sanitary_leader_request(row["source_id"], transform(row["anchors"][0]),
            transform(row["landing"]), side=side, bounds=bounds(data["options"]["bounds"]),
            obstacles=tuple(bounds(b) for b in row["obstacles"]), search_budget=budget))
    source = [asdict(row) for row in requests]
    options = {**data["options"], "bounds": bounds(data["options"]["bounds"])}
    paths = routing.route_orthogonal_annotations(requests, **options, search_budget=budget)
    assert set(paths) == {row.source_id for row in requests}
    for row in requests:
        path = paths[row.source_id]
        assert path[0] == row.anchors[0] and path[-2:] == (row.landing_start, row.landing)
        assert math.isclose(math.dist(row.landing_start, row.landing), 4., abs_tol=1e-10)
        line = LineString(path)
        assert line.is_simple
        for a, b in zip(path, path[1:]):
            assert a != b and (a[0] == b[0] or a[1] == b[1])
        for x0, y0, x1, y1 in row.obstacles:
            ink = (Point(x0, y0) if x0 == x1 and y0 == y1 else
                   LineString(((x0, y0), (x1, y1))) if x0 == x1 or y0 == y1 else box(x0, y0, x1, y1))
            assert line.distance(ink) > 1. - 1e-9
    segments = [(key, a, b) for key, path in paths.items() for a, b in zip(path, path[1:])]
    for owner, a, b in segments:
        for other, c, d in segments:
            if owner == other:
                continue
            if a[1] == b[1] and c[1] == d[1] and abs(a[1]-c[1]) < .5-1e-9:
                assert min(max(a[0], b[0]), max(c[0], d[0])) - max(min(a[0], b[0]), min(c[0], d[0])) <= .01
            if a[0] == b[0] and c[0] == d[0] and abs(a[0]-c[0]) < .5-1e-9:
                assert min(max(a[1], b[1]), max(c[1], d[1])) - max(min(a[1], b[1]), min(c[1], d[1])) <= .01
    assert [asdict(row) for row in requests] == source
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == before
    assert budget.expansions < budget.max_expansions


@pytest.mark.parametrize("side,delta", [("left", (4., 0.)), ("right", (-4., 0.)), ("top", (0., -4.)), ("bottom", (0., 4.))])
def test_sanitary_recipe_has_a_plan_side_landing_without_moving_source(side, delta):
    row = sanitary.sanitary_leader_request("fixture", (0., 0.), (12., 12.), side=side,
                                         bounds=(-20., -20., 30., 30.), obstacles=())
    assert row.anchors == ((0., 0.),) and row.landing == (12., 12.)
    assert row.landing_start == (12.+delta[0], 12.+delta[1])
    assert 1 <= len(row.preferred_routes) <= 4
    assert all(path[-2:] == (row.landing_start, row.landing) for path in row.preferred_routes)


def test_sanitary_recipe_cannot_hide_an_exhausted_budget():
    budget = routing.AnnotationSearchBudget(max_expansions=1)
    budget.consume("actual-budget-control", "fixture")
    with pytest.raises(routing.AnnotationSheetBudgetExceeded):
        sanitary.sanitary_leader_request("fixture", (0., 0.), (12., 12.), side="bottom",
            bounds=(-20., -20., 30., 30.), obstacles=(), search_budget=budget)


def test_sanitary_recipe_does_not_suppress_a_blocked_landing_tail():
    row = sanitary.sanitary_leader_request("fixture", (0., 0.), (12., 12.), side="bottom",
                bounds=(-20., -20., 30., 30.), obstacles=((11., 13., 13., 14.),))
    assert row.preferred_routes == ()
    with pytest.raises(routing.AnnotationJointPlanningExceeded, match="static leader path"):
        routing.route_orthogonal_annotations((row,), bounds=(-20., -20., 30., 30.), repair_future_conflicts=True)


def test_sanitary_recipe_rejects_unknown_side():
    with pytest.raises(ValueError, match="side"):
        sanitary.sanitary_leader_request("fixture", (0., 0.), (12., 12.), side="diagonal",
                                        bounds=(-20., -20., 30., 30.), obstacles=())


@pytest.mark.parametrize("sx,sy", [(-1, -1), (-1, 1), (1, -1), (1, 1)])
def test_axis_wrapper_retains_other_circle_buffer_and_own_outline(sx, sy):
    def transform(p):
        return p[0]*sx, p[1]*sy
    own = routing.CircularAnnotationSource(transform((-10., 0.)), 2.)
    other = routing.CircularAnnotationObstacle(transform((0., 2.)), 1., .5)
    anchor, start, end = map(transform, ((-10., -2.), (10., 10.), (10., 14.)))
    paths = routing.orthogonal_landing_route_hints(anchor, start, end, bounds=(-20., -20., 20., 20.),
                obstacles=(), circular_obstacles=(other,), source_outline=own)
    assert 1 <= len(paths) <= 4
    for path in paths:
        assert path[0] == anchor and path[-2:] == (start, end)
        line = LineString(path)
        assert line.is_simple and line.distance(Point(own.center)) >= own.radius-1e-9
        assert line.distance(Point(other.center)) > other.radius+.5
