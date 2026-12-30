"""Bypass, tank vent, cleanouts, traps, joints and soakaway pits, measured apart from their design code."""
import io
import math
from copy import deepcopy
from decimal import Decimal
from itertools import pairwise
from types import SimpleNamespace

import fitz
import openpyxl
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas

from app.services.brief_configuration import FIELDS, _valid
from app.services.calculators.pipe_accessories import WYE_EDITION, takeoff
from app.services.calculators.public_price_reference import equipment_price_snapshot, site_parts_price_snapshot, unbilled_price_snapshot
from app.services.calculators.sanitary import household_tank_minimum, septic_tank_size
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.pipe_line_sheet import valve_rows
from app.services.generators.site_parts_sheet import draw_site_parts_sheet, part_notes, site_parts_book
from app.services.generators.site_storm_sheet import draw_storm_sheet, has_storm_sheet
from app.services.generators.site_works_sheet import (
    draw_site_profiles, draw_site_system_views, draw_site_works_sheet, site_works_sheet,
)
from app.services.generators.unbilled_work import unbilled_work
from app.services.sanitary_site_parts import _bypass, _under_house, checked_parts, frozen_choice, part_lines
from app.services.sanitary_site_works import _Site, design_site_works, drafted_site_works, feed_head
from app.services.site_storm_drainage import PRICE_NOTE, capacity_lpm, storm_lines
from app.services.soakaway import design_rate
from tests.unit.test_sanitary_site_works import _samples, _source

CHOICE = {"version": 1, "public_drain": None, "sealed_floor_drain": False}
# Test inputs only. The gap to the house is below the code value on purpose, so that pits fit this small lot.
SOIL = {"public_drain": "none", "percolation_min": 4.0, "groundwater_depth_m": 4.0, "house_gap_m": 1.0}


def _works(hand="drawn", **choice):
    rows, house, panel, model, sanitary, electrical = _source(hand)
    source = rows, house, panel, model, {**sanitary, "daily_demand_l": 800.0}, electrical
    return source, design_site_works(*source, {**CHOICE, **choice})


@pytest.fixture(scope="module", params=["drawn", "mirrored"])
def built(request):
    source, works = _works(request.param)
    assert works["status"] == "DRAFTED" and works["parts"]["missing"] == {}, works["parts"]["missing"]
    return source, works


def _pipe(works, key):
    return next(p for p in works["pipes"] if p["id"] == key)


def _gap(point, axis):
    return min(math.dist(point, p) for p in _samples(axis, 0.01))


def test_a_run_without_the_choice_keeps_its_issued_works(built):
    source, works = built
    before = design_site_works(*source)
    assert "parts" not in before and "soakaway" not in before
    old = {row["id"]: row for row in (*before["nodes"], *before["pipes"])}
    new = {row["id"]: row for row in (*works["nodes"], *works["pipes"])}
    assert all(new[key] == row for key, row in old.items())
    assert new.keys() - old.keys() == {"SW-05", "SV-01", "BP-01", "BP-02", "VT-01"} | {
        row["id"] for row in works["parts"]["cleanouts"]}


def test_the_bypass_leaves_the_buried_line_and_joins_past_the_pump(built):
    (_, _, _, model, *_), works = built
    bypass, incoming, feed = (_pipe(works, key) for key in ("SW-05", "SW-02", "SW-04"))
    points = bypass["points"]
    assert _gap(points[0], incoming["points"]) < 0.011 and points[0][2] == pytest.approx(-0.35)
    assert _gap(points[-1], feed["points"]) < 0.011 and points[-1][2] > feed["points"][0][2]
    joint = next(n for n in works["nodes"] if n["id"] == "BP-01")
    assert joint["under_house"] is False and not (1 <= joint["x_m"] <= 7 and 1 <= joint["y_m"] <= 6)
    assert (bypass["material"], bypass["diameter_mm"]) == (feed["material"], feed["diameter_mm"])
    for tank in (n for n in works["nodes"] if n["kind"] in {"storage_tank", "treatment_tank"}):
        for x, y, z in _samples(points):
            assert math.dist((x, y), (tank["x_m"], tank["y_m"])) > tank["diameter_m"] / 2 or not (
                tank["bottom_m"] < z < tank["top_m"])
    drains = [p["points"] for p in works["pipes"] if p["system"] == "drain"]
    drains += [[(*p, z) for p, z in zip(s.points, s.elevations_m, strict=True)]
               for s in model.segments if s.system_class in {"soil", "drain"}]
    low = [p for p in _samples(points, 0.1) if p[2] < -0.34]
    for axis in drains:
        for d in _samples(axis, 0.1):
            assert all(math.dist(p[:2], d[:2]) > 0.24 or p[2] - d[2] >= 0.3 for p in low)
    marks = {row["mark"]: row for row in valve_rows(works)}
    assert marks.keys() == {"V-01", "V-02", "V-03", "V-04", "V-05", "CV-01", "CV-02"}
    assert {marks[key]["pipe"] for key in ("V-05", "CV-02")} == {"SW-05"}


