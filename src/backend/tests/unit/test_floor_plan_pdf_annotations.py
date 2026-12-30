"""WEB172-04: inspect actual PDF text, wall vectors, leaders and physical scale."""

import os
from collections import Counter
from dataclasses import replace
from io import BytesIO
from itertools import combinations
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from shapely.geometry import LineString, box

from app.services.generators.base import DXFCompositionInput, DXFFloorInput, DXFSectionLineInput, GeneratorInput
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator, _DoorSwing, _fit_room_caption
from app.services.pilot_layout import canonical_hip_spans, canonical_muji_spans
from app.services.generators.dim_label_map_emit import verify_pdf_overall_dimensions
from tests.helpers.document_source import check_floor_pdf, floor_sources


def _floor(number, spans, *, muji=False):
    """Use catalog room spans and exercise the three shared parking windows."""
    floor_id = uuid5(NAMESPACE_URL, f"WEB172-04-floor-{number}")
    rooms, walls, openings = [], [], []
    for code, name, kind, x, y, right, back in spans:
        rid = str(uuid5(floor_id, code))
        vertices = [(a * 1000, b * 1000) for a, b in ((x, y), (right, y), (right, back), (x, back))]
        rooms.append({
            "id": rid, "name": "Utility Room" if kind == "utility" else name,
            "room_type": kind, "floor_number": number, "floor_id": str(floor_id),
            "width_m": right - x, "length_m": back - y, "x": x, "y": y,
            "area_m2": (right - x) * (back - y), "boundary_vertices": vertices,
        })
        for side, (a, b) in enumerate(zip(vertices, vertices[1:] + vertices[:1], strict=True)):
            walls.append({
                "id": f"{code}-{side}", "room_id": rid, "thickness_mm": 150,
                "start_x_mm": a[0], "start_y_mm": a[1], "end_x_mm": b[0], "end_y_mm": b[1],
            })

    if muji:
        # Six larger types precede W07 in the source register. The three
        # 400 x 1450 windows sit at y=3030, 4030 and 5030 mm, facing the bay.
        for host, offset, width, height in (
            ("LIV-01-0", 400, 1800, 2050), ("KIT-01-2", 500, 1200, 1200),
            ("BED-01-1", 900, 1000, 1200), ("BED-02-1", 800, 900, 1200),
            ("UTL-01-2", 200, 850, 1200), ("BATH-02-2", 600, 600, 600),
            ("LIV-01-3", 370, 400, 1450), ("DIN-01-3", 2570, 400, 1450),
            ("DIN-01-3", 1570, 400, 1450),
        ):
            openings.append({
                "host_wall_segment_id": host, "opening_type": "window", "opening_subtype": "fixed",
                "position_along_wall_mm": offset, "width_mm": width, "height_mm": height,
            })
        for code, offset in (("KIT-01", 650), ("UTL-01", 175), ("BATH-01", 450), ("BATH-02", 450)):
            openings.append({
                "host_wall_segment_id": f"{code}-0", "opening_type": "door",
                "opening_subtype": "single_swing", "position_along_wall_mm": offset,
                "width_mm": 900, "height_mm": 2000, "swing_side": "right", "swing_direction": "outward",
            })
    return DXFFloorInput(
        floor_id=floor_id, floor_number=number, level_z_mm=3000 * (number - 1),
        footprint=[], rooms=rooms, wall_segments=walls, openings=openings,
    )


def _source(floors):
    project = uuid5(NAMESPACE_URL, "WEB172-04")
    return GeneratorInput(
        project_id=project, project_name="Annotation readback", project_code="WEB172-04",
        design_run_id=uuid5(project, "run"), spec_version=1, spec_id=uuid5(project, "spec"),
        spec_json={"orientation": "south"}, rooms=[room for floor in floors for room in floor.rooms],
        dxf_composition=DXFCompositionInput(
            building_id=project, profile="fixed-frame", floor_count=len(floors),
            stair_shaft=None, riser_zones=[], source_status="derived_preliminary", floors=floors,
        ),
    )


