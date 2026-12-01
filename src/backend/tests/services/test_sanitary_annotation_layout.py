import io
import math

import ezdxf
import pytest
from ezdxf import bbox
from app.services.generators.discipline_dxf_package import (
    _place_room_label_group,
    _reflow_sheet_annotations,
)
from app.services.generators.orthogonal_annotation_route import (
    AnnotationRouteRequest,
    route_orthogonal_annotation,
    route_orthogonal_annotations,
)
from app.services.generators.sanitary_annotation_layout import (
    SanitaryPaperCallout,
    layout_sanitary_paper_callouts,
)


def test_axis_interval_index_preserves_closed_geometry_at_float_boundaries() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    intervals = ((0., 1.), (1., 3.), (1.5, 2.), (4., 4.), (5., 7.), (5., 7.), (8.125, 9.375))
    index = routing._axis_interval_index(intervals)
    edges = {0., 1., 3., 4., 5., 7., 8.125, 9.375}
    probes = sorted({-1., 10., *edges,
                     *(math.nextafter(v, -math.inf) for v in edges),
                     *(math.nextafter(v, math.inf) for v in edges)})
    for left in probes:
        for right in probes:
            if left > right:
                continue
            expected = all(right < start or left > end for start, end in intervals)
            assert routing._axis_interval_clear(index, left, right) == expected, (left, right)
    # Repeated/overlapping ink should not require scanning all its source boxes.
    dense = routing._axis_interval_index(tuple((float(i), float(i + 2)) for i in range(1000)))
    assert len(dense[0]) == 1
    assert not routing._axis_interval_clear(dense, 1001., 1001.)
    assert routing._axis_interval_clear(dense, math.nextafter(1001., math.inf), 1002.)


@pytest.mark.parametrize("start,landing", [((16., 90.), (20., 90.)), ((48., 90.), (44., 90.))])
def test_horizontal_landing_hints_detour_without_retracing_glyph_landing(start, landing) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    anchor = (80., 20.)
    obstacles = ((22., 88., 40., 95.), (50., 30., 55., 70.))
    circle = routing.CircularAnnotationObstacle((65., 20.), 4.)
    hints = routing.horizontal_landing_route_hints(anchor, start, landing,
        bounds=(0., 0., 100., 100.), obstacles=obstacles, circular_obstacles=(circle,))
    assert 0 < len(hints) <= 4
    for path in hints:
        assert path[0] == anchor and path[-2:] == (start, landing)
        assert all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(path, path[1:]))
        for a, b in zip(path, path[1:]):
            assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                       or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                       for x0, y0, x1, y1 in obstacles)
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0., min(1., ((circle.center[0] - a[0]) * dx + (circle.center[1] - a[1]) * dy) / (dx * dx + dy * dy)))
            assert math.dist((a[0] + t * dx, a[1] + t * dy), circle.center) > circle.radius + 1
        # The approach must not double back along its own last four-mm segment.
        for a, b, c in zip(path, path[1:], path[2:]):
            assert (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) >= 0


def test_horizontal_hint_builder_cannot_bypass_sheet_budget_or_a_blocked_target() -> None:
    import app.services.generators.orthogonal_annotation_route as routing
    assert routing.horizontal_landing_route_hints((80., 20.), (16., 90.), (20., 90.),
        bounds=(0., 0., 100., 100.), obstacles=((15., 89., 21., 91.),)) == ()
    budget = routing.AnnotationSearchBudget(max_expansions=1)
    budget.consume("test", "last")
    with pytest.raises(routing.AnnotationSheetBudgetExceeded):
        routing.horizontal_landing_route_hints((80., 20.), (16., 90.), (20., 90.),
            bounds=(0., 0., 100., 100.), obstacles=(), search_budget=budget, source_id="blocked")


def test_horizontal_hints_can_depart_horizontally_around_actual_neighbour_circle() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    anchor, start, landing = (80., 20.), (16., 90.), (20., 90.)
    circles = tuple(routing.CircularAnnotationObstacle((80., y), 2.95) for y in (16., 24.))
    hints = routing.horizontal_landing_route_hints(anchor, start, landing,
        bounds=(0., 0., 100., 100.), obstacles=((22., 88., 40., 95.),), circular_obstacles=circles)
    assert 0 < len(hints) <= 4
    assert all(path[1][1] == anchor[1] and path[1][0] != anchor[0] for path in hints)
    for path in hints:
        assert path[0] == anchor and path[-2:] == (start, landing)
        for a, b in zip(path, path[1:]):
            assert a != b and (a[0] == b[0] or a[1] == b[1])
            dx, dy = b[0] - a[0], b[1] - a[1]
            for circle in circles:
                fraction = max(0., min(1., ((circle.center[0] - a[0]) * dx + (circle.center[1] - a[1]) * dy)
                                      / (dx * dx + dy * dy)))
                assert math.dist((a[0] + fraction * dx, a[1] + fraction * dy), circle.center) > circle.radius + 1.


def test_horizontal_hint_limit_keeps_distinct_corridors_not_submillimetre_copies() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    obstacles = tuple((50. + index * .1, 40., 51. + index * .1, 60.) for index in range(8))
    hints = routing.horizontal_landing_route_hints((80., 20.), (24., 90.), (20., 90.),
        bounds=(0., 0., 100., 100.), obstacles=obstacles)
    assert len(hints) == 4
    lanes = [("x", path[1][0]) if path[1][1] == path[0][1] else ("y", path[1][1]) for path in hints]
    assert all(axis != other_axis or abs(value - other_value) > 2.
               for index, (axis, value) in enumerate(lanes) for other_axis, other_value in lanes[index + 1:])
    for path in hints:
        assert path[0] == (80., 20.) and path[-2:] == ((24., 90.), (20., 90.))
        for a, b in zip(path, path[1:]):
            assert all(max(a[0], b[0]) < x0 - 1. or min(a[0], b[0]) > x1 + 1.
                       or max(a[1], b[1]) < y0 - 1. or min(a[1], b[1]) > y1 + 1.
                       for x0, y0, x1, y1 in obstacles)


def test_horizontal_hint_cap_keeps_a_clear_opposite_departure_instead_of_four_same_way_fences() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    anchor, start, landing = (80., 70.), (16., 20.), (20., 20.)
    obstacles = ((40., 50., 45., 80.), (90., 30., 95., 31.), (90., 34., 95., 35.))
    hints = routing.horizontal_landing_route_hints(anchor, start, landing,
        bounds=(0., 0., 100., 100.), obstacles=obstacles)
    assert len(hints) == 4
    assert any(path[1][1] > anchor[1] for path in hints), "A proven escape over the dimension obstacle must remain in the domain"
    assert any(path[1][1] < anchor[1] for path in hints)
    for path in hints:
        assert path[0] == anchor and path[-2:] == (start, landing)
        for a, b in zip(path, path[1:]):
            assert a != b and (a[0] == b[0] or a[1] == b[1])
            assert all(max(a[0], b[0]) < x0 - 1. or min(a[0], b[0]) > x1 + 1.
                       or max(a[1], b[1]) < y0 - 1. or min(a[1], b[1]) > y1 + 1.
                       for x0, y0, x1, y1 in obstacles)


def test_joint_routes_select_proven_clear_domain_before_searching_detours(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    horizontal = ((10., 50.), (90., 50.))
    vertical = ((50., 20.), (50., 80.))
    outside = ((50., 20.), (5., 20.), (5., 80.), (50., 80.))
    requests = (
        AnnotationRouteRequest("horizontal", (horizontal[0],), horizontal[-1], (), preferred_routes=(horizontal,)),
        AnnotationRouteRequest("vertical", (vertical[0],), vertical[-1], (), preferred_routes=(vertical, outside)),
    )
    def avoidable_search(*args, **kwargs):
        pytest.fail("A complete verified hint domain must be selected before additional A* detours")
    monkeypatch.setattr(routing, "route_orthogonal_annotation", avoidable_search)
    budget = routing.AnnotationSearchBudget()
    routes = routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                                  repair_future_conflicts=True, search_budget=budget)
    assert routes == {"horizontal": horizontal, "vertical": outside}
    assert budget.expansions == 0
    # Independent segment boxes retain the full one-mm clearance.
    for a, b in zip(horizontal, horizontal[1:]):
        for c, d in zip(outside, outside[1:]):
            assert (max(a[0], b[0]) < min(c[0], d[0]) - 1 or min(a[0], b[0]) > max(c[0], d[0]) + 1
                    or max(a[1], b[1]) < min(c[1], d[1]) - 1 or min(a[1], b[1]) > max(c[1], d[1]) + 1)


def test_failed_preferred_domain_repairs_its_real_joint_cut_before_eager_pairs(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    first = ((20., 50.), (80., 50.))
    second = ((20., 50.), (20., 60.), (80., 60.), (80., 50.))
    vertical = ((50., 10.), (50., 90.))
    requests = (
        AnnotationRouteRequest("horizontal", (first[0],), first[-1], (), preferred_routes=(first, second)),
        AnnotationRouteRequest("vertical", (vertical[0],), vertical[-1], (), preferred_routes=(vertical,)),
    )
    original = routing.route_orthogonal_annotation
    probes = []

    def observe(*args, **kwargs):
        probes.append(kwargs.get("source_id"))
        return original(*args, **kwargs)

    monkeypatch.setattr(routing, "route_orthogonal_annotation", observe)
    before = requests
    result = routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                                repair_future_conflicts=True)
    assert len(probes) == 1, "A measured failed joint cut needs one repair, not eager pair detours"
    assert requests == before and set(result) == {"horizontal", "vertical"}
    for row in requests:
        route = result[row.source_id]
        assert route[0] == row.anchors[0] and route[-1] == row.landing
        other, = (path for key, path in result.items() if key != row.source_id)
        for a, b in zip(route, route[1:]):
            assert a != b and (a[0] == b[0] or a[1] == b[1])
            for c, d in zip(other, other[1:]):
                assert (max(a[0], b[0]) < min(c[0], d[0]) - 1.
                        or min(a[0], b[0]) > max(c[0], d[0]) + 1.
                        or max(a[1], b[1]) < min(c[1], d[1]) - 1.
                        or min(a[1], b[1]) > max(c[1], d[1]) + 1.)


def test_generated_room_ports_use_joint_cut_within_existing_replan_budget(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    requests = (
        AnnotationRouteRequest("room", ((20., 20.), (20., 80.)), (90., 50.), ()),
        AnnotationRouteRequest("device", ((50., 10.),), (50., 90.), ()),
    )
    original = routing.route_orthogonal_annotation
    probes = []

    def observe(*args, **kwargs):
        probes.append(kwargs.get("source_id"))
        return original(*args, **kwargs)

    monkeypatch.setattr(routing, "route_orthogonal_annotation", observe)
    before = requests
    result = routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                                repair_future_conflicts=True)
    assert len(probes) == 5, "Three static probes plus the two actual victim ports suffice"
    assert requests == before and set(result) == {"room", "device"}
    for row in requests:
        route = result[row.source_id]
        assert route[0] in row.anchors and route[-1] == row.landing
        other, = (path for key, path in result.items() if key != row.source_id)
        for a, b in zip(route, route[1:]):
            for c, d in zip(other, other[1:]):
                assert (max(a[0], b[0]) < min(c[0], d[0]) - 1.
                        or min(a[0], b[0]) > max(c[0], d[0]) + 1.
                        or max(a[1], b[1]) < min(c[1], d[1]) - 1.
                        or min(a[1], b[1]) > max(c[1], d[1]) + 1.)


@pytest.mark.parametrize("first_outcome", ("clear", "no_path", "budget_error"))
def test_completed_joint_path_cache_is_exact_local_and_does_not_cache_exhaustion(first_outcome, monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    wall = ((50., 0., 51., 100.),) if first_outcome != "clear" else ()
    requests = (
        AnnotationRouteRequest("room", ((10., 20.), (80., 20.)), (90., 20.), wall),
        AnnotationRouteRequest("device", ((70., 80.),), (90., 80.), wall),
    )
    original = routing.route_orthogonal_annotation
    probes = []
    # Exercise the real greedy fallback after a controlled joint-domain failure;
    # geometry and final routes still use the actual path finder/readback.
    monkeypatch.setattr(routing, "_select_nonintersecting_routes",
                        lambda *args, **kwargs: routing._RouteSelection(None, (), 0))

    def observe(anchors, landing, **kwargs):
        prior = sum(anchor == ((10., 20.),) for anchor, _ in probes)
        if first_outcome == "budget_error" and tuple(anchors) == ((10., 20.),) and prior == 0:
            probes.append((tuple(anchors), "INCONCLUSIVE"))
            raise routing.AnnotationRoutingBudgetExceeded("controlled incomplete search, not NO_PATH")
        path = original(anchors, landing, **kwargs)
        probes.append((tuple(anchors), "ROUTED" if path is not None else "NO_PATH"))
        return path

    monkeypatch.setattr(routing, "route_orthogonal_annotation", observe)
    before = requests
    for _ in range(2):
        probes.clear()
        result = routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                                     repair_future_conflicts=True)
        assert len(probes) == (5 if first_outcome == "budget_error" else 4), probes
        assert sum(anchor == ((10., 20.),) for anchor, _ in probes) == (2 if first_outcome == "budget_error" else 1)
        assert requests == before and set(result) == {"room", "device"}
        for row in requests:
            path = result[row.source_id]
            assert path[0] in row.anchors and path[-1] == row.landing
            other, = (p for key, p in result.items() if key != row.source_id)
            obstacles = (*wall, *((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                                 for a, b in zip(other, other[1:])))
            for a, b in zip(path, path[1:]):
                assert a != b and (a[0] == b[0] or a[1] == b[1])
                assert all(max(a[0], b[0]) < x0 - 1. or min(a[0], b[0]) > x1 + 1.
                           or max(a[1], b[1]) < y0 - 1. or min(a[1], b[1]) > y1 + 1.
                           for x0, y0, x1, y1 in obstacles)


def test_completed_joint_path_cache_keeps_full_query_keys_and_a_bounded_lifetime(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    captured = []
    original_decorator = routing.lru_cache

    def observe_decorator(*args, **kwargs):
        decorate = original_decorator(*args, **kwargs)

        def wrap(function):
            cached = decorate(function)
            if function.__name__ == "completed_fixed_path":
                captured.append(cached)
            return cached

        return wrap

    monkeypatch.setattr(routing, "lru_cache", observe_decorator)
    row = AnnotationRouteRequest("source", ((10., 10.),), (90., 10.), ())
    result = routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                                 repair_future_conflicts=True)
    assert result == {"source": ((10., 10.), (90., 10.))}
    cached, = captured
    assert cached.cache_info().maxsize == 256 and cached.cache_info().currsize == 1
    call = (((10., 10.),), (90., 10.), (), (), None, "source", None, ())
    assert cached(*call) == result["source"] and cached.cache_info().hits == 1
    for replacement in (
        (1, (90., math.nextafter(10., math.inf))),
        (2, ((40., 0., 41., 20.),)),
        (3, (routing.CircularAnnotationObstacle((40., 10.), 2.),)),
        (4, (90., 14.)),
        (6, routing.CircularAnnotationSource((10., 10.), 2.)),
        (7, ((40., 0., 40., 20.),)),
    ):
        changed = list(call)
        changed[replacement[0]] = replacement[1]
        misses = cached.cache_info().misses
        cached(*changed)
        assert cached.cache_info().misses == misses + 1, "Different actual query geometry must not hit"
    for index in range(300):
        cached(((index / 10., 30.),), (90., 30.), (), (), None, "capacity", None, ())
    assert cached.cache_info().currsize == 256
    routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.), repair_future_conflicts=True)
    assert len(captured) == 2 and captured[0] is not captured[1]
    assert captured[1].cache_info().hits == 0, "No cache may leak into another sheet invocation"


def test_completed_joint_path_cache_does_not_bypass_expired_sheet_budget(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    now = [0.]
    monkeypatch.setattr(routing, "monotonic", lambda: now[0])
    budget = routing.AnnotationSearchBudget(timeout_seconds=1.)

    def expired_selection(candidates, *args, **kwargs):
        assert candidates and all(candidates), "Expire the budget after static route candidates exist"
        now[0] = 1.
        return routing._RouteSelection(None, (), 0)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", expired_selection)
    row = AnnotationRouteRequest("cached-source", ((10., 10.),), (90., 10.), ((45., 8., 55., 12.),))
    with pytest.raises(routing.AnnotationSheetBudgetExceeded, match="cached-source.*sheet_time_limit_seconds=1.0"):
        routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                             repair_future_conflicts=True, search_budget=budget)
    assert budget.expansions > 0, "The completed static route must exist before its prohibited reuse"


def _callout(
    source_id: str,
    fixture_type: str,
    anchor: tuple[float, float],
) -> SanitaryPaperCallout:
    return SanitaryPaperCallout(
        source_id=source_id,
        display_id=f"L01-{source_id}",
        fixture_type=fixture_type,
        anchor=anchor,
    )


@pytest.mark.parametrize("angle", (0, 90))
def test_room_name_preserves_a_proven_device_departure_at_full_font_height(angle: int) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("ROOM-ACCESS", dxfattribs={"font": "Arial.ttf"})
    labels = [document.modelspace().add_mtext(value, dxfattribs={
        "char_height": height, "style": "ROOM-ACCESS", "width": 1000.0,
    }) for value, height in (("Kitchen", 175.0), ("9.0 m2", 125.0))]
    for index, label in enumerate(labels):
        label.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-kitchen"),
                                   (1000, f"room_label_field={'name' if index == 0 else 'area'}")])
    source = [(label.plain_text(), label.dxf.char_height, list(label.get_xdata("SCAFFOLD")))
              for label in labels]
    # With no geometric collisions, the old placement centers this group across
    # the sole proven escape. The device and dimension positions remain fixed.
    start, end = (((1500.0, 200.0), (1500.0, 3000.0)) if angle == 0
                  else ((200.0, 1500.0), (3000.0, 1500.0)))
    placed = _place_room_label_group(
        labels, (0.0, 0.0, 3000.0, 3000.0), (), (),
        clearance_mm=50.0, allow_external_band=False, fit_to_room=True,
        require_clear_placement=True, departure_options=(( (start, end), ),),
    )
    assert placed is not None
    assert [(label.plain_text(), label.dxf.char_height, list(label.get_xdata("SCAFFOLD")))
            for label in labels] == source
    ink = bbox.extents(labels, fast=False)
    assert 120.0 <= ink.extmin.x < ink.extmax.x <= 2880.0
    assert 120.0 <= ink.extmin.y < ink.extmax.y <= 2880.0
    # Independent cardinal segment/ink predicate, not the placement scorer.
    def clear(bound: object) -> bool:
        low, high = bound.extmin, bound.extmax
        if start[0] == end[0]:
            return (high.x < start[0] - 50.0 or low.x > start[0] + 50.0
                    or high.y < min(start[1], end[1]) - 50.0
                    or low.y > max(start[1], end[1]) + 50.0)
        return (high.y < start[1] - 50.0 or low.y > start[1] + 50.0
                or high.x < min(start[0], end[0]) - 50.0
                or low.x > max(start[0], end[0]) + 50.0)
    assert clear(ink)
    # Source metadata is deliberately unchanged when actual ink is corrupted.
    labels[0].translate(1500.0 - ink.center.x, 1500.0 - ink.center.y, 0.0)
    assert not clear(bbox.extents(labels, fast=False))


def test_room_departure_constraint_keeps_alternatives_not_every_ray() -> None:
    document = ezdxf.new()
    label = document.modelspace().add_text("Kitchen", dxfattribs={"height": 175.0})
    placed = _place_room_label_group(
        [label], (0.0, 0.0, 3000.0, 3000.0), (), (), clearance_mm=50.0,
        allow_external_band=False, fit_to_room=True, require_clear_placement=True,
        departure_options=((((1500.0, 200.0), (1500.0, 3000.0)),
                            ((200.0, 300.0), (3000.0, 300.0))),),
    )
    assert placed is not None
    ink = bbox.extents([label], fast=False)
    # Centering may block the north escape but must retain the southern one;
    # reserving all rays would needlessly displace a readable room name.
    assert ink.extmin.x < 1500.0 < ink.extmax.x
    assert ink.extmin.y > 350.0