def test_the_bypass_takes_the_level_pipe_when_the_riser_is_out_of_reach():
    source, works = _works()
    feed = _pipe(works, "SW-04")
    z = feed["points"][0][2]
    # A riser too short for the tee leaves only the level part of the line.
    x, y = feed["points"][0][:2]
    level = [(x, y, z), (x + 1.6, y, z)]
    feed["points"] = [*level, (x + 1.6, y, z + 0.4)]
    works["pipes"] = [p for p in works["pipes"] if p["id"] in {"SW-01", "SW-02", "SW-03", "SW-04"}]
    points = _bypass(_Site(*source[:4]), works)["pipes"][0]["points"]
    assert points[-1][2] == points[-2][2] == pytest.approx(z) and points[0][2] == pytest.approx(-0.35)
    assert _gap(points[-1], level) < 0.011 and math.dist(points[-1], level[0]) >= 0.39


def test_the_closed_bypass_adds_no_pump_head(built):
    source, works = built
    check = {"required_m": 10.0, "design_m": 12.0, "flow_lpm": 60.0, "assumed_inlet_length_m": 0.0}
    assert feed_head(works, check) == feed_head(design_site_works(*source), check)


def test_the_tank_vent_ends_over_the_roof_and_away_from_openings(built):
    (_, house, *_), works = built
    vent = _pipe(works, "SV-01")
    tank = next(n for n in works["nodes"] if n["id"] == "ST-01")
    points = vent["points"]
    assert vent["system"] == "vent" and vent["diameter_mm"] >= 50
    assert math.dist(points[0][:2], (tank["x_m"], tank["y_m"])) < tank["diameter_m"] / 2
    assert points[0][2] == pytest.approx(tank["top_m"], abs=0.001)
    # Every level leg climbs away from the tank, so water in the pipe returns to it.
    assert all(b[2] > a[2] for a, b in pairwise(points))
    x, y, top = points[-1]
    assert (x, y) == tuple(points[-2][:2]) and top >= 3.0
    if 0 <= x <= 8 and 0 <= y <= 7:
        assert top >= 4.5 + 0.3
    for row in house["openings"]:
        if math.dist((x, y), row["center_m"]) < 3.0:
            assert top >= row["z_bottom_m"] + row["height_m"] + 0.9


def test_every_cleanout_sits_on_its_pipe_and_every_fixture_has_one_trap(built):
    (_, _, _, model, *_), works = built
    axes = {s.segment_id: [(*p, z) for p, z in zip(s.points, s.elevations_m, strict=True)] for s in model.segments}
    parts = works["parts"]
    assert parts["cleanouts"]
    for row in parts["cleanouts"]:
        assert _gap(row["axis_m"], axes[row["pipe"]]) < 0.011 and row["extension_m"] > 0
        node = next(n for n in works["nodes"] if n["id"] == row["id"])
        assert node["level_m"] == pytest.approx(row["axis_m"][2] + row["extension_m"], abs=0.002)
    main = next(s for s in model.segments if s.segment_id == "STACK-OUT-01")
    assert any(row["reason"] == "ต้นท่อเมน" and math.dist(row["axis_m"][:2], main.points[0]) < 0.9 for row in parts["cleanouts"])
    assert [row["fixture_id"] for row in parts["traps"]] == sorted(f.fixture_id for f in model.fixtures)
    assert {row["fixture_id"] for row in parts["traps"] if row["integral"]} == {"WC"}
    assert [row["id"] for row in parts["flexible_joints"]] == ["FJ-01", "FJ-02"]


def test_a_sealed_floor_drain_gets_no_second_trap():
    _, works = _works(sealed_floor_drain=True)
    assert {row["fixture_id"] for row in works["parts"]["traps"] if row["integral"]} == {"WC", "FD"}


