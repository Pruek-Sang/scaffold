"""Designed pipe routes, checked by a sampling measurement that shares no code with the design."""
from copy import deepcopy
from dataclasses import replace
from itertools import pairwise

import pytest

from app.services.bim_lapin.pipe_route_review import review_routes
from app.services.generators.sanitary_route_model import (
    SanitaryFixture,
    SanitaryNode,
    SanitaryRouteModel,
    SanitarySegment,
)
from app.services.mep_materializer import _grade_review, _sanitary_segment_geometry
from app.services.pipe_review import pipe_problems
from app.services.sanitary_route_design import VERSION, design_routes
from tests.helpers.pipe_truth import check_pipes


def _house():
    """One wet room of 3 x 2.5 m in a 6 x 5 m frame, with every body the pipes must avoid."""
    corners = [(1.0, 1.0), (7.0, 1.0), (7.0, 6.0), (1.0, 6.0)]
    sides = list(zip(corners, corners[1:] + corners[:1], strict=True))
    ring = [list(p) for p in corners]
    room = [[1.0, 1.0], [4.0, 1.0], [4.0, 3.5], [1.0, 3.5]]
    post = {"width_m": 0.2, "depth_m": 0.2}
    walls = [*sides, ((4.0, 1.0), (4.0, 3.5)), ((1.0, 3.5), (4.0, 3.5))]
    middle = ((1.0, 2.2), (7.0, 2.2))
    beam = {"width_m": 0.2, "depth_m": 0.35, "top_z_m": 0.35}
    return {
        "storeys": [{"id": "F1", "elevation_m": 0.5, "storey_height_m": 2.8}],
        "lineage": {"design_run_id": "run"},
        "beams": [{"id": f"GB{i}", "start_m": a, "end_m": b, **beam} for i, (a, b) in enumerate([*sides, middle])],
        "roof_tie_beams": [{"id": f"RB{i}", "start_m": a, "end_m": b, "width_m": 0.15, "depth_m": 0.3, "top_z_m": 3.4}
                           for i, (a, b) in enumerate([*sides, middle])],
        "slabs": [{"id": "S1", "exterior_m": ring, "holes_m": [], "z_top_m": 0.5, "thickness_m": 0.15}],
        "ceilings": [{"id": "C1", "exterior_m": room, "holes_m": [], "z_top_m": 3.1, "thickness_m": 0.02}],
        "columns": [{"id": f"C{i}", "x_m": x, "y_m": y, **post, "z_bottom_m": 0.5, "height_m": 2.6}
                    for i, (x, y) in enumerate(corners)],
        "pedestals": [{"id": f"P{i}", "x_m": x, "y_m": y, **post, "z_bottom_m": -0.5, "height_m": 1.0}
                      for i, (x, y) in enumerate(corners)],
        "foundations": [{"id": f"F{i}", "center_m": [x, y], "width_m": 0.9, "length_m": 0.9, "depth_m": 0.25,
                         "top_z_m": -0.5} for i, (x, y) in enumerate(corners)],
        "king_posts": [{"id": f"K{i}", "x_m": x, "y_m": y, **post, "z_bottom_m": 3.4, "z_top_m": 4.4}
                       for i, (x, y) in enumerate(corners)],
        "roof_planes": [{"id": "R1", "polygon_m": [[0, 0], [8, 0], [8, 7], [0, 7]], "normal": [0, 0, 1],
                         "vertices_wcs_m": [[0, 0, 4.5], [8, 0, 4.5], [8, 7, 4.5], [0, 7, 4.5]], "thickness_m": 0.05,
                         "eave_z_m": 4.5, "ridge_z_m": 4.5}],
        "walls": [{"id": f"W{i}", "start_m": a, "end_m": b, "thickness_m": 0.1} for i, (a, b) in enumerate(walls)],
        "openings": [{"id": "D1", "host_wall_id": "W5", "center_m": [3.4, 3.5], "angle_deg": 0.0, "width_m": 0.8,
                      "z_bottom_m": 0.5, "height_m": 2.0}],
        "spaces": [{"id": "space", "floor_id": "F1", "polygon_m": room}],
    }