@pytest.mark.parametrize("angle", (0, 90))
def test_power_room_reflow_does_not_close_a_device_last_straight_exit(angle: int) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    model = document.modelspace()
    room = model.add_lwpolyline([(0, 0), (3000, 0), (3000, 3000), (0, 3000)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-kitchen")])
    symbol_block = document.blocks.new("SOURCE-DEVICE")
    symbol_block.add_circle((0, 0), 125.0)
    def rotate(x: float, y: float) -> tuple[float, float]:
        return (x, y) if angle == 0 else (3000.0 - y, x)
    symbols = []
    for index, point in enumerate(((1500., 900.), (400., 900.), (2600., 900.), (1500., 400.))):
        symbol = model.add_blockref("SOURCE-DEVICE", rotate(*point))
        symbol.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, f"device_id=source-{index}")])
        symbols.append(symbol)
    for text, height in (("Kitchen", 175.0), ("9.0 m2", 125.0)):
        label = model.add_text(text, dxfattribs={"height": height})
        label.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-kitchen")])
    dimension = model.add_linear_dim(base=(1500, -200), p1=(0, 0), p2=(3000, 0)).dimension
    dimension.render()
    source_geometry = (tuple(room.get_points("xy")), [tuple(s.dxf.insert) for s in symbols],
                       tuple(dimension.dxf.defpoint2), tuple(dimension.dxf.defpoint3))
    _reflow_sheet_annotations(list(model), "power_plan", clearance_mm=50.0)
    assert source_geometry == (tuple(room.get_points("xy")), [tuple(s.dxf.insert) for s in symbols],
                               tuple(dimension.dxf.defpoint2), tuple(dimension.dxf.defpoint3))
    labels = [part for part in model.query("TEXT MTEXT")
              if part.has_xdata("SCAFFOLD") and any(tag.value == "ROOM" for tag in part.get_xdata("SCAFFOLD"))]
    assert sorted(part.plain_text() if part.dxftype() == "MTEXT" else part.dxf.text
                  for part in labels) == ["9.0 m2", "Kitchen"]
    # Three other real symbols close the side/south exits. Only the rotated
    # north ray is free; assert actual measured name/area ink leaves it open.
    start, end = rotate(1500.0, 900.0), rotate(1500.0, 3000.0)
    for label in labels:
        bound = bbox.extents([label], fast=False)
        if angle == 0:
            assert (bound.extmax.x < start[0] - 50.0 or bound.extmin.x > start[0] + 50.0
                    or bound.extmax.y < start[1] - 50.0 or bound.extmin.y > end[1] + 50.0)
        else:
            assert (bound.extmax.y < start[1] - 50.0 or bound.extmin.y > start[1] + 50.0
                    or bound.extmax.x < end[0] - 50.0 or bound.extmin.x > start[0] + 50.0)


@pytest.mark.parametrize("fault", ("joint_once", "always_joint", "sheet_budget"))
@pytest.mark.parametrize("angle", (0, 90))
def test_power_joint_feedback_replaces_only_owned_ink_and_shares_original_budget(monkeypatch, fault, angle) -> None:
    from app.services.generators import discipline_dxf_package as producer
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.orthogonal_annotation_route import (
        AnnotationJointPlanningExceeded, AnnotationSheetBudgetExceeded,
    )

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
    document.blocks.new("REAL-TARGET").add_circle((0., 0.), 2.)
    rows = []
    for index, point in enumerate(((100., 180.), (120., 170.))):
        identity = f"device-{index}"
        tags = ((1000, "DEVICE"), (1000, f"device_id={identity}"), (1000, "cad_sheet_id=E-201"))
        document.modelspace().add_blockref("REAL-TARGET", point).set_xdata("SCAFFOLD", tags)
        rows.append(producer._PowerDevicePaperCallout(identity, f"R-C-04-{index+1}", "C-04", point, tags,
                                                    compact_reference=True))
    source_positions = [tuple(entity.dxf.insert) for entity in document.modelspace()]
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
                                 view_center_point=(100., 100.) if angle == 0 else (-100., 100.), view_height=200.)
    viewport.dxf.view_twist_angle = angle
    note = paper.add_text("KEEP EXISTING NOTE", dxfattribs={"insert": (260., 260.), "height": 3.})
    policy = CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                               bottom_annotation_band_height_mm=32.)
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:1",
                             viewport_policy=policy, power_annotation_mode="linked_overview")
    original, original_measure = producer.route_orthogonal_annotations, producer.measure_annotation_rail_travel
    original_layout, original_ink = producer.layout_sanitary_paper_callouts, producer._collect_callout_routing_ink
    attempts, budgets, placements, measured, layout_calls, ink_calls = [], [], [], [], [], []

    def observe(items, **kwargs):
        attempts.append(kwargs.get("max_plan_attempts", 24))
        budgets.append(kwargs["search_budget"])
        placements.append({producer._xdata_value(entity, "device_id"): producer._xdata_value(entity, "callout_side")
                           for entity in paper.query("TEXT") if entity is not note})
        assert len(placements[-1]) == 2 and len(paper.query("TEXT")) == 3, "Retry left stale labels in paper space"
        if fault == "sheet_budget":
            raise AnnotationSheetBudgetExceeded("controlled sheet exhaustion")
        if fault == "always_joint" or len(attempts) == 1:
            raise AnnotationJointPlanningExceeded("controlled real-layout cut", source_id=items[0].source_id,
                attempts_used=attempts[-1], conflicts=((items[0].source_id, (items[1].source_id,)),))
        return original(items, **kwargs)

    def measure(anchors, **kwargs):
        measured.append(kwargs["source_id"])
        return original_measure(anchors, **kwargs)

    def arrange(items, **kwargs):
        layout_calls.append(tuple(row.source_id for row in items))
        return original_layout(items, **kwargs)

    def ink(*args):
        ink_calls.append(True)
        return original_ink(*args)

    monkeypatch.setattr(producer, "route_orthogonal_annotations", observe)
    monkeypatch.setattr(producer, "measure_annotation_rail_travel", measure)
    monkeypatch.setattr(producer, "layout_sanitary_paper_callouts", arrange)
    monkeypatch.setattr(producer, "_collect_callout_routing_ink", ink)
    if fault == "joint_once":
        producer._draw_rcp_room_paper_callouts(paper, sheet, (), viewport, rows)
        assert len(paper.query("LWPOLYLINE")) == 2
        assert len(attempts) >= 2 and placements[0] != placements[-1]
        assert len(layout_calls) == len(attempts), "Completed reflow was recomputed on the next attempt"
        assert sorted(entity.dxf.height for entity in paper.query("TEXT")) == [3., 3., 3.]
        expected = {row.device_id: row.anchor if angle == 0 else (200.-row.anchor[1], row.anchor[0]) for row in rows}
        leaders = {producer._xdata_value(entity, "device_id"): tuple(entity.get_points("xy"))
                   for entity in paper.query("LWPOLYLINE")}
        assert set(leaders) == set(expected)
        text_ink = [bbox.extents((entity,), fast=False) for entity in paper.query("TEXT")]
        for identity, points in leaders.items():
            assert points[0] == pytest.approx(expected[identity])
            for a, b in zip(points, points[1:]):
                assert a != b and (a[0] == b[0] or a[1] == b[1])
                for bounds in text_ink:
                    assert (max(a[0], b[0]) < bounds.extmin.x-1. or min(a[0], b[0]) > bounds.extmax.x+1.
                            or max(a[1], b[1]) < bounds.extmin.y-1. or min(a[1], b[1]) > bounds.extmax.y+1.)
                for other, other_points in leaders.items():
                    if other == identity:
                        continue
                    for c, d in zip(other_points, other_points[1:]):
                        assert (max(a[0], b[0]) < min(c[0], d[0])-1. or min(a[0], b[0]) > max(c[0], d[0])+1.
                                or max(a[1], b[1]) < min(c[1], d[1])-1. or min(a[1], b[1]) > max(c[1], d[1])+1.)
    else:
        with pytest.raises(ValueError, match="controlled"):
            producer._draw_rcp_room_paper_callouts(paper, sheet, (), viewport, rows)
        assert not paper.query("LWPOLYLINE") and list(paper.query("TEXT")) == [note]
        assert len(attempts) == (1 if fault == "sheet_budget" else 4)
    assert sum(attempts) <= 24 and len({id(value) for value in budgets}) == 1
    assert measured == ["device-0", "device-1"], "Static costs must not be recomputed against stale labels"
    assert ink_calls == [True], "Fixed source ink may be reused only within the unchanged sheet invocation"
    assert budgets[0].max_expansions == 3_800_000 and budgets[0].timeout_seconds == 64.
    assert note.is_alive and note.dxf.text == "KEEP EXISTING NOTE"
    assert [tuple(entity.dxf.insert) for entity in document.modelspace()] == source_positions
    assert viewport.get_scale() == pytest.approx(1.)


def test_power_horizontal_packing_checks_selected_ink_not_all_unused_alternatives(monkeypatch) -> None:
    from app.services.generators import discipline_dxf_package as producer
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
    document.blocks.new("REAL-TARGET").add_circle((0., 0.), 2.)
    rows = []
    for index, point in enumerate(((90., 185.), (100., 180.), (110., 185.))):
        identity = f"device-{index}"
        tags = ((1000, "DEVICE"), (1000, f"device_id={identity}"), (1000, "cad_sheet_id=E-201"))
        document.modelspace().add_blockref("REAL-TARGET", point).set_xdata("SCAFFOLD", tags)
        rows.append(producer._PowerDevicePaperCallout(identity, f"R-C-04-{index + 1}", "C-04", point, tags,
                                                    compact_reference=True))
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
                                 view_center_point=(100., 100.), view_height=200.)
    policy = CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                               bottom_annotation_band_height_mm=32.)
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:1",
                             viewport_policy=policy, power_annotation_mode="linked_overview")
    original = producer.route_orthogonal_annotations
    requests = []

    def observe(items, **kwargs):
        requests.extend(items)
        return original(items, **kwargs)

    monkeypatch.setattr(producer, "route_orthogonal_annotations", observe)
    producer._draw_rcp_room_paper_callouts(paper, sheet, (), viewport, rows)
    assert len(requests) == len(rows) == len(paper.query("TEXT"))
    unused_conflicts = 0
    for index, row in enumerate(requests):
        assert len(row.alternative_landings) == 1
        variants = ((row.landing_start, row.landing), *row.alternative_landings)
        for other in requests[index + 1:]:
            for a, b in variants:
                assert math.dist(a, b) == pytest.approx(4.)
                for c, d in ((other.landing_start, other.landing), *other.alternative_landings):
                    if not (max(a[0], b[0]) < min(c[0], d[0]) - 1.
                            or min(a[0], b[0]) > max(c[0], d[0]) + 1.
                            or max(a[1], b[1]) < min(c[1], d[1]) - 1.
                            or min(a[1], b[1]) > max(c[1], d[1]) + 1.):
                        unused_conflicts += 1
    assert unused_conflicts, "Fixture must challenge mutually exclusive candidate choices"
    leaders = list(paper.query("LWPOLYLINE"))
    assert len(leaders) == len(rows)
    for index, leader in enumerate(leaders):
        identity = producer._xdata_value(leader, "device_id")
        row, = (r for r in requests if r.source_id == identity)
        points = tuple(leader.get_points("xy"))
        assert points[0] == row.anchors[0]
        assert points[-2:] in {(row.landing_start, row.landing), *row.alternative_landings}
        for other in leaders[index + 1:]:
            other_points = tuple(other.get_points("xy"))
            for a, b in zip(points, points[1:]):
                for c, d in zip(other_points, other_points[1:]):
                    assert (max(a[0], b[0]) < min(c[0], d[0]) - 1.
                            or min(a[0], b[0]) > max(c[0], d[0]) + 1.
                            or max(a[1], b[1]) < min(c[1], d[1]) - 1.
                            or min(a[1], b[1]) > max(c[1], d[1]) + 1.), "Actual emitted leaders overlap despite individually valid candidates"


@pytest.mark.parametrize("side", ("left", "right"))
@pytest.mark.parametrize("mixed", (False, True))
@pytest.mark.parametrize("reverse", (False, True))
def test_measured_vertical_envelopes_keep_single_and_two_line_ink_clear(
    side: str, mixed: bool, reverse: bool,
) -> None:
    from ezdxf.fonts import fonts
    from ezdxf.enums import TextEntityAlignment

    x = 10. if side == "left" else 190.
    rows = tuple(SanitaryPaperCallout(str(index), "6.2 m2" if mixed and index == 4 else "", "device",
                  (x, 79.-2*index), "Utility Room" if mixed and index == 4 else f"R-{index:02}")
                 for index in range(13))
    envelopes, widths = {}, {}
    for row in rows:
        full = bool(row.display_id)
        primary = fonts.make_font("Arial.ttf", 3.5 if full else 3.)
        secondary = fonts.make_font("Arial.ttf", 2.5)
        envelopes[row.source_id] = (
            min(-primary.measurements.descender_height,
                -4.-secondary.measurements.descender_height if full else 0.)-.1,
            primary.measurements.cap_height+.1,
        )
        widths[row.source_id] = max(primary.text_width(row.display_name), secondary.text_width(row.display_id))+2.
    options = dict(viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7., vertical_rail_width_mm=46.,
                   top_annotation_band_height_mm=0., bottom_annotation_band_height_mm=0., label_height_mm=3.5,
                   follow_anchor_y=True, measured_label_widths_mm=widths)
    baseline = layout_sanitary_paper_callouts(rows, **options, label_step_mm=11.)
    assert len({row.side for row in baseline}) == 2
    ordered = tuple(reversed(rows)) if reverse else rows
    placements = layout_sanitary_paper_callouts(ordered, **options, measured_label_vertical_bounds_mm=envelopes)
    assert {row.side for row in placements} == {side}
    assert placements == layout_sanitary_paper_callouts(rows, **options, measured_label_vertical_bounds_mm=envelopes)
    assert {row.callout for row in placements} == set(rows)
    document = ezdxf.new("R2010")
    document.styles.new("REAL-ARIAL", dxfattribs={"font": "Arial.ttf"})
    ink = []
    for placement in placements:
        full = bool(placement.callout.display_id)
        texts = []
        for text, position, height in ((placement.callout.display_name, placement.primary_position, 3.5 if full else 3.),
                                       (placement.callout.display_id, placement.secondary_position, 2.5)):
            if not text:
                continue
            entity = document.modelspace().add_text(text, dxfattribs={"height": height, "style": "REAL-ARIAL"})
            entity.set_placement(position, align=TextEntityAlignment.RIGHT if side == "left" else TextEntityAlignment.LEFT)
            texts.append(entity)
        bounds = bbox.extents(texts, fast=False)
        assert 7. <= bounds.extmin.y < bounds.extmax.y <= 93.
        ink.append(bounds)
        assert placement.leader_points[0] == placement.callout.anchor
    ink.sort(key=lambda bounds: -bounds.extmax.y)
    assert all(a.extmin.y-b.extmax.y >= 2. for a,b in zip(ink,ink[1:])), "Actual glyphs need2mm, not metadata-only reservations"


@pytest.mark.parametrize("bad", ({}, {"other": (-1., 3.)}, {"a": (0.,)}, {"a": (math.nan, 3.)},
                                  {"a": (-1., math.inf)}, {"a": (True, 3.)}, {"a": (1., 3.)},
                                  {"a": (-1., -2.)}, {"a": (-.1, 1.)}))
def test_measured_vertical_envelopes_reject_missing_invalid_or_undersized_bounds(bad) -> None:
    with pytest.raises(ValueError, match="measured vertical"):
        layout_sanitary_paper_callouts((_callout("a", "device", (10., 50.)),),
            viewport_bounds=(0.,0.,200.,100.), rail_gutter_mm=7., vertical_rail_width_mm=46.,
            top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.,
            measured_label_vertical_bounds_mm=bad)


@pytest.fixture
def local_power_bank_outputs():
    """Read emitted DXF ink; do not use the placement helper as the oracle."""
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import (
        _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts, _xdata_value,
    )

    def generate(side, viewport_width=200.):
        document = ezdxf.new()
        document.appids.new("SCAFFOLD")
        document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
        document.blocks.new("TARGET").add_circle((0., 0.), 100.)
        rows, source_entities = [], []
        for index, y in enumerate((120., 100., 80.)):
            identity = f"device-{index}"
            anchor = ((20. if side == "left" else 180.) * 50., y * 50.)
            tags = ((1000, "DEVICE"), (1000, f"device_id={identity}"),
                    (1000, "cad_sheet_id=E-201"))
            target = document.modelspace().add_blockref("TARGET", anchor)
            target.set_xdata("SCAFFOLD", tags)
            source_entities.append(target)
            rows.append(_PowerDevicePaperCallout(identity, f"R-C-05-{index + 1}", "C-05",
                                                anchor, tags, compact_reference=True))
        before = [(tuple(e.dxf.insert), tuple(e.get_xdata("SCAFFOLD"))) for e in source_entities]
        paper = document.layouts.new("E-201")
        viewport = paper.add_viewport(center=(100., 100.), size=(viewport_width, 200.),
                                     view_center_point=(5000., 5000.), view_height=10000.)
        sheet = CadSheetContract(
            "E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:50",
            viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45.,
                top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.,
                allow_annotation_crossings=True, local_source_annotation_banks=True), power_annotation_mode="linked_overview")
        _draw_rcp_room_paper_callouts(paper, sheet, (), viewport, tuple(rows))
        assert before == [(tuple(e.dxf.insert), tuple(e.get_xdata("SCAFFOLD"))) for e in source_entities]
        assert viewport.get_scale() == pytest.approx(1 / 50)
        stream = io.StringIO()
        document.write(stream)
        stream.seek(0)
        readback = ezdxf.read(stream)
        labels = {_xdata_value(e, "device_id"): e
                  for e in readback.layouts.get("E-201").query("TEXT")
                  if _xdata_value(e, "device_label_field") == "reference"}
        assert set(labels) == {r.device_id for r in rows}
        assert {e.dxf.text for e in labels.values()} == {r.name for r in rows}
        assert {_xdata_value(e, "callout_side") for e in labels.values()} == {side}
        return labels

    return generate


@pytest.mark.parametrize("side", ("left", "right", "top", "bottom"))
@pytest.mark.parametrize("frame,kind", (("model", "dimension"), ("paper", "dimension"),
                                        ("paper", "scale_note")))
def test_power_leaders_detour_around_numeric_ink_without_moving_readable_names(side, frame, kind):
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts
    from ezdxf.enums import TextEntityAlignment

    source = {"left": (15., 100.), "right": (185., 100.),
              "top": (100., 185.), "bottom": (100., 15.)}[side]

    def generate(obstruction=None):
        document = ezdxf.new()
        document.appids.new("SCAFFOLD")
        document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
        document.blocks.new("TARGET").add_circle((0., 0.), 100.)
        anchor = (source[0]*50., source[1]*50.)
        tags = ((1000, "DEVICE"), (1000, "device_id=source"), (1000, "cad_sheet_id=E-201"))
        target = document.modelspace().add_blockref("TARGET", anchor)
        target.set_xdata("SCAFFOLD", tags)
        paper = document.layouts.new("E-201")
        viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
                                     view_center_point=(5000., 5000.), view_height=10000.)
        obstacle = None
        numeric_bounds = None
        if obstruction:
            x, y = obstruction
            factor = 50. if frame == "model" else 1.
            owner = document.modelspace() if frame == "model" else paper
            x, y = x*factor, y*factor
            if kind == "dimension":
                dim = owner.add_linear_dim(base=(x, y), p1=(x-10*factor, y-10*factor),
                    p2=(x+10*factor, y-10*factor), location=(x, y),
                    override={"dimtxt": 3.*factor, "dimtad": 0, "dimgap": 0., "dimasz": .5*factor})
                dim.render()
                obstacle = dim.dimension
                ink = next(e for e in obstacle.virtual_entities() if e.dxftype() == "MTEXT")
            else:
                obstacle = ink = owner.add_text("1:50", dxfattribs={"height": 3.})
                ink.set_placement((x, y), align=TextEntityAlignment.MIDDLE_CENTER)
            obstacle.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=E-201")])
            box = bbox.extents((ink,), fast=False)
            numeric_bounds = (box.extmin.x/factor, box.extmin.y/factor,
                              box.extmax.x/factor, box.extmax.y/factor)
        before = str(obstacle.dxf.all_existing_dxf_attribs()) if obstacle is not None else None
        sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:50",
            viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                bottom_annotation_band_height_mm=32., allow_annotation_crossings=True),
            power_annotation_mode="linked_overview")
        _draw_rcp_room_paper_callouts(paper, sheet, (), viewport, (
            _PowerDevicePaperCallout("source", "R-C-05-1", "C-05", anchor, tags, compact_reference=True),))
        assert tuple(target.dxf.insert)[:2] == anchor
        assert viewport.get_scale() == pytest.approx(1/50)
        if obstacle is not None:
            assert str(obstacle.dxf.all_existing_dxf_attribs()) == before
        leader, = paper.query("LWPOLYLINE")
        labels = [(e.dxf.text, tuple(e.dxf.align_point), e.dxf.height) for e in paper.query("TEXT")
                  if e.has_xdata("SCAFFOLD") and "POWER_DEVICE_CALLOUT" in str(e.get_xdata("SCAFFOLD"))]
        return tuple(leader.get_points("xy")), labels, numeric_bounds

    original, names, _ = generate()
    start, end = max(zip(original, original[1:]), key=lambda segment: math.dist(*segment))
    blocked_point = ((start[0]+end[0])/2., (start[1]+end[1])/2.)
    detour, after_names, bounds = generate(blocked_point)
    assert after_names == names, "Already readable top/bottom/side names do not need repositioning"
    assert bounds is not None

    def intersects(a, b):
        return not (max(a[0], b[0]) < bounds[0]-1. or min(a[0], b[0]) > bounds[2]+1.
                    or max(a[1], b[1]) < bounds[1]-1. or min(a[1], b[1]) > bounds[3]+1.)

    assert any(intersects(a, b) for a, b in zip(original, original[1:])), "Control must obstruct the old leader"
    assert not any(intersects(a, b) for a, b in zip(detour, detour[1:])), (
        f"CAD_LEADER_TEXT_CLEARANCE source=source side={side} frame={frame} kind={kind} bounds={bounds}")


