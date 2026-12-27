"""Hot-water study on the four V1 houses. It draws routes and compares, and it selects nothing."""
from copy import deepcopy
import math

import pytest
from shapely.geometry import LineString, Point

from app.services.bim_lapin.pipe_route_review import review_routes
from app.services.calculators.pipe_dimensions import pipe_size
from app.services.hot_water_study import ARRANGEMENTS, ASSUMED, _shower_inlet, flow_lpm, study, table
from app.services.sanitary_fixture_bodies import body_boxes, freeze_layout
from app.services.sanitary_products import HOT_WATER_FIELD, hot_water_choice
from app.services.sanitary_route_design import hot_points
from tests.unit.test_sanitary_fixture_bodies import _scene
from tests.unit.test_sanitary_wall_layout import DATA, HOUSES, RULE, _designed

PUMP = {"head_m": 20.0, "cold_loss_m": 1.25, "duty": {"available_head_m": 40.7}}


def _panel(house):
    """Main breaker and phase currents of the load schedules of Actions run 51161749414."""
    heater = {"load_type": "water_heater", "demand_load_va": 3500.0}
    if house.startswith("hip"):
        return {"main_breaker_a": 40, "phase_demand_currents_a": {"A": 39.01, "B": 36.3, "C": 37.28},
                "circuits": [{**heater, "phase": p} for p in "ABC"]}
    return {"main_breaker_a": 80, "phase_demand_currents_a": {"L1": 67.49}, "circuits": [{**heater, "phase": "L1"}] * 2}


def _run(house, monkeypatch, choice="compare"):
    sanitary, scene, model = _designed(house, RULE, monkeypatch, reserve_hot=True)
    scene = {**scene, "spaces": _scene(house, sanitary=sanitary)["spaces"]}
    layout = freeze_layout(sanitary["fixtures"], DATA[house]["run_id"])
    return study(choice, layout, model, scene, _panel(house), PUMP, 6, None), layout, scene, model


@pytest.mark.parametrize("house", HOUSES)
def test_hot_pipes_reach_every_mixer_without_a_clash(house, monkeypatch):
    result, layout, scene, model = _run(house, monkeypatch)
    assert result["selection"] == "NONE_SELECTED" and result["design_run_id"] == DATA[house]["run_id"]
    wanted = {r["fixture_id"] for r in layout["fixtures"] if r["kind"] in ("shower", "lavatory", "kitchen_sink")}
    points = hot_points(model, scene)
    assert points.keys() == wanted
    cold = [{"id": s.segment_id, "dn_mm": s.diameter_mm, "system": s.system_class,
             "outer_diameter_mm": pipe_size(s.material, s.diameter_mm).outside_mm,
             "points": [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]} for s in model.segments]
    levels = {s["floor_number"]: s["elevation_m"] for s in scene["storeys"]}
    for name in ("multipoint", "central"):
        row = result["arrangements"][name]
        assert row["route_status"] == "DESIGNED_DRAFT", row.get("route_finding")
        hot = [{**p, "outer_diameter_mm": pipe_size("PPR", p["dn_mm"]).outside_mm, "points": [tuple(q) for q in p["points"]]}
               for p in row["routes"]]
        review = review_routes({**scene, "sanitary": {
            "pipes": [*cold, *hot], "missing_z": 0, "schematic_ids": [], "model_hash": "test"}}, None)
        assert review["clashes"] == []
        assert row["pipe_length_m"] == pytest.approx(sum(
            math.dist(a, b) for p in hot for a, b in zip(p["points"], p["points"][1:])), abs=0.02)
        for key in wanted:
            assert any(p["fixture_id"] == key and min(math.dist(points[key], q) for q in p["points"]) < 1e-6 for p in hot), key
        # No pipe enters a toilet, a basin or a sink, not even its own.
        for body in layout["fixtures"]:
            if body["kind"] in ("water_closet", "lavatory", "kitchen_sink"):
                base = levels[body["floor_number"]]
                for _, (x0, y0, x1, y1), low, high in body_boxes(body):
                    box = ((x0, x1), (y0, y1), (base + low / 1000, base + high / 1000))
                    for pipe in hot:
                        half = pipe["dn_mm"] / 2000
                        for a, b in zip(pipe["points"], pipe["points"][1:]):
                            assert any(min(a[k], b[k]) - half >= box[k][1] - 1e-6 or max(a[k], b[k]) + half <= box[k][0] + 1e-6
                                       for k in range(3)), (pipe["id"], body["tag"])
        # Below the doors a pipe stays beside a wall.
        walls = [(w["floor_id"], LineString([w["start_m"][:2], w["end_m"][:2]]), w["thickness_m"] / 2) for w in scene["walls"]]
        floors = {s["elevation_m"]: s["id"] for s in scene["storeys"]}
        for pipe in hot:
            for x, y, z in pipe["points"]:
                base = max(level for level in levels.values() if level <= z + 1e-6)
                if z < base + 2.0:
                    gap = min(line.distance(Point(x, y)) - half for floor, line, half in walls if floor == floors[base])
                    assert gap <= 0.121, (pipe["id"], x, y, z)


