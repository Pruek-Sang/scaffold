"""Line list of the house pipes, checked on the designed pipes of the four V1 houses."""
import io
import math
from copy import deepcopy
from itertools import pairwise
from uuid import UUID

import fitz
import openpyxl
import pytest
from reportlab.lib.pagesizes import A3
from reportlab.pdfgen import canvas

from app.services.calculators.pipe_accessories import takeoff
from app.services.generators import mep_dxf_mapper
from app.services.generators.base import DXFCompositionInput
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.pipe_line_sheet import (
    SHEETS,
    draw_line_list,
    line_book_sheets,
    line_register,
    part_totals,
    route_marks,
    valve_rows,
)
from tests.unit.test_sanitary_wall_layout import HOUSES
from tests.unit.test_wet_room_sheet import _source

# Routes by floor and system in the frozen houses. A riser belongs to its lower floor.
LINES = {
    "hip": {(1, "waste"): 7, (1, "supply"): 6, (1, "vent"): 7, (2, "waste"): 8, (2, "supply"): 7, (2, "vent"): 10},
    "muji": {(1, "waste"): 10, (1, "supply"): 8, (1, "vent"): 10},
}
WORKS = {
    "valves": ["V-01 หลังมิเตอร์", "V-02 เข้าถังน้ำพร้อมลูกลอย", "V-03 ออกถังน้ำ", "V-04 และเช็ควาล์ว CV-01 หลังปั๊ม"],
    "pipes": [
        {"id": "SW-01", "from": "CW-01", "to": "WM-01", "diameter_mm": 25, "points": [[0, 0, -.6], [0, 1, -.6]]},
        {"id": "SW-02", "from": "WM-01", "to": "WT-01", "diameter_mm": 25, "points": [[0, 1, -.6], [0, 5, .15]]},
        {"id": "SW-03", "from": "WT-01", "to": "PU-01", "diameter_mm": 32, "points": [[0, 6, .15], [0, 7, .15]]},
        {"id": "SW-04", "from": "PU-01", "to": "IN-01", "diameter_mm": 32, "points": [[0, 7, .5], [0, 7, 2.2]]},
    ],
}


def _register(model):
    axes = [{"id": s.segment_id, "material": s.material, "dn_mm": s.diameter_mm,
             "points": [[*p, z] for p, z in zip(s.points, s.elevations_m, strict=True)]} for s in model.segments]
    rows = [{
        "segment_id": s.segment_id, "system": s.system_class, "material": s.material, "diameter_mm": s.diameter_mm,
        "floor": s.floor_number, "from_floor": s.start_floor_number, "to_floor": s.end_floor_number, "slope": s.slope_label,
        "length_basis": "source_xyz_centerline", "missing_z": 0,
        "length_m": round(sum(math.dist(a, b) for a, b in pairwise(axis["points"])), 3),
    } for s, axis in zip(model.segments, axes, strict=True)]
    return {"designed_terminal": True, "model_hash": "m", "rows": rows, "accessories": takeoff(axes, 0.0)}


@pytest.mark.parametrize("house", HOUSES)
def test_every_pipe_and_part_is_listed_once(house, monkeypatch):
    _, model = _source(house, monkeypatch)
    register = _register(model)
    lines = line_register(register, model)
    group = {"soil": "waste", "drain": "waste"}
    found = {}
    for line in lines:
        key = line["floor"], group.get(line["system"], line["system"])
        found[key] = found.get(key, 0) + 1
    assert found == LINES[house.split("-")[0]]
    assert len({line["mark"] for line in lines}) == len(lines)
    assert [line["length_m"] for line in lines] == [row["length_m"] for row in register["rows"]]
    parts = register["accessories"]
    for field, ref in (("supports", "pipe_support"), ("fittings", "pipe_fitting")):
        assert sum(line[field] for line in lines) == sum(part["ref"] == ref for part in parts) > 0
    # Pieces of all floors add up to the house, and stay apart from the lengths.
    floors = sorted({line["floor"] for line in lines})
    assert sum(count for floor in floors for _, count, _ in part_totals(register, lines, floor)) == len(parts)
    assert sum(count for _, count, _ in part_totals(register, lines)) == len(parts)


