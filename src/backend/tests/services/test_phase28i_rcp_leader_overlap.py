"""Paper-coordinate leader constraints exercise the actual PDF label writer."""
import io

import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.lighting_rcp_generator import LightingRCPGenerator


def test_label_writer_rejects_shared_horizontal_and_vertical_departures():
    canvas = Canvas(io.BytesIO())
    segments = [((0, 30 * mm), (100 * mm, 30 * mm)),
                ((20 * mm, 0), (20 * mm, 100 * mm))]
    before = list(segments)
    occupied = []
    with pytest.raises(ValueError, match="RCP labels cannot fit readably"):
        LightingRCPGenerator()._draw_plan_label(
            canvas, lines=["L-C-01-7"], anchor=(20 * mm, 30 * mm),
            allowed=(60 * mm, 50 * mm, 100 * mm, 80 * mm), height_mm=2.5,
            occupied=occupied, segments=segments,
        )
    assert segments == before
    assert occupied == []


def test_label_writer_allows_isolated_perpendicular_crossing():
    canvas = Canvas(io.BytesIO())
    segments = [((40 * mm, 0), (40 * mm, 100 * mm))]
    occupied = []
    LightingRCPGenerator()._draw_plan_label(
        canvas, lines=["L-C-01-7"], anchor=(20 * mm, 30 * mm),
        allowed=(60 * mm, 50 * mm, 100 * mm, 80 * mm), height_mm=2.5,
        occupied=occupied, segments=segments,
    )
    assert len(occupied) == 1 and len(segments) > 1
    assert all(start != end for start, end in segments)
