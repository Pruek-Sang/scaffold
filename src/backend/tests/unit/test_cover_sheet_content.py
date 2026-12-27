"""B15A: names and sheet counts of the index, the corners the house is seen from and the frame of the pictures."""

from __future__ import annotations

import asyncio
import io
import math
import re
from types import SimpleNamespace
from uuid import UUID
from zipfile import ZipFile

import pymupdf
import pytest
from openpyxl import Workbook
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.services.exports import DOCUMENT_GENERATORS
from app.services.generators.base import GeneratorInput
from app.services.generators.cover_index_generator import CoverIndexGenerator
from app.services.generators.cover_sheet_content import (
    DOCUMENTS,
    SYMBOLS,
    WORKBOOK_SHEETS_NOTE,
    discipline_rows,
    draw_symbols,
    index_layout,
    index_rows,
    issued_sheets,
    missing_note,
    paginate,
    room_area_note,
    view_angles,
    view_bounds,
)


WORKBOOKS = {"A3", "A4", "BOQ-ARCH", "BOQ-DW", "BOQ-CONC", "BOQ-ELEC", "BOQ-SAN", "REBAR-SCHEDULE",
             "LOAD-SCHEDULE", "FIXTURE-SCHEDULE"}


def _archive(*names: str) -> bytes:
    out = io.BytesIO()
    with ZipFile(out, "w") as archive:
        for name in names:
            archive.writestr(name, "x")
    return out.getvalue()


def test_every_document_of_a_run_has_a_name_in_the_index():
    assert set(DOCUMENTS) == set(DOCUMENT_GENERATORS)


def test_every_symbol_of_the_list_is_drawn():
    out = io.BytesIO()
    sheet = canvas.Canvas(out, pagesize=(120 * mm, 240 * mm))
    draw_symbols(sheet, 10 * mm, 230 * mm, 100 * mm, 220 * mm, ("Helvetica", "Helvetica-Bold"), 9.0)
    sheet.save()
    page = pymupdf.open(stream=out.getvalue(), filetype="pdf")[0]
    ink = page.get_drawings()
    words = page.get_text("words")
    for index, (kind, _title, _meaning) in enumerate(SYMBOLS):
        # The symbol column of this row, without the band and the line behind it.
        cell = pymupdf.Rect(11 * mm, (10 + 20 * index) * mm, 36 * mm, (30 + 20 * index) * mm)
        shapes = [d for d in ink if d["rect"] in cell]
        text = {word[4] for word in words if pymupdf.Rect(word[:4]) in cell}
        assert shapes or text, kind
        if kind == "elevation":
            assert text == {"A2", "1", "2", "3", "4"} and len(shapes) == 5


def test_sheets_are_counted_from_the_issued_file():
    out = io.BytesIO()
    c = canvas.Canvas(out)
    for _ in range(3):
        c.drawString(10, 10, "x")
        c.showPage()
    c.save()
    assert issued_sheets(out.getvalue(), "pdf") == 3
    assert issued_sheets(_archive("xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml",
                                  "xl/worksheets/_rels/sheet1.xml.rels", "xl/styles.xml"), "xlsx") == 2
    assert issued_sheets(_archive("A-ARCH.dxf", "dxf/floor-1.dxf", "proofs/a.json"), "zip") == 2
    assert issued_sheets(b"ISO-10303-21;", "ifc") is None
    assert issued_sheets(b"broken", "xlsx") is None


def test_index_follows_the_disciplines_and_leaves_unknown_counts_open():
    files = (("SLD", "SLD.pdf"), ("C4", "C4.pdf"), ("A2", "A2.pdf"), ("NEW", "NEW.pdf"), ("A-00", "A-00.pdf"))
    rows = index_rows(files, {"A2": 8, "C4": 17, "A-00": 3})
    assert [(row[0], row[1], row[3]) for row in rows] == [
        ("A", "A-00", "3"), ("A", "A2", "8"), ("S", "C4", "17"), ("E", "SLD", "–"), ("-", "NEW", "–")]
    assert index_layout(files)[0] == (0, 1, 2, 3, 4)


