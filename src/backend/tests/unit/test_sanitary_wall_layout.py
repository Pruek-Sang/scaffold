"""Fixtures stand on their wall with room to use them, on the real geometry of the four V1 houses.

The clearances below are measured here from the drawn rectangles and door sweeps. They do not read the numbers
that the layout rule reports, except where a test compares the two.
"""
from copy import deepcopy
from dataclasses import replace
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, Point, Polygon, box

from app.services.bim_lapin.pipe_route_review import review_routes
from app.services.calculators.disciplines.sanitary import _calc_sanitary
from app.services.calculators.pipe_dimensions import pipe_size
from app.services.calculators.sanitary_placement import fit_counters_to_columns
from app.services.calculators.sanitary_wall_layout import RULE, kitchen_counters, layout_room
from app.services.sanitary_route_design import _port_scope, design_routes

DATA = json.loads((Path(__file__).parents[1] / "fixtures/sanitary_pilot_rooms_20261223.json").read_text())["houses"]
HOUSES = sorted(DATA)
BODY = {"water_closet": (374, 740, 20), "lavatory": (500, 450, 0)}  # Width, depth and rear gap in mm.


def _sanitary(house, rule=RULE, change=None):
    row = deepcopy(DATA[house])
    source = row["sanitary_spatial_source"]
    if rule is not None:
        source["layout_rule"] = deepcopy(rule)
    if change:
        change(source)
    return _calc_sanitary({"occupants": 5, "rooms": row["rooms"], "sanitary_spatial_source": source, "sanitary": {}})


def _rooms(house, sanitary):
    names = {r["id"]: r["name"] for r in DATA[house]["rooms"]}
    found = {}
    for fixture in sanitary["fixtures"]:
        found.setdefault(names[fixture["room_id"]], {})[fixture["fixture_type"]] = fixture
    return found


def _clear(house, room_id):
    points = [(v["x_m"], v["y_m"]) for v in DATA[house]["sanitary_spatial_source"]["boundaries"] if v["room_id"] == room_id]
    x0, y0, x1, y1 = Polygon(points).bounds
    return x0 + 0.1, y0 + 0.1, x1 - 0.1, y1 - 0.1  # Half of a 150 mm wall and 25 mm of finish.


def _body(fixture, back):
    if fixture["fixture_type"] in BODY:
        width, depth, rear = BODY[fixture["fixture_type"]]
    else:
        width, depth, rear = fixture["presentation"]["width_mm"], fixture["presentation"]["depth_mm"], 0
        back = fixture["y_m"] + depth / 2000
    return box(fixture["x_m"] - width / 2000, back - (rear + depth) / 1000, fixture["x_m"] + width / 2000, back - rear / 1000)


def _door_sweeps(source):
    """Door sweeps from hinge, leaf and swing, written apart from the product code."""
    walls = {w["id"]: w for w in source["walls"]}
    result = []
    for door in (o for o in source["openings"] if o["opening_type"] == "door"):
        wall = walls[door["wall_segment_id"]]
        a = complex(wall["start_x_m"], wall["start_y_m"])
        along = complex(wall["end_x_m"], wall["end_y_m"]) - a
        along /= abs(along)
        near = a + along * door["position_along_wall_m"]
        far = near + along * door["width_m"]
        hinge, tip = (near, far) if door["swing_side"] == "left" else (far, near)
        inward = along * 1j * (1 if door["swing_direction"] == "inward" else -1)
        fan = [hinge] + [hinge + (tip - hinge) * math.cos(t) + inward * door["width_m"] * math.sin(t)
                         for t in (i * math.pi / 360 for i in range(181))]
        result.append((wall["floor_id"], Polygon([(p.real, p.imag) for p in fan])))
    return result


