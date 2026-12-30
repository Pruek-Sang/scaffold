"""Regression coverage for power-plan room labels beside door leaves."""
import ezdxf
import pytest
from ezdxf import bbox

from app.services.generators.cad_font_profile import apply_cad_font_style
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.cad_truth_gate import _verify_rcp_room_annotations
from app.services.generators.discipline_dxf_package import (
    _draw_rcp_room_paper_callouts,
    _reflow_room_annotations,
)
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, xdata_strings


def _power_room(width):
    doc = ezdxf.new("R2010")
    doc.appids.add(APPID_SCAFFOLD)
    apply_cad_font_style(doc, "SCAFFOLD-TEST")
    doc.layers.add("A-ROOM-F1-PWR")
    doc.layers.add("A-DOOR-F1-PWR")
    model = doc.modelspace()
    layout = doc.layouts.new("E-201")
    layout.add_viewport(center=(210, 190), size=(300, 160),
                        view_center_point=(width / 2, 800), view_height=8000)
    outline = [(0, 0), (width, 0), (width, 1600), (0, 1600)]
    room = model.add_lwpolyline(outline, close=True, dxfattribs={"layer": "A-ROOM-F1-PWR"})
    tags = ["ROOM", "room_id=hall", "cad_sheet_id=E-201"]
    room.set_xdata(APPID_SCAFFOLD, xdata_strings(*tags))
    area = f"{width * 1600 / 1_000_000:.1f} m2"
    for field, value, height, top in (("name", "Hall", 175, 1150), ("area", area, 125, 750)):
        label = model.add_mtext(value, dxfattribs={
            "layer": "A-ROOM-F1-PWR", "char_height": height, "width": 0, "style": "SCAFFOLD-TEST",
        })
        label.set_location((width / 2 - 200, top))
        label.set_xdata(APPID_SCAFFOLD, xdata_strings(
            *tags, f"room_label_field={field}", f"room_label_value={value}"))
    door = model.add_arc((width / 2 - 450, 350), 900, 0, 90, dxfattribs={"layer": "A-DOOR-F1-PWR"})
    door.set_xdata(APPID_SCAFFOLD, xdata_strings("OPENING", "opening_type=door", "cad_sheet_id=E-201"))
    return doc, outline, area


def _room_checks(doc, outline):
    checks, errors = [], []
    _verify_rcp_room_annotations(
        document=doc, file_name="E-ELECTRICAL.dxf",
        composition={"floors": [{"floor_number": 1, "rooms": [
            {"id": "hall", "name": "Hall", "boundary_vertices": outline},
        ]}]},
        contract={"sheets": [{"sheet_id": "E-201", "model_kind": "power_plan", "floor_number": 1,
                              "viewport_policy": {"annotation_rail_width_mm": 50}}]},
        building_rotation_deg=0, tolerance_mm=0.5, checks=checks, errors=errors, power_plan=True,
    )
    assert len(checks) == 5
    return errors


@pytest.mark.parametrize("width,external", [(4800, False), (1500, True)])
def test_power_door_swing_preserves_room_labels_on_readback(tmp_path, width, external):
    doc, outline, area = _power_room(width)
    assert any("label_clearance" in error for error in _room_checks(doc, outline))
    deferred = []
    _reflow_room_annotations(list(doc.modelspace()), clearance_mm=50, power_plan=True,
                             architectural_room_callouts=deferred)
    assert len(deferred) == int(external)
    layout = doc.layouts.get("E-201")
    viewport, = layout.query("VIEWPORT")
    sheet = CadSheetContract("E-201", "E-201", "POWER", "power_plan", 1, (),
                             "derived_preliminary", "1:50",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
    _draw_rcp_room_paper_callouts(layout, sheet, deferred, viewport)
    target = tmp_path / "power.dxf"
    doc.saveas(target)
    restored = ezdxf.readfile(target)
    paper = restored.layouts.get("E-201")
    model = restored.modelspace()
    labels = list((paper if external else model).query("MTEXT TEXT"))
    assert sorted(e.plain_text() for e in labels) == sorted(["Hall", area])
    assert not (model if external else paper).query("MTEXT TEXT")
    if external:
        assert len(paper.query("LWPOLYLINE")) == len(paper.query("CIRCLE")) == 1
    else:
        swing = bbox.extents(model.query("ARC"))
        for label in labels:
            bounds = bbox.extents([label])
            assert (bounds.extmax.x < swing.extmin.x or bounds.extmin.x > swing.extmax.x
                    or bounds.extmax.y < swing.extmin.y or bounds.extmin.y > swing.extmax.y)
    assert not _room_checks(restored, outline)
