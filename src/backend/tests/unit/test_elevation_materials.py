"""Finishes, opening numbers, levels and depth order of the material views of A2 (BIM124 B12)."""
from __future__ import annotations

import io
from typing import Any

import pymupdf
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import box

from app.services.generators import elevation_material_sheets as sheets
from app.services.generators.architectural_plan_geometry import (
    elevation_facades,
    elevation_storey_projection,
    elevation_wall_heights,
)
from app.services.generators.base import DXFFloorInput, GeneratorInput

NAMES = ("front", "right", "back", "left")


def _floor(raised_mm: float = 0.0) -> DXFFloorInput:
    ring = [(0.0, 0.0), (8000.0, 0.0), (8000.0, 6000.0), (0.0, 6000.0)]
    walls = [{"id": name, "start_x_mm": a[0], "start_y_mm": a[1], "end_x_mm": b[0], "end_y_mm": b[1], "thickness_mm": 150.0,
              "height_mm": 3000.0, "is_exterior": True} for name, a, b in zip(NAMES, ring, ring[1:] + ring[:1], strict=True)]
    base = {"host_wall_segment_id": "front", "room_id": "room", "properties": {}}
    return DXFFloorInput(
        floor_id="f1", floor_number=1, level_z_mm=raised_mm, footprint=ring, rooms=[{"id": "room", "name": "Living", "type": "living", "floor_number": 1,
                               "x_m": 0.0, "y_m": 0.0, "width": 8.0, "length": 6.0}], wall_segments=walls, slab_thickness_mm=150.0,
        openings=[
            {**base, "id": "entry", "opening_type": "door", "opening_subtype": "entry_single_swing", "width_mm": 900.0,
             "height_mm": 2100.0, "sill_height_mm": 0.0, "position_along_wall_mm": 1000.0, "swing_side": "right"},
            {**base, "id": "window", "opening_type": "window", "opening_subtype": "sliding", "width_mm": 1800.0,
             "height_mm": 1200.0, "sill_height_mm": 1700.0, "position_along_wall_mm": 4000.0}])


def _scene() -> dict[str, Any]:
    step = {"center_m": [1.45, -0.6], "angle_deg": 0.0, "width_m": 2.0, "depth_m": 1.0, "z_bottom_m": -0.15, "height_m": 0.15,
            "style_key": "concrete", "id": "step"}
    return {"entry_porch": [step], "gable_walls": [
        {"id": "gable", "start_m": [8.0, 0.0], "end_m": [8.0, 6.0], "length_m": 6.0, "z_bottom_m": 3.0, "thickness_m": 0.15,
         "profile_sz_m": [[0.0, 0.0], [6.0, 0.0], [3.0, 1.5]]}]}


def _side(direction: str, floor: DXFFloorInput, scene: dict[str, Any] | None, roofs: Any = (),
          geometry: dict[str, Any] | None = None) -> tuple[Any, list[sheets.Surface]]:
    facade, = [f for f in elevation_facades([floor]) if f.direction == direction]
    slabs, _gaps = elevation_storey_projection(facade, elevation_wall_heights([floor]))
    faces = sheets.facade_surfaces(facade, [floor], slabs, roofs, [], geometry or {}, scene)
    return facade, sheets.visible_surfaces(faces, sheets.ground_level(scene))


def test_visible_faces_do_not_overlap_and_keep_their_measured_area() -> None:
    _facade, shown = _side("SOUTH", _floor(), _scene())
    areas = sheets.finish_areas(shown)
    assert areas["door"] == pytest.approx(0.9 * 2.1) and areas["window"] == pytest.approx(1.8 * 1.2)
    assert areas["wall"] == pytest.approx(8 * 3 - areas["door"] - areas["window"])
    assert areas["porch"] == pytest.approx(2.0 * 0.15)
    assert areas["edge"] == pytest.approx(8 * 0.15 - areas["porch"])
    for index, face in enumerate(shown):
        assert all(face.region.intersection(other.region).area < 1 for other in shown[index + 1:])


def test_an_eave_in_front_hides_the_window_head_by_the_measured_amount() -> None:
    fascia = [[(-500, 2700), (8500, 2700), (8500, 2900), (-500, 2900)]]
    facade, shown = _side("SOUTH", _floor(), None, [("R1", 600.0, [], fascia)])
    rows = {r["id"]: r for r in sheets.opening_rows(
        facade, [_floor()], shown, {"entry": ("D101", "D01"), "window": ("W101", "W01")})}
    assert rows["window"]["head_hidden_mm"] == 200 and rows["entry"]["head_hidden_mm"] == 0
    assert (rows["window"]["bottom_mm"], rows["window"]["top_mm"]) == (1700, 2900)
    behind = _side("SOUTH", _floor(), None, [("R1", -9000.0, [], fascia)])
    assert all(r["head_hidden_mm"] == 0 for r in sheets.opening_rows(
        behind[0], [_floor()], behind[1], {"entry": ("D101", "D01"), "window": ("W101", "W01")}))


