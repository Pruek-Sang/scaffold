"""Room names on the ceiling plan stay clear of the door swings."""
import ezdxf
from ezdxf import bbox

from app.services.generators.cad_font_profile import apply_cad_font_style
from app.services.generators.discipline_dxf_package import _reflow_room_annotations
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings


def ink(entities):
    box = bbox.extents(entities, fast=False)
    return box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y


def ceiling_plan(width, doors):
    document = ezdxf.new("R2010")
    document.appids.add(APPID_SCAFFOLD)
    apply_cad_font_style(document, "SCAFFOLD-TEST")
    space = document.modelspace()
    room = space.add_lwpolyline([(0, 0), (width, 0), (width, 1600), (0, 1600)], close=True,
                                dxfattribs={"layer": "A-CEIL"})
    room.set_xdata(APPID_SCAFFOLD, xdata_strings("RCP_ROOM", "room_id=hall"))
    labels = []
    for field, value, height, top in (("name", "Hallway Floor 1", 262.5, 1400), ("ceiling", "CLG 2.80m", 187.5, 1000)):
        label = space.add_mtext(value, dxfattribs={
            "layer": "A-ANNO", "char_height": height, "width": width - 360, "style": "SCAFFOLD-TEST"})
        label.set_location((180, top))
        label.set_xdata(APPID_SCAFFOLD, xdata_strings(
            "RCP_ROOM", "room_id=hall", f"room_label_field={field}", f"room_label_value={value}"))
        labels.append(label)
    block = document.blocks.new("DOOR")
    block.add_line((0, 0), (0, 900))
    block.add_arc((0, 0), 900, 0, 90)
    swings = [space.add_blockref("DOOR", (x, 350), dxfattribs={"layer": "A-DOOR"}) for x in doors]
    for swing in swings:
        swing.set_xdata(APPID_SCAFFOLD, xdata_strings("OPENING", "opening_type=door"))
    return [room, *labels, *swings], labels, swings


def test_a_room_name_moves_clear_of_the_door_swings():
    entities, labels, swings = ceiling_plan(8000, (300, 1500))
    _reflow_room_annotations(entities, clearance_mm=75, ceiling_plan=True, rcp_room_callouts=[])
    for label in labels:
        left, bottom, right, top = ink([label])
        assert 0 < left and right < 8000 and 0 < bottom and top < 1600
        for swing in swings:
            x0, y0, x1, y1 = ink(list(swing.virtual_entities()))
            assert right < x0 or left > x1 or top < y0 or bottom > y1


def test_a_room_name_without_a_clear_place_goes_to_the_side():
    entities, labels, _ = ceiling_plan(2600, (100, 1000, 1690))
    callouts = []
    _reflow_room_annotations(entities, clearance_mm=75, ceiling_plan=True, rcp_room_callouts=callouts)
    assert [(callout.name, callout.ceiling) for callout in callouts] == [("Hallway Floor 1", "CLG 2.80m")]
    assert not any(label.is_alive for label in labels)
