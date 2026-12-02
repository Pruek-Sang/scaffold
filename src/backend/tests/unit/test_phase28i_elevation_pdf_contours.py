"""A2 contour readback compares actual corners and rejects same-bounds changes."""

from io import BytesIO

import pymupdf
import pytest
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.elevation_pdf_contour_proof import (
    contour_bounds,
    read_closed_pdf_contours,
    register_facade_contours,
)


WALL = ((0., 0.), (5000., 0.), (5000., 2800.), (900., 2800.), (900., 2600.), (0., 2600.))
SLAB = ((0., 2800.), (5000., 2800.), (5000., 2950.), (0., 2950.))
FACTOR = 72 / 25.4 / 75
ORIGIN = (92., 403.)


def _drawn_contours(*, notch_mm=900., closed=True, split_edge=False, duplicate=False):
    pdf_bytes = BytesIO()
    page_height = 650.
    canvas = Canvas(pdf_bytes, pagesize=(900., page_height))
    canvas.setStrokeGray(.05)

    def draw_ring(ring, *, close_path=True):
        path = canvas.beginPath()
        for index, (x, z) in enumerate(ring):
            (path.lineTo if index else path.moveTo)(ORIGIN[0] + x * FACTOR, page_height - ORIGIN[1] + z * FACTOR)
        if close_path:
            path.close()
        canvas.drawPath(path)

    wall = (*WALL[:3], (notch_mm, 2800.), (notch_mm, 2600.), WALL[-1])
    if split_edge:
        wall = ((3000., 0.), *wall[1:], wall[0])
    draw_ring(wall, close_path=closed)
    draw_ring(SLAB)
    if duplicate:
        draw_ring(wall)
    canvas.save()
    with pymupdf.open(stream=pdf_bytes.getvalue(), filetype="pdf") as pdf:
        return read_closed_pdf_contours(pdf[0].get_drawings())


@pytest.mark.parametrize("split_edge", [False, True])
def test_elevation_registration_recovers_true_stepped_contour(split_edge):
    observed = _drawn_contours(split_edge=split_edge)
    assert len(observed) == 2
    origin, bounds, _candidates, valid = register_facade_contours([WALL, SLAB], observed, FACTOR)
    assert origin == pytest.approx(ORIGIN, abs=.002)
    assert len(bounds) == 2 and valid == 1


def test_elevation_registration_rejects_25_mm_notch_shift_with_identical_bounds():
    original = _drawn_contours()
    altered = _drawn_contours(notch_mm=925.)
    assert [contour_bounds(ring) for ring in original] == [contour_bounds(ring) for ring in altered]
    assert register_facade_contours([WALL, SLAB], altered, FACTOR)[0] is None


@pytest.mark.parametrize("options", [{"closed": False}, {"duplicate": True}])
def test_elevation_registration_rejects_open_or_duplicate_wall(options):
    observed = _drawn_contours(**options)
    assert register_facade_contours([WALL, SLAB], observed, FACTOR)[0] is None
