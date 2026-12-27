"""Lighting plan names and tags stay in their own room, and their leaders keep off walls and doors."""
import asyncio
import io
from types import SimpleNamespace

import pytest
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas
from shapely.geometry import Polygon, box

from app.services.generators.lighting_rcp_generator import (
    LightingRCPGenerator,
    RCPLayoutCapacityError,
    _draw_zone_sheets,
    _font,
    _paper_font_size,
    _room_captions,
    _leader_crossings,
    _leader_is_clear,
    _RoomCaption,
    _SheetCanvas,
    paper_size_pt,
)

HALL = (50., 80., 110., 84.)
BELOW, ABOVE = (50., 30., 110., 80.), (50., 84., 110., 120.)


def outline(room):
    left, bottom, right, top = (value * mm for value in room)
    return [(left, bottom), (right, bottom), (right, top), (left, top)]


def place(others, page=(0., 0., 200., 150.)):
    """Return the box of the name and its leader, in millimetres."""
    occupied, segments = [], []
    walls = [(a, b) for room in (HALL, BELOW, ABOVE)
             for a, b in zip(outline(room), outline(room)[1:] + outline(room)[:1])]
    LightingRCPGenerator()._draw_plan_label(
        Canvas(io.BytesIO()), lines=["Hallway Floor 1"], anchor=(80 * mm, 82 * mm),
        allowed=tuple(value * mm for value in page), height_mm=2.65, occupied=occupied, segments=segments,
        room_label=True, room_label_leader=True, wall_segments=walls, other_rooms=others,
    )
    (name,) = occupied
    return [value / mm for value in name], segments


def inside(name, room):
    return name[0] < room[2] and room[0] < name[2] and name[1] < room[3] and room[1] < name[3]


def test_a_name_that_does_not_fit_goes_outside_the_other_rooms():
    crowded, _ = place(None)
    assert inside(crowded, BELOW) or inside(crowded, ABOVE)
    name, leader = place([outline(BELOW), outline(ABOVE)])
    assert not inside(name, BELOW) and not inside(name, ABOVE)
    assert leader[0][0] == (80 * mm, 82 * mm)


def test_a_page_without_free_space_still_prints_the_name():
    page = (50., 30., 110., 120.)
    name, leader = place([outline(BELOW), outline(ABOVE)], page)
    assert page[0] <= name[0] and name[2] <= page[2] and leader


def points(*values):
    return tuple(tuple(value * mm for value in value_pair) for value_pair in values)


def test_a_leader_counts_walls_and_doors_only_outside_its_own_symbol():
    route = [points((0, 0), (20, 0)), points((20, 0), (20, 10))]
    near, far, second = points((2, -5), (2, 5)), points((12, -5), (12, 5)), points((15, 5), (25, 5))
    assert _leader_crossings(route, [near, far, second]) == 3
    assert _leader_crossings(route, [near, far, second], clear=3.2 * mm) == 2
    assert _leader_crossings(route, [points((0, 20), (20, 20))]) == 0


def test_a_tag_moves_within_its_room_before_its_leader_crosses_a_door():
    room = tuple(value * mm for value in (0, 0, 40, 30))
    # The nearest place is to the right, behind a door leaf that ends below the top of the room.
    door = [points((14, 0), (14, 22))]
    common = dict(lines=["S1"], anchor=points((8, 15))[0], allowed=room, height_mm=2.65,
                  occupied=[tuple(value * mm for value in (0, 0, 11.2, 30))], segments=[],
                  label_obstacles=door)
    writer = LightingRCPGenerator()
    crossed = writer._draw_plan_label(Canvas(io.BytesIO()), **{**common, "occupied": [*common["occupied"]],
                                                               "segments": []})
    assert _leader_crossings(crossed.leader, door) == 1
    clear = writer._draw_plan_label(Canvas(io.BytesIO()), **common, leader_barriers=door,
                                    fallback_allowed=tuple(value * mm for value in (-50, -50, 90, 80)))
    assert clear.crossings == 0 and _leader_crossings(clear.leader, door) == 0
    assert room[0] <= clear.bounds[0] and clear.bounds[2] <= room[2]
    assert room[1] <= clear.bounds[1] and clear.bounds[3] <= room[3]


