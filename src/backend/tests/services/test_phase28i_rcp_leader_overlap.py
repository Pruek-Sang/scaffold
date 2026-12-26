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
    anchor = (20 * mm, 30 * mm)
    LightingRCPGenerator()._draw_plan_label(
        canvas, lines=["L-C-01-7"], anchor=anchor,
        allowed=(60 * mm, 50 * mm, 100 * mm, 80 * mm), height_mm=2.5,
        occupied=occupied, segments=segments,
    )
    # The two elbows would both retrace existing ink. Only a single,
    # non-axis-aligned segment can reach the label without sharing a span.
    assert segments[:2] == before
    ((start, end),) = segments[2:]
    assert start == anchor and end[0] > start[0] and end[1] > start[1]
    (left, bottom, right, top), = occupied
    assert 60 * mm < left < right < 100 * mm and 50 * mm < bottom < top < 80 * mm
    assert end[0] == pytest.approx(left - mm) and bottom <= end[1] <= top


def test_label_writer_rejects_shared_elbows_when_diagonal_is_also_blocked():
    canvas = Canvas(io.BytesIO())
    segments = [((0, 30 * mm), (100 * mm, 30 * mm)),
                ((20 * mm, 0), (20 * mm, 100 * mm))]
    before = list(segments)
    barrier = (35 * mm, 29 * mm, 48 * mm, 81 * mm)
    occupied = [barrier]
    with pytest.raises(ValueError, match="RCP labels cannot fit readably"):
        LightingRCPGenerator()._draw_plan_label(
            canvas, lines=["L-C-01-7"], anchor=(20 * mm, 30 * mm),
            allowed=(60 * mm, 50 * mm, 100 * mm, 80 * mm), height_mm=2.5,
            occupied=occupied, segments=segments,
        )
    assert segments == before
    assert occupied == [barrier]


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
