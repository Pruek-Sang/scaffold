"""Roof joint cuts, gutter level, uncovered storey area and ceiling zones (BIM124 B09A)."""
from __future__ import annotations

import copy
import io
import math
from collections import Counter
from types import SimpleNamespace
from typing import Any

import pymupdf
import pytest
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import Polygon

from app.services.calculators.roof_draft_design import source_columns, with_draft_design
from app.services.calculators.roof_draft_drainage import (
    FORMER_HIP_ALONG_GUTTER, INVERT_BELOW_LIP, LIP_ABOVE_EAVE, declared_lip, eave_end_declaration, hip_declaration,
    is_hip_declaration,
)
from app.services.calculators.roof_drainage_draft import freeze_eave_drainage, without_verified_eave_drainage
from app.services.calculators.roof_joint_sections import SHEET_MM, roof_sections
from app.services.calculators.roof_support_register import roof_supports
from app.services.generators.ceiling_finish_model import CeilingDrop, CeilingFinish
from app.services.generators.ceiling_zone_sheets import ceiling_zones, draw_ceiling_zone_sheets, zone_notes, zone_totals
from app.services.generators.drawing_conventions import paper_size_pt
from app.services.generators.lamp_position_sheets import draw_lamp_position_sheets, lamp_positions
from app.services.generators.pdf_design_system import SheetTypography
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_joint_sheets import draw_joint_page, joint_pages, section_labels, section_notes
from app.services.generators.roof_plan_generator import _hatch_open_area, _open_to_sky
from app.services.generators.roof_support_sheets import ROLES
from tests.unit.civil.test_civil_v2_benchmarks import (
    _asymmetric_one_storey_gable_with_canopy, _l_shaped_hip_two_storey_house,
)
from tests.unit.test_roof_support_register import _houses


@pytest.fixture(scope="module")
def roofs() -> dict[str, dict[str, Any]]:
    found = {}
    for name, spec in _houses():
        roof = roof_supports(spec)
        assert roof is not None
        found[name] = roof
    return found