def _draft():
    """The plan draft: every fixture runs to one stack and no point has a level."""
    places = [("WC", "water_closet", 1.5, 1.8, 100, 20), ("LAV", "lavatory", 2.4, 1.4, 50, 20),
              ("FD", "floor_drain", 2.9, 2.9, 50, 0)]
    common = {"source_status": "derived_preliminary", "floor_number": 1}
    fixtures = [SanitaryFixture(
        fixture_id=key, fixture_type=kind, label=key, room_id="R", room_name="Bath", x_m=x, y_m=y,
        drain_diameter_mm=drain, supply_diameter_mm=supply, vent_diameter_mm=50, dfu=1, wsfu=1,
        slope_label="1:50" if drain == 50 else "1:100", **common) for key, kind, x, y, drain, supply in places]
    ends = {"main_stack": (1.5, 2.8), "vent_to_roof": (1.5, 3.2), "water_supply": (4.6, 2.9), "septic_tank": (0.2, 2.8),
            "cleanout": (1.2, 2.6)}
    nodes = [SanitaryNode(kind, kind, kind, x, y, 1, "derived_preliminary") for kind, (x, y) in ends.items()]

    def pipe(key, system, points, size, slope=None, direction="toward main stack", owner=None):
        return SanitarySegment(key, system, key, points, size, slope, direction, "PVC", owner,
                               "derived_preliminary", floor_number=1)

    segments = []
    for index, fixture in enumerate(fixtures, 1):
        start, stack = (fixture.x_m, fixture.y_m), ends["main_stack"]
        system = "soil" if fixture.drain_diameter_mm == 100 else "drain"
        segments.append(pipe(f"{system.upper()}-0{index}", system, [start, (start[0], stack[1]), stack],
                             fixture.drain_diameter_mm, fixture.slope_label, owner=fixture.fixture_id))
        vent, supply = ends["vent_to_roof"], ends["water_supply"]
        segments.append(pipe(f"VENT-0{index}", "vent", [start, (start[0], vent[1]), vent], 50,
                             direction="vent to roof", owner=fixture.fixture_id))
        if fixture.supply_diameter_mm:
            segments.append(pipe(f"SUPPLY-0{index}", "supply", [supply, (start[0], supply[1]), start], 20,
                                 direction="to fixture", owner=fixture.fixture_id))
    segments.append(pipe("STACK-OUT-01", "soil", [ends["main_stack"], ends["septic_tank"]], 100, "1:100",
                         "toward septic/tank"))
    return SanitaryRouteModel("scaffold.sanitary_route_model/1", "derived_preliminary", [], fixtures, nodes, segments, [])


def _scene(house, model):
    pipes = [{"id": s.segment_id, "dn_mm": s.diameter_mm, "system": s.system_class,
              "points": [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]} for s in model.segments]
    scene = {**house, "sanitary": {"pipes": pipes, "missing_z": 0, "schematic_ids": [], "model_hash": "h"}}
    scene["pipe_route_review"] = review_routes(scene, None)
    return scene


@pytest.fixture(scope="module")
def designed():
    draft = _draft()
    model = design_routes(draft, _house())
    assert model is not draft and all(s.elevations_m for s in model.segments), model.source_notes
    return model


def test_every_route_gets_a_height_and_clears_the_house(designed):
    scene = _scene(_house(), designed)
    facts, review = check_pipes(scene), scene["pipe_route_review"]
    assert facts["overlaps"] == [] and review["clashes"] == []
    assert review["pipe_pairs"] == {"expected": facts["pairs"], "tested": facts["pairs"]}
    legs = [len(p["points"]) - 1 for p in scene["sanitary"]["pipes"]]
    expected = (sum(legs) ** 2 - sum(n ** 2 for n in legs)) // 2
    assert review["leg_pairs"] == {"expected": expected, "tested": expected}
    assert facts["leg_pairs"] == expected > facts["pairs"]
    for group in ("joints", "penetrations"):
        assert len({r["id"] for r in review[group]}) == len(review[group])
        assert all(r["diameters_mm"] and r["xyz_m"] for r in review[group])
    broken = deepcopy(scene)
    broken["pipe_route_review"]["leg_pairs"]["tested"] -= 1
    assert pipe_problems(broken, scene)[0]
    assert review["joints"] and {row["category"] for row in review["penetrations"]} == {
        "slabs", "ceilings", "roof_planes"}
    assert pipe_problems(scene, scene) == ([], [])


def test_sleeves_follow_physical_crossings_not_number_of_axis_vertices():
    pipe = {"id": "SOIL-02", "system": "soil", "dn_mm": 100, "outer_diameter_mm": 114,
            "points": [(2., 3., .5), (2., 3., .31), (2., 3., .1), (3., 3., .1), (3., 3., .5)]}
    scene = {**_house(), "sanitary": {"model_hash": "h", "pipes": [pipe]}}
    result = review_routes(scene, None)
    assert result["clashes"] == []
    a, b = result["penetrations"]
    assert a["legs"] == [0, 1] and b["legs"] == [3]
    assert a["element_id"] == b["element_id"] == "S1"
    assert a["xyz_m"][:2] == [2., 3.] and b["xyz_m"][:2] == [3., 3.]
    assert a["diameters_mm"] == [114] and a["id"] != b["id"]
    # A roof crossing split exactly at the surface is still a crossing.
    pipe["points"] = [(2., 3., 4.), (2., 3., 4.5), (2., 3., 5.)]
    roof, = review_routes(scene, None)["penetrations"]
    assert roof["category"] == "roof_planes" and roof["xyz_m"] == [2., 3., 4.5]
    pipe["points"][-1] = (2., 3., 4.3)
    assert not review_routes(scene, None)["penetrations"]