def test_package_keeps_whole_paths_and_counts_each_dxf_once():
    files = (("FLR-PLAN-DXF", "engineer/A-ARCH.dxf"), ("FLR-PLAN-DXF", "engineer/dxf/floor-1.dxf"))
    rows = index_rows(files, {"FLR-PLAN-DXF": 6})
    assert [(row[3], row[4]) for row in rows] == [("1", "engineer/A-ARCH.dxf"), ("1", "engineer/dxf/floor-1.dxf")]
    shown, widths = index_layout(files)
    assert 4 in shown and 1 not in shown and sum(widths) == pytest.approx(1) and len(widths) == len(shown)

    # The printed index of a package names the files of the ZIP and explains the workbook counts.
    book = Workbook()
    book.create_sheet("metadata").sheet_state = "hidden"
    out = io.BytesIO()
    book.save(out)
    assert issued_sheets(out.getvalue(), "xlsx") == 2
    formats = {"BIM-MODEL": "ifc", "FLR-PLAN-DXF": "zip", "AUTOLISP": "lsp"} | dict.fromkeys(WORKBOOKS, "xlsx")
    for codes in (tuple(DOCUMENTS), tuple(code for code in DOCUMENTS if code not in WORKBOOKS)):
        files = tuple((code, f"preview/PRELIMINARY_{at:02d}_{code}.{formats.get(code, 'pdf')}")
                      for at, code in enumerate(codes, 1))
        sheets = {code: issued_sheets(out.getvalue(), "xlsx") if code in WORKBOOKS else at + 10
                  for at, code in enumerate(codes) if code not in {"BIM-MODEL", "AUTOLISP"}}
        content = asyncio.run(CoverIndexGenerator().generate(GeneratorInput(
            project_id=UUID(int=1), project_name="Example", project_code="DRAFT", design_run_id=UUID(int=2),
            spec_version=1, drawing_index_files=files, drawing_index_sheets=sheets))).content
        with ZipFile(io.BytesIO(_archive(*(name for _code, name in files)))) as archive:
            members = archive.namelist()
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            pages = [page.get_text() for page in pdf]
            lines = [(pymupdf.Rect(line["bbox"]), "".join(span["text"] for span in line["spans"]), line["spans"][0]["size"])
                     for block in pdf[1].get_text("dict")["blocks"] for line in block.get("lines", [])]
        assert len(pages) == 2
        assert all("PRELIMINARY" in text and "NOT FOR CONSTRUCTION" in text for text in pages)
        assert sorted(re.findall(r"preview/[\w-]+\.\w+", pages[1])) == sorted(members)
        counts = {name: int(count) for count, name in re.findall(r"^(\d+)\n(preview/\S+)$", pages[1], re.MULTILINE)}
        assert counts == {name: sheets[code] for code, name in files if code in sheets} | {files[0][1]: len(pages)}
        notes = [(box, size) for box, text, size in lines if text == WORKBOOK_SHEETS_NOTE]
        assert len(notes) == ("BOQ-ARCH" in codes) == "".join(pages).count(WORKBOOK_SHEETS_NOTE)
        for note, size in notes:
            assert size == pytest.approx(10.5)
            assert [text for box, text, _size in lines if box.intersects(note)] == [WORKBOOK_SHEETS_NOTE]
            title, symbols = (next(box for box, text, _size in lines if part in text)
                              for part in ("MASTER DRAWING LIST", "(SYMBOLS)"))
            assert title.x1 < note.x0 and note.x1 < symbols.x0


MIXED_NAME = ("ปรับปรุงบ้านพักอาศัยสองชั้น ริมแม่น้ำเจ้าพระยา คุณสมหญิง Modern Tropical Riverside Residence Phase 2 "
              "TEST-164-72428e71a-72428e71a-72428e71a-72428e71a")
LONG_CODE = "BAAN-ROMYEN-RIVERSIDE-2026-PHASE-02-REVISION-0007A"
SHORT_NAME = "บ้านริมน้ำ Riverside House"
MIXED_ADDRESS = ("เลขที่ 99/123 หมู่บ้านริมน้ำเจ้าพระยา Riverside Garden Home ซอยประชาอุทิศ 72 แยก 5 ถนนประชาอุทิศ "
                 "แขวงทุ่งครุ เขตทุ่งครุ กรุงเทพมหานคร 10140 ใกล้ Bang Mod Community Park Gate 3")


