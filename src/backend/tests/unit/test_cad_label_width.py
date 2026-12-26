"""Plan labels keep their place when a CAD program uses another font."""
import ezdxf
import pytest
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment as Align

from app.services.generators.cad_font_profile import apply_cad_font_style
from app.services.generators.cad_label_width import hold_label_widths, label_extents
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings


def ink(entity):
    box = bbox.extents([entity], fast=False)
    return (box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)


@pytest.fixture
def document():
    result = ezdxf.new("R2010")
    result.appids.add(APPID_SCAFFOLD)
    apply_cad_font_style(result, "SCAFFOLD-TEST")
    return result


@pytest.mark.parametrize("rotation", [0, 90, 200])
@pytest.mark.parametrize("side", ["LEFT", "CENTER", "RIGHT"])
def test_a_callout_keeps_its_place_and_records_its_width(document, side, rotation):
    text = document.layout("Layout1").add_text(
        "Dining Room", height=3.5, rotation=rotation, dxfattribs={"style": "SCAFFOLD-TEST"})
    text.set_placement((120., 80.), align=Align[side])
    text.set_xdata(APPID_SCAFFOLD, xdata_strings("SANITARY_ROOM_CALLOUT"))
    before = ink(text)
    hold_label_widths(document)
    hold_label_widths(document)
    kind, start, end = text.get_placement()
    assert kind == Align.FIT and start.distance(end) > 3.5
    assert text.dxf.text == "Dining Room" and text.dxf.height == 3.5
    assert ink(text) == pytest.approx(before, abs=1e-6)


def test_other_text_is_left_alone(document):
    space = document.modelspace()
    note = space.add_text("SCALE 1:100", height=3.5, dxfattribs={"style": "SCAFFOLD-TEST"})
    note.set_placement((10., 10.), align=Align.RIGHT)
    paragraph = space.add_mtext("General note", dxfattribs={"char_height": 3.5, "width": 60.})
    hold_label_widths(document)
    assert note.get_placement()[0] == Align.RIGHT and paragraph.dxf.width == 60.


def test_a_room_tag_keeps_only_its_own_line_breaks(document):
    tag = document.modelspace().add_mtext("Living Room", dxfattribs={
        "char_height": 150., "width": 900., "style": "SCAFFOLD-TEST"})
    tag.set_xdata(APPID_SCAFFOLD, xdata_strings("RCP_ROOM", "room_label_field=name"))
    hold_label_widths(document)
    assert tag.dxf.width == 0. and tag.text == "Living Room"


@pytest.mark.parametrize(("content", "lines"), [("Dining Room", 1), ("Dining\\PRoom", 2)],
                         ids=["one-line", "two-lines"])
def test_a_room_tag_is_measured_as_it_is_drawn(document, content, lines):
    from ezdxf.fonts import fonts

    tag = document.modelspace().add_mtext(content, dxfattribs={
        "char_height": 150., "width": 0., "style": "SCAFFOLD-TEST", "attachment_point": 1, "insert": (100., 900.)})
    font = fonts.make_font(document.styles.get("SCAFFOLD-TEST").dxf.font, 150.)
    drawn = label_extents(tag)
    assert drawn.size.x == pytest.approx(max(map(font.text_width, tag.plain_text().split("\n"))), rel=.002)
    assert (drawn.extmin.x, drawn.extmax.y) == pytest.approx((100., 900.))
    # The line pitch of MTEXT is 5/3 of the letter height.
    assert drawn.size.y == pytest.approx(150 * (1 + (lines - 1) * 5 / 3), rel=.35)
    assert tag.dxf.width == 0. and tag.text == content