@pytest.mark.parametrize("side", ("left", "right", "top", "bottom"))
@pytest.mark.parametrize("twist", (0, 90))
def test_sanitary_joint_leaders_keep_names_and_avoid_shared_trunks_and_own_references(side, twist):
    from dataclasses import replace
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics
    from app.services.generators.discipline_dxf_package import _PaperSanitaryCallout, _draw_sanitary_paper_callouts, _xdata_value

    anchors = {"left": ((1., 80.), (2., 60.), (3., 40.)),
               "right": ((199., 80.), (198., 60.), (197., 40.)),
               "top": ((40., 199.), (100., 198.), (160., 197.)),
               "bottom": ((40., 1.), (100., 2.), (160., 3.))}[side]
    rows = tuple(_PaperSanitaryCallout("fixture", f"fixture-{i}", f"L01-FD-{i+1:02d}",
        point, "floor_drain", "", "room-1", "derived_preliminary") for i, point in enumerate(anchors))
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("P-ANNO", dxfattribs={"lineweight": 18})
    paper = document.layouts.new("P-201")
    measured_heights = []
    for text, height in (("Floor drain", 3.), ("L01-FD-01", 2.5)):
        probe = paper.add_text(text, dxfattribs={"layer": "P-ANNO", "height": height})
        bounds = bbox.extents((probe,), fast=False)
        measured_heights.append(bounds.extmax.y - bounds.extmin.y)
        paper.delete_entity(probe)
    expected = layout_sanitary_paper_callouts(
        tuple(SanitaryPaperCallout(r.source_id, r.display_id, r.fixture_type, r.anchor) for r in rows),
        viewport_bounds=(0., 0., 200., 200.), rail_gutter_mm=7., vertical_rail_width_mm=46.,
        top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=40.,
        label_step_mm=max(9.5, sum(measured_heights) + .5 + 2. + .1))
    viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
        view_center_point=(100., 100.), view_height=200.)
    viewport.dxf.view_twist_angle = twist
    inverse = viewport.get_transformation_matrix()
    inverse.inverse()
    model_rows = tuple(replace(r, anchor=tuple(inverse.transform((*r.anchor, 0.)))[:2]) for r in rows)
    sheet = CadSheetContract("P-201", "P-201", "Sanitary", "sanitary_plan", 1, (), "derived_preliminary", "1:1",
        viewport_policy=CadViewportPolicy(annotation_rail_width_mm=46., top_annotation_band_height_mm=20.,
            bottom_annotation_band_height_mm=40., allow_annotation_crossings=True))
    _draw_sanitary_paper_callouts(paper, sheet=sheet, callouts=model_rows, viewport=viewport, audit_tag="TEST")
    for p in expected:
        actual = {_xdata_value(e, "callout_label_role"): e for e in paper.query("TEXT")
                  if _xdata_value(e, "fixture_id") == p.callout.source_id}
        assert tuple(actual["name"].dxf.align_point)[:2] == p.primary_position
        from ezdxf.enums import TextEntityAlignment

        # Independent ink probe at the planner's nominal reference baseline.
        probe = paper.add_text(p.callout.display_id, dxfattribs={"layer": "P-ANNO", "height": 2.5})
        probe.set_placement(p.secondary_position, align=TextEntityAlignment[p.text_alignment.upper()])
        nominal = bbox.extents((probe,), fast=False)
        primary_ink = bbox.extents((actual["name"],), fast=False)
        dy = min(0., primary_ink.extmin.y - .5 - nominal.extmax.y)
        paper.delete_entity(probe)
        assert tuple(actual["reference"].dxf.align_point)[:2] == pytest.approx(
            (p.secondary_position[0], p.secondary_position[1] + dy), abs=1e-9, rel=0.)
        reference_ink = bbox.extents((actual["reference"],), fast=False)
        assert primary_ink.extmin.y - reference_ink.extmax.y >= .5 - 1e-9
        assert actual["name"].dxf.height == 3. and actual["reference"].dxf.height == 2.5
    stream = io.StringIO()
    document.write(stream)
    stream.seek(0)
    document = ezdxf.read(stream)
    actual = _model_metrics(document, {"sheet_id": "P-201", "model_kind": "sanitary_plan", "viewport_scale": "1:1"})
    assert actual["leader_text_clearance_violation_count"] == 0
    assert actual["parallel_leader_ink_violation_count"] == 0
    assert actual["leader_overlap_count"] == 0
    leaders = {_xdata_value(e, "fixture_id"): e for e in document.layout("P-201").query("LWPOLYLINE")}
    assert set(leaders) == {r.source_id for r in rows}
    for p in expected:
        assert tuple(leaders[p.callout.source_id].get_points("xy")[0]) == pytest.approx(p.callout.anchor)
        wrong = p.leader_points
        if side == "bottom":
            # The legacy bottom port is already clear; explicitly extend this
            # mutation through reference ink instead of labelling good ink bad.
            wrong = (*wrong, (p.secondary_position[0], p.secondary_position[1]+1.))
        leaders[p.callout.source_id].set_points(wrong, format="xy")
    mutated = _model_metrics(document, {"sheet_id": "P-201", "model_kind": "sanitary_plan", "viewport_scale": "1:1"})
    assert mutated["leader_text_clearance_violation_count"] + mutated["parallel_leader_ink_violation_count"] > 0


@pytest.mark.parametrize("side", ("left", "right"))
def test_local_power_bank_names_have_visible_staircase_not_subglyph_offsets(local_power_bank_outputs, side):
    labels = local_power_bank_outputs(side)
    ordered = [labels[f"device-{i}"] for i in range(3)]
    bounds = [bbox.extents((label,), fast=False) for label in ordered]
    edges = [b.extmax.x if side == "left" else b.extmin.x for b in bounds]
    direction = -1. if side == "left" else 1.
    for i, (first, second) in enumerate(zip(edges, edges[1:])):
        step = direction * (second - first)
        # Fixture design baseline: one text height, not a statutory dimension.
        minimum = max(ordered[i].dxf.height, ordered[i + 1].dxf.height)
        assert step >= minimum - 1e-6, (
            f"CAD_BANK_TEXT_STAIRCASE sheet=E-201 side={side} "
            f"sources=device-{i},device-{i + 1} step={step:.3f}mm "
            f"required={minimum:.3f}mm paper; leader clearance alone is insufficient")
        assert bounds[i].extmin.y > bounds[i + 1].extmax.y, "Name rows must remain readable"


@pytest.mark.parametrize("side", ("left", "right"))
def test_local_power_bank_does_not_follow_unused_viewport_margin(local_power_bank_outputs, side):
    narrow = local_power_bank_outputs(side, 200.)
    wider = local_power_bank_outputs(side, 300.)
    # Same sources, transform, text and empty nearby space; only unused margins grow.
    for identity in sorted(narrow):
        a = bbox.extents((narrow[identity],), fast=False)
        b = bbox.extents((wider[identity],), fast=False)
        movement = math.dist(tuple(a.center)[:2], tuple(b.center)[:2])
        assert movement <= 1e-6, (
            f"CAD_BANK_NOT_LOCAL sheet=E-201 side={side} source={identity} "
            f"movement={movement:.3f}mm paper; extra blank viewport space must not "
            "pull a feasible local name bank to the sheet edge")


@pytest.mark.parametrize("side", ("left", "right"))
@pytest.mark.parametrize("mutation", (None, "aligned_names", "small_steps", "remote_bank"))
def test_independent_power_reader_requires_actual_local_visible_name_stairs(local_power_bank_outputs, side, mutation):
    from app.services.generators.cad_rendered_drafting_gate import _power_device_annotation_errors, _paper_annotation_viewport_overlaps
    labels = local_power_bank_outputs(side)
    document = next(iter(labels.values())).doc
    paper = document.layout("E-201")
    viewport = next(v for v in paper.query("VIEWPORT") if v.dxf.id > 1)
    sheet = {"sheet_id": "E-201", "model_kind": "power_plan", "power_annotation_mode": "linked_overview",
             "viewport_policy": {"annotation_rail_width_mm": 45., "annotation_rail_gutter_mm": 7.,
                 "top_annotation_band_height_mm": 20., "bottom_annotation_band_height_mm": 32.,
                 "local_source_annotation_banks": True}}
    assert _power_device_annotation_errors(document, sheet) == ()
    assert _paper_annotation_viewport_overlaps(paper, viewport, sheet) == (0, ())
    if mutation is None:
        return
    sign = -1. if side == "left" else 1.
    first = bbox.extents((labels["device-0"],), fast=False)
    edge = first.extmax.x if side == "left" else first.extmin.x
    for i in range(3):
        label = labels[f"device-{i}"]
        box = bbox.extents((label,), fast=False)
        current = box.extmax.x if side == "left" else box.extmin.x
        wanted = edge if mutation == "aligned_names" else edge+sign*.5*i if mutation == "small_steps" else current+sign*20.
        label.translate(wanted-current, 0., 0.)
    errors = _power_device_annotation_errors(document, sheet)
    expected = "CAD_BANK_NOT_LOCAL" if mutation == "remote_bank" else "CAD_BANK_TEXT_STAIRCASE"
    assert any(expected in error for error in errors), errors


@pytest.mark.parametrize("discipline", ("electrical", "sanitary", "architecture"))
@pytest.mark.parametrize("side", ("left", "right"))
def test_local_bank_limits_exclude_only_final_hidden_schematic_furniture(discipline, side):
    from types import SimpleNamespace
    from app.services.generators.discipline_dxf_package import (
        _hidden_discipline_context_layers, _local_power_bank_limits,
    )
    from app.services.generators.cad_rendered_drafting_gate import _independent_power_bank_limits

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("A-WALL")
    document.layers.new("A-FIXT-E201")
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(100, 100), size=(200, 200),
        view_center_point=(100, 100), view_height=200)
    viewport.dxf.id = 2
    tags = [(1000, "cad_sheet_id=E-201")]
    wall = document.modelspace().add_lwpolyline([(40, 50), (160, 50), (160, 150), (40, 150)],
        close=True, dxfattribs={"layer": "A-WALL"})
    wall.set_xdata("SCAFFOLD", tags)
    x = 5 if side == "left" else 195
    furniture = document.modelspace().add_circle((x, 100), 2, dxfattribs={"layer": "A-FIXT-E201"})
    furniture.set_xdata("SCAFFOLD", tags)
    original = furniture.dxf.all_existing_dxf_attribs()
    viewport.frozen_layers = sorted(_hidden_discipline_context_layers(discipline, {"A-WALL", "A-FIXT-E201"}))
    expected = (40., 160.) if discipline != "architecture" else (3., 160.) if side == "left" else (40., 197.)
    assert _local_power_bank_limits(paper, SimpleNamespace(sheet_id="E-201"), viewport, (0, 0, 200, 200)) == expected
    assert _independent_power_bank_limits(document, viewport) == expected
    assert furniture.dxf.all_existing_dxf_attribs() == original
    assert furniture.is_alive


@pytest.mark.parametrize("side", ("top", "bottom"))
def test_local_power_banks_preserve_readable_horizontal_bank_positions(side):
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts

    def generate(local):
        document = ezdxf.new()
        document.appids.new("SCAFFOLD")
        document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
        document.layers.new("A-WALL")
        wall = document.modelspace().add_lwpolyline([(10., 10.), (190., 10.), (190., 190.), (10., 190.)], close=True,
                                                    dxfattribs={"layer": "A-WALL"})
        wall.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=E-201")])
        document.blocks.new("TARGET").add_circle((0., 0.), 2.)
        sources = []
        for i, (x, y) in enumerate(((80., 185.), (120., 180.)) if side == "top" else ((80., 15.), (120., 20.))):
            tags = ((1000, "DEVICE"), (1000, f"device_id=source-{i}"), (1000, "cad_sheet_id=E-201"))
            symbol = document.modelspace().add_blockref("TARGET", (x, y))
            symbol.set_xdata("SCAFFOLD", tags)
            sources.append(_PowerDevicePaperCallout(f"source-{i}", f"R-C-05-{i+1}", "C-05", (x, y), tags, compact_reference=True))
        paper = document.layouts.new("E-201")
        viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.), view_center_point=(100., 100.), view_height=200.)
        sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:1",
            viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                bottom_annotation_band_height_mm=32., allow_annotation_crossings=True,
                local_source_annotation_banks=local), power_annotation_mode="linked_overview")
        _draw_rcp_room_paper_callouts(paper, sheet, (), viewport, tuple(sources))
        return sorted((e.dxf.text, tuple(e.dxf.align_point), e.dxf.height) for e in paper.query("TEXT"))
    assert generate(True) == generate(False)


def test_local_vertical_banks_split_by_measured_capacity_with_distinct_groups():
    rows = tuple(SanitaryPaperCallout(str(i), "", "device", (15., 100.-10*i), f"R-C-05-{i+1}") for i in range(7))
    options = dict(viewport_bounds=(0., 0., 200., 150.), vertical_bank_bounds_mm=(10., 190.),
        rail_gutter_mm=7., vertical_rail_width_mm=30., top_annotation_band_height_mm=0., bottom_annotation_band_height_mm=0.,
        label_height_mm=3.5, follow_anchor_y=True,
        measured_label_widths_mm={r.source_id: 20. for r in rows},
        measured_label_vertical_bounds_mm={r.source_id: (-.8, 3.1) for r in rows},
        side_travel_costs_mm={r.source_id: {s: 0. if s == "left" else math.inf for s in ("left", "right", "top", "bottom")} for r in rows})
    placed = layout_sanitary_paper_callouts(rows, **options)
    assert [p.primary_position[0] for p in placed] == pytest.approx([3., -.5, -4., -7.5, 3., -.5, -4.])
    assert placed[3].primary_position[1]-.8-(placed[4].primary_position[1]+3.1) >= 5.5
    assert all(p.primary_position[0]-20. >= -30. and p.leader_points[0] == p.callout.anchor for p in placed)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(rows)), **options)


@pytest.mark.parametrize("bad", ((-1., 190.), (190., 10.), (0., math.nan), (0., 201.), (True, 190.), (1.,), True))
def test_local_vertical_bank_bounds_fail_closed(bad):
    with pytest.raises(ValueError, match="local vertical banks"):
        layout_sanitary_paper_callouts((_callout("one", "device", (50., 50.)),),
            viewport_bounds=(0., 0., 200., 100.), vertical_bank_bounds_mm=bad,
            rail_gutter_mm=7., vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
            bottom_annotation_band_height_mm=32., measured_label_widths_mm={"one": 20.})


@pytest.mark.parametrize("side", ["left", "right", "top", "bottom"])
def test_staircase_offsets_names_ids_and_landings_on_each_side(side: str) -> None:
    # Low-level pitch arithmetic only; this is not visible staircase acceptance.
    anchors = {
        "left": [(1., 80.), (1., 60.), (1., 40.)],
        "right": [(199., 80.), (199., 60.), (199., 40.)],
        "top": [(40., 99.), (90., 99.), (140., 99.)],
        "bottom": [(40., 1.), (90., 1.), (140., 1.)],
    }
    rows = tuple(_callout(str(i), "water_closet", anchor)
                 for i, anchor in enumerate(anchors[side]))
    options = dict(viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
                   vertical_rail_width_mm=46., top_annotation_band_height_mm=40.,
                   bottom_annotation_band_height_mm=50.,
                   measured_label_widths_mm={r.source_id: 20. for r in rows},
                   side_travel_costs_mm={r.source_id: {s: 0. if s == side else float("inf")
                                          for s in anchors} for r in rows})
    placed = layout_sanitary_paper_callouts(rows, staircase_step_mm=0.75, **options)
    assert {p.side for p in placed} == {side}
    axis = 0 if side in {"left", "right"} else 1
    coordinates = [p.primary_position[axis] for p in placed]
    assert len(set(coordinates)) == 3  # Aligned names must fail even with bent leaders.
    assert all(abs(b-a) == pytest.approx(0.75) for a, b in zip(coordinates, coordinates[1:]))
    assert all(p.secondary_position[axis] == pytest.approx(p.primary_position[axis])
               if axis == 0 else p.primary_position[1]-p.secondary_position[1] == pytest.approx(3. if side == "bottom" else 3.5)
               for p in placed)
    assert len({p.leader_points[-1][axis] for p in placed}) == 3
    assert all(p.leader_points[0] == p.callout.anchor for p in placed)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(rows)), staircase_step_mm=0.75, **options)


@pytest.mark.parametrize("step", [-1., 0.2, float("nan"), float("inf"), True])
def test_staircase_rejects_invalid_or_unreadable_track_pitch(step: float) -> None:
    with pytest.raises(ValueError, match="staircase step"):
        layout_sanitary_paper_callouts((_callout("a", "wc", (1., 50.)),),
            viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
            vertical_rail_width_mm=46., top_annotation_band_height_mm=40.,
            bottom_annotation_band_height_mm=50., staircase_step_mm=step)


def test_staircase_fails_closed_when_measured_name_plus_offsets_exceed_rail() -> None:
    rows = tuple(_callout(str(i), "wc", (1., 80.-20*i)) for i in range(3))
    with pytest.raises(ValueError, match="no collision-free paper-space callout rail"):
        layout_sanitary_paper_callouts(rows, viewport_bounds=(0., 0., 200., 100.),
            rail_gutter_mm=7., vertical_rail_width_mm=30.,
            top_annotation_band_height_mm=0., bottom_annotation_band_height_mm=0.,
            measured_label_widths_mm={r.source_id: 22. for r in rows}, staircase_step_mm=0.75,
            side_travel_costs_mm={r.source_id: {s: 0. if s == "left" else float("inf")
                for s in ("left", "right", "top", "bottom")} for r in rows})


def test_staircase_admission_tries_other_side_before_overflowing_nearest_rail() -> None:
    rows = tuple(_callout(str(i), "wc", (1., 80.-20*i)) for i in range(3))
    placements = layout_sanitary_paper_callouts(rows, viewport_bounds=(0., 0., 200., 100.),
        rail_gutter_mm=7., vertical_rail_width_mm=30.,
        top_annotation_band_height_mm=0., bottom_annotation_band_height_mm=0.,
        measured_label_widths_mm={r.source_id: 22. for r in rows}, staircase_step_mm=0.75,
        side_travel_costs_mm={r.source_id: {"left": 0., "right": 1.,
            "top": float("inf"), "bottom": float("inf")} for r in rows})
    assert [p.side for p in placements] == ["left", "left", "right"]
    assert {p.callout.source_id for p in placements} == {r.source_id for r in rows}
    assert all(p.leader_points[0] == p.callout.anchor for p in placements)


def test_staircase_splits_horizontal_bank_by_measured_band_height_with_visible_group_gap() -> None:
    rows = tuple(_callout(str(i), "wc", (100., 99.)) for i in range(4))
    options = dict(viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
        vertical_rail_width_mm=46., top_annotation_band_height_mm=14.,
        bottom_annotation_band_height_mm=0., staircase_step_mm=0.5,
        measured_label_widths_mm={r.source_id: 20. for r in rows},
        allow_horizontal_reflow=True, horizontal_label_gap_mm=8.,
        side_travel_costs_mm={r.source_id: {s: 0. if s == "top" else float("inf")
            for s in ("left", "right", "top", "bottom")} for r in rows})
    placements = layout_sanitary_paper_callouts(rows, **options)
    assert {p.side for p in placements} == {"top"}
    xs, ys = zip(*(p.primary_position for p in placements))
    assert [y-ys[0] for y in ys] == pytest.approx([0., .5, 0., .5])
    assert [b-a for a, b in zip(xs, xs[1:])] == pytest.approx([28., 31., 28.])
    assert placements == layout_sanitary_paper_callouts(tuple(reversed(rows)), **options)
    assert all(p.primary_position[1]+3. <= 114. for p in placements)
    assert all(p.leader_points[0] == p.callout.anchor for p in placements)
    with pytest.raises(ValueError, match="no collision-free paper-space callout rail"):
        layout_sanitary_paper_callouts(rows, **{**options, "top_annotation_band_height_mm": 13.5})