def test_a_riser_keeps_its_two_storey_mark(monkeypatch):
    data, model = _source("hip-left", monkeypatch)
    marks = route_marks(model)
    assert {key: marks[key] for key in marks if "RISER" in key} == {
        "SOIL-RISER-F01-F02": "R01-02-DR-01", "SUPPLY-RISER-F01-F02": "R01-02-CW-01", "VENT-RISER-F01-F02": "R01-02-VT-01"}
    # P-201 and its schedule print the marks of PIPE-LAYOUT and BOQ-SAN.
    monkeypatch.setattr(mep_dxf_mapper, "build_sanitary_route_model", lambda _: model)
    data.house_ledger = {}
    data.dxf_composition = DXFCompositionInput(
        building_id=UUID(int=1), profile="test", floor_count=2, stair_shaft=None, riser_zones=[],
        source_status="user_provided")
    drawn = mep_dxf_mapper.synchronize_dxf_composition_with_mep(data).routes
    assert {route.source_route_id: route.source_ref["display_id"] for route in drawn} == marks


def test_older_or_changed_registers_are_not_listed(monkeypatch):
    _, model = _source("muji-left", monkeypatch)
    register = _register(model)
    for change in ({"designed_terminal": None}, {"rows": []}):
        assert line_register({**register, **change}, model) == []
    flat = deepcopy(register)
    flat["rows"][3]["length_basis"] = "plan_projection_only"
    assert line_register(flat, model) == []
    with pytest.raises(ValueError, match="different routes"):
        line_register({**register, "rows": register["rows"][1:]}, model)
    # A Run without the parts register shows a gap, not a zero.
    bare = {key: value for key, value in register.items() if key != "accessories"}
    assert {(line["supports"], line["fittings"]) for line in line_register(bare, model)} == {(None, None)}


def test_valves_take_size_place_and_direction_from_their_pipe():
    rows = {row["mark"]: row for row in valve_rows(WORKS)}
    assert {mark: (row["pipe"], row["dn_mm"], row["flow"], row["xyz_m"]) for mark, row in rows.items()} == {
        "V-01": ("SW-02", 25, "WM-01 ไป WT-01", (0, 1, -.6)), "V-02": ("SW-02", 25, "WM-01 ไป WT-01", (0, 5, .15)),
        "V-03": ("SW-03", 32, "WT-01 ไป PU-01", (0, 6, .15)), "V-04": ("SW-04", 32, "PU-01 ไป IN-01", (0, 7, .5)),
        "CV-01": ("SW-04", 32, "PU-01 ไป IN-01", (0, 7, .5))}
    assert {mark for mark, row in rows.items() if row["price"] == "ยังไม่มีราคา"} == {"V-01", "V-04", "CV-01"}
    # The price note follows the budget of the Run, one valve at a time.
    priced = {row["mark"]: row["price"] for row in valve_rows(
        WORKS, {"items": [{"ref": "site_valve.V-04", "total_price_thb": 1007.5}]})}
    assert priced == {**{mark: row["price"] for mark, row in rows.items()}, "V-04": "ราคาอ้างอิง 1,007.50 บาท"}
    assert valve_rows(None) == [] == valve_rows({"pipes": []})
    with pytest.raises(ValueError, match="not in the valve table"):
        valve_rows({**WORKS, "valves": [*WORKS["valves"], "V-05"]})


