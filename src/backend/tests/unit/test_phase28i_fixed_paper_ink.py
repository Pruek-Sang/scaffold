"""Prospective actual-DXF label occupancy cases; no renderer/router replacement."""
from dataclasses import asdict
import asyncio
import io
import math
from uuid import uuid4

import ezdxf
from ezdxf import bbox
from ezdxf.math import Vec2
import pytest
import pymupdf

from app.services.generators.base import DXFCompositionInput, DXFDeviceInput, DXFFloorInput, GeneratorInput
from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
from app.services.generators.discipline_dxf_package import (
    _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts,
)
from app.services.generators.cad_rendered_drafting_gate import _paper_to_model
from app.services.generators.dxf_generator import CompositeAssembler, ElectricalContributor
from app.services.generators.receptacle_plan_generator import ReceptaclePlanGenerator
from app.services.generators.sanitary_annotation_layout import (
    AnnotationRailCapacityExceeded, SanitaryPaperCallout, layout_sanitary_paper_callouts,
)


def metadata(entity):
    return dict(tag.value.split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in tag.value)


def test_receptacle_pdf_keeps_close_circuit_labels_distinct():
    room_id = str(uuid4())
    footprint = [(0., 0.), (8000., 0.), (8000., 5000.), (0., 5000.)]
    floor = DXFFloorInput(
        floor_id=uuid4(), floor_number=1, level_z_mm=0., footprint=footprint,
        rooms=[{"id": room_id, "name": "Kitchen", "type": "kitchen",
                "boundary_vertices": [{"x_mm": x, "y_mm": y} for x, y in footprint]}],
        wall_segments=[], openings=[],
    )
    devices = [
        DXFDeviceInput(
            id=uuid4(), device_type="receptacle", mounting="wall",
            x_mm=x_mm, y_mm=2000., label=f"R-C-0{index}-KITCHEN",
            floor_number=1, room_id=room_id, source_status="verified", requires_rcd=True,
            rcd_type="RCBO",
        )
        for index, x_mm in enumerate((2000., 2200.), start=1)
    ]
    composition = DXFCompositionInput(
        building_id=uuid4(), profile="house", floor_count=1, stair_shaft=None,
        riser_zones=[], source_status="verified", floors=[floor], devices=devices,
    )
    source = GeneratorInput(
        project_id=uuid4(), design_run_id=uuid4(), project_name="Tight outlet pair",
        project_code="E4-LAYOUT", spec_version=1, spec_json={}, dxf_composition=composition,
    )
    result = asyncio.run(ReceptaclePlanGenerator().generate(source))
    with pymupdf.open(stream=result.content, filetype="pdf") as document:
        page = document[0]
        first = page.search_for("R-C-01-KITCHEN / RCBO")
        second = page.search_for("R-C-02-KITCHEN / RCBO")
    assert len(first) == len(second) == 1
    assert not first[0].intersects(second[0])


@pytest.mark.parametrize("side", ["left", "right", "top", "bottom"])
@pytest.mark.parametrize("offset", [(0., 0.), (11., 7.)])
@pytest.mark.parametrize("twist", [0., 90.])
def test_device_name_must_reflow_around_fixed_north_text(side, offset, twist):
    assembler = CompositeAssembler()
    document, model = assembler.doc, assembler.msp
    layout = document.layouts.new("E-201-Z03")
    viewport = layout.add_viewport(center=(150+offset[0], 150+offset[1]), size=(200, 200),
        view_center_point=(0, 0), view_height=10000, dxfattribs={"status": 2, "view_twist_angle": twist})
    viewport.dxf.id = 2
    anchor_x, anchor_y = {"left": (53., 150.), "right": (247., 150.),
                          "top": (150., 247.), "bottom": (150., 53.)}[side]
    paper_anchor = (anchor_x+offset[0], anchor_y+offset[1])
    source_anchor = _paper_to_model(viewport, paper_anchor)
    device = {"id": "explicit-device", "device_type": "receptacle", "label": "R-01",
              "floor_number": 1, "x_mm": source_anchor[0], "y_mm": source_anchor[1]}
    ElectricalContributor().contribute(model, [device], 0, 0, "UNIT_SOURCE", 1)
    for entity in model:
        entity.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), (1000, "cad_sheet_id=E-201-Z03")])
    for entity in list(model.query("TEXT MTEXT")):
        model.delete_entity(entity)
    symbol, = model.query("INSERT")
    before = tuple(symbol.dxf.insert)
    if "PAPER-ARIAL" not in document.styles:
        document.styles.new("PAPER-ARIAL", dxfattribs={"font": "Arial.ttf"})
    north = layout.add_text("N", dxfattribs={"layer": "X-NORT", "height": 3.5, "style": "PAPER-ARIAL"})
    north_x, north_y = {"left": (40., 149.9), "right": (259., 149.9),
                        "top": (149., 260.4), "bottom": (149., 38.9)}[side]
    north.set_placement(Vec2(north_x+offset[0], north_y+offset[1]))
    north.set_xdata("SCAFFOLD", [(1000, "WCS_NORTH"), (1000, "north_component=label"),
        (1000, "coordinate_frame=PAPER_SPACE"), (1000, "north_vector=0,1"), (1000, "cad_sheet_id=E-201-Z03")])
    north_before = tuple(north.dxf.insert)
    callout = _PowerDevicePaperCallout(device["id"], "Receptacle outlet", device["label"],
        source_anchor, tuple(symbol.get_xdata("SCAFFOLD")))
    sheet = CadSheetContract("E-201-Z03", "E-201-Z03", "POWER PLAN", "power_plan", 1, (),
        "derived_preliminary", "1:50", viewport_policy=CadViewportPolicy(
            annotation_rail_width_mm=45., top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.))
    before_sheet = asdict(sheet)
    _draw_rcp_room_paper_callouts(layout, sheet, (), viewport, (callout,))
    assert tuple(symbol.dxf.insert) == before and tuple(north.dxf.insert) == north_before
    assert asdict(sheet) == before_sheet
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    paper = reopened.layout("E-201-Z03")
    actual_view, = paper.query("VIEWPORT")
    assert actual_view.dxf.view_height / actual_view.dxf.height == 50.
    fixed, = [entity for entity in paper.query("TEXT") if metadata(entity).get("north_component") == "label"]
    labels = [entity for entity in paper.query("TEXT") if metadata(entity).get("device_id") == device["id"]]
    assert {entity.dxf.text for entity in labels} == {"Receptacle outlet", "R-01"}
    fixed_bounds = bbox.extents([fixed], fast=False)
    assert fixed.dxf.text == "N" and tuple(fixed.dxf.insert) == north_before
    for label in labels:
        assert label.dxf.height == (3. if label.dxf.text == "Receptacle outlet" else 2.5)
        box = bbox.extents([label], fast=False)
        assert not (box.extmin.x < fixed_bounds.extmax.x and box.extmax.x > fixed_bounds.extmin.x
                    and box.extmin.y < fixed_bounds.extmax.y and box.extmax.y > fixed_bounds.extmin.y), "N2_FIXED_NORTH_TEXT_OVERLAP"
    assert len(paper.query("LWPOLYLINE")) == 1


