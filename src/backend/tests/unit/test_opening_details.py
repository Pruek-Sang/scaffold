"""Numbers, hands, swing room and lintels of the openings on A-3, A-11 and A-24 (BIM124 B11A)."""
from __future__ import annotations

import io
import uuid
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.opening_detail import lintel_members, opening_details
from app.services.generators.standard_lintel_detail_generator import StandardLintelDetailGenerator
from app.services.generators.opening_detail_sheets import (
    bay_scale,
    draw_lintel_sheets,
    draw_opening_plans,
    lintel_text,
    plan_notes,
)
from app.services.opening_register import door_hand, opening_numbers

FACE = {"frame_face_mm": 50.0, "sash_face_mm": 30.0, "glazed": False}
SECTION = {"frame_depth_mm": 100.0, "sash_depth_mm": 60.0, "infill_depth_mm": 35.0, "center_offset_mm": 10.0}


def _wall(key: str, a: tuple[float, float], b: tuple[float, float]) -> dict[str, Any]:
    return {"id": key, "floor_id": "f1", "start_x_m": a[0], "start_y_m": a[1], "end_x_m": b[0], "end_y_m": b[1],
            "thickness_m": 0.15, "height_m": 3.05}


def _opening(key: str, wall: str, kind: str, at: float, width: float, height: float, sill: float = 0.0,
             **extra: Any) -> dict[str, Any]:
    return {"id": key, "floor_id": "f1", "wall_segment_id": wall, "opening_type": kind, "opening_subtype": "single_swing",
            "position_along_wall_m": at, "width_m": width, "height_m": height, "sill_height_m": sill, "room_id": "bed",
            "connects_to_room_id": None, "swing_side": None, "swing_direction": None,
            "properties": {"assembly_profile": FACE, "section_assembly_profile": SECTION}, **extra}


def _house(hall_depth: float = 1.2) -> dict[str, Any]:
    """A 4 x 3 m bedroom with a hall above it. Each room draws its own copy of the shared wall."""
    top = 3 + hall_depth
    rings = {"bed": [(0, 0), (4, 0), (4, 3), (0, 3)], "hall": [(0, 3), (4, 3), (4, top), (0, top)]}
    walls = [_wall(f"{room}-{i}", ring[i], ring[(i + 1) % 4]) for room, ring in rings.items() for i in range(4)]
    return {
        "floors": [{"id": "f1", "floor_number": 1, "level_z_m": 0.0}, {"id": "f2", "floor_number": 2, "level_z_m": 3.2}],
        "rooms": [{"id": "bed", "name": "Bedroom", "room_type": "bedroom"},
                  {"id": "hall", "name": "Hall", "room_type": "hallway"}],
        "boundaries": [{"room_id": room, "vertex_order": i, "x_m": x, "y_m": y}
                       for room, ring in rings.items() for i, (x, y) in enumerate(ring)],
        "walls": walls,
        "openings": [
            _opening("door", "hall-0", "door", 1.0, 0.9, 2.0, room_id="hall", connects_to_room_id="bed", swing_side="left",
                     swing_direction="inward"),
            _opening("window", "bed-0", "window", 0.3, 1.2, 1.2, 0.9, opening_subtype="sliding"),
            _opening("low", "bed-0", "window", 1.7, 1.8, 2.0, 0.1, opening_subtype="sliding")],
        "ancillary_geometry": {
            "columns_v2": [{"id": "c", "floor_number": 1, "x_m": 0.0, "y_m": 0.0, "section_width_m": 0.2,
                            "section_depth_m": 0.2}],
            "beams_v2": [{"id": "b", "beam_code": "B2-01", "floor_number": 2, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 4.0,
                          "end_y_m": 0.0, "width_m": 0.2, "depth_m": 0.4, "top_z_m": 3.2}]}}


def _rows(geometry: dict[str, Any], **kwargs: Any) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in opening_details(geometry, **kwargs)}


def test_numbers_follow_the_plan_and_differ_from_type_marks() -> None:
    numbers = opening_numbers({
        "c": ("door", 1, 0.0, 0.0), "a": ("door", 1, 0.0, 900.0), "b": ("door", 1, 500.0, 900.0),
        "up": ("door", 2, 0.0, 0.0), "w": ("window", 1, 0.0, 0.0), "gap": ("opening", 1, 0.0, 0.0)})
    assert numbers == {"a": "D101", "b": "D102", "c": "D103", "up": "D201", "w": "W101", "gap": "O101"}