def test_drains_keep_their_grade_and_branches_join_one_main(designed):
    segments = {s.segment_id: s for s in designed.segments}
    assert {"STACK-OUT-01", "VENT-MAIN-01", "SUPPLY-MAIN-01"} == {
        key for key, s in segments.items() if s.fixture_id is None}
    for segment in segments.values():
        points, length, basis = _sanitary_segment_geometry(segment)
        assert basis == "source_xyz_centerline" and length > 0
        assert segment.source_ref["route_design"]["version"] == VERSION
        if segment.system_class in {"soil", "drain"}:
            assert _grade_review(segment, points, basis) == "consistent", segment.segment_id
    assert len({s.display_id for s in segments.values()}) == len(segments) and all(
        s.display_id for s in segments.values())


def test_the_same_source_gives_the_same_routes(designed):
    again = design_routes(_draft(), _house())
    assert again.to_payload()["model_hash"] == designed.to_payload()["model_hash"]


def test_supplied_and_two_storey_routes_are_never_changed():
    draft = _draft()
    supplied = replace(draft, segments=[replace(draft.segments[0], source_status="source"), *draft.segments[1:]])
    leveled = replace(draft, segments=[
        replace(draft.segments[0], elevations_m=[0.0] * len(draft.segments[0].points)), *draft.segments[1:]])
    for model in (supplied, leveled):
        assert design_routes(model, _house()) is model
    tall = _house()
    tall["storeys"] = tall["storeys"] * 2
    assert design_routes(draft, tall) is draft


def test_a_house_without_a_clear_path_keeps_its_draft_and_says_why():
    house = _house()
    house["foundations"].append(
        {"id": "block", "center_m": [1.0, 2.8], "width_m": 0.6, "length_m": 3.0, "depth_m": 3.0, "top_z_m": 0.3})
    draft = _draft()
    model = design_routes(draft, house)
    assert model.segments == draft.segments
    assert "not designed" in model.source_notes[-1]


def _moved(scene, key, change):
    moved = deepcopy(scene)
    pipe = next(p for p in moved["sanitary"]["pipes"] if p["id"] == key)
    pipe["points"] = change(pipe["points"])
    moved["pipe_route_review"] = review_routes(moved, None)
    return moved


def test_a_pipe_inside_a_beam_and_a_second_crossing_are_named(designed):
    scene = _scene(_house(), designed)
    # A lane through the tie beams: both lie at the same level.
    beam = _moved(scene, "SUPPLY-MAIN-01", lambda p: [(x, y, 3.25) for x, y, _ in p])
    problems, _ = pipe_problems(beam, scene)
    assert any("SUPPLY-MAIN-01" in text and "roof_tie_beams" in text for text in problems), problems
    assert check_pipes(beam)["overlaps"]
    # Two joined pipes that also meet away from their joint must not hide behind the joint.
    crossing = deepcopy(scene)
    crossing["sanitary"]["pipes"] = [
        {"id": "A", "dn_mm": 50, "points": [(2.0, 4.5, 2.0), (5.0, 4.5, 2.0)]},
        {"id": "B", "dn_mm": 50, "points": [(2.0, 4.5, 2.0), (2.0, 5.0, 2.0), (3.0, 5.0, 2.0), (3.0, 4.0, 2.0)]}]
    review = review_routes(crossing, None)
    assert len(review["joints"]) == 1
    clash = review["clashes"][0]
    assert (clash["pipe_id"], clash["leg"], clash["other_pipe_id"], clash["other_leg"]) == ("A", 0, "B", 2)
    assert len(check_pipes(crossing)["overlaps"]) == 1


@pytest.mark.parametrize("lost", ["pair", "solid", "height", "pipe", "hash"])
def test_lost_route_evidence_is_a_failure(designed, lost):
    scene = _scene(_house(), designed)
    source, review = deepcopy(scene), scene["pipe_route_review"]
    if lost == "pair":
        review["pipe_pairs"]["tested"] -= 1
    elif lost == "solid":
        review["leg_solid_tests"]["tested"] -= 1
    elif lost == "height":
        scene["sanitary"]["missing_z"] = 1
    elif lost == "pipe":
        scene["sanitary"]["pipes"].pop()
    else:
        review["source_model_hash"] = "other"
    assert pipe_problems(scene, source)[0]


def test_a_run_that_lost_its_designed_routes_fails(designed):
    source = _scene(_house(), designed)
    scene = {key: value for key, value in source.items() if key != "pipe_route_review"}
    assert pipe_problems(scene, source)[0]


