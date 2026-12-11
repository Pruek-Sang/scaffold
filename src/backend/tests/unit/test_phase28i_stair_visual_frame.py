"""Actual source frame overflow and paired PDF scale, no generator substitute."""
from dataclasses import asdict
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

import pymupdf
import pytest

from app.services.generators import drawing_conventions as conventions
from app.services.generators.base import GeneratorInput
from app.services.generators.dxf_generator import _floor_bounds_mm, _validate_rendered_bounds_fit_scale
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator

FIXTURE = Path(__file__).parents[1] / "fixtures/phase28i_stair_visual_frame_actual_source_20261025.zip"


def source():
    with ZipFile(FIXTURE) as archive:
        assert archive.namelist() == ["source-input.json"]
        raw = archive.read("source-input.json")
    assert hashlib.sha256(raw).hexdigest() == "d82bcac6537464e87bf8a716439b7325179453b329fb1b437831f3630cad9ebc"
    return GeneratorInput.from_dict(json.loads(raw))


def test_actual_room_only_frame_is_insufficient_for_rendered_stair_ink():
    data = source()
    floor = data.dxf_composition.floors[0]
    room_bounds = _floor_bounds_mm(floor)
    assert room_bounds == pytest.approx((5075., 7835., 13925., 21835.1), abs=1e-6)
    scale = conventions.select_floor_plan_drawing_scale(room_bounds, viewport_width_mm=400., viewport_height_mm=202.)
    assert scale == 100
    with pytest.raises(ValueError, match="Rendered floor-plan bounds"):
        _validate_rendered_bounds_fit_scale((0., 0., 11448., 20230.5), scale)


def test_actual_visual_source_frame_includes_stair_and_selects_a_fitting_scale():
    data = source()
    before = asdict(data)
    floor = data.dxf_composition.floors[0]
    assert hasattr(conventions, "floor_plan_visual_bounds"), "source scale omits the actual stair reservation"
    bounds = conventions.floor_plan_visual_bounds(_floor_bounds_mm(floor), floor_number=floor.floor_number,
                                                  stair_sources=data.dxf_composition.stair_sources)
    assert bounds == pytest.approx((5075., 3755., 13925., 21835.1), abs=1e-6)
    scale = conventions.select_floor_plan_drawing_scale(bounds, viewport_width_mm=400., viewport_height_mm=202.)
    assert scale == 150
    _validate_rendered_bounds_fit_scale((0., 0., 11448., 20230.5), scale)
    assert asdict(data) == before
    assert conventions.floor_plan_visual_bounds(_floor_bounds_mm(floor), floor_number=9,
        stair_sources=data.dxf_composition.stair_sources) == _floor_bounds_mm(floor)


@pytest.mark.asyncio
async def test_real_pdf_uses_stair_aware_paired_scale_without_changing_room_values():
    data = source()
    before = asdict(data)
    result = await FloorPlanPDFGenerator().generate(data)
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        assert len(document) == 2
        mm_to_points = 72. / 25.4
        for page, scale in zip(document, (75, 50), strict=True):
            assert page.rect.width / mm_to_points == pytest.approx(297, abs=0.01)
            assert page.rect.height / mm_to_points == pytest.approx(420, abs=0.01)
            assert f"SCALE 1:{scale}" in page.get_text()
        page = document[0]
        printed_values = " ".join(page.get_text().split())
        assert "Living Room 11.2 m²" in printed_values
        assert "2800 mm 4000 mm" in printed_values
        assert any(abs(path["rect"].width - 2800./75.*mm_to_points) < .01
                   and abs(path["rect"].height - 4000./75.*mm_to_points) < .01
                   and page.rect.contains(path["rect"])
                   for path in page.get_drawings()), "Physical Living Room outline does not match declared 1:75"
    assert result.metadata["drawing_scales"] == [75, 50]
    assert asdict(data) == before


@pytest.mark.parametrize("field,value", [("x_mm", math.nan), ("y_mm", True), ("width_mm", 0.), ("length_mm", -1.)])
def test_invalid_applicable_stair_source_is_not_silently_ignored(field, value):
    data = source()
    shaft = deepcopy(data.dxf_composition.stair_sources[0])
    shaft[field] = value
    with pytest.raises(ValueError, match="stair reservation source"):
        conventions.floor_plan_visual_bounds((0., 0., 10000., 10000.), floor_number=1, stair_sources=(shaft,))


def test_visual_frame_excludes_other_floor_stair_and_preserves_no_stair_source():
    data = source()
    bounds = (0., 0., 10000., 10000.)
    assert conventions.floor_plan_visual_bounds(bounds, floor_number=1) == bounds
    shaft = deepcopy(data.dxf_composition.stair_sources[0])
    shaft.update(bottom_floor_number=3, top_floor_number=4, x_mm=-50000., y_mm=-50000.)
    assert conventions.floor_plan_visual_bounds(bounds, floor_number=1, stair_sources=(shaft,)) == bounds
    assert conventions.floor_plan_visual_bounds(bounds, floor_number=3, stair_sources=(shaft,)) == (-50000., -50000., 10000., 10000.)


@pytest.mark.parametrize("floor", [0, True, 1.5])
def test_invalid_visual_floor_cannot_produce_a_scale(floor):
    with pytest.raises(ValueError, match="visual source"):
        conventions.floor_plan_visual_bounds((0., 0., 10000., 10000.), floor_number=floor)
