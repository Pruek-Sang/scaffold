"""Bar lengths, columns, founding levels, pedestals and stair frames, checked with separate hand formulas."""
from __future__ import annotations

import json
import math
import re
from typing import Any

import pytest
from shapely.geometry import Polygon, box

from app.services.calculators.civil_v2 import resolve_civil_v2_profile, run_civil_v2_pipeline
from app.services.calculators.civil_v2.column_design import _check, _interaction, _sections
from app.services.calculators.civil_v2.foundation_levels import pedestal_side_m, required_top_m
from app.services.calculators.civil_v2.guard_design import _anchor, _bars, _choose, _post, guard_parts, plan_guards
from app.services.calculators.civil_v2.rc_detailing import (
    compression_development_mm,
    hook_development_mm,
    tension_lap_mm,
)
from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_beam
from tests.unit.civil.test_civil_v2_benchmarks import _synthetic_two_storey_house

MATERIAL = {"fc_mpa": 23.5, "fy_main_mpa": 390.0}


@pytest.mark.parametrize(("diameter", "lap", "compression", "hook"), [
    # 1.3 x 390 / (2.1 x 4.848) = 49.80 db, or 61.52 db above 19 mm. Compression 19.31 db.
    (12, 600, 240, 240), (16, 800, 310, 370), (20, 1240, 390, 510),
])
def test_bar_lengths_follow_the_code_table(diameter: int, lap: int, compression: int, hook: int) -> None:
    assert tension_lap_mm(diameter, MATERIAL) == pytest.approx(lap, abs=10)
    assert compression_development_mm(diameter, MATERIAL) == pytest.approx(compression, abs=10)
    assert hook_development_mm(diameter, MATERIAL) == pytest.approx(hook, abs=10)


def test_column_strength_matches_a_hand_balance() -> None:
    """200 mm square, 4-DB12, 40 mm cover: 0.65 x 0.80 x (0.85 fc (Ag - As) + fy As)."""
    steel = 4 * math.pi * 36
    top = 0.65 * 0.80 * (0.85 * 23.5 * (40000 - steel) + 390 * steel) / 1000
    points = _interaction(200, 4, 12, 23.5, 390.0, 40.0, 9, 200)
    assert points[0] == (pytest.approx(top), 0.0)
    assert points[-1][0] == pytest.approx(-0.9 * 390 * steel / 1000)
    assert 500 < top < 510
    case = {"combo_id": "U1", "p_kn": 625.0, "sustained_kn": 420.0}
    assert not _check(200, 4, 12, [case], 2650, MATERIAL, 40.0, 9)["passed"]
    larger = _check(250, 4, 16, [case], 2650, MATERIAL, 40.0, 9)
    assert larger["passed"] and larger["utilization"] < 1


def test_a_column_beside_the_parking_bay_grows_along_the_wall_only() -> None:
    # The bay starts at the face of a 200 mm wide column, so any extra width would stand in the lane.
    assert _sections((200, 200), lambda pair: max(0, pair[0] - 200)) == [
        (200, 200), (200, 250), (200, 300), (200, 350), (200, 400), (200, 450), (200, 500)]
    assert _sections((200, 200), lambda pair: 0)[:3] == [(200, 200), (250, 250), (300, 300)]
    # The narrow side governs, and the longer side adds strength for both ways of bending.
    case = {"combo_id": "U1", "p_kn": 695.0, "sustained_kn": 450.0}
    narrow, wide = (_check(h, 4, 20, [case], 2650, MATERIAL, 40.0, 9, b) for h, b in ((200, 350), (350, 200)))
    assert narrow["passed"] and wide["passed"] and narrow["phi_mn_knm"] < wide["phi_mn_knm"]
    assert narrow["phi_pn_max_kn"] == wide["phi_pn_max_kn"]
    assert not _check(200, 4, 20, [case], 2650, MATERIAL, 40.0, 9)["passed"]