def test_layout_uses_all_four_sides_when_source_positions_allow_it() -> None:
    placements = layout_sanitary_paper_callouts(
        (
            _callout("WC-01", "water_closet", (12.0, 50.0)),
            _callout("LAV-01", "lavatory", (188.0, 50.0)),
            _callout("SHR-01", "shower", (100.0, 98.0)),
            _callout("FD-01", "floor_drain", (100.0, 2.0)),
        ),
        viewport_bounds=(0.0, 0.0, 200.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        bottom_annotation_band_height_mm=32.0,
    )

    assert {placement.side for placement in placements} == {
        "left", "right", "top", "bottom"
    }
    assert {
        placement.callout.display_name for placement in placements
    } == {"Water closet", "Wash basin", "Shower", "Floor drain"}
    assert all(
        placement.leader_points[0] == placement.callout.anchor
        for placement in placements
    )


def test_boundary_near_power_target_keeps_near_rail_before_distant_target() -> None:
    callouts = (
        SanitaryPaperCallout("early-x", "C-01", "device", (10., 80.), "Wide source name"),
        SanitaryPaperCallout("near-top", "C-02", "device", (70., 99.), "Wide source name"),
    )
    options = dict(viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=7.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                   bottom_annotation_band_height_mm=32., measured_label_widths_mm={row.source_id: 60. for row in callouts},
                   allow_horizontal_reflow=True)
    baseline = layout_sanitary_paper_callouts(callouts, **options)
    assert next(row.side for row in baseline if row.callout.source_id == "near-top") == "bottom"
    placed = layout_sanitary_paper_callouts(callouts, **options, prioritize_nearest_boundary=True)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options,
                                                   prioritize_nearest_boundary=True)
    assert {row.callout.source_id: row.side for row in placed} == {"early-x": "bottom", "near-top": "top"}
    assert {row.callout for row in placed} == set(callouts)
    for row in placed:
        assert row.leader_points[0] == row.callout.anchor
        assert 7. <= row.primary_position[0] - 30. < row.primary_position[0] + 30. <= 93.


def test_joint_conflict_reflows_only_presentation_without_source_or_font_changes() -> None:
    from app.services.generators.sanitary_annotation_layout import reflow_conflicted_paper_callouts

    callouts = tuple(SanitaryPaperCallout(identity, identity, "device", anchor, "Outlet")
                     for identity, anchor in (("switch", (40., 10.)), ("outlet", (60., 12.))))
    costs = {row.source_id: {"left": 45., "right": 65., "top": 90., "bottom": 15.}
             for row in callouts}
    options = dict(viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=5.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                   bottom_annotation_band_height_mm=32., measured_label_widths_mm={r.source_id: 20. for r in callouts},
                   allow_horizontal_reflow=True, horizontal_label_gap_mm=8., prioritize_nearest_boundary=True)

    def relayout(values):
        return layout_sanitary_paper_callouts(callouts, side_travel_costs_mm=values, **options)

    before = relayout(costs)
    assert {row.side for row in before} == {"bottom"}
    result = reflow_conflicted_paper_callouts(before, costs, ("switch", "outlet"), relayout=relayout)
    assert result is not None
    assert {row.callout for row in result.placements} == set(callouts)
    assert next(row.side for row in result.placements if row.callout.source_id == "switch") == "left"
    assert result.side_travel_costs_mm["switch"]["bottom"] == math.inf
    assert result.side_travel_costs_mm["outlet"] == costs["outlet"]
    assert all(row.leader_points[0] == row.callout.anchor for row in result.placements)
    assert costs["switch"]["bottom"] == 15., "Feedback must not mutate source travel inputs"
    assert result == reflow_conflicted_paper_callouts(tuple(reversed(before)), costs,
                                                    ("switch", "outlet"), relayout=relayout)
    with pytest.raises(ValueError, match="unknown.*source"):
        reflow_conflicted_paper_callouts(before, costs, ("other-run-device",), relayout=relayout)


def test_joint_conflict_reflow_keeps_inconclusive_and_invalid_layout_errors_explicit() -> None:
    from app.services.generators.sanitary_annotation_layout import reflow_conflicted_paper_callouts

    callout = _callout("fixed", "device", (50., 10.))
    options = dict(viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=5.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.)
    costs = {"fixed": {side: 10. if side == "bottom" else math.inf
                       for side in ("left", "right", "top", "bottom")}}
    before = layout_sanitary_paper_callouts((callout,), side_travel_costs_mm=costs, **options)
    assert reflow_conflicted_paper_callouts(before, costs, ("fixed",), relayout=lambda values: before) is None
    usable = {"fixed": {**costs["fixed"], "left": 50.}}
    with pytest.raises(ValueError, match="changed.*source"):
        reflow_conflicted_paper_callouts(before, usable, ("fixed",), relayout=lambda values: ())


def test_candidate_conflict_matrix_matches_independent_closed_ink_geometry(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    candidates = (
        (((0., 0.), (10., 0.)), ((0., 10.), (10., 10.))),
        (((5., -5.), (5., 5.)), ((11., 0.), (11., 5.)),
         ((math.nextafter(11., math.inf), 0.), (math.nextafter(11., math.inf), 5.))),
        (((2., 20.), (2., 25.)), ((0., 0.),)),
    )
    original, calls = routing._route_bounds, []

    def bounds(points):
        calls.append(points)
        return original(points)

    monkeypatch.setattr(routing, "_route_bounds", bounds)
    actual = routing._candidate_route_conflicts(candidates, 1.)
    assert len(calls) == sum(map(len, candidates)), "Pair checking reconstructs route segments repeatedly"
    expected = {}
    for left, routes in enumerate(candidates):
        for option, path in enumerate(routes):
            for right, others in enumerate(candidates):
                if left == right:
                    continue
                mask = 0
                for other, other_path in enumerate(others):
                    collision = any(not (max(a[0], b[0]) < min(c[0], d[0])-1.
                        or min(a[0], b[0]) > max(c[0], d[0])+1.
                        or max(a[1], b[1]) < min(c[1], d[1])-1.
                        or min(a[1], b[1]) > max(c[1], d[1])+1.)
                        for a, b in zip(path, path[1:]) if math.dist(a, b) > .01
                        for c, d in zip(other_path, other_path[1:]) if math.dist(c, d) > .01)
                    if collision:
                        mask |= 1 << other
                expected[left, option, right] = mask
    assert actual == expected
    assert actual[0, 0, 1] & 2 and not actual[0, 0, 1] & 4, "Exact1mm contact differs from nextafter clearance"


@pytest.mark.parametrize("allow_crossings", (False, True))
def test_candidate_conflict_preparation_cannot_bypass_expired_sheet_budget(monkeypatch, allow_crossings) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    budget = routing.AnnotationSearchBudget(timeout_seconds=.5)
    monkeypatch.setattr(routing, "monotonic", lambda: budget._started+1.)
    with pytest.raises(routing.AnnotationSheetBudgetExceeded, match="candidate_conflicts"):
        routing._candidate_route_conflicts(((((0., 0.), (10., 0.)),),), 1., search_budget=budget,
                                           allow_leader_crossings=allow_crossings)


def test_approved_crossing_conflicts_index_only_near_parallel_lanes(monkeypatch):
    import app.services.generators.orthogonal_annotation_route as routing

    candidates = tuple(tuple(((base,base), (base,1000-base), (1000-base,1000-base),
                              (1000-base,base), (1100-base,base))
                             for base in (10+group*3+option*.1 for option in range(3)))
                       for group in range(32))
    original = routing._shared_leader_trunk
    calls = []

    def exact(a, b, tolerance):
        calls.append((a,b))
        return original(a,b,tolerance)

    monkeypatch.setattr(routing, "_shared_leader_trunk", exact)
    masks = routing._candidate_route_conflicts(candidates, 1., allow_leader_crossings=True,
                                               leader_trunk_tolerance_mm=.5)
    assert not any(masks.values())
    assert len(calls) <= 2*sum(map(len,candidates)), "Exact trunk checks still scan distant/perpendicular lanes"


@pytest.mark.parametrize("invocations", (1,2))
def test_joint_preferred_rejection_is_not_validated_twice_before_same_path_search(monkeypatch, invocations):
    import app.services.generators.orthogonal_annotation_route as routing

    path = ((10.,10.), (90.,10.))
    request = routing.AnnotationRouteRequest("blocked-hint", (path[0],), path[-1],
        ((40.,5.,60.,15.),), preferred_routes=(path,))
    original = routing._route_is_simple
    calls = []

    def measured(points):
        calls.append(points)
        return original(points)

    monkeypatch.setattr(routing, "_route_is_simple", measured)
    # Unit control isolates repeated preferred validation, not export evidence.
    monkeypatch.setattr(routing, "route_orthogonal_annotation", lambda *a, **kw: None)
    for _ in range(invocations):
        with pytest.raises(ValueError, match="blocked-hint.*no clear static leader"):
            routing.route_orthogonal_annotations((request,), bounds=(0.,0.,100.,100.),
                                                 repair_future_conflicts=True)
    assert calls == [path]*invocations, "The identical rejected hint was scanned twice before one path search"


@pytest.mark.parametrize("tolerance", (.01, .25, .5))
@pytest.mark.parametrize("rotation", (0,90))
def test_parallel_conflict_index_matches_independent_all_pairs_with_float_boundaries(tolerance, rotation):
    import random
    import app.services.generators.orthogonal_annotation_route as routing

    rng = random.Random(281016)
    groups = []
    for owner in range(14):
        paths = []
        for option in range(3):
            x, y = rng.randrange(12)/2, rng.randrange(12)/2
            boundary = math.nextafter(tolerance-1e-9, math.inf if option else -math.inf)
            path = ((x,y), (x+4.,y), (x+4.,y+boundary), (x+8.,y+boundary))
            paths.append(path if rotation == 0 else tuple((-b,a) for a,b in path))
        groups.append(tuple(paths))
    candidates = tuple(groups)
    actual = routing._candidate_route_conflicts(candidates,1., allow_leader_crossings=True,
                                                leader_trunk_tolerance_mm=tolerance)

    def overlap(path, other):
        for a,b in zip(path,path[1:]):
            for c,d in zip(other,other[1:]):
                if math.dist(a,b) <= .01 or math.dist(c,d) <= .01:
                    continue
                horizontal = a[1] == b[1] and c[1] == d[1]
                vertical = a[0] == b[0] and c[0] == d[0]
                if not (horizontal or vertical):
                    continue
                axis = 0 if horizontal else 1
                if (abs(a[1-axis]-c[1-axis]) < tolerance-1e-9 and
                        min(max(a[axis],b[axis]),max(c[axis],d[axis]))-
                        max(min(a[axis],b[axis]),min(c[axis],d[axis])) > min(tolerance,.01)):
                    return True
        return False

    expected = {(left,option,right): sum(1<<other for other, other_path in enumerate(others)
                                         if overlap(path,other_path))
                for left,paths in enumerate(candidates) for option,path in enumerate(paths)
                for right,others in enumerate(candidates) if left != right}
    assert actual == expected


@pytest.mark.parametrize("allow_crossings", (False, True))
@pytest.mark.parametrize("mutation", (None, "wrong_anchor", "wrong_landing", "diagonal", "outside", "fixed_circle"))
def test_complete_joint_output_validates_actual_source_geometry_not_only_selected_indices(monkeypatch, mutation, allow_crossings) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    first = ((10., 10.), (10., 20.), (86., 20.), (86., 10.), (90., 10.))
    other = ((10., 10.), (10., 30.), (86., 30.), (86., 10.), (90., 10.))
    circle = routing.CircularAnnotationObstacle((50., 10.), 2.)
    row = AnnotationRouteRequest("actual-device", (first[0],), first[-1], (), first[-2], (first, other), (circle,))
    changed = {
        "wrong_anchor": ((11., 10.), *first[1:]),
        "wrong_landing": (*first[:-1], (91., 10.)),
        "diagonal": (first[0], (86., 20.), (86., 10.), (90., 10.)),
        "outside": (first[0], (10., 101.), (86., 101.), (86., 10.), (90., 10.)),
        "fixed_circle": (first[0], (86., 10.), (90., 10.)),
    }

    def corrupt_selection(*args, **kwargs):
        return routing._RouteSelection({0: changed.get(mutation, first)}, (), 1)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", corrupt_selection)
    if mutation is None:
        assert routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.), repair_future_conflicts=True,
                                                     allow_leader_crossings=allow_crossings) == {
            row.source_id: first,
        }
    else:
        with pytest.raises(ValueError, match="actual-device.*final source geometry"):
            routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.), repair_future_conflicts=True,
                                                 allow_leader_crossings=allow_crossings)


def test_approved_annotation_crossing_keeps_source_targets_and_rejects_shared_trunk() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    horizontal = ((0., 20.), (36., 20.), (40., 20.))
    vertical = ((20., 0.), (20., 36.), (20., 40.))
    rows = tuple(AnnotationRouteRequest(identity, (path[0],), path[-1], (), path[-2], (path,))
                 for identity, path in (("horizontal-note", horizontal), ("vertical-note", vertical)))
    before = rows
    result = routing.route_orthogonal_annotations(rows, bounds=(0., 0., 40., 40.),
        repair_future_conflicts=True, allow_leader_crossings=True, max_plan_attempts=1)
    assert result == {"horizontal-note": horizontal, "vertical-note": vertical} and rows == before
    candidates = ((horizontal,), (vertical, ((10., 20.), (30., 20.))))
    masks = routing._candidate_route_conflicts(candidates, 1., allow_leader_crossings=True)
    assert masks[0, 0, 1] == 2 and masks[1, 0, 0] == 0 and masks[1, 1, 0] == 1
    assert routing._candidate_route_conflicts(candidates, 1.)[0, 0, 1] == 3
    with pytest.raises(ValueError, match="Invalid.*crossing"):
        routing.route_orthogonal_annotations(rows, bounds=(0., 0., 40., 40.), allow_leader_crossings=1)


@pytest.mark.parametrize("rotation", (0, 90))
def test_approved_crossing_cannot_merge_the_actual_e201_near_parallel_ink(rotation) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    first = ((221.08585423615745, 184.83112417521184), (366.5, 184.83112417521184))
    second = ((207.96085423615745, 184.82330095063375), (305.73942701227827, 184.82330095063375))
    def rotate(path):
        return path if rotation == 0 else tuple((-y, x) for x, y in path)
    masks = routing._candidate_route_conflicts(((rotate(first),), (rotate(second),)),
                                               1., allow_leader_crossings=True)
    assert masks[0, 0, 1] == masks[1, 0, 0] == 1, "Separate floating points still print as one ambiguous trunk"


@pytest.mark.parametrize("rotation", (0, 90))
def test_parallel_spacing_rejects_short_shared_spans_but_keeps_boundary_and_crossing(rotation):
    import app.services.generators.orthogonal_annotation_route as routing

    def rotate(path):
        return path if rotation == 0 else tuple((-y, x) for x, y in path)
    first = ((0., 10.), (.2, 10.))
    near = ((.1, 10.4), (.3, 10.4))
    boundary = ((.1, 10.5), (.3, 10.5))
    crossing = ((.15, 9.), (.15, 11.))
    masks = routing._candidate_route_conflicts(
        ((rotate(first),), (rotate(near), rotate(boundary), rotate(crossing))),
        1., allow_leader_crossings=True, leader_trunk_tolerance_mm=.5)
    assert masks[0, 0, 1] == 1  # Only near-parallel ink fails; point crossing is allowed.


@pytest.mark.parametrize("tolerance", (.01, .02))
@pytest.mark.parametrize("corrupt_selection", (False, True))
def test_approved_joint_routes_use_the_native_trunk_tolerance_not_a_point_epsilon(monkeypatch, tolerance, corrupt_selection):
    import app.services.generators.orthogonal_annotation_route as routing

    first = ((0., 10.), (100., 10.))
    near = ((0., 10.+tolerance*.75), (100., 10.+tolerance*.75))
    clear = (near[0], (0., 30.), (100., 30.), near[-1])
    rows = (AnnotationRouteRequest("first", (first[0],), first[-1], (), preferred_routes=(first,)),
            AnnotationRouteRequest("second", (near[0],), near[-1], (), preferred_routes=(near, clear)))
    before = rows
    if corrupt_selection:
        monkeypatch.setattr(routing, "_select_nonintersecting_routes",
                            lambda *args, **kwargs: routing._RouteSelection({0: first, 1: near}, (), 1))
        with pytest.raises(ValueError, match="final leader clearance"):
            routing.route_orthogonal_annotations(rows, bounds=(0., 0., 100., 100.),
                repair_future_conflicts=True, allow_leader_crossings=True, leader_trunk_tolerance_mm=tolerance)
    else:
        result = routing.route_orthogonal_annotations(rows, bounds=(0., 0., 100., 100.),
            repair_future_conflicts=True, allow_leader_crossings=True, leader_trunk_tolerance_mm=tolerance)
        assert result == {"first": first, "second": clear}
    assert rows == before


@pytest.mark.parametrize("bad", (True, 0., -1., math.nan, math.inf))
def test_joint_trunk_tolerance_cannot_disable_ink_validation(bad):
    with pytest.raises(ValueError, match="trunk tolerance"):
        route_orthogonal_annotations((), bounds=(0., 0., 100., 100.), leader_trunk_tolerance_mm=bad)


@pytest.mark.parametrize("shared_trunk", (False, True))
def test_approved_crossing_fallback_does_not_restore_strict_interleader_fences(monkeypatch, shared_trunk):
    import app.services.generators.orthogonal_annotation_route as routing

    first = AnnotationRouteRequest("horizontal", ((10., 50.),), (90., 50.), ())
    other = (AnnotationRouteRequest("parallel", ((20., 50.),), (80., 50.), ()) if shared_trunk else
             AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()))
    # Exhausting a candidate domain does not revoke the approved crossing policy.
    monkeypatch.setattr(routing, "_select_nonintersecting_routes",
                        lambda *args, **kwargs: routing._RouteSelection(None, (), 0))
    rows = (first, other)
    result = routing.route_orthogonal_annotations(rows, bounds=(0., 0., 100., 100.),
        repair_future_conflicts=True, allow_leader_crossings=True, max_plan_attempts=2)
    assert set(result) == {r.source_id for r in rows}
    for r in rows:
        assert result[r.source_id][0] in r.anchors and result[r.source_id][-1] == r.landing
    if shared_trunk:
        for a, b in zip(result[first.source_id], result[first.source_id][1:]):
            for c, d in zip(result[other.source_id], result[other.source_id][1:]):
                assert not (a[1] == b[1] == c[1] == d[1]
                    and min(max(a[0], b[0]), max(c[0], d[0])) > max(min(a[0], b[0]), min(c[0], d[0])))
    else:
        assert result == {"horizontal": ((10., 50.), (90., 50.)),
                          "vertical": ((50., 10.), (50., 90.))}


def test_greedy_joint_output_cannot_accept_one_directional_float_clearance() -> None:
    right = ((1.1, 0.), (1.1, 10.))
    left = ((.1, 0.), (.1, 10.))
    rows = (AnnotationRouteRequest("right", (right[0],), right[-1], (), preferred_routes=(right,)),
            AnnotationRouteRequest("left", (left[0],), left[-1], (), preferred_routes=(left,)))
    with pytest.raises(ValueError, match="final leader clearance"):
        route_orthogonal_annotations(rows, bounds=(-10., -10., 10., 20.))


def test_candidate_conflicts_require_both_directional_float_clearance_checks() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    # Float subtraction says0.1 <1.1-1, while reverse addition says1.1 ==0.1+1.
    # Every emitted leader must clear every other leader in BOTH directions.
    candidates = ((((.1, 0.), (.1, 5.)),),
                  (((1.1, 0.), (1.1, 5.)),
                   ((math.nextafter(1.1, math.inf), 0.), (math.nextafter(1.1, math.inf), 5.))))
    masks = routing._candidate_route_conflicts(candidates, 1.)
    assert masks[0, 0, 1] == 1 and masks[1, 0, 0] == 1
    assert masks[1, 1, 0] == 0, "Do not round away a genuinely clear representable corridor"


