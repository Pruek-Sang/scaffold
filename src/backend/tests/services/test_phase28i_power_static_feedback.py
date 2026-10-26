"""Actual E-201-Z05 request feedback, independent geometry and fatal guards."""
from __future__ import annotations

from dataclasses import asdict, replace
import hashlib
import json
import math
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point, box

from app.services.generators.orthogonal_annotation_route import (
    AnnotationJointPlanningExceeded, AnnotationRouteRequest, AnnotationSearchBudget,
    AnnotationSheetBudgetExceeded, CircularAnnotationObstacle, route_orthogonal_annotations,
)


@pytest.fixture
def captured():
    path = Path(__file__).resolve().parents[1] / "fixtures/phase28i_power_static_feedback_20261019.json"
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "bce24ad7f776a588f76537998a9a171899500802cb5cb122c047ed9f5f07ecb8"
    payload = json.loads(raw)
    assert payload["scope"] == "ACTUAL_UNPATCHED_STATIC_REQUEST_INPUT_NOT_FULL_EXPORT_OR_OUTPUT_FIXTURE"
    assert payload["provenance"]["core_function_replacements"] == 0
    assert payload["provenance"]["source_input_sha256"] == "7b7943d91a57424da4ed977e617a413facf6eb1854b0f2b6a9ddda16521d8c5f"
    assert payload["provenance"]["source_request_count"] == 20
    return payload


def request_input(value):
    return AnnotationRouteRequest(
        source_id=value["source_id"], anchors=tuple(map(tuple, value["anchors"])),
        landing=tuple(value["landing"]), obstacles=tuple(map(tuple, value["obstacles"])),
        landing_start=tuple(value["landing_start"]) if value["landing_start"] is not None else None,
        preferred_routes=tuple(tuple(map(tuple, path)) for path in value["preferred_routes"]),
        circular_obstacles=tuple(CircularAnnotationObstacle(tuple(row["center"]), row["radius"], row["clearance_mm"])
                                 for row in value["circular_obstacles"]),
        alternative_landings=tuple((tuple(start), tuple(end)) for start, end in value["alternative_landings"]),
    )


def obstacle_geometry(bounds):
    x0, y0, x1, y1 = bounds
    if x0 == x1 and y0 == y1:
        return Point(x0, y0)
    return LineString([(x0, y0), (x1, y1)]) if x0 == x1 or y0 == y1 else box(*bounds)


def test_actual_static_failure_has_source_feedback_for_existing_reflow(captured):
    request = request_input(captured["failed_request"])
    before = asdict(request)
    with pytest.raises(AnnotationJointPlanningExceeded) as error:
        route_orthogonal_annotations([request], **captured["options"], search_budget=AnnotationSearchBudget())
    assert request == request_input(captured["failed_request"]) and asdict(request) == before
    assert error.value.source_id == request.source_id
    assert request.source_id in error.value.feedback_source_ids
    assert 0 <= error.value.attempts_used <= captured["options"]["max_plan_attempts"]


def test_actual_working_request_still_routes_with_independent_closed_ink_clearance(captured):
    request = request_input(captured["working_request"])
    before = asdict(request)
    routes = route_orthogonal_annotations([request], **captured["options"], search_budget=AnnotationSearchBudget())
    assert set(routes) == {request.source_id}
    route = routes[request.source_id]
    assert len(route) >= 2 and route[0] in request.anchors
    endings = ((request.landing_start, request.landing), *request.alternative_landings)
    assert any(route[-1] == end and (start is None or route[-2] == start) for start, end in endings)
    assert all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(route, route[1:]))
    line = LineString(route)
    assert line.is_simple
    clearance = captured["options"]["clearance_mm"]
    assert all(line.distance(obstacle_geometry(bounds)) >= clearance-1e-9 for bounds in request.obstacles)
    for circle in request.circular_obstacles:
        assert line.distance(Point(circle.center)) >= circle.radius+circle.clearance(clearance)-1e-9
    assert asdict(request) == before


def test_actual_failure_is_blocked_landing_not_a_missing_or_occluded_source(captured):
    request = request_input(captured["failed_request"])
    clearance = captured["options"]["clearance_mm"]
    assert request.landing_start is not None and math.dist(request.landing_start, request.landing) == 4.
    for point in (*request.anchors, request.landing):
        assert all(Point(point).distance(obstacle_geometry(bounds)) > clearance for bounds in request.obstacles)
        assert all(math.dist(point, circle.center) > circle.radius+circle.clearance(clearance)
                   for circle in request.circular_obstacles)
    assert any(Point(request.landing_start).distance(obstacle_geometry(bounds)) == 0. for bounds in request.obstacles)


def test_actual_request_with_invalid_geometry_is_fatal_not_layout_feedback(captured):
    request = request_input(captured["failed_request"])
    invalid = replace(request, anchors=((math.nan, request.anchors[0][1]),))
    with pytest.raises(ValueError, match="Invalid paper annotation") as error:
        route_orthogonal_annotations([invalid], **captured["options"], search_budget=AnnotationSearchBudget())
    assert type(error.value) is ValueError
    assert request == request_input(captured["failed_request"])


def test_actual_request_with_exhausted_sheet_budget_is_fatal_not_layout_feedback(captured):
    request = request_input(captured["failed_request"])
    budget = AnnotationSearchBudget(max_expansions=1)
    budget.consume("real_input_budget_control", request.source_id)
    with pytest.raises(AnnotationSheetBudgetExceeded, match="phase=joint_start") as error:
        route_orthogonal_annotations([request], **captured["options"], search_budget=budget)
    assert "sheet_expansion_limit=1" in str(error.value) and budget.expansions == 1
    assert not isinstance(error.value, AnnotationJointPlanningExceeded)
    assert request == request_input(captured["failed_request"])
