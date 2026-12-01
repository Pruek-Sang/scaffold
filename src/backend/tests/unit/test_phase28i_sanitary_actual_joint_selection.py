"""Actual captured paper requests; no replacement calculation/generation logic."""
from hashlib import sha256
import json
from pathlib import Path

from shapely.geometry import LineString, Point, box

from app.services.generators.orthogonal_annotation_route import (
    AnnotationRouteRequest, AnnotationSearchBudget, CircularAnnotationObstacle,
    CircularAnnotationSource, route_orthogonal_annotations,
)


def _request(raw):
    row = dict(raw)
    row["anchors"] = tuple(map(tuple, row["anchors"]))
    row["landing"] = tuple(row["landing"])
    row["landing_start"] = tuple(row["landing_start"]) if row["landing_start"] is not None else None
    row["obstacles"] = tuple(map(tuple, row["obstacles"]))
    row["preferred_routes"] = tuple(tuple(map(tuple, route)) for route in row["preferred_routes"])
    row["alternative_landings"] = tuple(tuple(map(tuple, pair)) for pair in row["alternative_landings"])
    row["circular_obstacles"] = tuple(CircularAnnotationObstacle(
        center=tuple(circle["center"]), radius=circle["radius"], clearance_mm=circle["clearance_mm"])
        for circle in row["circular_obstacles"])
    outline = row["source_outline"]
    row["source_outline"] = CircularAnnotationSource(tuple(outline["center"]), outline["radius"]) if outline else None
    return AnnotationRouteRequest(**row)


def test_actual_onefloor_sanitary_requests_complete_under_original_pooled_budget():
    path = Path(__file__).parents[1] / "fixtures/phase28i_sanitary_joint_selection_20261025.json"
    body = path.read_bytes()
    assert sha256(body).hexdigest() == "7c9c136e6064e0cd5d1fc4eff43a3bf6cf24bc6cdd851a01e873847e296e5649"
    retained = json.loads(body)
    assert retained["scope"] == "OBSERVED_REAL_SOURCE_COMPONENT_DIAGNOSTIC_NOT_API_OR_PASS"
    scene, = retained["failures"]
    assert scene["sheet"] == "P-201" and scene["stage"] == "actual_joint_sanitary_callouts"
    requests = tuple(_request(row) for row in scene["requests"])
    assert len(requests) == 13
    budget = AnnotationSearchBudget()
    assert budget.max_expansions == 3800000 and budget.timeout_seconds == 64.
    routes = route_orthogonal_annotations(requests, bounds=tuple(scene["bounds"]),
        repair_future_conflicts=True, search_budget=budget,
        allow_leader_crossings=scene["allow_leader_crossings"],
        leader_trunk_tolerance_mm=scene["leader_trunk_tolerance_mm"])
    assert set(routes) == {row.source_id for row in requests}
    for row in requests:
        points = routes[row.source_id]
        assert points[0] in row.anchors
        assert points[-1] in {row.landing, *(pair[1] for pair in row.alternative_landings)}
        assert len(points) >= 2
        assert all(scene["bounds"][0] <= p[0] <= scene["bounds"][2]
                   and scene["bounds"][1] <= p[1] <= scene["bounds"][3] for p in points)
        assert (points[-2], points[-1]) in {(row.landing_start, row.landing), *row.alternative_landings}
        assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(points, points[1:]))
        line = LineString(points)
        assert line.is_simple
        assert all(line.distance(box(*obstacle)) >= 1.-1e-7 for obstacle in row.obstacles)
        assert all(line.distance(Point(*circle.center)) >= circle.radius + circle.clearance(1.)-1e-7
                   for circle in row.circular_obstacles)
    for index, row in enumerate(requests):
        for other in requests[index+1:]:
            left, right = routes[row.source_id], routes[other.source_id]
            assert LineString(left).intersection(LineString(right)).length <= 1e-9
            for a, b in zip(left, left[1:]):
                for c, d in zip(right, right[1:]):
                    if a[0] == b[0] and c[0] == d[0]:
                        overlap = min(max(a[1], b[1]), max(c[1], d[1]))-max(min(a[1], b[1]), min(c[1], d[1]))
                        assert overlap <= .01 or abs(a[0]-c[0]) >= .5-1e-9
                    elif a[1] == b[1] and c[1] == d[1]:
                        overlap = min(max(a[0], b[0]), max(c[0], d[0]))-max(min(a[0], b[0]), min(c[0], d[0]))
                        assert overlap <= .01 or abs(a[1]-c[1]) >= .5-1e-9