def test_pad_top_goes_below_the_deepest_crossing_beam() -> None:
    pad = {"x_m": 0.0, "y_m": 0.0, "width_m": 2.0, "length_m": 2.0}

    def beam(code: str, y: float, depth: float) -> dict[str, Any]:
        return {"beam_code": code, "axis": "X", "start_x_m": 1.0, "end_x_m": 6.0, "start_y_m": y, "end_y_m": y,
                "width_m": 0.2, "depth_m": depth, "top_z_m": -0.15}

    assert required_top_m(pad, [beam("GB-1", 1.0, 0.40)], -0.15) == (-0.65, None)
    top, deepest = required_top_m(pad, [beam("GB-1", 1.0, 0.40), beam("GB-2", 1.5, 0.60)], -0.15)
    assert top == -0.80 and deepest is not None and deepest["beam_code"] == "GB-2"
    # The same deep beam outside the pad does not move it.
    assert required_top_m(pad, [beam("GB-1", 1.0, 0.40), beam("GB-2", 2.5, 0.60)], -0.15)[0] == -0.65


@pytest.mark.parametrize(("column", "bar", "side"), [
    # A starter stands 40 + 9 = 49 mm inside the column face. DPT 1101-64 table 13 asks 50 mm above 16 mm bars, else 40.
    (0.35, 20, 0.40), (0.25, 20, 0.30), (0.20, 20, 0.25), (0.35, 16, 0.35), (0.25, 12, 0.25), (0.20, 12, 0.25),
])
def test_a_pedestal_is_wide_enough_for_the_cover_against_the_soil(column: float, bar: int, side: float) -> None:
    covers = {"beam_column": 40.0}
    assert pedestal_side_m(column, {"bar_count": 4, "bar_diameter_mm": bar}, 100.0, MATERIAL, covers) == side
    assert (side - column) * 500 + 49 >= (50 if bar > 16 else 40)


def test_every_pedestal_of_a_run_keeps_its_starters_covered() -> None:
    out, model = _run(soil_bearing_kpa=80.0)
    columns = {row["column_label"]: row for row in model["columns_v2"] if row["floor_number"] == 1}
    posts = [post for pad in out["foundations"] for post in pad["pedestals"]]
    assert posts
    for post in posts:
        column = columns[post["column_label"]]
        widest = max(column["section_width_m"], column["section_depth_m"])
        assert post["earth_cover_mm"] == pytest.approx((post["side_m"] - widest) * 500 + 49)
        assert post["earth_cover_required_mm"] == (50 if post["bar_diameter_mm"] > 16 else 40)
        assert post["checks"]["earth_cover"] and post["earth_cover_mm"] >= post["earth_cover_required_mm"]


def test_beam_point_load_adds_its_own_moment_and_deflection() -> None:
    profile = resolve_civil_v2_profile({})
    base = {"id": "b", "beam_code": "B1", "floor_number": 2, "axis": "X", "clear_length_m": 4.0, "center_length_m": 4.0,
            "width_m": 0.20, "depth_m": 0.40, "tributary_slab_dead_kn": 40.0, "wall_dead_kn": 0.0,
            "tributary_slab_live_kn": 8.0}
    plain = design_rc_beam(dict(base), profile)
    loaded = design_rc_beam(dict(base, point_loads=[{"from": "P", "at_m": 2.0, "dead_kn": 20.0, "live_kn": 5.0}]), profile)
    # P L / 4 with P = 1.4 x 20 + 1.7 x 5 = 36.5 kN. A deeper section can add a little self weight.
    extra = loaded["mu_knm"] - plain["mu_knm"]
    assert extra == pytest.approx(36.5, abs=36.5 * 0.08) and loaded["passed"]