def test_joint_exhaustion_carries_structured_conflicts_not_parsed_message() -> None:
    from app.services.generators.orthogonal_annotation_route import AnnotationJointPlanningExceeded

    rows = (AnnotationRouteRequest("horizontal", ((0., 50.),), (100., 50.), ()),
            AnnotationRouteRequest("vertical", ((50., 0.),), (50., 100.), ()))
    with pytest.raises(AnnotationJointPlanningExceeded) as caught:
        route_orthogonal_annotations(rows, bounds=(0., 0., 100., 100.), max_plan_attempts=1)
    assert caught.value.attempts_used == 1
    assert caught.value.source_id == "vertical"
    assert ("vertical", ("horizontal",)) in caught.value.conflicts
    assert caught.value.feedback_source_ids == ("horizontal", "vertical")
    repeated = AnnotationJointPlanningExceeded("cut", source_id="last", attempts_used=5,
        conflicts=(("a", ("shared", "one")), ("a", ("one",)), ("b", ("shared",)), ("c", ("shared",))))
    assert repeated.feedback_source_ids[0] == "shared", "Repeated single-victim retries must not outweigh a multi-source fence"


def test_power_rail_choice_uses_clear_travel_cost_not_euclidean_nearness() -> None:
    row = _callout("near-left-behind-ink", "device", (10.0, 75.0))
    options = dict(viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                   bottom_annotation_band_height_mm=32., measured_label_widths_mm={row.source_id: 24.},
                   allow_horizontal_reflow=True, prioritize_nearest_boundary=True)
    assert layout_sanitary_paper_callouts([row], **options)[0].side == "left"
    costs = {row.source_id: {"left": 150., "right": 190., "top": 30., "bottom": 80.}}
    placed = layout_sanitary_paper_callouts([row], **options, side_travel_costs_mm=costs)[0]
    assert placed.side == "top"
    assert placed.callout == row and placed.leader_points[0] == row.anchor
    assert placed.primary_position[1] > 100.


@pytest.mark.parametrize("rail", ("top", "bottom"))
@pytest.mark.parametrize("measured_width", (None, 21.671801741460147), ids=("installed-font", "hosted-witness"))
def test_power_rail_packing_preserves_nearer_clear_boundary(rail: str, measured_width: float | None) -> None:
    from ezdxf.fonts import fonts

    ys = (90., 88.) if rail == "top" else (10., 12.)
    callouts = tuple(SanitaryPaperCallout(identity, "", "device", (30., y), "SW-C-01-3")
                     for identity, y in zip(("near", "later"), ys, strict=True))
    width = (fonts.make_font("Arial.ttf", 3.).text_width("SW-C-01-3") + 2.
             if measured_width is None else measured_width)
    options = dict(viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=5.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                   bottom_annotation_band_height_mm=32., measured_label_widths_mm={r.source_id: width for r in callouts},
                   horizontal_label_gap_mm=8., allow_horizontal_reflow=True, prioritize_nearest_boundary=True)
    # Packing must not override the nearest usable boundary. The joint route
    # gate proves feasibility; a text displacement score cannot replace it.
    costs = {r.source_id: {"left": 33., "right": 73., "top": 103.-r.anchor[1],
                          "bottom": r.anchor[1]+3.} for r in callouts}
    baseline = layout_sanitary_paper_callouts(callouts, **options)
    assert {r.side for r in baseline} == {rail}, "Legacy policy must retain its original admission"
    placed = layout_sanitary_paper_callouts(callouts, **options, side_travel_costs_mm=costs)
    assert {r.callout.source_id: r.side for r in placed} == {"near": rail, "later": rail}
    near = next(r for r in placed if r.callout.source_id == "near")
    later = next(r for r in placed if r.callout.source_id == "later")
    assert abs(later.primary_position[0] - near.primary_position[0]) >= width + 8., "Keep the measured glyph and landing reservation"
    assert placed == baseline, "No static obstacle changes the nearest clear side or geometric tie order"
    assert {r.callout for r in placed} == set(callouts)
    assert all(r.leader_points[0] == r.callout.anchor for r in placed)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options,
                                                   side_travel_costs_mm=costs)


@pytest.mark.parametrize("bad", (
    {}, {"x": {"left": 1., "right": 1., "top": 1., "bottom": 1.}},
    {"a": {"left": 1.}},
    {"a": {"left": -1., "right": 1., "top": 1., "bottom": 1.}},
    {"a": {"left": math.nan, "right": 1., "top": 1., "bottom": 1.}},
    {"a": {"left": True, "right": 1., "top": 1., "bottom": 1.}},
    {"a": {"left": math.inf, "right": math.inf, "top": math.inf, "bottom": math.inf}},
))
def test_power_rail_choice_rejects_unbound_or_invalid_travel_costs(bad: dict) -> None:
    with pytest.raises(ValueError, match="travel cost"):
        layout_sanitary_paper_callouts([_callout("a", "device", (50., 50.))],
            viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
            vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
            bottom_annotation_band_height_mm=32., side_travel_costs_mm=bad)


@pytest.mark.parametrize("equal_y", (False, True))
def test_power_vertical_rail_ties_preserve_mirrored_source_order(equal_y: bool) -> None:
    original = [SanitaryPaperCallout(identity, identity, "device", (x, 50. if equal_y else y),
                                   display_name_override="Outlet")
                for identity, x, y in (("near", 20., 51.), ("middle", 30., 50.), ("far", 40., 49.))]
    options = dict(viewport_bounds=(0., 0., 200., 100.), rail_gutter_mm=7.,
                   vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                   bottom_annotation_band_height_mm=32., follow_anchor_y=True,
                   measured_label_widths_mm={r.source_id: 25. for r in original},
                   allow_horizontal_reflow=True, prioritize_nearest_boundary=True)
    def placed(rows, side):
        costs = {r.source_id: {s: 10. if s == side else math.inf
                              for s in ("left", "right", "top", "bottom")} for r in rows}
        return {r.callout.source_id: r for r in layout_sanitary_paper_callouts(
            rows, side_travel_costs_mm=costs, **options)}
    left = placed(original, "left")
    mirrored = [SanitaryPaperCallout(r.source_id, r.display_id, r.fixture_type,
                                   (200.-r.anchor[0], r.anchor[1]), display_name_override="Outlet")
                for r in reversed(original)]
    right = placed(mirrored, "right")
    assert {key: r.primary_position[1] for key, r in left.items()} == {
        key: r.primary_position[1] for key, r in right.items()
    }, "Equal-Y power sources change their ordered label topology after left/right reflection"
    expected = ("far", "middle", "near") if equal_y else ("near", "middle", "far")
    assert sorted(left, key=lambda key: -left[key].primary_position[1]) == list(expected)
    assert left == placed(list(reversed(original)), "left")
    assert all(left[r.source_id].callout.anchor == r.anchor for r in original)
    # Legacy sanitary placement retains its prior ordering until opted into power policy.
    legacy = layout_sanitary_paper_callouts(original, **{**options, "prioritize_nearest_boundary": False})
    left_legacy = sorted((r for r in legacy if r.side == "left"), key=lambda r: -r.primary_position[1])
    assert [r.callout.source_id for r in left_legacy] == ["near", "middle", "far"]


@pytest.mark.parametrize("angle", (0, 90))
def test_power_rail_travel_measures_fixed_ink_detour_and_rotation(angle: int) -> None:
    from app.services.generators.orthogonal_annotation_route import measure_annotation_rail_travel

    def rotate(point: tuple[float, float]) -> tuple[float, float]:
        return point if angle == 0 else (200. - point[1], point[0])

    anchor = rotate((10., 180.))
    corners = [rotate((x, y)) for x in (2., 6.) for y in (0., 190.)]
    obstacle = (min(p[0] for p in corners), min(p[1] for p in corners),
                max(p[0] for p in corners), max(p[1] for p in corners))
    kwargs = dict(viewport_bounds=(0., 0., 200., 200.), bounds=(-5.5, -31., 205.5, 219.))
    clear = measure_annotation_rail_travel((anchor,), obstacles=(), **kwargs)
    measured = measure_annotation_rail_travel((anchor,), obstacles=(obstacle,), **kwargs)
    near, better = ("left", "top") if angle == 0 else ("bottom", "left")
    assert clear[near] == pytest.approx(13.)
    assert clear[better] == pytest.approx(23.)
    assert measured[near] > measured[better] == pytest.approx(23.)
    assert measured == measure_annotation_rail_travel((anchor,), obstacles=(obstacle,), **kwargs)
    assert set(measured) == {"left", "right", "top", "bottom"}
    assert anchor == rotate((10., 180.)) and all(cost >= 0 for cost in measured.values())


def test_power_rail_travel_preserves_real_circles_and_inconclusive_search(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.generators import orthogonal_annotation_route as router

    kwargs = dict(viewport_bounds=(0., 0., 200., 200.), bounds=(-5.5, -31., 205.5, 219.), obstacles=())
    clear = router.measure_annotation_rail_travel(((10., 180.),), **kwargs)
    circle = router.CircularAnnotationObstacle((4., 180.), 2.)
    measured = router.measure_annotation_rail_travel(((10., 180.),), circular_obstacles=(circle,), **kwargs)
    assert measured["left"] > clear["left"]
    assert measured["top"] == clear["top"]

    def inconclusive(*args: object, **options: object) -> None:
        raise router.AnnotationRoutingBudgetExceeded("bounded static rail probe")

    monkeypatch.setattr(router, "route_orthogonal_annotation", inconclusive)
    with pytest.raises(router.AnnotationRoutingBudgetExceeded, match="bounded static rail probe"):
        router.measure_annotation_rail_travel(((10., 180.),), **kwargs)


@pytest.mark.parametrize("angle", (0, 90))
@pytest.mark.parametrize("obstructed", (False, True))
def test_power_paper_caller_uses_actual_ink_costs_without_changing_source(angle: int, obstructed: bool) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import (
        _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts, _xdata_value,
    )

    def rotate(point: tuple[float, float]) -> tuple[float, float]:
        return point if angle == 0 else (200. - point[1], point[0])

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("ACTUAL-INK", dxfattribs={"font": "Arial.ttf"})
    document.layers.new("E-TEXT", dxfattribs={"lineweight": 13})
    document.blocks.new("REAL-TARGET").add_circle((0., 0.), 2.)
    source_anchor = rotate((14., 185.))
    tags = ((1000, "DEVICE"), (1000, "device_id=source-device"), (1000, "cad_sheet_id=E-201"))
    target = document.modelspace().add_blockref("REAL-TARGET", source_anchor)
    target.set_xdata("SCAFFOLD", tags)
    fixed = None
    if obstructed:
        fixed = document.modelspace().add_text("W" * 60, dxfattribs={
            "height": 3., "style": "ACTUAL-INK", "insert": rotate((3., 0.)), "rotation": 90. + angle,
        })
        fixed.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=E-201")])
    source_state = (tuple(target.dxf.insert), list(target.get_xdata("SCAFFOLD")),
                    (fixed.dxf.text, tuple(fixed.dxf.insert), fixed.dxf.height, fixed.dxf.rotation) if fixed else None)
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
                                 view_center_point=(100., 100.), view_height=200.)
    policy = CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                               bottom_annotation_band_height_mm=32.)
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:1",
                             viewport_policy=policy)
    _draw_rcp_room_paper_callouts(paper, sheet, (), viewport, (
        _PowerDevicePaperCallout("source-device", "Receptacle", "C-01", source_anchor, tags),
    ))
    assert source_state == (tuple(target.dxf.insert), list(target.get_xdata("SCAFFOLD")),
                           (fixed.dxf.text, tuple(fixed.dxf.insert), fixed.dxf.height, fixed.dxf.rotation) if fixed else None)
    labels = list(paper.query("TEXT"))
    assert sorted((label.dxf.text, label.dxf.height) for label in labels) == [("C-01", 2.5), ("Receptacle", 3.)]
    expected = (("top" if obstructed else "left") if angle == 0 else ("left" if obstructed else "bottom"))
    assert {_xdata_value(label, "callout_side") for label in labels} == {expected}
    assert viewport.get_scale() == pytest.approx(1.)
    leader, = paper.query("LWPOLYLINE")
    points = tuple(leader.get_points("xy"))
    assert points[0] == source_anchor
    assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(points, points[1:]))
    glyph_bounds = [bbox.extents((label,), fast=False) for label in labels]
    if fixed:
        glyph_bounds.append(bbox.extents((fixed,), fast=False))
    # Independent ink/segment predicate reads generated entities, not side-cost metadata.
    for a, b in zip(points, points[1:]):
        if math.dist(a, b) <= .01:
            continue
        for bound in glyph_bounds:
            assert (max(a[0], b[0]) < bound.extmin.x - 1. or min(a[0], b[0]) > bound.extmax.x + 1.
                    or max(a[1], b[1]) < bound.extmin.y - 1. or min(a[1], b[1]) > bound.extmax.y + 1.)


@pytest.mark.parametrize("angle", (0, 90))
def test_power_paper_cost_omission_is_rejected(angle: int, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.generators import discipline_dxf_package as producer

    original = producer.measure_annotation_rail_travel

    def omit_fixed_ink(anchors: object, **kwargs: object) -> dict[str, float]:
        kwargs["obstacles"] = ()
        kwargs["circular_obstacles"] = ()
        return original(anchors, **kwargs)

    monkeypatch.setattr(producer, "measure_annotation_rail_travel", omit_fixed_ink)
    with pytest.raises(AssertionError):
        test_power_paper_caller_uses_actual_ink_costs_without_changing_source(angle, True)


@pytest.mark.parametrize("source_x,source_y,side", (
    (100., 185., "top"), (100., 15., "bottom"), (15., 100., "left"), (185., 100., "right"),
))
@pytest.mark.parametrize("plotted_weight", (13, 25, 50))
def test_power_paper_horizontal_doglegs_bind_both_measured_edges(source_x, source_y, side, monkeypatch, plotted_weight) -> None:
    from app.services.generators import discipline_dxf_package as producer
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT", dxfattribs={"lineweight": plotted_weight})
    document.blocks.new("REAL-TARGET").add_circle((0., 0.), 2.)
    anchor = (source_x, source_y)
    tags = ((1000, "DEVICE"), (1000, "device_id=source-device"), (1000, "cad_sheet_id=E-201"))
    target = document.modelspace().add_blockref("REAL-TARGET", anchor)
    target.set_xdata("SCAFFOLD", tags)
    original_source = (tuple(target.dxf.insert), list(target.get_xdata("SCAFFOLD")))
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(100., 100.), size=(200., 200.),
                                 view_center_point=(100., 100.), view_height=200.)
    policy = CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                               bottom_annotation_band_height_mm=32., allow_annotation_crossings=True)
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:1",
                             viewport_policy=policy, power_annotation_mode="linked_overview")
    observed_hints, observed_requests, observed_joint_bounds, observed_spacing = [], [], [], []
    original_hint, original_router = producer.horizontal_landing_route_hints, producer.route_orthogonal_annotations

    def observe_hints(*args, **kwargs):
        result = original_hint(*args, **kwargs)
        observed_hints.append((args[1], args[2], result))
        return result

    def observe_requests(requests, **kwargs):
        observed_requests.extend(requests)
        observed_joint_bounds.append(kwargs["bounds"])
        observed_spacing.append(kwargs.get("leader_trunk_tolerance_mm"))
        return original_router(requests, **kwargs)

    monkeypatch.setattr(producer, "horizontal_landing_route_hints", observe_hints)
    monkeypatch.setattr(producer, "route_orthogonal_annotations", observe_requests)
    producer._draw_rcp_room_paper_callouts(paper, sheet, (), viewport, (
        producer._PowerDevicePaperCallout("source-device", "R-C-05-1", "C-05", anchor, tags,
                                        compact_reference=True),
    ))
    assert original_source == (tuple(target.dxf.insert), list(target.get_xdata("SCAFFOLD")))
    request, = observed_requests
    assert observed_joint_bounds == [(-44., -31., 244., 219.)]
    assert observed_spacing == [max(.5, .3+plotted_weight/100.)]
    assert len(observed_hints) == (2 if side in {"top", "bottom"} else 1), "Each admitted glyph edge needs bounded hints"
    expected_directions = {-1., 1.} if side in {"top", "bottom"} else {-1.} if side == "left" else {1.}
    assert {math.copysign(1., landing[0] - start[0]) for start, landing, _ in observed_hints} == expected_directions
    for start, landing, hints in observed_hints:
        assert 0 < len(hints) <= 4
        assert math.dist(start, landing) == pytest.approx(4.)
        assert all(path in request.preferred_routes and path[0] == anchor and path[-2:] == (start, landing)
                   for path in hints)
    labels = list(paper.query("TEXT"))
    label, = labels
    assert label.dxf.text == "R-C-05-1" and label.dxf.height == 3.
    assert producer._xdata_value(label, "callout_side") == side
    assert label.dxf.rotation == 0. and viewport.get_scale() == pytest.approx(1.)
    leader, = paper.query("LWPOLYLINE")
    points = tuple(leader.get_points("xy"))
    assert points[0] == anchor
    assert math.dist(points[-2], points[-1]) == pytest.approx(4.)
    assert any(points[-2:] == (start, landing) for start, landing, _ in observed_hints)
    ink = bbox.extents(labels, fast=False)
    for a, b in zip(points, points[1:]):
        assert a != b and (a[0] == b[0] or a[1] == b[1])
        assert (max(a[0], b[0]) < ink.extmin.x - 1. or min(a[0], b[0]) > ink.extmax.x + 1.
                or max(a[1], b[1]) < ink.extmin.y - 1. or min(a[1], b[1]) > ink.extmax.y + 1.)


@pytest.mark.parametrize("side", ("left", "right"))
@pytest.mark.parametrize("angle", (0, 90))
def test_power_tied_depth_order_survives_cardinal_rotation(side: str, angle: int) -> None:
    def rotate(point: tuple[float, float]) -> tuple[float, float]:
        return point if angle == 0 else (200. - point[1], point[0])

    far_x, near_x = ((120., 80.) if side == "left" else (80., 120.))
    callouts = (
        SanitaryPaperCallout("z-far", "C-01", "device", rotate((far_x, 100.)), "Receptacle outlet"),
        SanitaryPaperCallout("a-near", "C-02", "device", rotate((near_x, 100.)), "Receptacle outlet"),
    )
    rail = side if angle == 0 else "bottom" if side == "left" else "top"
    options = dict(viewport_bounds=(0., 0., 200., 200.), rail_gutter_mm=7.,
        vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
        bottom_annotation_band_height_mm=32., label_height_mm=3.5, label_step_mm=11.,
        follow_anchor_y=True, measured_label_widths_mm={row.source_id: 30. for row in callouts},
        allow_horizontal_reflow=True, horizontal_label_gap_mm=8., prioritize_nearest_boundary=True,
        side_travel_costs_mm={row.source_id: {key: 0. if key == rail else math.inf
            for key in ("left", "right", "top", "bottom")} for row in callouts})
    placed = layout_sanitary_paper_callouts(callouts, **options)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options)
    assert {row.callout for row in placed} == set(callouts)
    assert {row.side for row in placed} == {rail}
    # Top-to-bottom on side rails becomes left-to-right after the 90-degree
    # transform; the farther target must retain its relative label position.
    ordered = sorted(placed, key=lambda row: -row.primary_position[1] if angle == 0
                     else row.primary_position[0])
    assert [row.callout.source_id for row in ordered] == ["z-far", "a-near"]
    if angle == 90:
        assert ordered[0].primary_position[0] + 15. + 8. <= ordered[1].primary_position[0] - 15. + 1e-9
    else:
        assert ordered[0].primary_position[1] - ordered[1].primary_position[1] >= 11. - 1e-9
    assert all(row.leader_points[0] == row.callout.anchor for row in placed)


def test_measured_dense_horizontal_reflow_uses_free_band_without_source_moves() -> None:
    callouts = tuple(SanitaryPaperCallout(f"device-{index:02d}", f"SW-{index:02d}", "device",
                       (90. + index * .25, 100. + index * .5), "Switch") for index in range(36))
    widths = {row.source_id: 15. for row in callouts}
    kwargs = dict(viewport_bounds=(0., 0., 200., 200.), rail_gutter_mm=7.,
                  vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                  bottom_annotation_band_height_mm=32., label_height_mm=3.5,
                  label_step_mm=11., follow_anchor_y=True)
    placements = layout_sanitary_paper_callouts(callouts, **kwargs,
        measured_label_widths_mm=widths, allow_horizontal_reflow=True)
    assert len(placements) == len(callouts)
    assert {row.callout.source_id for row in placements} == set(widths)
    assert {row.callout.anchor for row in placements} == {row.anchor for row in callouts}
    assert placements == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **kwargs,
        measured_label_widths_mm=widths, allow_horizontal_reflow=True)
    horizontal = [row for row in placements if row.side in {"top", "bottom"}]
    assert len(horizontal) >= 4
    assert any(row.primary_position[0] != row.callout.anchor[0] for row in horizontal)
    for side in ("top", "bottom"):
        own = sorted((row for row in horizontal if row.side == side), key=lambda row: row.callout.anchor[0])
        for row in own:
            center = row.primary_position[0]
            assert 7. <= center - 7.5 < center + 7.5 <= 193.
            assert row.leader_points[0] == row.callout.anchor
            assert all(a[0] == b[0] or a[1] == b[1] for a, b in zip(row.leader_points, row.leader_points[1:]))
        for a, b in zip(own, own[1:]):
            assert a.primary_position[0] + 7.5 < b.primary_position[0] - 7.5
    with pytest.raises(ValueError, match="callout rail"):
        layout_sanitary_paper_callouts(callouts, **kwargs)


