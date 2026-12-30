"""Bathroom plan and wall elevations, checked on the real geometry of the four V1 houses."""
import io
import math
from copy import deepcopy
from dataclasses import replace
from itertools import pairwise
from types import SimpleNamespace

import fitz
import pytest
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas

from app.services.generators.ceiling_finish_model import SCHEMA as CEILING_SCHEMA
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.pipe_line_sheet import route_marks
from app.services.generators.wet_room_sheet import (
    WALL_VIEWS,
    draw_wet_room_elevations,
    draw_wet_room_plan,
    pipe_distances,
    room_notes,
    wet_room_views,
)
from app.services.sanitary_fixture_bodies import freeze_layout
from app.services.sanitary_route_design import declared_ports
from tests.helpers.text_overlap import covered_words
from tests.unit.test_sanitary_fixture_bodies import _geometry
from tests.unit.test_sanitary_wall_layout import DATA, HOUSES, RULE, _designed

# Read from the room and opening coordinates of the frozen houses: wall of the door and wall of the window.
WALLS = {
    "hip-left": {"Bathroom 1": "BD", "Bathroom 2": "BA", "Bathroom 3": "DA"},
    "hip-right": {"Bathroom 1": "DB", "Bathroom 2": "DA", "Bathroom 3": "BA"},
    "muji-left": {"Bathroom 1": "CA", "Bathroom 2": "CB"},
    "muji-right": {"Bathroom 1": "CA", "Bathroom 2": "CD"},
}


def _source(house, monkeypatch):
    sanitary, scene, model = _designed(house, RULE, monkeypatch)
    assert all(s.elevations_m for s in model.segments), model.source_notes
    run = DATA[house]["run_id"]
    sanitary = {**sanitary, "route_measurements": {"fixture_ports": declared_ports(model, scene)}}
    return SimpleNamespace(
        project_name="Test", project_code="T-1", design_run_id=run, spec_id=None,
        spec_json={"sanitary_layout": freeze_layout(sanitary["fixtures"], run), "architecture_geometry": _geometry(house)},
        calc_results={"sanitary": sanitary}, dxf_composition=None), model


def _named(house, views):
    names = {r["id"]: r["name"] for r in DATA[house]["rooms"]}
    return {names[v["room_id"]]: v for v in views}


@pytest.mark.parametrize("house", HOUSES)
def test_openings_stand_on_the_walls_of_the_plan(house, monkeypatch):
    views = _named(house, wet_room_views(*_source(house, monkeypatch)))
    assert views.keys() == WALLS[house].keys()
    for name, sides in WALLS[house].items():
        found = {o["kind"]: o for o in views[name]["openings"]}
        assert len(views[name]["openings"]) == 2, name
        assert found["door"]["side"] + found["window"]["side"] == sides, name
        assert (found["door"]["bottom_m"], found["door"]["top_m"]) == (0.0, 2.0)
        assert (found["window"]["bottom_m"], found["window"]["top_m"]) == pytest.approx((1.5, 2.1))
        assert found["door"]["t1"] - found["door"]["t0"] == pytest.approx(0.9)
        assert len(found["door"]["sweep_m"]) > 3 and found["window"]["sweep_m"] is None
        assert views[name]["findings"] == [], name


def test_a_side_wall_is_measured_from_the_left_of_a_person_who_faces_it(monkeypatch):
    # Bathroom 1 of the left house: finished back face y 13.825 m, door from y 12.375 to 13.275 m on the right wall.
    door, = (o for o in _named("hip-left", wet_room_views(*_source("hip-left", monkeypatch)))["Bathroom 1"]["openings"]
             if o["kind"] == "door")
    assert (door["t0"], door["t1"]) == pytest.approx((0.55, 1.45))
    # In the mirrored house the same door is on the left wall, so its near edge is the other one.
    door, = (o for o in _named("hip-right", wet_room_views(*_source("hip-right", monkeypatch)))["Bathroom 1"]["openings"]
             if o["kind"] == "door")
    view = _named("hip-right", wet_room_views(*_source("hip-right", monkeypatch)))["Bathroom 1"]
    depth = view["clear_m"][3] - view["clear_m"][1]
    assert (door["t0"], door["t1"]) == pytest.approx((depth - 1.45, depth - 0.55))