def _save_ci_preview(pdf, case):
    """Render only these synthetic catalog examples for hosted visual review."""
    workspace = os.environ.get("GITHUB_WORKSPACE")
    if not workspace or os.environ.get("GITHUB_ACTIONS") != "true":
        return
    directory = Path(workspace) / "_cb_live_report"
    directory.mkdir(exist_ok=True)
    pages = [page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False) for page in pdf]
    full = pymupdf.Pixmap(
        pymupdf.csRGB, pymupdf.IRect(0, 0, max(p.width for p in pages), sum(p.height for p in pages)), False,
    )
    full.clear_with(255)
    y = 0
    for page in pages:
        page.set_origin(0, y)
        full.copy(page, page.irect)
        y += page.height
    full.save(str(directory / f"WEB172-04-{case}.png"))


def _plan_hits(page, text):
    # Exclude the separate room and opening schedules on the right.
    return [rect for rect in page.search_for(text) if rect.x1 < 0.57 * page.rect.width]


def _room_rects(page, floor, scale):
    """Locate each rectangular source room from the two printed overall dimension strokes."""
    strokes = [
        path["rect"] for path in page.get_drawings()
        if path.get("width") == pytest.approx(0.4) and path.get("color") == pytest.approx((0.15,) * 3)
    ]
    factor = 1000 * mm / scale
    x0 = min(room["x"] for room in floor.rooms)
    y0 = min(room["y"] for room in floor.rooms)
    width = max(room["x"] + room["width_m"] for room in floor.rooms) - x0
    depth = max(room["y"] + room["length_m"] for room in floor.rooms) - y0
    horizontal, = [r for r in strokes if r.width == pytest.approx(width * factor, abs=0.1)]
    vertical, = [r for r in strokes if r.height == pytest.approx(depth * factor, abs=0.1)]
    for room in floor.rooms:
        left = horizontal.x0 + (room["x"] - x0) * factor
        bottom = vertical.y1 - (room["y"] - y0) * factor
        yield room, pymupdf.Rect(left, bottom - room["length_m"] * factor, left + room["width_m"] * factor, bottom)