def test_the_other_hand_has_the_same_parts():
    drawn, mirrored = (_works(hand)[1] for hand in ("drawn", "mirrored"))
    for a, b in zip(drawn["nodes"], mirrored["nodes"], strict=True):
        assert a["id"] == b["id"] and (8 - a["x_m"], a["y_m"], a["level_m"]) == pytest.approx(
            (b["x_m"], b["y_m"], b["level_m"]), abs=0.003)
    assert [p["length_m"] for p in drawn["pipes"]] == pytest.approx([p["length_m"] for p in mirrored["pipes"]], abs=0.003)


def test_each_part_is_billed_once_with_a_source(built):
    _, works = built
    book = site_parts_price_snapshot()
    lines, gaps = part_lines(works, book)
    parts = works["parts"]
    refs = [line[0] for line in lines]
    assert not gaps and len(set(refs)) == len(refs)
    assert sum(ref.startswith("trap.") for ref in refs) == sum(row["integral"] is None for row in parts["traps"])
    assert sum(ref.startswith("cleanout.CO") for ref in refs) == len(parts["cleanouts"])
    assert next(line[2] for line in lines if line[0] == "tank_vent.SV-01") == _pipe(works, "SV-01")["length_m"]
    for code in {line[4] for line in lines}:
        rate = book["rates"][code]
        assert rate.get("pipe_code") or Decimal(rate["material"]) > 0 and rate["url"].startswith("https://") and rate["source"]
    assert book["valves"].keys() == {"V-05", "CV-02"} and not book["valves"].keys() & equipment_price_snapshot()["valves"].keys()
    assert part_lines(None, book) == ([], [])


def test_a_buried_pipe_below_the_house_is_named_with_its_length(built):
    (rows, house, panel, model, *_), works = built
    assert works["parts"]["under_house"] == [] and "ผ่านใต้บ้าน" not in " ".join(part_notes(works))
    site = _Site(rows, house, panel, model)
    # The house is 6 m wide. The path enters below it, crosses it and rises on the other side.
    line = {**_pipe(works, "SW-02"), "points": [[0.0, 3.0, -0.35], [8.0, 3.0, -0.35], [8.0, 3.0, 1.0], [0.0, 3.0, 1.0]]}
    row, = _under_house(site, {"pipes": [line]})
    assert row["id"] == "SW-02" and 6.0 <= row["length_m"] <= 6.3
    text = " ".join(part_notes({**works, "parts": {**works["parts"], "under_house": [row]}}))
    assert f"ผ่านใต้บ้าน SW-02 {row['length_m']:.2f} ม." in text


def test_a_changed_register_is_rejected(built):
    _, works = built
    register = {"model_hash": "m", "site_works": {**works, "model_hash": "m"}}
    assert drafted_site_works(register) and checked_parts(works) is works["parts"]
    for change in (lambda w: w["parts"]["cleanouts"].pop(), lambda w: w["parts"].update(version=9),
                   lambda w: w["pipes"].remove(_pipe(w, "SW-05"))):
        broken = deepcopy(works)
        change(broken)
        with pytest.raises(ValueError):
            checked_parts(broken)


def test_horizontal_drains_meet_through_a_wye_and_old_runs_keep_the_tee():
    main = dict(id="main", system="soil", material="PVC", dn_mm=100, points=[[0, 0, 0], [1, 0, -.01], [2, 0, -.02]])
    branch = dict(id="branch", system="drain", material="PVC", dn_mm=50, points=[[1, 1, .01], [1, 0, -.01]])
    riser = {**branch, "points": [[1, 0, 1], [1, 0, -.01]]}
    vent = {**branch, "system": "vent"}

    def joint(arm, *edition):
        return next(p for p in takeoff([main, arm], 5.0, *edition) if len(p["legs"]) == 3)

    assert joint(branch)["kind"] == "tee" and joint(branch, WYE_EDITION)["kind"] == "wye"
    assert joint(branch, WYE_EDITION)["material_thb"] == 179.9
    assert joint(riser, WYE_EDITION)["kind"] == joint(vent, WYE_EDITION)["kind"] == "tee"
    with pytest.raises(ValueError):
        takeoff([main], 0.0, "other")


@pytest.mark.parametrize(("people", "litres", "size"), [
    (4, 1400, 1500), (5, 1700, 2000), (6, 2000, 2000), (7, 3250, 4000), (10, 3250, 4000), (15, 4800, 5000)])
