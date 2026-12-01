"""Real API path calls: identical geometry/states without repeated float keys."""
import cProfile
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from app.services.generators import orthogonal_annotation_route as routing


FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_actual_grid_work_20261107.zip"


@pytest.fixture(scope="module")
def actual_queries():
    assert sha256(FIXTURE.read_bytes()).hexdigest() == "3074331c6c84d3bb1fa0f9a81127920ea91955eb77f0fe1f48431d9004f417a8"
    with ZipFile(FIXTURE) as archive:
        record = json.loads(archive.read("provenance.json"))
        members = {name: archive.read(name) for name in record["members_sha256"]}
        assert set(archive.namelist()) == {"provenance.json", *members}
    assert record["scope"] == "ACTUAL_PROFILED_E201_QUERY_INPUTS_NOT_TIMING_BASELINE_OR_CLOUD"
    assert {name: sha256(body).hexdigest() for name, body in members.items()} == record["members_sha256"]
    capture = json.loads(members["actual-path-work.json"])
    assert capture["source_sha256"] == sha256(members["source-input.json"]).hexdigest()
    assert capture["source_unchanged"] and capture["diagnostic_completed"]
    assert json.loads(members["generate-response.json"])["status_code"] == 400
    assert capture["error"]["type"] == "AnnotationSheetBudgetExceeded"
    assert len(capture["calls"]) == 205
    assert sum(row["states"] for row in capture["calls"]) == 920592
    queries = capture["heaviest_actual_calls"]
    assert len(queries) == 5 and all(row["returned_route"] for row in queries)
    assert max(row["cache"]["currsize"] for row in capture["calls"] if row["cache"]) == 61229
    return queries


def query_arguments(row):
    args = deepcopy(row["arguments"])
    for key in ("anchors", "obstacles", "parallel_obstacles"):
        args[key] = tuple(tuple(value) for value in args[key])
    for key in ("landing", "bounds", "landing_exit", "departure_entry"):
        if args[key] is not None:
            args[key] = tuple(args[key])
    args["circular_obstacles"] = tuple(routing.CircularAnnotationObstacle(
        tuple(c["center"]), c["radius"], c["clearance_mm"]) for c in row["circular_obstacles"])
    source = row["source_outline"]
    args["source_outline"] = routing.CircularAnnotationSource(tuple(source["center"]), source["radius"]) if source else None
    return args


@pytest.mark.parametrize("query_index", range(5))
def test_actual_grid_queries_cache_integer_edges_without_float_normalization_on_hits(actual_queries, query_index):
    row = actual_queries[query_index]
    args = query_arguments(row)
    before = deepcopy(args)
    budget = routing.AnnotationSearchBudget()
    profiler = cProfile.Profile()
    profiler.enable()
    try:
        route = routing.route_orthogonal_annotation(**args, search_budget=budget)
    finally:
        profiler.disable()
    assert args == before, "ACTUAL_ROUTING_INPUT_MUTATED"
    assert route == tuple(tuple(point) for point in row["returned_route"])
    assert budget.expansions == row["states"], "ACTUAL_ROUTING_SEARCH_ORDER_CHANGED"
    assert budget.max_expansions == 3_800_000 and budget.timeout_seconds == 64.
    assert routing._route_is_simple(route)
    assert routing._source_route_clear(route, args["source_outline"])
    assert routing._route_is_clear(route, args["obstacles"], args["clearance_mm"], args["circular_obstacles"])
    assert routing._parallel_ink_clear(route, args["parallel_obstacles"], args["parallel_clearance_mm"])
    for x, y in route:
        assert args["bounds"][0] <= x <= args["bounds"][2] and args["bounds"][1] <= y <= args["bounds"][3]
    stats = [s for s in profiler.getstats() if not isinstance(s.code, str)
             and s.code.co_name.startswith("clear")
             and s.code.co_qualname.startswith("route_orthogonal_annotation.<locals>.clear")]
    predicates = sum(s.callcount for s in stats if s.code.co_name == "clear_edge")
    lattice_misses = sum(s.callcount for s in stats if s.code.co_name == "clear_grid_edge")
    preflight_checks = sum(s.callcount for s in stats if s.code.co_name == "clear")
    total = sum(s.callcount for s in stats)
    # The straight-candidate preflight can add a geometry check without
    # visiting a lattice edge. Limit the cache misses and audit both paths.
    assert predicates == lattice_misses + preflight_checks, "ACTUAL_GRID_CACHE_GEOMETRY_WORK_CHANGED"
    assert lattice_misses <= row["cache"]["misses"], "ACTUAL_GRID_CACHE_MISS_BUDGET_EXCEEDED"
    assert preflight_checks <= len(args["anchors"]) + 2, "ACTUAL_GRID_UNEXPECTED_PREFLIGHT_WORK"
    assert total <= 2*predicates + len(args["anchors"]) + 1, (
        "E201_REDUNDANT_FLOAT_EDGE_KEY_WORK", args["source_id"], total, predicates,
        "Cache hits must not re-enter Python float-endpoint canonicalization; "
        "all original route points, states, geometry predicates and budgets must remain unchanged")