@pytest.mark.parametrize("model", ["hip", "muji"])
def test_fixtures_face_the_room_and_mirror_between_hands(model, monkeypatch):
    left, right = (_named(f"{model}-{hand}", wet_room_views(*_source(f"{model}-{hand}", monkeypatch)))
                   for hand in ("left", "right"))
    for name, room in left.items():
        other = {r["kind"]: r for r in right[name]["fixtures"]}
        for row in room["fixtures"]:
            twin = other[row["kind"]]
            if row["kind"] in ("water_closet", "lavatory"):
                assert row["side"] == twin["side"] == "A"
                assert room["clear_m"][3] - row["body_m"][3] <= 0.021  # The back stands at the finished wall.
            a, b = ((r["body_m"][0] + r["body_m"][2]) / 2 - v["clear_m"][0] for r, v in ((row, room), (twin, right[name])))
            assert a + b == pytest.approx(room["clear_m"][2] - room["clear_m"][0], abs=2e-3), (name, row["tag"])


@pytest.mark.parametrize("house", HOUSES)
def test_each_connection_is_met_by_its_own_pipe_at_its_height(house, monkeypatch):
    source, model = _source(house, monkeypatch)
    floors = {s["floor_number"]: s["elevation_m"] for s in DATA[house]["scene"]["storeys"]}
    pipes = {s.display_id: s for s in model.segments}
    heights = {"lavatory": 550, "shower": 1000}
    seen = 0
    for room in wet_room_views(source, model):
        assert {p["system"] for p in room["ports"]} == {"supply_cold", "drainage"}
        for port in room["ports"]:
            pipe = pipes[port["pipe"]]
            assert port["joined"] and pipe.fixture_id == port["fixture_id"]
            end = -1 if port["system"] == "supply_cold" else 0
            z = floors[room["floor_number"]] + port["above_floor_mm"] / 1000
            assert math.dist((*pipe.points[end], pipe.elevations_m[end]), (port["x_m"], port["y_m"], z)) <= 1e-3
            if port["system"] == "drainage":
                assert port["above_floor_mm"] == 0 and pipe.system_class in ("drain", "soil")
            elif port["kind"] in heights:
                assert port["above_floor_mm"] == heights[port["kind"]] and pipe.system_class == "supply"
            seen += 1
    assert seen == 7 * len(WALLS[house])  # Two each for toilet, basin and shower, and one floor drain.


def test_a_displaced_pipe_and_a_blocked_opening_are_named(monkeypatch):
    source, model = _source("hip-left", monkeypatch)
    room = wet_room_views(source, model)[0]
    port = next(p for p in room["ports"] if p["kind"] == "lavatory" and p["system"] == "supply_cold")
    moved = replace(model, segments=[
        replace(s, elevations_m=[*s.elevations_m[:-1], s.elevations_m[-1] + 0.05]) if s.display_id == port["pipe"] else s
        for s in model.segments])
    found = wet_room_views(source, moved)[0]["findings"]
    assert len(found) == 1 and port["tag"] in found[0]
    # A low window behind the basin, and a door over the shower mixer.
    broken = deepcopy(source)
    geometry = broken.spec_json["architecture_geometry"]
    wall = next(w for w in geometry["walls"] if w["room_id"] == room["room_id"]
                and w["start_y_m"] == w["end_y_m"] == max(v["y_m"] for v in geometry["boundaries"]
                                                          if v["room_id"] == room["room_id"]))
    basin = next(r for r in room["fixtures"] if r["kind"] == "lavatory")
    centre = (basin["body_m"][0] + basin["body_m"][2]) / 2
    geometry["openings"].append({
        "id": "low", "room_id": room["room_id"], "floor_id": wall["floor_id"], "wall_segment_id": wall["id"],
        "opening_type": "window", "opening_subtype": "fixed", "width_m": 0.4, "height_m": 0.6, "sill_height_m": 0.5,
        "position_along_wall_m": abs(centre - wall["start_x_m"]) - 0.2, "swing_side": None, "swing_direction": None})
    found = " ".join(wet_room_views(broken, model)[0]["findings"])
    assert found.count(basin["tag"]) == 2  # Its body covers the window and its cold connection falls inside it.