def test_the_treatment_tank_is_never_below_the_notice(people, litres, size):
    result = septic_tank_size(200.0 * people, occupants=people)
    assert result["volume_l"] == litres and result["tank_unit_sizes_l"] == [size]
    assert result["legal_minimum_l"] == household_tank_minimum(people)[0] <= size


@pytest.mark.parametrize(("people", "expected"), [
    (16, (6500, 5000, 1500)), (20, (6500, 5000, 1500)), (21, (7900, 6000, 1900)),
    (60, (17300, 12800, 4500)), (200, (52500, 37500, 15000)),
])
def test_the_extended_household_table(people, expected):
    assert household_tank_minimum(people) == expected
    result = septic_tank_size(3200.0, occupants=people)
    assert result["volume_l"] == result["legal_minimum_l"] == expected[0]
    assert result["recommended_size_l"] >= expected[0]


def test_the_notice_stops_at_two_hundred_and_old_runs_keep_the_formula():
    assert household_tank_minimum(201) is None
    old = septic_tank_size(1400.0)
    assert old["volume_l"] == 2300 and "occupants" not in old and "legal_minimum_l" not in old


def test_the_soakaway_waits_for_its_inputs():
    assert _works()[1]["soakaway"]["status"] == "HOLD"
    assert _works(public_drain="available")[1]["soakaway"]["status"] == "NOT_NEEDED"
    row = _works(public_drain="none")[1]
    assert row["soakaway"]["status"] == "HOLD" and len(row["soakaway"]["missing"]) == 2
    out = next(n for n in row["nodes"] if n["id"] == "OUT-01")
    assert "รอบ่อซึม" in out["name"] and not any(n["kind"] == "soakaway_pit" for n in row["nodes"])


@pytest.mark.parametrize("hand", ["drawn", "mirrored"])
def test_pits_hold_the_daily_flow_and_keep_every_gap(hand):
    (rows, house, *_), works = _works(hand, **SOIL)
    row = works["soakaway"]
    assert row["status"] == "PRELIMINARY", row
    pits = [n for n in works["nodes"] if n["kind"] == "soakaway_pit"]
    assert len(pits) == row["pits"] and row["area_m2"] >= row["needed_area_m2"] == 7.84
    xs, ys = [r["x_m"] for r in rows], [r["y_m"] for r in rows]
    corners = [w[k] for w in house["walls"] for k in ("start_m", "end_m")]
    x0, x1 = min(p[0] for p in corners), max(p[0] for p in corners)
    y0, y1 = min(p[1] for p in corners), max(p[1] for p in corners)
    area = 0.0
    for pit in pits:
        x, y = pit["x_m"], pit["y_m"]
        assert min(x - min(xs), max(xs) - x, y - min(ys), max(ys) - y) >= 2.5 - 1e-3
        assert math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)) >= 1.5 - 1e-3
        assert pit["bottom_m"] >= -3.0 and pit["level_m"] - pit["bottom_m"] >= 1.0 - 1e-3
        area += math.pi * (min(pit["level_m"] - 0.15, -0.5) - pit["bottom_m"])
    assert area == pytest.approx(row["area_m2"], abs=0.02)
    assert not any(n["kind"] in {"inspection_chamber", "outfall"} for n in works["nodes"])
    tank = next(n for n in works["nodes"] if n["id"] == "ST-01")
    assert all(math.dist((p["x_m"], p["y_m"]), (tank["x_m"], tank["y_m"])) >= tank["diameter_m"] / 2 + 0.8 - 1e-3 for p in pits)
    drains = [p for p in works["pipes"] if p["system"] == "drain"]
    assert [p["from"] for p in drains] == ["ST-01", *(p["to"] for p in drains[:-1])]
    assert drains[-1]["to"] == pits[-1]["id"] and "OUT-01" not in {n["id"] for n in works["nodes"]}
    for pipe in drains:
        a, b = pipe["points"]
        assert (a[2] - b[2]) / math.dist(a[:2], b[:2]) == pytest.approx(0.01, abs=1e-4)
    lines, gaps = part_lines(works, site_parts_price_snapshot())
    billed = {line[0]: line[2] for line in lines if line[0].startswith("soakaway.")}
    assert not gaps and billed == {f"soakaway.ring.{n['id']}": 9 for n in pits} | {f"soakaway.lid.{n['id']}": 1 for n in pits}


