"""Read the printed floor references, including the six-line A3 landscape case."""

import io
import math
from types import SimpleNamespace

import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.services.generators.base import DXFSectionLineInput
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.floor_plan_references import draw_sheet_index, index_entries
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.pilot_layout import canonical_hip_spans, canonical_muji_spans
from tests.unit.test_floor_plan_pdf_annotations import _floor, _source

PAGES = {"bottom": 1, "top": 2, "left": 3, "right": 4}
CUTS = ["รูปตัด A-A: A6 แผ่น 1", "รูปตัด B-B: A6 แผ่น 2", "รูปตัด C-C: A6 แผ่น 3"]
ELEVATION = "รูปด้าน: A2 แผ่นตามเลข"
WET = "ขยายห้องน้ำ: PIPE-LAYOUT"
# A3 landscape, measured from top left. The rightmost 36 mm belong to north.
INDEX = pymupdf.Rect(241.99 * mm, 248.99 * mm, 302.01 * mm, 279.01 * mm)


def _check_index(page, expected):
    text = " ".join(page.get_text().split())
    assert "ดูต่อ: A2" not in text
    assert all(line in text for line in expected)
    spans = [s for block in page.get_text("dict")["blocks"]
             for line in block.get("lines", []) for s in line["spans"]]
    inside = [s for s in spans if INDEX.intersects(pymupdf.Rect(s["bbox"]))]
    assert all("Sarabun" in s["font"] and s["size"] >= 10.0 for s in inside)
    boxes = {s["text"].strip(): pymupdf.Rect(s["bbox"]) for s in inside}
    assert len(inside) == len(boxes) == len(expected) + 5
    assert set(boxes) == {*expected, "A2", "1", "2", "3", "4"}
    for label, rect in boxes.items():
        assert INDEX.contains(rect), label
        assert all(not rect.intersects(other) for key, other in boxes.items() if key != label)
    assert sorted(expected, key=lambda line: boxes[line].y0) == expected
    assert any(s["text"].strip() == "N" and s["bbox"][0] > INDEX.x1 for s in spans)

    # A page number alone is insufficient. It must sit on its own filled arrow.
    arrows = [path for path in page.get_drawings() if path["type"] == "f" and INDEX.contains(path["rect"])]
    assert len(arrows) == 4
    hub = boxes["A2"]
    assert boxes["1"].y0 > hub.y1 and boxes["2"].y1 < hub.y0
    assert boxes["3"].x1 < hub.x0 and boxes["4"].x0 > hub.x1
    origin = pymupdf.Point((hub.x0 + hub.x1) / 2, (hub.y0 + hub.y1) / 2)
    for number in PAGES.values():
        rect = boxes[str(number)]
        centre = pymupdf.Point((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
        arrow, = [path for path in arrows if path["rect"].contains(centre)]
        edges = [item for item in arrow["items"] if item[0] == "l"]
        assert len(edges) >= 2
        tip, base = edges[0][1:3]
        assert math.dist(tip, origin) < math.dist(centre, origin) < math.dist(base, origin)
        assert all(not arrow["rect"].intersects(boxes[line]) for line in expected)


@pytest.mark.parametrize("orientation", ["north", "east", "south", "west"])
def test_six_rows_with_stairs_and_wet_room_clear_north_and_notes(orientation):
    stream = io.BytesIO()
    sheet = canvas.Canvas(stream, pagesize=(420 * mm, 297 * mm))
    fonts = get_pdf_font_name(), get_pdf_font_name(bold=True)
    lines = index_entries(["C-C", "A-A", "B-B"], [SimpleNamespace(room_type="bathroom")],
                          stairs=True, elevations=True)
    assert lines == [*CUTS, ELEVATION, "ระยะตั้งบาน บันได: A-11", WET]
    assert draw_sheet_index(sheet, 242 * mm, 18 * mm, 60 * mm, lines, PAGES, fonts)
    generator = FloorPlanPDFGenerator()
    generator._draw_north_arrow(sheet, 320 * mm, 32 * mm, orientation)
    note = "ขั้นทางเข้าอ่านจากแบบ 3 มิติ ราคาดูงบทั้งหลัง"
    empty = (0.0, 0.0, 0.0, 0.0)
    generator._draw_floor_notes(
        sheet, [note], [], panel=(242 * mm, 51 * mm, 338 * mm, 66 * mm),
        below_plan=empty, beside_scale=empty, font_size=10.5,
    )
    sheet.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        page = pdf[0]
        _check_index(page, lines)
        assert note in " ".join(page.get_text().split())
        assert any("3 มิติ" in block[4] and block[3] < INDEX.y0 for block in page.get_text("blocks"))


@pytest.mark.asyncio
@pytest.mark.parametrize("right", [False, True], ids=["left", "right"])
@pytest.mark.parametrize("house", ["hip", "muji"])
async def test_plan_record_matches_the_printed_index_on_each_floor(house, right):
    width = 10.35
    layouts = (canonical_hip_spans(width, 10.85, 5.8, 5.8, (2.52, 4.24)) if house == "hip"
               else (canonical_muji_spans(width, 10.35, 3.3, 5.8),))
    floors = []
    for number, spans in enumerate(layouts, 1):
        if right:
            spans = [(code, name, kind, round(width - x1, 4), y0, round(width - x0, 4), y1)
                     for code, name, kind, x0, y0, x1, y1 in spans]
        floor = _floor(number, spans, muji=house == "muji" and not right)
        # Supply the exterior height and flags used by the A2 facade reader.
        depth = 10850 if house == "hip" else 10350
        for wall in floor.wall_segments:
            exterior = any(wall[f"start_{axis}_mm"] == wall[f"end_{axis}_mm"] in (0, limit)
                           for axis, limit in (("x", 10350), ("y", depth)))
            wall.update(is_exterior=exterior, height_mm=3000)
        floors.append(floor)
    source = _source(floors)
    source.spec_json["orientation"] = "east" if right else "north"
    source.dxf_composition.section_lines = [
        DXFSectionLineInput("C-C", 8000, -1000, 8000, 12000, "west"),
        DXFSectionLineInput("A-A", -1000, 5175, 11350, 5175, "north"),
        DXFSectionLineInput("B-B", 3500, -1000, 3500, 12000, "west"),
    ]
    result = await FloorPlanPDFGenerator().generate(source)
    expected = [*CUTS, ELEVATION, "ระยะตั้งบาน: A-11", WET]
    with pymupdf.open(stream=result.content, filetype="pdf") as pdf:
        assert len(pdf) == (2 if house == "hip" else 1)
        for page, record in zip(pdf, result.metadata["setting_out"], strict=True):
            assert record["elevation_pages"] == PAGES
            assert record["sheet_index"] == expected
            _check_index(page, expected)
            text = " ".join(page.get_text().split())
            assert all(note in text for note in record["notes"])


@pytest.mark.parametrize("lines", [[*CUTS, ELEVATION, "ระยะตั้งบาน: A-11", WET, "extra"], ["W" * 60]])
def test_unplaceable_index_draws_neither_arrows_nor_partial_text(lines):
    stream = io.BytesIO()
    sheet = canvas.Canvas(stream)
    fonts = get_pdf_font_name(), get_pdf_font_name(bold=True)
    assert not draw_sheet_index(sheet, 10 * mm, 10 * mm, 60 * mm, lines, PAGES, fonts)
    sheet.showPage()
    sheet.save()
    with pymupdf.open(stream=stream.getvalue(), filetype="pdf") as pdf:
        assert not pdf[0].get_text().strip()
        assert not pdf[0].get_drawings()