def test_the_flow_follows_from_the_power():
    # 6 kW warms 5.73 L/min by 15 K, because water takes 4186 J per litre and kelvin.
    from app.services.hot_water_study import _panel_basis

    panel = {**_panel("hip-left"), "phase_totals_va": {"A": 9511.76, "B": 9276.47, "C": 9285.88}}
    demand = _panel_basis(panel)
    assert max(demand["demand_a"].values()) < demand["main_a"] < max(demand["connected_a"].values())
    assert demand["connected_a"]["A"] == 41.36
    assert _panel_basis({**panel, "phase_totals_va": {"A": 9511.76}})["connected_a"] is None
    assert flow_lpm(6000, 15) == pytest.approx(6000 * 60 / (4186 * 15))
    assert flow_lpm(6000, 30) == pytest.approx(flow_lpm(6000, 15) / 2)


def test_the_panel_check_uses_the_schedule_of_the_house(monkeypatch):
    result, *_ = _run("muji-left", monkeypatch)
    ref = result["arrangements"]["point_of_use"]["reference"]
    assert ref["model"] == "DH-3WL2TW" and ref["inlet_range_kpa"] == [9.8, 380]
    assert len(ref["inlets"]) == 2 and ref["level_above_floor_m"] == 1.6
    assert "DH-3WL2TW" in str(table(result))
    for inlet in ref["inlets"].values():
        assert inlet["inlet_kpa"] == pytest.approx((20 - 1.25 - inlet["rise_m"]) * 9.80665, abs=0.01)
    assert _shower_inlet(head_m=1.9, loss_m=1, rise_m=1.6)["screen"] == "LOW"
    assert _shower_inlet(head_m=44, loss_m=1, rise_m=1.6)["screen"] == "HIGH"
    assert _shower_inlet(head_m=20, loss_m=-1, rise_m=1.6)["inlet_kpa"] is None
    previous = deepcopy(result)
    previous["arrangements"]["point_of_use"].pop("reference")
    assert "DH-3WL2TW" not in str(table(previous))
    board = result["panel"]
    assert board["without_heaters_a"]["L1"] == pytest.approx(67.49 - 2 * 3500 / 230, abs=0.01)
    rows = result["arrangements"]
    assert rows["point_of_use"]["electricity"]["within_main"] and not rows["point_of_use"]["mixer_taps"]
    for option in rows["multipoint"]["electricity"]["options"]:
        assert option["phase_a"]["L1"] == pytest.approx(board["without_heaters_a"]["L1"] + 3 * option["current_a"], abs=0.02)
        assert option["within_main"] is False and option["missing"]
        # One unit fits on the 80 A main and two do not.
        assert option["units_at_once"] == 1
    assert rows["central"]["electricity"]["largest_single_phase_heater_w"] == round((80 - board["without_heaters_a"]["L1"]) * 230)
    assert rows["central"]["storage"]["hot_water_l"] == pytest.approx(
        6 * ASSUMED["shower_l_per_person"] * (40 - 25) / (60 - 25), abs=0.05)
    assert all(rows[name]["missing"] for name in ARRANGEMENTS)
    lines = table(result)
    for model in ("DHC 6 EC", "DHC 8 EC", "DDH 6 EC"):
        line = next(row for row in lines if model in row[0])
        if model.startswith("DHC"):
            assert "เริ่ม 1.5 / หยุด 0.8 ล./นาที" in line[2] and "switch-on flow" not in line[4]
        else:
            assert "เริ่ม 1.5" not in line[2] and "switch-on flow" in line[4]
        assert "pressure drop" in line[4]
    assert "NOT FOR CONSTRUCTION" in lines[0][0] and len(lines) == 3 + 1 + 3 + 1