def test_gable_closure_and_entry_show_only_on_the_sides_that_see_them() -> None:
    areas = {d: sheets.finish_areas(_side(d, _floor(), _scene())[1]) for d in ("SOUTH", "NORTH", "WEST", "EAST")}
    assert areas["EAST"]["gable"] == pytest.approx(0.5 * 6 * 1.5)
    assert "gable" not in areas["SOUTH"]
    # Use A7's source and verify the elevation keeps the end face and clips a nearer fascia.
    plane = {"properties": {"solved_geometry": {"faces": [{"vertices_mm": [
        [0, 0, 3600], [8000, 0, 3600], [8000, 6000, 3600], [0, 6000, 3600]]}]}}}
    beam = {"id": "b", "beam_code": "B1", "floor_number": 1, "start_x_m": 0, "start_y_m": 0,
            "end_x_m": 8, "end_y_m": 0, "width_m": 0.2, "depth_m": 0.5, "top_z_m": 0}
    geometry = {"floors": [{"floor_number": 1}], "ancillary_geometry": {"roof_planes": [plane], "beams_v2": [beam]}}
    side = _side("SOUTH", _floor(), None, geometry=geometry)[1]
    tie, = [f for f in side if f.finish == "roof_tie"]
    assert tie.source == "RB-01" and tie.region.area == pytest.approx(8000 * 300)
    end = _side("EAST", _floor(), None, geometry=geometry)[1]
    assert sheets.finish_areas(end)["roof_tie"] == pytest.approx(0.045)
    fascia = [(0, 3400), (8000, 3400), (8000, 3600), (0, 3600)]
    masked = _side("SOUTH", _floor(), None, [("R", 10000, [], [fascia])], geometry)[1]
    assert sheets.finish_areas(masked)["roof_tie"] == pytest.approx(0.8)
    assert "porch" not in areas["NORTH"] and areas["SOUTH"]["porch"] > 0
    assert areas["EAST"]["porch"] == pytest.approx(1.0 * 0.15)


@pytest.mark.parametrize("wall_id", ["0a5c", "f3b1"])
def test_a_flush_ring_beam_shows_whatever_the_id_of_its_wall(wall_id: str) -> None:
    wall = sheets.Surface("wall", box(0, 0, 4000, 3000), 100.0, wall_id)
    tie = sheets.Surface("roof_tie", box(0, 2800, 4000, 3000), 100.0 - 1e-9, "RB-01")
    shown = sheets.visible_surfaces([wall, tie], 0.0)
    assert sheets.finish_areas(shown) == {"roof_tie": 0.8, "wall": 11.2}


def test_ground_follows_the_entry_steps_and_stays_at_the_datum_without_them() -> None:
    assert sheets.ground_level(_scene()) == -150 and sheets.ground_level(None) == 0
    beam = {"ancillary_geometry": {"beams_v2": [
        {"id": "b", "floor_number": 1, "start_x_m": 0.0, "start_y_m": 0.0, "end_x_m": 8.0, "end_y_m": 0.0, "width_m": 0.2,
         "depth_m": 0.6, "top_z_m": 0.5}]}}
    shown = _side("SOUTH", _floor(500.0), None, geometry=beam)[1]
    assert min(face.region.bounds[1] for face in shown) == 0  # The beam goes on to -0.10, below the ground.


def test_hidden_openings_stay_out_of_the_table_of_that_side() -> None:
    facade, shown = _side("NORTH", _floor(), None)
    assert sheets.opening_rows(facade, [_floor()], shown, {"entry": ("D101", "D01"), "window": ("W101", "W01")}) == []


def _drained_roof(foot: tuple[float, float]) -> tuple[dict[str, Any], dict[str, Any]]:
    """One front eave with a level gutter 8 m long and a leader straight down at ``foot``."""
    x, y = foot
    plane = {"label": "R1", "properties": {
        "drainage_layout": {
            "gutters": [{"id": "G-F1", "points_mm": [[0.0, -600.0], [8000.0, -600.0]]}],
            "outlets": [{"id": "DP-F1", "gutter_id": "G-F1", "position_mm": [x, y], "diameter_mm": 100.0}],
            "flow_paths": [{"id": "FLOW-F1", "roof_face_id": "F1", "gutter_id": "G-F1", "outlet_id": "DP-F1"}]},
        "drainage_hydraulics": {"conveyance": {
            "gutter_grades": [{"id": "G-F1", "endpoint_z_mm": [2900.0, 2900.0]}],
            "outlet_links": [{"outlet_id": "DP-F1", "run_id": "RW-F1-A"}],
            "runs": [{"id": "RW-F1-A", "next_run_id": "RW-F1-B"}, {"id": "RW-F1-B", "receiver_ref": "PIT"}],
            "run_paths": [{"id": "RW-F1-A", "points_mm": [[x, y, 2900.0], [x, y, 100.0]]},
                          {"id": "RW-F1-B", "points_mm": [[x, y, 100.0], [x, y - 1000.0, -100.0]]}]}}}}
    return plane, {"faces": [{"id": "F1", "fall_direction_xy": [0.0, -1.0]}]}