@pytest.mark.parametrize("damage", ["run", "coordinate", "joints", "penetrations", "clash", "solid-count"])
def test_measured_review_is_bound_to_one_complete_model(designed, damage):
    scene = _scene(_house(), designed)
    source = deepcopy(scene)
    review = scene["pipe_route_review"]
    if damage == "run":
        review["run_id"] = "borrowed"
    elif damage == "coordinate":
        scene["sanitary"]["pipes"][0]["points"][0] = (0.0, 0.0, None)
    elif damage == "solid-count":
        review["leg_solid_tests"] = {k: len(scene["sanitary"]["pipes"]) for k in ("tested", "expected")}
    elif damage == "clash":
        scene = _moved(scene, "SUPPLY-MAIN-01", lambda p: [(x, y, 3.25) for x, y, _ in p])
        assert scene["pipe_route_review"]["clashes"]
        scene["pipe_route_review"]["clashes"].clear()
    else:
        assert review[damage]
        review[damage].pop()
    assert pipe_problems(scene, source)[0]


def test_supply_cannot_join_a_drain_at_a_shared_vertex():
    scene = _house()
    scene["sanitary"] = {"model_hash": "m", "schematic_ids": [], "pipes": [
        {"id": "feed", "system": "supply", "dn_mm": 20, "points": [(2., 4., 2.), (3., 4., 2.)]},
        {"id": "soil", "system": "soil", "dn_mm": 100, "points": [(3., 4., 2.), (3., 5., 2.)]},
    ]}
    report = review_routes(scene, None)
    assert not report["joints"] and any(row["kind"] == "pipe" for row in report["clashes"])
    assert check_pipes(scene)["overlaps"]
    feed, soil = scene["sanitary"]["pipes"]
    soil.update(system="supply", dn_mm=20, points=[(3., 4., 2.), (2.99, 4., 2.)])
    assert any(row["kind"] == "pipe" for row in review_routes(scene, None)["clashes"])
    soil.update(points=[(2., 4.025, 2.), (3., 4.025, 2.)], outer_diameter_mm=32)
    feed.update(outer_diameter_mm=32)
    assert check_pipes(scene)["overlaps"]
    assert any(row["kind"] == "pipe" for row in review_routes(scene, None)["clashes"])
    feed["points"][0] = (2., 4., None)
    with pytest.raises(ValueError, match="XYZ"):
        review_routes(scene, None)


def test_sloped_rafter_clearance_uses_the_profile_at_each_station():
    from app.services.bim_lapin.pipe_route_review import body_distance, route_solids

    scene = {"roof_details": [{
        "id": "R1", "kind": "roof_member", "origin_m": [1, 2, 0], "direction_xy": [0, 1],
        "width_m": 0.1, "profile_sz_m": [[0, 2], [2, 4], [2, 4.2], [0, 2.2]],
    }]}
    body, = route_solids(scene, None)
    assert body_distance((1.05, 3, 2.2), (1.05, 3, 2.5), body)[0] == pytest.approx(0.5 / 2**0.5)
    gap, p, q = body_distance((1.05, 3, 2.2), (1.05, 3, 3.1), body)
    assert gap == 0 and p == q and p[0] == pytest.approx(1.05) and 3.0 <= p[2] <= 3.1
    assert body_distance((1.3, 3, 2.2), (1.3, 3, 3.1), body)[0] == pytest.approx(0.2)


def test_downpipe_radius_counts_in_rainwater_clearance():
    from app.services.bim_lapin.pipe_route_review import body_distance, route_solids

    scene = {"roof_details": [{
        "id": "D1", "kind": "rain_pipe", "origin_m": [1, 2, 3], "direction": [0, 0, -1],
        "length_m": 3, "radius_m": 0.05,
    }]}
    body, = route_solids(scene, None)
    gap, p, q = body_distance((1.1, 1, 2), (1.1, 3, 2), body)
    assert gap == pytest.approx(0.05)
    assert p == pytest.approx((1.1, 2, 2)) and q == pytest.approx((1.05, 2, 2))


def test_vent_avoids_a_rafter_and_moves_only_the_derived_terminal():
    house = _house()
    house["roof_details"] = [{
        "id": "R1:RF1", "kind": "roof_member", "origin_m": [1.45, 1, 0], "direction_xy": [0, 1],
        "width_m": 0.1, "profile_sz_m": [[0, 4.2], [4, 4.2], [4, 4.4], [0, 4.4]],
    }]
    model = _draft()
    designed = design_routes(model, house)
    vent, = [s for s in designed.segments if s.segment_id == "VENT-MAIN-01"]
    terminal, = [n for n in designed.nodes if n.node_type == "vent_to_roof"]
    assert (terminal.x_m, terminal.y_m) == vent.points[-1] != (1.5, 3.2)
    assert not _scene(house, designed)["pipe_route_review"]["clashes"]
    locked = replace(model, nodes=[replace(n, source_status="explicit_design_input")
                                  if n.node_type == "vent_to_roof" else n for n in model.nodes])
    assert design_routes(locked, house).segments == locked.segments