def test_a_lot_without_room_states_the_shortage():
    row = _works(**{**SOIL, "soil": "clay_loam"})[1]
    assert row["soakaway"]["status"] == "NOT_FEASIBLE" and "ต้องการพื้นที่ซึม 100.0" in row["soakaway"]["reason"]
    assert any(n["id"] == "OUT-01" for n in row["nodes"])
    shallow = _works(**{**SOIL, "groundwater_depth_m": 1.2})[1]
    assert shallow["soakaway"]["status"] == "NOT_FEASIBLE" and "น้ำใต้ดินลึก 1.2 ม. ตื้นเกินไป" in shallow["soakaway"]["reason"]
    # Without an answer the gap to the house is the 6 m of the code, and no yard of this lot is that deep.
    standard = _works(**{key: value for key, value in SOIL.items() if key != "house_gap_m"})[1]["soakaway"]
    assert standard["status"] == "NOT_FEASIBLE" and standard["house_gap_m"] == 6.0 and "ห่างบ้าน 6 ม." in standard["reason"]


@pytest.mark.parametrize(("answer", "words"), [
    ({"percolation_min": 31.0}, "ช้ากว่า 30 นาที"), ({"soil": "clay"}, "ดินเหนียวใช้บ่อซึมไม่ได้"),
    ({"well_gap_m": 35.0, "water_gap_m": 15.0, "domestic_water_gap_m": 15.0}, "แหล่งน้ำอุปโภคบริโภค 15 ม."),
    ({"well_gap_m": 29.0}, "บ่อน้ำดื่ม 29 ม."), ({"water_gap_m": 9.0}, "แหล่งน้ำสาธารณะ 9 ม.")])
def test_a_rule_that_fails_refuses_the_pit(answer, words):
    row = _works(**{**SOIL, **answer})[1]
    assert row["soakaway"]["status"] == "NOT_FEASIBLE" and words in row["soakaway"]["reason"]
    assert not any(n["kind"] == "soakaway_pit" for n in row["nodes"])


@pytest.mark.parametrize(("minutes", "rate"), [
    (1, 204), (2, 143), (3, 118), (4, 102), (5, 90), (10, 65), (15, 52), (30, 37)])
def test_the_rate_follows_the_table_of_the_code(minutes, rate):
    assert design_rate(None, minutes)[0] == pytest.approx(rate, abs=1.5)


def test_the_lower_rate_governs_and_soil_alone_asks_for_a_test():
    assert design_rate("sandy_loam", 4.0)[0] == 24.0 and design_rate("coarse_sand", 30.0)[0] < 38
    assert design_rate("fine_sand", None)[0] == 33.0 and "ต้องทดสอบ" in design_rate("fine_sand", None)[1]
    assert design_rate(None, None) == (None, "")


def test_a_tank_near_the_boundary_is_named_with_its_gap(built):
    _, works = built
    for gap, warned in ((1.99, True), (2.0, False)):
        text = " ".join(part_notes({**works, "treatment": {**works["treatment"], "boundary_gap_m": gap}}))
        assert ("1607/2518" in text) is warned and (f"{gap:.2f} ม. น้อยกว่า 2 ม." in text) is warned


def test_a_drinking_well_answer_does_not_clear_the_other_domestic_water_sources():
    answers = {**SOIL, "well_gap_m": 35.0, "water_gap_m": 30.0}
    unknown = _works(**answers)[1]["soakaway"]
    assert any("แหล่งน้ำอุปโภคบริโภค" in text for text in unknown["open"])
    boundary = _works(**answers, domestic_water_gap_m=30.0)[1]["soakaway"]
    assert boundary["status"] == "PRELIMINARY"
    assert not any("แหล่งน้ำอุปโภคบริโภค" in text for text in boundary["open"])


def test_the_brief_answers_are_frozen_once():
    paths = [path for path in FIELDS if FIELDS[path][0] == "ระบายน้ำทิ้ง"]
    assert len(paths) == 8
    path = "catalog.soakaway_domestic_water_gap_m"
    assert path in paths and _valid(path, 30.0) and not _valid(path, -1)
    assert frozen_choice({"fields": {path: {"value": 30.0}}})["domestic_water_gap_m"] == 30.0
    assert _valid("catalog.public_drain", "none") and not _valid("catalog.public_drain", "maybe")
    assert _valid("catalog.groundwater_depth_m", 2.5) and not _valid("catalog.groundwater_depth_m", -1)
    fields = {"catalog.public_drain": {"value": "none"}, "catalog.groundwater_depth_m": {"value": 2.5},
              "catalog.soakaway_house_gap_m": {"value": None}}
    assert frozen_choice({"fields": fields}) == {**CHOICE, "storm": 1, "public_drain": "none", "groundwater_depth_m": 2.5}
    assert frozen_choice(None) == {**CHOICE, "storm": 1}