@pytest.mark.parametrize(("side", "direction", "hand"), [
    ("left", "inward", "right"), ("right", "inward", "left"), ("left", "outward", "left"), ("right", "outward", "right")])
def test_hand_is_read_from_the_side_the_leaf_opens_to(side: str, direction: str, hand: str) -> None:
    geometry = _house()
    geometry["openings"][0].update(swing_side=side, swing_direction=direction)
    swing = _rows(geometry)["door"]["swing"]
    assert swing["hand"] == door_hand(side, direction) == hand
    assert swing["into"] == ("Hall" if direction == "inward" else "Bedroom")
    # A viewer who faces the wall from the opening side has the hinge on that hand.
    (hx, hy), (nx, ny) = swing["hinge_mm"], swing["normal"]
    centre = (1450.0, 3000.0)
    right = (hx - centre[0]) * -ny + (hy - centre[1]) * nx
    assert (right > 0) == (hand == "right")


def test_an_open_leaf_that_fills_the_hall_is_reported() -> None:
    narrow, wide = _rows(_house())["door"], _rows(_house(hall_depth=2.0))["door"]
    assert narrow["swing"]["past_leaf_mm"] == 1200 - 75 - 900 and narrow["checks"] == ["leaf_in_way"]
    assert wide["swing"]["past_leaf_mm"] == 1025 and wide["checks"] == []
    assert narrow["swing"]["clear_mm"] == 900 - 2 * 50 - 35


def test_lintel_uses_the_wall_that_is_really_left() -> None:
    rows = _rows(_house())
    window, low = rows["window"], rows["low"]
    # The column takes 100 mm of the 300 mm beside the window and the next window starts 200 mm away.
    assert window["sides"] == [{"room_mm": 200, "to": "column"}, {"room_mm": 200, "to": "opening"}]
    assert window["over"] == {"beam": "B2-01", "clear_mm": 700}
    lintel = window["lintel"]
    assert lintel["bearing_mm"] == [200, 200] and lintel["length_mm"] == 1600 and lintel["wall_above_mm"] == 700
    assert lintel_text(window) == "หล่อรวมเสาเอ็น · เสียบ 2-DB10 ลึก 150"
    assert lintel["checks"] == ["tie_to_post", "tie_to_column"] and lintel["sill_beam"] and lintel["posts"] == 2
    (b, h), (post, wall) = lintel["design"]["section_mm"], lintel["post"]["section_mm"]
    assert (b, h, post, wall) == (150, 150, 150, 150) and lintel["post_height_mm"] == 2800
    assert lintel["concrete_m3"] == pytest.approx((1.6 * .15 * (.15 + .1) + 2 * .15 * .15 * 2.8), abs=1e-4)
    assert low["sides"] == [{"room_mm": 200, "to": "opening"}, {"room_mm": 500, "to": "wall_end"}]
    assert low["checks"] == ["low_glass"] and window["checks"] == [] and not low["lintel"]["sill_beam"]
    door = rows["door"]["lintel"]
    assert door["checks"] == [] and door["length_mm"] == 1500 and not door["sill_beam"]


@pytest.mark.asyncio
async def test_a24_first_sheet_sections_match_the_referenced_openings() -> None:
    geometry = _house()
    source = SimpleNamespace(spec_json={"architecture_geometry": geometry}, dxf_composition=object(),
                             design_run_id=uuid.UUID(int=1), export_id=uuid.UUID(int=2),
                             project_code="TEST-A24", project_name="Openings", spec_version=1)
    result = await StandardLintelDetailGenerator().generate(source)
    examples = result.metadata["section_examples"]
    assert set(examples) == {"post", "design"}
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        first = " ".join(pdf[0].get_text().split())
        assert "RB6@0.15" not in first and "2-RB9" in first
        for role, example in examples.items():
            sheet, = [s for s in result.metadata["opening_lintels"] if s["floor"] == example["floor"]]
            row, = [o for o in sheet["openings"] if o["id"] == example["opening_id"]]
            assert example["number"] == row["number"]
            part = row["lintel"][role]
            assert all(example[k] == part[k] for k in ("code", "section_mm", "bars", "links", "passed"))
            schedule = " ".join(pdf[sheet["page"] - 1].get_text().split())
            for value in (part["code"], part["bars"], part["links"], "×".join(map(str, part["section_mm"]))):
                assert value in first and value in schedule