def test_a_run_without_the_frozen_records_gets_no_new_sheet(monkeypatch):
    source, model = _source("muji-left", monkeypatch)
    old = deepcopy(source)
    del old.spec_json["sanitary_layout"]
    assert wet_room_views(old, model) == []
    old = deepcopy(source)
    del old.calc_results["sanitary"]["route_measurements"]["fixture_ports"]
    assert wet_room_views(old, model) == []


def test_the_wet_area_is_compared_with_the_floor_drain_and_the_door(monkeypatch):
    source, model = _source("hip-left", monkeypatch)
    room = wet_room_views(source, model)[0]
    shower = next(r for r in room["fixtures"] if r["kind"] == "shower")
    drain = next(r for r in room["fixtures"] if r["kind"] == "floor_drain")
    door = next(o for o in room["openings"] if o["kind"] == "door")
    x0, y0, x1, y1 = shower["body_m"]
    drain.update(x_m=(x0 + x1) / 2, y_m=(y0 + y1) / 2)
    door["sweep_m"] = [(x1 + .1, y0), (x1 + .9, y0), (x1 + .9, y1)]
    notes = " ".join(room_notes(room))
    assert f"{drain['tag']} อยู่ในพื้นที่อาบน้ำ" in notes and "วงสวิงประตูทับ" not in notes
    drain.update(x_m=x1 + .25)
    door["sweep_m"] = [(x1 - .1, y0), (x1 + .9, y0), (x1 + .9, y1)]
    notes = " ".join(room_notes(room))
    assert f"{drain['tag']} อยู่นอกพื้นที่อาบน้ำ 250 มม." in notes and "วงสวิงประตูทับ" in notes


def _with_ceiling(source, room_id):
    geometry = source.spec_json["architecture_geometry"]
    geometry["spec_id"] = "22222222-2222-4222-8222-222222222222"
    floor = next(r["floor_id"] for r in geometry["rooms"] if r["id"] == room_id)
    source.spec_json["architecture"] = {"ceiling_finishes": [{
        "schema": CEILING_SCHEMA, "finish_id": "33333333-3333-4333-8333-333333333333", "room_id": room_id, "floor_id": floor,
        "height_above_floor_mm": 2450.0, "material_ref": "GYPSUM", "source_status": "preliminary",
        "source_ref": {"source_id": geometry["spec_id"], "source_path": "architecture.ceiling_finishes"},
        "pattern": {"kind": "plain"}}]}


def test_the_ceiling_comes_from_the_finish_of_the_room(monkeypatch):
    source, model = _source("muji-left", monkeypatch)
    bare = wet_room_views(source, model)[0]
    assert bare["ceiling_m"] is None and any("ฝ้า" in note for note in room_notes(bare))
    _with_ceiling(source, bare["room_id"])
    room, other = wet_room_views(source, model)
    x0, y0, x1, y1 = room["clear_m"]
    for side, size in (("A", x1 - x0), ("B", y1 - y0), ("C", x1 - x0), ("D", y1 - y0)):
        (start, end, height), = room["ceiling_m"][side]
        assert (start, end, height) == pytest.approx((0, size, 2.45))
    assert other["ceiling_m"] is None


def _with_devices(source, model):
    """One device of each kind in every bathroom: three on the back wall and the heater on the front wall."""
    devices = []
    for index, room in enumerate(wet_room_views(source, model), 1):
        x0, y0, x1, y1 = room["clear_m"]
        for kind, code, x, y, height, normal in (
                ("switch", "SW", x0 + 0.5, y1 + 0.01, 1.2, [0.0, -1.0]),
                ("receptacle", "R", x0 + 0.8, y1 + 0.01, 1.2, [0.0, -1.0]),
                ("ventilation_fan", "EF", x0 + 0.5, y1 + 0.01, 2.1, [0.0, -1.0]),
                ("water_heater", "WH", x1 - 0.4, y0 + 0.05, 1.6, None),
                ("light", "L", (x0 + x1) / 2, (y0 + y1) / 2, 2.6, None)):
            devices.append({"id": f"{code}{index}", "label": f"{code}-C-{index:02d}-1", "type": kind, "room_id": room["room_id"],
                            "x_m": x, "y_m": y, "mounting_height_m": height, "inward_normal_xy": normal})
    source.calc_results["electrical"] = {"coordination_devices": devices}
    source.calc_results["sanitary"]["route_measurements"].update(printed_marks=route_marks(model), wall_views=WALL_VIEWS)