@pytest.mark.parametrize("side", ("top", "bottom"))
def test_rebalance_does_not_trade_a_free_nearest_band_for_shorter_landing_travel(side: str) -> None:
    callouts = tuple(SanitaryPaperCallout(f"switch-{index}", f"SW-{index}", "device",
        (50. + index, 197. - index * 9. if side == "top" else 3. + index * 9.), "Switch")
        for index in range(3))
    options = dict(viewport_bounds=(0., 0., 200., 200.), rail_gutter_mm=7.,
        vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
        bottom_annotation_band_height_mm=32., label_height_mm=3.5,
        label_step_mm=11., follow_anchor_y=True,
        measured_label_widths_mm={row.source_id: 20. for row in callouts},
        allow_horizontal_reflow=True, horizontal_label_gap_mm=8., prioritize_nearest_boundary=True)
    placed = layout_sanitary_paper_callouts(callouts, **options)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options)
    assert {row.side for row in placed} == {side}, "Free nearest band displaced by travel-only optimization"
    assert {row.callout for row in placed} == set(callouts)
    ordered = sorted(placed, key=lambda row: row.callout.anchor[0])
    assert all(a.primary_position[0] + 10. + 8. <= b.primary_position[0] - 10. + 1e-9
               for a, b in zip(ordered, ordered[1:]))
    assert all(row.leader_points[0] == row.callout.anchor for row in placed)


def test_actual_power_rail_admission_preserves_space_for_side_ineligible_names() -> None:
    import json
    from pathlib import Path

    data = json.loads((Path(__file__).parents[1] / "fixtures/phase28i_power_rail_admission.json").read_text())
    callouts = tuple(SanitaryPaperCallout(**{**row, "anchor": tuple(row["anchor"])})
                     for row in data["callouts"])
    options = {**data["options"], "viewport_bounds": tuple(data["options"]["viewport_bounds"])}
    placed = layout_sanitary_paper_callouts(callouts, **options)
    assert len(placed) == len(callouts) == 26
    assert {row.callout for row in placed} == set(callouts), "Captured source labels were dropped or changed"
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options)
    widths = options["measured_label_widths_mm"]
    left, bottom, right, top = options["viewport_bounds"]
    gutter = options["rail_gutter_mm"]
    for row in placed:
        assert row.leader_points[0] == row.callout.anchor
        if widths[row.callout.source_id] + gutter > options["vertical_rail_width_mm"]:
            assert row.side in {"top", "bottom"}, "A full name bleeds outside its side rail"
    for side in ("top", "bottom"):
        rows = sorted((row for row in placed if row.side == side),
                      key=lambda row: (row.callout.anchor[0],
                          -abs(row.callout.anchor[1] - (top if side == "top" else bottom)),
                          row.callout.source_id))
        for row in rows:
            half = widths[row.callout.source_id] / 2.
            assert left + gutter <= row.primary_position[0] - half + 1e-9
            assert row.primary_position[0] + half <= right - gutter + 1e-9
        assert all(a.primary_position[0] + widths[a.callout.source_id] / 2. + 8.
                   <= b.primary_position[0] - widths[b.callout.source_id] / 2. + 1e-9
                   for a, b in zip(rows, rows[1:]))
    for side in ("left", "right"):
        rows = sorted((row for row in placed if row.side == side),
                          key=lambda row: (-row.callout.anchor[1],
                              -abs(row.callout.anchor[0] - (left if side == "left" else right)),
                              row.callout.source_id))
        assert all(bottom + gutter <= row.primary_position[1] <= top - gutter for row in rows)
        assert all(a.primary_position[1] - b.primary_position[1] >= 11. - 1e-9
                   for a, b in zip(rows, rows[1:]))


def test_east_power_detail_fits_mixed_label_widths_inside_original_rails() -> None:
    import json
    from pathlib import Path

    fixture = Path(__file__).parents[1] / "fixtures/phase28i_east_power_zone_rail.json"
    capture = json.loads(fixture.read_text(encoding="utf-8"))
    assert capture["sheet_id"] == "E-201-Z06" and capture["scale"] == "1:50"
    options = capture["options"]
    callouts = tuple(SanitaryPaperCallout(**{**row, "anchor": tuple(row["anchor"])})
                     for row in options.pop("callouts"))
    assert options["vertical_rail_width_mm"] == 45.
    placed = layout_sanitary_paper_callouts(callouts, **options)
    assert len(placed) == len(callouts) == 21
    assert {row.callout for row in placed} == set(callouts)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(callouts)), **options)

    left, bottom, right, top = options["viewport_bounds"]
    rail = options["vertical_rail_width_mm"]
    gutter = options["rail_gutter_mm"]
    bank_left, bank_right = options["vertical_bank_bounds_mm"]
    for row in placed:
        x, y = row.primary_position
        width = options["measured_label_widths_mm"][row.callout.source_id]
        assert row.leader_points[0] == row.callout.anchor
        if row.side == "left":
            assert left - rail <= x - width < x <= bank_left - gutter
            assert bottom + gutter <= y <= top - gutter
        elif row.side == "right":
            assert bank_right + gutter <= x < x + width <= right + rail
            assert bottom + gutter <= y <= top - gutter
        else:
            assert left + gutter <= x - width / 2 < x + width / 2 <= right - gutter


def test_constrained_power_repacking_still_rejects_genuine_paper_capacity_overflow() -> None:
    callouts = tuple(SanitaryPaperCallout(f"wide-{index}", f"C-{index}", "device",
                                        (50. + index, 50.), "Wide source name") for index in range(6))
    with pytest.raises(ValueError, match="has no collision-free paper-space callout rail"):
        layout_sanitary_paper_callouts(callouts, viewport_bounds=(0., 0., 200., 100.),
            rail_gutter_mm=7., vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
            bottom_annotation_band_height_mm=32., measured_label_widths_mm={row.source_id: 60. for row in callouts},
            allow_horizontal_reflow=True, horizontal_label_gap_mm=8., prioritize_nearest_boundary=True)


def test_actual_power_rail_rebalance_keeps_inventory_order_and_reduces_travel() -> None:
    import json
    from pathlib import Path
    from ezdxf.fonts import fonts

    data = json.loads((Path(__file__).parents[1] / "fixtures/phase28i_power_joint_requests.json").read_text())
    rows = data["label_allocation"]["rows"]
    callouts = tuple(SanitaryPaperCallout(**{**row["callout"], "anchor": tuple(row["callout"]["anchor"])})
                     for row in rows)
    widths = {row["callout"]["source_id"]: max(
        fonts.make_font("Arial.ttf", 3.0 if row["is_device"] else 3.5)
        .text_width(row["callout"]["display_name_override"]),
        fonts.make_font("Arial.ttf", 2.5).text_width(row["callout"]["display_id"])) + 2.
        for row in rows}
    placed = layout_sanitary_paper_callouts(
        callouts, viewport_bounds=tuple(data["label_allocation"]["viewport_bounds_mm"]),
        rail_gutter_mm=7., vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
        bottom_annotation_band_height_mm=32., label_height_mm=3.5, label_step_mm=11.,
        follow_anchor_y=True, measured_label_widths_mm=widths, allow_horizontal_reflow=True,
        horizontal_label_gap_mm=8., prioritize_nearest_boundary=True,
    )
    assert len(placed) == 36 and {row.callout for row in placed} == set(callouts)
    assert placed == layout_sanitary_paper_callouts(
        tuple(reversed(callouts)), viewport_bounds=tuple(data["label_allocation"]["viewport_bounds_mm"]),
        rail_gutter_mm=7., vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
        bottom_annotation_band_height_mm=32., label_height_mm=3.5, label_step_mm=11.,
        follow_anchor_y=True, measured_label_widths_mm=widths, allow_horizontal_reflow=True,
        horizontal_label_gap_mm=8., prioritize_nearest_boundary=True,
    )
    # Compare plotted travel independently, not the placement solver's score.
    old_travel = sum(sum(abs(a - b) for a, b in zip(row["callout"]["anchor"], row["primary_position"]))
                     for row in rows)
    new_travel = sum(sum(abs(a - b) for a, b in zip(row.callout.anchor, row.primary_position)) for row in placed)
    assert new_travel < old_travel - 200., "E-201: avoidable cross-plan label travel remains"
    assert next(row.side for row in placed if row.callout.display_id == "SW-C-02-2") != "right", \
        "E-201: left-edge switch still routed to the far-right rail"
    for row in placed:
        assert row.leader_points[0] == row.callout.anchor
    for side in ("left", "right"):
        edge = data["label_allocation"]["viewport_bounds_mm"][0 if side == "left" else 2]
        own = sorted((row for row in placed if row.side == side),
                     key=lambda row: (-row.callout.anchor[1], -abs(row.callout.anchor[0] - edge),
                                      row.callout.source_id))
        assert all(a.primary_position[1] - b.primary_position[1] >= 11. - 1e-9
                   for a, b in zip(own, own[1:]))
    for side in ("top", "bottom"):
        own = sorted((row for row in placed if row.side == side),
                     key=lambda row: (row.callout.anchor[0], -row.callout.anchor[1], row.callout.source_id))
        assert all(a.primary_position[0] + widths[a.callout.source_id] / 2. + 8.
                   <= b.primary_position[0] - widths[b.callout.source_id] / 2. + 1e-9
                   for a, b in zip(own, own[1:]))


@pytest.mark.parametrize("width", (0., -1., float("nan"), float("inf")))
def test_measured_horizontal_reflow_rejects_invalid_width(width: float) -> None:
    with pytest.raises(ValueError, match="measured label widths"):
        layout_sanitary_paper_callouts((_callout("one", "shower", (50., 50.)),),
            viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=7., vertical_rail_width_mm=45.,
            top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.,
            measured_label_widths_mm={"one": width}, allow_horizontal_reflow=True)


@pytest.mark.parametrize("gap", (1.99, -1., float("nan"), float("inf")))
def test_horizontal_reflow_rejects_unreadable_or_nonfinite_gap(gap: float) -> None:
    with pytest.raises(ValueError, match="horizontal label gap"):
        layout_sanitary_paper_callouts((_callout("one", "shower", (50., 50.)),),
            viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=7., vertical_rail_width_mm=45.,
            top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.,
            measured_label_widths_mm={"one": 20.}, allow_horizontal_reflow=True,
            horizontal_label_gap_mm=gap)


def test_layout_falls_back_to_ordered_side_rails_without_overlapping_labels() -> None:
    placements = layout_sanitary_paper_callouts(
        tuple(
            _callout(f"LAV-{index:02d}", "lavatory", (30.0, 25.0 + index * 12.0))
            for index in range(4)
        ),
        viewport_bounds=(0.0, 0.0, 120.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=0.0,
        bottom_annotation_band_height_mm=20.0,
    )

    assert {placement.side for placement in placements} == {"left"}
    primary_y = [placement.primary_position[1] for placement in placements]
    assert len(primary_y) == len(set(primary_y))
    # Placements return in source-ID order while the rail itself is laid out
    # top-to-bottom.  The lower source anchors must therefore receive lower,
    # distinct paper-space positions instead of crossing leaders.
    assert primary_y == sorted(primary_y)


def test_explicit_pitch_preserves_default_and_reserves_larger_rcp_labels() -> None:
    callouts = tuple(
        _callout(f"LAV-{index:02d}", "lavatory", (10.0, 50.0))
        for index in range(4)
    )
    options = dict(
        viewport_bounds=(0.0, 0.0, 120.0, 100.0), rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0, top_annotation_band_height_mm=0.0,
        bottom_annotation_band_height_mm=0.0,
    )
    baseline = layout_sanitary_paper_callouts(callouts, **options)
    assert baseline == layout_sanitary_paper_callouts(callouts, label_step_mm=9.5, **options)
    expanded = layout_sanitary_paper_callouts(callouts, label_step_mm=11.0, **options)
    assert [p.callout for p in expanded] == [p.callout for p in baseline]
    heights = sorted(p.primary_position[1] for p in expanded)
    assert all(right - left >= 11.0 for left, right in zip(heights, heights[1:]))
    with pytest.raises(ValueError, match="cannot reduce"):
        layout_sanitary_paper_callouts(callouts, label_step_mm=9.0, **options)


def test_layout_reserves_native_plot_width_for_adjacent_top_callouts() -> None:
    placements = layout_sanitary_paper_callouts(
        (
            _callout("LAV-01", "lavatory", (90.0, 98.0)),
            _callout("SHR-01", "shower", (110.0, 98.0)),
        ),
        viewport_bounds=(0.0, 0.0, 200.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        bottom_annotation_band_height_mm=32.0,
    )

    # "Wash basin" and "Shower" looked separate under the old character
    # estimate but overlapped in AutoCAD's native plotted SHX bounds.  One
    # fixture must therefore use a different paper-space rail.
    assert sum(placement.side == "top" for placement in placements) == 1
    assert {placement.side for placement in placements} == {"top", "right"}


def test_anchor_following_keeps_distant_room_labels_near_their_targets() -> None:
    callouts = tuple(_callout(f"ROOM-{index}", "room", (10., y))
                     for index, y in enumerate((20., 50., 80.)))
    options = dict(viewport_bounds=(0., 0., 120., 100.), rail_gutter_mm=7.,
                   vertical_rail_width_mm=46., top_annotation_band_height_mm=0.,
                   bottom_annotation_band_height_mm=0., label_height_mm=3.5,
                   label_step_mm=11.)
    placements = layout_sanitary_paper_callouts(callouts, follow_anchor_y=True, **options)
    assert [row.primary_position[1] for row in placements] == [20., 50., 80.]
    assert placements == layout_sanitary_paper_callouts(tuple(reversed(callouts)), follow_anchor_y=True, **options)
    assert layout_sanitary_paper_callouts(callouts, **options) == layout_sanitary_paper_callouts(
        callouts, follow_anchor_y=False, **options)


def test_layout_refuses_a_label_that_would_bleed_through_every_reserved_rail() -> None:
    with pytest.raises(ValueError, match="no collision-free"):
        layout_sanitary_paper_callouts(
            (
                _callout(
                    "WATER-HEATER-COORDINATION-REFERENCE-01",
                    "water_closet",
                    (10.0, 50.0),
                ),
            ),
            viewport_bounds=(0.0, 0.0, 100.0, 100.0),
            rail_gutter_mm=7.0,
            vertical_rail_width_mm=7.0,
            top_annotation_band_height_mm=0.0,
            bottom_annotation_band_height_mm=20.0,
        )


def test_orthogonal_route_detours_around_alternating_obstacles_without_shared_trunks() -> None:
    obstacles = ((20., 0., 30., 65.), (45., 35., 55., 100.), (70., 0., 80., 65.))
    options = dict(bounds=(0., 0., 100., 100.), obstacles=obstacles, clearance_mm=1.)
    route = route_orthogonal_annotation(((10., 50.),), (90., 50.), **options)
    assert route is not None and len(route) >= 6, route
    assert route[0] == (10., 50.) and route[-1] == (90., 50.)
    assert route == route_orthogonal_annotation(((10., 50.),), (90., 50.),
                                               **{**options, "obstacles": tuple(reversed(obstacles))})
    for a, b in zip(route, route[1:]):
        assert a[0] == b[0] or a[1] == b[1], "Leaders must remain rectilinear"
        for left, bottom, right, top in obstacles:
            assert (max(a[0], b[0]) < left - 1. or min(a[0], b[0]) > right + 1.
                    or max(a[1], b[1]) < bottom - 1. or min(a[1], b[1]) > top + 1.), (a, b)
    # A previous leader is another protected obstacle, not a reusable trunk.
    assert route_orthogonal_annotation(((10., 50.),), (90., 50.),
                                      **{**options, "obstacles": (*obstacles, (35., 0., 35., 100.))}) is None


def test_orthogonal_route_uses_only_supplied_unblocked_anchors_and_rejects_bad_geometry() -> None:
    options = dict(bounds=(0., 0., 100., 100.), obstacles=((0., 0., 30., 30.),))
    route = route_orthogonal_annotation(((10., 10.), (10., 50.)), (90., 50.), **options)
    assert route == ((10., 50.), (90., 50.))
    assert route_orthogonal_annotation(((10., 10.),), (90., 50.), **options) is None
    with pytest.raises(ValueError, match="Invalid paper annotation"):
        route_orthogonal_annotation(((float("nan"), 0.),), (90., 50.), **options)
    with pytest.raises(ValueError, match="Invalid paper annotation search policy"):
        route_orthogonal_annotation(((10., 50.),), (90., 50.), **options, goal_directed_ties="true")


@pytest.mark.parametrize("rotate", [False, True])
def test_open_dense_grid_reaches_target_within_unchanged_search_ceiling(rotate: bool) -> None:
    # Off-corridor ink contributes many grid lines, but the source-to-label
    # rectangle itself is empty. Equal-cost grid cells must not exhaust A*.
    obstacles = tuple(box for index in range(100) for box in (
        (60. + 2.5 * index, 5., 60.2 + 2.5 * index, 10.),
        (5., 60. + 2.5 * index, 10., 60.2 + 2.5 * index),
    ))
    start, end = (50., 50.), (350., 350.)
    if rotate:
        obstacles = tuple((400. - y1, x0, 400. - y0, x1) for x0, y0, x1, y1 in obstacles)
        start, end = (350., 50.), (50., 350.)
    route = route_orthogonal_annotation((start,), end, bounds=(0., 0., 400., 400.),
                                        obstacles=obstacles, clearance_mm=1., goal_directed_ties=True)
    assert route is not None and route[0] == start and route[-1] == end
    assert len(route) == 3, "Empty source/label envelope needs only one elbow"
    assert sum(math.dist(a, b) for a, b in zip(route, route[1:])) == 600.
    for a, b in zip(route, route[1:]):
        assert a[0] == b[0] or a[1] == b[1]
        assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                   or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                   for x0, y0, x1, y1 in obstacles)


@pytest.mark.parametrize("clearance", [.5, 1.])
def test_circle_buffer_override_measures_actual_distance_and_keeps_text_buffer(clearance: float) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    circle = routing.CircularAnnotationObstacle((50., 50.), 1., clearance_mm=clearance)
    anchor = (50., 51.75)
    route = routing.route_orthogonal_annotation((anchor,), (5., 40.), bounds=(0., 0., 100., 100.),
                                               obstacles=(), circular_obstacles=(circle,))
    if clearance == 1.:
        assert route is None
        return
    assert route is not None
    for a, b in zip(route, route[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        t = max(0., min(1., ((50.-a[0])*dx+(50.-a[1])*dy)/(dx*dx+dy*dy)))
        assert math.dist((a[0]+t*dx, a[1]+t*dy), (50., 50.))-circle.radius > .5
    for y in (51.5, 51.49, 50.9):
        assert routing.route_orthogonal_annotation(((50., y),), (5., 40.),
            bounds=(0., 0., 100., 100.), obstacles=(), circular_obstacles=(circle,)) is None
    assert routing.route_orthogonal_annotation((anchor,), (5., 40.), bounds=(0., 0., 100., 100.),
        obstacles=((49., 50., 51., 51.),), circular_obstacles=(circle,)) is None
    assert circle.radius == 1. and circle.center == (50., 50.)


@pytest.mark.parametrize("clearance", [True, -.5, 0., .49, float("nan"), float("inf")])
def test_circle_buffer_rejects_invalid_or_below_approved_minimum(clearance) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    with pytest.raises(ValueError, match="circular obstacle"):
        routing.route_orthogonal_annotation(((1., 1.),), (90., 90.), bounds=(0., 0., 100., 100.),
            obstacles=(), circular_obstacles=(routing.CircularAnnotationObstacle((50., 50.), 1., clearance),))


def test_circular_obstacle_corner_is_not_a_solid_box_and_keeps_one_mm_clearance() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    anchor, landing = (51.944, 51.944), (5., 40.)
    bounds = (0., 0., 100., 100.)
    assert route_orthogonal_annotation((anchor,), landing, bounds=bounds,
                                      obstacles=((48.7, 48.7, 51.3, 51.3),)) is None
    circle = routing.CircularAnnotationObstacle((50., 50.), 1.3)
    route = route_orthogonal_annotation((anchor,), landing, bounds=bounds,
                                       obstacles=(), circular_obstacles=(circle,))
    assert route is not None and route[0] == anchor and route[-1] == landing
    assert route == route_orthogonal_annotation((anchor,), landing, bounds=bounds,
                                                obstacles=(), circular_obstacles=(circle,))
    for a, b in zip(route, route[1:]):
        assert a[0] == b[0] or a[1] == b[1]
        # Independent vector projection, not the router's rectangle clamp.
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = min(1., max(0., ((50. - a[0]) * dx + (50. - a[1]) * dy) / (dx * dx + dy * dy)))
        assert math.dist((a[0] + t * dx, a[1] + t * dy), (50., 50.)) > 2.3
    assert route_orthogonal_annotation((anchor,), landing, bounds=bounds, obstacles=(),
        circular_obstacles=(routing.CircularAnnotationObstacle((50., 50.), 1.8),)) is None
    tangent = ((50., 52.3),)
    assert route_orthogonal_annotation(tangent, landing, bounds=bounds,
                                       obstacles=(), circular_obstacles=(circle,)) is None


@pytest.mark.parametrize("center,radius", (((float("nan"), 50.), 1.3), ((50., 50.), -1.),
                                         ((50., 50.), 0.), ((50., 50.), float("inf"))))
def test_circular_annotation_obstacles_reject_invalid_actual_geometry(center, radius) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    circle = routing.CircularAnnotationObstacle(center, radius)
    with pytest.raises(ValueError, match="Invalid paper annotation circular obstacle"):
        route_orthogonal_annotations((AnnotationRouteRequest(
            "source", ((10., 20.),), (90., 30.), (), circular_obstacles=(circle,),
            preferred_routes=(((10., 20.), (90., 20.), (90., 30.)),)),), bounds=(0., 0., 100., 100.))


def test_joint_circle_routing_rejects_a_preferred_path_through_actual_circle() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    circle = routing.CircularAnnotationObstacle((50., 50.), 10.)
    request = AnnotationRouteRequest("source", ((10., 50.),), (90., 50.), (),
        landing_start=(86., 50.), circular_obstacles=(circle,),
        preferred_routes=(((10., 50.), (86., 50.), (90., 50.)),))
    points = route_orthogonal_annotations((request,), bounds=(0., 0., 100., 100.))["source"]
    assert points[0] == request.anchors[0] and points[-2:] == ((86., 50.), (90., 50.))
    assert len(points) >= 5
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = min(1., max(0., ((50. - a[0]) * dx + (50. - a[1]) * dy) / (dx * dx + dy * dy)))
        assert math.dist((a[0] + t * dx, a[1] + t * dy), (50., 50.)) > 11.


@pytest.mark.parametrize("rotate", [False, True])
def test_committed_departure_never_reverses_or_crosses_its_source_leg(rotate: bool) -> None:
    transform = (lambda p: (100. - p[1], p[0])) if rotate else (lambda p: p)
    entry, start, landing, exit_point = map(transform, ((60., 50.), (20., 50.), (80., 50.), (84., 50.)))
    route = route_orthogonal_annotation((start,), landing, bounds=(0., 0., 100., 100.),
        obstacles=(), departure_entry=entry, landing_exit=exit_point, goal_directed_ties=True)
    assert route is not None and route[0] == start and route[-1] == landing
    assert route == route_orthogonal_annotation((start,), landing, bounds=(0., 0., 100., 100.),
        obstacles=(), departure_entry=entry, landing_exit=exit_point, goal_directed_ties=True)
    assert len(route) > 2, "The shortest direct route would erase the committed source leg"
    # A real negative control, not a metadata flag: dropping the source-leg
    # constraint produces ink over that leg and must fail the predicate below.
    unsafe = route_orthogonal_annotation((start,), landing, bounds=(0., 0., 100., 100.),
        obstacles=(), landing_exit=exit_point, goal_directed_ties=True)
    assert unsafe == (start, landing)
    for a, b in zip(route, route[1:]):
        assert a[0] == b[0] or a[1] == b[1]
        for permitted, other in ((start, entry), (landing, exit_point)):
            x0, x1 = max(min(a[0], b[0]), min(permitted[0], other[0])), min(max(a[0], b[0]), max(permitted[0], other[0]))
            y0, y1 = max(min(a[1], b[1]), min(permitted[1], other[1])), min(max(a[1], b[1]), max(permitted[1], other[1]))
            assert x0 > x1 or y0 > y1 or (x0 == x1 == permitted[0] and y0 == y1 == permitted[1])


@pytest.mark.parametrize("entry,anchors", [
    ((20., 50.), ((20., 50.),)), ((60., 51.), ((20., 50.),)),
    ((101., 50.), ((20., 50.),)), ((float("nan"), 50.), ((20., 50.),)),
    ((60., 50.), ((20., 50.), (20., 60.))), ((60., 50.), ()),
])
def test_committed_departure_rejects_ambiguous_or_invalid_source_leg(entry, anchors) -> None:
    with pytest.raises(ValueError, match="Invalid paper annotation"):
        route_orthogonal_annotation(anchors, (80., 50.), bounds=(0., 0., 100., 100.),
            obstacles=(), departure_entry=entry)


@pytest.mark.parametrize("kind", ["rectangle", "circle"])
def test_committed_departure_does_not_bypass_actual_obstacles(kind: str) -> None:
    from app.services.generators.orthogonal_annotation_route import CircularAnnotationObstacle

    assert route_orthogonal_annotation(((20., 50.),), (80., 50.), bounds=(0., 0., 100., 100.),
        obstacles=((30., 40., 40., 60.),) if kind == "rectangle" else (),
        circular_obstacles=(CircularAnnotationObstacle((40., 50.), 5.),) if kind == "circle" else (),
        departure_entry=(60., 50.)) is None


def test_joint_leaders_reroute_a_prior_fence_without_crossings_or_omissions() -> None:
    bounds = (0., 0., 100., 100.)
    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()),
        AnnotationRouteRequest("horizontal", ((20., 50.),), (80., 50.),
                               ((0., 0., 100., 20.), (0., 80., 100., 100.))),
    )
    first = route_orthogonal_annotation(requests[0].anchors, requests[0].landing,
                                       bounds=bounds, obstacles=())
    assert first == ((50., 10.), (50., 90.))
    assert route_orthogonal_annotation(requests[1].anchors, requests[1].landing,
        bounds=bounds, obstacles=(*requests[1].obstacles, (50., 10., 50., 90.))) is None
    planned = route_orthogonal_annotations(requests, bounds=bounds)
    assert set(planned) == {row.source_id for row in requests}
    assert planned["vertical"] != first
    assert planned == route_orthogonal_annotations(requests, bounds=bounds)
    for row in requests:
        points = planned[row.source_id]
        assert points[0] in row.anchors and points[-1] == row.landing
        other = next(value for key, value in planned.items() if key != row.source_id)
        boxes = (*row.obstacles, *((min(a[0], b[0]), min(a[1], b[1]),
                                   max(a[0], b[0]), max(a[1], b[1])) for a, b in zip(other, other[1:])))
        for a, b in zip(points, points[1:]):
            assert a[0] == b[0] or a[1] == b[1]
            assert all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in (a, b))
            for left, bottom, right, top in boxes:
                assert (max(a[0], b[0]) < left - 1 or min(a[0], b[0]) > right + 1
                        or max(a[1], b[1]) < bottom - 1 or min(a[1], b[1]) > top + 1), (row.source_id, a, b)
    with pytest.raises(ValueError, match="joint leader planning exhausted 1 attempts") as failure:
        route_orthogonal_annotations(requests, bounds=bounds, max_plan_attempts=1)
    assert "horizontal blocked_by=[vertical]" in str(failure.value)
    assert "pending_plans=" in str(failure.value)
    with pytest.raises(ValueError, match="horizontal.*static leader path"):
        route_orthogonal_annotations((requests[0], AnnotationRouteRequest(
            "horizontal", requests[1].anchors, requests[1].landing,
            (*requests[1].obstacles, (49., 0., 51., 100.)))), bounds=bounds)