@pytest.mark.parametrize("size", [A3, landscape(A3)])
@pytest.mark.parametrize("choice", [{}, SOIL], ids=["public", "pits"])
@pytest.mark.parametrize("hand", ["drawn", "mirrored"])
def test_the_sheets_and_the_book_list_every_part(hand, choice, size):
    (rows, house, _, model, *_), works = _works(hand, **choice)
    walls = [{"floor_id": "F1", "start_x_m": w["start_m"][0], "start_y_m": w["start_m"][1],
              "end_x_m": w["end_m"][0], "end_y_m": w["end_m"][1]} for w in house["walls"]]
    source = SimpleNamespace(project_name="Test", project_code="T-1", spec_json={"architecture_geometry": {
        "floors": [{"id": "F1", "floor_number": 1, "level_z_m": 0.5}], "walls": walls,
        "ancillary_geometry": {"site_boundary_vertices": rows}}})
    generator, header, buffer = PipeLayoutGenerator(), {"audit_tag": "audit"}, io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    draw_site_parts_sheet(generator, c, *size, source, works, model.segments, header, True, sheet_number=4)
    c.showPage()
    draw_site_works_sheet(generator, c, *size, source, works, header, True, sheet_number=5)
    c.showPage()
    draw_site_system_views(generator, c, *size, source, works, model.segments, header, True, sheet_number=6)
    c.showPage()
    draw_site_profiles(generator, c, *size, source, works, header, True, sheet_number=7)
    c.save()
    with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        page, plan, views, profile = (" ".join(sheet.get_text().split()) for sheet in pdf)
    parts = works["parts"]
    assert not any("…" in text for text in (page, plan, views, profile))
    for row in (*parts["cleanouts"], *parts["flexible_joints"]):
        assert row["id"] in page
    for row in parts["traps"]:
        assert row["tag"] in page
    for key in ("SW-05", "SV-01", "BP-01", "BP-02", "VT-01", "V-05", "CV-02"):
        assert key in page, key
    pits = [n["id"] for n in works["nodes"] if n["kind"] == "soakaway_pit"]
    assert bool(pits) is bool(choice) and all(key in page and key in plan and key in profile for key in pits)
    assert all(p["id"] in plan for p in works["pipes"])
    assert all(views.count(n["id"]) == 2 for n in works["nodes"] if n["kind"] != "cleanout")
    assert "SV-01" in profile and "BP-02" in profile
    book = openpyxl.Workbook()
    site_works_sheet(book, works)
    site_parts_book(book, works)
    listed = {row[0] for row in book["อุปกรณ์ท่อนอกบ้าน"].values}
    assert listed >= {row["id"] for row in (*parts["cleanouts"], *parts["flexible_joints"])} | {
        row["tag"] for row in parts["traps"]}
    outside = {row[0]: row for row in book["ระบบนอกบ้านรอตรวจ"].values}
    assert outside["SV-01"][1] == "ท่ออากาศ" and outside["SW-05"][6] == _pipe(works, "SW-05")["length_m"]


PITS = {"RAIN-PIT-A": (-0.4, 5.5), "RAIN-PIT-B": (-0.4, 0.5), "RAIN-PIT-C": (1.0, -0.6), "RAIN-PIT-D": (8.2, 5.0)}


def _storm_works(hand, flows=None, pits=PITS, **choice):
    """The test house with rain pits on the ground. The flows are test inputs."""
    source, _ = _works(hand)
    rows, house, panel, model, sanitary, electrical = source
    house = deepcopy(house)
    house["roof_details"] = [
        {"id": f"R1:{key}", "source_id": key, "kind": "rain_pit", "direction_xy": [1.0, 0.0], "width_m": 0.3,
         "origin_m": [(8 - x if hand == "mirrored" else x) - 0.15, y + 0.15, 0.0],
         "profile_sz_m": [[0, -0.5], [0.3, -0.5], [0.3, -0.1], [0, -0.1]]} for key, (x, y) in pits.items()]
    source = rows, house, panel, model, sanitary, electrical
    flows = {key: 50.0 for key in pits} if flows is None else flows
    return source, design_site_works(*source, {**CHOICE, "storm": 1, **choice}, flows)


