"""Bar lengths, columns, founding levels, pedestals and stair frames, checked with separate hand formulas."""
from __future__ import annotations

import math
from typing import Any

import pytest
from shapely.geometry import Polygon, box

from app.services.calculators.civil_v2 import resolve_civil_v2_profile, run_civil_v2_pipeline
from app.services.calculators.civil_v2.column_design import _check, _interaction
from app.services.calculators.civil_v2.foundation_levels import required_top_m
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
    points = _interaction(200, 4, 12, 23.5, 390.0, 40.0, 9)
    assert points[0] == (pytest.approx(top), 0.0)
    assert points[-1][0] == pytest.approx(-0.9 * 390 * steel / 1000)
    assert 500 < top < 510
    case = {"combo_id": "U1", "p_kn": 625.0, "sustained_kn": 420.0}
    assert not _check(200, 4, 12, [case], 2650, MATERIAL, 40.0, 9)["passed"]
    larger = _check(250, 4, 16, [case], 2650, MATERIAL, 40.0, 9)
    assert larger["passed"] and larger["utilization"] < 1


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
        top = 0.52 * (0.85 * 23.5 * (row["width_mm"] ** 2 - steel) + 390 * steel) / 1000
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
    kept = next(s for s in model["stair_shafts"])["properties"]["stair_structure"]
    assert kept["passed"] and kept["waist_mm"] == plan["designs"][0]["waist_mm"]


def test_a_stair_without_solved_steps_reports_a_gap_and_adds_no_beam() -> None:
    bundle, model = _run(soil_bearing_kpa=80.0)
    plan, = bundle["framing"]["stair_frames"]
    assert plan["gaps"] and plan["beams"] == []
    assert not any(b.get("role") for b in model["beams_v2"])
    assert "stair" not in bundle["rebar_takeoff"]["summary"]["concrete_by_category_m3"]
    assert model["stair_shafts"][0]["properties"]["stair_structure"]["passed"] is False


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
            assert max(depths) == rule["max_width_m"]


def test_headroom_rule_skips_parking_and_uses_the_bedroom_height() -> None:
    from shapely.geometry import box as area

    from app.services.calculators.civil_v2.framing_load_path import _beam_headroom

    policy = resolve_civil_v2_profile({})["framing_policy"]
    floors = {1: {"id": "f1", "level_z_m": 0.0}}
    beam = {"floor_number": 2, "start_x_m": 0.0, "end_x_m": 4.0, "start_y_m": 2.0, "end_y_m": 2.0, "top_z_m": 3.2}
    shapes = {"r": area(0, 0, 4, 4)}

    def head(room_type: str) -> dict[str, Any] | None:
        return _beam_headroom(beam, floors, [{"id": "r", "floor_id": "f1", "room_type": room_type}], shapes, policy)

    assert head("parking") is None
    living, bedroom = head("living_room"), head("bedroom")
    assert living is not None and bedroom is not None
    assert (living["target_m"], bedroom["target_m"], living["underside_from_m"]) == (2.7, 2.5, 3.151)
    assert _beam_headroom({**beam, "floor_number": 1}, floors, [], shapes, policy) is None