def _printed_walls(source, rooms, size=A3):
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=size)
    scales = []
    for index, room in enumerate(rooms, 1):
        scales.append(draw_wet_room_elevations(
            PipeLayoutGenerator(), c, *size, source, room, {"audit_tag": "audit"}, True, sheet_number=index))
        c.showPage()
    c.save()
    return fitz.open(stream=buffer.getvalue(), filetype="pdf"), scales


@pytest.mark.parametrize("house", HOUSES)
def test_a_new_run_shows_devices_and_pipes_on_the_walls(house, monkeypatch):
    source, model = _source(house, monkeypatch)
    before = wet_room_views(source, model)
    assert not any({"devices", "pipes"} & room.keys() for room in before)  # An earlier Run keeps its sheet.
    _with_devices(source, model)
    rooms = wet_room_views(source, model)
    marks = route_marks(model)
    for size in (A3, landscape(A3)):
        pdf, scales = _printed_walls(source, rooms, size)
        with pdf:
            for page, room, scale in zip(pdf, rooms, scales, strict=True):
                text = " ".join(page.get_text().split())
                assert [(d["type"], d["side"]) for d in room["devices"]] == [
                    ("ventilation_fan", "A"), ("receptacle", "A"), ("switch", "A"), ("water_heater", "C")]
                for device in room["devices"]:
                    assert f"{device['label']} +{device['height_m'] * 1000:.0f}" in text
                assert "L-C-" not in text
                # Read from the route model, not from the collected rows.
                x0, y0, x1, y1 = room["clear_m"]
                upright = {
                    marks[s.segment_id] for s in model.segments for (a, za), (b, zb) in pairwise(zip(s.points, s.elevations_m, strict=True))
                    if math.dist(a, b) < 0.002 and x0 < a[0] < x1 and y0 < a[1] < y1
                    and min(max(za, zb), room["level_m"] + 2) - max(min(za, zb), room["level_m"]) > 0.1}
                assert upright and all(mark in text for mark in upright), upright
                assert not covered_words([page])
                unit = 72 / 25.4 / scale
                boxes = [d["rect"] for d in page.get_drawings()]

                def faces(wide, tall, boxes=boxes, unit=unit):
                    return [b for b in boxes if abs(b.width - wide * unit) < 0.2 and abs(b.height - tall * unit) < 0.2]

                fan, plates = faces(300, 240)[0], faces(120, 120)
                assert len(plates) == 2
                above, = (p for p in plates if abs(p.x0 + p.x1 - fan.x0 - fan.x1) < 0.4)
                assert (above.y0 + above.y1 - fan.y0 - fan.y1) / 2 == pytest.approx(900 * unit, abs=0.3)


def test_the_wall_sheet_states_how_far_a_pipe_stands_in_front_of_a_device(monkeypatch):
    source, model = _source("hip-left", monkeypatch)
    _with_devices(source, model)
    room = wet_room_views(source, model)[0]
    fan = next(d for d in room["devices"] if d["type"] == "ventilation_fan")
    pipe = {"mark": "L02-CW-99", "system": "supply_cold", "side": "A", "upright": False, "outside_m": 0.026, "hidden": False,
            "line_m": (0.1, fan["height_m"], 1.2, fan["height_m"]), "out_m": (0.34, 0.34)}
    room["pipes"] = [*room["pipes"], pipe, {**pipe, "mark": "L02-CW-98", "line_m": (0.1, 2.4, 1.2, 2.4), "out_m": (0.05, 0.3)}]
    rows = pipe_distances(room)["A"]
    assert f"L02-CW-99 340 (อยู่หน้า {fan['label']})" in rows and "L02-CW-98 50-300" in rows
    pdf, _ = _printed_walls(source, [room])
    with pdf:
        text = " ".join(pdf[0].get_text().split())
        assert not covered_words([pdf[0]])
    assert "ระยะแกนท่อจากผิวผนังสำเร็จ" in text and "L02-CW-99 340" in text
    # A Run issued before this text keeps the sheet it was issued with.
    source.calc_results["sanitary"]["route_measurements"]["wall_views"] = "devices-pipes/1"
    pdf, _ = _printed_walls(source, wet_room_views(source, model))
    with pdf:
        assert "ระยะแกนท่อจากผิวผนังสำเร็จ" not in " ".join(page.get_text() for page in pdf)