def test_soil_stack_requires_downward_axis_and_never_counts_symbol_length():
    riser = replace(_draft().segments[0], points=[(2., 1.), (2., 1.)], elevations_m=[2.2, -.6],
                    floor_number=None, start_floor_number=1, end_floor_number=2, direction_label="vertical riser")
    points, length, basis = _sanitary_segment_geometry(riser)
    assert length == pytest.approx(2.8)
    assert basis == "source_xyz_centerline" and _grade_review(riser, points, basis) == "vertical"
    assert _grade_review(riser, points[::-1], basis) == "needs_geometry"
    assert _grade_review(riser, [points[0], dict(points[1], x_m=2.25)], basis) == "needs_geometry"
    assert _grade_review(riser, points, "schematic_riser") == "schematic"


def test_hip_never_fills_in_missing_stacks_or_overwrites_provided_heights():
    from app.services.sanitary_route_design import HIP_VERSION

    scene = dict(_house(), sanitary_route_design_version=HIP_VERSION)
    scene["storeys"] = [dict(scene["storeys"][0], floor_number=i, elevation_m=z) for i, z in ((1, 0), (2, 3))]
    draft = _draft()
    result = design_routes(draft, scene)
    assert result.segments == draft.segments and "three risers" in result.source_notes[-1]
    supplied = replace(draft, segments=[replace(draft.segments[0], elevations_m=[1., None, None])])
    assert design_routes(supplied, scene) is supplied


def _two_floors(beam_bottom):
    """The wet room twice, one above the other. A beam crosses the space over the lower ceiling."""
    from app.services.sanitary_route_design import HIP_VERSION

    house, draft, rise = _house(), _draft(), 3.2
    floors = [("F1", 1, 0.5), ("F2", 2, 0.5 + rise)]
    ring, room = house["slabs"][0]["exterior_m"], house["ceilings"][0]["exterior_m"]
    house.update(
        sanitary_route_design_version=HIP_VERSION,
        storeys=[{"id": key, "floor_number": n, "elevation_m": z, "storey_height_m": rise} for key, n, z in floors],
        slabs=[{"id": f"S{n}", "exterior_m": ring, "holes_m": [], "z_top_m": z, "thickness_m": 0.15}
               for _, n, z in floors],
        ceilings=[{"id": f"C{n}", "exterior_m": room, "holes_m": [], "z_top_m": z + 2.41, "thickness_m": 0.01}
                  for _, n, z in floors],
        spaces=[{"id": f"R{n}", "floor_id": key, "polygon_m": room} for key, n, _ in floors],
        openings=[{**house["openings"][0], "id": f"D{n}", "floor_id": key, "opening_type": "door", "z_bottom_m": z}
                  for key, n, z in floors])
    house["beams"].append({"id": "B2", "start_m": (1.0, 2.35), "end_m": (7.0, 2.35), "width_m": 0.2,
                           "depth_m": 3.7 - beam_bottom, "top_z_m": 3.7})
    for key in ("roof_tie_beams", "king_posts"):
        for row in house[key]:
            for field in ("top_z_m", "z_bottom_m", "z_top_m"):
                if field in row:
                    row[field] += rise
    roof = house["roof_planes"][0]
    roof.update(vertices_wcs_m=[[x, y, z + rise] for x, y, z in roof["vertices_wcs_m"]],
                eave_z_m=4.5 + rise, ridge_z_m=4.5 + rise)
    ends = {"soil": (1.5, 2.8), "vent": (1.5, 3.2), "supply": (3.6, 3.2)}
    fixtures, segments = [], []
    for _, n, _z in floors:
        fixtures += [replace(f, fixture_id=f"{f.fixture_id}{n}", floor_number=n) for f in draft.fixtures]
        for row in draft.segments[:-1]:
            here = next(f for f in draft.fixtures if f.fixture_id == row.fixture_id)
            end = ends["soil" if row.system_class == "drain" else row.system_class]
            path = [(here.x_m, here.y_m), (here.x_m, end[1]), end]
            segments.append(replace(
                row, segment_id=f"{row.segment_id}-F{n}", fixture_id=f"{row.fixture_id}{n}", floor_number=n,
                points=path[::-1] if row.system_class == "supply" else path))
    size = {"soil": 100, "vent": 50, "supply": 20}
    segments += [replace(
        draft.segments[-1], segment_id=f"{kind.upper()}-RISER", system_class=kind, points=[at, at], floor_number=None,
        diameter_mm=size[kind], direction_label="vertical riser", start_floor_number=1, end_floor_number=2,
    ) for kind, at in ends.items()]
    segments += [replace(draft.segments[-1], points=[ends["soil"], (0.2, 2.8)]),
                 replace(draft.segments[-1], segment_id="VENT-ROOF-OFFSET", system_class="vent", diameter_mm=50,
                         slope_label=None, points=[ends["vent"], (2.2, 3.2)], floor_number=2)]
    nodes = [replace(n, x_m=ends["supply"][0], y_m=ends["supply"][1]) if n.node_type == "water_supply" else n
             for n in draft.nodes]
    return house, replace(draft, fixtures=fixtures, nodes=nodes, segments=segments)