@pytest.mark.parametrize("house", HOUSES)
def test_every_bathroom_has_its_clearances(house):
    source = DATA[house]["sanitary_spatial_source"]
    floors = {r["id"]: r["floor_id"] for r in source["rooms"]}
    bathrooms = [r for r in _rooms(house, _sanitary(house)).values() if "water_closet" in r]
    assert len(bathrooms) == (3 if house.startswith("hip") else 2)
    for room in bathrooms:
        room_id = room["water_closet"]["room_id"]
        x0, y0, x1, y1 = _clear(house, room_id)
        toilet, basin = _body(room["water_closet"], y1), _body(room["lavatory"], y1)
        shower = _body(room["shower"], None)
        centre = room["water_closet"]["x_m"]
        assert room["lavatory"]["y_m"] + 0.225 == pytest.approx(y1)  # The basin touches the finished wall.
        assert room["water_closet"]["y_m"] + room["water_closet"]["presentation"]["depth_mm"] / 2000 == pytest.approx(y1)
        assert min(centre - x0, x1 - centre) >= 0.381 - 1e-9
        assert abs(room["lavatory"]["x_m"] - centre) - 0.25 >= 0.381 - 1e-9
        for body in (toilet, basin):
            left, bottom, right, _ = body.bounds
            assert left >= x0 - 1e-9 and right <= x1 + 1e-9
            front = box(left, bottom - 0.6, right, bottom)
            assert bottom - 0.6 >= y0 - 1e-9
            assert front.intersection(shower).area < 1e-9
        for floor, sweep in _door_sweeps(source):
            if floor == floors[room_id]:
                assert sweep.distance(toilet) >= 0.02 - 1e-6 and sweep.distance(basin) >= 0.02 - 1e-6
                assert sweep.intersection(shower).area < 1e-6
                assert sweep.intersection(_body(room["floor_drain"], None)).area < 1e-6
        size = room["shower"]["presentation"]
        assert min(size["width_mm"], size["depth_mm"]) >= 762


@pytest.mark.parametrize("house", HOUSES)
def test_wet_entry_is_separate_from_fixture_clearances(house):
    for name, room in _rooms(house, _sanitary(house)).items():
        if "water_closet" not in room:
            continue
        check = room["water_closet"]["source_ref"]["layout_check"]
        assert check["meets_targets"]
        if house.startswith("muji"):
            assert check["dry_entry_widths_mm"] == [350.0]
            assert check["dry_entry_target_mm"] == 600
            assert check["door_over_shower_m2"] == 0
            assert check["wet_zone_review"]
        elif name == "Bathroom 3":
            assert check["door_over_shower_m2"] == 0
            assert room["shower"]["presentation"]["depth_mm"] == pytest.approx(774, abs=1)


def test_missing_wc_reference_cannot_inherit_supply_scope_from_a_basin():
    ports = {"basin": {"supply": [1, 2]}, "wc": {}}
    supply = SimpleNamespace(fixture_id="basin", system_class="supply")
    assert _port_scope(supply, {}) == {}
    assert _port_scope(supply, ports)["port_scope"].startswith("DRAFT_XY")
    for kind in ("supply", "soil"):
        wc = SimpleNamespace(fixture_id="wc", system_class=kind)
        assert _port_scope(wc, ports)["port_scope"] == "SYMBOL_CENTRE_ONLY_NOT_A_CORING_POINT"


def test_hip_left_bathroom_1_moves_off_the_middle_of_the_room():
    old, new = (_rooms("hip-left", _sanitary("hip-left", rule))["Bathroom 1"] for rule in (None, RULE))
    _, _, _, wall = _clear("hip-left", old["water_closet"]["room_id"])
    behind = {k: round((wall - _body(r["water_closet"], r["water_closet"]["y_m"]
                                     + r["water_closet"]["presentation"]["depth_mm"] / 2000).bounds[3]) * 1000)
              for k, r in (("old", old), ("new", new))}
    assert behind == {"old": 40, "new": 20}
    between = [abs(r["water_closet"]["x_m"] - r["lavatory"]["x_m"]) - 0.25 for r in (old, new)]
    assert between[0] < 0.381 <= between[1]


@pytest.mark.parametrize("house", HOUSES)
def test_kitchen_sink_is_in_a_600_mm_counter(house):
    sink = _rooms(house, _sanitary(house))["Kitchen"]["kitchen_sink"]
    _, _, _, wall = _clear(house, sink["room_id"])
    assert wall - sink["y_m"] == pytest.approx(0.3)