@pytest.mark.parametrize("name,code,archetype,given_name,address", [
    (SHORT_NAME, "Q23-20261227", None, "", ""),
    (SHORT_NAME, "Q23-20261227", None, "", MIXED_ADDRESS),
    (SHORT_NAME, "Q23-20261227", "SC-2F-HIP", "บ้านร่มเย็น", MIXED_ADDRESS),
    (MIXED_NAME, LONG_CODE, None, "", MIXED_ADDRESS),
    (MIXED_NAME, LONG_CODE, "SC-2F-HIP", "บ้านร่มเย็น", ""),
    (" ".join([MIXED_NAME] * 2)[:255], "W" * 50, "SC-2F-HIP", "บ้านร่มเย็น", " ".join([MIXED_ADDRESS] * 2)),
], ids=["short", "short-address", "named-address", "mixed-address", "named-mixed", "maximum"])
def test_cover_card_prints_the_whole_name_code_and_address(name, code, archetype, given_name, address):
    """The API takes 255 characters for the name and 50 for the code."""
    assert len(name) <= 255 and len(code) <= 50
    spec = {"architecture_geometry": {"pilot_layout": {"archetype_id": archetype}}} if archetype else {}
    if address:
        spec["site"] = {"address": address}
    content = asyncio.run(CoverIndexGenerator().generate(GeneratorInput(
        project_id=UUID(int=1), project_name=name, project_code=code, design_run_id=UUID(int=2), spec_version=1,
        spec_json=spec, drawing_index_files=(("A-00", "A-00.pdf"), ("BOQ-ARCH", "BOQ-ARCH.xlsx")),
        drawing_index_sheets={"BOQ-ARCH": 2}))).content
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        lines = [(pymupdf.Rect(line["bbox"]), "".join(span["text"] for span in line["spans"]),
                  min(span["size"] for span in line["spans"]))
                 for block in pdf[0].get_text("dict")["blocks"] for line in block.get("lines", [])]
        frames = [drawing["rect"] for drawing in pdf[0].get_drawings()]
        assert WORKBOOK_SHEETS_NOTE in pdf[1].get_text()
    caption, table, floors = (next(box for box, text, _size in lines if part in text)
                              for part in ("ภาพจากแบบ 3 มิติ", "(DRAWING SET)", "จำนวนชั้น:"))
    card = [(box, text, size) for box, text, size in lines if box.x0 < table.x0 and box.y0 > caption.y1
            and text.strip() and "NOT FOR CONSTRUCTION" not in text]
    identity = [(text, size) for box, text, size in card if box.y0 < floors.y0 - 1]

    # Every character is printed once and in order, in the card and not only in the title block.
    printed = "".join("".join(text for text, _size in identity).split())
    assert printed == "".join(f"{given_name}โครงการ:{name}รหัสโครงการ:{code}".split())
    assert all(size >= 13.99 for _text, size in identity)
    assert identity[0][1] >= (17.99 if given_name else 14.99)
    # A word that fits on one line is never cut. Fifty wide letters are longer than a line.
    for word in [*name.split(), *([] if code == "W" * 50 else [code])]:
        assert any(word in text for text, _size in identity), word

    # The address is whole at the size of the other rows, between the roof and the responsible person.
    roof, signer = (next(box for box, text, _size in card if text.startswith(part))
                    for part in ("รูปแบบหลังคา:", "ผู้รับผิดชอบแบบ:"))
    place = [(text, size) for box, text, size in card if roof.y0 + 1 < box.y0 < signer.y0 - 1]
    expected = address or ("ที่ตั้งอ้างอิง กรุงเทพมหานคร (ยังไม่มีที่ดินจริง)" if archetype else "-")
    assert "".join("".join(text for text, _size in place).split()) == "".join(f"ที่ตั้ง:{expected}".split())
    assert all(size == pytest.approx(11.5) for _text, size in place)
    assert (len(place) > 1) == bool(address)
    for word in expected.split():
        assert any(word in text for text, _size in place), word
    if name == SHORT_NAME:
        # The width of the frame still sets the size of the 1280 x 820 picture, so a long address does not shrink it.
        frame = min((rect for rect in frames if rect.contains(caption) and rect.height > 100), key=lambda rect: rect.height)
        assert (frame.width - 4 * mm) * 820 / 1280 <= frame.height - 4 * mm
    # The warning keeps its wording and stays under the last row.
    warning = [(box, text) for box, text, _size in card if box.y0 > signer.y0 + 1]
    assert "".join("".join(text for _box, text in warning).split()).startswith("หมายเหตุ:ชุดแบบเบื้องต้น")
    # Nothing reaches the table on the right or another line of the card.
    for at, (box, text, _size) in enumerate(card):
        assert box.x0 > caption.x0 and box.x1 < table.x0, text
        for other, other_text, _other_size in card[at + 1:]:
            overlap = box & other
            assert overlap.width <= 0.2 or overlap.height <= 0.2, (text, other_text)