def _mono(
    gutter_z: tuple[float, float] = (2895.0, 2895.0), wall_height: float = 2.9,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """One 1:2 slope that rises along +y from an eave at y = 0 and z = 3000 mm."""
    ring = [[0.0, 0.0, 3000.0], [4000.0, 0.0, 3000.0], [4000.0, 3000.0, 4500.0], [0.0, 3000.0, 4500.0]]
    plane = {"id": "p", "plane_label": "R1", "properties": {
        "solved_geometry": {
            "eaves": [ring[:2]], "ridges": [], "hips": [], "boundary_mm": ring,
            "faces": [{"id": "F1", "vertices_mm": ring, "fall_direction_xy": [0.0, -1.0]}]},
        "edge_trim": {"faces": [{"id": "EAVES-1", "edge_kind": "eaves", "outward_normal_xy": [0.0, -1.0], "vertices_mm": [
            [0.0, 0.0, 3000.0], [4000.0, 0.0, 3000.0], [4000.0, 0.0, 2800.0], [0.0, 0.0, 2800.0]]}]},
        "drainage_layout": {"gutters": [{"id": "G-F1", "points_mm": [[0.0, -65.0], [4000.0, -65.0]]}]},
        "drainage_hydraulics": {"conveyance": {"gutter_grades": [{"id": "G-F1", "endpoint_z_mm": list(gutter_z)}]}}}}
    geometry = {
        "floors": [{"id": "f", "floor_number": 1, "level_z_m": 0.0}],
        "walls": [{"id": "w", "floor_id": "f", "start_x_m": 0.0, "start_y_m": 0.6, "end_x_m": 4.0, "end_y_m": 0.6,
                   "height_m": wall_height, "thickness_m": 0.1}],
        "ancillary_geometry": {"roof_planes": [plane]}}
    rafter = {"id": "RF-1", "layer": "rafter", "role": "rafter", "group": "F1", "section": "C125x50x20x2.3", "plies": 1,
              "axis_mm": [[1900.0, 20.0, 2850.0], [1900.0, 2980.0, 4330.0]]}
    return geometry, [{"label": "R1", "members": [rafter]}]


TIE = {"code": "RB-01", "start_mm": [0.0, 600.0], "end_mm": [4000.0, 600.0], "width_m": 0.15, "top_m": 2.9, "bottom_m": 2.6}


def test_eave_cut_measures_the_gutter_against_the_sheet() -> None:
    geometry, supports = _mono()
    before = copy.deepcopy((geometry, supports))
    cut, = roof_sections(geometry, supports, [TIE], [])
    assert (geometry, supports) == before
    assert (cut["kind"], cut["origin_mm"], cut["direction_xy"], cut["level_mm"]) == (
        "eave", [1900.0, 0.0], [0.0, 1.0], 3000.0)
    assert cut["gutter"] == {
        "id": "R1 G-F1", "centre_from_eave_mm": 65.0, "invert_mm": 2895.0, "lip_below_sheet_mm": 25.0,
        "water_below_sheet_mm": 55.0, "pipe_to_steel_mm": None}
    assert {p["kind"] for p in cut["parts"]} == {"sheet", "steel", "ring_beam", "wall", "gutter", "fascia"}
    beam, = [p for p in cut["parts"] if p["kind"] == "ring_beam"]
    assert Polygon(beam["outlines"][0]).bounds == (525.0, 2620.0, 675.0, 2900.0)  # The window starts at 2620.
    (start, end), = cut["water"]
    assert start[0] > end[0] and start[1] > end[1]
    assert "น้ำล้นตกด้านนอก" in section_notes(cut)[0]


@pytest.mark.parametrize("change", ["high_lip", "tall_wall", "no_gutter"])
def test_a_wrong_eave_is_reported_on_the_sheet(change: str) -> None:
    level = 2980.0 if change == "high_lip" else 2895.0
    geometry, supports = _mono((level, level), 3.4 if change == "tall_wall" else 2.9)
    if change == "no_gutter":
        geometry["ancillary_geometry"]["roof_planes"][0]["properties"]["drainage_layout"]["gutters"] = []
    cut, = roof_sections(geometry, supports, [TIE], [])
    notes = " ".join(section_notes(cut))
    if change == "high_lip":
        assert cut["gutter"]["lip_below_sheet_mm"] == -60.0 and "น้ำล้นอาจย้อนเข้าใต้หลังคา" in notes
    elif change == "tall_wall":
        assert [c["ids"] for c in cut["clashes"] if c["kinds"] == ["wall", "sheet"]] == [["w", "R1 F1"]]
        assert "ผนัง กับ แผ่นมุง R1 F1" in notes
    else:
        assert cut["gutter"] is None and "ไม่พบรางน้ำ" in notes


def test_every_kind_of_roof_edge_has_one_cut(roofs: dict[str, dict[str, Any]]) -> None:
    kinds = {name: Counter(s["kind"] for s in roof["sections"]) for name, roof in roofs.items()}
    assert kinds["hip"] == {"eave": 1, "ridge": 1, "hip": 1, "valley": 1}
    assert (kinds["gable"]["eave"], kinds["gable"]["ridge"]) == (2, 1)
    assert kinds["gable"]["step"] == len(roofs["gable"]["joints"])
    for roof in roofs.values():
        members = {m["id"] for p in roof["planes"] for m in p["members"]}
        for section in roof["sections"]:
            assert {p["id"] for p in section["parts"] if p["kind"] == "steel"} <= members
            assert sum(p["kind"] == "sheet" for p in section["parts"]) >= (1 if section["kind"] == "eave" else 2)
            labels = section_labels(section, ROLES)
            assert [row["number"] for row in labels] == list(range(1, len(labels) + 1))
            if section["kind"] == "eave" and section["gutter"]:
                assert section["gutter"]["lip_below_sheet_mm"] >= SHEET_MM - 0.1
    assert all(s["gutter"] for s in roofs["gable"]["sections"] if s["kind"] == "eave")


def test_joint_details_are_drawn_to_scale_with_a_complete_key(roofs: dict[str, dict[str, Any]]) -> None:
    size = paper_size_pt("A3", "portrait")
    for roof in roofs.values():
        buffer = io.BytesIO()
        c = pdf_canvas.Canvas(buffer, pagesize=size)
        fonts = (get_pdf_font_name(), get_pdf_font_name(bold=True))
        drawn = []
        for sections in joint_pages(roof["sections"]):
            drawn += draw_joint_page(
                c, (40.0, 190.0, 760.0, 930.0), 760.0, SheetTypography.for_page(size), sections, ROLES, fonts)
            c.showPage()
        c.save()
        assert [d["number"] for d in drawn] == [s["number"] for s in roof["sections"]]
        assert not [d for d in drawn if d["unlabelled"]]
        with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
            text = " ".join(" ".join(page.get_text().split()) for page in doc)
            frames = [shape["rect"] for page in doc for shape in page.get_drawings() if shape.get("dashes") not in (None, "[] 0")]
        for section in roof["sections"]:
            assert f"DETAIL {section['number']} " in text
            for part in section["parts"]:
                assert part["kind"] == "wall" or part["id"].split()[-1] in text
            x0, _, x1, _ = section["window"]
            assert any(math.isclose(r.width, (x1 - x0) / 10 * 72 / 25.4, abs_tol=1.0) for r in frames)


def test_new_gutters_stay_under_the_sheet_and_old_runs_still_replay() -> None:
    geometry = _asymmetric_one_storey_gable_with_canopy()
    source = without_verified_eave_drainage(geometry)
    planes = source["ancillary_geometry"]["roof_planes"]
    centres = {p["id"]: Polygon([v[:2] for v in p["properties"]["solved_geometry"]["boundary_mm"]]).centroid for p in planes}

    def frozen(lip: float) -> dict[str, Any]:
        rows = {}
        for plane in planes:
            other, = (c for key, c in centres.items() if key != plane["id"])
            rows[plane["id"]] = eave_end_declaration(plane, (other.x, other.y), source_columns(source), 100, lip_mm=lip)
            assert declared_lip(plane, rows[plane["id"]]) == (lip if lip in (60.0, LIP_ABOVE_EAVE) else LIP_ABOVE_EAVE)
        return with_draft_design(freeze_eave_drainage(source, rows), [p["id"] for p in planes])

    assert LIP_ABOVE_EAVE <= -SHEET_MM and frozen(LIP_ABOVE_EAVE) == geometry
    for lip in (LIP_ABOVE_EAVE, 60.0):
        assert without_verified_eave_drainage(frozen(lip)) == source
    with pytest.raises(ValueError, match="differs from the source eave"):
        without_verified_eave_drainage(frozen(20.0))

    _, hip = _l_shaped_hip_two_storey_house()
    roof, = hip["ancillary_geometry"]["roof_planes"]
    eave = roof["properties"]["solved_geometry"]["eave_elevation_mm"]
    for lip in (LIP_ABOVE_EAVE, 60.0):
        rule = hip_declaration(roof, lip)
        levels = [z for g in rule["hydraulics"]["conveyance"]["gutter_grades"] for z in g["endpoint_z_mm"]]
        assert max(levels) == pytest.approx(eave + lip - INVERT_BELOW_LIP, abs=.001) and declared_lip(roof, rule) == lip
        former = hip_declaration(roof, lip, along_gutter=FORMER_HIP_ALONG_GUTTER)
        assert former != rule and is_hip_declaration(roof, rule) and is_hip_declaration(roof, former)
        assert not is_hip_declaration(roof, hip_declaration(roof, lip, along_gutter=("F1", "F6")))
    assert declared_lip(roof, None) == declared_lip(roof, {"hydraulics": {}}) == LIP_ABOVE_EAVE


def test_storey_coverage_marks_the_part_without_a_roof() -> None:
    zones = [{"regions": [{"exterior_mm": [[0, 0], [10000, 0], [10000, 8000], [0, 8000]], "holes_mm": []}]}, {"regions": []}]
    solved = {"boundary_mm": [[-1000, 3000, 0], [11000, 3000, 0], [11000, 9000, 0], [-1000, 9000, 0]]}
    open_part, empty = _open_to_sky(zones, solved)
    assert open_part.area == pytest.approx(30e6) and empty.is_empty
    lines: list[tuple[float, ...]] = []
    pen = SimpleNamespace(saveState=lambda: None, restoreState=lambda: None, setStrokeColorRGB=lambda *a: None,
                          setLineWidth=lambda w: None, line=lambda *a: lines.append(a))
    _hatch_open_area(pen, open_part, lambda p: (p[0], p[1]))
    assert len(lines) >= 30 and all(-1e-6 <= y <= 3000 + 1e-6 for x0, y0, x1, y1 in lines for y in (y0, y1))
    covered = {"boundary_mm": [[-1000, -1000, 0], [11000, -1000, 0], [11000, 9000, 0], [-1000, 9000, 0]]}
    assert all(part.is_empty for part in _open_to_sky(zones, covered))


def _finish(room: str, height: float, drops: tuple[CeilingDrop, ...] = ()) -> CeilingFinish:
    return CeilingFinish(f"cf-{room}", room, "f1", height, "BOARD-A", "preliminary", "s",
                         "architecture.ceiling_finishes", "plain", drops=drops)


def _house() -> tuple[SimpleNamespace, dict[str, CeilingFinish], list[dict[str, Any]], list[dict[str, Any]]]:
    """Two rooms and a stair well inside 100 mm walls under a roof with 500 mm eaves and a 500 mm front recess."""
    def ring(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]

    cells = {"bath": (0, 0, 2000, 3000), "living": (2000, 0, 6000, 3000), "stair": (6000, 0, 8000, 3000)}
    walls = []
    for box in cells.values():
        corners = ring(*box)
        walls += [{"start_x_mm": a[0], "start_y_mm": a[1], "end_x_mm": b[0], "end_y_mm": b[1], "thickness_mm": 100.0}
                  for a, b in zip(corners, corners[1:] + corners[:1])]
    roof = {"id": "p", "label": "R1", "properties": {
        "solved_geometry": {"boundary_mm": ring(-500, -1000, 8500, 3500), "eave_elevation_mm": 3000.0,
                            "inputs": {"footprint_mm": ring(0, -500, 8000, 3000)}},
        "edge_trim": {"fascia_drop_mm": 200.0}}}
    floor = {"floor_number": 1, "level_z_mm": 500.0, "wall_segments": walls,
             "rooms": [{"id": key, "name": key.title(), "boundary_vertices": ring(*cells[key])} for key in ("bath", "living")]}
    composition = SimpleNamespace(floors=[floor], roof=SimpleNamespace(planes=[roof]))
    drop = CeilingDrop("d", "b", "B1", 2300.0, ((2000.0, 0.0), (6000.0, 0.0), (6000.0, 200.0), (2000.0, 200.0)))
    finishes = {"bath": _finish("bath", 2400.0), "living": _finish("living", 2600.0, (drop,))}
    register = [{"room_id": "bath", "catalog_source": {"environment": "interior_humid"}},
                {"room_id": "living", "catalog_source": {"environment": "interior_dry"}}]
    lamps = [{"id": "l1", "floor_number": 1, "x_mm": 1000.0, "y_mm": 1500.0},
             {"id": "l2", "floor_number": 1, "x_mm": 4000.0, "y_mm": 1500.0},
             {"id": "l3", "floor_number": 1, "x_mm": 7000.0, "y_mm": 1500.0}]
    return composition, finishes, register, lamps


def test_ceiling_zones_keep_both_areas_and_name_what_has_no_board() -> None:
    composition, finishes, register, lamps = _house()
    floors = ceiling_zones(composition, finishes, {"BOARD-A": "CF1"}, register, lamps)
    zones = {z["name"]: z for z in floors[0]["zones"]}
    # On a single storey the unowned well has the roof above it.
    assert set(zones) == {"Bath", "Living", "ใต้หลังคานอกผนัง", "เหนือช่องบันได", "ชายคา R1"}
    bath, living = zones["Bath"], zones["Living"]
    assert (bath["kind"], bath["tag"], bath["level_mm"]) == ("humid", "CF1-M", 2900.0)
    assert (living["kind"], living["tag"]) == ("dry", "CF1")
    assert bath["bill_m2"] == pytest.approx(6.0) and bath["clear_m2"] == pytest.approx(1.9 * 2.9)
    assert living["bill_m2"] > 12.0 and living["clear_m2"] == pytest.approx(3.9 * 2.9)
    voids = sorted((z["clear_m2"], [lamp["id"] for lamp in z["lamps"]]) for z in zones.values() if z["kind"] == "void")
    assert [ids for _, ids in voids] == [[], ["l3"]] and voids[1][0] == pytest.approx(1.9 * 2.9)
    eave = zones["ชายคา R1"]
    assert eave["bill_m2"] == pytest.approx(9.0 * 4.5 - 8.0 * 3.5) and eave["level_mm"] == 2800.0
    totals = {t["tag"]: t for t in zone_totals(floors) if t["kind"] in {"dry", "humid"}}
    assert totals["CF1"]["bill_m2"] == pytest.approx(living["bill_m2"]) and totals["CF1-M"]["lamps"] == 1
    notes = " ".join(zone_notes(floors, floors[0]))
    assert "รหัสราคาเดียวกัน" in notes and notes.count("ยังไม่มีฝ้าในข้อมูลและ BOQ") == 2


def test_room_without_ceiling_data_is_flagged() -> None:
    composition, finishes, register, lamps = _house()
    del finishes["living"]
    floors = ceiling_zones(composition, finishes, {"BOARD-A": "CF1"}, register, lamps)
    living, = [z for z in floors[0]["zones"] if z["name"] == "Living"]
    assert (living["kind"], living["tag"], living["bill_m2"]) == ("missing", "-", None)
    assert "ห้ามใช้แผ่นนี้สั่งวัสดุ" in " ".join(zone_notes(floors, floors[0]))


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_ceiling_sheet_lists_every_zone(orientation: str) -> None:
    composition, finishes, register, lamps = _house()
    floors = ceiling_zones(composition, finishes, {"BOARD-A": "CF1"}, register, lamps)
    size = paper_size_pt("A3", orientation)
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=size)
    c.drawString(50, 50, "LAMP PLAN")
    page, = draw_ceiling_zone_sheets(c, size, "A3", "audit", floors, project_name="Unit house", project_code="U-1")
    c.save()
    assert page["page"] == 2 and not page["unlabelled"] and len(page["zones"]) == 5
    assert sorted(i for z in page["zones"] for i in z["lamp_ids"]) == ["l1", "l2", "l3"]
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        text = " ".join(doc[1].get_text().split())
    assert "CF1-M" in text and "Bath" in text and "Living" in text and "+2.40" in text
    assert "LIGHTING FIXTURE & SWITCH" not in text  # The lamp plan counter must not see this sheet.


