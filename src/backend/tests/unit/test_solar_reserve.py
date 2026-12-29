"""The solar reserve stands on the real roof faces, clear of edges and vents."""
from __future__ import annotations

import math

import pytest
from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.roof_geometry import solve_declared_hip_roof, solve_rectangular_roof
from app.services.calculators.solar_reserve import module_size_m, overlaps, reserve_plan
from app.services.generators.solar_reserve_sheet import reserve_notes

L_PLAN = [(0, 0), (4550, 0), (4550, 5800), (10350, 5800), (10350, 10850), (0, 10850)]
VENT = (9.72, 8.75)


def _hip(mirror: bool = False) -> dict:
    ring = [(-x, y) for x, y in L_PLAN][::-1] if mirror else L_PLAN
    return solve_declared_hip_roof(
        footprint_mm=ring, roof_type="hip", slope_deg=25, eave_elevation_mm=5869, overhang_mm=1000)


def _gable() -> dict:
    return solve_rectangular_roof(
        footprint_mm=[(0, 0), (7050, 0), (7050, 10350), (0, 10350)], roof_type="gable", slope_deg=15,
        eave_elevation_mm=3400, overhang_mm=600, gable_ridge_axis="X")


def _solar(count: int, strings: list[int]) -> dict:
    return {"panel_count": count, "panel_watt": 550.0, "string_panel_counts": strings}


@pytest.mark.parametrize(("roof", "solar", "vents"), [
    pytest.param(_hip(), _solar(14, [7, 7]), [VENT], id="hip_right"),
    pytest.param(_hip(True), _solar(14, [7, 7]), [(-VENT[0], VENT[1])], id="hip_left"),
    pytest.param(_gable(), _solar(7, [7]), [(3.5, 3.0)], id="gable"),
])
def test_every_panel_is_whole_and_clear(roof, solar, vents):
    plan = reserve_plan([("R", roof)], solar, vents)
    assert (plan["status"], plan["placed"]) == ("FITS", solar["panel_count"])
    assert overlaps(plan) == []
    faces = {str(face["id"]): face for face in roof["faces"]}
    long, short = module_size_m(550.0)
    for zone in plan["zones"]:
        face = faces[zone["face_id"]]
        cos = face["normal"][2]
        ground = [(x / 1000, y / 1000) for x, y, _ in face["vertices_mm"]]
        fx, fy = face["fall_direction_xy"]
        assert zone["panel_count"] == len(zone["panels_xy_m"]) <= zone["room_for"]
        for corners in zone["panels_xy_m"]:
            panel = Polygon(corners)
            assert Polygon(ground).covers(panel)
            assert panel.area / cos == pytest.approx(long * short, abs=0.002)
            # Measured in plan, a walkway up the slope is the shortest it can look.
            for a, b in zip(ground, ground[1:] + ground[:1]):
                assert LineString([a, b]).distance(panel) >= 0.60 * cos - 0.002
            assert all(Point(vent).distance(panel) >= 0.50 * cos - 0.02 for vent in vents)
        assert zone["azimuth_deg"] == pytest.approx(math.degrees(math.atan2(fx, fy)) % 360, abs=0.06)


def test_the_face_nearest_to_south_is_used_first():
    plan = reserve_plan([("R", _gable())], _solar(7, [7]))
    assert [zone["faces_th"] for zone in plan["zones"]] == ["ใต้"] and plan["split_strings"] == []


def test_a_roof_that_is_too_small_says_so():
    plan = reserve_plan([("R", _gable())], _solar(40, [10] * 4))
    assert plan["status"] == "DOES_NOT_FIT" and 0 < plan["placed"] < 40
    assert any(f"วางได้ {plan['placed']} จาก 40 แผง" in note for note in reserve_notes(plan, _solar(40, [10] * 4)))


def test_a_reserve_is_not_described_as_installed():
    solar = _solar(7, [7])
    ready = reserve_notes(reserve_plan([("R", _gable())], solar), solar)
    installed = reserve_notes(reserve_plan([("R", _gable())], {**solar, "installed": True}), solar)
    assert "ยังไม่ติดตั้ง" in ready[0] and "ยังไม่ติดตั้ง" not in installed[0]