@pytest.mark.parametrize("house", HOUSES)
def test_kitchen_counters_leave_the_doors_free(house):
    source = DATA[house]["sanitary_spatial_source"]
    sink = _rooms(house, _sanitary(house))["Kitchen"]["kitchen_sink"]
    counters = sink["source_ref"]["layout_counters_m"]
    floor = next(r["floor_id"] for r in source["rooms"] if r["id"] == sink["room_id"])
    x0, y0, x1, y1 = _clear(house, sink["room_id"])
    back = box(*counters["back"])
    assert back.buffer(1e-6).covers(_body(sink, None)) and counters["hob"]
    assert counters["back"][2] - counters["back"][0] >= 1.6
    for counter in (back, *([box(*counters["side"])] if counters["side"] else [])):
        assert box(x0, y0, x1, y1).buffer(1e-6).covers(counter)
        for door_floor, sweep in _door_sweeps(source):
            if door_floor == floor:
                assert sweep.intersection(counter).area < 1e-6


@pytest.mark.parametrize("mirror", [False, True])
def test_kitchen_corner_column_trims_the_back_without_losing_the_clear_return(mirror):
    def rect(x0, y0, x1, y1):
        return [-x1, y0, -x0, y1] if mirror else [x0, y0, x1, y1]

    room = rect(6.725, 11.825, 8.45, 13.825)
    sink = rect(7.85, 13.3, 8.45, 13.75)
    column = box(*rect(6.50, 13.80, 6.75, 14.05))
    before = kitchen_counters(room, sink, [])
    after = kitchen_counters(room, sink, [column])
    assert box(*before["back"]).intersection(column).area == pytest.approx(0.025**2)
    assert after["back"] == rect(6.75, 13.225, 8.45, 13.825)
    assert after["side"] == before["side"] and after["hob"] == before["hob"]
    assert box(*after["back"]).covers(box(*sink))
    assert box(*after["side"]).contains(Point(after["hob"]))
    assert all(box(*after[k]).intersection(column).area == 0 for k in ("back", "side"))
    deep_column = box(*rect(6.50, 13.80, 7.05, 14.05))
    assert kitchen_counters(room, sink, [deep_column])["side"] is None


@pytest.mark.parametrize("house", HOUSES)
def test_counters_follow_a_column_that_the_frame_design_enlarged(house):
    source = deepcopy(DATA[house]["sanitary_spatial_source"])
    source["layout_rule"] = deepcopy(RULE)
    fixtures = _sanitary(house)["fixtures"]
    sink = next(f for f in fixtures if f["fixture_type"] == "kitchen_sink")
    before, fixed = deepcopy(sink), deepcopy([f for f in fixtures if f is not sink])
    left, front, right, back = before["source_ref"]["layout_counters_m"]["back"]
    free_right = right - before["source_ref"]["layout_body_m"][2] > before["source_ref"]["layout_body_m"][0] - left
    floor = next(r["floor_id"] for r in source["rooms"] if r["id"] == sink["room_id"])
    column = {"floor_id": floor, "x_m": right + 0.1 if free_right else left - 0.1, "y_m": back + 0.1,
              "section_width_m": 0.2, "section_depth_m": 0.25}

    fit_counters_to_columns(fixtures, source, [column, {**column, "floor_id": "other", "section_width_m": 3.0}])
    assert sink == before

    column["section_width_m"] = 0.25
    solid = box(column["x_m"] - 0.125, column["y_m"] - 0.125, column["x_m"] + 0.125, column["y_m"] + 0.125)
    assert box(left, front, right, back).intersection(solid).area == pytest.approx(0.025**2)
    fit_counters_to_columns(fixtures, source, [column])
    after = sink["source_ref"]["layout_counters_m"]
    assert box(*after["back"]).intersection(solid).area == pytest.approx(0, abs=1e-9)
    assert after["back"][2] - after["back"][0] == pytest.approx(right - left - 0.025)
    assert box(*after["back"]).buffer(1e-6).covers(box(*sink["source_ref"]["layout_body_m"]))
    assert not after["side"] or box(*after["side"]).intersection(solid).area == pytest.approx(0, abs=1e-9)
    # Only the counters change. The products and their pipes stay where the plumbing design put them.
    sink["source_ref"]["layout_counters_m"] = before["source_ref"]["layout_counters_m"]
    assert sink == before and [f for f in fixtures if f is not sink] == fixed


