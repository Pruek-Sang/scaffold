"""WEB172-04: inspect actual PDF text, wall vectors, leaders and physical scale."""

import os
from collections import Counter
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pymupdf
import pytest
from reportlab.lib.units import mm
from shapely.geometry import LineString, box

from app.services.generators.base import DXFCompositionInput, DXFFloorInput, DXFSectionLineInput, GeneratorInput
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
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
        for page, floor in zip(pdf, floors, strict=True):
            assert len(_dimensions(page, floor)) == 2 * len(floor.rooms)
            assert _plan_hits(page, "10350 mm") and _plan_hits(page, "10850 mm")
