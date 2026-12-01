"""Actual paper regression plus independent segment/disc ownership checks."""

from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path

import pytest

from app.services.generators import orthogonal_annotation_route as routing

FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_source_outline_request_20261025.json"


def _distance(a, b, center):
    dx, dy = b[0] - a[0], b[1] - a[1]
    norm = dx * dx + dy * dy
    t = max(0., min(1., ((center[0]-a[0])*dx + (center[1]-a[1])*dy) / norm)) if norm else 0.
    return math.dist(center, (a[0] + t*dx, a[1] + t*dy))


def _outside(path, circle):
    assert len(path) >= 2
    for index, (a, b) in enumerate(zip(path, path[1:])):
        assert a != b and (a[0] == b[0] or a[1] == b[1])
        assert _distance(a, b, circle.center) >= circle.radius - 1e-8, (index, a, b, circle)


def _circle(center=(0., 0.), radius=2.):
    assert hasattr(routing, "CircularAnnotationSource"), "router lacks owned source-outline contract"
    return routing.CircularAnnotationSource(center, radius)


def _actual_request():
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == "6373721994c9e41cbdbe93684c57cf41abfb3c02a6a324e32fa010ba8ffb06b4"
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    row = data["request"]
    circle = _circle(tuple(data["source_outline"]["center"]), data["source_outline"]["radius"])
    request = routing.AnnotationRouteRequest(
        source_id=row["source_id"], anchors=tuple(map(tuple, row["anchors"])),
        landing=tuple(row["landing"]), obstacles=tuple(map(tuple, row["obstacles"])),
        landing_start=tuple(row["landing_start"]),
        preferred_routes=tuple(tuple(map(tuple, path)) for path in row["preferred_routes"]),
        circular_obstacles=tuple(routing.CircularAnnotationObstacle(tuple(c["center"]), c["radius"], c["clearance_mm"])
                                 for c in row["circular_obstacles"]),
        alternative_landings=tuple((tuple(a), tuple(b)) for a, b in row["alternative_landings"]),
        source_outline=circle,
    )
    return data, request


def test_actual_failure_is_a_real_inward_segment_not_an_obstacle_clearance_change():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["context_sha256"] == "09701688dfd74cf016a4914e4f40bbaf6bed8268fbe4e3d3d876f440a04c19e1"
    assert data["source_sha256"] == "ebede12484309acfd17dba8001ff671bfee9054b2573db7ce3cf93951fe37bb1"
    center, radius = data["source_outline"]["center"], data["source_outline"]["radius"]
    ports = data["request"]["anchors"]
    assert len(ports) == 9
    assert all(math.isclose(math.dist(center, port), radius, abs_tol=1e-10) for port in ports[1:])
    bad = data["rejected_path"]
    assert math.isclose(math.dist(center, bad[0]), radius, abs_tol=1e-10)
    assert _distance(bad[0], bad[1], center) < radius - .3


@pytest.mark.parametrize("joint", [False, True])
def test_actual_boundary_source_has_a_feasible_outward_route(joint):
    before = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    data, request = _actual_request()
    # Isolate the exact failing bottom port, retaining actual surrounding ink.
    request = replace(request, anchors=(tuple(data["rejected_path"][0]),))
    if joint:
        bad = tuple(map(tuple, data["rejected_path"]))
        request = replace(request, preferred_routes=(bad, *request.preferred_routes))
        path = routing.route_orthogonal_annotations((request,), bounds=tuple(data["bounds"]),
                    repair_future_conflicts=True)[request.source_id]
        assert path[-1] in (request.landing, *(end for _, end in request.alternative_landings))
    else:
        path = routing.route_orthogonal_annotation(request.anchors, request.landing_start,
            bounds=tuple(data["bounds"]), obstacles=request.obstacles,
            circular_obstacles=request.circular_obstacles, source_outline=request.source_outline,
            landing_exit=request.landing)
        assert path is not None, "real outward route must be found, not rejected after search"
        path = (*path, request.landing)
    assert path[0] == request.anchors[0]
    _outside(path, request.source_outline)
    for a, b in zip(path, path[1:]):
        assert all(_distance(a, b, c.center) > c.radius + c.clearance(1.) for c in request.circular_obstacles)
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == before