def test_a_crowded_hall_uses_a_key_instead_of_a_long_leader():
    hall = tuple(value * mm for value in (0, 0, 60, 9))
    # Doors leave one 11 mm gap. No spelling of the name fits it.
    taken = [tuple(value * mm for value in area) for area in ((0, 0, 24, 9), (35, 0, 60, 9))]
    captions = _room_captions("Hallway Floor 1", None, "R1", 3.55, 2.65)
    plan = LightingRCPGenerator()._plan_room_caption(
        captions, anchor=points((30, 4.5))[0], allowed=hall, occupied=taken, segments=[],
        door_lines=[], wall_lines=[], tags=[], tag_height_mm=2.65)
    assert plan is not None
    caption, label, _ = plan
    assert caption.is_key and label.lines == ("R1",) and not label.leader
    assert hall[0] <= label.bounds[0] and label.bounds[2] <= hall[2]


def test_the_printed_leader_reader_finds_an_added_wall_crossing():
    import pymupdf

    from tests.helpers.report_rcp_pdf import plan_leaders, room_outline_paths
    from tests.unit.test_lighting_rcp_source_parity import _two_floor_input

    result = asyncio.run(LightingRCPGenerator().generate(_two_floor_input()))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        for page, record in zip(document, result.metadata["pages"]):
            leaders = plan_leaders(page)
            assert len(leaders) == len(record["device_ids"]) == 2
            assert not any(row["walls"] or row["doors"] for row in leaders) and record["leader_crossings"] == []
        page = document[0]
        room = room_outline_paths(page)[0]["rect"]
        inside, outside = room.tl + (40, 40), room.tl + (-20, 40)
        page.draw_line(inside, outside, color=(.25, .25, .25), width=.4)
        page.draw_circle(inside, 1, color=None, fill=(.25, .25, .25))
        with pymupdf.open(stream=document.tobytes(), filetype="pdf") as changed:
            assert [row["walls"] for row in plan_leaders(changed[0])] == [0, 0, 1]


L_ROOM = [tuple(value * mm for value in point)
          for point in ((0, 0), (60, 0), (60, 12), (12, 12), (12, 60), (0, 60))]
L_BOX = tuple(value * mm for value in (0, 0, 60, 60))


def in_l_room(bounds):
    return Polygon(L_ROOM).covers(box(*bounds))


def test_a_name_and_its_key_stay_out_of_the_notch_of_an_l_shaped_room():
    writer = LightingRCPGenerator()
    name = _RoomCaption(["Living Room"], 2.65, fine=True)
    key = _RoomCaption(["R1"], 2.65, is_key=True, fine=True)
    # The horizontal arm is full, so the name does not fit. The key fits the other arm.
    full_arm = [tuple(value * mm for value in (12, 0, 60, 12))]
    for occupied, expected in (([], name), (full_arm, key)):
        common = dict(anchor=points((30, 30))[0], allowed=L_BOX, occupied=occupied, segments=[],
                      door_lines=[], wall_lines=[], tags=[], tag_height_mm=2.65)
        _, boxed, _ = writer._plan_room_caption([name, key], **common)
        assert not in_l_room(boxed.bounds)
        caption, label, _ = writer._plan_room_caption([name, key], **common, room=L_ROOM)
        assert caption is expected and in_l_room(label.bounds)


def test_a_device_tag_stays_out_of_the_notch_of_an_l_shaped_room():
    common = dict(lines=["L1"], anchor=points((6, 45))[0], allowed=L_BOX, height_mm=2.65)
    writer = LightingRCPGenerator()
    boxed = writer._draw_plan_label(Canvas(io.BytesIO()), **common, occupied=[], segments=[])
    assert not in_l_room(boxed.bounds)
    tag = writer._draw_plan_label(Canvas(io.BytesIO()), **common, occupied=[], segments=[], room=L_ROOM)
    assert in_l_room(tag.bounds)


def test_a_leader_without_a_symbol_counts_a_wall_next_to_its_target():
    wall = [points((10, -100), (10, 100))]
    common = dict(lines=["LIGHTING NEEDS DATA"], anchor=points((8, 15))[0], height_mm=2.65,
                  allowed=tuple(value * mm for value in (14, 0, 70, 30)), leader_barriers=wall)
    writer = LightingRCPGenerator()
    for symbol, crossings in ((True, 0), (False, 1)):
        label = writer._draw_plan_label(Canvas(io.BytesIO()), **common, occupied=[], segments=[], symbol=symbol)
        assert label.crossings == crossings


def add_leader(page, target, end):
    page.draw_line(target, end, color=(.25, .25, .25), width=.4)
    page.draw_circle(target, 1, color=None, fill=(.25, .25, .25))


