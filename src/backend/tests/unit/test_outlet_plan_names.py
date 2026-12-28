"""A room too narrow for its caption is named beside the outlet plan."""
from __future__ import annotations

import io

import pymupdf
import pytest
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.pdfmetrics import getAscentDescent
from shapely.geometry import LineString, Point, box

from app.services.generators.receptacle_plan_generator import (
    _fit_outlet_radius_mm,
    _name_outside,
    _place_short_tag,
    _short_tag_leader,
)

HOUSE = box(100, 100, 300, 300)
ROOM = box(180, 250, 210, 300)
WALLS = [(180, 250, 180, 300), (210, 250, 210, 300), (100, 300, 300, 300), (100, 250, 300, 250)]


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks need no database."""


def test_r26_avoids_the_existing_r25_leader() -> None:
    previous = LineString([(-2 * mm, -3.4 * mm), (2 * mm, -3.4 * mm)])
    canvas = Canvas(io.BytesIO())
    radius = 2.6 * mm

    def place(marks):
        occupied = []
        _place_short_tag(canvas, 0, 0, "R26", 8, occupied, -80, 80, -80, 80,
                         radius=radius, other_ink=marks)
        return _short_tag_leader(0, 0, radius, occupied[-1])

    direct = place([])
    rerouted = place([previous])
    assert direct is not None and direct.crosses(previous)
    assert rerouted is not None and rerouted.distance(previous) >= .5
    assert Point(rerouted.coords[0]).distance(Point(0, 0)) == pytest.approx(radius)


@pytest.mark.parametrize("mark", [
    LineString([(2.3 * mm, -10), (2.3 * mm, 10)]),
    box(-10, 2.3 * mm, 10, 20),
])
def test_r4_and_r35_fit_the_door_or_panel_without_shifting_the_outlet(mark) -> None:
    radius = _fit_outlet_radius_mm((0, 0), 2.6, [mark])
    assert 1.5 <= radius < 2.6
    assert Point(0, 0).distance(mark) - radius * mm - .55 / 2 == pytest.approx(.15 * mm)
    assert _fit_outlet_radius_mm((0, 0), 2.6, []) == 2.6
    assert _fit_outlet_radius_mm((0, 0), 2.6, [Point(mm, 0)]) == 2.6


def _place(marks, limits=(50, 50, 350, 350)):
    occupied = [*WALLS, *marks]
    before = len(occupied)
    placed = _name_outside(Canvas(io.BytesIO()), "Utility Room", ROOM, HOUSE, 10.5, occupied, len(WALLS), limits)
    return placed, occupied[before:]


@pytest.mark.parametrize("marks", [[], [(185, 306, 330, 320)], [(182, 252, 200, 298)]])
def test_the_name_stays_clear_of_the_plan_and_of_other_marks(marks, monkeypatch) -> None:
    placed, added = _place(marks)
    assert placed and len(added) == 1
    label = box(*added[0])
    assert label.disjoint(HOUSE) and box(50, 50, 350, 350).covers(label)
    assert all(label.disjoint(box(*mark)) for mark in marks)

    canvas = Canvas(io.BytesIO())
    bounds = [*WALLS, *marks]
    ink = []

    def remember(x, y, text):
        font, size = canvas._fontname, canvas._fontsize
        ascent, descent = getAscentDescent(font, size)
        half_width = canvas.stringWidth(text, font, size) / 2
        ink.append((text, box(x - half_width, y + descent, x + half_width, y + ascent)))

    monkeypatch.setattr(canvas, "drawCentredString", remember)
    assert _name_outside(canvas, "ห้องซักล้าง", ROOM, HOUSE, 10.5, bounds, len(WALLS),
                         (50, 50, 350, 350), subtitle="2 outlets")
    label = box(*bounds[-1])
    assert [text for text, _ in ink] == ["ห้องซักล้าง", "2 outlets"]
    assert label.disjoint(HOUSE) and all(label.disjoint(box(*mark)) for mark in marks)
    assert all(label.contains(line) for _, line in ink)
    assert ink[0][1].bounds[1] > ink[1][1].bounds[3]


def test_a_name_without_a_clear_place_is_not_forced_onto_the_plan() -> None:
    assert _place([], limits=(95, 95, 305, 305)) == (False, [])
    assert _place([ROOM.bounds]) == (False, [])


@pytest.mark.parametrize("limits", [(0, 175, 455, 230), (155, 175, 610, 230)])
def test_hallway_name_and_outlet_count_can_point_to_either_clear_end(limits) -> None:
    """The door swings block the long route to the centre on both hands of the plan."""
    hall = box(155, 180, 455, 225)
    house = box(155, 100, 455, 300)
    walls = [(155, 100, 155, 300), (455, 100, 455, 300)]
    swings = [(194, 185, 226, 225), (384, 185, 416, 225)]
    outlets = [(166, 181, 183, 192), (425, 216, 446, 224)]
    occupied = [*walls, *swings, *outlets]
    data = io.BytesIO()
    canvas = Canvas(data, pagesize=(610, 400))
    assert _name_outside(canvas, "Hallway Floor 1", hall, house, 10.5, occupied, len(walls),
                         limits, subtitle="2 outlets")
    canvas.save()
    label = box(*occupied[-1])
    assert label.disjoint(house) and box(*limits).covers(label)
    with pymupdf.open(stream=data.getvalue(), filetype="pdf") as pdf:
        page = pdf[0]
        text = page.get_text()
        assert "Hallway Floor 1" in text and "2 outlets" in text
        lines = [item for path in page.get_drawings() for item in path["items"] if item[0] == "l"]
        assert len(lines) == 1
        _, start, end = lines[0]
        dot = Point(start.x, page.rect.height - start.y)
        leader = LineString([dot, (end.x, page.rect.height - end.y)])
        assert hall.buffer(-1.35 * mm).contains(dot)
        assert leader.distance(label) < .01
        assert all(leader.disjoint(box(*mark)) for mark in swings + outlets)