@pytest.fixture(scope="module", params=["drawn", "mirrored"])
def rained(request):
    source, works = _storm_works(request.param)
    assert not works["storm"].get("missing"), works["storm"]
    return source, works


def _storm(works, key="pipes"):
    return [row for row in works[key] if row["system"] == "storm"]


def test_every_rain_pit_falls_to_an_open_end_at_the_frontage(rained):
    _, works = rained
    nodes = {n["id"]: n for n in _storm(works, "nodes")}
    pipes = {p["from"]: p for p in _storm(works)}
    assert len(pipes) == len(_storm(works))  # One way out of each pit and chamber
    assert {n["pit_id"] for n in nodes.values() if n["kind"] == "rain_inlet"} == PITS.keys()
    ends = set()
    for key, node in nodes.items():
        if node["kind"] == "storm_outfall":
            continue
        seen = set()
        while key in pipes:
            assert key not in seen
            seen.add(key)
            pipe = pipes[key]
            (x0, y0, z0), (x1, y1, z1) = pipe["points"][0], pipe["points"][-1]
            assert z0 - z1 == pytest.approx(math.dist((x0, y0), (x1, y1)) / 100, abs=0.002)
            assert z0 <= nodes[key]["level_m"] + 0.002 and z1 >= nodes[pipe["to"]]["level_m"] - 0.002
            key = pipe["to"]
        assert nodes[key]["kind"] == "storm_outfall"
        ends.add(key)
    assert ends == {row["outfall"] for row in works["storm"]["lines"]} and len(ends) == 2
    for key in ends:
        assert nodes[key]["y_m"] == pytest.approx(-4.0) and nodes[key]["basis"] == "undecided"
    assert works["storm"]["receiver"] == "UNDECIDED"
    assert sum(row["flow_lpm"] for row in works["storm"]["lines"]) == 200


def test_rain_never_joins_the_drains_and_passes_below_the_water(rained):
    _, works = rained
    system = {n["id"]: n["system"] for n in works["nodes"]}
    assert all(system[p[end]] == "storm" for p in _storm(works) for end in ("from", "to"))
    assert not any(system[p[end]] == "storm" for p in works["pipes"] if p["system"] != "storm" for end in ("from", "to"))
    water = [p for p in works["pipes"] if p["system"] == "supply"]
    for rain in _storm(works):
        for x, y, z in _samples(rain["points"]):
            for pipe in water:
                for px, py, pz in _samples(pipe["points"]):
                    if pz < 0 and math.dist((x, y), (px, py)) < 0.25:
                        assert pz - z >= 0.29, (rain["id"], pipe["id"])


def test_the_issued_pipes_stay_when_rain_is_added(rained):
    source, works = rained
    before = design_site_works(*source, CHOICE)
    assert "storm" not in before and not _storm(before)
    for key in ("nodes", "pipes"):
        assert [row for row in works[key] if row["system"] != "storm"] == before[key]
    dry = design_site_works(*_works()[0], {**CHOICE, "storm": 1}, {})
    assert "storm" not in dry and not _storm(dry)


@pytest.mark.parametrize(("flows", "word"), [
    pytest.param({}, "ไม่มีอัตราน้ำฝน", id="no-flow"),
    pytest.param({key: 200.0 for key in PITS}, "เกินท่อ", id="too-much"),
])
def test_missing_or_excess_rain_states_the_reason(flows, word):
    _, works = _storm_works("drawn", flows)
    assert works["status"] == "DRAFTED" and not _storm(works) and not _storm(works, "nodes")
    assert word in works["storm"]["missing"] and not has_storm_sheet(works)
    assert any(word in line for line in storm_lines(works))


def test_the_rain_pipe_capacity_follows_manning():
    # Full bore, n = 0.011 or the value of the roof draft: V = R^(2/3) S^(1/2) / n
    from app.services.calculators.roof_draft_design import BASIS

    radius = 0.1 / 4
    flow = math.pi * 0.05**2 * radius ** (2 / 3) * 0.01**0.5 / BASIS["pvc_manning_n"] * 60_000
    assert capacity_lpm() == pytest.approx(flow, abs=0.1)