@pytest.mark.parametrize("model", ["hip", "muji"])
def test_both_hands_are_true_mirrors(model):
    left, right = (_rooms(f"{model}-{hand}", _sanitary(f"{model}-{hand}")) for hand in ("left", "right"))
    sums = {round(left[room][kind]["x_m"] + right[room][kind]["x_m"], 3) for room in left for kind in left[room]}
    assert len(sums) == 1
    assert all(left[room][kind]["y_m"] == pytest.approx(right[room][kind]["y_m"]) for room in left for kind in left[room])


@pytest.mark.parametrize("house", HOUSES)
def test_a_run_without_the_rule_keeps_its_frozen_positions(house):
    fixtures = _sanitary(house, None)["fixtures"]
    assert {f["fixture_id"]: [f["x_m"], f["y_m"]] for f in fixtures} == DATA[house]["frozen_fixtures_m"]
    assert all("layout_ports" not in f["source_ref"] for f in fixtures)


@pytest.mark.parametrize("key, value", [("side_clear_mm", 300), ("rule_id", "residential-sanitary-wall-layout/2"),
                                        ("wall_finish_mm", 0)])
def test_a_changed_rule_is_refused(key, value):
    with pytest.raises(ValueError, match="unsupported sanitary wall layout rule"):
        _sanitary("hip-left", {**RULE, key: value})


def test_the_basis_takes_only_the_known_rule():
    from app.services.mep_design_basis import build_mep_design_basis

    path = Path(__file__).parents[1] / "fixtures/phase28i_report_20261016_recorded_input.json"
    snapshot = json.loads(path.read_text())["runtime_snapshot"]
    before = build_mep_design_basis(snapshot)
    assert "layout_rule" not in before["sanitary_spatial_source"]
    after = build_mep_design_basis({**snapshot, "sanitary_layout_rule": RULE["rule_id"]})
    columns = snapshot["architecture_geometry"]["ancillary_geometry"]["columns"]
    source = dict(after["sanitary_spatial_source"])
    assert [(c["id"], c["x_m"], c["y_m"]) for c in source.pop("columns")] == [(c["id"], c["x_m"], c["y_m"]) for c in columns]
    assert source == {**before["sanitary_spatial_source"], "layout_rule": RULE}
    with pytest.raises(ValueError, match="unknown wall layout rule"):
        build_mep_design_basis({**snapshot, "sanitary_layout_rule": "other"})


def test_a_basin_steps_aside_for_a_column_behind_its_inlet():
    """The inner column line of the right MUJI stands behind the first basin. Its cold water needs a free wall."""
    column = {"id": "C-B3", "floor_id": None, "x_m": 5.375, "y_m": 13.425, "section_width_m": 0.2, "section_depth_m": 0.2}

    def inlet(change=None):
        room = _rooms("muji-right", _sanitary("muji-right", change=change))["Bathroom 1"]
        return room["lavatory"], room["lavatory"]["source_ref"]["layout_ports"]["supply"][0], room["water_closet"]

    before, x, toilet = inlet()
    assert 5.375 - x == pytest.approx(0.1)  # The inlet is at the side of the column. No pipe body fits there.
    after, x, same = inlet(lambda source: source.update(columns=[column]))
    assert 5.375 - 0.1 - x >= 0.0225  # DN20 PPR has a 25 mm body, and 10 mm stays free beside it.
    assert before["x_m"] - after["x_m"] == pytest.approx(0.025) and same["x_m"] == toilet["x_m"]
    assert after["source_ref"]["layout_check"]["meets_targets"]
    far, _, _ = inlet(lambda source: source.update(columns=[{**column, "y_m": 8.875}]))
    assert far["x_m"] == before["x_m"]


