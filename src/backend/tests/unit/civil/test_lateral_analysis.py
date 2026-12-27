"""Whole-building wind and seismic analysis, from the province of the Brief to the members and the documents."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

import pytest

from app.services.calculators.civil_v2 import run_civil_v2_pipeline
from app.services.calculators.civil_v2.column_design import _opening_zones, _parking_zones, _sections
from app.services.calculators.civil_v2.lateral_analysis import _Frame, design_category, spectral_g
from app.services.calculators.civil_v2.profile_v2 import resolve_civil_v2_profile
from app.services.calculators.province_basis import BASIN_ZONES, site_seismic
from app.services.calculators.roof_site_wind import PROVINCE_GROUP
from app.services.generators.structural_basis_register import lateral_rows, pending_rows
from tests.helpers.run_consistency import check_bearing_from_reactions
from tests.unit.civil.test_civil_v2_benchmarks import _l_shaped_hip_two_storey_house, _synthetic_two_storey_house

CATEGORY_D = {"กาญจนบุรี", "เชียงราย", "เชียงใหม่", "ตาก", "น่าน", "พะเยา", "แพร่", "แม่ฮ่องสอน", "ลำปาง", "ลำพูน",
              "อุตรดิตถ์", "สุโขทัย"}


@pytest.fixture(scope="module")
def houses() -> dict[str | None, dict[str, Any]]:
    """The same house without a province, in Bangkok and in Chiang Mai."""
    found = {}
    for province in (None, "กรุงเทพมหานคร", "เชียงใหม่"):
        spec: dict[str, Any] = {"civil": {"soil_bearing_kpa": 120.0}}
        if province:
            spec["site"] = {"province": province}
        found[province] = run_civil_v2_pipeline(
            spec=spec, architecture_geometry=deepcopy(_synthetic_two_storey_house()), roof_total_dead_kn=60.0,
            roof_total_live_kn=50.0, roof_wind_down_kn=20.0, roof_wind_uplift_kn=60.0)["civil_v2"]
    return found


def test_a_portal_on_pinned_pads_matches_the_hand_calculation() -> None:
    frame = _Frame((2.0, 0.0), 1)
    stiff, height = 2000.0, 1.5
    for stack, x in (("A", 0.0), ("B", 4.0)):
        frame.column(f"foot:{stack}", stack, None, x, 0.0, height, (stiff, stiff), 1e9)
    frame.beam("beam", 0, 0, ("A", "B"), 4.0, 1e9)
    # Another pair of posts across the plan holds the frame against twist and against sway along Y.
    for stack, x in (("C", 0.0), ("D", 4.0)):
        frame.column(f"foot:{stack}", stack, None, x, 5.0, height, (stiff, stiff), 1e9)
    frame.beam("back", 0, 0, ("C", "D"), 4.0, 1e9)
    frame.beam("left", 0, 1, ("A", "C"), 5.0, 1e9)
    frame.beam("right", 0, 1, ("B", "D"), 5.0, 1e9)
    frame.centre = (2.0, 2.5)
    moves, forces = frame.solve({"push": [(0, 40.0, 0.0, 0.0)]})
    # Four posts, pinned at the foot and held at the head by a stiff beam, each 3EI/h^3.
    assert moves["push"][0] == pytest.approx(40.0 / (4 * 3 * stiff / height ** 3), rel=1e-4)
    for stack in "ABCD":
        foot, head, shear = forces["push"][f"foot:{stack}"]["x"]
        assert abs(shear) == pytest.approx(10.0, rel=1e-4) and foot == 0.0
        assert abs(head) == pytest.approx(10.0 * height, rel=1e-4)
    # Overturning of one frame, 20 kN at 1.5 m, goes to a couple 4 m apart. The leeward post is pressed.
    assert forces["push"]["foot:B"]["n"] == pytest.approx(20.0 * height / 4.0, rel=1e-4)
    assert forces["push"]["foot:A"]["n"] == pytest.approx(-20.0 * height / 4.0, rel=1e-4)
    assert abs(forces["push"]["beam"]["m"][0]) == pytest.approx(10.0 * height, rel=1e-4)


def test_the_category_follows_the_two_tables_of_the_standard() -> None:
    assert [design_category(v, 0.0, 0.14, True) for v in (0.166, 0.167, 0.33, 0.50)] == list("กขคง")
    assert design_category(0.30, 0.25, 0.14, False) == "ข"
    assert design_category(0.30, 0.25, 0.80, False) == "ง" == design_category(0.10, 0.25, 0.80, True)
    assert spectral_g({"sds_g": 0.6, "sd1_g": 0.3}, 0.14) == 0.6
    assert spectral_g({"sds_g": 0.6, "sd1_g": 0.3}, 1.0) == pytest.approx(0.3)


def test_every_province_is_either_calculated_or_exempt() -> None:
    calculated = set()
    for name in PROVINCE_GROUP:
        seismic = resolve_civil_v2_profile({"site": {"province": name}})["seismic"]
        assert seismic["status"] in {"PRELIMINARY_PROVINCE_BASIS", "EXEMPT_LOW_RISE_HOUSE"}, name
        if seismic["status"] == "PRELIMINARY_PROVINCE_BASIS":
            assert seismic["sds_g"] >= 0.5 and seismic["sd1_g"] > 0, name
            calculated.add(name)
        else:
            assert seismic["sds_g"] is None, name
        # A third storey ends the exemption.
        tall = site_seismic({"province": name}, 3)
        assert tall is not None and tall["low_seismic_house_exemption"] is False
        assert tall["applied_to_frame"] == (tall["design_category"] != "ก"), name
    assert calculated == CATEGORY_D
    assert set(BASIN_ZONES) <= set(PROVINCE_GROUP)
    bangkok = resolve_civil_v2_profile({"site": {"province": "กรุงเทพมหานคร"}}, storeys=3)["seismic"]
    assert bangkok["status"] == "PRELIMINARY_PROVINCE_BASIS" and spectral_g(bangkok, 0.2) == pytest.approx(0.191)


@pytest.mark.parametrize("province", [pytest.param(None, id="none"), pytest.param("กรุงเทพมหานคร", id="bangkok"),
                                      pytest.param("เชียงใหม่", id="chiangmai")])
def test_the_house_stands_with_its_lateral_load(houses: dict[str | None, dict[str, Any]], province: str | None) -> None:
    record = houses[province]["lateral_analysis"]
    assert record["wind"]["base_shear_x_kn"] > 0 and record["wind"]["base_shear_y_kn"] > 0
    assert record["balance_error_kn"] < 1e-3
    assert record["failed"] == [] and record["passed"] is True, record["failed"]
    assert record["seismic"]["applied"] is (province == "เชียงใหม่")
    assert all(row["lateral"]["passed"] for row in houses[province]["column_designs"] if "lateral" in row)
    assert all(row["lateral"]["utilization"] <= 1.0 for row in houses[province]["beam_designs"] if "lateral" in row)
    assert any("lateral" in row for row in houses[province]["column_designs"])
    assert all(pad["hold_down"]["passed"] for pad in houses[province]["foundations"])


def test_the_seismic_force_and_the_details_of_a_high_province(houses: dict[str | None, dict[str, Any]]) -> None:
    civil, calm = houses["เชียงใหม่"], houses["กรุงเทพมหานคร"]
    quake = civil["lateral_analysis"]["seismic"]
    assert quake["design_category"] == "ง" and quake["member_factor"] == 1.4
    assert quake["cs"] == pytest.approx(quake["sds_g"] / 5.0, abs=1e-4)
    assert quake["base_shear_kn"] == pytest.approx(quake["cs"] * quake["effective_weight_kn"], rel=1e-3)
    assert math.fsum(row["force_kn"] for row in quake["levels"]) == pytest.approx(quake["base_shear_kn"], abs=0.01)
    assert 0 < quake["effective_weight_kn"] < math.fsum(r["dead_kn"] for r in civil["framing"]["column_reactions"])
    for row in civil["column_designs"]:
        side = min(row["width_mm"], row["depth_mm"])
        assert row["tie_spacing_mm"] <= min(8 * row["bar_diameter_mm"], side / 2)
    for row in civil["beam_designs"]:
        if "lateral" in row:
            assert row["stirrup_zones_mm"][0] <= min(1000 * row["depth_m"] / 4, 8 * row["main_bar_diameter_mm"], 300)
    # The takeoff that feeds the BOQ holds the closer ties and the larger members.
    weight = {name: math.fsum(r["weight_kg"] for r in run["rebar_takeoff"]["rebar_rows"]) for name, run in (("high", civil), ("low", calm))}
    assert weight["high"] > weight["low"]
    assert all(row["passed"] for row in civil["lateral_analysis"]["joints"] + civil["lateral_analysis"]["tie_beams"])
    # Every pad is deep enough for the hooks of its starter bars, and its load is rebuilt from the frozen reactions.
    assert all(post["passed"] for pad in civil["foundations"] for post in pad["pedestals"])
    assert any(post["pu_min_kn"] < 0 and post["tension_hook_developed"] for pad in civil["foundations"] for post in pad["pedestals"])
    for run in (civil, calm):
        for pad in run["foundations"]:
            check_bearing_from_reactions(run, pad)


def test_a_column_grows_away_from_a_door_and_the_parking_bay() -> None:
    walls = [{"id": "w1", "floor_id": "f1", "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 4.0, "end_y_m": 0.0, "thickness_m": 0.15}]
    ring = [(0.0, 0.0), (4.0, 0.0), (4.0, 5.0), (0.0, 5.0)]
    geometry = {
        "walls": walls, "openings": [{"wall_segment_id": "w1", "position_along_wall_m": 1.0, "width_m": 0.9}],
        "rooms": [{"id": "r1", "floor_id": "f1", "room_type": "parking"}],
        "boundaries": [{"room_id": "r1", "x_m": x, "y_m": y, "vertex_order": n} for n, (x, y) in enumerate(ring)]}
    line, = _opening_zones(geometry)["f1"]
    assert line.length == pytest.approx(0.9) and line.bounds[0] == pytest.approx(1.0)
    bay, = _parking_zones(geometry)["f1"]
    assert bay.bounds[1] == pytest.approx(0.075, abs=1e-6)  # The floor starts at the face of the wall.
    # Growth along X covers the door, so only the depth grows, up to a short side of 0.4 of the long side.
    beside_door = _sections((200, 200), lambda pair: max(0.0, pair[0] / 2000 - 0.1))
    assert beside_door == [(200, 200), (200, 250), (200, 300), (200, 350), (200, 400), (200, 450), (200, 500)]
    assert _sections((200, 200), lambda pair: 0.0)[-1] == (400, 400)


def test_the_documents_name_the_result_and_an_earlier_run_still_reads(houses: dict[str | None, dict[str, Any]]) -> None:
    high = {row[0]: row[1] for row in lateral_rows(houses["เชียงใหม่"])}
    assert f"{houses['เชียงใหม่']['lateral_analysis']['seismic']['base_shear_kn']:.2f} kN" in high["แรงเฉือนที่ฐานจากแผ่นดินไหว V"]
    calm = {row[0]: row[1] for row in lateral_rows(houses["กรุงเทพมหานคร"])}
    assert "แรงเฉือนที่ฐานจากแผ่นดินไหว V" not in calm and "kPa" in calm["แรงลมด้านข้างทั้งหลัง"]
    texts = {name: next(row[1] for row in pending_rows(run) if row[0] == "แผ่นดินไหว") for name, run in houses.items()}
    assert texts[None].startswith("ยังไม่ได้คำนวณ") and "ข้อ 1.1.2.3" in texts["กรุงเทพมหานคร"]
    assert texts["เชียงใหม่"].startswith("คำนวณแรงด้านข้างเบื้องต้นแล้ว")
    assert all("วิศวกร" in texts[name] for name in ("กรุงเทพมหานคร", "เชียงใหม่"))
    earlier = {key: value for key, value in houses[None].items() if key != "lateral_analysis"}
    assert lateral_rows(earlier) == [] and pending_rows(earlier)


def test_str_calc_pdf_pairs_bending_and_shear_with_their_governing_cases() -> None:
    from io import BytesIO

    import pymupdf
    from reportlab.platypus import SimpleDocTemplate

    from app.services.calculators.civil_v2.column_design import _check_lateral
    from app.services.generators.pdf_design_system import REPORT_MARGIN, REPORT_PAGE_SIZE
    from app.services.generators.structural_calc_generator import StructuralCalcGenerator

    # Equal axial loads in a square column isolate the two different governing actions.
    sway = _check_lateral(
        width=350, depth=350, count=8, dia=16, cover=40, tie=9, clear_mm=3000, seismic=False,
        material={"fc_mpa": 24.0, "fy_main_mpa": 400.0, "fy_tie_mpa": 240.0},
        cases=[
            {"combo_id": "U3 +WX", "p_kn": 150.0, "mx_knm": 35.0, "my_knm": 0.0, "vx_kn": 5.0, "vy_kn": 0.0},
            {"combo_id": "U4 -WY", "p_kn": 150.0, "mx_knm": 0.0, "my_knm": 8.0, "vx_kn": 0.0, "vy_kn": 25.0},
        ],
    )
    assert (sway["combo_id"], sway["shear_combo_id"]) == ("U3 +WX", "U4 -WY")
    bending, shear = f"{sway['utilization']:.3f}", f"{sway['shear_utilization']:.3f}"
    assert bending != shear
    earlier = {key: value for key, value in sway.items() if key != "shear_combo_id"}
    report = StructuralCalcGenerator()
    story: list[Any] = []
    report._append_lateral_analysis(story, report._build_styles(), {
        "profile": {"seismic": {}}, "lateral_analysis": {},
        "column_designs": [{"column_label": "C01", "lateral": sway}, {"column_label": "C02", "lateral": earlier}],
    })
    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=REPORT_PAGE_SIZE, leftMargin=REPORT_MARGIN, rightMargin=REPORT_MARGIN).build(story)
    import os
    from pathlib import Path
    if os.environ.get("GITHUB_REF") == "refs/heads/worker/codex/bim124-doc-followthrough":
        Path("../../_worker_report/STR-CALC-sample.pdf").write_bytes(buffer.getvalue())
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        text = " ".join(" ".join(page.get_text() for page in pdf).split())
    headings, rows = text.split("C01", 1)
    current, legacy = rows.split("C02", 1)
    assert "Bending case / use Shear case / use" in headings
    assert f"U3 +WX / {bending} U4 -WY / {shear}" in current
    assert f"U3 +WX / {bending} Not recorded / {shear}" in legacy


def test_a_hip_house_with_a_solved_roof_takes_its_wind_from_the_roof_shape() -> None:
    spec, geometry = _l_shaped_hip_two_storey_house()
    spec["site"] = {"province": "เชียงใหม่"}
    civil = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)["civil_v2"]
    record = civil["lateral_analysis"]
    assert not any("ความสูงหลังคาสมมติ" in gap for gap in record["gaps"])
    assert record["seismic"]["applied"] and record["balance_error_kn"] < 1e-3
    # Four columns stand at the parking bay. They need more depth than the wall line leaves, so the run stays failed
    # and names them. The columns that are free to grow all pass.
    rows = {row["column_label"]: row for row in civil["column_designs"]}
    tight = {label.split("-F")[0] for label, row in rows.items() if row.get("blocked_by_plan")}
    assert record["passed"] is False and tight and tight <= {"C-B1", "C-B2", "C-C1", "C-C2"}
    assert all(any(label in gap and "ที่จอดรถ" in gap for gap in record["gaps"]) for label in tight)
    assert all(row["passed"] for label, row in rows.items() if label.split("-F")[0] not in tight), record["failed"]


def test_the_same_hip_house_carries_the_wind_of_bangkok() -> None:
    spec, geometry = _l_shaped_hip_two_storey_house()
    spec["site"] = {"province": "กรุงเทพมหานคร"}
    civil = run_civil_v2_pipeline(spec=spec, architecture_geometry=geometry, prepare_draft_frame=True)["civil_v2"]
    record = civil["lateral_analysis"]
    assert record["wind"]["applied"] and not record["seismic"]["applied"]
    assert record["failed"] == [] and record["passed"] is True, record["failed"]