@pytest.mark.parametrize("size", [pytest.param(landscape(A3), id="landscape"), pytest.param(A3, id="portrait")])
def test_the_rain_sheet_lists_every_level_and_the_water_sheet_stays_clear(rained, size):
    (rows, house, _, model, *_), works = rained
    walls = [{"floor_id": "F1", "start_x_m": w["start_m"][0], "start_y_m": w["start_m"][1],
              "end_x_m": w["end_m"][0], "end_y_m": w["end_m"][1]} for w in house["walls"]]
    source = SimpleNamespace(project_name="Test", project_code="T-1", spec_json={"architecture_geometry": {
        "floors": [{"id": "F1", "floor_number": 1, "level_z_m": 0.5}], "walls": walls,
        "ancillary_geometry": {"site_boundary_vertices": rows}}})
    generator, header, buffer = PipeLayoutGenerator(), {"audit_tag": "audit"}, io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    draw_storm_sheet(generator, c, *size, source, works, header, True, sheet_number=4)
    c.showPage()
    draw_site_works_sheet(generator, c, *size, source, works, header, True, sheet_number=5)
    c.showPage()
    draw_site_system_views(generator, c, *size, source, works, model.segments, header, True, sheet_number=6)
    c.save()
    with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        rain, water, views = (" ".join(sheet.get_text().split()) for sheet in pdf)
    assert "…" not in rain and "น้ำฝน" in views
    for node in _storm(works, "nodes"):
        assert rain.count(node["id"]) >= 2 and f"{node['level_m']:+.3f}" in rain and node["id"] not in water
    for pipe in _storm(works):
        assert pipe["id"] in rain and f"{pipe['length_m']:.3f}" in rain and pipe["id"] not in water
    book = openpyxl.Workbook()
    site_works_sheet(book, works)
    listed = {row[0]: row for row in book["ระบบนอกบ้านรอตรวจ"].values}
    for pipe in _storm(works):
        assert listed[pipe["id"]][1] == "น้ำฝน" and listed[pipe["id"]][6] == pipe["length_m"]
    assert PRICE_NOTE in {row[0] for row in book["ระบบนอกบ้านรอตรวจ"].values}


def _priced_scope(works):
    register = {"model_hash": "m", "site_works": {**works, "model_hash": "m"}}
    spec = {"unbilled_price_reference": unbilled_price_snapshot(3),
            "architecture_geometry": {"floors": [], "walls": [], "openings": [], "ancillary_geometry": {"roof_planes": [
                {"properties": {"drainage_hydraulics": {"conveyance": {"receiver_points": [{"id": k} for k in PITS]}}}}]}}}
    data = SimpleNamespace(spec_json=spec, calc_results={"sanitary": {"route_measurements": register}},
                           boq_items=[], dxf_composition=None)
    return data, {row["ref"]: row for row in unbilled_work(data)}


def test_the_price_list_measures_each_rain_pipe_and_chamber_once(rained):
    _, works = rained
    data, scope = _priced_scope(works)
    pipes, chambers = _storm(works), [n for n in works["nodes"] if n["kind"] == "storm_chamber"]
    row = scope["unbilled.site_storm"]
    assert row["source_ids"] == sorted(p["id"] for p in pipes)
    assert row["quantity"] == pytest.approx(sum(p["length_m"] for p in pipes), abs=0.001)
    drains = scope["unbilled.site_drain"]["source_ids"]
    assert drains and not set(drains) & set(row["source_ids"])
    # The roof counts the inlets, and each one is an inlet of the drawn lines.
    inlets = {n["pit_id"] for n in works["nodes"] if n["kind"] == "rain_inlet"}
    assert set(scope["unbilled.rain_inlet"]["source_ids"]) == inlets and scope["unbilled.rain_inlet"]["quantity"] == len(inlets)
    row = scope["unbilled.site_storm_chamber"]
    assert row["source_ids"] == sorted(n["id"] for n in chambers) and row["quantity"] == len(chambers)
    side = data.spec_json["unbilled_price_reference"]["rates"]["unbilled.site_storm_chamber"]["side_m"]
    assert chambers and {n["side_m"] for n in chambers} == {side}
    assert row["status"] == "UNPRICED"  # The budget puts the comparable rate on it.
    other = deepcopy(works)
    next(n for n in other["nodes"] if n["kind"] == "storm_chamber")["side_m"] = 0.6
    changed = _priced_scope(other)[1]["unbilled.site_storm_chamber"]
    assert changed["status"] != row["status"] or changed["reason"] != row["reason"]
