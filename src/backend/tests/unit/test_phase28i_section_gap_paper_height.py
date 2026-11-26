"""Generated joinery warnings checked in actual viewport paper units."""
from copy import deepcopy
from dataclasses import asdict

import ezdxf
import pytest
from app.services.calculators.opening_layout import OpeningAssemblyProfile
from app.services.generators.base import DXFSectionLineInput
from app.services.generators.cad_truth_gate import _verify_section_joinery
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_section_elevation_views import (
    draw_section_views,
    fit_section_gap_notes,
)

from tests.services.test_phase28_architectural_dxf_views import _architectural_input


def source(scale, paper_height):
    floor = deepcopy(_architectural_input().dxf_composition.floors[0])
    wall, opening = floor.wall_segments[0], floor.openings[0]
    wall.update(thickness_mm=150)
    opening.update(position_along_wall_mm=2400, width_mm=1200, height_mm=1200, sill_height_mm=900)
    opening["properties"] = {"assembly_profile": OpeningAssemblyProfile(
        "owned-face-without-depth", "window", 40, 25, 50, 2, True).as_dict()}
    floor.wall_segments, floor.openings = [wall], [opening]
    cut = DXFSectionLineInput(section_id="CUT", start_x_mm=2700, start_y_mm=-1000,
        end_x_mm=2700, end_y_mm=1000, view_direction="NORTH", source_status="calculated")
    doc = ezdxf.new()
    doc.appids.new(APPID_SCAFFOLD)
    for layer in ("A-ELEV", "A-ANNO", "A-WALL", "A-WIND"):
        doc.layers.new(layer)
    draw_section_views(doc.modelspace(), [floor], None, None, [cut], offset_x=2000, offset_y=1000, audit_tag="unit-paper")
    fit_section_gap_notes(list(doc.modelspace()), scale)
    notes = [e for e in doc.modelspace() if e.has_xdata(APPID_SCAFFOLD)
             and "SECTION_OPENING_ASSEMBLY_GAP" in {t.value for t in e.get_xdata(APPID_SCAFFOLD)}]
    (note,) = notes
    note.dxf.height = paper_height*scale
    note.set_xdata(APPID_SCAFFOLD, [*note.get_xdata(APPID_SCAFFOLD), (1000, "cad_sheet_id=A-501")])
    layout = doc.layouts.new("A-501")
    viewport = layout.add_viewport(center=(250, 250), size=(500, 500), view_center_point=(3000, 0),
                                   view_height=500*scale, status=2)
    assert viewport.dxf.view_height/viewport.dxf.height == scale
    return doc, {"floors": [asdict(floor)], "section_lines": [asdict(cut)]}


@pytest.mark.parametrize("scale", [25., 50., 75., 150.])
@pytest.mark.parametrize("paper_height,expected", [(2.5, True), (2.49, False)])
def test_joinery_gap_uses_paper_minimum_not_a_fixed_model_height(scale, paper_height, expected):
    doc, composition = source(scale, paper_height)
    checks, errors = [], []
    _verify_section_joinery(document=doc, file_name="A-ARCH.dxf", composition=composition,
                           tolerance_mm=.01, checks=checks, errors=errors)
    (row,) = [r for r in checks if r["check"].endswith(":section_joinery:CUT")]
    assert row["pass"] is expected, errors
    if not expected:
        assert "section assembly gap is false, missing or unreadable" in ";".join(errors)


def test_joinery_gap_rejects_actual_viewport_reduction_without_changing_text():
    doc, composition = source(75., 2.5)
    viewport, = [v for v in doc.layouts.get("A-501").query("VIEWPORT") if v.dxf.id > 1]
    viewport.dxf.view_height *= 2
    checks, errors = [], []
    _verify_section_joinery(document=doc, file_name="A-ARCH.dxf", composition=composition,
                           tolerance_mm=.01, checks=checks, errors=errors)
    assert any(r["check"].endswith(":section_joinery:CUT") and not r["pass"] for r in checks), errors