def _name_size(page, bounds, name):
    """Read the full caption inside this room, including its own number when stacked."""
    spans = [
        span for block in page.get_text("dict")["blocks"] for line in block.get("lines", [])
        for span in line["spans"] if "Bold" in span["font"] and bounds.contains(pymupdf.Rect(span["bbox"]))
    ]
    for span in spans:
        if span["text"].strip() == name:
            return span["size"]
    words = name.split()
    middle = max(1, len(words) // 2)
    expected = (" ".join(words[:middle]), " ".join(words[middle:]))
    for first, second in combinations(sorted(spans, key=lambda s: s["origin"][1]), 2):
        if (first["text"].strip(), second["text"].strip()) != expected:
            continue
        top, bottom = pymupdf.Rect(first["bbox"]), pymupdf.Rect(second["bbox"])
        if max(top.x0, bottom.x0) < min(top.x1, bottom.x1) and 0 <= bottom.y0 - top.y1 <= first["size"]:
            return min(first["size"], second["size"])
    raise AssertionError((name, bounds, [span["text"] for span in spans]))


def test_split_room_numbers_cannot_be_borrowed_from_another_room():
    raw = BytesIO()
    canvas = Canvas(raw, pagesize=(200, 100))
    for numbers in (("2", "3"), ("3", "2")):
        for x, number, size in zip((10, 110), numbers, (12, 10), strict=True):
            canvas.setFont("Helvetica-Bold", size)
            canvas.drawString(x, 70, "Bathroom")
            canvas.drawString(x, 50, number)
        canvas.showPage()
    canvas.save()
    left, right = pymupdf.Rect(0, 0, 100, 100), pymupdf.Rect(100, 0, 200, 100)
    with pymupdf.open(stream=raw.getvalue(), filetype="pdf") as pdf:
        assert _name_size(pdf[0], left, "Bathroom 2") == 12
        assert _name_size(pdf[0], right, "Bathroom 3") == 10
        for bounds, name in ((left, "Bathroom 2"), (right, "Bathroom 3")):
            with pytest.raises(AssertionError, match=name):
                _name_size(pdf[1], bounds, name)


def _dimensions(page, floor):
    expected = Counter(
        f"{room[key] * 1000:.0f} mm" for room in floor.rooms for key in ("width_m", "length_m")
    )
    dimensions = []
    for text, count in expected.items():
        hits = _plan_hits(page, text)
        assert len(hits) == count, (text, hits)
        dimensions.extend((text, box(*rect)) for rect in hits)
    for i, (label, bounds) in enumerate(dimensions):
        for other, other_bounds in dimensions[:i]:
            assert not bounds.intersects(other_bounds), (label, other, bounds, other_bounds)
    return dimensions


@pytest.mark.asyncio
async def test_muji_room_dimensions_clear_wall_faces_badges_and_captions():
    floor = _floor(1, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)
    source = _source([floor])
    source.dxf_composition.section_lines.extend([
        DXFSectionLineInput("B-B", 5175, -1000, 5175, 11150, "west"),
        DXFSectionLineInput("A-A", -1000, 5175, 11350, 5175, "south"),
    ])
    result = await FloorPlanPDFGenerator().generate(source)
    assert result.metadata["drawing_scales"] == [75]
    check_floor_pdf(result.content, source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        _save_ci_preview(pdf, "MUJI")
        page = pdf[0]
        assert "SCALE 1:75" in page.get_text()
        assert len(_plan_hits(page, "10350 mm")) == 2
        assert len(_plan_hits(page, "3200 mm")) == 2
        assert len(_plan_hits(page, "2150 mm")) == 4
        assert len(_plan_hits(page, "W07")) == 3
        dimensions = _dimensions(page, floor)
        paths = page.get_drawings()
        cuts = [
            LineString((tuple(item[1]), tuple(item[2])))
            for path in paths if path.get("width") == pytest.approx(0.65)
            # Include solid leaders from shifted cut badges as well as dashed strokes.
            for item in path["items"] if item[0] == "l"
        ]
        assert any(abs(line.bounds[2] - line.bounds[0]) > 1 for line in cuts)
        assert any(abs(line.bounds[3] - line.bounds[1]) > 1 for line in cuts)
        for rect in _plan_hits(page, "10350 mm"):
            # Stay inside the glyph area, excluding the font's leading.
            ink = box(rect.x0 + 2, rect.y0 + 2, rect.x1 - 2, rect.y1 - 2)
            for line in cuts:
                assert not line.intersects(ink), (line.bounds, ink.bounds)
        hallway, = [
            path["rect"] for path in paths if path.get("fill") == pytest.approx((0.9, 0.9, 0.93))
            and path["rect"].width == pytest.approx(7050 / 75 * mm, abs=0.02)
            and path["rect"].height == pytest.approx(1200 / 75 * mm, abs=0.02)
        ]
        walls = [
            LineString((tuple(item[1]), tuple(item[2])))
            for path in paths if path.get("width") == pytest.approx(0.9)
            for item in path["items"] if item[0] == "l"
        ]
        leaders = [
            LineString((tuple(item[1]), tuple(item[2])))
            for path in paths if path["type"] == "s" and path.get("width") == pytest.approx(0.45)
            for item in path["items"] if item[0] == "l"
        ]
        badges = [box(*path["rect"]) for path in paths
                  if path["type"] == "fs" and path.get("width") == pytest.approx(0.45)
                  and path["rect"].x1 < 0.57 * page.rect.width]
        assert walls and leaders and len(badges) == len(floor.openings)
        captions = []
        for text in ("Kitchen", "Utility", "Bathroom", "Hallway", "Floor 1", "8.5 m²"):
            hits = _plan_hits(page, text)
            if text == "Floor 1":
                hits = [rect for rect in hits if rect.intersects(hallway)]
            assert hits, text
            for rect in hits:
                if text in ("Hallway", "Floor 1", "8.5 m²"):
                    assert hallway.contains(rect)
                captions.append((text, box(*rect)))
        for room, bounds in _room_rects(page, floor, result.metadata["drawing_scales"][0]):
            # The hall is 1.20 m wide, with four door swings in it.
            smallest = 8.5 if room["room_type"] == "hallway" else 12
            assert _name_size(page, bounds, room["name"]) >= smallest, room["name"]
        for text, bounds in dimensions + captions:
            for line in walls + leaders:
                assert not line.intersects(bounds), (text, bounds, line)
            for badge in badges:
                assert bounds.distance(badge) >= 0.5, (text, bounds, badge)
        for text, bounds in dimensions:
            for name, caption in captions:
                assert not bounds.intersects(caption), (text, name, bounds, caption)


@pytest.mark.asyncio
async def test_room_dimension_requires_its_own_edge_even_when_all_numbers_remain(monkeypatch):
    floor = _floor(1, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)
    source = _source([floor])
    result = await FloorPlanPDFGenerator().generate(source)
    maps, models = floor_sources(source)
    check_floor_pdf(result.content, source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[0]
        witnesses = [
            path for path in page.get_drawings()
            if path.get("width") == pytest.approx(0.32)
            and path.get("color") == pytest.approx((0.24, 0.32, 0.40), abs=0.001)
        ]
        assert len(witnesses) == 2 * len(floor.rooms)
        numbers = _dimensions(page, floor)

    # A walking width prints over every witness, and its red line under every number.
    living = next(room for room in floor.rooms if room["room_type"] == "living_room")
    x, y = 1000 * living["x"] + 600, 1000 * living["y"] + 1000
    gap = {"room": living["name"], "between": ["ผนัง", "Sofa"], "clear_mm": 780, "gap_mm": [(x, y), (x + 780, y)]}
    draw_sheet = FloorPlanPDFGenerator._draw_floor_sheet
    with monkeypatch.context() as patch:
        patch.setattr(FloorPlanPDFGenerator, "_draw_floor_sheet",
                      lambda self, **kwargs: draw_sheet(self, **{**kwargs, "walk": [gap]}))
        walked = await FloorPlanPDFGenerator().generate(source)
    red = pytest.approx((0.72, 0.18, 0.12), abs=0.001)
    with pymupdf.open(stream=walked.content, filetype="pdf") as pdf:
        page = pdf[0]
        paths, traces = page.get_drawings(), page.get_texttrace()
        witnesses = [
            path["seqno"] for path in paths if path.get("width") == pytest.approx(0.32)
            and path.get("color") == pytest.approx((0.24, 0.32, 0.40), abs=0.001)
        ]
        assert len(witnesses) == 2 * len(floor.rooms)
        label, = [trace for trace in traces if trace["color"] == red
                  and "0.78" in "".join(chr(char[0]) for char in trace["chars"])]
        middle = box(*label["bbox"]).centroid
        backing, = [path for path in paths if path["type"] == "f" and path["fill"] == pytest.approx((1, 1, 1))
                    and path["rect"].height == pytest.approx(11, abs=0.01) and box(*path["rect"]).contains(middle)]
        line, = [path for path in paths if path["type"] == "s" and path["color"] == red
                 and path["width"] == pytest.approx(0.8)]
        assert line["rect"].width == pytest.approx(780 / walked.metadata["drawing_scales"][0] * mm, abs=0.02)
        assert max(witnesses) < line["seqno"] < backing["seqno"] < label["seqno"]
        expected = {text for text, _bounds in _dimensions(page, floor)}
        printed = [trace["seqno"] for trace in traces if trace["bbox"][2] < 0.57 * page.rect.width
                   and "".join(chr(char[0]) for char in trace["chars"]).strip() in expected]
        assert len(printed) == 2 * len(floor.rooms) and min(printed) > label["seqno"]

    # Corrupt one origin before printing, leaving the label and other lines intact.
    layout = FloorPlanPDFGenerator._room_dimensions

    def shifted(*args, **kwargs):
        dimensions = layout(*args, **kwargs)
        x, y = dimensions[0].measured_edge
        dimensions[0] = replace(dimensions[0], measured_edge=(x + 5, y))
        return dimensions

    monkeypatch.setattr(FloorPlanPDFGenerator, "_room_dimensions", staticmethod(shifted))
    damaged = await FloorPlanPDFGenerator().generate(source)
    with pymupdf.open(stream=damaged.content, filetype="pdf") as pdf:
        assert _dimensions(pdf[0], floor) == numbers
    errors = verify_pdf_overall_dimensions(damaged.content, maps, ["1"], models)
    assert any("PDF room dimension" in error and "missing" in error for error in errors)


@pytest.mark.asyncio
async def test_hip_both_floor_sheets_keep_all_room_dimensions():
    floors = [
        _floor(number, spans) for number, spans in enumerate(
            canonical_hip_spans(10.35, 10.85, 5.8, 5.8, (2.52, 4.24)), 1,
        )
    ]
    source = _source(floors)
    result = await FloorPlanPDFGenerator().generate(source)
    check_floor_pdf(result.content, source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        _save_ci_preview(pdf, "HIP")
        assert len(pdf) == 2
        for page, floor, scale in zip(pdf, floors, result.metadata["drawing_scales"], strict=True):
            assert len(_dimensions(page, floor)) == 2 * len(floor.rooms)
            assert _plan_hits(page, "10350 mm") and _plan_hits(page, "10850 mm")
            for room, bounds in _room_rects(page, floor, scale):
                # "Bathroom" alone is wider than the 1.54 m room at more than 10.5 pt.
                smallest = 10 if room["name"] == "Bathroom 3" else 12
                assert _name_size(page, bounds, room["name"]) >= smallest, room["name"]


# The real 1:75 rooms of HIP-LEFT-V1, in millimetres: the door hinge, its radius and its angles.
HIP_BATHROOM_1 = ("Bathroom 1", "4.4 m\u00b2", 2000, 2200, (2000, 717), 807, 90, 180)
HIP_BATHROOM_3 = ("Bathroom 3", "4.1 m\u00b2", 1550, 2650, (0, 870), 900, 0, 90)


def _fit(room, *, mirrored=False, walk=None):
    name, area, width, length, hinge, radius, start, end = room
    pt = mm / 75
    outline = box(0, 0, width * pt, length * pt)
    corners = [(0, 0), (width, 0), (width, length), (0, length)]
    walls = [
        LineString([(x * pt, y * pt) for x, y in edge]).buffer(75 * pt + 0.5)
        for edge in zip(corners, corners[1:] + corners[:1], strict=True)
    ]
    x = width - hinge[0] if mirrored else hinge[0]
    start, end = (180 - end, 180 - start) if mirrored else (start, end)
    door = _DoorSwing((x * pt, hinge[1] * pt), (0.0, 0.0), radius * pt, start, end).clearance()
    left, bottom, right, top = walk or (0, 0, 0, 0)
    spots = [box(*(value * pt for value in (
        width - right if mirrored else left, bottom, width - left if mirrored else right, top)))] if walk else []
    first, last = name.split()
    labels = _fit_room_caption(
        [[name], [first, last]], area, outline.centroid.coords[0], outline,
        fixed=(door, *walls), walk_labels=spots, dimensions=(), furniture=(),
    )
    assert labels is not None
    for label in labels:
        assert outline.covers(label.footprint()), label
        for shape in (door, *walls, *spots):
            assert not label.footprint().intersects(shape), label
    for one, other in combinations(labels, 2):
        assert not one.footprint(0).intersects(other.footprint(0)), (one, other)
    return [(label.text, label.size) for label in labels]


@pytest.mark.parametrize("mirrored", [False, True])
def test_narrow_room_keeps_larger_type_by_aligning_its_number_to_the_clear_edge(mirrored):
    # Paper points. At 11 pt the name has to wrap, and a centred digit would hit the obstruction.
    room = box(0, 0, 53, 48)
    obstacle = box(0, 19, 28, 26) if mirrored else box(25, 19, 53, 26)
    labels = _fit_room_caption(
        [["Bathroom 3"], ["Bathroom", "3"]], "4.1 m²", (26.5, 24), room,
        fixed=(obstacle,), walk_labels=(), dimensions=(), furniture=(),
    )
    assert labels is not None
    assert [(label.text, label.size) for label in labels] == [("Bathroom", 11), ("3", 11), ("4.1 m²", 10.5)]
    name, number, _ = labels
    edge = 2 if mirrored else 0
    assert number.footprint().bounds[edge] == pytest.approx(name.footprint().bounds[edge])
    for label in labels:
        assert room.covers(label.footprint()) and not obstacle.intersects(label.footprint())


@pytest.mark.parametrize("mirrored", [False, True])
def test_room_name_splits_between_words_before_it_shrinks(mirrored):
    # One line at 13 pt is wider than the room. Two lines at 13 pt fit beside the door.
    assert _fit(HIP_BATHROOM_1, mirrored=mirrored) == [("Bathroom", 13.0), ("1", 13.0), ("4.4 m\u00b2", 10.5)]


@pytest.mark.parametrize("mirrored", [False, True])
def test_room_name_leaves_the_walking_width_readable(mirrored):
    # The printed walking width stands left of the door. The full name fits above both.
    walk = (82, 930, 1143, 1221)
    assert _fit(HIP_BATHROOM_1, mirrored=mirrored, walk=walk) == [("Bathroom 1", 12.0), ("4.4 m\u00b2", 10.5)]


@pytest.mark.parametrize("mirrored", [False, True])
def test_narrow_bathroom_keeps_its_number_and_a_readable_area(mirrored):
    *name, (area, area_size) = _fit(HIP_BATHROOM_3, mirrored=mirrored)
    assert " ".join(text for text, _ in name) == "Bathroom 3"
    # It was printed at 9 pt with an area of 8.5 pt.
    assert min(size for _, size in name) >= 10
    assert area == "4.1 m\u00b2" and area_size >= 8.5


@pytest.mark.asyncio
async def test_floor_marks_use_the_frozen_level_and_typed_walls_only():
    floor = _floor(2, canonical_muji_spans(10.35, 10.35, 3.3, 5.8), muji=True)
    for wall in floor.wall_segments:
        if wall["id"].startswith("LIV-01-"):
            wall["wall_type_code"] = "wall_brick_150_nonbearing"
    source = _source([floor])
    wet = [room["id"] for room in floor.rooms if room["room_type"] == "bathroom"]
    assert len(wet) == 2
    source.calc_results["sanitary"] = {"route_measurements": {
        "model_hash": "frozen",
        "wet_room_details": {key: {
            "design_run_id": str(source.design_run_id) if i == 0 else "different-run",
            "room_id": key, "floor_number": 2, "model_hash": "frozen", "source_ref": "P04",
            "slab_drop_mm": 80, "layers": [{"material": "tile", "thickness_mm": 20}],
        } for i, key in enumerate(wet)},
    }}
    result = await FloorPlanPDFGenerator().generate(source)
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        page = pdf[0]
        assert "W100" not in page.get_text()
        assert "FLOOR PLAN - LEVEL 2" in page.get_text()
        assert len(page.search_for("SL +3.000")) == len(floor.rooms) - 1
        assert len(page.search_for("FFL +2.940")) == 1
        living = next(r for r in floor.rooms if r["id"] == next(
            w["room_id"] for w in floor.wall_segments if w["id"] == "LIV-01-0"))
        rect = next(r for room, r in _room_rects(page, floor, result.metadata["drawing_scales"][0])
                    if room["id"] == living["id"])
        assert any(rect.contains(hit) for hit in page.search_for("W150"))
        assert any(rect.contains(hit) for hit in page.search_for("SL +3.000"))


def test_level_mark_beside_a_dimension_reads_as_a_separate_number():
    from app.services.generators import floor_plan_pdf_generator as plan

    font = plan._pdf_font_name()
    number = plan._PlanLabel("3750 mm", font, plan.ROOM_AREA_FONT_SIZE_PT, 300, 400)
    room = box(150, number.footprint().bounds[1], 450, number.footprint().bounds[3])
    block = plan._caption_block([("SL +0.500", font, plan.ROOM_AREA_FONT_SIZE_PT)])

    def lines(obstacle):
        x, y = plan._clear_position((260, 403), block, room, [obstacle])
        content = BytesIO()
        canvas = Canvas(content)
        replace(block[0], x=x, y=400).draw(canvas)
        number.draw(canvas)
        canvas.save()
        with pymupdf.open(stream=content.getvalue(), filetype="pdf") as pdf:
            return sorted("".join(span["text"] for span in line["spans"]).strip()
                          for part in pdf[0].get_text("dict")["blocks"] for line in part.get("lines", ()))

    assert lines(number.footprint()) != ["3750 mm", "SL +0.500"]
    assert lines(plan._apart_on_line(number.footprint())) == ["3750 mm", "SL +0.500"]