def test_a_basin_steps_aside_for_a_column_behind_its_hot_inlet():
    """The left MUJI has the column at the other side of the basin, where the hot pipe comes out of the wall."""
    column = {"id": "C-C3", "floor_id": None, "x_m": 9.125, "y_m": 13.425, "section_width_m": 0.2, "section_depth_m": 0.2}

    def basin(change=None):
        return _rooms("muji-left", _sanitary("muji-left", change=change))["Bathroom 1"]["lavatory"]

    def hot(row):
        return 2 * row["x_m"] - row["source_ref"]["layout_ports"]["supply"][0]

    before, after = basin(), basin(lambda source: source.update(columns=[column]))
    assert hot(before) - 9.225 < 0.0225 <= hot(after) - 9.225
    assert after["x_m"] - before["x_m"] == pytest.approx(0.025)
    assert after["source_ref"]["layout_check"]["meets_targets"]


def test_a_room_that_is_too_small_gets_no_wall_layout():
    sizes = {"water_closet": {"width_mm": 500, "depth_mm": 760}, "lavatory": {"width_mm": 500, "depth_mm": 450},
             "shower": {"width_mm": 900, "depth_mm": 900}, "floor_drain": {"width_mm": 200, "depth_mm": 200}}
    anchors = {"water_closet": [0.76, 0.74], "lavatory": [0.28, 0.72], "shower": [0.76, 0.24], "floor_drain": [0.48, 0.44]}
    assert layout_room(sizes, 1100, 2000, 75, [], anchors) is None
    solved = layout_room(sizes, 1800, 2700, 75, [], anchors)
    assert solved and solved["check"]["meets_targets"]


def test_a_door_across_the_wet_wall_moves_the_toilet():
    sizes = {"water_closet": {"width_mm": 500, "depth_mm": 760}, "lavatory": {"width_mm": 500, "depth_mm": 450},
             "shower": {"width_mm": 900, "depth_mm": 900}, "floor_drain": {"width_mm": 200, "depth_mm": 200}}
    anchors = {"water_closet": [0.76, 0.74], "lavatory": [0.28, 0.72], "shower": [0.76, 0.24], "floor_drain": [0.48, 0.44]}
    free = layout_room(sizes, 2600, 2700, 75, [], anchors)
    sweep = Point(2525, 2625).buffer(700).intersection(box(1825, 1925, 2525, 2625))
    blocked = layout_room(sizes, 2600, 2700, 75, [sweep], anchors)
    assert blocked["centres"]["water_closet"][0] < free["centres"]["water_closet"][0]


@pytest.mark.parametrize("house", HOUSES)
def test_draft_connection_points_follow_the_product_and_the_wall(house):
    for room in _rooms(house, _sanitary(house)).values():
        any_fixture = next(iter(room.values()))
        x0, _, x1, wall = _clear(house, any_fixture["room_id"])
        for kind, fixture in room.items():
            ports = fixture["source_ref"]["layout_ports"]
            if kind == "water_closet":  # 2531SC-WT-0: outlet at 305 mm, inlet 180 mm to one side.
                assert ports["drain"] == pytest.approx([fixture["x_m"], wall - 0.305])
                assert ports["supply"] == pytest.approx([fixture["x_m"] - 0.18, wall])
            elif kind in ("lavatory", "kitchen_sink"):
                assert ports["supply"][1] == pytest.approx(wall)
                assert 0 < wall - ports["drain"][1] < 0.1
            elif kind == "shower":
                assert min(abs(ports["supply"][0] - x0), abs(ports["supply"][0] - x1)) < 1e-6
            else:
                assert set(ports) == {"drain"}