@pytest.mark.parametrize("swap,sx,sy", [(s, x, y) for s in (False, True) for x in (-1, 1) for y in (-1, 1)])
def test_boundary_routing_avoids_disc_after_axis_rotation_and_reflection(swap, sx, sy):
    def transform(p):
        x, y = p[::-1] if swap else p
        return x*sx, y*sy
    circle = _circle()
    anchor, target = transform((0., -2.)), transform((8., 8.))
    path = routing.route_orthogonal_annotation((anchor,), target, bounds=(-12., -12., 12., 12.),
                                              obstacles=(), source_outline=circle)
    assert path is not None
    assert path[0] == anchor and path[-1] == target
    _outside(path, circle)


def test_center_origin_legacy_policy_and_boundary_tangent_are_distinct():
    circle = _circle()
    center = routing.route_orthogonal_annotation(((0., 0.),), (8., 0.), bounds=(-12., -12., 12., 12.),
                                                obstacles=(), source_outline=circle)
    tangent = routing.route_orthogonal_annotation(((0., -2.),), (8., -2.), bounds=(-12., -12., 12., 12.),
                                                 obstacles=(), source_outline=circle)
    assert center == ((0., 0.), (8., 0.))
    assert tangent == ((0., -2.), (8., -2.))
    _outside(tangent, circle)


def test_actual_mixed_center_and_ring_ports_still_preserve_the_selected_origin():
    data, request = _actual_request()
    path = routing.route_orthogonal_annotations((request,), bounds=tuple(data["bounds"]),
                repair_future_conflicts=True)[request.source_id]
    assert path[0] in request.anchors and path[0] != request.source_outline.center
    assert path[-1] in (request.landing, *(end for _, end in request.alternative_landings))
    _outside(path, request.source_outline)


def test_boundary_only_cannot_end_inside_source_ring():
    assert routing.route_orthogonal_annotation(((0., -2.),), (0., 0.),
        bounds=(-12., -12., 12., 12.), obstacles=(), source_outline=_circle()) is None


def test_landing_tail_cannot_cross_source_disc():
    circle = _circle()
    with pytest.raises(ValueError, match="static leader path|routing"):
        routing.route_orthogonal_annotations((routing.AnnotationRouteRequest(
            "owned", ((0., -2.),), (4., 0.), (), landing_start=(-4., 0.), source_outline=circle),),
            bounds=(-12., -12., 12., 12.), repair_future_conflicts=True)


def test_hints_discard_inward_and_later_reentry_without_changing_landing():
    circle = _circle()
    hints = routing.horizontal_landing_route_hints((0., -2.), (8., 8.), (12., 8.),
                bounds=(-15., -15., 15., 15.), obstacles=(), source_outline=circle)
    assert 1 <= len(hints) <= 4
    for path in hints:
        assert path[0] == (0., -2.) and path[-2:] == ((8., 8.), (12., 8.))
        _outside(path, circle)


@pytest.mark.parametrize("repair", [False, True])
def test_joint_rejects_inward_chord_and_later_reentry_hints(repair):
    circle = _circle()
    bad = ((0., -2.), (0., -5.), (5., -5.), (5., 0.), (-4., 0.), (-4., 8.), (8., 8.), (12., 8.))
    row = routing.AnnotationRouteRequest("source", ((0., -2.),), (12., 8.), (),
                landing_start=(8., 8.), preferred_routes=(bad,), source_outline=circle)
    path = routing.route_orthogonal_annotations((row,), bounds=(-15., -15., 15., 15.),
                repair_future_conflicts=repair)[row.source_id]
    assert path[-2:] == ((8., 8.), (12., 8.)) and path != bad
    _outside(path, circle)


@pytest.mark.parametrize("radius", [0., -1., math.nan, math.inf, True])
def test_invalid_source_radius_is_not_a_clearance_override(radius):
    with pytest.raises(ValueError, match="source"):
        routing.route_orthogonal_annotation(((0., -2.),), (8., 8.), bounds=(-12., -12., 12., 12.),
                                           obstacles=(), source_outline=_circle(radius=radius))


@pytest.mark.parametrize("anchor", [(0., 1.), (0., 3.), (True, 0.)])
def test_wrong_owned_anchor_is_rejected(anchor):
    with pytest.raises(ValueError, match="source"):
        routing.route_orthogonal_annotation((anchor,), (8., 8.), bounds=(-12., -12., 12., 12.),
                                           obstacles=(), source_outline=_circle())


@pytest.mark.parametrize("center", [(math.nan, 0.), (True, 0.), [0., 0.], None])
def test_invalid_source_center_fails_before_cache_keys(center):
    with pytest.raises(ValueError, match="source"):
        _circle(center=center)