def _options(rows):
    return dict(viewport_bounds=(0., 0., 100., 100.), rail_gutter_mm=7.,
                vertical_rail_width_mm=45., top_annotation_band_height_mm=20.,
                bottom_annotation_band_height_mm=32., label_height_mm=3.5,
                label_step_mm=11., follow_anchor_y=True, staircase_step_mm=.5,
                measured_label_widths_mm={row.source_id: 20. for row in rows},
                measured_label_vertical_bounds_mm={row.source_id: (-4.8, 3.2) for row in rows},
                allow_horizontal_reflow=True, prioritize_nearest_boundary=True)


@pytest.mark.parametrize("side", ["left", "right", "top", "bottom"])
def test_exhausted_fixed_text_domains_cannot_hide_or_relocate_the_source(side):
    rows = (SanitaryPaperCallout("a", "R-01", "device", (50., 50.), "Outlet"),)
    costs = {"a": {bank: 1. if bank == side else math.inf for bank in ("left", "right", "top", "bottom")}}
    with pytest.raises(AnnotationRailCapacityExceeded, match="a has no collision-free"):
        layout_sanitary_paper_callouts(rows, **_options(rows), side_travel_costs_mm=costs,
                                      fixed_text_bounds_mm=((-100., -100., 200., 200.),))
    assert rows[0].anchor == (50., 50.) and rows[0].display_id == "R-01"


@pytest.mark.parametrize("bad", [(0., 0., 0., 3.), (0., 2., 3., 1.),
                                 (0., 0., math.nan, 3.), (False, 0., 4., 3.), (0., 1., 2.)])
def test_fixed_text_domains_reject_invalid_measured_boxes(bad):
    rows = (SanitaryPaperCallout("a", "R-01", "device", (10., 50.), "Outlet"),)
    with pytest.raises(ValueError, match="fixed text bounds"):
        layout_sanitary_paper_callouts(rows, **_options(rows), fixed_text_bounds_mm=(bad,))


def test_fixed_text_reflow_preserves_source_order_pitch_and_staircase():
    rows = tuple(SanitaryPaperCallout(str(i), f"R-{i}", "device", (10., 70.-20*i), "Outlet") for i in range(3))
    costs = {row.source_id: {side: 1. if side == "left" else math.inf
                            for side in ("left", "right", "top", "bottom")} for row in rows}
    obstacle = (-29., 65., -6., 75.)
    options = {**_options(rows), "fixed_text_bounds_mm": (obstacle,), "side_travel_costs_mm": costs}
    placed = layout_sanitary_paper_callouts(rows, **options)
    assert placed == layout_sanitary_paper_callouts(tuple(reversed(rows)), **options)
    assert {row.callout for row in placed} == set(rows)
    ordered = sorted(placed, key=lambda row: -row.callout.anchor[1])
    for row in ordered:
        x, y = row.primary_position
        assert row.side == "left" and not (x-20. <= obstacle[2] and x >= obstacle[0]
            and y-4.8 <= obstacle[3] and y+3.2 >= obstacle[1])
    for first, second in zip(ordered, ordered[1:]):
        assert first.primary_position[1]-second.primary_position[1] >= 11.
        assert first.primary_position[0]-second.primary_position[0] == .5