def test_the_printed_leader_reader_finds_an_added_door_arc_crossing():
    import pymupdf

    from tests.helpers.report_rcp_pdf import door_ink, plan_leaders
    from tests.unit.test_lighting_rcp_source_parity import _two_floor_input

    source = _two_floor_input()
    floor = source.dxf_composition.floors[0]
    floor.wall_segments.append({"id": "wall-1", "start_x_mm": 0., "start_y_mm": 0., "end_x_mm": 6000.,
                                "end_y_mm": 0., "thickness_mm": 100., "height_mm": 2800.})
    floor.openings.append({"id": "door-1", "opening_type": "door", "opening_subtype": "single_swing",
                           "host_wall_segment_id": "wall-1", "position_along_wall_mm": 3000., "width_mm": 900.,
                           "height_mm": 2000., "sill_height_mm": 0., "swing_side": "left",
                           "swing_direction": "inward"})
    result = asyncio.run(LightingRCPGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        assert [tuple(map(len, door_ink(page))) for page in document] == [(1, 1), (0, 0)]
        page = document[0]
        before = plan_leaders(page)
        assert before and not any(row["walls"] or row["doors"] for row in before)
        (_, (arc,)) = door_ink(page)
        (x0, y0), (x1, y1) = arc.coords[0], arc.coords[-1]
        chord = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5
        across = (-(y1 - y0) / chord * 6, (x1 - x0) / chord * 6)
        middle = arc.interpolate(.5, normalized=True)
        add_leader(page, (middle.x - across[0], middle.y - across[1]), (middle.x + across[0], middle.y + across[1]))
        with pymupdf.open(stream=document.tobytes(), filetype="pdf") as changed:
            *same, added = plan_leaders(changed[0])
    assert same == before and (added["walls"], added["doors"], added["symbol"]) == (0, 1, False)


def test_an_l_shaped_room_without_lamps_prints_every_label_in_the_room():
    import pymupdf

    from tests.helpers.report_rcp_pdf import POINTS_PER_MM, _outline, plan_leaders, room_outline_paths
    from tests.unit.test_lighting_rcp_source_parity import _input

    source = _input(light_count=0)
    room_id = source.rooms[0]["id"]
    # The mean of the corners stands in the notch.
    source.spec_json["room_boundary_vertices"] = [
        {"room_id": room_id, "vertex_order": index, "x_m": x, "y_m": y}
        for index, (x, y) in enumerate(((0, 0), (6, 0), (6, 1.5), (1.5, 1.5), (1.5, 4), (0, 4)))]
    result = asyncio.run(LightingRCPGenerator().generate(source))
    assert result.metadata["pages"][0]["leader_crossings"] == []
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        room = _outline(room_outline_paths(page)[0])
        words = {word[4]: box(*word[:4]) for word in page.get_text("words")
                 if box(*room.bounds).contains(box(*word[:4]).centroid)}
        assert {"Living", "LIGHTING", "NEEDS", "DATA", "S1"} <= words.keys()
        assert all(room.buffer(.5 * POINTS_PER_MM).covers(area) for area in words.values())
        leaders = plan_leaders(page)
        assert sorted(row["symbol"] for row in leaders) == [False, True]
        assert not any(row["walls"] or row["doors"] for row in leaders)
        # The start of a leader without a symbol must not hide a wall 2 mm away.
        left, bottom, _, top = room.bounds
        y = (bottom + top) / 2
        add_leader(page, (left + 2 * POINTS_PER_MM, y), (left - 3 * POINTS_PER_MM, y))
        with pymupdf.open(stream=document.tobytes(), filetype="pdf") as changed:
            assert plan_leaders(changed[0])[-1]["walls"] == 1


def area_mm(*values):
    return tuple(value * mm for value in values)


@pytest.mark.parametrize("name,expected", [
    ("Utility Room", ("Utility", "Room")),
    ("Hallway Floor 1", ("Hallway", "Floor 1")),
])
def test_a_gap_between_symbols_keeps_the_full_size_printed_room_name(name, expected):
    import pymupdf

    writer = LightingRCPGenerator()
    font = _font(bold=True)
    size = _paper_font_size(font, 3.55)
    # The room itself fits a single line, but the gap between symbols only fits two.
    width = max(pdfmetrics.stringWidth(line, font, size) for line in expected)
    half_gap = width / 2 + 4 * mm
    left, right = 50 * mm - half_gap, 50 * mm + half_gap
    taken = [(0, 0, left, 40 * mm), (right, 0, 100 * mm, 40 * mm)]
    caption, label, _ = writer._plan_room_caption(
        _room_captions(name, "CLG 2.60m · CF1", "R1", 3.55, 2.65),
        anchor=(50 * mm, 20 * mm), allowed=area_mm(0, 0, 100, 40), occupied=taken,
        segments=[], door_lines=[], wall_lines=[], tags=[], tag_height_mm=2.65,
    )
    assert not caption.is_key and not caption.shows_finish and not label.leader
    assert label.lines == expected and left + 2 * mm <= label.bounds[0] < label.bounds[2] <= right - 2 * mm
    data = io.BytesIO()
    canvas = Canvas(data, pagesize=(100 * mm, 40 * mm))
    writer._draw_placed_label(canvas, label)
    canvas.showPage()
    canvas.save()
    with pymupdf.open(stream=data.getvalue(), filetype="pdf") as doc:
        spans = [span for block in doc[0].get_text("dict")["blocks"]
                 for line in block["lines"] for span in line["spans"]]
        assert tuple(span["text"].strip() for span in spans) == expected
        assert all(span["size"] == pytest.approx(size, abs=0.01) for span in spans)
        assert all(left < span["bbox"][0] < span["bbox"][2] < right for span in spans)
        assert spans[0]["bbox"][3] < spans[1]["bbox"][1]


def test_a_tag_goes_around_a_door_leaf_that_every_one_bend_leader_crosses():
    hall, leaf = area_mm(0, 0, 60, 12), [points((25, 3.5), (25, 12))]
    # The left end of the hall is full, and the lamp stands between it and the open door leaf.
    taken = [area_mm(0, 0, 14, 12), area_mm(16.8, 2.8, 23.2, 9.2)]
    writer = LightingRCPGenerator()
    search = dict(lines=["L4"], anchor=points((20, 6))[0], allowed=hall, height_mm=2.65, segments=[],
                  label_obstacles=leaf, leader_barriers=leaf, clear_only=True, fine=True)
    assert writer._find_plan_label(**search, occupied=taken) is None
    label = writer._draw_plan_label(
        Canvas(io.BytesIO()), lines=["L4"], anchor=points((20, 6))[0], allowed=hall, height_mm=2.65,
        occupied=[*taken], segments=[], label_obstacles=leaf, leader_barriers=leaf,
        fallback_allowed=area_mm(-50, -50, 110, 60))
    assert label.crossings == 0 and _leader_is_clear(label.leader, leaf, 3.2 * mm)
    # The tag stays in the hall, on the far side of the leaf.
    assert 25 * mm < label.bounds[0] and label.bounds[2] <= hall[2]
    assert hall[1] <= label.bounds[1] and label.bounds[3] <= hall[3]


def test_the_tag_with_one_free_place_is_placed_before_its_neighbour():
    hall = area_mm(0, 0, 64, 8)
    # L2 has only the gap between the lamps. L1 finds that gap first, but also has room on its left.
    lamps = {"L1": (40, 4), "L2": (60, 4)}
    symbols = [area_mm(x - 3.2, y - 3.2, x + 3.2, y + 3.2) for x, y in lamps.values()]
    _, name, tags = LightingRCPGenerator()._plan_room_caption(
        [_RoomCaption(["R1"], 2.65, is_key=True, fine=True)], anchor=points((10, 4))[0], allowed=hall,
        occupied=symbols, segments=[], door_lines=[], wall_lines=[],
        tags=[(tag, points(point)[0], False) for tag, point in lamps.items()], tag_height_mm=2.65)
    assert tags.keys() == lamps.keys()
    assert tags["L1"].bounds[2] < 40 * mm < tags["L2"].bounds[0] and tags["L2"].bounds[2] < 60 * mm
    boxes = [box(*label.bounds) for label in (name, *tags.values())]
    assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])


