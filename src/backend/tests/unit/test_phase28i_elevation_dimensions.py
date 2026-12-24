"""Actual source dimensions must exist in every facade,not only its scale label."""
from copy import deepcopy
from dataclasses import asdict
import io
import json
from pathlib import Path

import ezdxf
from ezdxf import bbox
import pymupdf
import pytest

from app.services.generators.base import DXFFloorInput, GeneratorInput
from app.services.generators.cad_truth_gate import _verify_elevation_opening_projection
from app.services.generators.dxf_generator import CompositeAssembler
from app.services.generators.dxf_section_elevation_views import draw_elevation_views
from app.services.generators.discipline_dxf_package import _fit_elevation_presentation
from app.services.generators.elevation_generator import ElevationGenerator
from tests.unit.test_phase28i_facade_visibility import actual as actual


def data(entity):
    return {str(t.value).split("=", 1)[0]: str(t.value).split("=", 1)[1]
            for t in entity.get_xdata("SCAFFOLD") if t.code == 1000 and "=" in str(t.value)} if entity.has_xdata("SCAFFOLD") else {}


@pytest.mark.parametrize("direction,width", [("SOUTH", 8500), ("NORTH", 8500),
                                               ("WEST", 12660), ("EAST", 12660)])
def test_actual_facade_has_native_source_wall_and_ffl_dimensions(actual, direction, width):
    floors = [DXFFloorInput.from_dict(deepcopy(f)) for f in actual[2]["floors"]]
    before = deepcopy(floors)
    asm = CompositeAssembler()
    draw_elevation_views(asm.msp, floors, None, offset_x=100000, offset_y=-50000,
                         audit_tag="ACTUAL_SOURCE_DIMENSION_COMPONENT", stair_shafts=actual[2]["stair_shafts"])
    assert floors == before
    rows = [e for e in asm.msp.query("DIMENSION") if data(e).get("direction") == direction]
    actual_values = {data(e).get("dimension_kind"): e.get_measurement() for e in rows}
    assert actual_values == {"wall_span": width, "wall_height": 5800, "ffl_interval": 3000}, actual_values
    assert len(rows) == 3 and len({data(e)["dim_id"] for e in rows}) == 3
    for row in rows:
        assert row.dxf.layer == "A-DIMS" and row.dxf.text in ("", "<>")
        assert row.dxf.dimstyle == "SCAFFOLD-DIM-ELEV-1-50"
        labels = [p for p in row.virtual_entities() if p.dxftype() == "MTEXT"]
        assert len(labels) == 1 and labels[0].dxf.char_height / 50 == pytest.approx(2.5)


def test_saved_actual_dimensionless_facades_are_rejected_by_independent_reader(actual):
    document = ezdxf.read(io.StringIO(actual[1]["A-ARCH.dxf"].decode()))
    checks, errors = [], []
    _verify_elevation_opening_projection(document=document, file_name="A-ARCH.dxf",
        composition=actual[2], tolerance_mm=.01, checks=checks, errors=errors)
    expected = {f"A-ARCH.dxf:elevation_dimensions:{d}" for d in ("SOUTH", "NORTH", "WEST", "EAST")}
    failed = {r["check"] for r in checks if not r["pass"]}
    assert expected <= failed, (expected-failed, errors)


async def test_actual_pdf_has_source_dimension_glyphs_on_every_face():
    path = Path(__file__).parents[1]/"fixtures/phase28i_actual_complete_power_source_20261029.json"
    source = GeneratorInput.from_dict(json.loads(path.read_bytes()))
    before = asdict(source)
    output = await ElevationGenerator().generate(source)
    assert asdict(source) == before
    with pymupdf.open(stream=output.content, filetype="pdf") as document:
        assert len(document) == 8
        for page, width in zip(document.pages(0, 4), ("8500", "8500", "12660", "12660"), strict=True):
            tokens = {line.strip() for line in page.get_text().splitlines()}
            assert {width, "5800", "3000"} <= tokens, (page.number, tokens)