@pytest.mark.parametrize("two_landings", (False, True))
def test_joint_power_candidates_solve_a_fence_without_reorder_budget_growth(
    two_landings: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    original = routing._select_nonintersecting_routes
    domains = []
    search_budgets = []
    route_calls = 0
    route_policies = []
    original_route = routing.route_orthogonal_annotation

    def observe_route(*args, **kwargs):
        nonlocal route_calls
        route_calls += 1
        route_policies.append(kwargs.get("goal_directed_ties", False))
        return original_route(*args, **kwargs)

    def observe(candidates, clearance, max_search_steps, **kwargs):
        domains.append(candidates)
        search_budgets.append(max_search_steps)
        return original(candidates, clearance, max_search_steps, **kwargs)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", observe)
    monkeypatch.setattr(routing, "route_orthogonal_annotation", observe_route)
    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), (),
                               (46., 90.) if two_landings else None,
                               alternative_landings=(((84., 90.), (80., 90.)),) if two_landings else ()),
        AnnotationRouteRequest("horizontal", ((20., 50.),), (80., 50.),
                               ((0., 0., 100., 20.), (0., 80., 100., 100.))),
    )
    planned = route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                           max_plan_attempts=1, repair_future_conflicts=True)
    assert set(planned) == {"vertical", "horizontal"}
    assert search_budgets == [2]
    assert route_calls == (6 if two_landings else 4), "Retaining routes must not grow path-search calls"
    assert all(route_policies), "Single-attempt power routing must retain its original goal-directed tie policy"
    if two_landings:
        horizontal = ((20., 50.), (80., 50.))
        # Both measured-edge detours are computed against the same fence.
        # Keeping only the cheapest discards a valid joint-domain option.
        detour_landings = {path[-1] for path in domains[0][0]
                          if all(max(a[0], b[0]) < 19. or min(a[0], b[0]) > 81.
                                 or max(a[1], b[1]) < 49. or min(a[1], b[1]) > 51.
                                 for a, b in zip(path, path[1:]))}
        assert detour_landings == {(50., 90.), (80., 90.)}, horizontal
    for row in requests:
        points = planned[row.source_id]
        assert points[0] in row.anchors
        assert points[-1] in {row.landing, *(landing for _, landing in row.alternative_landings)}
        if row.landing_start is not None:
            assert points[-2:] in {(row.landing_start, row.landing), *row.alternative_landings}
        other = planned["horizontal" if row.source_id == "vertical" else "vertical"]
        boxes = (*row.obstacles, *((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                                  for a, b in zip(other, other[1:])))
        for a, b in zip(points, points[1:]):
            assert a[0] == b[0] or a[1] == b[1]
            assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                       or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                       for x0, y0, x1, y1 in boxes), f"{row.source_id}: leader crosses or approaches other ink"
    assert planned["vertical"] != ((50., 10.), (50., 90.))


@pytest.mark.parametrize("joint_power", (False, True))
def test_joint_power_retains_each_clear_declared_room_anchor(joint_power: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    original = routing._select_nonintersecting_routes
    domains = []

    def observe(candidates, clearance, max_search_steps, **kwargs):
        domains.append(candidates)
        return original(candidates, clearance, max_search_steps, **kwargs)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", observe)
    row = AnnotationRouteRequest("source-room", ((10., 10.), (40., 10.), (80., 10.)),
                                 (50., 90.), ((75., 5., 85., 15.),))
    before = row
    result = routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                                 repair_future_conflicts=joint_power)
    assert row == before and result[row.source_id][0] in {(10., 10.), (40., 10.)}
    if joint_power:
        # Expected ports are independent input geometry: the third declared
        # port is covered by real ink and must not become a "clear" option.
        assert {path[0] for path in domains[0][0]} == {(10., 10.), (40., 10.)}
        assert all(path[-1] == row.landing for path in domains[0][0])
        for path in domains[0][0]:
            for a, b in zip(path, path[1:]):
                assert a[0] == b[0] or a[1] == b[1]
                assert all(max(a[0], b[0]) < x0 - 1. or min(a[0], b[0]) > x1 + 1.
                           or max(a[1], b[1]) < y0 - 1. or min(a[1], b[1]) > y1 + 1.
                           for x0, y0, x1, y1 in row.obstacles)
    else:
        assert not domains, "Legacy RCP/sanitary policy unexpectedly uses the power domains"


@pytest.mark.parametrize("joint_power", (False, True))
@pytest.mark.parametrize("reverse", (False, True))
@pytest.mark.parametrize("malformed", (False, True))
def test_joint_power_retains_all_valid_preferred_hints_without_accepting_malformed_ink(
    joint_power: bool, reverse: bool, malformed: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    first = ((10., 20.), (10., 80.), (86., 80.), (90., 80.))
    second = ((10., 20.), (70., 20.), (70., 80.), (86., 80.), (90., 80.))
    invalid = (
        ((11., 20.), *first[1:]),
        (*first[:-2], (85., 80.), first[-1]),
        ((10., 20.), (12., 80.), *first[-2:]),
        ((10., 20.), (10., 90.), *first[1:]),
        (first[0], *first),
        ((10., 20.), (80., 20.), (80., 80.), *first[-2:]),
        ((10., 20.), (55., 20.), (55., 80.), *first[-2:]),
        ((10., 20.), (-10., 20.), (-10., 80.), *first[-2:]),
    )
    hints = (first, second, *invalid) if malformed else (first, second)
    if reverse:
        hints = tuple(reversed(hints))
    row = AnnotationRouteRequest("source", (first[0],), first[-1], ((50., 60., 60., 70.),),
                                 first[-2], hints, (routing.CircularAnnotationObstacle((80., 40.), 2.),))
    original = routing._select_nonintersecting_routes
    domains = []

    def observe(candidates, clearance, max_search_steps, **kwargs):
        domains.append(candidates)
        return original(candidates, clearance, max_search_steps, **kwargs)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", observe)
    result = routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                                 repair_future_conflicts=joint_power)
    assert result == {"source": first}
    if joint_power:
        assert set(domains[0][0]) == {first, second}, "Clear declared alternatives must not be discarded"
    else:
        assert not domains, "Legacy owner must keep its existing routing policy"


def test_joint_candidate_failure_reports_combined_blockers_within_search_budget() -> None:
    from app.services.generators.orthogonal_annotation_route import _select_nonintersecting_routes

    # Two lanes suffice for every pair, but not for three simultaneous leaders.
    lanes = (((10., 20.), (90., 20.)), ((10., 80.), (90., 80.)))
    selection = _select_nonintersecting_routes((lanes, lanes, lanes), 1., 24)
    assert selection.routes is None
    assert not selection.search_exhausted
    assert 0 < selection.search_steps <= 24
    assert selection.blocked_selections
    for victim, blockers in selection.blocked_selections:
        assert len(blockers) == 2 and all(key != victim for key, _ in blockers)
        for candidate in lanes:
            assert any(candidate == path for _, path in blockers), "Combined blockers must cover the whole domain"
    complete = _select_nonintersecting_routes((lanes, lanes, (*lanes, ((10., 50.), (90., 50.)))), 1., 24)
    assert complete.routes is not None and len(complete.routes) == 3
    limited = _select_nonintersecting_routes((lanes, lanes), 1., 1)
    assert limited.routes is None and limited.search_steps == 1
    assert limited.search_exhausted, "Search limit is not proof of impossible geometry"


def test_joint_failure_reports_path_budget_independently_from_candidate_budget(monkeypatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    original = routing.route_orthogonal_annotation
    exhausted = []

    def bounded(anchors, landing, *, obstacles, **kwargs):
        if obstacles:
            exhausted.append(tuple(anchors))
            raise routing.AnnotationRoutingBudgetExceeded("unit-controlled conditional path limit")
        return original(anchors, landing, obstacles=obstacles, **kwargs)

    monkeypatch.setattr(routing, "route_orthogonal_annotation", bounded)
    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()),
        AnnotationRouteRequest("horizontal", ((10., 50.),), (90., 50.), ()),
    )
    with pytest.raises(ValueError) as failure:
        routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                             repair_future_conflicts=True, max_plan_attempts=1)
    message = str(failure.value)
    assert "path_search_exhausted=True" in message
    assert f"path_search_exhaustions={len(exhausted)}" in message
    assert "path_exhausted_source_count=2" in message
    assert "path_exhausted_sources=[horizontal,vertical]" in message
    assert "path_search_limit=pooled" in message
    assert "standalone_path_limit=100000" in message
    assert "sheet_expansion_limit=3800000" in message
    assert "candidate_search_exhausted=" in message
    assert "joint_selection_limit=2" in message
    assert requests[0].anchors == ((50., 10.),) and requests[1].landing == (90., 50.)


def test_low_level_path_limit_reports_exact_ceiling_without_claiming_no_path(monkeypatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    monkeypatch.setattr(routing, "_MAX_ROUTE_EXPLORATIONS", 1, raising=False)
    with pytest.raises(routing.AnnotationRoutingBudgetExceeded) as failure:
        routing.route_orthogonal_annotation(((10., 10.),), (90., 90.),
                                            bounds=(0., 0., 100., 100.), obstacles=())
    assert "exploration limit=1; explored=2" in str(failure.value)


@pytest.mark.parametrize("limit,seconds", [(0, 1.), (-1, 1.), (True, 1.), (1.5, 1.),
                                          (3_800_001, 1.), (1, 0.), (1, 64.01),
                                          (1, float("nan")), (1, float("inf")), (1, True)])
def test_sheet_search_budget_rejects_invalid_or_larger_resource_caps(limit, seconds) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    with pytest.raises(ValueError, match="sheet annotation search budget"):
        routing.AnnotationSearchBudget(max_expansions=limit, timeout_seconds=seconds)


def test_sheet_search_budget_reuses_unused_states_without_growing_total(monkeypatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    monkeypatch.setattr(routing, "_MAX_ROUTE_EXPLORATIONS", 1)
    budget = routing.AnnotationSearchBudget(max_expansions=12)
    kwargs = dict(bounds=(0., 0., 100., 100.), obstacles=(), search_budget=budget)
    direct = routing.route_orthogonal_annotation(((10., 10.),), (90., 10.), source_id="direct", **kwargs)
    assert direct == ((10., 10.), (90., 10.))
    assert budget.expansions == 0
    first = routing.route_orthogonal_annotation(((10., 10.),), (20., 20.), source_id="easy", **kwargs)
    first_work = budget.expansions
    second = routing.route_orthogonal_annotation(((10., 10.),), (90., 90.), source_id="hard", **kwargs)
    assert first == ((10., 10.), (10., 20.), (20., 20.))
    assert second is not None and second[0] == (10., 10.) and second[-1] == (90., 90.)
    assert 0 < first_work < budget.expansions <= 12
    while budget.expansions < 12:
        budget.consume("test", "remaining")
    with pytest.raises(routing.AnnotationSheetBudgetExceeded, match="source remaining.*sheet_expansions=12; sheet_expansion_limit=12"):
        budget.consume("test", "remaining")
    assert budget.expansions == 12, "No state may be expanded beyond the shared ceiling"


def test_sheet_time_budget_is_checked_even_for_zero_search_preferred_routes(monkeypatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    now = [0.]
    monkeypatch.setattr(routing, "monotonic", lambda: now[0])
    budget = routing.AnnotationSearchBudget(timeout_seconds=1.)
    now[0] = 1.
    row = AnnotationRouteRequest("preferred", ((10., 10.),), (90., 10.), (),
                                 preferred_routes=(((10., 10.), (90., 10.)),))
    with pytest.raises(routing.AnnotationSheetBudgetExceeded, match="sheet_time_limit_seconds=1.0"):
        routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                             repair_future_conflicts=True, search_budget=budget)
    assert budget.expansions == 0


def test_sheet_exhaustion_is_fatal_not_swallowed_as_a_variant_retry() -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    budget = routing.AnnotationSearchBudget(max_expansions=1)
    row = AnnotationRouteRequest("required", ((10., 10.),), (90., 90.), (),
                                 alternative_landings=(((80., 80.), (84., 80.)),))
    with pytest.raises(routing.AnnotationSheetBudgetExceeded, match="source required"):
        routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                             repair_future_conflicts=True, search_budget=budget)
    assert budget.expansions == 1


def test_static_rail_search_and_joint_routing_share_the_exact_budget() -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    budget = routing.AnnotationSearchBudget(max_expansions=40)
    costs = routing.measure_annotation_rail_travel(((50., 50.),),
        viewport_bounds=(10., 10., 90., 90.), bounds=(0., 0., 100., 100.),
        obstacles=(), search_budget=budget, source_id="rails")
    rail_work = budget.expansions
    assert set(costs) == {"left", "right", "top", "bottom"}
    assert all(cost == 43. for cost in costs.values())
    row = AnnotationRouteRequest("joint", ((10., 10.),), (90., 90.), ())
    routes = routing.route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                                  repair_future_conflicts=True, search_budget=budget)
    assert set(routes) == {"joint"} and rail_work < budget.expansions <= 40


