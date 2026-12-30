"""Door and window numbers on the CAD plan belong to their symbols."""
from io import StringIO

import ezdxf
import pytest
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import Vec3
from ezdxf.lldxf.tagger import ascii_tags_loader
from ezdxf.lldxf.tags import group_tags

from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings
from app.services.generators.dxf_instance_attributes import OPENING_ATTRS, add_properties
from app.services.generators.opening_marks import HEIGHT_MM, print_opening_marks


def plan(crowded: bool = False):
    document = ezdxf.new("R2010")
    document.appids.add(APPID_SCAFFOLD)
    space = document.modelspace()
    block = document.blocks.new("WINDOW")
    block.add_line((-450., 0.), (450., 0.), dxfattribs={"layer": "0"})
    for y in (-75., 75.):
        space.add_line((-3000., y), (3000., y))
        space.add_line((4000. + y, -3000.), (4000. + y, 3000.))
    # A dimension text sits where the first number would go.
    space.add_text("1200", height=180.).set_placement((-200., -300.))
    if crowded:
        for step in range(-40, 41):
            space.add_line((-6000., step * 100.), (6000., step * 100.))
    for number, at, rotation in (("W101", (0., 0.), 0.), ("W102", (4000., 0.), 90.), ("", (2000., 0.), 0.)):
        symbol = space.add_blockref("WINDOW", at, dxfattribs={"rotation": rotation, "layer": "A-WIND"})
        data = xdata_strings("OPENING", f"opening_tag={number}", "span_mm=900", "opening_type=window")
        symbol.set_xdata(APPID_SCAFFOLD, data)
        add_properties(symbol, OPENING_ATTRS, data, 900., 150.)
    return space


def shown(space):
    return [(symbol, tag) for symbol in space.query("INSERT") for tag in symbol.attribs if not tag.is_invisible]


@pytest.mark.parametrize("crowded", [False, True])
def test_every_numbered_opening_prints_its_number_clear_of_other_text(crowded):
    space = plan(crowded)
    # A final dimension block and a room label occupy two likely TAG lanes.
    # Use the measured 3300 span and 1:75 text heights from the A-201 sheets.
    dimension = space.add_linear_dim(
        base=(0., 250.), p1=(-1650., 0.), p2=(1650., 0.),
        override={"dimtxt": 187.5, "dimtad": 0, "dimdec": 0},
    )
    dimension.render()
    room = space.add_mtext("Kitchen", dxfattribs={"insert": (4000., 90.), "char_height": 262.5})
    frame = (-3000., -3000., 6000., 3000.)
    print_opening_marks(list(space), frame=frame, minimum_height_mm=75 * 2.5)
    marks = shown(space)
    assert [tag.dxf.text for _, tag in marks] == ["W101", "W102"]
    boxes = [bbox.extents([entity]) for entity in [tag for _, tag in marks] + list(space.query("TEXT"))]
    assert not any(a.has_intersection(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    if not crowded:
        lines = [bbox.extents([line]) for line in space.query("LINE")]
        assert not any(box.has_overlap(line) for box in boxes[:2] for line in lines)
    assert all(tag.dxf.height == 187.5 and -90. <= tag.dxf.rotation <= 90. for _, tag in marks)
    numbers = [p for p in dimension.dimension.virtual_entities() if p.dxftype() in {"MTEXT", "TEXT"}]
    assert numbers
    for mark in boxes[:2]:
        assert frame[0] <= mark.extmin.x < mark.extmax.x <= frame[2]
        assert frame[1] <= mark.extmin.y < mark.extmax.y <= frame[3]
        assert all(not mark.has_overlap(bbox.extents([text])) for text in [*numbers, room])


def attribute_owners(space):
    """Read each owner from the saved text. Loading the file with ezdxf would repair a wrong owner."""
    stream = StringIO()
    space.doc.write(stream)
    records = [{tag.code: tag.value for tag in reversed(group)}
               for group in group_tags(ascii_tags_loader(StringIO(stream.getvalue())))]
    return {record[5]: record[330] for record in records if record[0] == "ATTRIB"}


def test_the_number_follows_a_moved_symbol():
    space = plan()
    parents = {tag.dxf.handle: symbol.dxf.handle for symbol in space.query("INSERT") for tag in symbol.attribs}
    assert len(parents) == 3 * len(OPENING_ATTRS)
    # Every property starts hidden and belongs to its symbol, not to the layout.
    assert not shown(space)
    assert {tag.dxf.handle: tag.dxf.owner for symbol in space.query("INSERT") for tag in symbol.attribs} == parents
    assert attribute_owners(space) == parents
    print_opening_marks(list(space))
    # Printing a number changes neither the shown nor the hidden owners.
    assert len(shown(space)) == 2
    assert attribute_owners(space) == parents
    symbol, tag = shown(space)[0]
    assert tag.dxf.height == HEIGHT_MM
    before = tag.dxf.align_point - symbol.dxf.insert
    symbol.translate(500., 250., 0.)
    assert (tag.dxf.align_point - symbol.dxf.insert).isclose(before)


def test_a_plan_with_no_readable_place_is_refused():
    space = plan()
    space.add_text("X" * 40, height=6000.).set_placement((-20000., -3000.))
    with pytest.raises(ValueError, match="No readable place for opening mark W101"):
        print_opening_marks(list(space))


@pytest.mark.parametrize("bearing", [0., 35., 90., 135., 270.])
def test_opening_mark_keeps_its_printed_centre_with_baseline_only_attrib(bearing, monkeypatch):
    monkeypatch.setattr("app.services.generators.opening_marks._spots", lambda *_: [(450., -400., False)])
    space = plan()
    symbol = space.query("INSERT")[0]
    symbol.dxf.rotation = bearing
    height = 187.5
    print_opening_marks([symbol], minimum_height_mm=height)
    tag = symbol.get_attrib("TAG")
    assert tag.get_align_enum() == TextEntityAlignment.CENTER
    # Verify the reserved centre after converting from the rotated text baseline.
    expected = symbol.matrix44().transform((0., -400., 0.))
    printed = tag.dxf.align_point + Vec3(0., height / 2, 0.).rotate_deg(tag.dxf.rotation)
    assert printed.isclose(expected, abs_tol=1e-6)