def test_a24_floor_without_any_separate_lintel_keeps_its_schedule() -> None:
    row = _rows(_house())["window"]
    row.update(lintel=None, over={"beam": "B2-01", "clear_mm": 30})
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    sheets = draw_lintel_sheets(c, landscape(A3), "ref", [row], project_name="House", project_code="P-1", first_page=2)
    c.save()
    assert sheets[0]["openings"][0]["lintel"] is None and sheets[0]["totals"]["steel_kg"] == 0
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        page, = [p for p in pdf if "LINTELS BY OPENING" in p.get_text()]
        assert "B2-01" in page.get_text() and "2-RB9" not in page.get_text()


def test_a_lintel_is_sized_for_its_own_wall_and_span() -> None:
    from app.services.calculators.lintel_design import design_lintel, design_post

    bearing: dict[str, Any] = {"wall_mm": 150, "bearing_mm": [300, 300]}
    door = design_lintel(width_mm=900, height_mm=2000, above_mm=1200, exterior=False, **bearing)
    # By hand: 1050 mm span, 0.36 kN/m of concrete and 1.05 m of 150 mm wall at 18 kN/m3.
    load = 24 * .1 * .15 + 18 * .15 * 1.05
    assert door["section_mm"] == [100, 150] and door["bars"] == "2-DB10" and door["passed"]
    assert door["load_kn_m"] == pytest.approx(load, abs=1e-3)
    assert door["moment_kn_m"] == pytest.approx(1.4 * load * 1.05**2 / 8, abs=1e-3)
    # 157 mm2 at d 119 mm: a = 157.1 * 390 / (0.85 * 17.65 * 100) = 40.8 mm.
    assert door["moment_capacity_kn_m"] < 0.9 * 157.1 * 390 * (119 - 40.8 / 2) / 1e6
    wide = design_lintel(width_mm=3100, height_mm=2800, above_mm=600, exterior=True, filled=False, **bearing)
    assert wide["passed"] and wide["section_mm"][0] == 150 and wide["section_mm"][1] > 150
    assert not design_lintel(width_mm=9000, height_mm=2800, above_mm=200, exterior=True, filled=False, **bearing)["passed"]
    # Two bars do not fit in 100 mm with outdoor cover, so an outside wall takes the full wall width.
    assert design_lintel(width_mm=900, height_mm=1200, above_mm=600, exterior=True, **bearing)["section_mm"][0] == 150
    post = design_post(width_mm=1800, beside_mm=600, height_mm=2650, wall_mm=150, exterior=True)
    assert post["moment_kn_m"] == pytest.approx(1.6 * .6 * 1.2 * 2.65**2 / 8, abs=1e-3) and post["passed"]


def test_a_short_end_is_held_by_the_post_or_the_column() -> None:
    from app.services.calculators.lintel_design import design_end_tie

    lintel = _rows(_house())["window"]["lintel"]
    column, post = lintel["end_ties"]
    assert (column["to"], post["to"]) == ("column", "post") and column["passed"] and post["passed"]
    # By hand: two 10 mm bars, 0.75 x 0.6 x 157.1 mm2 x 390 MPa.
    assert column["capacity_kn"] == pytest.approx(27.57, abs=0.01) and column["steel_kg"] == pytest.approx(0.679, abs=1e-3)
    assert post["force_kn"] == pytest.approx(lintel["design"]["shear_kn"] + 1.4 * 24 * .15 * .15 * 2.8, abs=2e-3)
    assert post["force_kn"] < 0.1 * post["capacity_kn"] and post["ratio"] == lintel["post"]["ratio"]
    heavy = {**lintel["design"], "shear_kn": 1000.0}
    assert not design_end_tie(heavy, None)["passed"] and not design_end_tie(heavy, lintel["post"])["passed"]
    # A side that is too narrow for a post stays open for the engineer.
    geometry = _house()
    geometry["openings"][2]["position_along_wall_m"] -= 0.12
    assert "short_bearing" in _rows(geometry)["window"]["lintel"]["checks"]


def test_lintels_take_the_wall_wind_frozen_with_the_run() -> None:
    geometry = _house()
    usual = _rows(geometry)["window"]["lintel"]
    geometry["ancillary_geometry"]["roof_structure_v2"] = {"wall_wind_kpa": 0.87}
    strong = _rows(geometry)["window"]["lintel"]
    assert (usual["wind_kpa"], strong["wind_kpa"]) == (0.60, 0.87)
    for part in ("design", "post"):
        key = "side_load_kn_m" if part == "design" else "load_kn_m"
        assert strong[part][key] == pytest.approx(usual[part][key] * 0.87 / 0.60, abs=2e-3)