def test_cover_says_what_the_set_does_not_carry():
    files = tuple((code, f"{code}.pdf") for code in DOCUMENTS if code not in {"SLD", "E3", "E4", "LOAD-SCHEDULE", "BOQ-ELEC"})
    assert ("E", "ไฟฟ้า", "ไม่มีในชุดนี้") in discipline_rows(files)
    assert missing_note(files) == "ไม่มีในชุดนี้ 5 รายการ: E3, E4, SLD, LOAD-SCHEDULE, BOQ-ELEC"
    assert missing_note(tuple((code, code) for code in DOCUMENTS)) is None


def test_pages_hold_every_row_once():
    rows = [[str(at)] for at in range(7)]
    assert [len(page) for page in paginate(rows, lambda left: min(3, len(left)))] == [3, 3, 1]
    with pytest.raises(ValueError, match="cannot fit"):
        paginate(rows, lambda left: 0)


def test_room_area_is_told_apart_from_parking_and_terrace():
    rooms = [{"room_type": "bedroom", "area_sqm": 15.02}, {"room_type": "parking", "area_sqm": 33.64},
             {"room_type": "terrace", "area_sqm": 33.64}]
    assert room_area_note({"rooms": rooms}).endswith("82.30 ตร.ม. รวมที่จอดรถและระเบียง 67.28")
    assert room_area_note({"rooms": rooms[:1]}).endswith("15.02 ตร.ม.")
    assert room_area_note({"rooms": [{"room_type": "bedroom"}]}) == "" == room_area_note({})


def _space(kind, x0, x1):
    return {"room_type": kind, "polygon_m": [[x0, 3], [x1, 3], [x1, 9], [x0, 9]]}


ROAD_SOUTH = SimpleNamespace(vertices=[(0, 0), (16000, 0), (16000, 22000), (0, 22000)], road_frontage_edges=[(0, 1)])


@pytest.mark.parametrize("parking,first,bearing", [((2, 8), "หน้าซ้าย", -138), ((8, 14), "หน้าขวา", -42)])
def test_cover_looks_at_the_corner_of_the_parking(parking, first, bearing):
    house = (8, 14) if parking == (2, 8) else (2, 8)
    corners = view_angles({"spaces": [_space("parking", *parking), _space("living_room", *house)]}, ROAD_SOUTH)
    assert corners[0] == (first, pytest.approx(bearing)) and len({name for name, _ in corners}) == 4


def test_corners_turn_with_the_road():
    # The road runs along the east side, so its left corner lies to the south east.
    site = SimpleNamespace(vertices=ROAD_SOUTH.vertices, road_frontage_edges=[(1, 2)])
    corners = dict(view_angles({}, site))
    x, y = math.cos(math.radians(corners["หน้าซ้าย"])), math.sin(math.radians(corners["หน้าซ้าย"]))
    assert x > 0 and y < 0
    assert dict(view_angles({}, None)) == pytest.approx(dict(view_angles({}, ROAD_SOUTH)))


def test_frame_holds_the_ground_and_the_ridge_from_every_corner():
    scene = {"site_pad": {"z_top_m": -0.1, "thickness_m": 0.05, "polygon_m": [[0, 0], [10, 0], [10, 10], [0, 10]]},
             "roof_planes": [{"vertices_wcs_m": [[1, 1, 3], [9, 1, 3], [5, 5, 12]]}]}
    bearings, elevation = [-138, -42, 42, 138], 30.0
    low, high = view_bounds(scene, bearings, elevation)
    assert low == pytest.approx((0, 0, -0.15)) and high[:2] == pytest.approx((10, 10))
    for bearing in bearings:
        def up(x, y, z, turn=math.radians(bearing), tilt=math.radians(elevation)):
            return z * math.cos(tilt) - (x * math.cos(turn) + y * math.sin(turn)) * math.sin(tilt)
        frame = [up(x, y, z) for x in (0, 10) for y in (0, 10) for z in (low[2], high[2])]
        assert min(frame) <= up(5, 5, 12) <= max(frame) + 1e-9
    assert view_bounds({}, bearings, elevation) is None