def test_joint_candidate_limit_does_not_falsely_report_path_limit(monkeypatch) -> None:
    from app.services.generators import orthogonal_annotation_route as routing

    original_path = routing.route_orthogonal_annotation
    original_select = routing._select_nonintersecting_routes
    selected = False

    def limited(candidates, clearance, budget, **kwargs):
        nonlocal selected
        selected = True
        return original_select(candidates, clearance, 1, **kwargs)

    def conditional(anchors, landing, *, obstacles, **kwargs):
        if selected and obstacles:
            return None
        return original_path(anchors, landing, obstacles=obstacles, **kwargs)

    monkeypatch.setattr(routing, "_select_nonintersecting_routes", limited)
    monkeypatch.setattr(routing, "route_orthogonal_annotation", conditional)
    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()),
        AnnotationRouteRequest("horizontal", ((10., 50.),), (90., 50.), ()),
    )
    with pytest.raises(ValueError) as failure:
        routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.),
                                             repair_future_conflicts=True, max_plan_attempts=1)
    message = str(failure.value)
    assert "candidate_search_exhausted=True" in message
    assert "path_search_exhausted=False" in message
    assert "path_search_exhaustions=0" in message
    assert "path_exhausted_source_count=0" in message
    assert "path_exhausted_sources=[]" in message
    assert "joint_selection_steps=1; joint_selection_limit=2" in message


def test_source_facing_landing_routes_to_other_measured_edge_without_moving_anchor() -> None:
    # Left approach is sealed, but the same measured label has a clear right
    # approach. A fixed left-only endpoint is not proof that the label cannot fit.
    row = AnnotationRouteRequest(
        "right-side-device", ((80., 20.),), (38., 70.),
        ((0., 0., 40., 100.), (40., 65., 60., 75.)), (34., 70.),
        alternative_landings=(((66., 70.), (62., 70.)),),
    )
    routes = route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                          repair_future_conflicts=True)
    points = routes[row.source_id]
    assert points[0] == (80., 20.)
    assert points[-2:] == ((66., 70.), (62., 70.))
    assert abs(points[-2][0] - points[-1][0]) == 4.
    for a, b in zip(points, points[1:]):
        assert a[0] == b[0] or a[1] == b[1]
        assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                   or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                   for x0, y0, x1, y1 in row.obstacles)
    assert row.anchors == ((80., 20.),) and row.landing == (38., 70.)


@pytest.mark.parametrize("alternative", [
    (((66., 69.), (62., 70.)),),
    (((66., 70.), (66., 70.)),),
    (((float("nan"), 70.), (62., 70.)),),
    (((106., 70.), (102., 70.)),),
])
def test_alternative_landings_reject_invalid_or_outside_paper_geometry(alternative) -> None:
    row = AnnotationRouteRequest("device", ((80., 20.),), (38., 70.), (), (34., 70.),
                                 alternative_landings=alternative)
    with pytest.raises(ValueError, match="Invalid paper annotation"):
        route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.))


def test_actual_power_candidate_conflicts_have_clear_complete_routes() -> None:
    import json
    from pathlib import Path
    from app.services.generators.orthogonal_annotation_route import CircularAnnotationObstacle

    data = json.loads((Path(__file__).parents[1] / "fixtures/phase28i_power_joint_requests.json").read_text())
    requests = tuple(AnnotationRouteRequest(
        row["source_id"], tuple(map(tuple, row["anchors"])), tuple(row["landing"]),
        tuple(tuple(data["obstacles"][index]) for index in row["obstacles"]),
        tuple(row["landing_start"]) if row["landing_start"] else None,
        tuple(tuple(map(tuple, points)) for points in row["preferred_routes"]),
        tuple(CircularAnnotationObstacle(tuple(circle["center"]), circle["radius"])
              for circle in row["circular_obstacles"]),
    ) for row in data["requests"])
    assert len(requests) == 36
    bounds = tuple(data["bounds_mm"])
    # Human approval2026-10-14 allows annotation crossings, not unreadable
    # source labels, wrong targets, symbol hits or indistinguishable trunks.
    planned = route_orthogonal_annotations(requests, bounds=bounds, repair_future_conflicts=True,
                                          allow_leader_crossings=True)
    assert set(planned) == {row.source_id for row in requests}
    for row in requests:
        points = planned[row.source_id]
        assert points[0] in row.anchors and points[-2:] == (row.landing_start, row.landing)
        obstacles = row.obstacles
        for a, b in zip(points, points[1:]):
            assert a[0] == b[0] or a[1] == b[1]
            assert all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in (a, b))
            assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                       or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                       for x0, y0, x1, y1 in obstacles), row.source_id
            for circle in row.circular_obstacles:
                dx, dy = b[0] - a[0], b[1] - a[1]
                cx, cy = circle.center
                t = max(0., min(1., ((cx - a[0]) * dx + (cy - a[1]) * dy) / (dx * dx + dy * dy)))
                assert math.dist((a[0] + t * dx, a[1] + t * dy), (cx, cy)) > circle.radius + 1 + 1e-9
            for key, other in planned.items():
                if key == row.source_id:
                    continue
                for c, d in zip(other, other[1:]):
                    if a[1] == b[1] == c[1] == d[1]:
                        assert min(max(a[0], b[0]), max(c[0], d[0])) <= max(min(a[0], b[0]), min(c[0], d[0]))
                    if a[0] == b[0] == c[0] == d[0]:
                        assert min(max(a[1], b[1]), max(c[1], d[1])) <= max(min(a[1], b[1]), min(c[1], d[1]))


def test_joint_leader_keeps_its_individual_four_mm_landing() -> None:
    row = AnnotationRouteRequest("fixture", ((10., 20.),), (90., 30.), (), landing_start=(86., 30.))
    route = route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.))["fixture"]
    assert route[0] == (10., 20.) and route[-2:] == ((86., 30.), (90., 30.))
    with pytest.raises(ValueError, match="fixture.*static leader path"):
        route_orthogonal_annotations((AnnotationRouteRequest(
            "fixture", row.anchors, row.landing, ((88., 28., 89., 32.),), landing_start=row.landing_start),),
            bounds=(0., 0., 100., 100.))


@pytest.mark.parametrize("joint_power", [False, True])
def test_preferred_leader_never_backtracks_over_its_own_landing(joint_power: bool) -> None:
    row = AnnotationRouteRequest(
        "basin", ((90., 20.),), (90., 30.), (), landing_start=(86., 30.),
        preferred_routes=(((90., 20.), (90., 30.), (86., 30.), (90., 30.)),),
    )
    route = route_orthogonal_annotations((row,), bounds=(0., 0., 100., 100.),
                                         repair_future_conflicts=joint_power)["basin"]
    assert route[0] == row.anchors[0] and route[-2:] == (row.landing_start, row.landing)
    for a, b, c in zip(route, route[1:], route[2:]):
        assert (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) >= 0, \
            "basin: leader doubles back over its own landing"
    boxes = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
             for a, b in zip(route, route[1:]) if math.dist(a, b) > .01]
    for index, box in enumerate(boxes):
        for other in boxes[index + 2:]:
            assert box[2] < other[0] or box[0] > other[2] or box[3] < other[1] or box[1] > other[3], \
                "basin: leader intersects itself"


@pytest.mark.parametrize("angle", (0, 90))
@pytest.mark.parametrize("preferred", (False, True))
def test_leader_does_not_near_backtrack_over_its_own_landing(angle: int, preferred: bool) -> None:
    def rotate(p):
        return p if angle == 0 else (30.-p[1], p[0])

    source, start, end = map(rotate, ((8., 20.), (14., 5.), (10., 5.)))
    corners = [rotate((x, y)) for x in (12., 17.) for y in (6.1, 17.)]
    obstacle = (min(p[0] for p in corners), min(p[1] for p in corners),
                max(p[0] for p in corners), max(p[1] for p in corners))
    bad = tuple(map(rotate, ((8., 20.), (8., 5.05), (14., 5.05), (14., 5.), (10., 5.))))
    request = AnnotationRouteRequest("outlet", (source,), end, (obstacle,), start,
                                     preferred_routes=(bad,) if preferred else ())
    route = route_orthogonal_annotations((request,), bounds=(0., 0., 30., 30.),
                                         repair_future_conflicts=True)["outlet"]
    assert route[0] == source and route[-2:] == (start, end)
    along = 0 if start[1] == end[1] else 1
    across = 1-along
    low, high = sorted((start[along], end[along]))
    for a, b in zip(route[:-1], route[1:-1]):
        interior_overlap = (max(a[along], b[along]) > low and min(a[along], b[along]) < high)
        near_tail = (max(a[across], b[across]) >= start[across]-1.
                     and min(a[across], b[across]) <= start[across]+1.)
        assert not (interior_overlap and near_tail), (
            "Leader nearly doubles back over its own4mm landing below1mm paper clearance",
            angle, preferred, route,
        )
    assert request.anchors == (source,) and request.landing == end and request.landing_start == start


def test_reserved_path_search_never_accepts_a_boundary_to_boundary_crossing() -> None:
    import sys

    requests = (
        AnnotationRouteRequest("north-south", ((50., 0.),), (50., 100.), ()),
        AnnotationRouteRequest("west-east", ((0., 50.),), (100., 50.), ()),
    )
    observed = []
    original_profile = sys.getprofile()

    def profile(frame, event, _arg):
        if event == "return" and frame.f_code is route_orthogonal_annotations.__code__:
            observed.append((frame.f_locals["attempted"], frame.f_locals.get("reservations", ())))

    sys.setprofile(profile)
    try:
        with pytest.raises(ValueError, match="joint leader planning exhausted"):
            route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.))
    finally:
        sys.setprofile(original_profile)
    assert observed and 2 < observed[-1][0] <= 24
    assert observed[-1][1], "Reservation branch must run without accepting crossing leaders"


def test_conflicting_provisional_reservations_are_replaced_without_removing_requests() -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    vertical = ((50., 10.), (50., 90.))
    crossing = ((20., 50.), (80., 50.))
    remote = ((10., 5.), (30., 5.))
    old_same_target = ((55., 10.), (55., 90.))
    hints = ((0, old_same_target), (1, crossing), (2, remote))
    updated = routing._replace_conflicting_reservations(0, vertical, hints, 1.)
    assert updated == ((0, vertical), (2, remote))
    assert hints == ((0, old_same_target), (1, crossing), (2, remote))
    # Removing a conflicting hint must not remove its actual request or accept
    # a crossing. The complete boundary inventory remains geometrically blocked.
    requests = (
        AnnotationRouteRequest("north-south", ((50., 0.),), (50., 100.), ()),
        AnnotationRouteRequest("west-east", ((0., 50.),), (100., 50.), ()),
    )
    with pytest.raises(ValueError, match="joint leader planning exhausted"):
        routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.), repair_future_conflicts=True)


def test_real_source_e101_frozen_paper_routes_remain_complete_and_clear() -> None:
    import json
    from pathlib import Path
    from app.services.generators.orthogonal_annotation_route import CircularAnnotationObstacle

    data = json.loads((Path(__file__).parents[1] / "fixtures/phase28i_rcp_joint_requests.json").read_text())
    requests = tuple(AnnotationRouteRequest(
        row["source_id"], tuple(map(tuple, row["anchors"])), tuple(row["landing"]),
        tuple(tuple(data["obstacles"][index]) for index in row["obstacles"]),
        tuple(row["landing_start"]) if row["landing_start"] else None,
        tuple(tuple(map(tuple, points)) for points in row["preferred_routes"]),
        tuple(CircularAnnotationObstacle(tuple(circle["center"]), circle["radius"])
              for circle in row["circular_obstacles"]),
    ) for row in data["requests"])
    assert len(requests) == 25
    bounds = tuple(data["bounds_mm"])
    planned = route_orthogonal_annotations(requests, bounds=bounds)
    assert set(planned) == {row.source_id for row in requests}
    for row in requests:
        points = planned[row.source_id]
        assert points[0] in row.anchors and points[-1] == row.landing
        if row.landing_start:
            assert points[-2] == row.landing_start
        obstacles = (*row.obstacles, *((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                    for key, other in planned.items() if key != row.source_id
                    for a, b in zip(other, other[1:]) if math.dist(a, b) > .01))
        for a, b in zip(points, points[1:]):
            assert a[0] == b[0] or a[1] == b[1]
            assert all(bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3] for p in (a, b))
            if math.dist(a, b) <= .01:
                continue
            assert all(max(a[0], b[0]) < x0 - 1 or min(a[0], b[0]) > x1 + 1
                       or max(a[1], b[1]) < y0 - 1 or min(a[1], b[1]) > y1 + 1
                       for x0, y0, x1, y1 in obstacles), row.source_id
            for circle in row.circular_obstacles:
                dx, dy = b[0] - a[0], b[1] - a[1]
                cx, cy = circle.center
                t = max(0., min(1., ((cx - a[0]) * dx + (cy - a[1]) * dy) / (dx * dx + dy * dy)))
                assert math.dist((a[0] + t * dx, a[1] + t * dy), (cx, cy)) > circle.radius + 1 + 1e-9


def test_joint_retry_queue_does_not_starve_pending_geometry_plans(monkeypatch) -> None:
    from collections import deque
    import app.services.generators.orthogonal_annotation_route as routing

    front_insertions = []
    popped = []

    class ObservedQueue(deque):
        def extendleft(self, values):
            values = tuple(values)
            front_insertions.extend(values)
            super().extendleft(values)

        def popleft(self):
            plan = super().popleft()
            popped.append(plan)
            return plan

    # Real incompatible boundary-to-boundary paths must remain a failure.
    # Observing the scheduler does not replace or mock any geometric result.
    requests = (
        AnnotationRouteRequest("north-south", ((50., 0.),), (50., 100.), ()),
        AnnotationRouteRequest("west-east", ((0., 50.),), (100., 50.), ()),
    )
    monkeypatch.setattr(routing, "deque", ObservedQueue)
    with pytest.raises(ValueError, match="joint leader planning exhausted"):
        routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.), repair_future_conflicts=True)
    assert not front_insertions, "New reorder branches must not jump ahead of queued geometry plans"
    assert any(reservations for _, reservations in popped)
    assert len(popped) <= 24


def test_joint_reservations_stop_constraining_future_after_actual_route_is_planned(monkeypatch) -> None:
    import sys
    import app.services.generators.orthogonal_annotation_route as routing

    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()),
        AnnotationRouteRequest("horizontal", ((20., 50.),), (80., 50.),
                               ((0., 0., 100., 20.), (0., 80., 100., 100.))),
        AnnotationRouteRequest("upper", ((30., 70.),), (70., 70.), ()),
    )
    observed = []
    previous = sys.getprofile()

    def profile(frame, event, _arg):
        if event != "call" or frame.f_code is not route_orthogonal_annotation.__code__:
            return
        owner = frame.f_back
        while owner and owner.f_code is not route_orthogonal_annotations.__code__:
            owner = owner.f_back
        if owner is None:
            return
        state = owner.f_locals
        reservations = state.get("reservations", ())
        planned = state.get("planned", {})
        if not any(key in planned for key, _ in reservations):
            return
        # Only unresolved reservations belong to the future. Actual prior ink
        # has its own obstacle inventory, even if a provisional path changed.
        expected = tuple((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                         for key, points in reservations if key != state["index"] and key not in planned
                         for a, b in zip(points, points[1:]) if math.dist(a, b) > .01)
        observed.append((state["future"], expected))

    def limited_reorder(*args, **kwargs):
        owner = sys._getframe(1)
        while owner and owner.f_code is not route_orthogonal_annotations.__code__:
            owner = owner.f_back
        assert owner is not None, "Reservation sentinel must run inside the joint planner"
        if (args[0] == requests[0].anchors and owner.f_locals.get("planned", {}).get(1)
                and kwargs.get("obstacles") and not owner.f_locals.get("reservations")):
            raise routing.AnnotationRoutingBudgetExceeded("exercise reservation rather than first reorder")
        return route_orthogonal_annotation(*args, **kwargs)

    monkeypatch.setattr(routing, "route_orthogonal_annotation", limited_reorder)
    sys.setprofile(profile)
    try:
        plan = route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.))
    finally:
        sys.setprofile(previous)
    assert observed, "Must inspect an exercised reservation retry, not declaration alone"
    assert all(actual == expected for actual, expected in observed)
    assert set(plan) == {row.source_id for row in requests}
    for row in requests:
        assert plan[row.source_id][0] in row.anchors and plan[row.source_id][-1] == row.landing
        for a, b in zip(plan[row.source_id], plan[row.source_id][1:]):
            assert a[0] == b[0] or a[1] == b[1]
            for key, points in plan.items():
                if key == row.source_id:
                    continue
                for c, d in zip(points, points[1:]):
                    assert (max(a[0], b[0]) < min(c[0], d[0]) - 1
                            or min(a[0], b[0]) > max(c[0], d[0]) + 1
                            or max(a[1], b[1]) < min(c[1], d[1]) - 1
                            or min(a[1], b[1]) > max(c[1], d[1]) + 1)


def test_joint_leader_retries_a_budget_limited_prior_fence_but_not_static_uncertainty(monkeypatch) -> None:
    import app.services.generators.orthogonal_annotation_route as routing

    original = routing.route_orthogonal_annotation
    requests = (
        AnnotationRouteRequest("vertical", ((50., 10.),), (50., 90.), ()),
        AnnotationRouteRequest("horizontal", ((20., 50.),), (80., 50.),
                               ((0., 0., 100., 20.), (0., 80., 100., 100.))),
    )
    limited = []

    def budget_limited(anchors, landing, *, bounds, obstacles, clearance_mm, circular_obstacles=()):
        if anchors == requests[1].anchors and (50., 10., 50., 90.) in obstacles:
            limited.append(anchors)
            raise routing.AnnotationRoutingBudgetExceeded("exploration limit")
        return original(anchors, landing, bounds=bounds, obstacles=obstacles, clearance_mm=clearance_mm,
                        circular_obstacles=circular_obstacles)

    monkeypatch.setattr(routing, "route_orthogonal_annotation", budget_limited)
    plan = routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.))
    assert limited and set(plan) == {"vertical", "horizontal"}
    assert plan["vertical"] != ((50., 10.), (50., 90.))
    for row in requests:
        points = plan[row.source_id]
        assert points[0] in row.anchors and points[-1] == row.landing
        other = next(route for key, route in plan.items() if key != row.source_id)
        obstacles = (*row.obstacles, *((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
                                       for a, b in zip(other, other[1:])))
        for a, b in zip(points, points[1:]):
            assert a[0] == b[0] or a[1] == b[1]
            assert all(max(a[0], b[0]) < left - 1 or min(a[0], b[0]) > right + 1
                       or max(a[1], b[1]) < bottom - 1 or min(a[1], b[1]) > top + 1
                       for left, bottom, right, top in obstacles)

    def static_uncertainty(*args, **kwargs):
        raise routing.AnnotationRoutingBudgetExceeded("static exploration limit")

    monkeypatch.setattr(routing, "route_orthogonal_annotation", static_uncertainty)
    with pytest.raises(routing.AnnotationRoutingBudgetExceeded, match="static exploration limit"):
        routing.route_orthogonal_annotations(requests, bounds=(0., 0., 100., 100.))


@pytest.mark.parametrize("mutation", ["anchor", "obstacle", "bounds", "landing"])
def test_joint_leader_rejects_invalid_geometry_even_with_a_preferred_path(mutation: str) -> None:
    anchors = ((10., 20.),)
    landing, start = (90., 30.), (86., 30.)
    obstacles = ()
    bounds = (0., 0., 100., 100.)
    if mutation == "anchor":
        anchors = ((float("nan"), 20.),)
    elif mutation == "obstacle":
        obstacles = ((50., 20., 40., 30.),)
    elif mutation == "bounds":
        bounds = (0., 0., 100., 0.)
    else:
        start = (86., 29.)
    row = AnnotationRouteRequest("fixture", anchors, landing, obstacles, landing_start=start,
        preferred_routes=(((10., 20.), (86., 20.), (86., 30.), landing),))
    with pytest.raises(ValueError, match="Invalid paper annotation"):
        route_orthogonal_annotations((row,), bounds=bounds)
