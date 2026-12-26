"""Room names on the ceiling plan stay clear of the door swings."""
import ezdxf
import pytest
from ezdxf import bbox

from app.services.generators.cad_font_profile import apply_cad_font_style
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import (
    _draw_rcp_room_paper_callouts,
    _paper_space_point,
    _rcp_room_edges,
    _RcpRoomPaperCallout,
    _reflow_room_annotations,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings
from app.services.generators.orthogonal_annotation_route import AnnotationRouteRequest, route_orthogonal_annotations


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


@pytest.mark.parametrize("floor", [1, 2])
def test_rcp_leader_changes_anchor_to_clear_a_door_leaf_and_swing(floor):
    doc = ezdxf.new("R2010")
    doc.appids.add(APPID_SCAFFOLD)
    sid = f"E-10{floor}"
    layout = doc.layouts.new(sid)
    vp = layout.add_viewport(center=(210, 190), size=(300, 160),
                             view_center_point=(2500, 2000), view_height=8000)
    sheet = CadSheetContract(sid, sid, "LIGHTING RCP", "lighting_rcp", floor, (),
                             "derived_preliminary", "1:50",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
    block = doc.blocks.new("SWING")
    block.add_line((0, 0), (0, 900))
    block.add_arc((0, 0), 900, 90, 180)
    swing = doc.modelspace().add_blockref("SWING", (0, 1550), dxfattribs={"layer": f"A-DOOR-F{floor}-RCP"})
    swing.set_xdata(APPID_SCAFFOLD, xdata_strings("OPENING", "opening_type=door", f"cad_sheet_id={sid}"))
    blocked, free = (0., 2000.), (0., 1000.)
    room = _RcpRoomPaperCallout("hall", "Hall", "CLG VERIFY", blocked,
                                ((1000, "room_id=hall"),), (blocked, free))
    _draw_rcp_room_paper_callouts(layout, sheet, (room,), vp)
    leader, = layout.query("LWPOLYLINE")
    points = list(leader.get_points("xy"))
    assert tuple(points[0]) == pytest.approx(_paper_space_point(vp, free))
    assert swing.is_alive
    for part in swing.virtual_entities():
        x0, y0, x1, y1 = ink([part])
        left, bottom = _paper_space_point(vp, (x0, y0))
        right, top = _paper_space_point(vp, (x1, y1))
        for a, b in zip(points, points[1:]):
            assert (max(a[0], b[0]) < left or min(a[0], b[0]) > right
                    or max(a[1], b[1]) < bottom or min(a[1], b[1]) > top)


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("rotation", [0, 90])
def test_hall_leader_leaves_room_edge_without_following_bedroom_wall(side, rotation):
    doc = ezdxf.new("R2010")
    doc.appids.add(APPID_SCAFFOLD)
    vp = doc.layout().add_viewport(center=(150, 150), size=(260, 260), view_center_point=(0, 0), view_height=19500)
    vp.dxf.view_twist_angle = rotation
    hall = doc.modelspace().add_lwpolyline(
        [(0, -300), (0, 900), (-side * 7050, 900), (-side * 7050, -300)], close=True)
    hall.set_xdata(APPID_SCAFFOLD, xdata_strings("RCP_ROOM", "room_id=hall"))
    wall = doc.modelspace().add_line((0, -300), (0, -3500), dxfattribs={"layer": "A-WALL-F1-RCP"})
    edges = (*_rcp_room_edges(hall, vp), *_rcp_room_edges(wall, vp))
    assert len(edges) == 5
    start = _paper_space_point(vp, (0, 0))
    x, y = start
    # A cheaper L-shaped path can run right along the wall if only
    # text and doors are checked. Both the hint and the search must reject it.
    finish = (x + 85 * side, y - 30)
    elbow = (x, finish[1]) if rotation == 0 else (finish[0], y)
    bad = (start, elbow, finish)
    request = AnnotationRouteRequest("hall", (start,), finish, (), preferred_routes=(bad,),
                                     parallel_obstacles=edges)
    path = route_orthogonal_annotations([request], bounds=(0, 0, 300, 300))["hall"]
    assert path[0] == start and path[-1] == finish and path != bad
    assert path[1][1 if rotation == 0 else 0] == start[1 if rotation == 0 else 0]