@pytest.mark.parametrize("house", HOUSES)
def test_the_same_marks_are_on_the_plan_in_the_table_and_in_the_book(house, monkeypatch):
    source, model = _source(house, monkeypatch)
    register = _register(model)
    lines, valves = line_register(register, model), valve_rows(WORKS)
    for floor in sorted({line["floor"] for line in lines}):
        for view in SHEETS:
            buffer = io.BytesIO()
            c = canvas.Canvas(buffer, pagesize=A3)
            scale = draw_line_list(PipeLayoutGenerator(), c, source, model, register, lines, floor, view,
                                   valves if "supply" in view[1] else [], {"audit_tag": "audit"}, True, sheet_number=3)
            c.save()
            assert scale <= 50
            here = [line for line in lines if line["floor"] == floor and line["system"] in view[1]]
            with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
                page, = pdf
                words = page.get_text("words")
                text = " ".join(page.get_text().split())
                for line in here:
                    assert sum(word[4] == line["mark"] for word in words) == 2, line["mark"]
                    assert f"{line['dn_mm']} {line['length_m']:.3f} {line['z_start_m']:.3f} {line['z_end_m']:.3f}" in text
                assert f"รวม {len(here)} แนว {math.fsum(line['length_m'] for line in here):.3f}" in text
                assert f"SCALE 1:{scale}" in text and "PIPE LINE LIST" in text
                assert all(page.rect.contains(fitz.Rect(word[:4])) for word in words)
                # The printed marks of the plan never cover each other.
                marks = {line["mark"] for line in lines}
                boxes = [fitz.Rect(word[:4]) for word in words if word[4] in marks]
                assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    book = openpyxl.Workbook()
    line_book_sheets(book, register, lines, valves)
    rows = [row for row in book["รหัสแนวท่อ"].iter_rows(min_row=5, values_only=True) if type(row[0]) is int]
    assert [(row[1], row[2], row[7]) for row in rows] == [(li["mark"], li["segment_id"], li["length_m"]) for li in lines]
    total, = [row for row in book["รหัสแนวท่อ"].values if row[0] == "รวม"]
    assert total[7] == pytest.approx(sum(row["length_m"] for row in register["rows"]))
    assert total[12] + total[13] == len(register["accessories"])
    detail = list(book["จุดอุปกรณ์ท่อ"].iter_rows(min_row=4, values_only=True))
    assert [row[8] for row in detail] == [part["id"] for part in register["accessories"]]
    assert {row[0] for row in detail} <= {line["mark"] for line in lines}


