"""A room too narrow for its caption is named beside the outlet plan."""
from __future__ import annotations

import io

import pytest
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.pdfmetrics import getAscentDescent
from shapely.geometry import box

from app.services.generators.receptacle_plan_generator import _name_outside

HOUSE = box(100, 100, 300, 300)
ROOM = box(180, 250, 210, 300)
WALLS = [(180, 250, 180, 300), (210, 250, 210, 300), (100, 300, 300, 300), (100, 250, 300, 250)]


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """These checks need no database."""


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