def test_gutter_and_leader_show_at_their_designed_size_on_the_near_side_only() -> None:
    plane, solved = _drained_roof((7000.0, -600.0))
    south, east = (next(f for f in elevation_facades([_floor()]) if f.direction == d) for d in ("SOUTH", "EAST"))
    gutter, drop, shoe = sheets.drainage_surfaces(south, plane, solved, 500.0)
    assert gutter.region.area == pytest.approx(8000 * 80) and gutter.depth > 500
    assert drop.region.area == pytest.approx(100 * 2800) and drop.source == shoe.source == "R1:RW-F1"
    north = next(f for f in elevation_facades([_floor()]) if f.direction == "NORTH")
    assert sheets.drainage_surfaces(north, plane, solved, 500.0)[0].depth == -600  # Behind the house from there.
    end_on = sheets.drainage_surfaces(east, plane, solved, 500.0)[0].region.bounds
    assert end_on[2] - end_on[0] == pytest.approx(130) and end_on[3] - end_on[1] == pytest.approx(80)
    assert sheets.drainage_surfaces(south, {"label": "R1", "properties": {}}, solved, 500.0) == []


def test_a_leader_through_the_entry_and_a_run_above_ground_are_reported() -> None:
    clear, through = _drained_roof((7000.0, -600.0))[0], _drained_roof((1500.0, -600.0))[0]
    # The landing of the scene spans x 450 to 2450 and y -1100 to -100, from -150 up to 0.
    assert sheets.rain_pipe_clashes([clear], _scene()) == []
    assert sheets.rain_pipe_clashes([through], _scene()) == ["RW-F1 (R1)"]
    assert sheets.rain_pipe_clashes([through], None) == []
    # The last run falls 200 mm over 1000 mm of plan, so half of it lies above the datum.
    assert sheets._exposed_run_mm([clear], 0.0) == pytest.approx(500)
    assert sheets._exposed_run_mm([clear], -150.0) == pytest.approx(1000)


def test_an_open_side_shows_the_wall_and_door_behind_it_but_not_the_rest_of_that_wall() -> None:
    floor = _floor()
    inner = [{**floor.wall_segments[0], "id": key, "start_y_mm": 3000.0, "end_y_mm": 3000.0, "is_exterior": False}
             for key in ("car-side", "room-side")]  # Both rooms draw the shared wall.
    floor.wall_segments.extend(inner)
    base = {"room_id": "room", "properties": {}, "sill_height_mm": 0.0, "position_along_wall_mm": 1000.0}
    floor.openings = [
        {**base, "id": "car", "host_wall_segment_id": "front", "opening_type": "opening",
         "opening_subtype": "vehicle_open_front", "width_mm": 5000.0, "height_mm": 2600.0},
        {**base, "id": "door", "host_wall_segment_id": "car-side", "opening_type": "door", "opening_subtype": "single_swing",
         "width_mm": 900.0, "height_mm": 2000.0, "position_along_wall_mm": 2000.0, "swing_side": "left"},
        {**base, "id": "hidden", "host_wall_segment_id": "car-side", "opening_type": "door", "opening_subtype": "single_swing",
         "width_mm": 900.0, "height_mm": 2000.0, "position_along_wall_mm": 6500.0}]
    facade, shown = _side("SOUTH", floor, None)
    areas = sheets.finish_areas(shown)
    assert areas["void"] == pytest.approx(5.0 * 2.6) and areas["door"] == pytest.approx(0.9 * 2.0)
    assert areas["recess"] == pytest.approx(areas["void"] - areas["door"])
    assert areas["wall"] == pytest.approx(8 * 3 - areas["void"])
    rows = sheets.opening_rows(facade, [floor], shown, {k: (k, "-") for k in ("car", "door", "hidden")})
    assert {r["id"]: r["recessed"] for r in rows} == {"car": False, "door": True}
    # With the same open area in the wall behind, one sees through to the back wall of the house.
    floor.openings[1:] = [{**floor.openings[0], "id": "through", "host_wall_segment_id": "room-side"}]
    through = _side("SOUTH", floor, None)[1]
    assert {f.source for f in through if f.finish == "recess"} == {"back"}