def _placed_lamps() -> tuple[SimpleNamespace, list[dict[str, Any]]]:
    """The two rooms of the zone house with an inward door on the wall between them."""
    composition, _, _, lamps = _house()
    floor = composition.floors[0]
    floor["wall_segments"] = [{**w, "id": f"w{i}"} for i, w in enumerate(floor["wall_segments"])]
    host = next(w for w in floor["wall_segments"] if w["start_x_mm"] == w["end_x_mm"] == 2000.0)
    floor["openings"] = [{"id": "d1", "opening_type": "door", "host_wall_segment_id": host["id"], "width_mm": 900.0,
                          "offset_mm": 1000.0, "swing_side": "left", "swing_direction": "inward", "room_id": "bath"}]
    rooms = {"l1": "bath", "l2": "living", "l3": None}
    return composition, [{**lamp, "tag": f"L{i}", "label": f"L-C-01-{i}", "room_id": rooms[lamp["id"]]}
                         for i, lamp in enumerate(lamps, start=1)]


def test_lamp_distances_reach_the_wall_faces_and_not_the_centrelines() -> None:
    composition, lamps = _placed_lamps()
    floor, = lamp_positions(composition, lamps)
    rows = {row["tag"]: row for row in floor["lamps"]}
    # Walls are 100 mm thick, so each face is 50 mm in front of its centreline.
    assert rows["L1"]["faces"] == {"left": 950.0, "right": 950.0, "down": 1450.0, "up": 1450.0}
    assert rows["L2"]["faces"] == {"left": 1950.0, "right": 1950.0, "down": 1450.0, "up": 1450.0}
    assert rows["L3"]["room"] == "ช่องบันได" and len(floor["sweeps"]) == 1
    lamps[0]["x_mm"] = 1700.0
    near = lamp_positions(composition, lamps)[0]["lamps"][0]
    assert near["faces"]["right"] == 250.0
    outside = lamp_positions(composition, [{**lamps[0], "x_mm": -900.0}])[0]["lamps"][0]
    assert outside["faces"] == {"left": None, "right": 850.0, "down": None, "up": None}


@pytest.mark.parametrize("orientation", ["landscape", "portrait"])
def test_lamp_sheet_tags_every_lamp_and_lists_four_distances(orientation: str) -> None:
    composition, lamps = _placed_lamps()
    floors = lamp_positions(composition, lamps)
    floors[0]["lamps"][0]["in_door_swing"] = True
    size = paper_size_pt("A3", orientation)
    buffer = io.BytesIO()
    c = pdf_canvas.Canvas(buffer, pagesize=size)
    c.drawString(50, 50, "LAMP PLAN")
    page, = draw_lamp_position_sheets(c, size, "A3", "audit", floors, project_name="Unit house", project_code="U-1")
    c.save()
    assert page["page"] == 2 and [lamp["id"] for lamp in page["lamps"]] == ["l1", "l2", "l3"]
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as doc:
        words = Counter(word[4] for word in doc[1].get_text("words"))
        text = " ".join(doc[1].get_text().split())
    assert all(words[tag] >= 2 for tag in ("L1", "L2", "L3"))  # Once on the plan and once in the table.
    assert "L1 L-C-01-1 Bath 950 950 1450 1450" in text and "LAMP POSITIONS FLOOR 1" in text
    assert "LIGHTING FIXTURE & SWITCH" not in text