def _designed(house, rule, monkeypatch, *, moved=None, **options):
    """Design the pipes of one house. The site outlet and roof opening do not depend on a fixture.

    `moved` is the preferred Y of a soil stack that stepped aside for a footing, its new Y and its site outlet.
    """
    import app.services.pilot_stack_review as stack
    from app.services.generators.sanitary_route_model import build_sanitary_route_model

    row = deepcopy(DATA[house])
    sanitary = _sanitary(house, rule)
    axis = None
    if moved:
        preferred, row["soil_axis"]["y_m"], row["site_outlet_m"] = moved
        row["soil_axis"]["vent_y_m"] = row["soil_axis"]["y_m"] + 1.0
        row["roof_offset_m"][0][1] = row["soil_axis"]["y_m"] + 1.0
    if "soil_axis" in row:
        sanitary["route_constraints"]["riser_supply_diameter_mm"] = 32
        point = row["soil_axis"]
        axis = {"schema": stack.FOOTING_SCHEMA, "x_m": point["x_m"], "y_m": point["y_m"],
                "mirror_x": house.endswith("right"), "vent": {"y_m": point["vent_y_m"]}}
    monkeypatch.setattr(stack, "common_wc_axis", lambda *args, **kwargs: axis)
    scene = row["scene"]
    spec = {"sanitary_route_design_version": scene["sanitary_route_design_version"], **({"pilot_wc_axis": axis} if axis else {})}
    if moved:
        axis["moved_for_footings"] = {"preferred_y_m": preferred, "footing_codes": ["F9"]}
        spec["site_drain_lane_version"] = 1
    model = build_sanitary_route_model(SimpleNamespace(
        house_ledger={"architecture": {"rooms": row["rooms"]}, "sanitary": sanitary}, calc_results={"sanitary": sanitary},
        rooms=row["rooms"], dxf_composition=None, spec_json=spec, design_run_id=row["run_id"]))
    outlet = [tuple(p) for p in row["site_outlet_m"]]
    segments = [replace(s, points=outlet) if s.segment_id == "STACK-OUT-01" else s for s in model.segments]
    nodes = [replace(n, x_m=outlet[-1][0], y_m=outlet[-1][1]) if n.node_type == "septic_tank" else n for n in model.nodes]
    if "roof_offset_m" in row:
        offset = [tuple(p) for p in row["roof_offset_m"]]
        riser = next(s for s in segments if s.segment_id.startswith("VENT-RISER"))
        top = next(n for n in nodes if n.node_type == "vent_to_roof")
        segments.append(replace(riser, segment_id="VENT-ROOF-OFFSET", points=offset, floor_number=2,
                                direction_label="to preliminary roof terminal", start_floor_number=None, end_floor_number=None))
        nodes = [n for n in nodes if n is not top] + [
            replace(top, node_type="vent_riser", node_id=f"{top.node_id}-RISER"),
            replace(top, x_m=offset[-1][0], y_m=offset[-1][1])]
    return sanitary, scene, design_routes(replace(model, segments=segments, nodes=nodes), scene, None, **options)


def test_upper_pipes_stay_hidden_when_the_soil_stack_steps_aside(monkeypatch):
    """The first branch order finds no path here. Another order does, so no pipe hangs in the rooms below."""
    outlet = [[12.255, 12.625], [8.227, 12.625], [8.227, 16.759], [7.25, 16.759], [7.25, 18.0]]
    _, scene, model = _designed("hip-right", RULE, monkeypatch, moved=(12.825, 12.625, outlet))
    assert "clear of the modelled structure" in model.source_notes[-1], model.source_notes[-1]
    water = next(n for n in model.nodes if n.node_type == "water_supply")
    assert water.y_m == pytest.approx(12.825 + 0.65)  # The water riser does not follow the soil stack.
    boards = max(c["z_top_m"] for c in scene["ceilings"] if c["z_top_m"] < 3)
    for segment in (s for s in model.segments if s.floor_number == 2 and s.system_class in ("soil", "drain")):
        levels = [z for z in segment.elevations_m if z < 3.2]
        assert min(levels) > boards, segment.segment_id