@pytest.mark.parametrize("beam_bottom, hidden", [(3.45, True), (2.80, False)])
def test_upper_drains_hide_over_the_lower_ceiling_unless_a_beam_is_there(beam_bottom, hidden):
    from app.services.sanitary_route_design import _Router, _two_storeys

    house, draft = _two_floors(beam_bottom)
    pipes = _two_storeys(draft, house, _Router(house, None))
    assert len({p.segment.segment_id for p in pipes}) == len(draft.segments) + 4  # Two headers on each floor.
    lower = [(p, a, b) for p in pipes for a, b in zip(p.points, p.points[1:])
             if a[:2] != b[:2] and 1.5 < min(a[2], b[2]) < 3.55]
    assert {p.group for p, _, _ in lower} == {"drain", "vent", "supply"}
    board, slab = 2.91, 3.55
    for pipe, a, b in lower:
        assert max(a[2], b[2]) + pipe.radius < slab
        assert not hidden or min(a[2], b[2]) - pipe.radius > board, pipe.segment.segment_id
        if pipe.group == "drain":
            fall = (a[2] - b[2]) / (abs(a[0] - b[0]) + abs(a[1] - b[1]))
            assert fall >= (0.01 if pipe.segment.diameter_mm == 100 else 0.02) - 1e-6
    drains = [min(a[2], b[2]) + p.radius for p, a, b in lower if p.group == "drain"]
    assert hidden or max(drains) < beam_bottom
    designed = design_routes(draft, house)
    assert all(s.elevations_m for s in designed.segments), designed.source_notes


def test_a_half_landing_beam_is_an_obstacle_and_not_the_soffit():
    from app.services.sanitary_route_design import _Router, _two_storeys

    house, draft = _two_floors(2.80)
    before = _two_storeys(draft, house, _Router(house, None))
    house["beams"].append({"id": "LANDING", "start_m": (5.5, 4.6), "end_m": (7.0, 4.6), "width_m": 0.2,
                           "depth_m": 0.35, "top_z_m": 2.1})
    after = _two_storeys(draft, house, _Router(house, None))
    assert [(p.segment.segment_id, p.points) for p in after] == [(p.segment.segment_id, p.points) for p in before]


@pytest.mark.parametrize("mirror", [False, True])
def test_supply_header_starts_beside_the_beam_over_its_fixture(mirror):
    """The connection stands on the wall face, under the edge beam that carries the wall."""
    from app.services.sanitary_route_design import _overhead, _Router

    house, draft, lane = _house(), _draft(), 2.7
    wall_y, inner = (3.44, -1) if mirror else (1.06, 1)
    edge = 3.5 if mirror else 1.0
    house["beams"].append({"id": "EDGE", "start_m": (1.0, edge + inner * .05), "end_m": (7.0, edge + inner * .05),
                           "width_m": 0.2, "depth_m": 0.4, "top_z_m": 2.9})
    router = _Router(house, None)
    supply = next(s for s in draft.segments if s.system_class == "supply")
    top = (3.6, 2.4, lane)
    router.add(replace(supply, segment_id="RISER"), "supply", [top, (3.6, 2.4, 3.0)])
    _overhead(router, "supply", replace(supply, segment_id="MAIN"), [(supply, [(2.0, wall_y, 1.0)])], top, lane,
              house["spaces"], at_riser=True)
    main, branch = router.pipes[-2:]
    assert main.points[0] == top and branch.points[-1] == (2.0, wall_y, 1.0)
    level = [p for pipe in (main, branch) for p in pipe.points if p[2] == lane]
    assert all((p[1] - edge) * inner >= .15 + branch.radius for p in level), level


@pytest.mark.parametrize("mirror", [False, True])
def test_upper_drain_bends_around_fixed_vent_stack(mirror):
    from app.services.sanitary_route_design import _Router, _drain_branches

    def xy(x, y):
        return (8 - x if mirror else x, y)

    router = _Router(_house(), None)
    draft = _draft()
    soil = replace(draft.segments[-1], points=[xy(2., 2.), xy(2., 1.)])
    stack = (*xy(2., 2.), 2.2)
    router.add(soil, "drain", [stack, (*xy(2., 2.), -.1)])
    router.add(draft.segments[1], "vent", [(*xy(2., 2.5), 2.), (*xy(2., 2.5), 3.)])
    branch = replace(draft.segments[0], points=[xy(2., 3.), xy(2., 2.)], floor_number=2)
    _drain_branches(router, soil, [branch], 2.8, 2.65, upper_stack=stack)
    axis = router.pipes[-1].points
    assert axis[0] == (*branch.points[0], 2.8) and axis[-1] == stack
    assert any(p[0] != stack[0] for p in axis)
    assert round(sum(abs(a[0] - b[0]) for a, b in zip(axis, axis[1:])) * 10000) == 3000
    assert all(a[2] > b[2] for a, b in zip(axis, axis[1:]))


