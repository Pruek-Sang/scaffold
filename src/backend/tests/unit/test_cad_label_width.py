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
    from io import StringIO

    from app.services.generators.cad_label_width import scale_bar_ticks_aligned
    from app.services.generators.dxf_generator import DXFGenerator

    space = document.modelspace()
    note = space.add_text("SCALE 1:100", height=3.5, dxfattribs={"style": "SCAFFOLD-TEST"})
    note.set_placement((10., 10.), align=Align.RIGHT)
    paragraph = space.add_mtext("General note", dxfattribs={"char_height": 3.5, "width": 60.})
    hold_label_widths(document)
    assert note.get_placement()[0] == Align.RIGHT and paragraph.dxf.width == 60.

    # Read the written paper-space coordinates after the final font pass.
    for scale in (25, 50, 75, 100, 150, 200, 250, 500):
        layout = document.layouts.new(f"S{scale}")
        DXFGenerator()._draw_scale_bar(layout, 12.5, 20., "test", scale)
    hold_label_widths(document)
    data = StringIO()
    document.write(data)
    data.seek(0)
    reopened = ezdxf.read(data)
    for scale in (25, 50, 75, 100, 150, 200, 250, 500):
        layout = reopened.layout(f"S{scale}")
        bars = list(layout.query('LWPOLYLINE[layer=="X-SCBAR"]'))
        labels = list(layout.query('TEXT[layer=="X-SCBAR"]'))
        digits = [label for label in labels if label.dxf.text.isdigit()]
        assert len(bars) == 5
        assert [digit.dxf.text for digit in digits] == list("012345")
        assert all(label.has_xdata(APPID_SCAFFOLD) for label in labels)
        assert " ".join(label.dxf.text for label in labels) == f"0 1 2 3 4 5 m SCALE 1:{scale}"
        for i, digit in enumerate(digits):
            align, anchor, _ = digit.get_placement()
            assert align == Align.CENTER
            assert anchor.x == pytest.approx(12.5 + i * 1000 / scale)
            assert 10.0 < anchor.y < 20.0
        assert scale_bar_ticks_aligned(bars, labels)
        digits[3].translate(1., 0., 0.)
        assert not scale_bar_ticks_aligned(bars, labels)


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


@pytest.mark.parametrize("field", ["DEVICE", "room_label_field=area"])
def test_power_labels_keep_the_planned_width_in_fallback_fonts(document, field):
    space = document.modelspace()
    for layer, expected in [("E-POWER-F1-PWR", Align.FIT), ("E-POWER-F1-RCP", Align.LEFT)]:
        label = space.add_text("R-C-05-3" if field == "DEVICE" else "12.0 m2", height=250.,
                               dxfattribs={"layer": layer, "style": "SCAFFOLD-TEST"})
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("DEVICE") if field == "DEVICE" else xdata_strings("ROOM", field))
        before = ink(label)
        hold_label_widths(document)
        hold_label_widths(document)
        assert label.get_placement()[0] == expected
        assert ink(label) == pytest.approx(before, abs=1e-6)


def test_power_room_clearance_includes_the_full_line_in_a_wider_font(document):
    from app.services.generators.discipline_dxf_package import _room_ink_bounds

    label = document.modelspace().add_mtext("Dining Room", dxfattribs={
        "layer": "A-ROOM-F1-PWR", "char_height": 350., "style": "SCAFFOLD-TEST",
        "attachment_point": 1, "insert": (100., 800.),
    })
    label.set_xdata(APPID_SCAFFOLD, xdata_strings("ROOM", "room_label_field=name"))
    assert _room_ink_bounds([label])[2] >= 100. + 350. * len("Dining Room") * .85
    assert label.text == "Dining Room" and label.dxf.char_height == 350.


@pytest.mark.parametrize("field", ["name", "ceiling"])
def test_rcp_width_preserves_manual_breaks_and_height_on_repeated_writes(document, field):
    label = document.modelspace().add_mtext(r"Entry\PHall", dxfattribs={
        "layer": "A-ANNO-F1-RCPFULLDETAIL", "char_height": 175., "style": "SCAFFOLD-TEST"})
    label.set_xdata(APPID_SCAFFOLD, xdata_strings("RCP_ROOM", f"room_label_field={field}"))
    hold_label_widths(document)
    hold_label_widths(document)
    assert label.text.count(r"\W") == 1
    assert label.plain_text() == "Entry\nHall"
    assert label.dxf.char_height == 175. and label.dxf.width == 0.