@pytest.mark.parametrize("house", HOUSES)
def test_pipes_reach_the_new_places_without_a_clash(house, monkeypatch):
    sanitary, scene, model = _designed(house, RULE, monkeypatch)
    assert "clear of the modelled structure" in model.source_notes[-1], model.source_notes[-1]
    pipes = [{"id": s.segment_id, "dn_mm": s.diameter_mm, "system": s.system_class,
              "outer_diameter_mm": pipe_size(s.material, s.diameter_mm).outside_mm,
              "points": [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]} for s in model.segments]
    review = review_routes({**scene, "sanitary": {
        "pipes": pipes, "missing_z": 0, "schematic_ids": [], "model_hash": "test"}}, None)
    assert review["clashes"] == []
    # A riser may not stand inside a toilet, basin or sink of its floor.
    levels = {s["floor_number"]: s["elevation_m"] for s in scene["storeys"]}
    bodies = [(f, _body(f, f["y_m"] + f["presentation"]["depth_mm"] / 2000)) for f in sanitary["fixtures"]
              if f["fixture_type"] in ("water_closet", "lavatory", "kitchen_sink")]
    for pipe in pipes:
        for a, b in zip(pipe["points"], pipe["points"][1:]):
            path = Point(a[:2]) if a[:2] == b[:2] else LineString([a[:2], b[:2]])
            for fixture, body in bodies:
                base = levels[fixture["floor_number"]]
                through = min(a[2], b[2]) < base + 0.1 and max(a[2], b[2]) > base + 0.8
                assert not (through and path.distance(body) < pipe["outer_diameter_mm"] / 2000 - 1e-6), (pipe["id"], fixture["label"])


@pytest.mark.parametrize("house", HOUSES)
@pytest.mark.parametrize("reserve_hot", [False, True])
def test_cold_drops_clear_basin_backs_with_their_outside_radius(house, reserve_hot, monkeypatch):
    from app.services.sanitary_fixture_bodies import freeze_layout

    sanitary, scene, model = _designed(house, RULE, monkeypatch, reserve_hot=reserve_hot)
    layout = freeze_layout(sanitary["fixtures"], DATA[house]["run_id"])
    levels = {s["floor_number"]: s["elevation_m"] for s in scene["storeys"]}
    basins = [r for r in layout["fixtures"] if r["kind"] == "lavatory"]
    assert len(basins) == (3 if house.startswith("hip") else 2)
    for basin in basins:
        base = levels[basin["floor_number"]]
        low, high = (base + basin[key] / 1000 for key in ("bottom_mm", "top_mm"))
        body = box(*basin["body_m"])
        branches = [s for s in model.segments if s.system_class == "supply" and s.fixture_id == basin["fixture_id"]]
        assert len(branches) == 1
        assert branches[0].points[-1] == pytest.approx(basin["ports_m"]["supply"])
        for pipe in model.segments:
            if pipe.system_class != "supply":
                continue
            radius = pipe_size(pipe.material, pipe.diameter_mm).outside_mm / 2000
            points = list(zip(pipe.points, pipe.elevations_m, strict=True))
            for (a, za), (b, zb) in zip(points, points[1:]):
                if max(za, zb) + radius <= low or min(za, zb) - radius >= high:
                    continue
                path = Point(a) if a == b else LineString([a, b])
                assert path.distance(body) >= radius - 1e-6, (pipe.segment_id, basin["tag"])


@pytest.mark.parametrize("house", HOUSES)
def test_each_pipe_ends_at_the_connection_of_its_own_fixture(house, monkeypatch):
    sanitary, _, model = _designed(house, RULE, monkeypatch)
    ports = {f["fixture_id"]: f["source_ref"]["layout_ports"] for f in sanitary["fixtures"]}
    checked = 0
    for segment in model.segments:
        if segment.fixture_id not in ports or segment.system_class == "vent":
            continue
        end, port = ((segment.points[-1], "supply") if segment.system_class == "supply" else (segment.points[0], "drain"))
        assert end == pytest.approx(ports[segment.fixture_id][port], abs=1e-3), segment.segment_id
        assert segment.source_ref["route_design"]["port_scope"] == "DRAFT_XY_FROM_ASSUMED_FINISH_NOT_A_CORING_POINT"
        checked += 1
    assert checked == sum(len(p) for p in ports.values())