def test_missing_cold_losses_do_not_imply_full_pump_pressure(monkeypatch):
    monkeypatch.setitem(PUMP, "cold_loss_m", None)
    result, *_ = _run("muji-left", monkeypatch)
    options = result["arrangements"]["multipoint"]["electricity"]["options"]
    assert options and all(row["inlet_pressure_ok"] is None for row in options)
    assert result["arrangements"]["central"]["inlet_bar"] is None
    inlets = result["arrangements"]["point_of_use"]["reference"]["inlets"]
    assert inlets and all(v["screen"] == "NEEDS_DATA" and v["inlet_kpa"] is None for v in inlets.values())
    assert "รอข้อมูลการสูญเสียแรงดันน้ำเย็น" in str(table(result))


def test_one_choice_gives_one_arrangement_and_never_another_run(monkeypatch):
    result, layout, scene, model = _run("muji-right", monkeypatch, "central")
    assert list(result["arrangements"]) == ["central"]
    foreign = {**deepcopy(layout), "design_run_id": DATA["muji-left"]["run_id"]}
    with pytest.raises(ValueError, match="another run"):
        study("central", foreign, model, scene, _panel("muji-right"), PUMP, 4)
    with pytest.raises(ValueError, match="Unknown hot-water study"):
        study("solar", layout, model, scene, _panel("muji-right"), PUMP, 4)


def test_a_house_without_a_utility_room_says_so(monkeypatch):
    _, layout, scene, model = _run("muji-left", monkeypatch, "point_of_use")
    scene = {**scene, "spaces": [s for s in scene["spaces"] if s["room_type"] != "utility"]}
    row = study("central", layout, model, scene, _panel("muji-left"), PUMP, 4)["arrangements"]["central"]
    assert row["route_status"] == "NOT_DESIGNED" and "utility room" in row["route_finding"] and row["routes"] == []


@pytest.mark.parametrize("house", ["hip-left", "muji-left"])
def test_a_run_without_the_study_keeps_its_cold_pipes(house, monkeypatch):
    plain, held = (_designed(house, RULE, monkeypatch, **options)[2] for options in ({}, {"reserve_hot": True}))
    assert not [s for s in held.segments if s.segment_id.startswith("HOLD")]
    assert {s.segment_id for s in plain.segments} == {s.segment_id for s in held.segments}
    assert hot_water_choice(None) is None and hot_water_choice({"fields": {}}) is None
    assert hot_water_choice({"fields": {HOT_WATER_FIELD: {"value": "compare"}}}) == "compare"
    with pytest.raises(ValueError):
        hot_water_choice({"fields": {HOT_WATER_FIELD: {"value": "solar"}}})


def test_the_viewer_gets_the_routes_and_the_ifc_does_not(monkeypatch):
    from app.services.bim_lapin.ifc4_writer import render_ifc4_step
    from app.services.bim_lapin.scene_compiler import coordination_layers

    result, *_ = _run("hip-left", monkeypatch)
    sanitary = _designed("hip-left", RULE, monkeypatch)[0]
    sanitary["hot_water_study"] = result
    scene = _scene("hip-left", sanitary=sanitary)
    layers = coordination_layers(scene)
    assert set(layers["hot_water"]) == {"multipoint", "central"}
    assert "HOT-" not in render_ifc4_step(scene)
    sanitary["hot_water_study"] = {**result, "design_run_id": "other"}
    with pytest.raises(ValueError, match="another run"):
        _scene("hip-left", sanitary=sanitary)