@pytest.mark.parametrize(("portrait_scale", "issued"), [(75, ("A3", "portrait")), (100, ("A2", "landscape"))])
def test_a_readable_a3_plan_is_issued_before_a_larger_sheet(monkeypatch, portrait_scale, issued):
    from app.services.generators.base import GeneratorResult
    from tests.unit.test_lighting_rcp_source_parity import _input

    async def draw(self, input_data, sheet_size, page_size, *, furniture_by_floor=None):
        orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
        if (sheet_size, orientation) == ("A3", "landscape"):
            raise RCPLayoutCapacityError("schedule is full")
        scale = portrait_scale if sheet_size == "A3" else 50
        return GeneratorResult("E3", "", "pdf", b"", 0, {
            "sheet": (sheet_size, orientation), "pages": [{"drawing_scale": scale}]})

    monkeypatch.setattr(LightingRCPGenerator, "_generate_on_sheet", draw)
    result = asyncio.run(LightingRCPGenerator().generate(_input(light_count=1, width_m=10.35, length_m=10.85)))
    assert result.metadata["sheet"] == issued
    assert result.metadata["skipped_sheets"] == ["A3-landscape: schedule is full"]


def test_an_a3_portrait_plan_keeps_a_house_of_ten_by_eleven_metres_at_1_to_75():
    from tests.unit.test_lighting_rcp_source_parity import _input

    result = asyncio.run(LightingRCPGenerator()._generate_on_sheet(
        _input(light_count=1, width_m=10.35, length_m=10.85), "A3", paper_size_pt("A3", "portrait")))
    assert [page["drawing_scale"] for page in result.metadata["pages"]] == [75]