def test_vent_joint_does_not_hide_a_nearby_supply_line():
    from app.services.sanitary_route_design import _Router

    router = _Router(_house(), None)
    drain, vent, supply = _draft().segments[:3]
    join = (2., 3., 2.)
    path = [(2., 2., 2.), join]
    router.add(vent, "vent", [(1.6, 3., 2.), (2.4, 3., 2.)])
    assert router.blocked_by(path, .025, "vent", join) is None
    router.add(supply, "supply", [(1.6, 3.02, 2.), (2.4, 3.02, 2.)])
    assert router.blocked_by(path, .025, "vent", join) == f"pipe:{supply.segment_id}"
    router.pipes.clear()
    router.add(drain, "drain", [(2., 3., 1.7), (2., 3., 2.3)])
    assert router.blocked_by(path[::-1], .025, "vent", take_off=join) is None
    router.add(supply, "supply", [(1.6, 3.02, 2.), (2.4, 3.02, 2.)])
    assert router.blocked_by(path[::-1], .025, "vent", take_off=join) == f"pipe:{supply.segment_id}"


@pytest.mark.parametrize("group", ["vent", "supply"])
def test_a_header_starts_at_its_furthest_branch(group):
    """A header first follows the fixture. Its branch may join further along and leave the start open."""
    from types import SimpleNamespace

    from app.services.sanitary_route_design import _trim_open_end

    def pipe(key, points, kind=group):
        return SimpleNamespace(segment=SimpleNamespace(segment_id=key), group=kind, points=list(points))

    line = [(0., 0., 2.), (0., 1., 2.), (1., 1., 2.), (3., 1., 2.), (5., 1., 2.)]
    end = line if group == "vent" else line[::-1]
    far = pipe("B-01", [(0., 0., 0.), (1., 0., 2.), (1., 1., 2.)])
    near = pipe("B-02", [(3., 0., 0.), (3., 1., 2.)])
    # A drain that crosses the open end does not connect to this system.
    drain = pipe("D-01", [(0., 0., 2.), (9., 9., 0.)], "drain")
    router = SimpleNamespace(pipes=[pipe("MAIN", end), far, near, drain])
    _trim_open_end(router, group, "MAIN")
    expected = line[2:] if group == "vent" else line[2:][::-1]
    assert router.pipes[0].points == expected
    _trim_open_end(router, group, "MAIN")
    assert router.pipes[0].points == expected
    alone = SimpleNamespace(pipes=[pipe("MAIN", end)])
    _trim_open_end(alone, group, "MAIN")
    assert alone.pipes[0].points == end


def test_every_designed_header_end_meets_a_branch_or_its_terminal(designed):
    lines = {s.segment_id: [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]
             for s in designed.segments}
    for key, open_end in (("VENT-MAIN-01", 0), ("SUPPLY-MAIN-01", -1)):
        ends = [end for other, line in lines.items() if other != key and other.split("-")[0] == key.split("-")[0]
                for end in (line[0], line[-1])]
        assert any(lines[key][open_end] == pytest.approx(end) for end in ends), key


def _switch(point, normal, height):
    """The placed device and the kept space in front of it, on the test floor."""
    from types import SimpleNamespace

    from app.services.device_fronts import device_fronts

    device = SimpleNamespace(id="SW", label="SW-1", device_type="switch", room_id="R", floor_id=None, x_m=point[0], y_m=point[1],
                             properties={"wall_inward_normal_xy": list(normal), "mounting_height_m": height})
    return device_fronts([device], {"R": "F1"}, {"F1": 0.5})


def _axes(model):
    return [{"id": s.segment_id, "outside_mm": s.diameter_mm,
             "points": [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]} for s in model.segments]


def _drop(model, key):
    """Plan point and middle height of the longest vertical of one pipe."""
    points = next(row["points"] for row in _axes(model) if row["id"] == key)
    a, b = max(((a, b) for a, b in pairwise(points) if a[:2] == b[:2]), key=lambda leg: abs(leg[0][2] - leg[1][2]))
    return a[:2], (a[2] + b[2]) / 2 - 0.5


@pytest.mark.parametrize("key", ["VENT-01", "VENT-02", "SUPPLY-01"])
def test_a_pipe_down_a_wall_moves_beside_a_switch(designed, key):
    from app.services.device_fronts import pipes_in_front

    (x, y), height = _drop(designed, key)
    rows = _switch((x, y), (0.0, 1.0), height)
    assert key in {row["pipe_id"] for row in pipes_in_front(_axes(designed), rows)}
    moved = design_routes(_draft(), {**_house(), "device_fronts": rows})
    assert all(s.elevations_m for s in moved.segments) and pipes_in_front(_axes(moved), rows) == []
    scene = _scene(_house(), moved)
    assert check_pipes(scene)["overlaps"] == [] and scene["pipe_route_review"]["clashes"] == []