@pytest.mark.parametrize(("height", "clear", "words"), [(1.85, 50, "ใช้ท้องคาน อุด 50"), (2.0, -100, "หัวช่องชนคาน 100")])
def test_a_beam_close_to_the_head_replaces_the_lintel(height: float, clear: int, words: str) -> None:
    geometry = _house()
    geometry["openings"][1]["height_m"] = height
    row = _rows(geometry)["window"]
    assert row["over"]["clear_mm"] == clear and row["lintel"] is None and lintel_text(row) == words
    assert ("head_in_beam" in row["checks"]) == (clear < 0)


@pytest.mark.parametrize(("depth", "check", "words"), [
    (0.4, "head_at_beam", "จบใต้คาน สูง 2800"), (1.3, "head_in_beam", "หัวช่องชนคาน 1150")], ids=["headroom", "too-low"])
def test_a_stair_passage_ends_at_the_beam_while_there_is_headroom(depth: float, check: str, words: str) -> None:
    geometry = _house()
    geometry["openings"][1].update(opening_type="opening", opening_subtype="stair_passage", height_m=3.05,
                                   sill_height_m=0.0, properties={})
    geometry["ancillary_geometry"]["beams_v2"][0]["depth_m"] = depth
    row = _rows(geometry)["window"]
    assert row["lintel"] is None and lintel_text(row) == words
    assert [c for c in row["checks"] if c.startswith("head_")] == [check]
    assert ("สูงสุทธิ 2800" in " ".join(plan_notes([row]))) == (check == "head_at_beam")


def test_door_conflicts_name_the_panel_and_the_other_door() -> None:
    geometry = _house(hall_depth=2.0)
    geometry["openings"].append(_opening("second", "hall-3", "door", 0.4, 0.9, 2.0, room_id="hall", swing_side="right",
                                         swing_direction="inward"))
    panel = {"panel_id": "LP-1", "floor_id": "f1", "working_xy_m": [(1.2, 3.1), (1.6, 3.1), (1.6, 3.5), (1.2, 3.5)],
             "cabinet_xy_m": [(3.0, 4.8), (3.2, 4.8), (3.2, 4.9), (3.0, 4.9)]}
    rows = _rows(geometry, panels=[panel])
    door, second = rows["door"], rows["second"]
    assert "panel:LP-1:working_space" in door["checks"] and "panel:LP-1:cabinet" not in door["checks"]
    assert f"door:{second['number']}" not in door["checks"]
    geometry["openings"][0].update(position_along_wall_m=0.5)
    geometry["openings"][-1].update(position_along_wall_m=1.0)
    rows = _rows(geometry, panels=[panel])
    assert f"door:{rows['second']['number']}" in rows["door"]["checks"]
    text = " ".join(plan_notes(list(rows.values())))
    assert "พื้นที่ทำงานหน้าตู้ LP-1" in text and "วงเปิดชนกัน" in text


def test_no_openings_gives_no_rows() -> None:
    assert opening_details({"openings": []}) == []


def test_a_door_dimension_steps_past_the_number_of_a_window() -> None:
    from app.services.generators.open_area_sheets import DetailView
    from app.services.generators.opening_detail_sheets import _dimension_text, _meets, _plan
    from app.services.generators.pdf_design_system import SheetTypography
    from tests.helpers.text_overlap import covered_words

    def faults(step_out: bool) -> list[Any]:
        geometry = _house()
        geometry["openings"] = [
            _opening("window", "bed-1", "window", 0.25, 0.5, 1.2, 0.9, opening_subtype="sliding"),
            _opening("door", "bed-1", "door", 0.95, 0.8, 2.0, swing_side="left", swing_direction="inward")]
        rows = opening_details(geometry)
        buffer = io.BytesIO()
        c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
        view = DetailView(c, SheetTypography.for_page(landscape(A3)), (300, 300), (0, 0), 75)
        assert next(r for r in rows if r["id"] == "door")["swing"]["normal"][0] < 0
        if step_out:
            _plan(view, rows, geometry["walls"], (2000, 1500))
        else:
            view.text(4000 + 495, 500, "W101", side="centre", shift=(0, -3))
            place = next(r["set_out"] for r in rows if r["id"] == "door")
            assert place["offset_mm"] == 950
            assert _meets(_dimension_text(view, place, 19), (*view.at(4400, 400), *view.at(4600, 600)))
            view.dimension(place["from_mm"], place["to_mm"], 19, "950")
        c.save()
        with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
            assert "950" in doc[0].get_text()
            return covered_words(doc)

    assert faults(step_out=False) == [(1, "W101", "950")]
    assert faults(step_out=True) == []