def _overlap(pad: dict[str, Any], beam: dict[str, Any]) -> bool:
    half = beam["width_m"] / 2
    xs = sorted((beam["start_x_m"], beam["end_x_m"]))
    ys = sorted((beam["start_y_m"], beam["end_y_m"]))
    if beam["axis"] == "X":
        ys = [ys[0] - half, ys[1] + half]
    else:
        xs = [xs[0] - half, xs[1] + half]
    return (min(xs[1], pad["x_m"] + pad["width_m"]) - max(xs[0], pad["x_m"]) > 1e-6
            and min(ys[1], pad["y_m"] + pad["length_m"]) - max(ys[0], pad["y_m"]) > 1e-6)


def _run(**civil: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    out = run_civil_v2_pipeline(spec={"civil": civil}, architecture_geometry=_synthetic_two_storey_house())
    return out["civil_v2"], out["updated_geometry"]["ancillary_geometry"]


def test_no_pad_shares_space_with_a_grade_beam_and_volumes_count_once() -> None:
    bundle, model = _run(soil_bearing_kpa=80.0)
    ground = [b for b in model["beams_v2"] if b["floor_number"] == 1]
    for pad in model["foundations_v2"]:
        assert pad["top_level_status"] == "ASSUMED"
        for beam in ground:
            if _overlap(pad, beam):
                assert beam["top_z_m"] - beam["depth_m"] >= pad["top_z_m"] + 0.05 - 1e-6, (pad["footing_code"], beam["beam_code"])
    rows = bundle["rebar_takeoff"]["concrete_rows"]
    totals = bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
    pads = sum(p["width_m"] * p["length_m"] * p["depth_m"] for p in model["foundations_v2"])
    posts = sum(p["side_m"] ** 2 * p["height_m"] for f in model["foundations_v2"] for p in f["pedestals"])
    assert totals["footing"] == pytest.approx(pads, abs=0.001)
    assert totals["pedestal"] == pytest.approx(posts, abs=0.001)
    assert len({(r["member_id"], r["category"]) for r in rows}) == len(rows)


def test_every_column_carries_its_own_load() -> None:
    bundle, _ = _run(soil_bearing_kpa=80.0)
    reactions = {r["stack_id"]: r for r in bundle["framing"]["column_reactions"]}
    designs = bundle["column_designs"]
    assert len(designs) == bundle["framing"]["column_count_total"]
    for row in designs:
        assert row["passed"], row["column_label"]
        steel = row["bar_count"] * math.pi * row["bar_diameter_mm"] ** 2 / 4
        top = 0.52 * (0.85 * 23.5 * (row["width_mm"] * row["depth_mm"] - steel) + 390 * steel) / 1000
        assert row["phi_pn_max_kn"] == pytest.approx(top, rel=0.01)
        assert row["pu_kn"] <= top + 0.001
        if row["floor_number"] == 1:
            # A ground column sees the stack without the ground beams, so never more than its footing.
            assert row["service_dead_kn"] <= reactions[row["stack_id"]]["dead_kn"] + 1e-6


def _stair_house(mirror: bool) -> dict[str, Any]:
    from app.services.calculators.stair_geometry import solve_u_stair

    geometry = _synthetic_two_storey_house()
    shaft = geometry["ancillary_geometry"]["stair_shafts"][0]
    stair = solve_u_stair(bottom_level_mm=0, top_level_mm=3000, origin_x_mm=2000, origin_y_mm=8500, mirror_x=mirror,
                          default_framing_allowance_mm=110, default_guard_allowance_mm=50, default_guard_post_setback_mm=25)
    area = stair["reservation_mm"]
    shaft.update(x_m=area["x"] / 1000, y_m=area["y"] / 1000, width_m=area["width"] / 1000, length_m=area["length"] / 1000,
                 bottom_floor_number=1, top_floor_number=2, properties={"stair_geometry": stair})
    return geometry


@pytest.mark.parametrize("mirror", [False, True])
def test_stair_loads_reach_the_ground_through_real_supports(mirror: bool) -> None:
    out = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=_stair_house(mirror))
    bundle, model = out["civil_v2"], out["updated_geometry"]["ancillary_geometry"]
    plan, = bundle["framing"]["stair_frames"]
    assert plan["gaps"] == [] and len(plan["designs"]) == 2
    beams = {b["id"]: b for b in model["beams_v2"]}
    designs = {d["beam_id"]: d for d in bundle["beam_designs"]}
    added = [b for b in beams.values() if b.get("role")]
    assert {b["beam_code"] for b in added} == set(plan["beams"])
    for beam in added:
        assert designs[beam["id"]]["passed"], beam["beam_code"]
        ends = ((beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"]))
        for (x, y), support in zip(ends, beam["supports"], strict=True):
            if support["kind"] == "beam":
                host = beams[support["beam_id"]]
                assert min(host["start_x_m"], host["end_x_m"]) - 1e-6 <= x <= max(host["start_x_m"], host["end_x_m"]) + 1e-6
                assert min(host["start_y_m"], host["end_y_m"]) - 1e-6 <= y <= max(host["start_y_m"], host["end_y_m"]) + 1e-6
                assert host["top_z_m"] == beam["top_z_m"]
    for post in plan["posts"]:
        assert post["z_bottom_m"] == beams[post["host_beam_id"]]["top_z_m"]
        assert post["z_top_m"] == beams[plan["landing_beam_id"]]["top_z_m"]
    # No stair beam stands above a tread in plan. A beam on the riser line would cut 100 mm into the tread below.
    stair = model["stair_shafts"][0]["properties"]["stair_geometry"]
    for beam in added:
        low, high = beam["top_z_m"] - beam["depth_m"], beam["top_z_m"]
        x, y = (sorted((beam[f"start_{k}_m"], beam[f"end_{k}_m"])) for k in "xy")
        half = beam["width_m"] / 2
        body = box(x[0] - half * (beam["axis"] == "Y"), y[0] - half * (beam["axis"] == "X"),
                   x[1] + half * (beam["axis"] == "Y"), y[1] + half * (beam["axis"] == "X"))
        for flight in stair["flights"]:
            for tread in flight["treads"]:
                level = tread["vertices_mm"][0][2] / 1000
                if low < level < high - 1e-6:
                    shape = Polygon([(p[0] / 1000, p[1] / 1000) for p in tread["vertices_mm"]])
                    assert body.intersection(shape).area < 1e-6, (beam["beam_code"], flight["id"])
    # Statics of each strip: supports balance the load, and the live load is 3.0 kN/m2 on its plan area.
    for strip, flight in zip(plan["designs"], plan["strips"], strict=True):
        assert strip["passed"] and strip["ql_kpa"] == 3.0
        assert strip["near_kn"][0] + strip["far_kn"][0] == pytest.approx(strip["dead_kn"])
        assert strip["near_kn"][1] + strip["far_kn"][1] == pytest.approx(strip["live_kn"])
        plan_area = flight["width_m"] * flight["flight_m"] + flight["landing_width_m"] * flight["landing_m"]
        assert strip["live_kn"] == pytest.approx(3.0 * plan_area, rel=0.03)
    balance = bundle["framing"]["equilibrium"]
    assert balance["balanced"]
    totals = bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
    posts = sum(p["side_m"] ** 2 * (p["z_top_m"] - p["z_bottom_m"]) for p in plan["posts"])
    assert totals["stair"] == pytest.approx(sum(d["concrete_m3"] for d in plan["designs"]) + posts, abs=0.03)
    kept, = model["stair_structures_v2"]
    # The solved shaft is a frozen source. Floor plates and the electrical basis hash it, so no result goes in it.
    assert model["stair_shafts"] == _stair_house(mirror)["ancillary_geometry"]["stair_shafts"]
    assert kept["shaft_id"] == str(model["stair_shafts"][0]["id"]) and kept["passed"] and kept["waist_mm"] == plan["designs"][0]["waist_mm"]


def test_a_stair_without_solved_steps_reports_a_gap_and_adds_no_beam() -> None:
    bundle, model = _run(soil_bearing_kpa=80.0)
    plan, = bundle["framing"]["stair_frames"]
    assert plan["gaps"] and plan["beams"] == []
    assert not any(b.get("role") for b in model["beams_v2"])
    assert "stair" not in bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
    assert model["stair_structures_v2"][0]["passed"] is False


def test_a_beam_over_a_room_grows_wider_before_it_hangs_below_the_wanted_height() -> None:
    bundle, model = _run(soil_bearing_kpa=80.0)
    rule = bundle["profile"]["framing_policy"]["beam_headroom"]
    designs = {d["beam_id"]: d for d in bundle["beam_designs"]}
    checked = [b for b in model["beams_v2"] if b.get("headroom")]
    assert checked and all(b["floor_number"] > 1 for b in checked)
    for beam in checked:
        head, design = beam["headroom"], designs[beam["id"]]
        assert design["passed"] and design["width_m"] == beam["width_m"] and design["depth_m"] == beam["depth_m"]
        assert head["clear_m"] == pytest.approx(3.0 - beam["depth_m"] - rule["lining_m"], abs=0.001)
        assert head["target_met"] == (head["clear_m"] >= head["target_m"] - 1e-9)
        # The kept section is the narrowest one that reaches the height, or the shallowest of all tried widths.
        depths = {t["width_m"]: t["depth_m"] for t in head["trials"]}
        if head["target_met"]:
            assert all(t["clear_m"] < head["target_m"] for t in head["trials"] if t["width_m"] < beam["width_m"])
        else:
            assert beam["depth_m"] == min(depths.values())
            assert max(depths) == head["max_width_m"] <= rule["max_width_m"]


def test_headroom_rule_skips_parking_and_uses_the_bedroom_height() -> None:
    from shapely.geometry import box as area

    from app.services.calculators.civil_v2.framing_load_path import _beam_headroom

    policy = resolve_civil_v2_profile({})["framing_policy"]
    floors = {1: {"id": "f1", "level_z_m": 0.0}}
    beam = {"floor_number": 2, "start_x_m": 0.0, "end_x_m": 4.0, "start_y_m": 2.0, "end_y_m": 2.0,
            "top_z_m": 3.2, "width_m": 0.2}
    shapes = {"r": area(0, 0, 4, 4)}

    def head(room_type: str) -> dict[str, Any] | None:
        return _beam_headroom(beam, floors, [{"id": "r", "floor_id": "f1", "room_type": room_type}], shapes, policy)

    assert head("parking") is None
    living, bedroom = head("living_room"), head("bedroom")
    assert living is not None and bedroom is not None
    assert (living["target_m"], bedroom["target_m"], living["underside_from_m"]) == (2.7, 2.5, 3.151)
    assert _beam_headroom({**beam, "floor_number": 1}, floors, [], shapes, policy) is None

    # Upstairs, basins stand on the high Y wall of a bathroom and drain beside the beam of that wall.
    floors[2] = {"id": "f2", "level_z_m": 3.2}
    shapes["bath"] = area(0, 0, 4, 2)
    rooms = [{"id": "r", "floor_id": "f1", "room_type": "living_room"},
             {"id": "bath", "floor_id": "f2", "room_type": "bathroom"}]
    behind = _beam_headroom(beam, floors, rooms, shapes, policy)
    front = _beam_headroom({**beam, "start_y_m": 0.0, "end_y_m": 0.0}, floors, rooms, shapes, policy)
    side = _beam_headroom({**beam, "end_x_m": 0.0, "start_y_m": 0.0}, floors, rooms, shapes, policy)
    assert behind is not None and front is not None and side is not None
    assert behind["max_width_m"] == 0.2 and behind["kept_narrow_for_room_ids"] == ["bath"]
    assert front["max_width_m"] == side["max_width_m"] == 0.3


def test_a_beam_beside_the_flights_is_not_widened_over_the_treads() -> None:
    """The treads start 110 mm from the shaft line. A 300 mm beam on that line would hang 40 mm over them."""
    from shapely.geometry import box as area

    from app.services.calculators.civil_v2.framing_load_path import _beam_headroom

    policy = resolve_civil_v2_profile({})["framing_policy"]
    floors, shapes = {1: {"id": "f1", "level_z_m": 0.0}}, {"r": area(-4, 0, 0, 8)}
    rooms = [{"id": "r", "floor_id": "f1", "room_type": "living_room"}]
    shaft = area(0, 1, 2.5, 5.2)  # The flights run along Y.

    def widest(start: tuple[float, float], end: tuple[float, float], **extra: Any) -> float:
        beam = {"floor_number": 2, "axis": "Y" if start[0] == end[0] else "X", "start_x_m": start[0], "start_y_m": start[1],
                "end_x_m": end[0], "end_y_m": end[1], "top_z_m": 3.2, "width_m": 0.2, **extra}
        head = _beam_headroom(beam, floors, rooms, shapes, policy, [shaft])
        assert head is not None
        return float(head["max_width_m"])

    assert widest((0, 0), (0, 6)) == 0.2
    assert widest((-3, 0), (-3, 6)) == 0.3
    # The stair beam across the first step has the full storey height below it.
    assert widest((-2, 5.2), (2.5, 5.2), role="stair opening edge") == 0.3
    assert widest((-2, 1), (2.5, 1)) == 0.2


def test_a_run_stores_no_negative_zero() -> None:
    """PostgreSQL JSONB returns -0.0 as 0.0, so the hash of the saved evidence would differ from the issued one."""
    from app.services.calculators.civil_v2.pipeline import plain_zeros

    source = {"a": -0.0, "b": [1.5, (-0.0, 0)], "c": {"d": -2.0, "e": None, "f": False}}
    stored = plain_zeros(source)
    assert json.dumps(stored) == '{"a": 0.0, "b": [1.5, [0.0, 0]], "c": {"d": -2.0, "e": null, "f": false}}'
    out = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=_stair_house(False))
    text = json.dumps([out["civil_v2"], out["updated_geometry"]], default=str)
    assert not re.search(r"-0\.0(?![0-9])", text)


def test_a_moved_axis_keeps_the_beam_in_front_of_a_recess() -> None:
    """The room behind the recess keeps its front beam when a column line moves to the side wall of the recess."""
    from dataclasses import replace

    from shapely.geometry import box as area

    from app.services.calculators.civil_v2.framing_load_path import FramingGrid, _beam_spans

    house = area(0, 0, 8, 6).difference(area(5.6, 0, 7.9, 0.6))
    before = FramingGrid(x_axes=[0.0, 3.0, 8.0], y_axes=[0.0, 6.0], room_polys={"r": house}, floor_unions={1: house},
                         protected_zones=[], stair_polys=[], stair_polys_by_floor={})
    front = ("X", (1, 0), (2, 0))
    assert front in _beam_spans(before, 1)
    moved = replace(before, x_axes=[0.0, 5.6, 8.0])
    assert front not in _beam_spans(moved, 1)
    assert front in _beam_spans(replace(moved, unmoved=before), 1)
    # A line that had no beam before the move gets none after it.
    bare = replace(before, x_axes=[0.0, 5.6, 8.0], unmoved=replace(before, x_axes=[0.0, 5.7, 8.0]))
    assert front not in _beam_spans(bare, 1)


def test_guard_post_matches_a_hand_calculation_and_a_weak_size_fails() -> None:
    # 0.89 kN on 1.1 m is 0.979 kNm. SHS 50x50x3 has Z = (50^4 - 44^4) / (6 x 50) = 8339.7 mm3.
    post = _post(774.0, 1, 1100.0, 0.0, False, 0.0, 50.0, 3.0)
    assert post["moment_kn_m"] == pytest.approx(0.979, abs=0.001)
    assert post["stress_mpa"] == pytest.approx(0.979e6 / 8339.7, abs=0.2) and post["passed"]
    second = 8339.7 * 25
    move = 890 * 1100**3 / (3 * 193000 * second) + 890 * 774**3 / (48 * 193000 * second)
    assert post["movement_mm"] == pytest.approx(move, abs=0.1)
    assert post["ultimate_moment_kn_m"] == pytest.approx(1.7 * 0.979, abs=0.002)
    assert not _post(774.0, 1, 1100.0, 0.0, False, 0.0, 40.0, 3.0)["passed"]
    # Wind on glass: 0.75 (L + W) and W alone are both tried. A strong wind must change the choice.
    calm, storm = (_choose(5560.0, 1100.0, 200.0, True, wind) for wind in (0.6, 2.4))
    assert calm["passed"] and storm["steel_kg"] > calm["steel_kg"]


def test_guard_bars_leave_no_gap_over_100_mm_and_a_thin_host_fails() -> None:
    for run in (90.0, 101.0, 674.0, 724.0, 1750.0, 5000.0):
        infill = _bars(run, 1100.0)
        assert infill["clear_gap_mm"] <= 100.0
        assert infill["count"] * 20 + (infill["count"] + 1) * infill["clear_gap_mm"] == pytest.approx(run, abs=2.5)
    post = _post(774.0, 1, 1100.0, 0.0, False, 0.0, 50.0, 3.0)
    deep = _anchor(post, {"code": "B", "depth_mm": 450.0}, MATERIAL)
    # Two DB12 at 100 mm: 1.664 / 0.1 = 16.6 kN from 2 x 0.9 x 113.1 x 390 = 79.4 kN.
    assert deep["passed"] and (deep["pull_kn"], deep["pull_capacity_kn"]) == pytest.approx((16.64, 79.4), abs=0.05)
    assert _anchor(post, {"code": "S", "depth_mm": 150.0}, MATERIAL)["passed"] is False
    assert _anchor(post, None, MATERIAL)["passed"] is False


def test_every_open_edge_of_a_stair_gets_a_guard_and_a_house_without_a_drop_gets_none() -> None:
    for mirror in (False, True):
        house = {**_stair_house(mirror), "openings": []}
        out = run_civil_v2_pipeline(spec={"civil": {"soil_bearing_kpa": 80.0}}, architecture_geometry=house)
        geometry = out["updated_geometry"]
        rows = geometry["ancillary_geometry"]["guards_v2"]
        assert rows == out["civil_v2"]["guards"]["rows"]
        assert "stair_rail" in {row["kind"] for row in rows}
        for row in rows:
            assert row["status"].endswith("ENGINEER_VERIFY") and row["infill"]["clear_gap_mm"] <= 100
            # A guard is accepted only when a real beam holds every post.
            assert row["passed"] == all(anchor["passed"] for anchor in row["anchors"])
            if row["kind"] != "stair_rail":
                parts = guard_parts(row)
                top = max(part["origin_m"][2] + max(z for _, z in part["profile_sz_m"]) for part in parts)
                assert top == pytest.approx(row["base_z_m"] + row["height_m"])
    assert plan_guards({"floors": [], "walls": [], "openings": []}, 0.6, MATERIAL) == []


def _house_with_a_short_wall(mirror: bool) -> dict[str, Any]:
    """The wall nearest the ideal bay stops at the bathroom. The bedroom wall 0.30 m away meets every support."""
    rooms = [("PARK", "parking", 0, 0, 3.3, 5.8), ("LIV", "living_room", 3.3, .6, 7.05, 3.8),
             ("DIN", "dining_room", 3.3, 3.8, 7.05, 7.0), ("HALL", "hallway", 3.3, 7.0, 10.35, 8.2),
             ("BED1", "bedroom", 7.05, 0, 10.35, 3.5), ("BED2", "bedroom", 7.05, 3.5, 10.35, 7.0),
             ("KIT", "kitchen", 3.3, 8.2, 6.75, 10.35), ("BATH", "bathroom", 6.75, 8.2, 10.35, 10.35)]
    house: dict[str, Any] = {"floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0}], "rooms": [], "boundaries": [],
                             "walls": [], "openings": [], "ancillary_geometry": {}}
    for code, kind, x0, y0, x1, y1 in rooms:
        if mirror:
            x0, x1 = round(10.35 - x1, 4), round(10.35 - x0, 4)
        house["rooms"].append({"id": code, "floor_id": "f1", "room_type": kind})
        ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for order, (x, y) in enumerate(ring):
            house["boundaries"].append({"room_id": code, "vertex_order": order, "x_m": x, "y_m": y})
            end = ring[(order + 1) % 4]
            house["walls"].append({"id": f"{code}-{order}", "floor_id": "f1", "start_x_m": x, "start_y_m": y,
                                   "end_x_m": end[0], "end_y_m": end[1], "thickness_m": .15})
    if mirror:
        house["pilot_layout"] = {"archetype_id": "SC-1F-MUJI", "mirror_x": True}
    return house


@pytest.mark.parametrize("mirror", [False, True])
def test_a_column_line_moves_to_the_wall_that_carries_every_column(mirror: bool) -> None:
    from app.services.calculators.civil_v2.framing_load_path import build_framing_grid

    policy = resolve_civil_v2_profile({})["framing_policy"]
    house = _house_with_a_short_wall(mirror)
    grid = build_framing_grid(house, policy)
    start, end = (3.6, 3.3) if mirror else (6.75, 7.05)
    assert grid.x_axes == pytest.approx([0, end, 7.05, 10.35] if mirror else [0, 3.3, end, 10.35])
    move, = grid.axis_moves
    assert (move["from_m"], move["to_m"], move["columns_off_wall"]) == (start, end, [1, 0])
    # A door already in that wall keeps the old line, because a column may not stand in an opening.
    host = next(w for w in house["walls"] if w["start_x_m"] == w["end_x_m"] == end and
                min(w["start_y_m"], w["end_y_m"]) <= 5.0 and max(w["start_y_m"], w["end_y_m"]) >= 6.5)
    sign = 1 if host["end_y_m"] > host["start_y_m"] else -1
    house["openings"] = [{"wall_segment_id": host["id"], "opening_type": "door", "width_m": .9,
                          "position_along_wall_m": (5.4 - host["start_y_m"]) * sign - (0 if sign > 0 else .9)}]
    kept = build_framing_grid(house, policy)
    assert kept.axis_moves == () and start in kept.x_axes


@pytest.mark.parametrize("mirror", [False, True])
def test_a_new_plan_and_its_frame_choose_the_same_column_line(mirror: bool) -> None:
    from app.services.calculators.civil_v2.framing_load_path import build_framing_grid

    policy = resolve_civil_v2_profile({})["framing_policy"]
    house = _house_with_a_short_wall(mirror)
    grid = build_framing_grid(house, policy)
    # Walls that have no database number yet are still separate walls.
    unnamed = {**house, "walls": [{k: v for k, v in w.items() if k != "id"} for w in house["walls"]]}
    assert build_framing_grid(unnamed, policy).x_axes == grid.x_axes
    # The roof of a saved plan stands on its stored columns, so the frame stays under them.
    move, = grid.axis_moves
    for x, moved in ((move["from_m"], ()), (move["to_m"], grid.axis_moves)):
        house["ancillary_geometry"] = {"columns": [{"x_m": x, "y_m": 0.0}]}
        assert build_framing_grid(house, policy).axis_moves == moved
