"""A room name that does not fit its room must not be printed inside another room."""
import io

from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.lighting_rcp_generator import LightingRCPGenerator

HALL = (50., 80., 110., 84.)
BELOW, ABOVE = (50., 30., 110., 80.), (50., 84., 110., 120.)


def outline(room):
    left, bottom, right, top = (value * mm for value in room)
    return [(left, bottom), (right, bottom), (right, top), (left, top)]


def place(others, page=(0., 0., 200., 150.)):
    """Return the box of the name and its leader, in millimetres."""
    occupied, segments = [], []
    walls = [(a, b) for room in (HALL, BELOW, ABOVE)
             for a, b in zip(outline(room), outline(room)[1:] + outline(room)[:1])]
    LightingRCPGenerator()._draw_plan_label(
        Canvas(io.BytesIO()), lines=["Hallway Floor 1"], anchor=(80 * mm, 82 * mm),
        allowed=tuple(value * mm for value in page), height_mm=2.65, occupied=occupied, segments=segments,
        room_label=True, room_label_leader=True, wall_segments=walls, other_rooms=others,
    )
    (name,) = occupied
    return [value / mm for value in name], segments


def inside(name, room):
    return name[0] < room[2] and room[0] < name[2] and name[1] < room[3] and room[1] < name[3]


def test_a_name_that_does_not_fit_goes_outside_the_other_rooms():
    crowded, _ = place(None)
    assert inside(crowded, BELOW) or inside(crowded, ABOVE)
    name, leader = place([outline(BELOW), outline(ABOVE)])
    assert not inside(name, BELOW) and not inside(name, ABOVE)
    assert leader[0][0] == (80 * mm, 82 * mm)


def test_a_page_without_free_space_still_prints_the_name():
    page = (50., 30., 110., 120.)
    name, leader = place([outline(BELOW), outline(ABOVE)], page)
    assert page[0] <= name[0] and name[2] <= page[2] and leader