def test_p02_distinguishes_soil_from_the_part_under_the_drive_and_keeps_missing_dimensions_unknown():
    from app.services.pipe_coordination import leg_levels, pipe_profile, pipe_rows

    site = {"ground_level_mm": 0, "drives": [{"x_mm": [1000, 3000], "y_mm": [0, 4000], "rise_mm": 200}]}
    p = pipe_profile("PVC", 100, {"wall_mm": 5.2, "dn_mm": 100, "material": "PVC 8.5"})
    row = leg_levels((0., 2., -.288), (4., 2., -.328), p, 0., site)
    assert row["slope"] == pytest.approx(1.)
    assert row["soil"] == pytest.approx(.231)
    assert row["cover"] == pytest.approx(.341)
    assert row["under"] == pytest.approx((-.345, -.385))
    assert row["invert"] == pytest.approx((-.3398, -.3798))
    assert leg_levels((0., 5., -.288), (4., 5., -.328), p, 0., site)["cover"] is None
    assert leg_levels((0., 5., 0.), (0., 5., -1.), p, 0., site)["slope"] is None
    assert pipe_profile("PVC", 50, {})["od"] == 60
    assert pipe_profile("PVC", 100, {"wall_mm": 60})["wall"] is None
    assert pipe_profile("PVC", 100, {"dn_mm": 50, "wall_mm": 2})["wall"] is None
    assert pipe_profile("PVC", 100, {"material": "PPR", "wall_mm": 2})["wall"] is None
    assert pipe_profile(None, 25, {})["od"] is None
    assert pipe_profile("PVC", 25, {"wall_mm": 2.})["od"] is None
    assert pipe_profile("PVC", 25, {"wall_mm": 2.})["wall"] is None
    site["drives"][0]["y_mm"] = [0, 0]
    assert leg_levels((0., 0., -.1), (2., 0., -.2), p, 0., site)["cover"] is None

    # Zero soil/drive cover is preserved as 0.0 and warned (never a silent pass).
    flat = {"ground_level_mm": 0, "drives": [{"x_mm": [1000, 3000], "y_mm": [0, 4000], "rise_mm": 0}]}
    zero = leg_levels((0., 2., -.057), (4., 2., -.057), p, 0., flat)
    assert zero["soil"] == 0. and zero["cover"] == 0.
    assert leg_levels((0., 2., .043), (4., 2., .043), p, .1,
                      {"ground_level_mm": 100, "drives": flat["drives"]})["soil"] == 0.
    reg = {"site_works": {"assumptions": {"ground_datum_m": 0.}}}
    drain_zero = {"id": "SD-01", "mark": "SD-01", "site": True, "system": "drain", "material": "PVC",
                  "diameter_mm": 100, "slope": "1:100", "points": [(1., 2., -.057), (3., 2., -.077)]}
    zrow, = pipe_rows([drain_zero], {}, reg, flat)
    assert zrow["soil"] == 0. and zrow["cover"] == 0. and "ไม่มีดินคลุม" in zrow["note"]

    # Incoming SW-01/SW-02 buried legs stay distinct from SW-02 riser/tank stub and exposed SW-03/SW-04.
    site_pipes = [
        {"id": "SW-01", "mark": "SW-01", "site": True, "system": "supply", "from": "CW-01", "to": "WM-01",
         "material": None, "diameter_mm": 25, "points": [(0., 0., -.35), (0., .5, -.35)]},
        {"id": "SW-02", "mark": "SW-02", "site": True, "system": "supply", "from": "WM-01", "to": "WT-01",
         "material": None, "diameter_mm": 25,
         "points": [(0., .5, -.35), (2., .5, -.35), (2., .5, 1.45), (2.2, .5, 1.45)]},
        {"id": "SW-03", "mark": "SW-03", "site": True, "system": "supply", "from": "WT-01", "to": "PU-01",
         "material": "PPR", "diameter_mm": 32, "points": [(2., 2., .15), (3., 2., .15)]},
        {"id": "SW-04", "mark": "SW-04", "site": True, "system": "supply", "from": "PU-01", "to": "IN-01",
         "material": "PPR", "diameter_mm": 32, "points": [(3., 2., .5), (3., 2., 2.4), (3., 4., 2.4)]},
    ]
    by_leg = {(r["id"], r["leg"]): r for r in pipe_rows(site_pipes, {}, reg, flat)}
    assert by_leg["SW-01", 1]["od"] is None and by_leg["SW-01", 1]["soil"] is None
    assert by_leg["SW-01", 1]["road"] == "แกนนอก X3 · รอ OD ตรวจขอบ"
    assert "หลังท่อสูงกว่าผิวร่าง" not in by_leg["SW-01", 1]["note"]
    assert by_leg["SW-02", 1]["road"] == "ตัดทางรถ · รอแบบป้องกัน · รอ OD"
    assert by_leg["SW-02", 1]["cover"] is None and "หลังท่อสูงกว่าผิวร่าง" not in by_leg["SW-02", 1]["note"]
    assert by_leg["SW-02", 2]["slope"] is None and by_leg["SW-02", 2]["road"] == "–"
    assert by_leg["SW-02", 3]["road"] == "–" and by_leg["SW-02", 3]["soil"] is None
    assert "หลังท่อสูงกว่าผิวร่าง" not in by_leg["SW-02", 3]["note"]
    for key in (("SW-03", 1), ("SW-04", 1), ("SW-04", 2)):
        assert by_leg[key]["road"] == "–" and by_leg[key]["soil"] is None
        assert "หลังท่อสูงกว่าผิวร่าง" not in by_leg[key]["note"]

    # Centerline at grade and surface crossing warn even with unknown OD, without marking exposed SW-03 buried.
    edge_pipes = [
        {**site_pipes[0], "points": [(0., 2., 0.), (4., 2., 0.)]},
        {**site_pipes[1], "points": [(0., 1., -.6), (0., 5., .15)]},
        {**site_pipes[2], "points": [(2., 2., 0.), (3., 2., 0.)]},
    ]
    edge = {r["id"]: r for r in pipe_rows(edge_pipes, {}, reg, flat)}
    for key in ("SW-01", "SW-02"):
        assert edge[key]["od"] is None and edge[key]["soil"] is None and edge[key]["cover"] is None
        assert "หลังท่อสูงกว่าผิวร่าง" in edge[key]["note"]
    assert edge["SW-03"]["road"] == "–" and "หลังท่อสูงกว่าผิวร่าง" not in edge["SW-03"]["note"]

    # Missing or inconsistent grade never passes silently and never trusts a mismatched X3 cover.
    missing = {(r["id"], r["leg"]): r for r in pipe_rows([drain_zero, *site_pipes], {}, {}, flat)}
    for key in (("SD-01", 1), ("SW-01", 1), ("SW-02", 1)):
        assert missing[key]["soil"] is None and missing[key]["cover"] is None
        assert "รอระดับดินร่าง" in missing[key]["road"] and "รอระดับดินร่าง" in missing[key]["note"]
    for key in (("SW-02", 2), ("SW-02", 3), ("SW-03", 1), ("SW-04", 1), ("SW-04", 2)):
        assert missing[key]["road"] == "–" and "รอระดับดินร่าง" not in missing[key]["note"]
    deep_drain = {**drain_zero, "points": [(0., 2., -.35), (4., 2., -.39)]}
    mismatch, = pipe_rows([deep_drain], {}, reg, {"ground_level_mm": 200, "drives": flat["drives"]})
    assert mismatch["soil"] == pytest.approx(.293) and mismatch["cover"] is None
    assert "ตรวจระดับดินต่างจาก X3" in mismatch["road"] and "ตรวจระดับดินต่างจาก X3" in mismatch["note"]
    no_x3_grade, = pipe_rows([deep_drain], {}, reg, {"ground_level_mm": None, "drives": flat["drives"]})
    assert no_x3_grade["cover"] is None and "รอขอบเขตและระดับทางรถ" in no_x3_grade["note"]


