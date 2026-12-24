"""A-12 page-one projection mapping regression tests."""
import io

import pytest
from PIL import Image, ImageDraw

from app.services.generators.arch_3d_sheets_generator import (
    _project_cutaway_point,
    _rgb_reader,
)


def test_cutaway_projection_maps_crop_and_pdf_y_axis() -> None:
    projection = {
        "center": [10.0, 20.0, 3.0],
        "right": [1.0, 0.0, 0.0],
        "up": [0.0, 0.0, 1.0],
        "scale": 20.0,
        "cx": 100.0,
        "cy": 80.0,
    }
    assert _project_cutaway_point(
        (11.0, 20.0, 4.0), projection, [20, 10, 180, 150],
        (30.0, 40.0), 0.5,
    ) == pytest.approx((80.0, 85.0))


def test_cutaway_crop_reports_exact_reader_extent() -> None:
    image = Image.new("RGB", (200, 100), "white")
    ImageDraw.Draw(image).rectangle((40, 20, 159, 79), fill="black")
    data = io.BytesIO()
    image.save(data, format="PNG")
    crop: list[int] = []
    reader = _rgb_reader(data.getvalue(), crop_out=crop)
    assert crop == [38, 18, 162, 82]
    assert reader.getSize() == (124, 64)
    assert _rgb_reader(data.getvalue()).getSize() == reader.getSize()