@pytest.mark.parametrize("scale", (50, 75, 100, 150, 200, 250, 500))
def test_canonical_elevation_style_supports_every_declared_scale(scale):
    asm = CompositeAssembler()
    name = f"SCAFFOLD-DIM-ELEV-1-{scale}"
    assert name in asm.doc.dimstyles, name
    style = asm.doc.dimstyles.get(name)
    assert (style.dxf.dimscale, style.dxf.dimtxt, style.dxf.dimasz) == (scale, 2.5, 3)
    assert style.dxf.dimblk == "" and style.dxf.dimlunit == 2


@pytest.fixture(scope="module")
def actual_dimension_document(actual):
    floors = [DXFFloorInput.from_dict(deepcopy(f)) for f in actual[2]["floors"]]
    before = deepcopy(floors)
    asm = CompositeAssembler()
    draw_elevation_views(asm.msp, floors, None, offset_x=0, offset_y=0,
                        audit_tag="ACTUAL_SOURCE_DIMENSION_READER_CONTROL", stair_shafts=actual[2]["stair_shafts"])
    _fit_elevation_presentation(list(asm.msp), 100)
    assert floors == before
    extents = bbox.extents(asm.msp)
    layout = asm.doc.new_layout("A-401")
    layout.page_setup(size=(841, 594), margins=(0, 0, 0, 0), units="mm", scale=(1, 1))
    layout.add_viewport(center=(420, 297), size=(800, 450),
        view_center_point=((extents.extmin.x+extents.extmax.x)/2, (extents.extmin.y+extents.extmax.y)/2),
        view_height=45000)
    stream = io.StringIO()
    asm.doc.write(stream)
    return stream.getvalue()


@pytest.mark.parametrize("mutation", [None, "missing", "duplicate", "source_point", "override",
    "small_cache", "cache_offset", "hidden", "white_cache", "nonplot", "frozen", "wrong_scale"])
def test_actual_saved_dimension_reader_checks_source_cache_and_plot_state(actual, actual_dimension_document, mutation):
    document = ezdxf.read(io.StringIO(actual_dimension_document))
    target = next(e for e in document.modelspace().query("DIMENSION")
                  if data(e).get("dim_id") == "elevation-EAST-wall-span")
    cache = document.blocks[target.dxf.geometry]
    label, = list(cache.query("MTEXT"))
    if mutation == "missing":
        document.modelspace().delete_entity(target)
    elif mutation == "duplicate":
        document.modelspace().add_entity(target.copy())
    elif mutation == "source_point":
        target.dxf.defpoint2 = target.dxf.defpoint2+(30, 0, 0)
    elif mutation == "override":
        target.dxf.text = "99999"
    elif mutation == "small_cache":
        label.dxf.char_height /= 2
    elif mutation == "cache_offset":
        label.translate(1000, 0, 0)
    elif mutation == "hidden":
        target.dxf.invisible = 1
    elif mutation == "white_cache":
        label.dxf.true_color = 0xFFFFFF
    elif mutation == "nonplot":
        document.layers.get(target.dxf.layer).dxf.plot = 0
    elif mutation == "frozen":
        viewport, = [v for v in document.layout("A-401").query("VIEWPORT") if v.dxf.id > 1]
        viewport.frozen_layers = ["A-DIMS"]
    elif mutation == "wrong_scale":
        target.dxf.dimstyle = "SCAFFOLD-DIM-ELEV-1-50"
    checks, errors = [], []
    _verify_elevation_opening_projection(document=document, file_name="ACTUAL-COMPONENT.dxf",
        composition=actual[2], tolerance_mm=.01, checks=checks, errors=errors)
    rows = [row for row in checks if ":elevation_dimensions:" in row["check"]]
    assert len(rows) == 4
    if mutation is None:
        assert all(row["pass"] for row in rows), errors
    else:
        east, = [row for row in rows if row["check"].endswith(":EAST")]
        assert not east["pass"], (mutation, rows)


def test_dimension_text_line_gap_uses_approved_one_mm_profile():
    asm = CompositeAssembler()
    for scale in (50, 75, 100, 150, 200, 250, 500):
        assert asm.doc.dimstyles.get(f"SCAFFOLD-DIM-ELEV-1-{scale}").dxf.dimgap >= 1.0