def test_s09_respects_slab_voids_distinguishes_er1_and_never_authorizes_holes():
    from app.services.electrical_route_review import METHOD
    from app.services.pipe_coordination import opening_rows

    geometry = {"floors": [{"floor_number": 2, "id": "F2", "level_z_m": 3.2, "slab_thickness_m": .2}],
                "walls": []}
    electrical = {"circuits": [{"circuit_id": "C-01", "conduit_size_mm": 20, "branch_route": {
        "method": METHOD, "riser": {"from_z": 27000, "to_z": 60000}, "panel": [10000, 20000, 14000], "segments": []}}]}
    scene = {"slabs": [{"id": "SL2", "exterior_m": [(0, 0), (5, 0), (5, 5), (0, 5)],
                        "holes_m": [[(2, 2), (3, 2), (3, 3), (2, 3)]], "z_top_m": 3.2, "thickness_m": .2}]}
    pipes = [{"id": mark, "mark": mark, "points": [(x, 2.5, 2.), (x, 2.5, 3.1), (x, 2.5, 4.)],
              "site": False, "diameter_mm": 100, "material": "PVC"} for x, mark in [(1., "P1"), (2.5, "P2")]]
    spec = {"architecture_geometry": geometry}
    slot, er = opening_rows(pipes, spec, electrical, scene, [])
    assert slot["mark"] == "P1" and slot["od"] == 114
    assert er["mark"] == "ER-1" and er["xyz"] == pytest.approx((1., 2., 3.1))
    assert er["od"] is None and "C-01" in er["detail"]
    spec["professional_inputs"] = {"records": [{"code": "S09", "target": {"mark": slot["code"]},
                                               "values": {"opening_mm": {"value": 110}, "x_m": {"value": 2.}}}]}
    updated, er = opening_rows(pipes, spec, electrical, scene, [])
    assert updated["gap"] == -2 and "XYZ" in updated["note"] and "ขนาดไม่พอ" in updated["note"]
    assert all("ห้ามเจาะ" in r["note"] for r in [slot, updated, er])
    spec["professional_inputs"]["records"][0]["values"]["opening_mm"]["value"] = 0
    assert opening_rows(pipes, spec, electrical, scene, [])[0]["gap"] == -57
    # Radius 57 mm. The elbow is 50 mm above and 50 mm outside the slab.
    # Its first leg clears the rim, but the following leg passes through it.
    corner = {**pipes[0], "points": [(-1., 1., 3.25), (-.05, 1., 3.25), (.5, 1., 3.05)]}
    assert opening_rows([corner], spec, {}, scene, [])[0]["mark"] == "P1"