def test_a_wide_bay_takes_a_smaller_scale_and_stays_in_the_frame() -> None:
    rows = opening_details(_house())
    assert bay_scale([r for r in rows if r["lintel"]]) == 50
    row = next(r for r in rows if r["lintel"])
    row.update(width_mm=6000)
    assert bay_scale([row]) == 100
    row.update(width_mm=5000)
    assert bay_scale([row]) == 75
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    draw_lintel_sheets(c, landscape(A3), "ref", [row], project_name="House", project_code="P-1", first_page=4)
    c.save()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        page = next(p for p in doc if "LINTELS BY OPENING" in p.get_text())
        assert "1:75" in page.get_text() and "1:50" not in page.get_text()
        boxes = [d["rect"] for d in page.get_drawings()]
        frame = max((r for r in boxes if r.width < 0.99 * page.rect.width), key=lambda r: r.get_area())
        assert all(r.x0 >= frame.x0 - 1 for r in boxes if r.width < 0.99 * page.rect.width)


@pytest.mark.parametrize("flip", [False, True])
def test_lintel_boxes_carry_the_concrete_of_the_schedule(flip: bool) -> None:
    """The same boxes come out whichever way the host wall was drawn, and none stands in its opening."""
    geometry = _house()
    if flip:
        for wall in geometry["walls"]:
            for axis in ("x", "y"):
                wall[f"start_{axis}_m"], wall[f"end_{axis}_m"] = wall[f"end_{axis}_m"], wall[f"start_{axis}_m"]
        for opening in geometry["openings"]:
            opening["position_along_wall_m"] = 4 - opening["position_along_wall_m"] - opening["width_m"]
    rows, members = _rows(geometry), lintel_members(geometry)
    for key, row in rows.items():
        parts = [m for m in members if m["opening_id"] == key]
        assert sum(m["length_m"] * m["width_m"] * m["height_m"] for m in parts) == pytest.approx(
            row["lintel"]["concrete_m3"], abs=2e-4)
        assert {m["number"] for m in parts} == {row["number"]}
        low, high = sorted((row["a_mm"][0] / 1000, row["b_mm"][0] / 1000))
        for part in parts:
            left, right = part["start_m"][0], part["end_m"][0]
            if part["kind"] == "lintel_post":
                assert right <= low + 1e-6 or left >= high - 1e-6
            else:
                assert left < low and right > high
                top = part["z_bottom_m"] + part["height_m"]
                assert part["z_bottom_m"] == pytest.approx(row["head_mm"] / 1000) or top == pytest.approx(row["sill_mm"] / 1000)
    window = {m["kind"]: m for m in members if m["opening_id"] == "window"}
    assert window["lintel"]["start_m"] == pytest.approx([0.1, 0.0])
    assert window["lintel"]["end_m"] == pytest.approx([1.7, 0.0])
    for part in geometry["openings"]:
        part["height_m"] = None
    assert lintel_members(geometry) == []


def test_sheets_print_every_number() -> None:
    geometry = _house()
    rows = opening_details(geometry)
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    names = {"project_name": "House", "project_code": "P-1"}
    plans = draw_opening_plans(c, landscape(A3), "ref", rows, geometry["walls"], **names, first_page=2)
    lintels = draw_lintel_sheets(c, landscape(A3), "ref", rows, **names, first_page=4)
    c.save()
    assert [(p["page"], p["kind"]) for p in plans] == [(2, "plan"), (3, "frames")]
    assert [p["page"] for p in lintels] == [4]
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        assert len(doc) == 4
        plan, table = doc[1].get_text(), doc[3].get_text()
        for row in rows:
            assert plan.count(row["number"]) >= 2 and row["number"] in table
        assert "A-11/2" in plan and "A-24/4" in table
    totals = lintels[0]["totals"]
    assert totals["lintel_m"] == pytest.approx(sum(r["lintel"]["length_mm"] for r in rows) / 1000)
    assert totals["posts"] == sum(r["lintel"]["posts"] for r in rows)