def test_a_pipe_without_another_path_stays_and_is_named(designed):
    from app.services.device_fronts import pipes_in_front

    row = {**_switch((2.0, 2.0), (0.0, 1.0), 1.2)[0], "polygon_m": [[0, 0], [8, 0], [8, 7], [0, 7]],
           "z_bottom_m": -2.0, "z_top_m": 9.0}
    same = design_routes(_draft(), {**_house(), "device_fronts": [row]})
    assert _axes(same) == _axes(designed)
    assert {found["label"] for found in pipes_in_front(_axes(same), [row])} == {"SW-1"}


@pytest.mark.parametrize("mirror", [False, True], ids=["left", "right"])
def test_a_header_steps_beside_a_fan_and_keeps_its_length(mirror):
    from types import SimpleNamespace

    from app.services.device_fronts import SPACES_M, device_fronts, pipes_in_front
    from app.services.sanitary_route_design import _overhead, _Router

    def at(x):
        return round(8.0 - x, 4) if mirror else x

    house, draft, lane = _house(), _draft(), 2.7
    house["spaces"][0]["polygon_m"] = [[at(x), y] for x, y in ((1.0, 1.0), (4.0, 1.0), (4.0, 3.5), (1.0, 3.5))]
    vent = next(s for s in draft.segments if s.system_class == "vent")
    foot, end = (at(3.5), 2.4, 1.0), (at(1.3), 3.1, lane)

    def built(fronts, riser=None):
        router = _Router({**house, "device_fronts": fronts}, None)
        if riser:
            router.add(replace(vent, segment_id="COLD"), "supply", [(*riser, 0.6), (*riser, 3.0)])
        router.add(replace(vent, segment_id="RISER"), "vent", [end, (*end[:2], 3.0)])
        _overhead(router, "vent", replace(vent, segment_id="MAIN"), [(vent, [foot])], end, lane, house["spaces"], at_riser=True)
        line = next(p.points for p in router.pipes if p.segment.segment_id == "MAIN")
        return line, sum(abs(a[k] - b[k]) for a, b in pairwise(line) for k in (0, 1))

    plain, length = built([])
    a, b = max(pairwise(plain), key=lambda leg: abs(leg[0][0] - leg[1][0]))
    fan = SimpleNamespace(id="EF", label="EF-1", device_type="ventilation_fan", room_id="R", floor_id=None,
                          x_m=(a[0] + b[0]) / 2, y_m=a[1] + 0.1,
                          properties={"wall_inward_normal_xy": [0.0, -1.0], "mounting_height_m": lane - 0.5})
    rows = device_fronts([fan], {"R": "F1"}, {"F1": 0.5})
    assert pipes_in_front([{"id": "MAIN", "outside_mm": 50, "points": plain}], rows)
    stepped, longer = built(rows)
    assert pipes_in_front([{"id": "MAIN", "outside_mm": 50, "points": stepped}], rows) == []
    # At most two steps to the far side of the kept space.
    assert length - 1e-6 <= longer <= length + 2 * (SPACES_M["ventilation_fan"][2] + 0.1)

    # Two rooms can put a fan on the same line, with a riser between them where one long step would pass.
    # The header steps into the room at each fan, never into the wall behind.
    low, high = sorted((a[0], b[0]))
    pair = device_fronts([SimpleNamespace(**{**vars(fan), "id": f"EF{i}", "x_m": x})
                          for i, x in enumerate((low + 0.45, high - 0.45))], {"R": "F1"}, {"F1": 0.5})
    twice, _ = built(pair, ((low + high) / 2, a[1] - 0.2))
    assert pipes_in_front([{"id": "MAIN", "outside_mm": 50, "points": twice}], pair) == []
    along = [p[1] for p, q in pairwise(twice) if p[1] == q[1] and p[0] != q[0]]
    assert along and max(along) < fan.y_m + 0.165


@pytest.mark.parametrize("normal", [(0.0, 1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0)],
                         ids=["north", "south", "east", "west"])
def test_the_kept_space_of_a_switch_starts_at_the_wall_axis(normal):
    from app.services.device_fronts import pipes_in_front

    row, = _switch((3.0, 3.0), normal, 1.2)
    assert (row["z_bottom_m"], row["z_top_m"]) == pytest.approx((1.6, 1.8))

    def seen(along, side=0.0):
        x, y = 3.0 + normal[0] * along - normal[1] * side, 3.0 + normal[1] * along + normal[0] * side
        return bool(pipes_in_front([{"id": "P", "outside_mm": 20, "points": [(x, y, 0.5), (x, y, 3.0)]}], [row]))

    # The device stands 165 mm off the wall axis and the space ends 375 mm from it.
    assert [seen(-0.15), seen(0.0), seen(0.20), seen(0.23)] == [True, True, True, False]
    assert [seen(0.0, 0.10), seen(0.0, 0.12), seen(0.0, -0.12)] == [True, False, False]