def test_a_device_without_a_height_is_named_and_the_upper_stack_is_on_the_wall(monkeypatch):
    source, model = _source("hip-left", monkeypatch)
    _with_devices(source, model)
    source.calc_results["electrical"]["coordination_devices"][0]["mounting_height_m"] = None
    room = wet_room_views(source, model)[0]
    assert room["findings"] == ["SW-C-01-1 ขาดระดับติดตั้ง"]
    pdf, _ = _printed_walls(source, [room])
    with pdf:
        text = " ".join(pdf[0].get_text().split())
    assert "SW-C-01-1" not in text and "R-C-01-1 +1200" in text
    # The stack from the upper floor stands in this room and keeps its real place on the side wall.
    stack = [p for p in room["pipes"] if p["mark"] == "R01-02-DR-01" and p["upright"]]
    assert {p["side"] for p in stack} == {"D"}
    for pipe in stack:
        t0, low, t1, high = pipe["line_m"]
        assert (t0, min(low, high), max(low, high)) == pytest.approx((t1, 0, room["top_m"]), abs=2e-3)


@pytest.mark.parametrize("size", [A3, landscape(A3)])
@pytest.mark.parametrize("house", HOUSES)
def test_both_sheets_print_to_scale_with_every_code(house, size, monkeypatch):
    source, model = _source(house, monkeypatch)
    _with_ceiling(source, wet_room_views(source, model)[0]["room_id"])
    rooms = wet_room_views(source, model)
    generator, header, buffer, scales = PipeLayoutGenerator(), {"audit_tag": "audit"}, io.BytesIO(), []
    c = canvas.Canvas(buffer, pagesize=size)
    for index, room in enumerate(rooms):
        scales.append(draw_wet_room_plan(generator, c, *size, source, room, header, True, sheet_number=2 * index + 1))
        c.showPage()
        scales.append(draw_wet_room_elevations(generator, c, *size, source, room, header, True, sheet_number=2 * index + 2))
        c.showPage()
    c.save()
    with fitz.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        assert len(pdf) == 2 * len(rooms)
        for index, room in enumerate(rooms):
            plan, walls = pdf[2 * index], pdf[2 * index + 1]
            texts = [" ".join(page.get_text().split()) for page in (plan, walls)]
            for row in room["fixtures"]:
                assert row["tag"] in texts[0]
                assert (row["tag"] in texts[1]) is (row["kind"] != "floor_drain")
            for port in room["ports"]:
                assert texts[0].count(port["pipe"]) >= 2  # In the plan and in the table.
                if port["system"] == "supply_cold":
                    assert f"{port['pipe']} +{port['above_floor_mm']:.0f}" in texts[1]
            assert f"SCALE 1:{scales[2 * index]}" in texts[0] and f"SCALE 1:{scales[2 * index + 1]}" in texts[1]
            # The toilet tank is 374 mm wide and reaches 730 mm. Measure its printed outline.
            for page, scale, height in ((plan, scales[2 * index], 190), (walls, scales[2 * index + 1], 730)):
                unit = 72 / 25.4 / scale
                boxes = [d["rect"] for d in page.get_drawings()]
                assert any(abs(b.width - 374 * unit) < 0.2 and abs(b.height - height * unit) < 0.2 for b in boxes)
                assert all(page.rect.contains(fitz.Rect(word[:4])) for word in page.get_text("words"))