def test_equal_levels_share_one_mark_in_height_order() -> None:
    solved = {"eave_elevation_mm": 3444.0, "ridge_elevation_mm": 6261.0}
    trim = {"properties": {"edge_trim": {"fascia_drop_mm": 200.0}}}
    marks = sheets.level_marks([_floor(500.0)], [({"label": "R1", **trim}, solved),
                                                 ({"label": "R2", **trim}, {**solved, "ridge_elevation_mm": 3560.0})], 0.0)
    assert [(m["name"], m["level_mm"]) for m in marks] == [
        ("ดินอ้างอิง", 0), ("พื้นชั้น 1", 500), ("ท้องเชิงชาย R1, R2", 3244), ("ชายคา R1, R2", 3444), ("สัน R2", 3560),
        ("สัน R1", 6261)]


@pytest.mark.parametrize("scene", [_scene(), None])
def test_sheet_prints_numbers_levels_strings_and_missing_entry(scene: dict[str, Any] | None) -> None:
    floor = _floor()
    facade, shown = _side("SOUTH", floor, scene)
    rows = sheets.opening_rows(facade, [floor], shown, {"entry": ("D101", "D01"), "window": ("W101", "W01")})
    stream = io.BytesIO()
    page = pdf_canvas.Canvas(stream, pagesize=landscape(A3))
    source = GeneratorInput.__new__(GeneratorInput)
    source.spec_json = {"architecture_geometry": {"ancillary_geometry": {"structural_grids_v2": [
        {"axis_label": "A", "axis_direction": "X", "position_m": 0.0},
        {"axis_label": "B", "axis_direction": "X", "position_m": 8.0},
        {"axis_label": "1", "axis_direction": "Y", "position_m": 0.0}]}}}
    view = sheets.draw_material_view(
        page, source, [floor], facade, shown, rows, [], ground=sheets.ground_level(scene), scene=scene,
        frame=lambda _scale, panel: panel((40.0, 40.0, 697.0, 181.0)), grid_bubbles=lambda *_args: None)
    page.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as document:
        text = document[0].get_text()
        for word in ("D101", "W101", "M3", "M9", "M10", "+2.900", "ARCH-PLAST-EXT"):
            assert word in text, word
        assert ("ไม่มีข้อมูลทางเข้า" in text) == (scene is None)
        # A6 and X3 print this same draft ground, so the sheet must not claim that they differ.
        assert ("ดินร่าง -0.150 ม. ใช้ค่าเดียวกับ A6 และ X3" in text) == (scene is not None)
        assert "รูปตัดใช้" not in text
        assert all(span["size"] >= 2.5 * 72 / 25.4 for block in document[0].get_text("dict")["blocks"] if "lines" in block
                   for line in block["lines"] for span in line["spans"])
    assert view["strings_m"]["grid"] == [8.0] and view["grid"] == ["A", "B"]
    assert view["strings_m"]["floor_1"] == [1.0, 0.9, 2.1, 1.8, 2.2]
    assert view["strings_m"]["overall"] == [8.0]
    assert view["finish_tags"].keys() == view["visible_area_m2"].keys()
    assert box(*view["hull_mm"]).bounds[0] == 0


def test_a_terrace_guard_shows_its_frame_and_leaves_its_glass_clear() -> None:
    floor = _floor()
    floor.openings.append({"id": "deck", "host_wall_segment_id": "front", "room_id": "room", "properties": {},
                           "opening_type": "opening", "opening_subtype": "terrace_open_side", "width_mm": 1500.0,
                           "height_mm": 2400.0, "sill_height_mm": 0.0, "position_along_wall_mm": 6200.0})
    guard = {"kind": "terrace", "code": "GR-01", "source_id": "deck", "floor_id": "f1", "height_m": 1.1,
             "line_m": [[6.2, 0.0, 0.0], [7.7, 0.0, 0.0]], "post": {"side_mm": 50.0, "bays": 1}, "infill": {"kind": "glass"}}
    _facade, shown = _side("SOUTH", floor, None, geometry={"ancillary_geometry": {"guards_v2": [guard]}})
    frame = [face for face in shown if face.finish == "guard"]
    # Two posts, a top rail and a foot rail of 50 mm around one clear pane.
    assert {face.source for face in frame} == {"GR-01"}
    assert sheets.finish_areas(frame)["guard"] == pytest.approx(1.5 * 1.1 - 1.4 * 1.0 + 0.0, abs=0.03)
    assert not any(face.region.covers(box(6900, 400, 6910, 410)) for face in frame)