def test_the_a3_register_of_an_issued_plan_runs_on_without_losing_a_room():
    import pymupdf

    rooms = [{"id": f"room-{n:02d}", "name": f"Room {n:03d}"} for n in range(120)]
    lighting = {
        "profiles": [{"code": "P1", "model": "Lamp DN065C", "flux_lm": 1000, "beam_deg": 100}],
        "zones": [{"zone_id": room["id"], "reference_code": "P1", "device_ids": ["lamp"], "mean_lux": 100.,
                   "target_lux": 100., "status": "MET"} for room in rooms],
        "below_target": [], "unlit_zones": [],
    }
    stream, size = io.BytesIO(), paper_size_pt("A3", "portrait")
    canvas = Canvas(stream, pagesize=size)

    def draw(**options):
        LightingRCPGenerator()._draw_ceiling_material_register(
            canvas, size, {"CUSTOM": "CF1"}, "QA-RUN-ON", views=[SimpleNamespace(floor_number=1, rooms=rooms)],
            lighting=lighting, **options)

    draw(run_on=True)
    canvas.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as document:
        pages = [text for page in document if (text := page.get_text()).strip()]
    assert len(pages) > 1 and all("(CONTINUED)" in text and "Direct floor light" in text for text in pages[1:])
    assert all(sum(text.count(room["name"]) for text in pages) == 1 for room in rooms)


@pytest.mark.parametrize(("recess_mm", "orientation", "unnamed"), [
    (900, "portrait", []), (500, "landscape", []), (250, "portrait", [2])])
def test_the_zone_sheet_turns_only_when_that_names_a_narrow_zone(recess_mm, orientation, unnamed):
    import pymupdf

    # The house takes 1:100 on portrait A3 and 1:75 on landscape A3. The recess is in front of its one room.
    shapes = {"room": box(0, recess_mm, 10600, 9000), "void": box(3000, 0, 7000, recess_mm)}
    zones = [{"id": kind, "name": kind, "number": number, "kind": kind, "tag": "-", "shape": shape, "drops": [],
              "lamps": [], "height_mm": None, "level_mm": None, "bill_m2": None, "clear_m2": shape.area / 1e6}
             for number, (kind, shape) in enumerate((("slab", shapes["room"]), ("void", shapes["void"])), 1)]
    floors = [{"floor_number": 1, "level_mm": 0., "walls": box(0, 8900, 10600, 9000), "zones": zones}]
    stream, size = io.BytesIO(), paper_size_pt("A3", "portrait")
    canvas = _SheetCanvas(stream, pagesize=size)
    canvas.drawString(50, 50, "LAMP PLAN")
    (page,), drawn = _draw_zone_sheets(canvas, size, "A3", "audit", floors, project_name="House", project_code="H-1")
    canvas.showPage()
    canvas.drawString(50, 50, "REGISTER")
    canvas.save()
    assert (page["page"], drawn, page["unlabelled"]) == (2, orientation, unnamed)
    turned = orientation == "landscape"
    assert page["scale"] == (75 if turned else 100)
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as document:
        # Only the zone sheet turns. The plan before it and the register after it stay as they were.
        assert [sheet.rect.width > sheet.rect.height for sheet in document] == [False, turned, False]
        assert ["LAMP PLAN" in document[0].get_text(), "REGISTER" in document[2].get_text()] == [True, True]
        zone_sheet = document[1]
        assert f"@ A3{'L' if turned else 'P'}" in zone_sheet.get_text()
        assert all(zone_sheet.rect.contains(pymupdf.Rect(word[:4])) for word in zone_sheet.get_text("words"))