@pytest.mark.parametrize("house", HOUSES)
def test_p02_s09_append_unpriced_sheets_without_changing_a_house(house, monkeypatch):
    from app.services.calculators.pipe_dimensions import PROFILE
    from app.services.generators import pipe_coordination_sheet as review
    from tests.unit.test_sanitary_wall_layout import DATA

    source, model = _source(house, monkeypatch)
    register = _register(model)
    axes = {s.segment_id: [(*xy, z) for xy, z in zip(s.points, s.elevations_m, strict=True)] for s in model.segments}
    original = deepcopy((register, axes))
    book = openpyxl.Workbook()
    book.active["A1"] = 123
    review.coordination_sheets(book, source, register, model, axes, [])
    assert len(book.worksheets) == 1
    source.spec_json["pipe_dimension_profile"] = PROFILE
    monkeypatch.setattr(review, "compile_plan_scene", lambda _: DATA[house]["scene"])
    review.coordination_sheets(book, source, register, model, axes, [])
    assert original == (register, axes)
    assert len(book.worksheets) == 8 and book.active["A1"].value == 123
    design = list(book["P02 คำนวณ"].iter_rows(min_row=4, values_only=True))
    assert design and all(row[3] == "PVC 8.5" and row[17] == "PRELIMINARY_CALCULATED" for row in design)
    assert {row[0] for row in design} <= {row[0] for row in book["P02 ระดับท่อ"].iter_rows(min_row=4, values_only=True)}
    for name in ("S09 ออกแบบพื้น", "S09 ปลอกผนัง"):
        assert all("ห้ามเจาะ" in row[-1] for row in book[name].iter_rows(min_row=4, values_only=True))
    assert book["P02 เทียบขนาด"].max_row > 3
    assert book["P02 ระดับท่อ"].max_row - 3 == sum(len(points) - 1 for points in axes.values())
    assert all(row[5].value > 0 for row in book["P02 ระดับท่อ"].iter_rows(min_row=4))
    assert all("ห้ามเจาะ" in row[-1].value for row in book["S09 จุดตรวจช่อง"].iter_rows(min_row=4))


def test_p02_class_follows_the_wheel_and_the_depth_of_the_pipe():
    from app.services.calculators.pipe_design import choose_class, drain_flow, relief_slab, ring_check

    # 1.3 x 13.35 / (0.114 + 1.15 x 0.231)^2 = 120.4 kPa. 2 x 2750 / 3 x (5.2 / 108.8)^3 = 0.200 MPa.
    shallow = ring_check(114, 5.2, .231, True)
    assert shallow["live_kpa"] == pytest.approx(120.4, abs=.05)
    assert shallow["deflection_percent"] == pytest.approx(100 * .1 * (1.5 * .004158 + .1204) / (.2002 + .0854), abs=.02)
    assert not shallow["passed"] and not shallow["deep_enough"]  # 4.4 % passes, but the wheel is too close.
    assert choose_class(100, pressure=False, cover=.231, wheel=True)["slab"]
    walked = choose_class(100, pressure=False, cover=.231, wheel=False)
    assert walked["class"] == "8.5" and not walked["slab"] and walked["check"]["live_kpa"] == 5
    deep = choose_class(100, pressure=False, cover=.35, wheel=True)
    assert deep["class"] == "8.5" and deep["check"]["passed"] and not deep["checks"]["5"]["passed"]
    assert choose_class(25, pressure=True, cover=.333, wheel=True)["class"] == "13.5"
    assert choose_class(32, pressure=True, cover=1., wheel=False) is None
    # R = 25.9 mm and 1:100 give 0.796 m/s and 3.35 l/s in the lower half of the bore.
    flow = drain_flow(103.6, 1., 14., 2.)
    assert flow["velocity_m_s"] == .8
    assert flow["capacity_l_s"] == pytest.approx(3.35, abs=.02) and flow["flow_l_s"] == 2. and flow["passed"]
    assert not drain_flow(103.6, 0., 14., 2.)["passed"]
    slab = relief_slab(3., 114)
    assert slab["passed"] and slab["concrete_m3"] == pytest.approx(slab["width_m"] * .15 * 3.6, abs=.001)


def test_s09_replaces_cut_bars_groups_near_holes_and_moves_the_slot_off_a_beam():
    from shapely.geometry import box

    from app.services.calculators.civil_v2.rc_detailing import tension_development_mm
    from app.services.calculators.slab_openings import conduit_slot, design_slab_openings, place_slot, sleeve

    material = {"fc_mpa": 23.5, "fy_main_mpa": 390.}
    slab = {"code": "S", "floor": 2, "polygon": box(0, 0, 4, 3), "bar_mm": 12, "pitch_mm": 200, "effective_mm": 119,
            "thickness_mm": 150, "qu_kpa": 10., "short_m": 3.}
    beam = {"code": "B1", "floor": 2, "polygon": box(-.1, 0, .1, 3)}

    def design(*holes):
        return design_slab_openings([{"code": str(i), "floor": 2, "x_m": x, "y_m": y, "od_mm": od}
                                     for i, (x, y, od) in enumerate(holes)], [slab], [beam], [], material)

    assert [sleeve(od)["dn"] for od in (60, 114)] == [80, 125] and sleeve(200) is None
    small, = design((2., 1.5, 60.))
    assert small["cut"] == {"x": 0, "y": 0} and small["trim_kg"] == 0  # 89 + 50 mm fits between the bars.
    large, = design((2., 1.5, 114.))
    # 140 + 50 mm is wider than the 188 mm between two bars. One bar each way goes to both sides, top and bottom.
    length = 140 + 2 * tension_development_mm(12, material)
    assert large["cut"] == {"x": 1, "y": 1}
    assert large["trim_kg"] == pytest.approx(8 * length / 1000 * 144 * .006165, abs=.001)
    near, other = design((2., 1.5, 114.), (2.3, 1.5, 60.))
    assert near["group"] == other["group"] and near["group_mm"][0] == round(300 + 70 + 44.5)
    apart = design((1., 1.5, 60.), (3., 1.5, 60.))
    assert apart[0]["group"] != apart[1]["group"]
    hit, = design((.12, 1.5, 114.))
    assert hit["status"] == "FAILED" and "B1" in hit["note"]
    unknown, = design((2., 1.5, None))
    assert unknown["status"] == "NEEDS_DATA"

    slot = conduit_slot([(16., 9), (20., 3)])
    assert (slot["along_mm"], slot["across_mm"], slot["rows"], slot["count"]) == (340., 130., 2, 12)
    assert conduit_slot([(32., 1)]) is None
    place = place_slot(.14, 1.5, slot, [beam])
    assert place["x_m"] == pytest.approx(.1 + (65 + 25) / 1000) and place["size_mm"] == (130., 340.)
    assert place["moved_mm"] == 50 and place_slot(1., 1.5, slot, [beam])["moved_mm"] == 0


def test_buried_water_without_a_material_gets_a_marked_proposal_and_an_unknown_ground_waits():
    from app.services.pipe_engineering import pipe_design_rows

    leg = {"id": "SW-02", "mark": "SW-02", "leg": 1, "dn": 25, "system": "supply", "material": None, "slope": 0.,
           "start": (2., 0., -.35), "end": (2., 3., -.35), "road": "ตัดทางรถ · รอแบบป้องกัน · รอ OD", "cover": None,
           "soil": None, "ground": 0.}
    row, = pipe_design_rows([leg], [], {})
    assert row["proposed"] and row["class"] == "13.5" and row["wheel"] and row["cover_m"] == pytest.approx(.333)
    assert row["status"] == "PRELIMINARY_CALCULATED"
    held, = pipe_design_rows([{**leg, "ground": None}], [], {})
    assert held["status"] == "NEEDS_DATA" and held["cover_m"] is None
    drain = {**leg, "id": "SD-01", "system": "drain", "material": "PVC", "dn": 100, "start": (2., 0., -.288),
             "end": (2., 3., -.318), "slope": 1., "cover": .231, "soil": .231}
    crossed, = pipe_design_rows([drain], [{"id": "f", "type": "water_closet", "dn": 100}], {"SD-01": None})
    assert crossed["slab"] and "แผ่นพื้นคร่อมท่อ" in crossed["note"] and crossed["flow"]["passed"]
    raised, = pipe_design_rows([{**drain, "cover": None, "soil": -.01, "road": "นอกแนว X3"}],
                               [{"id": "f", "type": "water_closet", "dn": 100}], {})
    assert raised["status"] == "FAILED"
