"""Phase 28 MEP-to-DXF parity and variation oracles."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import re
import uuid
import zipfile
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import ezdxf
import fitz
import pytest
from ezdxf import bbox
from ezdxf.lldxf.const import VSF_NON_RECTANGULAR_CLIPPING, VSF_PERSPECTIVE_MODE
from openpyxl import load_workbook
from pypdf import PdfReader

from app.services.calculators.layout_engine import (
    generate_layout,
    select_layout_variant,
)
from app.services.calculators.orchestrator import calculate_house
from app.services.calculators.room_program import build_residential_room_program
from app.services.cross_artifact_trace import (
    build_electrical_artifact_trace,
    build_engineer_package_parity,
    sanitary_slope_percent,
)
from app.services.design_runs import _attach_calculation_evidence
from app.services.electrical_placement_model import build_electrical_placement_model
from app.services.exports import _map_dxf_composition
from app.services.generators.base import (
    DXFCompositionInput,
    DXFFixtureInput,
    DXFFloorInput,
    DXFFootingInput,
    DXFRoofInput,
    DXFSectionLineInput,
    DXFSiteBoundaryInput,
    GeneratorInput,
)
from app.services.generators.cad_quality import verify_dxf_zip_quality
from app.services.generators.cad_rendered_drafting_gate import (
    _model_metrics,
    _visible_viewport_entities,
)
from app.services.generators.cad_truth_gate import (
    _verify_plan_coordinate_parity,
    _verify_rcp_room_annotations,
    _verify_sanitary_contours,
    _verify_sanitary_leader_targets,
    build_discipline_cad_truth_report,
    verify_cad_package_truth,
)
from app.services.generators.discipline_dxf_package import (
    _defer_rcp_room_label,
    _draw_rcp_room_paper_callouts,
    _move_room_dimensions_outside_adjacent_rooms,
    _paper_space_point,
    _place_room_label_group,
    _reflow_power_annotations,
    _reflow_sheet_annotations,
    _select_sanitary_entities,
    _sheet_source_groups,
    _wet_room_detail_source,
)
from app.services.generators.drawing_set_model import (
    DrawingSetModelError,
    build_drawing_set_model,
)
from app.services.generators.drawing_sheet_scorecard import (
    build_auxiliary_sheet_scorecards,
)
from app.services.generators.dxf_generator import (
    ArchitecturalDetailContributor,
    CompositeAssembler,
    DXFGenerator,
    ElectricalContributor,
    SanitaryContributor,
)
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator
from app.services.generators.geometry_loader import GeometryData, RoomBoundary
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator
from app.services.generators.mep_dxf_mapper import (
    synchronize_dxf_composition_with_mep,
)
from app.services.generators.pipe_layout_generator import PipeLayoutGenerator
from app.services.generators.sanitary_fixture_presentation import (
    resolve_fixture_presentation,
)
from app.services.generators.sanitary_route_model import (
    build_sanitary_route_model,
)
from app.services.generators.schedule_generator import ScheduleGenerator
from app.services.generators.sld_generator import SLDGenerator
from tests.helpers.annotation_contract_readback import assert_actual_annotation_crossing_contract
from app.services.mep_design_basis import build_mep_design_basis
from app.services.mep_geometry_enrichment import (
    enrich_mep_calculations_with_geometry,
)


def test_rcp_host_underlay_keeps_floor_wcs_separate_from_legacy_view_offset() -> None:
    from app.services.generators.cad_package_contract import CadSheetContract

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    for layer in ("A-ROOM", "A-WALL", "A-DOOR", "A-WIND", "A-STAIR", "E-LIGHT"):
        document.layers.new(layer)
    room = msp.add_lwpolyline([(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
                             close=True, dxfattribs={"layer": "A-ROOM"})
    room.set_xdata("SCAFFOLD", [(1000, "room_id=r1")])
    host = [msp.add_line((0, 0), (4000, 0), dxfattribs={"layer": layer})
            for layer in ("A-WALL", "A-DOOR", "A-WIND")]
    stair_note = msp.add_text("UP", dxfattribs={"layer": "A-STAIR"})
    document.layouts.new("RCP-F1")
    ceiling = msp.add_lwpolyline([(10000, 0), (14000, 0), (14000, 3000), (10000, 3000)],
                                close=True, dxfattribs={"layer": "E-LIGHT"})
    ceiling.set_xdata("SCAFFOLD", [(1000, "RCP_ROOM"), (1000, "room_id=r1"),
                                  (1000, "sheet_layout=RCP-F1")])
    sheet = CadSheetContract("E-101", "E-101", "LIGHTING RCP", "lighting_rcp", 1, (),
                            "derived_preliminary", "1:50")
    groups = _sheet_source_groups(sheet, "electrical", {1: document}, {})
    selected_host = [entity for group in groups for entity in group.entities if entity in host]
    assert selected_host == host, "E-101 missing source wall/door/window underlay"
    assert all(stair_note not in group.entities for group in groups), "RCP duplicates stair annotations"
    host_group = next(group for group in groups if host[0] in group.entities)
    assert host_group.translation == (0.0, 0.0)
    ceiling_group = next(group for group in groups if ceiling in group.entities)
    assert ceiling_group.translation == (-10000.0, 0.0)
    assert all(tuple(entity.dxf.start) == (0.0, 0.0, 0.0) for entity in host)
    assert tuple(ceiling.get_points()[0][:2]) == (10000.0, 0.0)


@pytest.mark.parametrize("source_id,expected", (
    ("F1-POWER-Z01", "A-GRID-F1-PWRZONE01"),
    ("F1-POWER-Z02", "A-GRID-F1-PWRZONE02"),
    ("F1-POWER-Z0", None),
    ("F2-POWER-Z01", None),
    ("unbound-zone", None),
))
def test_power_zone_projection_layers_are_source_scoped(source_id: str, expected: str | None) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract
    from app.services.generators.discipline_dxf_package import _model_layer_name

    overview = CadSheetContract("E-201", "E-201", "POWER OVERVIEW", "power_plan", 1,
                               (), "derived_preliminary", "1:75")
    assert _model_layer_name("A-GRID", overview) == "A-GRID-F1-PWR"
    zone = replace(overview, sheet_id="E-201-Z01", sheet_number="E-201-Z01",
                   viewport_crop_mode="source_plan_zone", viewport_crop_source_id=source_id,
                   viewport_crop_bounds_mm=(0, 0, 4000, 3000))
    if expected is None:
        with pytest.raises(ValueError, match="power plan-zone source ID"):
            _model_layer_name("A-GRID", zone)
    else:
        assert _model_layer_name("A-GRID", zone) == expected
        assert _model_layer_name("E-POWER", zone) == expected.replace("A-GRID", "E-POWER")
        renamed = replace(zone, sheet_id="E-211", sheet_number="E-211")
        assert _model_layer_name("A-GRID", renamed) == expected


@pytest.mark.parametrize("mutation", (None, "missing_mode", "reversed_bounds"))
def test_power_source_zone_keeps_complete_devices_and_requires_explicit_crop(mutation: str | None) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _select_viewport_solution

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("E-POWER")
    document.layers.new("E-TEXT")
    document.layers.new("A-ROOM")
    document.layers.new("A-WALL")
    wall = document.modelspace().add_line((4900, 0), (6000, 0), dxfattribs={"layer": "A-WALL"})
    for identity, left, right in (("whole", 0, 3000), ("partial", 4000, 6000)):
        outline = document.modelspace().add_lwpolyline(
            [(left, 0), (right, 0), (right, 2500), (left, 2500)], close=True,
            dxfattribs={"layer": "A-ROOM"})
        outline.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, f"room_id={identity}")])
        label = document.modelspace().add_text(identity, dxfattribs={"layer": "A-ROOM", "height": 100})
        label.dxf.insert = (left + 200, 1800)
        label.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, f"room_id={identity}")])
    block = document.blocks.new("TEST-OUTLET")
    block.add_circle((0, 0), 100)
    symbols = []
    for identity, x in (("inside", 1000), ("edge", 4950), ("outside", 7000)):
        symbol = document.modelspace().add_blockref("TEST-OUTLET", (x, 1000),
                                                   dxfattribs={"layer": "E-POWER"})
        symbol.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, f"device_id={identity}")])
        label = document.modelspace().add_text(identity, dxfattribs={"layer": "E-TEXT", "height": 50})
        label.dxf.insert = (x, 1250)
        label.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, f"device_id={identity}")])
        symbols.append(symbol)
    crop = (0.0, 0.0, 5000.0, 3000.0)
    policy = CadViewportPolicy(preferred_scale=50, allowed_scales=(50,), allowed_twists_deg=(0,))
    sheet = CadSheetContract("E-211", "E-211", "POWER ZONE", "power_plan", 1, (),
                            "derived_preliminary", "1:50", viewport_policy=policy,
                            viewport_crop_mode=None if mutation == "missing_mode" else "source_plan_zone",
                            viewport_crop_source_id="F1-POWER-Z01",
                            viewport_crop_bounds_mm=(5000.0, 0.0, 0.0, 3000.0)
                            if mutation == "reversed_bounds" else crop)
    if mutation:
        with pytest.raises(ValueError, match="power (crop|zone)"):
            _sheet_source_groups(sheet, "electrical", {1: document}, {})
        return
    group, = _sheet_source_groups(sheet, "electrical", {1: document}, {})
    assert {_xdata(entity)["device_id"] for entity in group.entities
            if entity.has_xdata("SCAFFOLD") and _xdata(entity).get("device_id")} == {"inside"}
    assert {_xdata(entity)["room_id"] for entity in group.entities
            if entity.dxftype() == "LWPOLYLINE" and entity.dxf.layer == "A-ROOM"} == {"whole", "partial"}
    assert {_xdata(entity)["room_id"] for entity in group.entities
            if entity.dxftype() in {"TEXT", "MTEXT"} and entity.dxf.layer == "A-ROOM"} == {"whole"}
    assert wall in group.entities, "Physical wall context must survive a partial-room boundary"
    assert len(document.modelspace().query('LWPOLYLINE[layer=="A-ROOM"]')) == 2
    assert group.viewport_bounds == crop
    assert group.viewport_crop_source_kind == "plan_zone"
    assert [symbol.dxf.insert.x for symbol in symbols] == [1000, 4950, 7000]
    solution = _select_viewport_solution(crop, "1:50", viewport_policy=policy)
    assert solution.scale == 50
    assert 5000 / solution.scale == 100.0


@pytest.mark.parametrize("missing_owner", (False, True))
def test_power_zone_does_not_borrow_dimension_from_a_clipped_source_room(missing_owner: bool) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    for layer in ("A-ROOM", "A-DIMS", "E-POWER"):
        document.layers.new(layer)
    document.styles.new("NATIVE-SOURCE", dxfattribs={"font": "Arial.ttf"})
    style = document.dimstyles.new("SCAFFOLD-DIM-PLAN-1-50", dxfattribs={
        "dimtxt": 125., "dimgap": 30., "dimtad": 1,
    })
    style.dxf.dimtxsty = "NATIVE-SOURCE"
    model = document.modelspace()
    outline = model.add_lwpolyline(((6000., 4000.), (10000., 4000.),
        (10000., 8000.), (6000., 8000.)), close=True, dxfattribs={"layer": "A-ROOM"})
    outline.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-bedroom-3"),
        *(((1000, "object-11"),) if not missing_owner else ())])
    dimension = model.add_linear_dim(base=(5700., 4000.), p1=(6000., 4000.), p2=(6000., 8000.),
        angle=90, dimstyle=style.dxf.name, dxfattribs={"layer": "A-DIMS"}).dimension
    dimension.set_xdata("SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-11-length")])
    dimension.render()
    block = document.blocks.new("ACTUAL-AC-POINT")
    block.add_lwpolyline(((-100., -50.), (100., -50.), (100., 50.), (-100., 50.)), close=True)
    device = model.add_blockref(block.name, (5555.6, 5857.8), dxfattribs={"layer": "E-POWER"})
    device.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_id=source-ac-c17")])
    before = (dimension.dxf.defpoint2, dimension.dxf.defpoint3, dimension.get_measurement(),
              tuple(device.dxf.insert), list(dimension.get_xdata("SCAFFOLD")))
    ink = bbox.extents([part for part in dimension.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}])
    assert ink.extmin.x <= device.dxf.insert.x <= ink.extmax.x
    assert ink.extmin.y <= device.dxf.insert.y <= ink.extmax.y
    sheet = CadSheetContract("E-202-Z01", "E-202-Z01", "POWER ZONE", "power_plan", 2, (),
        "derived_preliminary", "1:50", viewport_policy=CadViewportPolicy(preferred_scale=50),
        viewport_crop_mode="source_plan_zone", viewport_crop_source_id="F2-POWER-Z01",
        viewport_crop_bounds_mm=(0., 4900., 10000., 11580.))
    if missing_owner:
        with pytest.raises(ValueError, match="dimension.*source owner"):
            _sheet_source_groups(sheet, "electrical", {2: document}, {})
        return
    clipped, = _sheet_source_groups(sheet, "electrical", {2: document}, {})
    assert device in clipped.entities and dimension not in clipped.entities, \
        "4000 glyph is retained without its full source room and blocks another room's unchanged AC point"
    full_room, = _sheet_source_groups(replace(sheet, viewport_crop_bounds_mm=(0., 0., 10000., 8500.)),
                                     "electrical", {2: document}, {})
    overview, = _sheet_source_groups(replace(sheet, viewport_crop_mode=None,
        viewport_crop_source_id=None, viewport_crop_bounds_mm=None), "electrical", {2: document}, {})
    assert dimension in full_room.entities and dimension in overview.entities
    assert before == (dimension.dxf.defpoint2, dimension.dxf.defpoint3, dimension.get_measurement(),
                      tuple(device.dxf.insert), list(dimension.get_xdata("SCAFFOLD")))
    assert dimension.get_measurement() == pytest.approx(4000.)
    assert [part.plain_text() for part in dimension.virtual_entities() if part.dxftype() == "MTEXT"] == ["4000"]


def test_sanitary_zone_keeps_complete_room_inventory_and_physical_wall_context() -> None:
    from app.services.generators.discipline_dxf_package import _sanitary_plan_zone_source

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    for name in ("A-ROOM", "A-WALL", "A-ANNO", "S-FIXT"):
        document.layers.new(name)
    model = document.modelspace()
    source_rooms = {}
    for identity, left, right in (("whole", 0, 3000), ("partial", 4000, 6000), ("outside", 7000, 9000)):
        outline = model.add_lwpolyline(
            [(left, 0), (right, 0), (right, 2500), (left, 2500)], close=True,
            dxfattribs={"layer": "A-ROOM"})
        tags = [(1000, "ROOM"), (1000, f"room_id={identity}"), (1000, f"name={identity}")]
        outline.set_xdata("SCAFFOLD", tags)
        label = model.add_text(identity, dxfattribs={"layer": "A-ROOM", "height": 100})
        label.dxf.insert = (left + 200, 1800)
        label.set_xdata("SCAFFOLD", tags)
        source_rooms[identity] = (outline, label)
    partial_note = model.add_text("partial room note", dxfattribs={"layer": "A-ANNO", "height": 50})
    partial_note.dxf.insert = (4100, 1500)
    partial_note.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=partial")])
    wall = model.add_line((4900, 0), (6000, 0), dxfattribs={"layer": "A-WALL"})
    fixture = model.add_circle((1000, 1000), 100, dxfattribs={"layer": "S-FIXT"})
    fixture.set_xdata("SCAFFOLD", [(1000, "SANITARY_FIXTURE"), (1000, "fixture_id=basin-1"),
                                   (1000, "room_id=whole")])
    before = [(e.dxf.handle, e.dxftype(), tuple(e.get_xdata("SCAFFOLD")) if e.has_xdata("SCAFFOLD") else ())
              for e in model]
    selected = _sanitary_plan_zone_source(document, (0, 0, 5000, 3000))
    selected_rooms = {_xdata(e)["room_id"] for e in selected
                      if e.has_xdata("SCAFFOLD") and _has_xdata_marker(e, "ROOM")}
    assert selected_rooms == {"whole"}, selected_rooms
    assert all(e in selected for e in source_rooms["whole"])
    assert all(e not in selected for e in source_rooms["partial"])
    assert wall in selected, "Do not erase physical walls when a conceptual room crosses the crop"
    assert fixture in selected, "Complete engineering fixtures must survive room-context selection"
    assert [(e.dxf.handle, e.dxftype(), tuple(e.get_xdata("SCAFFOLD")) if e.has_xdata("SCAFFOLD") else ())
            for e in model] == before


def test_rcp_room_leader_avoids_dimension_at_preferred_boundary_anchor() -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    doc = ezdxf.new("R2010")
    doc.appids.new("SCAFFOLD")
    model = doc.modelspace()
    boundary = model.add_lwpolyline([(0, 0), (5000, 0), (5000, 4000), (0, 4000)], close=True)
    boundary.set_xdata("SCAFFOLD", [(1000, "room_id=room-a")])
    labels = []
    for field, value in (("name", "Living Room"), ("ceiling", "CLG VERIFY")):
        label = model.add_text(value)
        label.set_xdata("SCAFFOLD", [(1000, f"room_label_field={field}"),
                                    (1000, f"room_label_value={value}"), (1000, "room_id=room-a")])
        labels.append(label)
    callouts = []
    _defer_rcp_room_label(labels, boundary, {"room-a": (0, 0, 5000, 4000)}, callouts)
    preferred = callouts[0].anchor
    dimension = model.add_text("5000", dxfattribs={"height": 160})
    dimension.set_placement(preferred)
    dimension.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=E-101")])
    layout = doc.layouts.new("E-101")
    viewport = layout.add_viewport(center=(210, 190), size=(300, 160),
                                   view_center_point=(2500, 2000), view_height=8000)
    sheet = CadSheetContract("E-101", "E-101", "LIGHTING RCP", "lighting_rcp", 1, (),
                             "derived_preliminary", "1:50",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
    _draw_rcp_room_paper_callouts(layout, sheet, callouts, viewport)
    leader = next(iter(layout.query("LWPOLYLINE")))
    points = list(leader.get_points("xy"))
    assert tuple(points[0]) != _paper_space_point(viewport, preferred)
    source = _xdata(leader)
    target = (float(source["source_anchor_x_mm"]), float(source["source_anchor_y_mm"]))
    assert target[0] in {0, 5000} or target[1] in {0, 4000}
    assert tuple(points[0]) == pytest.approx(_paper_space_point(viewport, target))
    bounds = bbox.extents([dimension])
    low = _paper_space_point(viewport, (bounds.extmin.x, bounds.extmin.y))
    high = _paper_space_point(viewport, (bounds.extmax.x, bounds.extmax.y))
    for a, b in zip(points, points[1:]):
        assert (max(a[0], b[0]) < low[0] - 1 or min(a[0], b[0]) > high[0] + 1
                or max(a[1], b[1]) < low[1] - 1 or min(a[1], b[1]) > high[1] + 1)


@pytest.mark.parametrize("name,reference", [("Lighting fixture", "L-C-01-16"), ("Switch", "SW-C-05-1")])
def test_rcp_allocation_preserves_actual_two_line_canonical_ink_and_routing(name, reference) -> None:
    import app.services.generators.discipline_dxf_package as producer
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    layout = document.layouts.new("E-101")
    viewport = layout.add_viewport(center=(210, 190), size=(300, 160),
                                   view_center_point=(0, 0), view_height=8000)
    sheet = CadSheetContract("E-101", "E-101", "LIGHTING RCP", "lighting_rcp", 1, (),
                             "derived_preliminary", "1:50",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
    source = producer._RcpDevicePaperCallout("source-1", name, reference, (0., 0.), ())

    producer._draw_rcp_room_paper_callouts(layout, sheet, (), viewport, (source,))
    stream = io.StringIO()
    document.write(stream)
    saved = ezdxf.read(io.StringIO(stream.getvalue())).layout("E-101")
    labels = list(saved.query("TEXT"))
    assert len(labels) == 2 and {row.dxf.text for row in labels} == {name, reference}
    boxes = {}
    for row in labels:
        assert row.dxf.height == (3. if row.dxf.text == name else 2.5)
        style = row.doc.styles.get(row.dxf.style)
        assert style.dxf.font == "Sarabun-Regular.ttf"
        assert style.get_extended_font_data() == ("Sarabun", False, False)
        assert (style.dxf.width, style.dxf.oblique, style.dxf.generation_flags) == (1., 0., 0)
        boxes[row.dxf.text] = bbox.extents([row], fast=False)
        assert boxes[row.dxf.text].has_data
    assert boxes[name].extmin.y - boxes[reference].extmax.y >= .5 - 1e-9
    leaders = list(saved.query("LWPOLYLINE"))
    assert len(leaders) == 1
    points = list(leaders[0].get_points("xy"))
    assert tuple(points[0]) == pytest.approx((210., 190.))
    for a, b in zip(points, points[1:]):
        assert a[0] == b[0] or a[1] == b[1]
        for box in boxes.values():
            assert (max(a[0], b[0]) < box.extmin.x or min(a[0], b[0]) > box.extmax.x
                    or max(a[1], b[1]) < box.extmin.y or min(a[1], b[1]) > box.extmax.y)


@pytest.mark.parametrize("room_count", [2, 10])
def test_rcp_dense_contract_has_deterministic_source_room_details(room_count: int) -> None:
    from app.services.generators.cad_package_contract import _electrical_contract

    rooms = [{"id": f"room-{index}", "name": f"Room {index}",
              "boundary_vertices": [{"x_mm": x, "y_mm": y} for x, y in (
                  (index*3000., 0.), (index*3000.+3000., 0.),
                  (index*3000.+3000., 4000.), (index*3000., 4000.))]}
             for index in range(room_count)]
    devices = [{"id": f"{room['id']}-{kind}-{index}", "room_id": room["id"],
                "device_type": kind, "floor_number": 1, "circuit_id": "C-01"}
               for room in rooms for kind, index in (("light", 1), ("light", 2), ("switch", 1))]
    composition = {"floors": [{"floor_number": 1, "rooms": rooms}], "devices": devices}
    contract = _electrical_contract(composition, (1,))
    assert contract is not None
    overview = next(sheet for sheet in contract.sheets if sheet.sheet_id == "E-101")
    details = [sheet for sheet in contract.sheets if sheet.viewport_crop_mode == "source_rcp_room"]
    if room_count == 2:
        assert overview.rcp_annotation_mode == "full"
        assert not details and not overview.rcp_detail_sheet_ids
    else:
        assert overview.rcp_annotation_mode == "linked_overview"
        assert set(overview.rcp_detail_sheet_ids) == {sheet.sheet_id for sheet in details}
        assert {sheet.viewport_crop_source_id for sheet in details} == {room["id"] for room in rooms}
        assert all(sheet.rcp_annotation_mode == "full_detail" and sheet.scale == "1:50"
                   and sheet.viewport_policy.allowed_scales == (50,) for sheet in details)
        reordered = _electrical_contract({**composition, "devices": list(reversed(devices)),
            "floors": [{"floor_number": 1, "rooms": list(reversed(rooms))}]}, (1,))
        assert reordered == contract


def test_rcp_rail_routing_is_geometric_not_device_uuid_order(monkeypatch) -> None:
    import app.services.generators.discipline_dxf_package as producer
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _RcpDevicePaperCallout

    original_router = producer.route_orthogonal_annotations
    observed_policies = []

    def record_policy(requests, **kwargs):
        observed_policies.append(kwargs["repair_future_conflicts"])
        return original_router(requests, **kwargs)

    monkeypatch.setattr(producer, "route_orthogonal_annotations", record_policy)

    def render(ids: tuple[str, str]) -> dict[str, tuple[tuple[float, float], ...]]:
        doc = ezdxf.new("R2010")
        doc.appids.new("SCAFFOLD")
        layout = doc.layouts.new("E-101")
        vp = layout.add_viewport(center=(210, 190), size=(300, 160),
                                view_center_point=(2500, 2000), view_height=8000)
        devices = []
        for device_id, reference, anchor in zip(ids, ("SW-01", "SW-02"), ((500, 1000), (500, 3000))):
            tags = ((1000, f"device_id={device_id}"), (1000, f"reference={reference}"))
            symbol = doc.modelspace().add_circle(anchor, 50)
            symbol.set_xdata("SCAFFOLD", [*tags, (1000, "RCP_SWITCH"), (1000, "cad_sheet_id=E-101")])
            devices.append(_RcpDevicePaperCallout(device_id, "Switch", reference, anchor, tags))
        sheet = CadSheetContract("E-101", "E-101", "LIGHTING RCP", "lighting_rcp", 1, (),
                                 "derived_preliminary", "1:50",
                                 viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
        _draw_rcp_room_paper_callouts(layout, sheet, (), vp, devices)
        return {_xdata(entity)["reference"]: tuple(tuple(point) for point in entity.get_points("xy"))
                for entity in layout.query("LWPOLYLINE")}

    assert render(("a", "z")) == render(("z", "a"))
    assert observed_policies == [False, False], "Power retry experiments must not alter the lighting policy"


def _boxes_overlap_xy(left: Any, right: Any) -> bool:
    # Planar text has zero Z volume: 3D intersection misses actual overlap.
    return (min(left.extmax.x, right.extmax.x) > max(left.extmin.x, right.extmin.x)
            and min(left.extmax.y, right.extmax.y) > max(left.extmin.y, right.extmin.y))


def _prepare_sanitary_plot(document: Any, sheet_id: str) -> Any:
    if "S-FIXT" not in document.layers:
        document.layers.new("S-FIXT", dxfattribs={"color": 7, "lineweight": 25})
    layout = document.layouts.new(sheet_id)
    viewport = layout.add_viewport(center=(150, 150), size=(200, 200),
        view_center_point=(0, 0), view_height=10000, dxfattribs={"status": 2})
    viewport.dxf.id = 2
    return viewport


@pytest.mark.parametrize("fixture_type", ["water_closet", "lavatory", "shower", "floor_drain"])
def test_sanitary_fixture_has_distinct_editable_shape_not_a_box_and_dot(fixture_type: str) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="fixture-1", fixture_id="fixture-1", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=0.0,
        source_ref={}, source_status="derived_preliminary",
        presentation={"width_mm": 500.0, "depth_mm": 700.0,
                      "profile_id": "test-explicit", "status": "explicit_design_input"},
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0.0, 0.0, "TEST")
    geometry = [entity for entity in document.modelspace() if entity.dxftype() not in {"TEXT", "MTEXT"}]
    closed = [entity for entity in geometry if entity.dxftype() == "LWPOLYLINE" and entity.closed]
    curved = [entity for entity in closed if any(abs(point[4]) > 0.01 for point in entity.get_points())]
    if fixture_type == "water_closet":
        assert len(curved) >= 2, "WC must have an outer bowl and inner seat, not a labelled rectangle"
        assert len(closed) >= 3, "WC cistern must be separate from the bowl"
    elif fixture_type == "lavatory":
        assert len(curved) >= 2, "Basin must have rim and inset bowl curves"
        assert any(entity.dxftype() == "LINE" for entity in geometry), "Basin needs a tap-side mark"
    elif fixture_type == "shower":
        assert any(entity.dxftype() == "ARC" for entity in geometry), "Shower needs a distinct head/arm"
        assert len(closed) == 1, "Do not add a separate source floor drain for a graphic accessory"
    else:
        assert len([entity for entity in geometry if entity.dxftype() == "LINE"]) >= 4, "FD needs a grating"


@pytest.mark.parametrize("fixture_type", ["water_closet", "lavatory", "shower", "floor_drain"])
@pytest.mark.parametrize("rotation", [0.0, 90.0, 37.0])
def test_sanitary_native_shape_oracle_rejects_geometry_tamper(fixture_type: str, rotation: float) -> None:
    from ezdxf.math import Matrix44

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="f1", fixture_id="f1", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=rotation,
        source_ref={}, source_status="derived_preliminary",
        presentation=resolve_fixture_presentation(fixture_type, {}),
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    for entity in document.modelspace():
        tags = list(entity.get_xdata("SCAFFOLD"))
        entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-701")])
    _prepare_sanitary_plot(document, "P-701")

    def verdict() -> list[str]:
        checks, errors = [], []
        _verify_sanitary_contours(document=document, file_name="P-SANITARY.dxf",
                                  fixtures=[vars(source)], building_rotation_deg=0,
                                  checks=checks, errors=errors)
        return errors

    assert not verdict()
    geometry = [entity for entity in document.modelspace() if entity.dxftype() not in {"TEXT", "MTEXT"}]
    # Size drift must fail while IDs, labels and contour metadata remain intact.
    transform = Matrix44.chain(Matrix44.translate(-2000, -3000, 0), Matrix44.scale(.7),
                               Matrix44.translate(2000, 3000, 0))
    for entity in geometry:
        entity.transform(transform)
    assert verdict(), "Native shape/scale checks may not trust footprint metadata"


@pytest.mark.parametrize(("fixture_type", "part", "rotation"), [
    ("water_closet", "flush_mark", 0.0),
    ("lavatory", "tap_handle", 90.0),
    ("kitchen_sink", "sink_rim_mark", 37.0),
    ("shower", "spray_notation", 90.0),
    ("floor_drain", "grating", 37.0),
])
@pytest.mark.parametrize("mutation", ["delete", "move", "duplicate"])
def test_sanitary_oracle_identifies_missing_or_displaced_native_part(
    fixture_type: str, part: str, rotation: float, mutation: str,
) -> None:
    """Mutate generated native geometry while leaving its role/identity tags intact."""
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="part-fixture", fixture_id="part-fixture", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=rotation,
        source_ref={}, source_status="derived_preliminary",
        presentation=resolve_fixture_presentation(fixture_type, {}),
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    target = None
    for entity in document.modelspace():
        tags = list(entity.get_xdata("SCAFFOLD"))
        entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-701")])
        if entity.dxftype() == "LINE" and any(tag.value == f"contour_role={part}" for tag in tags):
            target = entity
    assert target is not None
    _prepare_sanitary_plot(document, "P-701")

    def verdict() -> tuple[list[dict[str, Any]], list[str]]:
        checks, errors = [], []
        _verify_sanitary_contours(document=document, file_name="P-SANITARY.dxf",
            fixtures=[vars(source)], building_rotation_deg=0, checks=checks, errors=errors)
        return checks, errors

    assert not verdict()[1]
    if mutation == "delete":
        document.modelspace().delete_entity(target)
    elif mutation == "move":
        target.translate(10, 10, 0)
    else:
        # Keep the count unchanged: replace this part with another line's geometry.
        replacement = next((entity for entity in document.modelspace()
                            if entity.dxftype() == "LINE" and entity is not target), None)
        if replacement is None:
            document.modelspace().add_entity(target.copy())
        else:
            target.dxf.start, target.dxf.end = replacement.dxf.start, replacement.dxf.end
    checks, errors = verdict()
    failures = checks[-1]["evidence"]["failures"]
    assert errors, f"{fixture_type}/{part}/{mutation} passed with unchanged metadata"
    assert any("P-701/part-fixture" in item and part in item for item in failures), failures
    assert any("P-701/part-fixture" in item and part in item for item in errors), errors


@pytest.mark.parametrize(("fixture_type", "part", "mutation"), [
    ("water_closet", "bowl_outer", "flatten_arc"),
    ("water_closet", "seat_inner", "wrong_curvature"),
    ("lavatory", "rim_outer", "reverse_arc"),
    ("kitchen_sink", "bowl_inner", "duplicate"),
    ("water_closet", "cistern", "move_vertex"),
    ("shower", "tray", "open_loop"),
    ("floor_drain", "grating_frame", "move_vertex"),
    ("shower", "shower_head", "move_center"),
    ("shower", "shower_head", "wrong_radius"),
    ("shower", "shower_head", "wrong_sweep"),
    ("shower", "shower_head", "mirror_sweep"),
    ("shower", "shower_head", "off_plane"),
    ("lavatory", "tap_stem", "off_plane"),
])
def test_sanitary_curve_oracle_names_corrupted_part_after_dxf_readback(
    fixture_type: str, part: str, mutation: str,
) -> None:
    from ezdxf.math import Matrix44

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="curve-fixture", fixture_id="curve-fixture", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=37.0,
        source_ref={}, source_status="derived_preliminary",
        presentation=resolve_fixture_presentation(fixture_type, {}),
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    target = None
    for entity in document.modelspace():
        tags = list(entity.get_xdata("SCAFFOLD"))
        entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-702")])
        if any(tag.value == f"contour_role={part}" for tag in tags):
            target = entity
        entity.transform(Matrix44.z_rotate(math.radians(-90)))
    assert target is not None
    _prepare_sanitary_plot(document, "P-702")

    def verdict() -> tuple[list[dict[str, Any]], list[str]]:
        content = io.StringIO()
        document.write(content)
        reopened = ezdxf.read(io.StringIO(content.getvalue()))
        checks, errors = [], []
        _verify_sanitary_contours(document=reopened, file_name="P-SANITARY.dxf",
            fixtures=[vars(source)], building_rotation_deg=90, checks=checks, errors=errors)
        return checks, errors

    assert not verdict()[1], "Clean serialized native geometry must pass before mutation"
    if mutation in {"flatten_arc", "wrong_curvature", "reverse_arc", "move_vertex"}:
        points = list(target.get_points("xyb"))
        index = next((index for index, point in enumerate(points) if point[2]), 0)
        x, y, bulge = points[index]
        if mutation == "flatten_arc":
            points[index] = (x, y, 0.0)
        elif mutation == "wrong_curvature":
            points[index] = (x, y, bulge * 1.2)
        elif mutation == "reverse_arc":
            points[index] = (x, y, -bulge)
        else:
            points[index] = (x + 10, y, bulge)
        target.set_points(points, format="xyb")
    elif mutation == "duplicate":
        document.modelspace().add_entity(target.copy())
    elif mutation == "open_loop":
        target.closed = False
    elif mutation == "move_center":
        target.translate(12, 0, 0)
    elif mutation == "wrong_radius":
        target.dxf.radius *= 1.2
    elif mutation == "wrong_sweep":
        target.dxf.end_angle -= 30
    elif mutation == "mirror_sweep":
        target.dxf.start_angle += 180
        target.dxf.end_angle += 180
    else:
        target.translate(0, 0, 10)
    checks, errors = verdict()
    failures = checks[-1]["evidence"]["failures"]
    assert errors, f"{part}/{mutation} passed despite corrupted native geometry"
    assert any("P-702/curve-fixture" in item and part in item for item in failures), failures
    assert any("P-702/curve-fixture" in item and part in item for item in errors), errors


@pytest.mark.parametrize("fixture_type", ["water_closet", "lavatory", "kitchen_sink", "shower", "floor_drain"])
def test_sanitary_curve_oracle_accepts_equivalent_vertex_order_without_role_tags(fixture_type: str) -> None:
    """Representation edits must not be confused with physical shape drift."""
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="editable-fixture", fixture_id="editable-fixture", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=37.0,
        source_ref={}, source_status="explicit_design_input",
        presentation=resolve_fixture_presentation(fixture_type, {"width_mm": 650, "depth_mm": 420}),
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    for entity in document.modelspace():
        tags = [tag for tag in entity.get_xdata("SCAFFOLD")
                if not (tag.code == 1000 and str(tag.value).startswith("contour_role="))]
        entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-701")])
        if entity.dxftype() == "LWPOLYLINE":
            points = list(entity.get_points("xyb"))
            shifted = points[3:]+points[:3]
            reversed_points = [(shifted[index][0], shifted[index][1], -shifted[(index-1) % len(shifted)][2])
                               for index in reversed(range(len(shifted)))]
            entity.set_points(reversed_points, format="xyb")
    _prepare_sanitary_plot(document, "P-701")
    content = io.StringIO()
    document.write(content)
    checks, errors = [], []
    _verify_sanitary_contours(document=ezdxf.read(io.StringIO(content.getvalue())),
        file_name="P-SANITARY.dxf", fixtures=[vars(source)], building_rotation_deg=0,
        checks=checks, errors=errors)
    assert not errors, checks


@pytest.mark.parametrize("source", [{"width_mm": 450}, {"width_mm": 0, "depth_mm": 600},
                                     {"width_mm": float("nan"), "depth_mm": 600},
                                     {"bowl_count": 2}, {"presentation": "invalid"}])
def test_sanitary_footprint_rejects_partial_invalid_or_unsupported_source(source: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        resolve_fixture_presentation("lavatory", source)


def test_sanitary_explicit_presentation_orientation_is_the_actual_dxf_orientation() -> None:
    source = DXFFixtureInput(id=uuid.uuid4(), fixture_type="lavatory", x_mm=0, y_mm=0,
                             presentation={"width_mm": 650, "depth_mm": 420,
                                           "rotation_deg": 90, "profile_id": "confirmed-profile"})
    assert source.rotation_deg == 90
    assert source.presentation["width_mm"] == 650
    assert source.presentation["depth_mm"] == 420
    assert source.presentation["status"] == "explicit_design_input"


def test_sanitary_shape_oracle_rejects_missing_inner_rim_with_metadata_intact() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(id="f1", fixture_id="f1", fixture_type="water_closet",
                             x_mm=0.0, y_mm=0.0, rotation_deg=0,
                             source_ref={}, source_status="derived_preliminary",
                             presentation=resolve_fixture_presentation("water_closet", {}))
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    for entity in list(document.modelspace()):
        tags = list(entity.get_xdata("SCAFFOLD"))
        if any(tag.value == "contour_role=seat_inner" for tag in tags):
            document.modelspace().delete_entity(entity)
        else:
            entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-701")])
    _prepare_sanitary_plot(document, "P-701")
    checks, errors = [], []
    _verify_sanitary_contours(document=document, file_name="P-SANITARY.dxf", fixtures=[vars(source)],
                              building_rotation_deg=0, checks=checks, errors=errors)
    assert errors


@pytest.mark.parametrize(("fixture_type", "part", "mutation"), [
    ("water_closet", "seat_inner", "invisible"),
    ("water_closet", "cistern", "layer_off"),
    ("lavatory", "rim_outer", "layer_frozen"),
    ("lavatory", "tap_handle", "layer_nonplot"),
    ("shower", "shower_head", "viewport_frozen"),
    ("floor_drain", "grating_frame", "viewport_off"),
    ("shower", "shower_head", "outside_view"),
    ("water_closet", "bowl_outer", "entity_white"),
    ("lavatory", "bowl_inner", "layer_white"),
    ("shower", "shower_arm", "entity_transparent"),
    ("floor_drain", "grating", "layer_transparent"),
    ("water_closet", "source_connection_reference", "invisible"),
    ("lavatory", "tap_stem", "missing_layout"),
    ("shower", "tray", "missing_layer"),
    ("lavatory", "rim_outer", "perspective"),
    ("shower", "shower_head", "nonrectangular_clip"),
])
def test_sanitary_native_parts_must_be_visible_after_dxf_readback(
    fixture_type: str, part: str, mutation: str,
) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    source = SimpleNamespace(
        id="visible-fixture", fixture_id="visible-fixture", fixture_type=fixture_type,
        x_mm=2000.0, y_mm=3000.0, rotation_deg=37.0,
        source_ref={}, source_status="derived_preliminary",
        presentation=resolve_fixture_presentation(fixture_type, {}),
    )
    SanitaryContributor()._draw_fixture(document.modelspace(), source, 0, 0, "TEST")
    target = None
    for entity in document.modelspace():
        tags = list(entity.get_xdata("SCAFFOLD"))
        entity.set_xdata("SCAFFOLD", [*tags, (1000, "cad_sheet_id=P-702")])
        if any(tag.value == f"contour_role={part}" for tag in tags):
            target = entity
    assert target is not None
    viewport = _prepare_sanitary_plot(document, "P-702")
    viewport.dxf.view_twist_angle = 90

    def verdict() -> tuple[list[dict[str, Any]], list[str]]:
        content = io.StringIO()
        document.write(content)
        reopened = ezdxf.read(io.StringIO(content.getvalue()))
        checks, errors = [], []
        _verify_sanitary_contours(document=reopened, file_name="P-SANITARY.dxf",
            fixtures=[vars(source)], building_rotation_deg=0, checks=checks, errors=errors)
        return checks, errors

    assert not verdict()[1], "Visible native baseline must pass before mutation"
    layer = document.layers.get("S-FIXT")
    if mutation == "invisible":
        target.dxf.invisible = 1
    elif mutation == "layer_off":
        layer.off()
    elif mutation == "layer_frozen":
        layer.freeze()
    elif mutation == "layer_nonplot":
        layer.dxf.plot = 0
    elif mutation == "viewport_frozen":
        viewport.frozen_layers = ["S-FIXT"]
    elif mutation == "viewport_off":
        viewport.dxf.status = -1
    elif mutation == "outside_view":
        viewport.dxf.view_center_point = (20000, 20000)
    elif mutation == "entity_white":
        target.dxf.true_color = 0xFFFFFF
    elif mutation == "layer_white":
        layer.dxf.true_color = 0xFFFFFF
    elif mutation == "entity_transparent":
        target.transparency = 1.0
    elif mutation == "layer_transparent":
        layer.transparency = 1.0
    elif mutation == "missing_layout":
        document.layouts.delete("P-702")
    elif mutation == "perspective":
        viewport.dxf.flags |= VSF_PERSPECTIVE_MODE
    elif mutation == "nonrectangular_clip":
        boundary = document.layout("P-702").add_lwpolyline(
            [(50, 50), (60, 50), (60, 60), (50, 60)], close=True)
        viewport.dxf.flags |= VSF_NON_RECTANGULAR_CLIPPING
        viewport.dxf.clipping_boundary_handle = boundary.dxf.handle
    else:
        target.dxf.layer = "UNREGISTERED-FIXTURE"
    checks, errors = verdict()
    failures = checks[-1]["evidence"]["failures"]
    assert errors, f"{part}/{mutation}: invisible native detail falsely passed"
    assert any("P-702/visible-fixture" in item and part in item for item in failures), failures
    assert any("P-702/visible-fixture" in item and part in item for item in errors), errors


def test_rotated_viewport_projects_fixture_like_native_dxf_degrees_and_dcs() -> None:
    document = ezdxf.new()
    viewport = document.layout().add_viewport(
        center=(210, 182), size=(200, 170), view_center_point=(-1500, 1200),
        view_height=4250, dxfattribs={"view_twist_angle": 90.0},
    )
    # WCS (672,2160) becomes DCS (-2160,672); source span remains 1:25.
    assert _paper_space_point(viewport, (672, 2160)) == pytest.approx((183.6, 160.88))
    assert _paper_space_point(viewport, (1200, 1500)) == pytest.approx((210, 182))


def test_native_leader_gate_rejects_the_old_rotated_anchor_even_with_correct_metadata() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    layout = document.layout()
    viewport = layout.add_viewport(center=(210, 182), size=(200, 170),
                                   view_center_point=(-1500, 1200), view_height=4250,
                                   dxfattribs={"view_twist_angle": 90, "status": 2})
    viewport.dxf.id = 2
    circle = document.modelspace().add_circle((672, 2160), 45)
    circle.set_xdata("SCAFFOLD", [(1000, "SANITARY_FIXTURE"), (1000, "fixture_id=f1"),
                                  (1000, f"cad_sheet_id={layout.name}")])
    leader = layout.add_lwpolyline([(183.6, 160.88), (150, 160.88)])
    leader.set_xdata("SCAFFOLD", [(1000, "SANITARY_FIXTURE_CALLOUT"), (1000, "fixture_id=f1"),
                                  (1000, "source_anchor_x_mm=672"), (1000, "source_anchor_y_mm=2160")])
    checks, errors = [], []
    _verify_sanitary_leader_targets(document=document, file_name="P-SANITARY.dxf", checks=checks, errors=errors)
    assert not errors
    leader.set_points([(236.4, 203.12), (150, 203.12)])
    checks, errors = [], []
    _verify_sanitary_leader_targets(document=document, file_name="P-SANITARY.dxf", checks=checks, errors=errors)
    assert errors


@pytest.mark.asyncio
async def test_persisted_floor_pdf_and_dxf_share_overall_wall_bounds() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    dxf = await DXFGenerator().generate(input_data)
    pdf = await FloorPlanPDFGenerator().generate(input_data)

    report = verify_dxf_zip_quality(
        dxf.content,
        floor_plan_pdf_bytes=pdf.content,
    )
    assert report["cross_artifact"]["verdict"] == "PASS", report["cross_artifact"]
    # This legacy fixture has no solved roof. Floor parity cannot make an
    # incomplete elevation package pass the aggregate acceptance gate.
    assert report["verdict"] == "FAIL"
    assert report["local_verdict"] == "FAIL"
    assert report["errors"] == [
        "CAD_ROOF_SOURCE: 'solved_geometry'",
        "Auxiliary sheets below local Phase 28 contract: E-SLD, RCP-F1, SECTION-A-A, "
        "ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST, RCP-F2, ROOF-PLAN"
    ]
    failed_checks = [check["check"] for check in report["checks"] if not check["pass"]]
    assert failed_checks == ["drawing_sheet_scorecard_local_contract"]


def test_multiline_rcp_room_name_clears_its_ceiling_label_at_actual_font_height() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("RCP-TEST", dxfattribs={"font": "Arial.ttf"})
    labels = []
    for field, text, height in (("name", r"Bedroom\P2", 350.0),
                                ("ceiling", "CLG VERIFY", 250.0)):
        label = document.modelspace().add_mtext(text, dxfattribs={
            "style": "RCP-TEST", "char_height": height, "width": 4000.0,
        })
        label.set_xdata("SCAFFOLD", [(1000, "RCP_ROOM"),
                                   (1000, f"room_label_field={field}")])
        labels.append(label)
    placed = _place_room_label_group(
        labels, (0.0, 0.0, 10000.0, 10000.0), (), (),
        clearance_mm=50.0, allow_external_band=False,
        fit_to_room=True, require_clear_placement=True,
    )
    assert placed is not None
    name_bounds, ceiling_bounds = [bbox.extents((label,), fast=False) for label in labels]
    assert float(ceiling_bounds.extmax.y) <= float(name_bounds.extmin.y) - 50.0
    assert [label.plain_text() for label in labels] == ["Bedroom\n2", "CLG VERIFY"]
    assert [float(label.dxf.char_height) for label in labels] == [350.0, 250.0]


def test_rcp_room_labels_precede_movable_device_text_but_keep_symbol_clearance() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("RCP-TEST", dxfattribs={"font": "Arial.ttf"})
    msp = document.modelspace()
    room = msp.add_lwpolyline([(0, 0), (5000, 0), (5000, 5000), (0, 5000)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "RCP_ROOM"), (1000, "room_id=r1")])
    labels = []
    for field, text, height in (("name", "Bedroom", 175), ("ceiling", "CLG VERIFY", 125)):
        label = msp.add_mtext(text, dxfattribs={"style": "RCP-TEST", "char_height": height,
                                               "width": 2000})
        label.set_xdata("SCAFFOLD", [(1000, "RCP_ROOM"), (1000, "room_id=r1"),
                                   (1000, f"room_label_field={field}")])
        labels.append(label)
    symbol = msp.add_circle((2500, 2500), 120)
    symbol.set_xdata("SCAFFOLD", [(1000, "RCP_LIGHT"), (1000, "device_id=l1"),
                                 (1000, "room_id=r1")])
    # A wide provisional device-text column is movable; source symbol/room
    # coordinates are not annotation candidates.
    device = msp.add_mtext(r"Lighting fixture\PL01", dxfattribs={
        "style": "RCP-TEST", "char_height": 150, "width": 6000, "insert": (-500, 6000),
        "line_spacing_factor": 4.0,
    })
    device.set_xdata("SCAFFOLD", [(1000, "RCP_LIGHT"), (1000, "device_id=l1"),
                                 (1000, "room_id=r1")])
    _reflow_sheet_annotations(list(msp), "lighting_rcp", clearance_mm=50)
    symbol_bounds = bbox.extents((symbol,), fast=False)
    symbol_bounds.grow(50)
    label_bounds = [bbox.extents((label,), fast=False) for label in labels]
    assert all(not _boxes_overlap_xy(bound, symbol_bounds) for bound in label_bounds)
    device_bounds = bbox.extents((device,), fast=False)
    assert all(not _boxes_overlap_xy(bound, device_bounds) for bound in label_bounds)
    assert tuple(symbol.dxf.center) == (2500.0, 2500.0, 0.0)
    assert [label.plain_text() for label in labels] == ["Bedroom", "CLG VERIFY"]


@pytest.mark.asyncio
@pytest.mark.parametrize(("bedrooms", "bathrooms", "phases", "solar", "variant", "bearing"), [
    (2, 2, 1, "none", "wet_core_right", "east"),
    (3, 3, 3, "installed", "wet_core_left", "south"),
])
async def test_rotated_rcp_device_names_clear_room_and_dimension_text(
    bedrooms: int, bathrooms: int, phases: int, solar: str, variant: str, bearing: str,
) -> None:
    """Reproduce the actual B/C E-101 collisions; this is not deployed proof."""
    spec = _scenario_spec(floors=2, bedrooms=bedrooms, bathrooms=bathrooms,
                          phases=phases, solar_intent=solar, layout_variant=variant)
    spec["orientation"] = bearing
    source = await _input_from_spec(spec)
    original_calculations = deepcopy(source.calc_results)
    result = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
        architecture = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
        truth = json.loads(archive.read("proofs/cad_discipline_truth.json"))
    assert source.calc_results == original_calculations
    assert truth["verdict"] == "PASS", truth["errors"]
    electrical = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                      if row["file_name"] == "E-ELECTRICAL.dxf")
    for sheet in electrical["sheets"]:
        if sheet["model_kind"] != "lighting_rcp":
            continue
        def host_geometry(doc: Any, sheet_id: str) -> list[tuple[Any, ...]]:
            rows = []
            for entity in doc.modelspace():
                tags = _xdata(entity)
                if tags.get("cad_sheet_id") != sheet_id or tags.get("source_layer") not in {
                    "A-WALL", "A-WALL-HATCH", "A-DOOR", "A-WIND",
                    "A-STAIR", "A-STAIR-OVERHEAD",
                }:
                    continue
                if entity.dxftype() in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION"}:
                    continue
                bounds = bbox.extents([entity], fast=False)
                assert bounds.has_data, (sheet_id, entity.dxftype())
                rows.append((tags["source_layer"], entity.dxftype(),
                             *(round(value, 6) for value in (*bounds.extmin, *bounds.extmax))))
            return sorted(rows)

        expected_host = host_geometry(architecture, f"A-20{sheet['floor_number']}")
        assert expected_host, (bearing, sheet["sheet_id"], "missing architectural host source")
        assert host_geometry(document, sheet["sheet_id"]) == expected_host, (
            bearing, sheet["sheet_id"], "RCP wall/opening geometry differs from architecture",
        )
        metrics = _model_metrics(document, sheet)
        assert metrics["collision_pair_count"] == 0, {
            "orientation": bearing, "sheet": sheet["sheet_id"],
            "collisions": metrics["collision_examples"],
        }
        assert metrics["small_text_count"] == 0, (bearing, sheet["sheet_id"])
        assert metrics["rcp_device_boundary_overlap_count"] == 0, {
            "orientation": bearing, "sheet": sheet["sheet_id"],
            "boundaries": metrics["rcp_device_boundary_overlap_examples"],
        }
        assert metrics["rcp_device_annotation_error_count"] == 0, metrics["rcp_device_annotation_error_examples"]
        opening = next(entity for entity in document.modelspace()
                       if _xdata(entity).get("cad_sheet_id") == sheet["sheet_id"]
                       and _xdata(entity).get("source_layer") in {"A-DOOR", "A-WIND"})
        opening.translate(25.0, 0.0, 0.0)
        try:
            checks, errors = [], []
            _verify_plan_coordinate_parity(
                documents={"A-ARCH.dxf": architecture, "E-ELECTRICAL.dxf": document},
                contracts={row["file_name"]: row for row in
                           manifest["cad_package_contract"]["discipline_files"]},
                sanitary_fixture_types=frozenset(), tolerance_mm=1.0,
                checks=checks, errors=errors,
            )
            assert any(not row["pass"] and "rcp_host_wcs_coordinate_parity" in row["check"]
                       for row in checks), (sheet["sheet_id"], "shifted opening falsely passed")
            assert errors
        finally:
            opening.translate(-25.0, 0.0, 0.0)


@pytest.mark.parametrize("angle", (0, 90))
def test_power_room_labels_clear_symbols_and_readback_rejects_corrupted_ink(angle: int) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    sheet = {"sheet_id": "E-201", "model_kind": "power_plan", "viewport_scale": "1:50"}
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_center_point = (2000, 2000)
    room = modelspace.add_lwpolyline([(0, 0), (4000, 0), (4000, 4000), (0, 4000)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-room"),
                               (1000, "cad_sheet_id=E-201")])
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=125)
    symbol = modelspace.add_blockref("POWER-DEVICE", (1500, 1500),
                                    dxfattribs={"rotation": angle})
    symbol.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_id=source-device"),
                                 (1000, "cad_sheet_id=E-201")])
    labels = [modelspace.add_text(value, dxfattribs={"height": height})
              for value, height in (("Bedroom", 175), ("16.0 m2", 125))]
    for label in labels:
        label.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "room_id=source-room"),
                                    (1000, "cad_sheet_id=E-201")])
    original_device = (tuple(symbol.dxf.insert), symbol.dxf.rotation,
                       list(symbol.get_xdata("SCAFFOLD")))
    original_room = list(room.get_points("xy"))
    _reflow_sheet_annotations(list(modelspace), "power_plan", clearance_mm=50)
    labels = [entity for entity in modelspace.query("TEXT MTEXT")
              if _has_xdata_marker(entity, "ROOM")]
    labels.sort(key=lambda entity: _xdata(entity).get("room_label_field") != "name")
    symbol_bounds = bbox.extents([symbol])
    assert all(not _boxes_overlap_xy(bbox.extents([label]), symbol_bounds) for label in labels)
    assert (tuple(symbol.dxf.insert), symbol.dxf.rotation,
            list(symbol.get_xdata("SCAFFOLD"))) == original_device
    assert list(room.get_points("xy")) == original_room
    assert [label.plain_text() if label.dxftype() == "MTEXT" else label.dxf.text
            for label in labels] == ["Bedroom", "16.0 m2"]

    def readback() -> dict[str, Any]:
        stream = io.StringIO()
        document.write(stream)
        return _model_metrics(ezdxf.read(io.StringIO(stream.getvalue())), sheet)

    assert readback()["room_label_fixture_overlap_count"] == 0
    # Corrupt actual text placement, leaving its source metadata untouched.
    tags = list(labels[0].get_xdata("SCAFFOLD"))
    ink = bbox.extents([labels[0]])
    labels[0].translate(symbol_bounds.center.x - ink.center.x,
                        symbol_bounds.center.y - ink.center.y, 0)
    assert list(labels[0].get_xdata("SCAFFOLD")) == tags
    metrics = readback()
    assert metrics["room_label_fixture_overlap_count"] == 1, metrics
    assert "Bedroom" in metrics["room_label_fixture_overlap_examples"]


@pytest.mark.parametrize("device_type", ("switch", "light_switch", "lighting_switch"))
@pytest.mark.parametrize("mutation", (None, "light_block", "semantic", "missing_stroke"))
def test_power_switch_uses_device_type_and_actual_ink_not_circuit_load_type(
    device_type: str, mutation: str | None,
) -> None:
    assembler = CompositeAssembler()
    document = assembler.doc
    model = document.modelspace()
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_center_point = (0, 0)
    devices = [{"id": "source-switch", "device_type": device_type,
                "label": "SW-C-01-5", "floor_number": 1,
                "x_mm": 333.3, "y_mm": 413.3, "load_type": "lighting",
                "circuit_id": "C-01", "load_va": 0}]
    source_before = deepcopy(devices)
    ElectricalContributor().contribute(model, devices, 0, 0, "SOURCE", 1)
    symbol = next(iter(model.query("INSERT")))
    assert _xdata(symbol)["semantic_type"] == "switch"
    assert tuple(symbol.dxf.insert)[:2] == (333.3, 413.3)
    assert devices == source_before
    parts = list(symbol.virtual_entities())
    assert [part.dxftype() for part in parts].count("CIRCLE") == 1
    assert [part.dxftype() for part in parts].count("LINE") == 1
    circle = next(part for part in parts if part.dxftype() == "CIRCLE")
    assert circle.dxf.radius == pytest.approx(100.0)
    labels = list(model.query("TEXT"))
    assert len(labels) == 1 and labels[0].dxf.text == "SW-C-01-5"
    labels[0].dxf.height = 125

    def readback() -> dict[str, Any]:
        stream = io.StringIO()
        document.write(stream)
        return _model_metrics(ezdxf.read(io.StringIO(stream.getvalue())),
                              {"sheet_id": "E-201", "model_kind": "power_plan", "viewport_scale": "1:50"},
                              {"source-switch": "SW-C-01-5"}, {"source-switch": device_type})

    assert readback()["power_device_annotation_error_count"] == 0
    if mutation is None:
        return
    if mutation == "light_block":
        symbol.dxf.name = "SCAFFOLD-E-LIGHT"
    elif mutation == "semantic":
        symbol.set_xdata("SCAFFOLD", [(code, "semantic_type=lighting_fixture"
                                       if code == 1000 and str(value).startswith("semantic_type=") else value)
                                      for code, value in symbol.get_xdata("SCAFFOLD")])
    else:
        block = document.blocks.get(symbol.dxf.name)
        block.delete_entity(next(iter(block.query("LINE"))))
    metrics = readback()
    assert metrics["power_device_annotation_error_count"] > 0, (mutation, metrics)
    assert "source-switch" in " ".join(metrics["power_device_annotation_error_examples"])


@pytest.mark.parametrize("angle", (0, 90))
def test_power_circuit_text_clears_actual_dimension_ink_without_moving_source(angle: int) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    dimension = modelspace.add_linear_dim(
        base=(0, 300) if angle == 0 else (300, 0),
        p1=(0, 0), p2=(1000, 0) if angle == 0 else (0, 1000), angle=angle,
        override={"dimtxt": 175, "dimgap": 45, "dimtad": 1},
    ).dimension
    dimension.render()
    ink = bbox.extents([part for part in dimension.virtual_entities()
                        if part.dxftype() in {"TEXT", "MTEXT"}])
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    symbol = modelspace.add_blockref("POWER-DEVICE", (ink.center.x - 350, ink.center.y - 350))
    symbol.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_id=source-device")])
    label = modelspace.add_text("C-01", dxfattribs={"height": 175})
    label.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_id=source-device"),
                                (1000, "circuit_id=C-01")])
    original = (tuple(symbol.dxf.insert), tuple(dimension.dxf.defpoint2),
                tuple(dimension.dxf.defpoint3), list(label.get_xdata("SCAFFOLD")))

    _reflow_power_annotations(list(modelspace))

    assert not _boxes_overlap_xy(bbox.extents([label]), ink), "Circuit text still overlaps numeric DIMENSION ink"
    assert (tuple(symbol.dxf.insert), tuple(dimension.dxf.defpoint2),
            tuple(dimension.dxf.defpoint3), list(label.get_xdata("SCAFFOLD"))) == original
    assert label.dxf.text == "C-01"


@pytest.mark.parametrize("angle", (0, 90))
@pytest.mark.parametrize("missing_font", (False, True))
@pytest.mark.parametrize("multiline", (False, True))
def test_dense_power_names_are_all_readable_at_final_font_size(
    angle: int, missing_font: bool, multiline: bool,
) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("POWER-TEST", dxfattribs={
        "font": "missing-power-font.ttf" if missing_font else "Arial.ttf",
    })
    modelspace = document.modelspace()
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    labels, symbols = [], []
    for index in range(12):
        device_id = f"source-device-{index:02d}"
        spacing = 600 if multiline else 200
        symbol = modelspace.add_blockref(
            "POWER-DEVICE", (index * spacing, 0) if angle == 0 else (0, index * spacing),
        )
        tags = [(1000, "DEVICE"), (1000, f"device_id={device_id}")]
        symbol.set_xdata("SCAFFOLD", tags)
        if multiline:
            label = modelspace.add_mtext(f"Receptacle\\PC-04-{index + 1}", dxfattribs={
                "char_height": 187.5, "style": "POWER-TEST", "width": 1800,
            })
        else:
            label = modelspace.add_text(f"R-C-04-{index + 1}", dxfattribs={
                "height": 187.5, "style": "POWER-TEST",
            })
        label.set_xdata("SCAFFOLD", tags)
        labels.append(label)
        symbols.append(symbol)
    source_before = [(tuple(row.dxf.insert), list(row.get_xdata("SCAFFOLD")))
                     for row in symbols]
    labels_before = [(row.text if multiline else row.dxf.text,
                      row.dxf.char_height if multiline else row.dxf.height,
                      list(row.get_xdata("SCAFFOLD")))
                     for row in labels]

    _reflow_power_annotations(list(modelspace))

    # Read actual DXF ink independently; metadata or planner scores are not proof.
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    ink = [bbox.extents([row], fast=False) for row in reopened.modelspace().query("TEXT MTEXT")]
    overlaps = [(left, right) for left in range(len(ink))
                for right in range(left + 1, len(ink))
                if _boxes_overlap_xy(ink[left], ink[right])]
    assert not overlaps, {"angle": angle, "missing_font": missing_font, "pairs": overlaps}
    assert len(ink) == 12
    for text in ink:
        assert all(not _boxes_overlap_xy(text, bbox.extents([symbol], fast=False))
                   for symbol in symbols)
    assert [(tuple(row.dxf.insert), list(row.get_xdata("SCAFFOLD")))
            for row in symbols] == source_before
    assert [(row.text if multiline else row.dxf.text,
             row.dxf.char_height if multiline else row.dxf.height,
             list(row.get_xdata("SCAFFOLD")))
            for row in labels] == labels_before
    positions = [row.dxf.all_existing_dxf_attribs() for row in labels]
    _reflow_power_annotations(list(reversed(list(modelspace))))
    assert [row.dxf.all_existing_dxf_attribs() for row in labels] == positions


def test_unplaceable_multiline_power_labels_fail_without_hiding_or_shrinking() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    for index in range(12):
        tags = [(1000, "DEVICE"), (1000, f"device_id=source-device-{index:02d}")]
        symbol = modelspace.add_blockref("POWER-DEVICE", (index * 200, 0))
        symbol.set_xdata("SCAFFOLD", tags)
        label = modelspace.add_mtext(f"Receptacle\\PC-04-{index + 1}", dxfattribs={
            "char_height": 187.5, "width": 1800,
        })
        label.set_xdata("SCAFFOLD", tags)
    before = [row.dxf.all_existing_dxf_attribs() for row in modelspace]
    with pytest.raises(ValueError, match="(search budget exceeded|cannot all fit).*detail/continuation"):
        _reflow_power_annotations(list(modelspace))
    assert [row.dxf.all_existing_dxf_attribs() for row in modelspace] == before
    assert len(modelspace.query("MTEXT")) == 12


def test_final_power_font_growth_reflows_the_same_source_labels() -> None:
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    for index in range(12):
        tags = [(1000, "DEVICE"), (1000, f"device_id=source-device-{index:02d}")]
        symbol = modelspace.add_blockref("POWER-DEVICE", (index * 200, 0))
        symbol.set_xdata("SCAFFOLD", tags)
        label = modelspace.add_text(f"R-C-04-{index + 1}", dxfattribs={"height": 100})
        label.set_xdata("SCAFFOLD", tags)
    source_before = [tuple(row.dxf.insert) for row in modelspace.query("INSERT")]
    _reflow_power_annotations(list(modelspace))
    _, solution = _normalize_text_for_scale(list(modelspace), "1:75", model_kind="power_plan")
    assert solution.scale == 75
    labels = list(modelspace.query("TEXT"))
    assert all(row.dxf.height == 187.5 for row in labels)
    ink = [bbox.extents([row], fast=False) for row in labels]
    assert all(not _boxes_overlap_xy(left, right) for index, left in enumerate(ink)
               for right in ink[index + 1:])
    assert [tuple(row.dxf.insert) for row in modelspace.query("INSERT")] == source_before


def test_power_annotation_failure_does_not_commit_partial_positions() -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    labels = []
    for index, point in enumerate(((50000, 0), (0, 0))):
        tags = [(1000, "DEVICE"), (1000, f"device_id=source-device-{index}")]
        symbol = modelspace.add_blockref("POWER-DEVICE", point)
        symbol.set_xdata("SCAFFOLD", tags)
        label = modelspace.add_text(f"C-{index + 1}", dxfattribs={"height": 175})
        label.set_xdata("SCAFFOLD", tags)
        labels.append(label)
    blocker = modelspace.add_text("XXXXXXXXXX", dxfattribs={"height": 5000})
    blocker.set_placement((-15000, -2000))
    before = [row.dxf.all_existing_dxf_attribs() for row in modelspace]
    with pytest.raises(ValueError, match="no clear candidate.*source-device-1"):
        _reflow_power_annotations(list(modelspace))
    assert [row.dxf.all_existing_dxf_attribs() for row in modelspace] == before
    assert [row.dxf.text for row in labels] == ["C-1", "C-2"]


def test_joint_power_placement_rejects_invalid_and_budget_limited_plans() -> None:
    from app.services.generators.power_annotation_layout import (
        PowerLabelCandidate, PowerLabelRequest, place_power_labels,
    )
    candidate = PowerLabelCandidate((0, 0), False, (0, 0, 10, 10))
    first = PowerLabelRequest("device-a", (0, 0), (candidate,))
    second = PowerLabelRequest("device-b", (0, 1000), (
        PowerLabelCandidate((0, 1000), False, (0, 1000, 10, 1010)),
    ))
    with pytest.raises(ValueError, match="Duplicate"):
        place_power_labels((first, first), ())
    with pytest.raises(ValueError, match="Invalid measured"):
        place_power_labels((first,), ((0, 0, float("nan"), 10),))
    with pytest.raises(ValueError, match="search budget exceeded"):
        place_power_labels((first, second), (), max_search_steps=1)
    blocked = PowerLabelRequest("device-b", (0, 0), (candidate,))
    with pytest.raises(ValueError, match="cannot all fit"):
        place_power_labels((first, blocked), ())


@pytest.mark.parametrize("boundary_kind", ("wall", "opening", "stair", "dimension", "grid"))
def test_power_label_geometry_is_read_independently_and_tamper_fails(boundary_kind: str) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    modelspace = document.modelspace()
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_center_point = (2000, 2000)
    sheet = {"sheet_id": "E-201", "model_kind": "power_plan", "viewport_scale": "1:50"}
    if boundary_kind == "dimension":
        boundary = modelspace.add_linear_dim(
            base=(0, 900), p1=(0, 0), p2=(4000, 0), override={"dimtxt": 125},
        ).dimension
        boundary.render()
        source_layer = "A-DIMS"
    elif boundary_kind == "opening":
        boundary = modelspace.add_arc((2200, 0), radius=900, start_angle=10, end_angle=170)
        source_layer = "A-DOOR"
    elif boundary_kind == "stair":
        boundary = modelspace.add_lwpolyline([(0, 900), (4000, 900), (4000, 1100)])
        source_layer = "A-STAIR"
    else:
        boundary = modelspace.add_line((0, 900), (4000, 900))
        source_layer = "A-GRID" if boundary_kind == "grid" else "A-WALL"
    boundary.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=E-201"),
                                    (1000, f"source_layer={source_layer}")])
    block = document.blocks.new("POWER-DEVICE")
    block.add_circle((0, 0), radius=25)
    symbol = modelspace.add_blockref("POWER-DEVICE", (1800, 450))
    label = modelspace.add_text("C-01", dxfattribs={"height": 125})
    for entity in (symbol, label):
        entity.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, "device_id=device-1"),
                                     (1000, "cad_sheet_id=E-201")])
    source_before = (tuple(symbol.dxf.insert), boundary.dxf.all_existing_dxf_attribs())
    _reflow_power_annotations(list(modelspace))

    def readback() -> dict:
        stream = io.StringIO()
        document.write(stream)
        return _model_metrics(ezdxf.read(io.StringIO(stream.getvalue())), sheet)

    assert readback()["power_device_boundary_overlap_count"] == 0
    ink = bbox.extents([label], fast=False)
    original_tags = list(label.get_xdata("SCAFFOLD"))
    label.translate(2200 - ink.center.x, 900 - ink.center.y, 0)
    metrics = readback()
    assert metrics["power_device_boundary_overlap_count"] == 1, metrics
    assert "device=device-1" in metrics["power_device_boundary_overlap_examples"][0]
    assert list(label.get_xdata("SCAFFOLD")) == original_tags
    assert (tuple(symbol.dxf.insert), boundary.dxf.all_existing_dxf_attribs()) == source_before


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("mutation", (None, "target", "name"))
def test_dense_power_detail_uses_only_the_actual_source_symbol_outline(twist: int, mutation: str | None) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    viewport = _prepare_sanitary_plot(document, "E-202-Z02")
    viewport.dxf.view_twist_angle = twist
    block = document.blocks.new("ACTUAL-OUTLET-OUTLINE")
    block.add_circle((0, 0), radius=100.)
    model = document.modelspace()
    symbols = []
    for identity, reference, point in (("first", "R-01", (0., 0.)), ("second", "R-02", (120., 80.))):
        tags = [(1000, "DEVICE"), (1000, f"device_id={identity}"), (1000, "semantic_type=outlet"),
                (1000, "cad_sheet_id=E-202-Z02")]
        symbol = model.add_blockref(block.name, point)
        symbol.set_xdata("SCAFFOLD", tags)
        label = model.add_text(reference, dxfattribs={"height": 125})
        label.set_xdata("SCAFFOLD", tags)
        symbols.append(symbol)
    before = [(tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD"))) for symbol in symbols]
    external = []
    _reflow_power_annotations(list(model), paper_callouts=external, annotation_mode="full_detail")
    sheet = CadSheetContract("E-202-Z02", "E-202-Z02", "POWER DETAIL", "power_plan", 2, (),
        "derived_preliminary", "1:50", power_annotation_mode="full_detail",
        viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50.,
            top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.,
            allow_annotation_crossings=True, allow_annotation_outline_targets=True))
    layout = document.layout(sheet.sheet_id)
    _draw_rcp_room_paper_callouts(layout, sheet, (), viewport, external)
    assert before == [(tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD"))) for symbol in symbols]
    if mutation == "name":
        label = next(entity for entity in layout.query("TEXT") if _xdata(entity).get("device_id") == "first"
                     and _xdata(entity).get("device_label_field") == "name")
        label.dxf.text = "Switch"
    elif mutation == "target":
        leader = next(entity for entity in layout.query("LWPOLYLINE") if _xdata(entity).get("device_id") == "first")
        vertices = list(leader.get_points("xy"))
        vertices[0] = (vertices[0][0]+.4, vertices[0][1])
        leader.set_points(vertices, format="xy")
        dot = next(entity for entity in layout.query("CIRCLE") if _xdata(entity).get("device_id") == "first")
        dot.dxf.center = (*vertices[0], 0.)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual = _model_metrics(reopened, {**asdict(sheet), "viewport_scale": sheet.scale},
        {"first": "R-01", "second": "R-02"}, {"first": "receptacle", "second": "receptacle"})
    assert (actual["power_device_annotation_error_count"] == 0) == (mutation is None), actual["power_device_annotation_error_examples"]
    if mutation is None:
        assert actual["paper_domain_text_count"] == 4
        assert actual["paper_callout_text_collision_count"] == 0
        assert actual["leader_overlap_count"] == 0


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("approved", (False, True))
@pytest.mark.parametrize("mutation", (None, "name", "reference", "anchor", "dot", "missing", "small", "symbol"))
def test_power_external_labels_keep_source_and_independent_reader_rejects_tampering(
    twist: int, mutation: str | None, approved: bool,
) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    model = document.modelspace()
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_twist_angle = twist
    block = document.blocks.new("TEST-POWER-OUTLET")
    block.add_circle((0, 0), radius=1000)
    symbol = model.add_blockref("TEST-POWER-OUTLET", (0, 0))
    tags = [(1000, "DEVICE"), (1000, "device_id=source-device"),
            (1000, "circuit_id=C-01"), (1000, "semantic_type=outlet"),
            (1000, "cad_sheet_id=E-201")]
    symbol.set_xdata("SCAFFOLD", tags)
    label = model.add_text("R-01", dxfattribs={"height": 125})
    label.set_xdata("SCAFFOLD", tags)
    source = (tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD")),
              symbol.dxf.rotation, symbol.dxf.xscale, symbol.dxf.yscale)
    external = []
    _reflow_power_annotations(list(model), paper_callouts=external)
    assert len(external) == 1 and not label.is_alive
    assert external[0].reference == "R-01"
    assert external[0].name == "Receptacle outlet"
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
                             "derived_preliminary", "1:50",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50,
                                                                allow_annotation_crossings=approved))
    layout = document.layout("E-201")
    _draw_rcp_room_paper_callouts(layout, sheet, (), viewport, external)
    labels = list(layout.query("TEXT"))
    assert len(labels) == 2
    assert all(_has_xdata_marker(entity, "POWER_DEVICE_CALLOUT") for entity in labels)
    assert not any(_has_xdata_marker(entity, "RCP_DEVICE_CALLOUT") for entity in layout
                   if entity.has_xdata("SCAFFOLD"))
    assert source == (tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD")),
                      symbol.dxf.rotation, symbol.dxf.xscale, symbol.dxf.yscale)

    def readback() -> dict[str, Any]:
        stream = io.StringIO()
        document.write(stream)
        return _model_metrics(ezdxf.read(io.StringIO(stream.getvalue())),
                              {**asdict(sheet), "viewport_scale": sheet.scale},
                              {"source-device": "R-01"})

    pristine = readback()
    assert pristine["power_device_annotation_error_count"] == 0, pristine
    assert pristine["paper_domain_text_count"] == 2
    assert pristine["paper_callout_text_collision_count"] == 0
    assert pristine["paper_annotation_viewport_overlap_count"] == 0
    assert pristine["leader_overlap_count"] == 0
    assert pristine["leader_intersection_count"] == 0
    if mutation is None:
        return
    if mutation in {"name", "reference"}:
        changed = next(row for row in labels if _xdata(row)["device_label_field"] == mutation)
        changed.dxf.text = "Incorrect source label"
    elif mutation == "anchor":
        leader = next(iter(layout.query("LWPOLYLINE")))
        points = list(leader.get_points("xy"))
        points[0] = (points[0][0] + 5, points[0][1] + 5)
        leader.set_points(points, format="xy")
    elif mutation == "dot":
        next(iter(layout.query("CIRCLE"))).translate(5, 5, 0)
    elif mutation == "missing":
        layout.delete_entity(labels[0])
    elif mutation == "small":
        labels[0].dxf.height = 1.0
    elif mutation == "symbol":
        model.delete_entity(symbol)
    corrupted = readback()
    assert corrupted["power_device_annotation_error_count"] > 0, corrupted
    assert "source-device" in " ".join(corrupted["power_device_annotation_error_examples"])


@pytest.mark.parametrize("mode", ("full_detail", "linked_overview"))
@pytest.mark.parametrize("twist", (0, 90))
def test_power_overview_and_enlarged_labels_keep_actual_identity_and_geometry(mode, twist):
    from dataclasses import asdict
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import (
        _draw_rcp_room_paper_callouts, _reflow_power_annotations,
    )
    from app.services.generators.cad_rendered_drafting_gate import _power_device_annotation_errors
    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_twist_angle = twist
    view_before = (tuple(viewport.dxf.view_center_point), viewport.dxf.view_height,
                   viewport.dxf.height, viewport.dxf.view_twist_angle)
    block = document.blocks.new("TEST-POWER-OUTLET")
    block.add_circle((0, 0), 1000)
    tags = [(1000, "DEVICE"), (1000, "device_id=source-device"),
            (1000, "semantic_type=outlet"), (1000, "type=receptacle"),
            (1000, "cad_sheet_id=E-201"), (1000, "circuit_id=C-01")]
    model = document.modelspace()
    symbol = model.add_blockref("TEST-POWER-OUTLET", (0, 0))
    symbol.set_xdata("SCAFFOLD", tags)
    label = model.add_text("R-C01-1", dxfattribs={"height": 125})
    label.set_xdata("SCAFFOLD", tags)
    before = (tuple(symbol.dxf.insert), symbol.dxf.name, tuple(symbol.get_xdata("SCAFFOLD")))
    callouts = []
    _reflow_power_annotations(list(model), paper_callouts=callouts, annotation_mode=mode,
                             detail_targets={"source-device": "E-201-Z01"})
    assert not label.is_alive and len(callouts) == 1
    assert callouts[0].compact_reference is (mode == "linked_overview")
    assert callouts[0].name == ("R-C01-1" if mode == "linked_overview" else "Receptacle outlet")
    assert callouts[0].reference == ("" if mode == "linked_overview" else "R-C01-1")
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
        "derived_preliminary", "1:50", viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50),
        power_annotation_mode=mode, power_detail_sheet_ids=("E-201-Z01",) if mode == "linked_overview" else ())
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, callouts)
    assert before == (tuple(symbol.dxf.insert), symbol.dxf.name, tuple(symbol.get_xdata("SCAFFOLD")))
    stream = io.StringIO()
    document.write(stream)
    readback = ezdxf.read(io.StringIO(stream.getvalue()))
    actual_view = next(row for row in readback.layout("E-201").query("VIEWPORT") if row.dxf.id > 1)
    assert (tuple(actual_view.dxf.view_center_point), actual_view.dxf.view_height,
            actual_view.dxf.height, actual_view.dxf.view_twist_angle) == view_before
    assert actual_view.dxf.view_height / actual_view.dxf.height == 50.
    failures = _power_device_annotation_errors(readback, asdict(sheet), {"source-device": "R-C01-1"},
                                               {"source-device": "receptacle"})
    assert not failures, failures
    labels = list(readback.layout("E-201").query("TEXT"))
    text = [row.dxf.text for row in labels]
    assert set(text) == ({"R-C01-1"} if mode == "linked_overview"
                         else {"Receptacle outlet", "R-C01-1"})
    assert len(labels) == (1 if mode == "linked_overview" else 2)
    left, bottom = actual_view.dxf.center.x-actual_view.dxf.width/2, actual_view.dxf.center.y-actual_view.dxf.height/2
    right, top = left+actual_view.dxf.width, bottom+actual_view.dxf.height
    glyphs = {}
    for row in labels:
        data = _xdata(row)
        field, side = data["device_label_field"], data["callout_side"]
        assert row.dxf.height == (3. if mode == "linked_overview" or field == "name" else 2.5)
        style = readback.styles.get(row.dxf.style)
        assert style.get_extended_font_data() == ("Sarabun", False, False)
        assert style.dxf.font == "Sarabun-Regular.ttf"
        assert (style.dxf.width, style.dxf.oblique, style.dxf.generation_flags) == (1., 0., 0)
        extent = bbox.extents([row], fast=False)
        assert extent.has_data
        rail = {"left": (left-50., bottom, left-1., top), "right": (right+1., bottom, right+50., top),
                "top": (left+1., top+1., right-1., top+sheet.viewport_policy.top_annotation_band_height_mm-1.),
                "bottom": (left+1., bottom-sheet.viewport_policy.bottom_annotation_band_height_mm+1., right-1., bottom-1.)}[side]
        assert rail[0] <= extent.extmin.x <= extent.extmax.x <= rail[2]
        assert rail[1] <= extent.extmin.y <= extent.extmax.y <= rail[3]
        glyphs[field] = extent
    if mode == "full_detail":
        assert glyphs["name"].extmin.y-glyphs["reference"].extmax.y >= .5-1e-8
    reference_label = next(row for row in readback.layout("E-201").query("TEXT")
                           if _xdata(row).get("device_label_field") == "reference")
    glyph = bbox.extents([reference_label], fast=False)
    endpoint = list(readback.layout("E-201").query("LWPOLYLINE"))[0].get_points("xy")[-1]
    assert abs(endpoint[1]-(glyph.extmin.y+glyph.extmax.y)/2) < 1e-9
    assert abs(min(abs(endpoint[0]-glyph.extmin.x), abs(endpoint[0]-glyph.extmax.x))-1.5) < 1e-9


@pytest.mark.parametrize("information_height,expected_scale", ((60, 100), (86, 150), (150, 250)))
def test_viewport_fit_reserves_actual_a3_information_band(information_height, expected_scale):
    from app.services.generators.cad_package_contract import CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _select_viewport_solution

    policy = CadViewportPolicy(preferred_scale=50, annotation_rail_width_mm=45,
        top_annotation_band_height_mm=20, bottom_annotation_band_height_mm=32,
        information_band_height_mm=information_height)
    solution = _select_viewport_solution((0, 0, 8000, 13000), "AUTO_STANDARD", viewport_policy=policy)
    assert solution.scale == expected_scale
    actual_height = 297-20-information_height-7-20-32
    assert 13000*1.05 <= actual_height*solution.scale


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", [None, "unknown_mode", "wrong_kind", "missing_id"])
async def test_rcp_room_crop_is_a_declared_native_viewport_contract(mutation) -> None:
    source = await _input_from_spec(_one_phase_spec())
    document = CompositeAssembler().doc
    crop = {"mode": "source_rcp_room", "source_kind": "room_boundary", "source_id": "room-1",
            "bounds_mm": (-400., -400., 4400., 5400.), "source_bounds_mm": (-400., -400., 4400., 5400.)}
    if mutation == "unknown_mode":
        crop["mode"] = "arbitrary_crop"
    elif mutation == "wrong_kind":
        crop["source_kind"] = "plan_zone"
    elif mutation == "missing_id":
        crop["source_id"] = ""
    def draw():
        DXFGenerator()._draw_paper_space(document, source, "RCP-CROP-CONTROL", 1,
            source.design_run_id, source.export_id, (-400., -400., 4400., 5400.), 50, 1,
            layout_name="E-101-R01", viewport_crop=crop)
    if mutation is not None:
        with pytest.raises(ValueError, match="supported source contract"):
            draw()
        return
    draw()
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    viewport = next(row for row in reopened.layout("E-101-R01").query("VIEWPORT") if row.dxf.id > 1)
    assert _xdata(viewport)["viewport_crop_mode"] == "source_rcp_room"
    assert _xdata(viewport)["viewport_crop_source_kind"] == "room_boundary"
    assert _xdata(viewport)["viewport_crop_source_id"] == "room-1"
    assert viewport.dxf.view_height / viewport.dxf.height == pytest.approx(50.)


async def test_sanitary_overview_reserves_real_title_and_warning_ink_before_scale() -> None:
    from app.services.generators.cad_package_contract import build_cad_package_contract
    from app.services.generators.discipline_dxf_package import _annotate_paper_contract, _select_viewport_solution

    source = await _input_from_spec(_one_phase_spec())
    contract = build_cad_package_contract(build_drawing_set_model(source).to_payload())
    discipline = next(row for row in contract.files if row.discipline == "sanitary")
    sheet = next(row for row in discipline.sheets if row.sheet_id == "P-201")
    # Actual red overview bounds from the retained area_rows scenario.
    bounds = (0., 0., 15933., 15288.)
    solution = _select_viewport_solution(bounds, sheet.scale, viewport_policy=sheet.viewport_policy)
    assert solution.scale == 100
    document = CompositeAssembler().doc
    DXFGenerator()._draw_paper_space(
        document, source, "ACTUAL-SANITARY-FRAME", 1, source.design_run_id, source.export_id,
        bounds, solution.scale, 1, layout_name=sheet.sheet_id, sheet_number=sheet.sheet_number,
        drawing_title=sheet.drawing_title, source_status=sheet.source_status,
        viewport_policy=asdict(sheet.viewport_policy),
    )
    _annotate_paper_contract(document.layout(sheet.sheet_id), sheet=sheet, package_contract=contract,
                             discipline_contract=discipline)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    paper = reopened.layout("P-201")
    view = next(row for row in paper.query("VIEWPORT") if row.dxf.id > 1)
    assert view.dxf.height == 163
    assert view.dxf.view_height / view.dxf.height == 100
    assert 15288*1.05 <= view.dxf.view_height
    block = next(row for row in paper.query("INSERT") if row.dxf.name == "SCAFFOLD-TITLEBLOCK")
    assert block.get_attrib_text("SCALE") == "1:100"
    title_bounds = bbox.extents(list(block.virtual_entities()), fast=False)
    assert title_bounds.extmax.y == 65
    text = [row for row in paper.query("TEXT MTEXT") if row.dxf.layer == "X-TBLK"]
    assert any("NOT FOR CONSTRUCTION" in (row.plain_text() if row.dxftype() == "MTEXT" else row.dxf.text) for row in text)
    assert all(bbox.extents([row], fast=False).extmax.y <= 65 for row in text)
    assert all(row.dxf.height >= 2.5 for row in text)
    assert view.dxf.center.y - view.dxf.height/2 - 32 >= title_bounds.extmax.y + 7


@pytest.mark.asyncio
async def test_a2_power_paper_write_reopen_preserves_true_scale_and_printable_bounds():
    from app.services.generators.cad_package_contract import CadViewportPolicy

    source = await _input_from_spec(_one_phase_spec())
    document = CompositeAssembler().doc
    policy = CadViewportPolicy(paper_format="A2", preferred_scale=100, allowed_scales=(100,),
        drawing_zone_width_mm=574, drawing_zone_height_mm=333, annotation_rail_width_mm=45,
        top_annotation_band_height_mm=20, bottom_annotation_band_height_mm=47)
    DXFGenerator()._draw_paper_space(document, source, "A2-PAPER-CONTROL", 1,
        source.design_run_id, source.export_id, (0,0,10000,20000), 100, 1,
        layout_name="E-201", viewport_policy=asdict(policy))
    stream = io.StringIO()
    document.write(stream)
    paper = ezdxf.read(io.StringIO(stream.getvalue())).layout("E-201")
    assert (paper.dxf.paper_width, paper.dxf.paper_height) == (594,420)
    assert paper.dxf.paper_size == "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
    view = next(v for v in paper.query("VIEWPORT") if v.dxf.id > 1)
    assert view.dxf.view_height/view.dxf.height == 100
    assert view.dxf.height == 266
    assert view.dxf.center.x+view.dxf.width/2 <= 584
    assert view.dxf.center.y+view.dxf.height/2 <= 410
    title = next(e for e in paper.query("INSERT") if e.dxf.name == "SCAFFOLD-TITLEBLOCK")
    assert title.get_attrib_text("SCALE") == "1:100"
    title_bounds = bbox.extents(list(title.virtual_entities()), fast=False)
    assert title_bounds.extmax.x == 584
    bars = list(paper.query('LWPOLYLINE[layer=="X-SCBAR"]'))
    bounds = bbox.extents(bars, fast=False)
    assert bounds.size.x == 50 and len(bars) == 5


@pytest.mark.parametrize("side", ("top", "bottom"))
@pytest.mark.parametrize("twist", (0, 90))
def test_power_horizontal_landing_reaches_a_real_wide_name_glyph(side, twist):
    from dataclasses import asdict
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts
    from app.services.generators.cad_rendered_drafting_gate import _power_device_annotation_errors

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_twist_angle = twist
    inverse = viewport.get_transformation_matrix()
    inverse.inverse()
    source = inverse.transform((150, 240 if side == "top" else 60, 0))
    block = document.blocks.new("OUTLET")
    block.add_circle((0, 0), 100)
    tags = [(1000, "DEVICE"), (1000, "device_id=wide-name"), (1000, "semantic_type=outlet"),
            (1000, "cad_sheet_id=E-201"), (1000, "type=receptacle")]
    symbol = document.modelspace().add_blockref("OUTLET", source)
    symbol.set_xdata("SCAFFOLD", tags)
    sheet = CadSheetContract("E-201", "E-201", "POWER", "power_plan", 1, (), "derived_preliminary", "1:50",
        viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45, top_annotation_band_height_mm=20,
                                          bottom_annotation_band_height_mm=32), power_annotation_mode="full_detail")
    callout = _PowerDevicePaperCallout("wide-name", "Receptacle outlet", "C-03",
                                      (source.x, source.y), tuple(tags))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, (callout,))
    stream = io.StringIO()
    document.write(stream)
    readback = ezdxf.read(io.StringIO(stream.getvalue()))
    leader = next(iter(readback.layout("E-201").query("LWPOLYLINE")))
    assert _xdata(leader)["callout_side"] == side
    assert not _power_device_annotation_errors(readback, asdict(sheet), {"wide-name": "C-03"},
                                               {"wide-name": "receptacle"})


@pytest.mark.parametrize("type_count,detail_count", ((1, 1), (5, 2), (5, 8)))
def test_power_footer_legend_uses_reserved_band_not_information_height(type_count, detail_count):
    from app.services.generators.cad_package_contract import (
        CadSheetContract, CadViewportPolicy, annotation_legend_vertical_layout,
    )
    from app.services.generators.discipline_dxf_package import _draw_power_overview_legend

    names = [("outlet", "R - Receptacle outlet"), ("switch", "SW - Switch"),
             ("ac_unit", "AC - Air-conditioning unit"), ("water_heater", "WH - Water heater"),
             ("water_pump", "WP - Water pump")][:type_count]
    targets = tuple(f"E-201-Z{index:02d}" for index in range(1, detail_count+1))
    _, reserve = annotation_legend_vertical_layout(math.ceil(type_count/3)+math.ceil(detail_count/3))
    extra = max(reserve-15, 0)
    policy = CadViewportPolicy(annotation_rail_width_mm=45, top_annotation_band_height_mm=20,
        bottom_annotation_band_height_mm=32+extra, bottom_legend_reserved_height_mm=reserve)
    sheet = CadSheetContract("E-201", "E-201", "POWER OVERVIEW", "power_plan", 1, (),
        "derived_preliminary", "1:100", viewport_policy=policy,
        power_annotation_mode="linked_overview", power_detail_sheet_ids=targets)
    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    layout = document.layouts.new("E-201")
    viewport = layout.add_viewport(center=(210, 109+extra+(158-extra)/2), size=(310, 158-extra),
                                   view_center_point=(0, 0), view_height=(158-extra)*100)
    viewport.dxf.id = 2
    with pytest.raises(ValueError, match="actual legend exceeds its reserved source inventory"):
        _draw_power_overview_legend(layout, replace(sheet, viewport_policy=replace(
            policy, bottom_legend_reserved_height_mm=reserve-.1)), names)
    _draw_power_overview_legend(layout, sheet, names)
    stream = io.StringIO()
    document.write(stream)
    readback = ezdxf.read(io.StringIO(stream.getvalue()))
    labels = list(readback.layout("E-201").query("TEXT"))
    assert len(labels) == type_count+detail_count
    assert {row.dxf.text for row in labels} == {text for _, text in names} | {f"Detail: {name} (1:50)" for name in targets}
    boxes = [bbox.extents([row], fast=False) for row in labels]
    assert all(78 <= box.extmin.y <= box.extmax.y <= 77+reserve for box in boxes)
    assert all(box.extmax.x <= 410 for box in boxes)
    assert not any(_boxes_overlap_xy(a, b) for index, a in enumerate(boxes) for b in boxes[index+1:])
    assert all(row.dxf.height == 3 for row in labels)
    assert policy.information_band_height_mm == 60


def test_power_rail_transfer_is_complete_deterministic_and_rejects_invalid_ink() -> None:
    from app.services.generators.power_annotation_layout import (
        PowerLabelCandidate, PowerLabelRequest, plan_power_labels_with_rails,
    )

    shared = PowerLabelCandidate((100, 100), False, (100, 100, 200, 200))
    remote = PowerLabelCandidate((1000, 1000), False, (1000, 1000, 1100, 1100))
    requests = [PowerLabelRequest("constrained-low", (0, 0), (shared,)),
                PowerLabelRequest("constrained-high", (0, 500), (shared,)),
                PowerLabelRequest("independent", (1000, 0), (remote,))]
    plan, deferred = plan_power_labels_with_rails(requests, (), clearance=10)
    assert deferred == {"constrained-low"}
    assert set(plan) == {"constrained-high", "independent"}
    assert set(plan) | deferred == {row.source_id for row in requests}
    assert not set(plan) & deferred
    assert plan_power_labels_with_rails(list(reversed(requests)), (), clearance=10) == (plan, deferred)
    blocked = PowerLabelRequest("static-obstacle", (0, 0), (shared,))
    assert plan_power_labels_with_rails([blocked], (shared.bounds,)) == ({}, {"static-obstacle"})
    with pytest.raises(ValueError, match="Duplicate"):
        plan_power_labels_with_rails([requests[0], requests[0]], ())
    invalid = PowerLabelRequest("invalid", (float("nan"), 0), (shared,))
    with pytest.raises(ValueError, match="Invalid"):
        plan_power_labels_with_rails([invalid], ())


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("scale", (50, 75))
@pytest.mark.parametrize("mutation", (None, "clearance"))
def test_power_paper_leader_clears_actual_round_device_corner(twist: int, scale: int, mutation: str | None) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout

    assembler = CompositeAssembler()
    document, model = assembler.doc, assembler.msp
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_center_point = (0, 4000)
    viewport.dxf.view_height = float(viewport.dxf.height) * scale
    viewport.dxf.view_twist_angle = twist
    devices = [
        {"id": "source-switch", "device_type": "switch", "label": "SW-C-01-5",
         "floor_number": 1, "x_mm": 333.3, "y_mm": 4413.3, "load_type": "lighting"},
        {"id": "source-outlet", "device_type": "receptacle", "label": "R-C-04-8",
         "floor_number": 1, "x_mm": 187.5, "y_mm": 4267.5, "load_type": "receptacle"},
    ]
    ElectricalContributor().contribute(model, devices, 0, 0, "SOURCE", 1)
    for entity in model:
        entity.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), (1000, "cad_sheet_id=E-201")])
    switch = next(row for row in model.query("INSERT") if _xdata(row)["device_id"] == "source-switch")
    outlet = next(row for row in model.query("INSERT") if _xdata(row)["device_id"] == "source-outlet")
    for label in list(model.query("TEXT")):
        if _xdata(label)["device_id"] == "source-switch":
            model.delete_entity(label)
        else:
            label.set_placement((2500, 2500))
            label.dxf.height = 2.5 * scale
    before = [(tuple(row.dxf.insert), tuple(row.get_xdata("SCAFFOLD"))) for row in (switch, outlet)]
    external = _PowerDevicePaperCallout("source-switch", "Switch", "SW-C-01-5",
                                       (333.3, 4413.3), tuple(switch.get_xdata("SCAFFOLD")))
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
                             "derived_preliminary", f"1:{scale}",
                             viewport_policy=CadViewportPolicy(annotation_rail_width_mm=50))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, (external,))
    assert before == [(tuple(row.dxf.insert), tuple(row.get_xdata("SCAFFOLD"))) for row in (switch, outlet)]
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual_view = next(row for row in reopened.layout("E-201").query("VIEWPORT") if int(row.dxf.id) > 1)
    other = next(row for row in reopened.modelspace().query("INSERT") if _xdata(row)["device_id"] == "source-outlet")
    ring = next(row for row in other.virtual_entities() if row.dxftype() == "CIRCLE")
    center = _paper_space_point(actual_view, (ring.dxf.center.x, ring.dxf.center.y))
    radius = float(ring.dxf.radius) / scale
    points = [tuple(point) for point in next(iter(reopened.layout("E-201").query("LWPOLYLINE"))).get_points("xy")]
    assert points[0] == pytest.approx(_paper_space_point(actual_view, (333.3, 4413.3)))
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        assert dx * dx + dy * dy > 0., "Delivered power leader contains a zero-length segment"
        t = min(1., max(0., ((center[0] - a[0]) * dx + (center[1] - a[1]) * dy) / (dx * dx + dy * dy)))
        assert math.dist((a[0] + t * dx, a[1] + t * dy), center) > radius + 1.
    metrics = _model_metrics(reopened, {**asdict(sheet), "viewport_scale": sheet.scale},
                             {"source-switch": "SW-C-01-5", "source-outlet": "R-C-04-8"},
                             {"source-switch": "switch", "source-outlet": "receptacle"})
    assert metrics["power_device_annotation_error_count"] == 0, metrics["power_device_annotation_error_examples"]
    assert metrics["paper_callout_text_collision_count"] == 0
    if mutation is not None:
        leader = next(iter(reopened.layout("E-201").query("LWPOLYLINE")))
        bad_x, bad_y = center[0] + radius + .5, center[1] - radius - 2.
        leader.set_points((points[0], (bad_x, points[0][1]), (bad_x, bad_y),
                           (points[-2][0], bad_y), points[-2], points[-1]), format="xy")
        stream = io.StringIO()
        reopened.write(stream)
        broken = ezdxf.read(io.StringIO(stream.getvalue()))
        corrupt = _model_metrics(broken, {**asdict(sheet), "viewport_scale": sheet.scale},
                                 {"source-switch": "SW-C-01-5", "source-outlet": "R-C-04-8"},
                                 {"source-switch": "switch", "source-outlet": "receptacle"})
        assert corrupt["power_device_annotation_error_count"] > 0, corrupt
        assert "source-switch" in " ".join(corrupt["power_device_annotation_error_examples"])


@pytest.mark.parametrize("side", ("top", "bottom"))
def test_dense_power_horizontal_landings_clear_neighboring_measured_glyphs(side: str) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.cad_rendered_drafting_gate import _paper_to_model
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout

    document = CompositeAssembler().doc
    viewport = _prepare_sanitary_plot(document, "E-201")
    sources = tuple((f"pump-{index}", (100. + index, (247. - index * 9.) if side == "top" else (53. + index * 9.)))
                    for index in range(3))
    callouts = tuple(_PowerDevicePaperCallout(identity, "Switch", f"SW-L01-{index + 1}",
                    _paper_to_model(viewport, anchor), ((1000, f"device_id={identity}"),))
                    for index, (identity, anchor) in enumerate(sources))
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
        "derived_preliminary", "1:50", viewport_policy=CadViewportPolicy(
            annotation_rail_width_mm=45., top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, callouts)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    paper = reopened.layout("E-201")
    leaders, labels = list(paper.query("LWPOLYLINE")), list(paper.query("TEXT"))
    assert len(leaders) == 3 and len(labels) == 6
    for identity, anchor in sources:
        own = [entity for entity in labels if _xdata(entity)["device_id"] == identity]
        assert {_xdata(entity)["callout_side"] for entity in own} == {side}
        assert {entity.dxf.text for entity in own} == {"Switch", f"SW-L01-{int(identity[-1]) + 1}"}
        leader = next(entity for entity in leaders if _xdata(entity)["device_id"] == identity)
        points = list(leader.get_points("xy"))
        assert points[0] == pytest.approx(anchor)
        assert points[-1][1] == pytest.approx(points[-2][1])
        assert points[-1][0] - points[-2][0] == pytest.approx(4.)
        x, y = points[-1]
        glyph_boxes = [bbox.extents([label], fast=False) for label in own]
        gap = min(((x - max(box.extmin.x, min(x, box.extmax.x))) ** 2
                   + (y - max(box.extmin.y, min(y, box.extmax.y))) ** 2) ** 0.5 for box in glyph_boxes)
        assert 1. < gap <= 2., (identity, gap)
        for label in labels:
            if _xdata(label)["device_id"] == identity:
                continue
            box = bbox.extents([label], fast=False)
            for a, b in zip(points, points[1:]):
                assert (max(a[0], b[0]) < box.extmin.x - 1 or min(a[0], b[0]) > box.extmax.x + 1
                        or max(a[1], b[1]) < box.extmin.y - 1 or min(a[1], b[1]) > box.extmax.y + 1), (identity, label.dxf.text, a, b)


@pytest.mark.parametrize("rotation", [0., 90.])
def test_power_dense_details_split_by_inventory_without_changing_scale_or_source(rotation) -> None:
    from app.services.generators.cad_package_contract import (
        CadViewportPolicy, _density_limited_power_zone_bounds, _sanitary_plan_zone_bounds, _electrical_contract,
    )

    policy = CadViewportPolicy(preferred_scale=50, annotation_rail_width_mm=46.,
                               top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.)
    devices = [{"id": f"device-{x}-{y}", "device_type": "receptacle", "label": f"R-{x}-{y}",
                "floor_number": 1, "x_mm": 1000.+1500*x, "y_mm": 1000.+1000*y}
               for y in range(6) for x in range(8)]
    rooms = [{"id": "room-1", "name": "Room", "boundary_vertices": [(0., 0.), (14000., 0.),
                                                                 (14000., 7000.), (0., 7000.)]}]
    before = deepcopy(devices)
    initial = _sanitary_plan_zone_bounds((0., 0., 14000., 7000.), policy, building_rotation_deg=rotation)
    actual = _density_limited_power_zone_bounds(initial, policy, devices, rooms)
    assert len(actual) > len(initial)
    assert actual == _density_limited_power_zone_bounds(initial, policy, list(reversed(devices)), rooms)
    assert devices == before
    assert all(sum(box[0] <= row["x_mm"] <= box[2] and box[1] <= row["y_mm"] <= box[3]
                   for row in devices) <= 26 for box in actual)
    # Independent full-footprint coverage, including bodies near subdivision cuts.
    assert all(any(box[0] <= row["x_mm"]-150 and row["x_mm"]+150 <= box[2]
                   and box[1] <= row["y_mm"]-150 and row["y_mm"]+150 <= box[3] for box in actual)
               for row in devices)
    assert all(any(box[0] <= x <= box[2] and box[1] <= y <= box[3] for box in actual)
               for x in range(0, 14001, 250) for y in range(0, 7001, 250))
    sparse = devices[:2]
    assert _density_limited_power_zone_bounds(initial, policy, sparse, rooms) == initial
    contract = _electrical_contract({"devices": devices, "floors": [{"floor_number": 1, "rooms": rooms}]},
                                    (1,), building_rotation_deg=rotation)
    details = [row for row in contract.sheets if row.viewport_crop_mode == "source_plan_zone"]
    assert tuple(row.viewport_crop_bounds_mm for row in details) == actual
    assert all(row.scale == "1:50" and row.viewport_policy.allowed_scales == (50,) for row in details)
    assert all(row.viewport_policy.annotation_rail_width_mm == 46.0 for row in details)
    overview, = [row for row in contract.sheets if row.sheet_id == "E-201"]
    assert overview.power_detail_sheet_ids == tuple(row.sheet_id for row in details)


@pytest.mark.parametrize("count", [1, 50])
def test_power_density_requires_coordinates_only_when_spatial_split_is_needed(count) -> None:
    from app.services.generators.cad_package_contract import CadViewportPolicy, _density_limited_power_zone_bounds

    zones = ((0., 0., 4000., 4000.),)
    devices = [{"id": str(index)} for index in range(count)]
    if count == 1:
        assert _density_limited_power_zone_bounds(zones, CadViewportPolicy(), devices, []) == zones
    else:
        with pytest.raises(ValueError, match="requires source coordinates"):
            _density_limited_power_zone_bounds(zones, CadViewportPolicy(), devices, [])
    assert len(devices) == count and all("x_mm" not in row for row in devices)


def test_power_coincident_dense_details_fail_closed_without_dropping_devices() -> None:
    from app.services.generators.cad_package_contract import CadViewportPolicy, _density_limited_power_zone_bounds

    devices = [{"x_mm": 2000., "y_mm": 2000.} for _ in range(50)]
    with pytest.raises(ValueError, match="density cannot be split"):
        _density_limited_power_zone_bounds(((0., 0., 4000., 4000.),), CadViewportPolicy(), devices, [])
    assert len(devices) == 50


@pytest.mark.parametrize("kind,mode,crop,expected", [
    ("power_plan", "linked_overview", "", .5),
    ("lighting_rcp", "linked_overview", "", .5),
    ("power_plan", "full_detail", "source_plan_zone", 1.),
    ("lighting_rcp", "full_detail", "source_rcp_room", 1.),
    ("power_plan", "linked_overview", "source_plan_zone", 1.),
    ("power_plan", "full", "", 1.),
    ("floor_plan", "linked_overview", "", 1.),
])
def test_circle_half_mm_buffer_is_only_for_explicit_electrical_overviews(kind, mode, crop, expected) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract
    from app.services.generators.discipline_dxf_package import _CalloutRoutingInk, _overview_routing_ink
    from app.services.generators.orthogonal_annotation_route import CircularAnnotationObstacle

    original = _CalloutRoutingInk(((1., 2., 3., 4.),), (), {"rectangle": (5., 6., 7., 8.)},
                                 {"circle": CircularAnnotationObstacle((10., 10.), 2.)}, ())
    sheet = CadSheetContract("E-201", "E-201", "Test", kind, 1, (), "derived_preliminary", "1:100",
        power_annotation_mode=mode, rcp_annotation_mode=mode, viewport_crop_mode=crop)
    actual = _overview_routing_ink(original, sheet)
    assert actual.symbol_circles["circle"].clearance(1.) == expected
    assert actual.symbol_circles["circle"].radius == original.symbol_circles["circle"].radius
    assert actual.symbol_circles["circle"].center == original.symbol_circles["circle"].center
    assert actual.text == original.text and actual.symbol_bounds == original.symbol_bounds
    assert original.symbol_circles["circle"].clearance_mm is None


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("spacing", (.65, 1.5))
@pytest.mark.parametrize("mutation", (None, "wrong_device"))
def test_power_overview_uses_own_circle_edge_when_centre_has_no_clear_exit(twist: int, mutation: str | None, spacing: float) -> None:
    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.cad_rendered_drafting_gate import _paper_to_model
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_height = float(viewport.dxf.height) * 150
    viewport.dxf.view_twist_angle = twist
    block = document.blocks.new("ACTUAL-OUTLET-RING")
    block.add_circle((0, 0), 100)
    model = document.modelspace()
    other_center = (100.+spacing, 150.)
    for identity, paper_point in (("source-outlet", (100., 150.)), ("other-outlet", other_center)):
        symbol = model.add_blockref(block.name, _paper_to_model(viewport, paper_point))
        tags = [(1000, "DEVICE"), (1000, f"device_id={identity}"), (1000, "circuit_id=C-01"),
                (1000, "semantic_type=outlet"), (1000, "cad_sheet_id=E-201")]
        symbol.set_xdata("SCAFFOLD", tags)
        if identity == "source-outlet":
            source_tags = tuple(tags)
            anchor = (float(symbol.dxf.insert.x), float(symbol.dxf.insert.y))
        else:
            label = model.add_text("R-02", dxfattribs={"height": 375, "insert": _paper_to_model(viewport, (140., 180.))})
            label.set_xdata("SCAFFOLD", tags)
    before = [(tuple(row.dxf.insert), tuple(row.get_xdata("SCAFFOLD"))) for row in model.query("INSERT")]
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:150",
        power_annotation_mode="linked_overview", power_detail_sheet_ids=("E-201-Z01",),
        viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                                         bottom_annotation_band_height_mm=32.))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, (
        _PowerDevicePaperCallout("source-outlet", "R-01", "", anchor, source_tags, compact_reference=True),
    ))
    assert before == [(tuple(row.dxf.insert), tuple(row.get_xdata("SCAFFOLD"))) for row in model.query("INSERT")]
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    leader, = reopened.layout("E-201").query("LWPOLYLINE")
    points = tuple(leader.get_points("xy"))
    # Independent actual-circle metrology; no producer target helper is used.
    # With the approved buffer,1.5mm spacing permits the actual centre;
    # the dense.65mm case still requires an actual own-outline port.
    assert math.dist(points[0], (100., 150.)) == pytest.approx(100/150 if spacing == .65 else 0., abs=1e-7)
    for a, b in zip(points, points[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        t = max(0., min(1., ((other_center[0]-a[0])*dx+(other_center[1]-a[1])*dy)/(dx*dx+dy*dy)))
        assert math.dist((a[0]+t*dx, a[1]+t*dy), other_center)-100/150 > .5
    if spacing == .65:
        assert math.dist(points[0], other_center)-100/150 < 1.
    if mutation == "wrong_device":
        leader.set_points(((other_center[0] + 100/150, 150.), *points[1:]), format="xy")
        dot, = reopened.layout("E-201").query("CIRCLE")
        dot.dxf.center = (other_center[0] + 100/150, 150., 0.)
        stream = io.StringIO()
        reopened.write(stream)
        reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    metrics = _model_metrics(reopened, {**asdict(sheet), "viewport_scale": "1:150"},
                             {"source-outlet": "R-01", "other-outlet": "R-02"},
                             {"source-outlet": "receptacle", "other-outlet": "receptacle"})
    if mutation is None:
        assert metrics["power_device_annotation_error_count"] == 0, metrics["power_device_annotation_error_examples"]
        assert metrics["paper_callout_text_collision_count"] == 0
    else:
        assert metrics["power_device_annotation_error_count"] > 0
        assert any("source-outlet" in error and "wrong source device" in error for error in metrics["power_device_annotation_error_examples"])


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("scale", (50, 75))
def test_power_paper_labels_use_all_four_reserved_sides_with_individual_landings(
    twist: int, scale: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dataclasses import asdict

    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.cad_rendered_drafting_gate import _paper_to_model
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout
    from app.services.generators import discipline_dxf_package as generator

    requests = []
    original_routing = generator.route_orthogonal_annotations

    def capture_requests(rows, **kwargs):
        requests.extend(rows)
        return original_routing(rows, **kwargs)

    monkeypatch.setattr(generator, "route_orthogonal_annotations", capture_requests)

    assembler = CompositeAssembler()
    document, model = assembler.doc, assembler.msp
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_height = float(viewport.dxf.height) * scale
    viewport.dxf.view_twist_angle = twist
    expected_sides = {
        "left-1": ("left", (53., 150.)), "left-2": ("left", (53., 100.)),
        "right-1": ("right", (247., 150.)), "right-2": ("right", (247., 100.)),
        "top-1": ("top", (100., 247.)), "top-2": ("top", (175., 247.)),
        "bottom-1": ("bottom", (100., 53.)), "bottom-2": ("bottom", (175., 53.)),
    }
    devices = [{"id": identity, "device_type": "switch", "label": f"SW-{identity}",
                "floor_number": 1, "x_mm": _paper_to_model(viewport, point)[0],
                "y_mm": _paper_to_model(viewport, point)[1], "load_type": "lighting"}
               for identity, (_, point) in expected_sides.items()]
    ElectricalContributor().contribute(model, devices, 0, 0, "SOURCE", 1)
    for entity in model:
        entity.set_xdata("SCAFFOLD", [*entity.get_xdata("SCAFFOLD"), (1000, "cad_sheet_id=E-201")])
    for label in list(model.query("TEXT MTEXT")):
        model.delete_entity(label)
    inserts = {str(_xdata(entity)["device_id"]): entity for entity in model.query("INSERT")}
    original = {identity: tuple(entity.dxf.insert) for identity, entity in inserts.items()}
    callouts = tuple(_PowerDevicePaperCallout(row["id"], "Switch", row["label"],
                    (row["x_mm"], row["y_mm"]), tuple(inserts[row["id"]].get_xdata("SCAFFOLD"))) for row in devices)
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
        "derived_preliminary", f"1:{scale}", viewport_policy=CadViewportPolicy(
            annotation_rail_width_mm=45., top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, (), viewport, callouts)
    # The real router must receive usable hints, not a corridor endpoint that
    # fails its exact four-mm landing contract and silently falls back to A*.
    for row in requests:
        if expected_sides[row.source_id][0] in {"left", "right"}:
            assert row.preferred_routes, row.source_id
            assert all(points[-2:] == (row.landing_start, row.landing)
                       for points in row.preferred_routes), row.source_id
            assert all(a != b for points in row.preferred_routes
                       for a, b in zip(points, points[1:])), row.source_id
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual = {str(_xdata(entity)["device_id"]): entity for entity in reopened.modelspace().query("INSERT")}
    assert {identity: tuple(entity.dxf.insert) for identity, entity in actual.items()} == original
    labels = list(reopened.layout("E-201").query("TEXT MTEXT"))
    leaders = list(reopened.layout("E-201").query("LWPOLYLINE"))
    assert len(labels) == 2 * len(devices) and len(leaders) == len(devices)
    for identity, (side, point) in expected_sides.items():
        own = [entity for entity in labels if _xdata(entity)["device_id"] == identity]
        assert {str(_xdata(entity)["callout_side"]) for entity in own} == {side}, identity
        assert all(float(entity.dxf.get("rotation", 0)) % 360 == 0 for entity in own)
        assert {str(_xdata(entity)["device_label_field"]): entity.dxf.text for entity in own} == {
            "name": "Switch", "reference": f"SW-{identity}"}
        route = next(entity for entity in leaders if _xdata(entity)["device_id"] == identity)
        points = list(route.get_points("xy"))
        assert points[0] == pytest.approx(point)
        assert points[-1][1] == pytest.approx(points[-2][1])
        assert abs(points[-1][0] - points[-2][0]) >= 3.99
        assert all(abs(a[0] - b[0]) < .01 or abs(a[1] - b[1]) < .01 for a, b in zip(points, points[1:]))
        ink = bbox.extents(own, fast=False)
        if side == "top":
            assert ink.extmin.y > 250. and ink.extmax.y < 270.
        elif side == "bottom":
            assert ink.extmin.y > 18. and ink.extmax.y < 50.
    sheet_data = {**asdict(sheet), "viewport_scale": sheet.scale}
    metrics = _model_metrics(reopened, sheet_data,
                             {row["id"]: row["label"] for row in devices}, {row["id"]: row["device_type"] for row in devices})
    assert metrics["power_device_annotation_error_count"] == 0, metrics["power_device_annotation_error_examples"]
    assert metrics["paper_callout_text_collision_count"] == 0

    for field in ("height", "view_height"):
        invalid_view = ezdxf.read(io.StringIO(stream.getvalue()))
        changed_view = next(row for row in invalid_view.layout("E-201").query("VIEWPORT") if int(row.dxf.id) > 1)
        changed_view.dxf.set(field, 0.)
        rejected = _model_metrics(invalid_view, sheet_data,
            {row["id"]: row["label"] for row in devices}, {row["id"]: row["device_type"] for row in devices})
        assert "invalid actual power viewport scale" in " ".join(rejected["power_device_annotation_error_examples"])

    for mutation, expected in (("side", "declared side"), ("band", "reserved band"),
                               ("ordering", "four-side ordering"),
                               ("untagged_note", "paper text"), ("leader_text", "paper text")):
        broken = ezdxf.read(io.StringIO(stream.getvalue()))
        paper = broken.layout("E-201")
        if mutation in {"leader_text", "untagged_note"}:
            from ezdxf.enums import TextEntityAlignment

            leader = next(entity for entity in paper.query("LWPOLYLINE")
                          if _xdata(entity).get("device_id") == "top-1")
            points = list(leader.get_points("xy"))
            if mutation == "leader_text":
                neighbor = next(entity for entity in paper.query("TEXT")
                                if _xdata(entity).get("device_id") == "top-2"
                                and _xdata(entity).get("device_label_field") == "name")
                box = bbox.extents([neighbor], fast=False)
                x, y = (box.extmin.x + box.extmax.x) / 2, (box.extmin.y + box.extmax.y) / 2
                anchor, landing = points[0], points[-1]
                leader.set_points([anchor, (anchor[0], y), (x, y), (x, y + 8),
                                   (landing[0] - 4, y + 8), (landing[0] - 4, landing[1]), landing])
            else:
                a, b = max(zip(points, points[1:]), key=lambda pair: math.dist(*pair))
                note = paper.add_text("Engineer note", dxfattribs={"height": 3.0, "style": "Standard"})
                note.set_placement(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2),
                                   align=TextEntityAlignment.MIDDLE_CENTER)
        elif mutation == "side":
            for entity in paper:
                if entity.has_xdata("SCAFFOLD") and _xdata(entity).get("device_id") == "top-1":
                    entity.set_xdata("SCAFFOLD", [(tag.code, "callout_side=left" if
                        str(tag.value).startswith("callout_side=") else tag.value)
                        for tag in entity.get_xdata("SCAFFOLD")])
        else:
            delta = (0., 30.) if mutation == "band" else (75., 0.)
            for identity, direction in (("top-1", 1), ("top-2", -1)):
                if mutation == "band" and identity == "top-2":
                    continue
                own = [entity for entity in paper if entity.has_xdata("SCAFFOLD")
                       and _xdata(entity).get("device_id") == identity]
                for entity in own:
                    if entity.dxftype() in {"TEXT", "MTEXT"}:
                        entity.translate(direction * delta[0], direction * delta[1], 0)
                leader = next(entity for entity in own if entity.dxftype() == "LWPOLYLINE")
                anchor, landing = list(leader.get_points("xy"))[0], list(leader.get_points("xy"))[-1]
                landing = (landing[0] + direction * delta[0], landing[1] + direction * delta[1])
                leader.set_points([anchor, (anchor[0], landing[1]),
                                   (landing[0] - 4., landing[1]), landing])
        corrupted = _model_metrics(broken, sheet_data,
            {row["id"]: row["label"] for row in devices}, {row["id"]: row["device_type"] for row in devices})
        assert expected in " ".join(corrupted["power_device_annotation_error_examples"]), (mutation, corrupted)


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("scale", (50, 75))
def test_power_room_readback_accepts_reserved_four_sides_and_rejects_false_bands(twist: int, scale: int) -> None:
    from dataclasses import asdict

    from app.services.generators.cad_package_contract import CadSheetContract, CadViewportPolicy
    from app.services.generators.cad_rendered_drafting_gate import _paper_to_model
    from app.services.generators.discipline_dxf_package import _ArchitecturalRoomPaperCallout

    document = CompositeAssembler().doc
    viewport = _prepare_sanitary_plot(document, "E-201")
    viewport.dxf.view_height = float(viewport.dxf.height) * scale
    viewport.dxf.view_twist_angle = twist
    fixtures = {
        "left": ((53., 100.), ((53., 95.), (60., 95.), (60., 105.), (53., 105.))),
        "right": ((247., 100.), ((240., 95.), (247., 95.), (247., 105.), (240., 105.))),
        "top": ((100., 247.), ((95., 240.), (105., 240.), (105., 247.), (95., 247.))),
        "bottom": ((100., 53.), ((95., 53.), (105., 53.), (105., 60.), (95., 60.))),
    }
    rooms, callouts = [], []
    for side, (anchor, corners) in fixtures.items():
        points = [_paper_to_model(viewport, point) for point in corners]
        room_id, name = f"room-{side}", f"{side.title()} room"
        tags = ((1000, "ROOM"), (1000, f"room_id={room_id}"), (1000, "cad_sheet_id=E-201"))
        boundary = document.modelspace().add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
        boundary.set_xdata("SCAFFOLD", tags)
        area = 70 * scale * scale / 1_000_000
        rooms.append({"id": room_id, "name": name, "boundary_vertices": points, "area_m2": area})
        source_anchor = _paper_to_model(viewport, anchor)
        callouts.append(_ArchitecturalRoomPaperCallout(room_id, name, f"{area:.1f} m2",
                        source_anchor, tags, (source_anchor,)))
    sheet = CadSheetContract("E-201", "E-201", "POWER PLAN", "power_plan", 1, (),
        "derived_preliminary", f"1:{scale}", viewport_policy=CadViewportPolicy(
            annotation_rail_width_mm=45., top_annotation_band_height_mm=20., bottom_annotation_band_height_mm=32.))
    _draw_rcp_room_paper_callouts(document.layout("E-201"), sheet, callouts, viewport)
    stream = io.StringIO()
    document.write(stream)

    def readback(ink: Any, contract_sheet: dict[str, Any]) -> list[dict[str, Any]]:
        checks, errors = [], []
        _verify_rcp_room_annotations(document=ink, file_name="E-ELECTRICAL.dxf",
            composition={"floors": [{"floor_number": 1, "rooms": rooms}]},
            contract={"sheets": [contract_sheet]}, building_rotation_deg=0., tolerance_mm=1.,
            checks=checks, errors=errors, power_plan=True)
        return checks

    checks = readback(ezdxf.read(io.StringIO(stream.getvalue())), asdict(sheet))
    assert len(checks) == 5 and all(row["pass"] for row in checks), checks
    for mutation in ("outside_top", "unreserved_top", "false_side", "architecture_band"):
        broken = ezdxf.read(io.StringIO(stream.getvalue()))
        changed_sheet = asdict(sheet)
        if mutation == "unreserved_top":
            changed_sheet["viewport_policy"]["top_annotation_band_height_mm"] = 0.
        elif mutation == "architecture_band":
            changed_sheet["model_kind"] = "floor_plan"
        else:
            for label in broken.layout("E-201").query("TEXT MTEXT"):
                if _xdata(label).get("room_id") != "room-top":
                    continue
                if mutation == "outside_top":
                    label.translate(0, 25., 0)
                else:
                    label.set_xdata("SCAFFOLD", [(tag.code, "callout_side=left" if
                        str(tag.value).startswith("callout_side=") else tag.value)
                        for tag in label.get_xdata("SCAFFOLD")])
        if mutation == "architecture_band":
            checks, errors = [], []
            _verify_rcp_room_annotations(document=broken, file_name="A-ARCH.dxf",
                composition={"floors": [{"floor_number": 1, "rooms": rooms}]},
                contract={"sheets": [changed_sheet]}, building_rotation_deg=0., tolerance_mm=1.,
                checks=checks, errors=errors, architecture=True)
        else:
            checks = readback(broken, changed_sheet)
        readable = next(row for row in checks if "readable_bounds" in row["check"])
        assert not readable["pass"], (mutation, checks)


@pytest.mark.parametrize("shared_block", [False, True])
def test_room_dimension_moves_out_of_adjacent_room_without_changing_measurement(shared_block: bool) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    for marker, bounds in (
        ("object-5", (0.0, -6100.0, 2800.0, -3700.0)),
        ("object-6", (0.0, -3700.0, 3800.0, 0.0)),
    ):
        left, bottom, right, top = bounds
        room = msp.add_lwpolyline(
            [(left, bottom), (right, bottom), (right, top), (left, top)],
            close=True,
        )
        room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, marker)])
    dimension = msp.add_aligned_dim(
        (0.0, -3700.0), (2800.0, -3700.0), distance=300.0
    )
    dimension.render()
    dimension.dimension.set_xdata(
        "SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-5-length")]
    )
    measured_points = (
        dimension.dimension.dxf.defpoint2,
        dimension.dimension.dxf.defpoint3,
    )
    original_block = dimension.dimension.get_geometry_block()
    assert original_block is not None
    original_ink = tuple(part.dxf.handle for part in original_block)
    existing_blocks = {block.name for block in document.blocks}
    if shared_block:
        msp.add_blockref(original_block.name, (0, 0))

    _move_room_dimensions_outside_adjacent_rooms(list(msp))

    assert dimension.dimension.dxf.defpoint.y == pytest.approx(-6400.0)
    assert (
        dimension.dimension.dxf.defpoint2,
        dimension.dimension.dxf.defpoint3,
    ) == measured_points
    actual_block = dimension.dimension.get_geometry_block()
    assert actual_block is not None
    if shared_block:
        assert actual_block.name != original_block.name
        assert tuple(part.dxf.handle for part in original_block) == original_ink
        assert {block.name for block in document.blocks} == existing_blocks | {actual_block.name}
    else:
        assert actual_block is original_block
        assert {block.name for block in document.blocks} == existing_blocks
        assert tuple(part.dxf.handle for part in actual_block) != original_ink


@pytest.mark.parametrize("vertical", [False, True])
def test_room_dimension_clears_grid_text_when_both_near_bands_are_occupied(vertical: bool) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    room = msp.add_lwpolyline([(0, 0), (2000, 0), (2000, 2500), (0, 2500)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "object-1")])
    dimension = msp.add_linear_dim(
        base=(-300, 0) if vertical else (0, -300),
        p1=(0, 0), p2=(0, 2500) if vertical else (2000, 0),
        angle=90 if vertical else 0,
        override={"dimtxt": 175, "dimgap": 45, "dimtad": 1},
    ).dimension
    dimension.set_xdata("SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-1-width")])
    blockers = []
    for coordinate in ((-300, 2300) if vertical else (-300, 2800)):
        dimension.dxf.defpoint = (coordinate, 0) if vertical else (0, coordinate)
        dimension.render()
        ink = bbox.extents([e for e in dimension.virtual_entities() if e.dxftype() in {"TEXT", "MTEXT"}])
        label = msp.add_text("2", dxfattribs={"height": 175})
        from ezdxf.enums import TextEntityAlignment
        label.set_placement(ink.center, align=TextEntityAlignment.MIDDLE_CENTER)
        label.set_xdata("SCAFFOLD", [(1000, "GRID")])
        blockers.append(label)
    source_points = (dimension.dxf.defpoint2, dimension.dxf.defpoint3)
    source_tags = list(dimension.get_xdata("SCAFFOLD"))
    blocks_before = len(document.blocks)

    _move_room_dimensions_outside_adjacent_rooms(list(msp))

    ink = bbox.extents([e for e in dimension.virtual_entities() if e.dxftype() in {"TEXT", "MTEXT"}])
    assert all(not _boxes_overlap_xy(ink, bbox.extents([label])) for label in blockers), (
        "Room dimension numeric ink still collides with an occupied grid band", vertical,
    )
    assert (dimension.dxf.defpoint2, dimension.dxf.defpoint3) == source_points
    assert list(dimension.get_xdata("SCAFFOLD")) == source_tags
    assert len(document.blocks) <= blocks_before + 1, "Temporary placement trials must not bloat exported CAD"


@pytest.mark.parametrize("scale", (50., 75., 100., 150.))
def test_power_dimension_uses_measured_bands_when_fixed_lanes_leave_a_wall_collision(scale: float) -> None:
    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("A-WALL")
    document.styles.new("MEASURED-GLYPHS", dxfattribs={"font": "Arial.ttf"})
    style = document.dimstyles.new("MEASURED-DIMENSION", dxfattribs={
        "dimtxt": 2.5*scale, "dimgap": .6*scale, "dimtad": 1,
    })
    style.dxf.dimtxsty = "MEASURED-GLYPHS"
    model = document.modelspace()
    room = model.add_lwpolyline([(0., -3000.), (3000., -3000.), (3000., 0.), (0., 0.)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "object-2")])
    dimension = model.add_linear_dim(base=(3300., 0.), p1=(0., 0.), p2=(0., -3000.),
                                     angle=-90., dimstyle=style.dxf.name).dimension
    dimension.set_xdata("SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-2-width")])
    blockers = []
    # Controlled occupied lanes reproduce the retained native room-2-width
    # failure, rather than accepting a best-scoring but still obstructed number.
    for coordinate in (-300., -600., -900., 3600., 3900.):
        dimension.dxf.defpoint = (coordinate, 0., 0.)
        dimension.render()
        bounds = bbox.extents([part for part in dimension.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}])
        label = model.add_text("X", dxfattribs={"height": 2.5*scale, "style": "MEASURED-GLYPHS"})
        from ezdxf.enums import TextEntityAlignment
        label.set_placement(bounds.center, align=TextEntityAlignment.MIDDLE_CENTER)
        blockers.append(label)
    dimension.dxf.defpoint = (3300., 0., 0.)
    dimension.render()
    bounds = bbox.extents([part for part in dimension.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}])
    wall = model.add_line((bounds.extmin.x-300., bounds.extmin.y+5.),
                          (bounds.extmax.x+300., bounds.extmin.y+5.), dxfattribs={"layer": "A-WALL"})
    wall.set_xdata("SCAFFOLD", [(1000, "source_layer=A-WALL")])
    source = (dimension.dxf.defpoint2, dimension.dxf.defpoint3, dimension.get_measurement(),
              tuple(wall.dxf.start), tuple(wall.dxf.end), tuple(dimension.get_xdata("SCAFFOLD")))
    _move_room_dimensions_outside_adjacent_rooms(list(model), device_clearance_mm=scale)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual, = reopened.modelspace().query("DIMENSION")
    text = [part for part in actual.virtual_entities() if part.dxftype() in {"TEXT", "MTEXT"}]
    glyph = bbox.extents(text)
    # Independent serialized glyph-to-wall distance, no placement helper used.
    assert (glyph.extmax.x+scale < min(wall.dxf.start.x, wall.dxf.end.x)
            or glyph.extmin.x-scale > max(wall.dxf.start.x, wall.dxf.end.x)
            or glyph.extmax.y+scale < wall.dxf.start.y or glyph.extmin.y-scale > wall.dxf.start.y)
    assert all(not _boxes_overlap_xy(glyph, bbox.extents([row])) for row in blockers)
    assert [part.plain_text() for part in text] == ["3000"]
    assert (actual.dxf.defpoint2, actual.dxf.defpoint3, actual.get_measurement(),
            tuple(wall.dxf.start), tuple(wall.dxf.end), tuple(actual.get_xdata("SCAFFOLD"))) == source


@pytest.mark.parametrize("vertical", (False, True))
@pytest.mark.parametrize("scale", (50., 150.))
def test_power_room_dimension_keeps_native_device_source_clear(vertical: bool, scale: float) -> None:
    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.styles.new("ACTUAL-INK", dxfattribs={"font": "Arial.ttf"})
    dimstyle = document.dimstyles.new("ACTUAL-MEASURED", dxfattribs={
        "dimtxt": 2.5*scale, "dimgap": .6*scale, "dimtad": 1,
    })
    dimstyle.dxf.dimtxsty = "ACTUAL-INK"
    msp = document.modelspace()
    room = msp.add_lwpolyline([(0, 0), (3400, 0), (3400, 3800), (0, 3800)], close=True)
    room.set_xdata("SCAFFOLD", [(1000, "ROOM"), (1000, "object-1"), (1000, "room_id=room-1")])
    dimension = msp.add_linear_dim(
        base=(-300, 0) if vertical else (0, -300), p1=(0, 0),
        p2=(0, 3800) if vertical else (3400, 0), angle=90 if vertical else 0,
        dimstyle="ACTUAL-MEASURED",
    ).dimension
    dimension.set_xdata("SCAFFOLD", [(1000, "DIM"), (1000, "dim_id=room-1-width")])
    symbols = []
    for index, coordinate in enumerate((-300, 3700) if vertical else (-300, 4100)):
        dimension.dxf.defpoint = (coordinate, 0) if vertical else (0, coordinate)
        dimension.render()
        ink = bbox.extents([p for p in dimension.virtual_entities() if p.dxftype() in {"TEXT", "MTEXT"}])
        center = ((ink.extmax.x + .8*scale, ink.center.y) if vertical else
                  (ink.center.x, ink.extmax.y + .8*scale))
        symbol = msp.add_circle(center, .2*scale)
        symbol.set_xdata("SCAFFOLD", [(1000, "DEVICE"), (1000, f"device_id=actual-{index}")])
        symbols.append(symbol)
    dimension.dxf.defpoint = (-300, 0) if vertical else (0, -300)
    dimension.render()
    source_points = (dimension.dxf.defpoint2, dimension.dxf.defpoint3)
    source_tags = list(dimension.get_xdata("SCAFFOLD"))
    symbol_state = [(symbol.dxf.center, symbol.dxf.radius) for symbol in symbols]

    _reflow_sheet_annotations(list(msp), "power_plan", clearance_mm=scale)

    ink = bbox.extents([p for p in dimension.virtual_entities() if p.dxftype() in {"TEXT", "MTEXT"}])
    for symbol in symbols:
        x, y = symbol.dxf.center.x, symbol.dxf.center.y
        assert not (ink.extmin.x-scale <= x <= ink.extmax.x+scale and
                    ink.extmin.y-scale <= y <= ink.extmax.y+scale), (
            "Native dimension glyph blocks an unchanged power source within1mm paper clearance",
            vertical, scale, symbol.dxf.center, ink.extmin, ink.extmax,
        )
    assert (dimension.dxf.defpoint2, dimension.dxf.defpoint3) == source_points
    assert list(dimension.get_xdata("SCAFFOLD")) == source_tags
    assert [(symbol.dxf.center, symbol.dxf.radius) for symbol in symbols] == symbol_state
    assert dimension.get_measurement() == pytest.approx(3800 if vertical else 3400)
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    reread_dimension = next(iter(reopened.modelspace().query("DIMENSION")))
    reread_texts = [p for p in reread_dimension.virtual_entities() if p.dxftype() in {"TEXT", "MTEXT"}]
    assert all(float(p.dxf.char_height if p.dxftype() == "MTEXT" else p.dxf.height)/scale
               >= 2.5 for p in reread_texts)
    assert [p.plain_text() for p in reread_texts] == [str(3800 if vertical else 3400)]
    assert (reread_dimension.dxf.defpoint2, reread_dimension.dxf.defpoint3) == source_points
    reread_ink = bbox.extents(reread_texts)
    assert all(not (reread_ink.extmin.x-scale <= p.x <= reread_ink.extmax.x+scale and
                    reread_ink.extmin.y-scale <= p.y <= reread_ink.extmax.y+scale)
               for p, _ in symbol_state)
    # Independent readback must reject restoring the demonstrated blocked band.
    reread_dimension.dxf.defpoint = (-300, 0) if vertical else (0, -300)
    reread_dimension.render()
    corrupt_ink = bbox.extents([p for p in reread_dimension.virtual_entities()
                               if p.dxftype() in {"TEXT", "MTEXT"}])
    assert any(corrupt_ink.extmin.x-scale <= p.x <= corrupt_ink.extmax.x+scale and
               corrupt_ink.extmin.y-scale <= p.y <= corrupt_ink.extmax.y+scale
               for p, _ in symbol_state), "Blocked-band mutation escaped the independent glyph oracle"


@pytest.mark.asyncio
@pytest.mark.parametrize("orientation", ("north", "east", "south", "west"))
async def test_room_program_architectural_labels_and_dimensions_have_no_text_overlap(orientation: str) -> None:
    # This is the actual local audit program, not a live Chat/Brief acceptance.
    import runpy
    root = Path(__file__).resolve().parents[4]
    probe = runpy.run_path(str(root / "scratch/cad_quality_current_state_audit.py"))
    source = probe["build_probe_input"]()
    source.spec_json["orientation"] = orientation
    before = deepcopy(source)
    result = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
        bundle = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(archive.read("manifest.json"))
        document = ezdxf.read(io.StringIO(archive.read("A-ARCH.dxf").decode("utf-8")))
    sheets = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                  if row["file_name"] == "A-ARCH.dxf")["sheets"]
    checked = []
    for sheet in sheets:
        if sheet["model_kind"] != "floor_plan":
            continue
        checked.append(sheet["sheet_id"])
        metrics = _model_metrics(document, sheet)
        assert metrics["collision_pair_count"] == 0, (sheet["sheet_id"], metrics["collision_examples"])
        assert metrics["room_label_wall_clearance_violation_count"] == 0, (
            sheet["sheet_id"], metrics["room_label_wall_clearance_examples"],
        )
        for metric in ("paper_callout_text_collision", "paper_annotation_viewport_overlap",
                       "room_label_callout_clearance_violation", "leader_intersection", "leader_overlap",
                       "room_label_opening_overlap"):
            assert metrics[f"{metric}_count"] == 0, (sheet["sheet_id"], metric, metrics)
        assert metrics["room_leader_obstacle_overlap_count"] == 0, metrics["room_leader_obstacle_overlap_examples"]
    assert checked == ["A-201", "A-202"]
    baseline = verify_cad_package_truth(result.content)
    arch_checks = [row for row in baseline["checks"] if ":arch_room_" in row["check"]]
    assert len(arch_checks) == 10 and all(row["pass"] for row in arch_checks), arch_checks
    external = [entity for sheet_id in checked for entity in document.layout(sheet_id).query("TEXT")
                if _has_xdata_marker(entity, "ARCH_ROOM_CALLOUT")
                and _xdata(entity).get("room_label_field") == "name"]
    assert external, "The full room program must exercise external full-name labels"
    identity = _xdata(external[0])
    sheet_id, room_id = identity["cad_sheet_id"], identity["room_id"]
    for mutation, rule in (
        ("name", "source_names"), ("area", "source_names"), ("missing", "source_names"),
        ("duplicate", "source_names"), ("anchor", "leader_targets"), ("dot", "leader_targets"),
        ("landing", "leader_targets"), ("hidden_leader", "leader_targets"),
        ("fixture_crossing", "leader_targets"),
        ("small", "readable_bounds"), ("rotated", "readable_bounds"),
        ("hidden", "readable_bounds"), ("nonplot", "readable_bounds"),
        ("white", "readable_bounds"), ("transparent", "readable_bounds"),
        ("overlap", "label_clearance"),
        ("opening_overlap", "label_clearance"),
    ):
        broken = ezdxf.read(io.StringIO(bundle["A-ARCH.dxf"].decode("utf-8")))
        layout = broken.layout(sheet_id)
        parts = [entity for entity in layout if entity.has_xdata("SCAFFOLD")
                 and _has_xdata_marker(entity, "ARCH_ROOM_CALLOUT")
                 and _xdata(entity).get("room_id") == room_id]
        name = next(entity for entity in parts if _xdata(entity).get("room_label_field") == "name")
        area = next(entity for entity in parts if _xdata(entity).get("room_label_field") == "area")
        leader = next(entity for entity in parts if entity.dxftype() == "LWPOLYLINE")
        dot = next(entity for entity in parts if entity.dxftype() == "CIRCLE")
        if mutation == "name":
            name.dxf.text = "Wrong room"
        elif mutation == "area":
            area.dxf.text = "999.9 m2"
        elif mutation == "missing":
            layout.delete_entity(name)
        elif mutation == "duplicate":
            layout.add_entity(name.copy())
        elif mutation in {"anchor", "landing"}:
            vertices = list(leader.get_points("xy"))
            index = 0 if mutation == "anchor" else -1
            vertices[index] = (vertices[index][0] + 30, vertices[index][1] + 30)
            leader.set_points(vertices, format="xy")
        elif mutation == "dot":
            dot.dxf.center = (dot.dxf.center.x + 30, dot.dxf.center.y + 30)
        elif mutation == "hidden_leader":
            leader.dxf.invisible = 1
        elif mutation == "fixture_crossing":
            fixture = next(entity for entity in broken.modelspace()
                           if _xdata(entity).get("cad_sheet_id") == sheet_id
                           and entity.dxf.layer.startswith("A-FIXT")
                           and entity.dxftype() not in {"TEXT", "MTEXT"})
            bounds = bbox.extents((fixture,))
            viewport = next(entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1)
            point = viewport.get_transformation_matrix().transform(
                ((bounds.extmin.x + bounds.extmax.x) / 2, (bounds.extmin.y + bounds.extmax.y) / 2, 0))
            vertices = list(leader.get_points("xy"))
            leader.set_points([vertices[0], (point.x, point.y), vertices[-1]], format="xy")
        elif mutation == "small":
            name.dxf.height = 2.
        elif mutation == "rotated":
            name.dxf.rotation = 90.
        elif mutation == "hidden":
            name.dxf.invisible = 1
        elif mutation == "nonplot":
            broken.layers.get(name.dxf.layer).dxf.plot = 0
        elif mutation == "white":
            name.dxf.true_color = 0xFFFFFF
        elif mutation == "transparent":
            name.transparency = 1.
        elif mutation == "opening_overlap":
            internal = next(entity for entity in broken.modelspace().query("MTEXT")
                            if _xdata(entity).get("cad_sheet_id") == sheet_id
                            and _xdata(entity).get("room_label_field") == "name")
            door = next(entity for entity in broken.modelspace().query("ARC")
                        if _xdata(entity).get("cad_sheet_id") == sheet_id
                        and entity.dxf.layer.startswith("A-DOOR"))
            bounds = bbox.extents((door,))
            internal.dxf.insert = ((bounds.extmin.x + bounds.extmax.x) / 2,
                                   (bounds.extmin.y + bounds.extmax.y) / 2, 0)
        else:
            area.dxf.insert = name.dxf.insert
            area.dxf.align_point = name.dxf.align_point
        stream = io.StringIO()
        broken.write(stream)
        changed_bundle = {**bundle, "A-ARCH.dxf": stream.getvalue().encode("utf-8")}
        changed_manifest = deepcopy(manifest)
        next(row for row in changed_manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "A-ARCH.dxf")["sha256"] = hashlib.sha256(changed_bundle["A-ARCH.dxf"]).hexdigest()
        changed_bundle["manifest.json"] = json.dumps(changed_manifest).encode("utf-8")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for member, content in changed_bundle.items():
                archive.writestr(member, content)
        report = verify_cad_package_truth(output.getvalue())
        failed = next(row for row in report["checks"] if row["check"] == f"A-ARCH.dxf:arch_room_{rule}:{sheet_id}")
        assert report["verdict"] == "FAIL" and not failed["pass"], (mutation, failed)
    assert source == before, "Annotation placement must not rewrite the source"


def test_sanitary_projection_preserves_unrelated_architectural_furniture() -> None:
    from ezdxf.lldxf.tagwriter import TagCollector

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    msp = document.modelspace()
    contributor = ArchitecturalDetailContributor()
    for room_id, room_type in (("kitchen-1", "kitchen"), ("bath-1", "bathroom")):
        contributor.contribute(
            msp, room_type=room_type, room_id=room_id,
            rx=0.0, ry=0.0, rw=4000.0, rh=3000.0, audit_tag="TEST",
        )
        boundary = msp.add_lwpolyline(
            [(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
            close=True, dxfattribs={"layer": "A-ROOM"},
        )
        boundary.set_xdata("SCAFFOLD", [(1000, f"room_id={room_id}")])
    for room_id, fixture_type in (("kitchen-1", "kitchen_sink"), ("bath-1", "water_closet")):
        fixture = msp.add_circle((0, 0), 100, dxfattribs={"layer": "S-FIXT"})
        fixture.set_xdata("SCAFFOLD", [
            (1000, f"fixture_id={room_id}-{fixture_type}"),
            (1000, f"room_id={room_id}"), (1000, f"fixture_type={fixture_type}"),
        ])
    selected = _select_sanitary_entities(document, {"A-FIXT", "S-FIXT"})
    kitchen = [e for e in selected if _xdata(e).get("room_id") == "kitchen-1" and e.dxf.layer == "A-FIXT"]
    bathroom = [e for e in selected if _xdata(e).get("room_id") == "bath-1" and e.dxf.layer == "A-FIXT"]
    assert len(kitchen) == 6, "Keep both counters and four stove rings; replace only the sink"
    assert len(bathroom) == 5, "A WC source must not suppress the shower or lavatory"
    assert sum(e.dxftype() == "CIRCLE" for e in kitchen) == 4
    assert sum(e.dxftype() == "LWPOLYLINE" for e in kitchen) == 2
    assert len([e for e in selected if e.dxf.layer == "S-FIXT"]) == 2
    # Wall ownership can span an entire facade. A room ID alone does not make
    # every facade segment relevant to its enlarged detail.
    outside_wall = msp.add_line((8000, 8000), (9000, 8000), dxfattribs={"layer": "A-WALL"})
    crossing_wall = msp.add_line((0, -4000), (0, 8000), dxfattribs={"layer": "A-WALL"})
    for wall in (outside_wall, crossing_wall):
        wall.set_xdata("SCAFFOLD", [(1000, "room_id=kitchen-1")])
    outside_window = msp.add_line((8000, 8100), (9000, 8100), dxfattribs={"layer": "A-WIND"})
    outside_window.set_xdata("SCAFFOLD", [(1000, "room_id=kitchen-1")])
    other_room_wall = msp.add_line((-2000, 0), (9000, 0), dxfattribs={"layer": "A-WALL"})
    other_room_wall.set_xdata("SCAFFOLD", [(1000, "room_id=living-1"), (1000, "wall_id=facade-1")])
    unowned_wall = msp.add_line((-150, -4000), (-150, 8000), dxfattribs={"layer": "A-WALL"})
    crossing_poche = msp.add_lwpolyline(
        [(-150, -4000), (0, -4000), (0, 8000), (-150, 8000)],
        close=True, dxfattribs={"layer": "A-WALL-HATCH"},
    )
    crossing_poche.set_xdata("SCAFFOLD", [(1000, "room_id=living-1"), (1000, "wall_id=facade-2")])
    partial_counter = msp.add_lwpolyline(
        [(4500, 1500), (6000, 1500), (6000, 2000), (4500, 2000)],
        close=True, dxfattribs={"layer": "A-FIXT"},
    )
    partial_counter.set_xdata("SCAFFOLD", [(1000, "room_id=living-1")])
    before = [list(TagCollector.dxftags(entity)) for entity in msp]
    for room_id in ("kitchen-1", "bath-1"):
        detail = _wet_room_detail_source(document, room_id)
        assert detail is not None and detail[2] == room_id
        assert {_xdata(entity).get("room_id") for entity in detail[0]
                if entity.dxf.layer == "S-FIXT"} == {room_id}
        assert outside_wall not in detail[0]
        assert outside_window not in detail[0]
        for wall in (crossing_wall, other_room_wall, unowned_wall, crossing_poche):
            assert wall in detail[0], (
                "Source physical walls crossing the crop must not depend on room ownership", room_id,
            )
        assert partial_counter not in detail[0], "Do not import cropped furniture from another room"
    assert [list(TagCollector.dxftags(entity)) for entity in msp] == before, (
        "Selection must preserve exact editable source geometry and attributes"
    )


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure calculator/model tests independent from DB role seeding."""


def _one_phase_spec() -> dict[str, Any]:
    return {
        "floors": 1,
        "occupants": 2,
        "rooms": [
            {
                "id": "50000000-0000-0000-0000-000000000001",
                "name": "Living",
                "type": "living_room",
                "floor_number": 1,
                "width": 4.0,
                "length": 5.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000002",
                "name": "Bathroom",
                "type": "bathroom",
                "floor_number": 1,
                "width": 2.2,
                "length": 2.8,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "phases": 1}},
    }


def _three_phase_spec() -> dict[str, Any]:
    return {
        "floors": 2,
        "occupants": 5,
        "solar_intent": "installed",
        "solar_system_type": "on_grid",
        "has_solar": True,
        "solar": {
            "intent": "installed",
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "panel_watt": 550.0,
            "roof_area_m2": 60.0,
        },
        "rooms": [
            *_one_phase_spec()["rooms"],
            {
                "id": "50000000-0000-0000-0000-000000000003",
                "name": "Bedroom 2",
                "type": "bedroom",
                "floor_number": 2,
                "width": 3.8,
                "length": 4.0,
            },
            {
                "id": "50000000-0000-0000-0000-000000000004",
                "name": "Bathroom 2",
                "type": "bathroom",
                "floor_number": 2,
                "width": 2.4,
                "length": 3.0,
            },
        ],
        "electrical": {"supply": {"voltage": 230, "line_voltage": 400, "phases": 3}},
    }


def _scenario_spec(
    *,
    floors: int,
    bedrooms: int,
    bathrooms: int,
    phases: int,
    solar_intent: str,
    layout_variant: str,
) -> dict[str, Any]:
    rooms: list[dict[str, Any]] = []

    def add_room(
        name: str,
        room_type: str,
        floor_number: int,
        width: float,
        length: float,
    ) -> None:
        index = len(rooms) + 1
        rooms.append(
            {
                "id": f"51000000-0000-0000-0000-{index:012d}",
                "name": name,
                "type": room_type,
                "floor_number": floor_number,
                "width": width,
                "length": length,
            }
        )

    add_room("Living", "living_room", 1, 4.6, 5.0)
    add_room("Kitchen", "kitchen", 1, 3.4, 3.6)
    for index in range(bedrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bedroom {index + 1}",
            "bedroom",
            floor_number,
            3.4 + (index % 2) * 0.3,
            3.8,
        )
    for index in range(bathrooms):
        floor_number = 1 if floors == 1 or index == 0 else 2
        add_room(
            f"Bathroom {index + 1}",
            "bathroom",
            floor_number,
            2.2 + (index % 2) * 0.2,
            2.8,
        )

    spec: dict[str, Any] = {
        "floors": floors,
        "occupants": max(2, bedrooms * 2),
        "rooms": rooms,
        "program": {"layout_variant": {"value": layout_variant}},
        "electrical": {
            "supply": {
                "voltage": 230,
                "line_voltage": 400 if phases == 3 else 230,
                "phases": phases,
            }
        },
        "solar_intent": solar_intent,
        "solar_system_type": "on_grid",
        "has_solar": solar_intent == "installed",
    }
    if solar_intent != "none":
        spec["solar"] = {
            "intent": solar_intent,
            "system_type": "on_grid",
            "ac_hours_per_day": 8.0,
            "ev_kwh_per_day": 0.0,
            "peak_sun_hours": 5.0,
            "derate": 0.8,
            "roof_area_m2": 48.0 + floors * 12.0,
            "panel_watt": 550.0,
        }
    return spec


async def _input_from_spec(spec: dict[str, Any]) -> GeneratorInput:
    snapshot = deepcopy(spec)
    snapshot["standard_profile"] = {
        "id": "phase28-mep-dxf-test",
        "version": "1",
        "rules": {},
    }
    snapshot["mep_design_basis"] = build_mep_design_basis(snapshot)
    calculated = await calculate_house(spec)
    calc_results = calculated.to_dict()

    project_id = uuid.UUID("10000000-0000-0000-0000-000000000028")
    run_id = uuid.UUID("30000000-0000-0000-0000-000000000028")
    layout_variant = select_layout_variant(snapshot, project_id)
    floors: list[DXFFloorInput] = []
    rooms: list[dict[str, Any]] = []
    room_boundary_vertices: list[dict[str, Any]] = []
    building_width_mm = 0.0
    building_length_mm = 0.0
    for floor_number in range(1, int(spec["floors"]) + 1):
        floor_rooms: list[dict[str, Any]] = []
        floor_id = uuid.uuid5(project_id, f"floor-{floor_number}")
        source_floor_rooms = [
            room
            for room in spec["rooms"]
            if int(room["floor_number"]) == floor_number
        ]
        layout = generate_layout(
            [
                {
                    **source_room,
                    "width_m": float(source_room["width"]),
                    "length_m": float(source_room["length"]),
                    "area_m2": (
                        float(source_room["width"])
                        * float(source_room["length"])
                    ),
                }
                for source_room in source_floor_rooms
            ],
            floor_id,
            f"Floor {floor_number}",
            floor_number,
            variant=layout_variant,
        )
        source_by_id = {
            str(source_room["id"]): source_room
            for source_room in source_floor_rooms
        }
        for positioned in layout.rooms:
            source_room = source_by_id[str(positioned.room_id)]
            width_m = positioned.width
            length_m = positioned.length
            x_m = positioned.x
            y_m = positioned.y
            room = {
                **source_room,
                "room_type": source_room["type"],
                "width_m": width_m,
                "length_m": length_m,
                "x": x_m,
                "y": y_m,
                "boundary_vertices": [
                    (x_m * 1000.0, y_m * 1000.0),
                    ((x_m + width_m) * 1000.0, y_m * 1000.0),
                    (
                        (x_m + width_m) * 1000.0,
                        (y_m + length_m) * 1000.0,
                    ),
                    (x_m * 1000.0, (y_m + length_m) * 1000.0),
                ],
                "source_status": "derived_preliminary",
                "source_ref": {
                    "source_path": "spec_json.rooms",
                    "source_id": str(source_room["id"]),
                },
            }
            floor_rooms.append(room)
            rooms.append(room)
            room_boundary_vertices.extend(
                {
                    "room_id": str(source_room["id"]),
                    "x_m": x,
                    "y_m": y,
                }
                for x, y in (
                    (x_m, y_m),
                    (x_m + width_m, y_m),
                    (x_m + width_m, y_m + length_m),
                    (x_m, y_m + length_m),
                )
            )
        floor_width_mm = layout.total_width * 1000.0
        floor_length_mm = layout.total_length * 1000.0
        building_width_mm = max(building_width_mm, floor_width_mm)
        building_length_mm = max(building_length_mm, floor_length_mm)
        host_room_id = str(floor_rooms[0]["id"])
        wall_specs = (
            ("south", 0.0, 0.0, floor_width_mm, 0.0),
            ("east", floor_width_mm, 0.0, floor_width_mm, floor_length_mm),
            (
                "north",
                floor_width_mm,
                floor_length_mm,
                0.0,
                floor_length_mm,
            ),
            ("west", 0.0, floor_length_mm, 0.0, 0.0),
        )
        wall_segments: list[dict[str, Any]] = []
        wall_ids: dict[str, uuid.UUID] = {}
        for wall_name, start_x, start_y, end_x, end_y in wall_specs:
            wall_id = uuid.uuid5(floor_id, f"exterior-wall-{wall_name}")
            wall_ids[wall_name] = wall_id
            wall_segments.append(
                {
                    "id": wall_id,
                    "room_id": host_room_id,
                    "start_x_mm": start_x,
                    "start_y_mm": start_y,
                    "end_x_mm": end_x,
                    "end_y_mm": end_y,
                    "thickness_mm": 150.0,
                    "height_mm": 2_800.0,
                    "is_exterior": True,
                    "source_status": "derived_preliminary",
                    "source_ref": {
                        "source_path": (
                            f"layout.floor[{floor_number}].footprint"
                        ),
                        "source_id": str(wall_id),
                    },
                }
            )
        opening_width_mm = min(1_200.0, floor_width_mm / 4.0)
        opening_id = uuid.uuid5(floor_id, "south-window")
        floors.append(
            DXFFloorInput(
                floor_id=floor_id,
                floor_number=floor_number,
                level_z_mm=float((floor_number - 1) * 3_000),
                footprint=[
                    (0.0, 0.0),
                    (floor_width_mm, 0.0),
                    (floor_width_mm, floor_length_mm),
                    (0.0, floor_length_mm),
                ],
                rooms=floor_rooms,
                wall_segments=wall_segments,
                openings=[
                    {
                        "id": opening_id,
                        "room_id": host_room_id,
                        "host_wall_segment_id": wall_ids["south"],
                        "opening_type": "window",
                        "width_mm": opening_width_mm,
                        "height_mm": 1_200.0,
                        "sill_height_mm": 900.0,
                        "position_along_wall_mm": (
                            floor_width_mm - opening_width_mm
                        )
                        / 2.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": (
                                f"layout.floor[{floor_number}].openings"
                            ),
                            "source_id": str(opening_id),
                        },
                    }
                ],
                slab_thickness_mm=150.0,
            )
        )

    # Mirror the production Design Run boundary: route length, conductor sizing,
    # and voltage drop are derived from the persisted room geometry before any
    # PDF, XLSX, or DXF model is built.
    calc_results = enrich_mep_calculations_with_geometry(
        calc_results,
        rooms=rooms,
        geom_data={"room_boundary_vertices": room_boundary_vertices},
    )
    calc_results = _attach_calculation_evidence(calc_results, snapshot)

    input_data = GeneratorInput(
        project_id=project_id,
        project_name="Phase 28 MEP House",
        project_code="P28-MEP",
        design_run_id=run_id,
        export_id=uuid.UUID("40000000-0000-0000-0000-000000000028"),
        spec_id=uuid.UUID("20000000-0000-0000-0000-000000000028"),
        spec_version=1,
        rooms=rooms,
        calc_results=calc_results,
        has_solar=bool(spec.get("has_solar")),
        spec_json=snapshot,
        mep_design_basis=snapshot["mep_design_basis"],
        dxf_composition=DXFCompositionInput(
            building_id=project_id,
            profile=f"phase28-mep-dxf-test:{layout_variant}",
            floor_count=len(floors),
            stair_shaft=None,
            riser_zones=[],
            source_status="preliminary",
            floors=floors,
            site_boundary=DXFSiteBoundaryInput(
                vertices=[
                    (-2_000.0, -3_000.0),
                    (building_width_mm + 2_000.0, -3_000.0),
                    (
                        building_width_mm + 2_000.0,
                        building_length_mm + 2_000.0,
                    ),
                    (-2_000.0, building_length_mm + 2_000.0),
                ],
                road_frontage_edges=[(0, 1)],
                road_frontages=[
                    {
                        "road_id": "road-south",
                        "start_vertex_index": 0,
                        "end_vertex_index": 1,
                        "road_name": "PUBLIC ROAD",
                        "road_width_m": 6.0,
                        "source_status": "profile_default",
                        "source_ref": {
                            "source_path": "test_profile.site.road_frontage",
                            "source_id": "road-south",
                        },
                    }
                ],
                utility_connections=[
                    {
                        "feature_id": "water-meter-1",
                        "feature_type": "water_meter",
                        "label": "WATER METER",
                        "x_mm": -1_500.0,
                        "y_mm": -2_500.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_utilities",
                            "source_id": "water-meter-1",
                        },
                    }
                ],
                access_points=[
                    {
                        "feature_id": "vehicle-gate-1",
                        "feature_type": "vehicle_gate",
                        "label": "VEHICLE ACCESS",
                        "x_mm": building_width_mm / 2.0,
                        "y_mm": -3_000.0,
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_access",
                            "source_id": "vehicle-gate-1",
                        },
                    }
                ],
                drainage_routes=[
                    {
                        "feature_id": "site-drain-1",
                        "feature_type": "storm_drain",
                        "label": "SITE DRAIN TO PUBLIC DRAIN",
                        "points": [
                            (building_width_mm + 1_000.0, building_length_mm),
                            (building_width_mm + 1_000.0, -2_000.0),
                            (building_width_mm + 1_500.0, -3_000.0),
                        ],
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.site_drainage",
                            "source_id": "site-drain-1",
                        },
                    }
                ],
                setback_rules={
                    "front_m": 3.0,
                    "rear_m": 2.0,
                    "left_m": 2.0,
                    "right_m": 2.0,
                },
                source_status="derived_preliminary",
                source_ref={
                    "source_path": "layout.site_envelope",
                    "source_id": "site-envelope-1",
                },
            ),
            roof=DXFRoofInput(
                planes=[
                    {
                        "id": str(uuid.uuid5(project_id, "roof-plane-1")),
                        "label": "R1",
                        "roof_type_code": "hip_roof",
                        "slope_deg": 30.0,
                        "slope_direction_deg": 90.0,
                        "overhang_mm": 600.0,
                        "material": "concrete_tile",
                        "eave_elevation_mm": (
                            (len(floors) - 1) * 3_000.0 + 2_700.0
                        ),
                        "ridge_elevation_mm": (
                            (len(floors) - 1) * 3_000.0 + 4_500.0
                        ),
                        "vertices": [
                            (-600.0, -600.0),
                            (building_width_mm + 600.0, -600.0),
                            (
                                building_width_mm + 600.0,
                                building_length_mm + 600.0,
                            ),
                            (-600.0, building_length_mm + 600.0),
                        ],
                        "properties": {
                            "drainage_type": "gutter_downspout"
                        },
                        "downspout_positions": [
                            (-450.0, -450.0),
                            (building_width_mm + 450.0, -450.0),
                            (
                                building_width_mm + 450.0,
                                building_length_mm + 450.0,
                            ),
                            (-450.0, building_length_mm + 450.0),
                        ],
                        "source_status": "derived_preliminary",
                        "source_ref": {
                            "source_path": "layout.roof_envelope",
                            "source_id": "roof-plane-1",
                        },
                    }
                ]
            ),
            section_lines=[
                DXFSectionLineInput(
                    section_id="A-A",
                    start_x_mm=building_width_mm / 2.0,
                    start_y_mm=-500.0,
                    end_x_mm=building_width_mm / 2.0,
                    end_y_mm=building_length_mm + 500.0,
                    view_direction="NORTH",
                    source_status="derived_preliminary",
                    source_ref={
                        "source_path": "layout.section_lines",
                        "source_id": "A-A",
                    },
                ),
                DXFSectionLineInput(
                    section_id="B-B",
                    start_x_mm=-500.0,
                    start_y_mm=building_length_mm / 2.0,
                    end_x_mm=building_width_mm + 500.0,
                    end_y_mm=building_length_mm / 2.0,
                    view_direction="EAST",
                    source_status="derived_preliminary",
                    source_ref={
                        "source_path": "layout.section_lines",
                        "source_id": "B-B",
                    },
                ),
            ],
        ),
    )
    return replace(
        input_data,
        dxf_composition=synchronize_dxf_composition_with_mep(input_data),
    )


@pytest.mark.asyncio
async def test_dedicated_pump_projection_consumes_calculated_quantity_once() -> None:
    source = await _input_from_spec(_one_phase_spec())
    circuit = next(row for row in source.calc_results["electrical"]["circuits"] if row["load_type"] == "pump")
    assert circuit["quantity"] == circuit["source_ref"]["quantity"] == 1
    assert circuit["room_ids"] == circuit["source_room_ids"] == [], "An unowned pump must not borrow room membership"
    before = asdict(source)
    composition = synchronize_dxf_composition_with_mep(source)
    pumps = [row for row in composition.devices if row.circuit_id == circuit["circuit_id"] and row.device_type == "pump"]
    assert len(pumps) == 1 and pumps[0].room_id is None
    assert asdict(source) == before, "Projection mutated the source input"
    repeated = synchronize_dxf_composition_with_mep(replace(source, dxf_composition=composition))
    assert composition == repeated, "Projection must remain idempotent"


async def test_dedicated_pump_projection_rejects_snapshot_quantity_mismatch() -> None:
    source = await _input_from_spec(_one_phase_spec())
    pump = next(row for row in source.dxf_composition.devices if row.device_type == "pump")
    other_devices = [row for row in source.dxf_composition.devices if row.device_type != "pump"]
    bad = replace(source, dxf_composition=replace(source.dxf_composition, devices=[
        *other_devices, pump, replace(pump, id=uuid.uuid5(pump.id, "extra-physical-pump")),
    ]))
    before = asdict(bad)
    with pytest.raises(ValueError, match=rf"CAD_SOURCE_QUANTITY_MISMATCH.*{pump.circuit_id}.*expected=1.*actual=2"):
        synchronize_dxf_composition_with_mep(bad)
    assert asdict(bad) == before, "Mismatch handling must not silently repair the snapshot"
    with pytest.raises(DrawingSetModelError, match=r"electrical_dedicated_quantity_mismatch.*expected=1.*actual=2"):
        build_drawing_set_model(bad)
    assert asdict(bad) == before, "Direct generation must reject the bad inventory without source repair"


@pytest.mark.parametrize("quantity", (1, 3))
@pytest.mark.parametrize("room_owned", (False, True))
async def test_dedicated_pump_fallback_has_unique_ids_for_every_counted_instance(quantity: int, room_owned: bool) -> None:
    from app.services.generators.mep_dxf_mapper import _map_electrical_devices

    spec = _one_phase_spec()
    room_id = spec["rooms"][0]["id"]
    spec["electrical"]["loads"] = [{"name": "Quantity controlled pump", "type": "pump",
        "quantity": quantity, "power_w": 750., **({"room_id": room_id} if room_owned else {})}]
    source = await _input_from_spec(spec)
    topology, _ = build_electrical_models(source)
    pump = next(row for row in topology.circuits if row.load_type == "pump")
    assert pump.source_ref["quantity"] == quantity
    assert pump.room_ids == ([room_id] if room_owned else [])
    topology = replace(topology, circuits=[pump], devices=[])
    composition = replace(source.dxf_composition, devices=[])
    devices = _map_electrical_devices(source, composition, topology, "unit-count-control")
    assert len(devices) == len({row.id for row in devices}) == quantity
    assert all(row.room_id == (room_id if room_owned else None) for row in devices)
    assert all(row.source_status == row.source_ref["source_status"] == "derived_preliminary" for row in devices)
    assert all(row.source_ref["calculation_source_ref"] == pump.source_ref for row in devices)
    assert devices == _map_electrical_devices(source, composition, topology, "unit-count-control")
    assert devices == _map_electrical_devices(source, replace(composition, devices=devices), topology, "unit-count-control")


@pytest.mark.parametrize("quantity", (0, -1, 1.5, True, float("nan"), float("inf"), "not-a-count"))
async def test_dedicated_pump_quantity_rejects_invalid_calculation_count(quantity: object) -> None:
    from app.services.generators.mep_dxf_mapper import _calculated_dedicated_quantity

    source = await _input_from_spec(_one_phase_spec())
    topology, _ = build_electrical_models(source)
    circuit = next(row for row in topology.circuits if row.load_type == "pump")
    with pytest.raises(ValueError, match=f"CAD_SOURCE_QUANTITY_INVALID.*{circuit.circuit_id}"):
        _calculated_dedicated_quantity(replace(circuit, source_ref={**circuit.source_ref, "quantity": quantity}))
    corrupted = deepcopy(source)
    raw = next(row for row in corrupted.calc_results["electrical"]["circuits"] if row["circuit_id"] == circuit.circuit_id)
    raw["source_ref"]["quantity"] = quantity
    with pytest.raises(DrawingSetModelError, match="electrical_quantity_source_conflict"):
        build_drawing_set_model(corrupted)


async def test_repeated_projection_reference_preserves_external_source_without_nesting() -> None:
    from app.services.generators.mep_dxf_mapper import _original_persisted_source_ref

    current = {"source_table": "scaffold.sanitary_route_model", "source_id": "fixture-1", "source_model_hash": "unchanged"}
    external = {"source_table": "bim.plumbing_fixture", "source_id": "source-1", "engineer_note": "Keep actual dimensions"}
    assert _original_persisted_source_ref(current, current) is None
    wrapped = {**current, "persisted_source_ref": {**current, "persisted_source_ref": external}}
    before = deepcopy(wrapped)
    assert _original_persisted_source_ref(wrapped, current) == external
    assert wrapped == before
    revised = {**current, "source_model_hash": "older-revision"}
    assert _original_persisted_source_ref({**current, "persisted_source_ref": revised}, current) == revised
    input_data = await _input_from_spec(_one_phase_spec())
    composition = input_data.dxf_composition
    original = next(row for row in composition.devices if row.circuit_id)
    persisted = {"source_table": "bim.electrical_device_placements", "source_id": str(original.id),
                 "source_field": "x_m/y_m/room_id", "source_model_hash": "persisted-position-model"}
    source = replace(input_data, dxf_composition=replace(composition, devices=[
        replace(row, source_ref=persisted) if row.id == original.id else row
        for row in composition.devices]))
    before = deepcopy(source)
    projected = synchronize_dxf_composition_with_mep(source)
    device = next(row for row in projected.devices if row.id == original.id)
    assert device.source_ref["persisted_source_ref"] == persisted
    assert (device.x_mm, device.y_mm, device.room_id) == (original.x_mm, original.y_mm, original.room_id)
    repeated = synchronize_dxf_composition_with_mep(replace(source, dxf_composition=projected))
    assert repeated == projected and source == before


async def test_brief_variation_changes_mep_entities_and_model_hashes() -> None:
    one_phase = await _input_from_spec(_one_phase_spec())
    three_phase = await _input_from_spec(_three_phase_spec())
    assert one_phase.dxf_composition is not None
    assert three_phase.dxf_composition is not None

    one_topology, _ = build_electrical_models(one_phase)
    three_topology, _ = build_electrical_models(three_phase)
    one_route = build_sanitary_route_model(one_phase)
    three_route = build_sanitary_route_model(three_phase)

    assert one_topology.phase_count == 1
    assert three_topology.phase_count == 3
    assert {
        device.phase
        for device in three_phase.dxf_composition.devices
        if device.circuit_id
    } <= {
        "A",
        "B",
        "C",
    }
    assert len(three_phase.dxf_composition.devices) > len(
        one_phase.dxf_composition.devices
    )
    assert len(three_phase.dxf_composition.fixtures) > len(
        one_phase.dxf_composition.fixtures
    )
    assert (
        one_topology.to_payload()["model_hash"]
        != (three_topology.to_payload()["model_hash"])
    )
    assert (
        one_route.to_payload()["model_hash"] != (three_route.to_payload()["model_hash"])
    )


@pytest.mark.asyncio
async def test_drawing_set_rejects_missing_mep_semantic_entities() -> None:
    input_data = await _input_from_spec(_one_phase_spec())
    composition = input_data.dxf_composition
    assert composition is not None

    removed_circuit_id = next(
        str(device.circuit_id)
        for device in reversed(composition.devices)
        if device.circuit_id
    )
    broken_device_rows = [
        device
        for device in composition.devices
        if str(device.circuit_id or "") != removed_circuit_id
    ]
    for field_name, broken_rows, expected_code in (
        ("devices", broken_device_rows, "electrical_circuit_parity"),
        ("fixtures", list(composition.fixtures[:-1]), "sanitary_fixture_parity"),
        ("routes", list(composition.routes[:-1]), "sanitary_route_parity"),
    ):
        broken_composition = replace(
            composition,
            **{field_name: broken_rows},
        )
        with pytest.raises(DrawingSetModelError, match=expected_code):
            build_drawing_set_model(
                replace(input_data, dxf_composition=broken_composition)
            )


@pytest.mark.asyncio
async def test_drawing_set_rejects_changed_route_elevations_with_current_source_hash() -> None:
    input_data = await _input_from_spec(_one_phase_spec())
    model = build_sanitary_route_model(input_data)
    source = model.segments[0]
    input_data.calc_results["sanitary"]["pipe_routes"] = [{
        "route_id": source.segment_id, "route_type": source.system_class,
        "fixture_id": source.fixture_id, "floor_number": source.floor_number,
        "diameter_mm": source.diameter_mm, "material": source.material,
        "slope_label": source.slope_label, "source_ref": source.source_ref,
        "points": [{"x_m": x, "y_m": y, "z_m": -.25} for x, y in source.points],
    }]
    input_data.dxf_composition = synchronize_dxf_composition_with_mep(input_data)
    composition = input_data.dxf_composition
    build_drawing_set_model(input_data)
    target = next(row for row in composition.routes if row.source_route_id == source.segment_id)
    for mutation in ("zero", "missing", "nonfinite", "reordered"):
        vertices = deepcopy(target.vertices)
        if mutation == "zero":
            vertices[0]["z_mm"] = 0.
        elif mutation == "missing":
            vertices[0].pop("z_mm", None)
        elif mutation == "nonfinite":
            vertices[0]["z_mm"] = float("nan")
        else:
            vertices.reverse()
        changed = replace(target, vertices=vertices)
        broken = replace(composition, routes=[changed if row is target else row for row in composition.routes])
        with pytest.raises(DrawingSetModelError, match="sanitary_route_coordinate_parity"):
            build_drawing_set_model(replace(input_data, dxf_composition=broken))


@pytest.mark.asyncio
async def test_dxf_xdata_reconciles_with_calculation_models() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, _ = build_electrical_models(input_data)
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        docs = [
            ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for name in bundle.namelist()
            if name.endswith(".dxf")
        ]

    electrical_ids = {
        value
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
        for key, value in _xdata(entity).items()
        if key == "circuit_id" and value
    }
    electrical_xdata = [
        _xdata(entity)
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"E-LIGHT", "E-POWER"}
    ]
    fixture_ids = {
        data["fixture_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) == "S-FIXT"
        for data in [_xdata(entity)]
        if data.get("fixture_id")
    }
    route_ids = {
        data["route_id"]
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", "")) in {"S-PIPE", "S-VENT"}
        for data in [_xdata(entity)]
        if data.get("route_id")
    }

    assert electrical_ids == {circuit.circuit_id for circuit in topology.circuits}
    circuit_by_id = {circuit.circuit_id: circuit for circuit in topology.circuits}
    assert all(
        int(data["conductor_count"])
        == circuit_by_id[data["circuit_id"]].conductor_count
        and float(data["ground_wire_mm2"])
        == circuit_by_id[data["circuit_id"]].ground_wire_mm2
        for data in electrical_xdata
    )
    assert fixture_ids == {fixture.fixture_id for fixture in route_model.fixtures}
    assert route_ids == {segment.segment_id for segment in route_model.segments}
    assert all(
        _xdata(entity).get("source_model_hash")
        for doc in docs
        for entity in doc.modelspace()
        if str(entity.dxf.get("layer", ""))
        in {"E-LIGHT", "E-POWER", "S-FIXT", "S-PIPE", "S-VENT"}
    )
    quality = verify_dxf_zip_quality(generated.content)
    assert quality["errors"] == [
        "CAD_ROOF_SOURCE: 'solved_geometry'",
        "Auxiliary sheets below local Phase 28 contract: E-SLD, RCP-F1, SECTION-A-A, "
        "ELEV-SOUTH, ELEV-NORTH, ELEV-WEST, ELEV-EAST, RCP-F2, ROOF-PLAN"
    ]

    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
    sanitary_sheets = [
        sheet
        for floor in manifest["floors"]
        for sheet in floor["auxiliary_sheets"]
        if sheet["layout_name"] == "SAN-RISER"
    ]
    assert len(sanitary_sheets) == 1
    sanitary_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "SAN-RISER"
    )
    assert sanitary_score["score"] >= 80.0
    assert sanitary_score["local_verdict"] == "PASS"
    assert quality["verdict"] == "FAIL"
    assert quality["local_verdict"] == "FAIL"
    semantic_checks = {
        str(check.get("check")): check
        for check in quality["checks"]
        if check.get("check")
        in {
            "electrical_circuit_source_xdata",
            "sanitary_pipe_type_xdata",
            "sanitary_fixture_source_xdata",
        }
    }
    assert set(semantic_checks) == {
        "electrical_circuit_source_xdata",
        "sanitary_pipe_type_xdata",
        "sanitary_fixture_source_xdata",
    }
    assert all(check["pass"] for check in semantic_checks.values())


@pytest.mark.asyncio
async def test_discipline_package_projects_one_source_model_without_cross_discipline_leakage(tmp_path: Path) -> (
    None
):
    input_data = await _input_from_spec(_three_phase_spec())
    topology, _panel = build_electrical_models(input_data)
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        names = set(bundle.namelist())
        manifest = json.loads(bundle.read("manifest.json"))
        discipline_bytes = {
            file_name: bundle.read(file_name)
            for file_name in (
                "A-ARCH.dxf",
                "E-ELECTRICAL.dxf",
                "P-SANITARY.dxf",
            )
        }
        documents = {
            file_name: ezdxf.read(
                io.StringIO(file_bytes.decode("utf-8"))
            )
            for file_name, file_bytes in discipline_bytes.items()
        }
        legacy_floor_documents = {
            floor_number: ezdxf.read(
                io.StringIO(
                    bundle.read(f"dxf/floor-{floor_number}.dxf").decode("utf-8")
                )
            )
            for floor_number in (1, 2)
        }
        cross_trace = json.loads(bundle.read("cross-artifact-trace.json"))
        standards_root = bundle.read("standards-report.json")
        standards_proof = bundle.read("proofs/standards_report.json")
        gap_pdf = bundle.read("assumptions-and-gaps.pdf")
        dws = bundle.read("SCAFFOLD.dws")
        ctb = bundle.read("plot-styles/SCAFFOLD-MONO.ctb")

    assert {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
        "dxf/floor-1.dxf",
        "dxf/floor-2.dxf",
        "cross-artifact-trace.json",
        "standards-report.json",
        "assumptions-and-gaps.pdf",
        "SCAFFOLD.dws",
        "plot-styles/SCAFFOLD-MONO.ctb",
    } <= names
    assert "S-STRUCTURAL-PRELIM.dxf" not in names
    package = manifest["cad_package_contract"]
    assert package["delivery_status"] == (
        "DISCIPLINE_PACKAGE_TRUTH_VERIFIED_NEEDS_DRAFTING_NATIVE_HUMAN_LIVE"
    )
    assert manifest["cad_truth_gate"]["verdict"] == "PASS"
    assert manifest["cad_truth_gate"]["truth_score"] == 100.0
    assert manifest["cad_acceptance"]["verdict"] == "NEEDS_EVIDENCE"
    assert cross_trace["status"] == "NEEDS_EXPORT_REGISTRY_EVIDENCE"
    assert cross_trace["lineage"]["design_run_id"] == str(input_data.design_run_id)
    assert cross_trace["entries"]
    assert standards_root == standards_proof
    assert gap_pdf.startswith(b"%PDF")
    assert dws.startswith(b"AC10")
    assert ctb.startswith(b"PIAFILEVERSION_2.0,CTBVER1")
    from ezdxf.addons import acadctb

    plot_style_file = tmp_path / "SCAFFOLD-MONO.ctb"
    plot_style_file.write_bytes(ctb)
    plot_style = acadctb.load(plot_style_file)
    assert {style.color for style in plot_style} == {(30, 36, 44)}
    assert len(list(plot_style)) == 255
    assert all(style.get_lineweight() == 0 and style.screen == 100 for style in plot_style)
    assert {
        row["file_name"] for row in package["discipline_files"]
    } == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    }
    assert all(
        row["sha256"]
        == hashlib.sha256(discipline_bytes[row["file_name"]]).hexdigest()
        for row in package["discipline_files"]
    )
    sanitary_manifest = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    assert any(
        entity.dxftype() == "DIMENSION"
        for entity in documents["A-ARCH.dxf"].modelspace()
    )
    sanitary_sheets = {row["sheet_id"]: row for row in sanitary_manifest["sheets"]}
    detail_dimensions = {}
    for entity in documents["P-SANITARY.dxf"].modelspace():
        metadata = _xdata(entity)
        if metadata.get("source_layer") != "A-DIMS":
            continue
        sheet_id = metadata["cad_sheet_id"]
        assert sanitary_sheets[sheet_id]["model_kind"] == "wet_room_detail", (
            "Architectural dimensions must not leak into sanitary overview", sheet_id)
        assert entity.dxftype() == "DIMENSION"
        detail_dimensions.setdefault(sheet_id, []).append(entity)
    for sheet_id, sheet in sanitary_sheets.items():
        if sheet["model_kind"] != "wet_room_detail":
            continue
        source_doc = legacy_floor_documents[sheet["floor_number"]]
        room_id = sheet["viewport_crop_source_id"]
        owners = [entity for entity in source_doc.modelspace().query("LWPOLYLINE")
                  if entity.dxf.layer == "A-ROOM" and _xdata(entity).get("room_id") == room_id]
        assert len(owners) == 1, (sheet_id, room_id)
        markers = [str(value) for code, value in owners[0].get_xdata("SCAFFOLD")
                   if code == 1000 and str(value).startswith("object-")]
        assert len(markers) == 1
        expected = {f"room-{markers[0].removeprefix('object-')}-{axis}" for axis in ("width", "length")}
        actual = detail_dimensions.get(sheet_id, [])
        assert len(actual) == 2 and {_xdata(entity)["dim_id"] for entity in actual} == expected
        original_dimensions = {_xdata(entity)["dim_id"]: entity
                               for entity in source_doc.modelspace().query("DIMENSION")}
        for entity in actual:
            identity = _xdata(entity)["dim_id"]
            assert entity.get_measurement() == pytest.approx(
                original_dimensions[identity].get_measurement(), rel=0., abs=1e-6)
            assert documents["P-SANITARY.dxf"].dimstyles.get(entity.dxf.dimstyle).dxf.dimtxt >= 2.5
    architecture_manifest = next(
        row for row in package["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    for sheet in architecture_manifest["sheets"]:
        if sheet["model_kind"] == "floor_plan":
            metrics = _model_metrics(documents["A-ARCH.dxf"], sheet)
            assert metrics["room_label_dimension_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_fixture_overlap_count"] == 0, sheet["sheet_id"]
    assert sanitary_manifest["layer_schema"]["version"] == "SCAFFOLD-LAYER-V2"
    assert sanitary_manifest["layer_schema"]["target_prefix"] == "P"
    assert sanitary_manifest["layer_schema"]["legacy_source_prefix"] == "S"
    sanitary_plan_sheet = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-201"
    )
    sanitary_viewport = next(
        viewport for viewport in documents["P-SANITARY.dxf"].layout("P-201").query("VIEWPORT")
        if int(viewport.dxf.get("id", 0)) > 1
    )
    assert any(layer.startswith("A-FIXT-") for layer in sanitary_viewport.frozen_layers)
    assert "P-FIXT-F1" not in sanitary_viewport.frozen_layers
    sanitary_model = documents["P-SANITARY.dxf"].modelspace()
    room_sources = {
        _xdata(entity)["room_id"]: _xdata(entity)["name"]
        for entity in sanitary_model
        if entity.dxftype() == "LWPOLYLINE"
        and _xdata(entity).get("cad_sheet_id") == "P-201"
        and _has_xdata_marker(entity, "ROOM")
    }
    room_paper_names = {
        _xdata(entity)["room_id"]: entity.dxf.text
        for entity in documents["P-SANITARY.dxf"].layout("P-201")
        if entity.dxftype() == "TEXT"
        and _has_xdata_marker(entity, "SANITARY_ROOM_CALLOUT")
        and _xdata(entity).get("callout_label_role") == "name"
    }
    assert room_paper_names == room_sources
    assert not any(
        entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "P-201"
        and _has_xdata_marker(entity, "ROOM")
        for entity in sanitary_model
    )
    electrical_viewport = next(
        viewport for viewport in documents["E-ELECTRICAL.dxf"].layout("E-201").query("VIEWPORT")
        if int(viewport.dxf.get("id", 0)) > 1
    )
    assert any(layer.startswith("A-FIXT-") for layer in electrical_viewport.frozen_layers)
    assert "E-LITE-F1" not in electrical_viewport.frozen_layers
    for sheet in sanitary_manifest["sheets"]:
        if sheet["model_kind"] in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
            metrics = _model_metrics(documents["P-SANITARY.dxf"], sheet)
            assert metrics["room_label_source_mismatch_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_fixture_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_route_overlap_count"] == 0, sheet["sheet_id"]
            assert metrics["room_label_dimension_overlap_count"] == 0, sheet["sheet_id"]
    wet_room_sheet = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-701"
    )
    assert wet_room_sheet["requested_scale"] == "1:25"
    assert wet_room_sheet["viewport_scale"] == "1:25"
    assert wet_room_sheet["viewport_policy"]["drawing_zone_width_mm"] == 260.0
    assert wet_room_sheet["viewport_policy"]["annotation_rail_width_mm"] == 46.0
    assert wet_room_sheet["viewport_policy"]["top_annotation_band_height_mm"] == 20.0
    assert wet_room_sheet["viewport_policy"]["bottom_annotation_band_height_mm"] == 20.0
    assert wet_room_sheet["entity_count"] < sanitary_plan_sheet["entity_count"]
    assert wet_room_sheet["viewport_crop"]["mode"] == "source_wet_room"
    assert wet_room_sheet["viewport_crop"]["source_kind"] == "room_boundary"
    assert wet_room_sheet["viewport_crop"]["source_id"]
    detail_sheets = [sheet for sheet in sanitary_manifest["sheets"] if sheet["model_kind"] == "wet_room_detail"]
    assert {sheet["viewport_crop"]["source_id"] for sheet in detail_sheets} == {
        fixture.room_id for fixture in route_model.fixtures
    }, "Each source-backed wet room needs its own detail, not just the first room"
    assert all(sheet["viewport_scale"] == "1:25" for sheet in detail_sheets)

    architecture = documents["A-ARCH.dxf"]
    electrical = documents["E-ELECTRICAL.dxf"]
    sanitary = documents["P-SANITARY.dxf"]
    wet_room_viewport = next(
        viewport
        for viewport in sanitary.layout("P-701").query("VIEWPORT")
        if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
    )
    wet_room_viewport_data = _xdata(wet_room_viewport)
    assert wet_room_viewport_data["viewport_crop_mode"] == "source_wet_room"
    assert wet_room_viewport_data["viewport_crop_source_kind"] == "room_boundary"
    assert wet_room_viewport_data["viewport_crop_source_id"] == wet_room_sheet[
        "viewport_crop"
    ]["source_id"]
    assert float(wet_room_viewport.dxf.width) == 168.0
    assert not [
        _xdata(entity)
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and _xdata(entity).get("room_id")
        and _xdata(entity).get("room_id")
        != wet_room_viewport_data["viewport_crop_source_id"]
    ]
    assert not [
        _xdata(entity)
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and _xdata(entity).get("source_layer") == "S-TEXT"
    ]
    assert not [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") == "P-701"
        and entity.dxftype() in {"TEXT", "MTEXT"}
        and _has_xdata_marker(entity, "ROOM")
    ], (
        "The wet-room title already names the room; repeating the source room label "
        "inside the 1:25 viewport lets fixture leaders cross human-readable text"
    )
    wet_room_paper_callout_tags = [
        _xdata(entity)
        for entity in sanitary.layout("P-701")
        if entity.dxftype() in {"TEXT", "LWPOLYLINE"}
        and _has_xdata_marker(entity, "SANITARY_FIXTURE_CALLOUT")
    ]
    # Each source-backed fixture prints a human-readable name, its secondary
    # schedule reference, and one leader.  These remain one semantic callout.
    assert len(wet_room_paper_callout_tags) == 12
    assert all(
        tags["callout_placement"] == "paper_space_rail"
        for tags in wet_room_paper_callout_tags
    )
    wet_room_viewport_left = float(wet_room_viewport.dxf.center.x) - (
        float(wet_room_viewport.dxf.width) / 2.0
    )
    wet_room_viewport_right = float(wet_room_viewport.dxf.center.x) + (
        float(wet_room_viewport.dxf.width) / 2.0
    )
    wet_room_rail_labels = [
        entity
        for entity in sanitary.layout("P-701").query("TEXT")
        if _xdata(entity).get("callout_placement") == "paper_space_rail"
        and _xdata(entity).get("display_id")
    ]
    assert wet_room_rail_labels
    wet_room_viewport_bottom = float(wet_room_viewport.dxf.center.y) - (
        float(wet_room_viewport.dxf.height) / 2.0
    )
    wet_room_viewport_top = float(wet_room_viewport.dxf.center.y) + (
        float(wet_room_viewport.dxf.height) / 2.0
    )
    assert all(
        float(entity.dxf.insert.x) < wet_room_viewport_left
        or float(entity.dxf.insert.x) > wet_room_viewport_right
        or float(entity.dxf.insert.y) < wet_room_viewport_bottom
        or float(entity.dxf.insert.y) > wet_room_viewport_top
        for entity in wet_room_rail_labels
    )
    assert not any(
        entity.has_xdata("SCAFFOLD")
        and _has_xdata_marker(entity, "SANITARY_ROUTE_CALLOUT")
        for entity in sanitary.layout("P-701")
    )
    assert len(wet_room_viewport_data["viewport_crop_bounds_mm"].split(",")) == 4
    legacy_floor_xdata = [
        _xdata(entity)
        for document in legacy_floor_documents.values()
        for entity in document.modelspace()
    ]
    assert {
        data["circuit_id"]
        for data in legacy_floor_xdata
        if data.get("circuit_id")
    } == {circuit.circuit_id for circuit in topology.circuits}
    assert {
        data["fixture_id"]
        for data in legacy_floor_xdata
        if data.get("fixture_id")
    } == {fixture.fixture_id for fixture in route_model.fixtures}
    assert {
        data["route_id"]
        for data in legacy_floor_xdata
        if data.get("route_id")
    } == {segment.segment_id for segment in route_model.segments}
    for floor_document in legacy_floor_documents.values():
        active_custom_viewports = [
            viewport
            for viewport in floor_document.layout("Layout1").query("VIEWPORT")
            if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
        ]
        assert len(active_custom_viewports) == 1
        expected_frozen_layers = {
            layer.dxf.name
            for layer in floor_document.layers
            if str(layer.dxf.name).startswith(("E-", "S-"))
        }
        assert set(active_custom_viewports[0].frozen_layers) == expected_frozen_layers
        model_layers = {
            str(entity.dxf.get("layer", ""))
            for entity in floor_document.modelspace()
        }
        assert any(layer.startswith("E-") for layer in model_layers)
        assert any(layer.startswith("S-") for layer in model_layers)
    assert {
        "A-000",
        "A-101",
        "A-201",
        "A-202",
        "A-301",
        "A-401",
        "A-501",
        "A-502",
        "A-601",
    } <= set(architecture.layout_names_in_taborder())
    assert {
        "E-000",
        "E-101",
        "E-102",
        "E-201",
        "E-202",
        "E-601",
        "E-602",
    } <= set(electrical.layout_names_in_taborder())
    assert {
        "P-000",
        "P-201",
        "P-202",
        "P-401",
        "P-601",
        "P-602",
    } <= set(sanitary.layout_names_in_taborder())
    for document, sheet_pairs in (
        (architecture, (("A-101", "A-301"),)),
        (electrical, (("E-101", "E-201"), ("E-102", "E-202"))),
    ):
        for left_sheet_id, right_sheet_id in sheet_pairs:
            left_layers = {
                str(entity.dxf.layer)
                for entity in document.modelspace()
                if _xdata(entity).get("cad_sheet_id") == left_sheet_id
            }
            right_layers = {
                str(entity.dxf.layer)
                for entity in document.modelspace()
                if _xdata(entity).get("cad_sheet_id") == right_sheet_id
            }
            assert left_layers
            assert right_layers
            assert left_layers.isdisjoint(right_layers), (
                f"{left_sheet_id} and {right_sheet_id} must be isolatable by layer"
            )

    for electrical_sheet_id in ("E-201", "E-202"):
        electrical_sheet = next(
            sheet
            for sheet in next(
                file_contract
                for file_contract in package["discipline_files"]
                if file_contract["file_name"] == "E-ELECTRICAL.dxf"
            )["sheets"]
            if sheet["sheet_id"] == electrical_sheet_id
        )
        assert _model_metrics(electrical, electrical_sheet)["collision_pair_count"] == 0
    # A native viewport sees geometry, not a cad_sheet_id rendering filter.
    for file_contract in package["discipline_files"]:
        document = documents[file_contract["file_name"]]
        for sheet in file_contract["sheets"]:
            metrics = _model_metrics(document, sheet)
            assert metrics["foreign_presentation_entity_count"] == 0, (
                sheet["sheet_id"], metrics["foreign_presentation_entity_examples"]
            )
    for file_name, document in documents.items():
        file_sheets = next(row["sheets"] for row in package["discipline_files"]
                           if row["file_name"] == file_name)
        sheets_by_id = {row["sheet_id"]: row for row in file_sheets}
        paper_layouts = [
            layout for layout in document.layouts if layout.name != "Model"
        ]
        assert [layout.block_record_name for layout in paper_layouts] == [
            "*Paper_Space",
            *[
                f"*Paper_Space{index}"
                for index in range(len(paper_layouts) - 1)
            ],
        ]
        for layout in paper_layouts:
            declared = sheets_by_id[layout.name]
            # Non-fitted sheets retain draw_paper_space's explicit A3 default.
            paper_format = ("A3" if declared["viewport_policy"] is None
                            else declared["viewport_policy"]["paper_format"])
            paper_width, paper_height = {"A3": (420., 297.), "A2": (594., 420.)}[paper_format]
            assert float(layout.dxf.paper_width) == paper_width
            assert float(layout.dxf.paper_height) == paper_height
            assert float(layout.dxf.left_margin) == 10.0
            assert float(layout.dxf.right_margin) == 10.0
            assert float(layout.dxf.top_margin) == 10.0
            assert float(layout.dxf.bottom_margin) == 10.0
            assert float(layout.dxf.plot_origin_x_offset) == -10.0
            assert float(layout.dxf.plot_origin_y_offset) == -10.0
            viewport_states = [
                (
                    int(viewport.dxf.id),
                    int(viewport.dxf.status),
                    str(viewport.dxf.layer),
                )
                for viewport in layout.query("VIEWPORT")
            ]
            assert (1, 1, "0") in viewport_states
            assert any(
                viewport_id > 1 and status > 0
                for viewport_id, status, _layer in viewport_states
            )
            for viewport in layout.query("VIEWPORT"):
                if int(viewport.dxf.id) <= 1 or int(viewport.dxf.status) <= 0:
                    continue
                center = viewport.dxf.center
                assert float(center.x) - float(viewport.dxf.width) / 2.0 >= 10.0
                assert float(center.x) + float(viewport.dxf.width) / 2.0 <= paper_width-10.0
                assert float(center.y) - float(viewport.dxf.height) / 2.0 >= 10.0
                assert float(center.y) + float(viewport.dxf.height) / 2.0 <= paper_height-10.0
                scale = float(declared["viewport_scale"].split(":")[1])
                assert float(viewport.dxf.view_height)/float(viewport.dxf.height) == pytest.approx(
                    scale, rel=0., abs=1e-9)

    electrical_xdata = [
        _xdata(entity)
        for entity in electrical.modelspace()
    ]
    sanitary_xdata = [
        _xdata(entity)
        for entity in sanitary.modelspace()
    ]
    assert {
        data["direction"]
        for entity in architecture.modelspace().query("TEXT")
        for data in [_xdata(entity)]
        if data.get("cad_sheet_id") == "A-401"
        and data.get("direction")
        and _has_xdata_marker(entity, "ELEVATION_TITLE")
    } == {"SOUTH", "NORTH", "WEST", "EAST"}

    opening_schedule_entities = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-601"
        and _xdata(entity).get("schedule_field")
        and _xdata(entity).get("opening_id")
    ]
    assert opening_schedule_entities
    assert all(
        _xdata(entity).get("display_truncated") == "false"
        and "..." not in str(entity.dxf.text)
        for entity in opening_schedule_entities
    )
    opening_id_cells = [
        (str(entity.dxf.text), _xdata(entity))
        for entity in opening_schedule_entities
        if _xdata(entity).get("schedule_field") == "OPENING ID"
    ]
    host_wall_cells = [
        (str(entity.dxf.text), _xdata(entity))
        for entity in opening_schedule_entities
        if _xdata(entity).get("schedule_field") == "HOST WALL"
    ]
    assert opening_id_cells and host_wall_cells
    assert all(
        text == data["opening_display_id"]
        and data["opening_id"] != data["opening_display_id"]
        for text, data in opening_id_cells
    )
    assert all(
        text == data["host_wall_display_id"]
        and data["host_wall_segment_id"] != data["host_wall_display_id"]
        for text, data in host_wall_cells
    )
    assert {
        data["circuit_id"]
        for data in electrical_xdata
        if data.get("circuit_id")
    } == {circuit.circuit_id for circuit in topology.circuits}
    assert {
        data["fixture_id"]
        for data in sanitary_xdata
        if data.get("fixture_id")
    } == {fixture.fixture_id for fixture in route_model.fixtures}
    assert {
        data["route_id"]
        for data in sanitary_xdata
        if data.get("route_id")
    } == {segment.segment_id for segment in route_model.segments}
    source_pipe_entities = [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("source_layer") in {"S-PIPE", "S-VENT"}
    ]
    assert source_pipe_entities
    expected_layer_base_by_pipe_type = {
        "CW": "P-PIPE-CW",
        "HW": "P-PIPE-HW",
        "DR": "P-PIPE-SAN",
        "VT": "P-PIPE-VNT",
    }
    sanitary_model_kind_by_sheet_id = {
        sheet["sheet_id"]: sheet["model_kind"]
        for sheet in sanitary_manifest["sheets"]
    }
    sanitary_sheet_by_id = {
        sheet["sheet_id"]: sheet for sheet in sanitary_manifest["sheets"]
    }

    def expected_view_role(sheet_id: str, model_kind: str) -> str | None:
        if model_kind == "sanitary_plan_zone":
            source_id = sanitary_sheet_by_id[sheet_id]["viewport_crop_source_id"]
            zone_number = int(str(source_id).rsplit("Z", 1)[1])
            return f"ZONE{zone_number:02d}"
        if model_kind == "wet_room_detail":
            detail_number = int(sheet_id.removeprefix("P-")) - 700
            return f"DTL{detail_number:02d}"
        return None

    def expected_pipe_layer(entity: Any) -> str:
        data = _xdata(entity)
        layer = expected_layer_base_by_pipe_type[data["pipe_type"]]
        floor_scope = data.get("floor_scope")
        if not floor_scope:
            return layer
        model_kind = sanitary_model_kind_by_sheet_id[data["cad_sheet_id"]]
        view_role = expected_view_role(data["cad_sheet_id"], model_kind)
        return f"{layer}-{floor_scope}{f'-{view_role}' if view_role else ''}"

    pipe_layer_mismatches = [
        {
            "entity_type": entity.dxftype(),
            "target_layer": str(entity.dxf.layer),
            "pipe_type": _xdata(entity).get("pipe_type"),
            "route_id": _xdata(entity).get("route_id"),
            "floor_scope": _xdata(entity).get("floor_scope"),
        }
        for entity in source_pipe_entities
        if str(entity.dxf.layer) != expected_pipe_layer(entity)
    ]
    assert not pipe_layer_mismatches
    source_fixture_entities = [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("source_layer") == "S-FIXT"
    ]
    assert source_fixture_entities

    def expected_fixture_layer(entity: Any) -> str:
        data = _xdata(entity)
        model_kind = sanitary_model_kind_by_sheet_id[data["cad_sheet_id"]]
        view_role = expected_view_role(data["cad_sheet_id"], model_kind)
        return (
            f"P-FIXT-{data['floor_scope']}"
            f"{f'-{view_role}' if view_role else ''}"
        )

    assert all(
        str(entity.dxf.layer) == expected_fixture_layer(entity)
        for entity in source_fixture_entities
    )
    floor_scoped_plan_entities = [
        entity
        for entity in (*source_pipe_entities, *source_fixture_entities)
        if _xdata(entity).get("floor_scope")
    ]
    assert floor_scoped_plan_entities
    assert all(
        re.fullmatch(r"F[1-9][0-9]*", _xdata(entity)["floor_scope"])
        for entity in floor_scoped_plan_entities
    )
    assert all(
        _xdata(entity).get("cad_sheet_id") == "P-401"
        for entity in source_pipe_entities
        if not _xdata(entity).get("floor_scope")
    ), "Only the inter-floor riser diagram may use the unscoped P pipe layer"
    model_layer_names = {
        str(entity.dxf.layer)
        for document in (architecture, electrical, sanitary)
        for entity in document.modelspace()
    }
    assert not {
        layer
        for layer in model_layer_names
        if re.search(r"-(?:A|E|P|S)[0-9]{3,}$", layer)
    }, "Model-space layers must not encode paper-sheet IDs"
    assert not any(
        str(entity.dxf.layer).startswith("S-")
        for entity in sanitary.modelspace()
    )

    fixture_schedule_entities = [
        entity
        for entity in sanitary.modelspace().query("TEXT MTEXT")
        if _xdata(entity).get("cad_sheet_id", "").startswith("P-601")
        and _xdata(entity).get("schedule_field")
    ]
    route_schedule_entities = [
        entity
        for entity in sanitary.modelspace().query("TEXT MTEXT")
        if _xdata(entity).get("cad_sheet_id", "").startswith("P-602")
        and _xdata(entity).get("schedule_field")
    ]
    assert fixture_schedule_entities
    assert route_schedule_entities
    def printed(entity):
        return " ".join((entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)).split())

    assert all(
        _xdata(entity).get("display_truncated") == "false"
        and "..." not in printed(entity)
        for entity in (*fixture_schedule_entities, *route_schedule_entities)
    )

    fixture_id_cells = {
        data["fixture_id"]: (printed(entity), data["display_id"])
        for entity in fixture_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "FIXTURE ID" and data.get("fixture_id")
    }
    assert set(fixture_id_cells) == {
        fixture.fixture_id for fixture in route_model.fixtures
    }
    assert all(display_text == display_id for display_text, display_id in fixture_id_cells.values())

    fixture_room_cells = {
        data["fixture_id"]: printed(entity)
        for entity in fixture_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "ROOM" and data.get("fixture_id")
    }
    assert fixture_room_cells == {
        fixture.fixture_id: fixture.room_name for fixture in route_model.fixtures
    }

    expected_slope_text = {
        segment.segment_id: (
            f"{sanitary_slope_percent(segment.slope_label):g}"
            if sanitary_slope_percent(segment.slope_label) is not None
            else "-"
        )
        for segment in route_model.segments
    }
    slope_cells = {
        data["route_id"]: printed(entity)
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "SLOPE" and data.get("route_id")
    }
    assert slope_cells == expected_slope_text

    flow_cells = {
        data["route_id"]: printed(entity)
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "FLOW" and data.get("route_id")
    }
    assert flow_cells == {
        segment.segment_id: segment.direction_label
        for segment in route_model.segments
    }

    schedule_route_ids = {
        data["route_id"]
        for entity in route_schedule_entities
        for data in [_xdata(entity)]
        if data.get("schedule_field") == "PIPE ID" and data.get("route_id")
    }
    assert schedule_route_ids == {
        segment.segment_id for segment in route_model.segments
    }
    expected_plan_route_ids = {
        segment.segment_id
        for segment in route_model.segments
        if segment.floor_number is not None
    }
    expected_plan_fixture_ids = {
        fixture.fixture_id
        for fixture in route_model.fixtures
        if fixture.floor_number is not None
    }

    def paper_xdata(entity: Any) -> dict[str, str]:
        try:
            return _xdata(entity)
        except ezdxf.DXFValueError:
            return {}

    paper_callout_pairs = [
        (entity, paper_xdata(entity))
        for sheet_id in ("P-201", "P-202")
        for entity in sanitary.layout(sheet_id)
        if paper_xdata(entity).get("callout_placement") == "paper_space_rail"
    ]
    paper_route_labels = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() in {"TEXT", "MTEXT"} and data.get("route_id")
    ]
    paper_fixture_labels = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() in {"TEXT", "MTEXT"} and data.get("fixture_id")
    ]
    assert paper_route_labels == []
    assert {data["fixture_id"] for _entity, data in paper_fixture_labels} == expected_plan_fixture_ids
    fixture_reference_labels = {
        data["fixture_id"]: str(entity.dxf.text)
        for entity, data in paper_fixture_labels
        if data.get("callout_label_role") == "reference"
    }
    fixture_name_labels = {
        data["fixture_id"]: str(entity.dxf.text)
        for entity, data in paper_fixture_labels
        if data.get("callout_label_role") == "name"
    }
    # The code is still the exact schedule join key, but it is secondary to a
    # readable fixture name in the plotted drawing.
    assert fixture_reference_labels == {
        source_id: cell[0] for source_id, cell in fixture_id_cells.items()
    }
    assert set(fixture_name_labels) == expected_plan_fixture_ids
    assert all(
        name and name != fixture_reference_labels[fixture_id]
        for fixture_id, name in fixture_name_labels.items()
    )
    route_reference_notes = [
        entity
        for sheet_id in ("P-201", "P-202")
        for entity in sanitary.layout(sheet_id).query("TEXT MTEXT")
        if _has_xdata_marker(entity, "SANITARY_PLAN_ROUTE_REFERENCE")
    ]
    assert route_reference_notes
    assert all(
        "SEE P-602" in str(entity.dxf.get("text", ""))
        for entity in route_reference_notes
    )
    assert expected_plan_route_ids <= schedule_route_ids
    fixture_types = {(fixture.room_id, fixture.fixture_type) for fixture in route_model.fixtures}
    assert not [
        entity
        for entity in sanitary.modelspace()
        if _xdata(entity).get("cad_sheet_id") in {"P-201", "P-202", "P-701"}
        and _xdata(entity).get("source_layer") == "A-FIXT"
        and (
            _xdata(entity).get("room_id"),
            _xdata(entity).get("presentation_fixture_type"),
        ) in fixture_types
        and _xdata(entity).get("quantity_source") == "false"
    ], "Decorative architecture fixtures duplicate the ledger-backed sanitary inventory"
    assert all(
        data.get("callout_display_status") == "paper_rail"
        and str(data.get("display_id", "")).startswith("L0")
        and data.get("callout_label_role") in {"name", "reference"}
        for entity, data in (*paper_route_labels, *paper_fixture_labels)
    )
    paper_leaders = [
        (entity, data)
        for entity, data in paper_callout_pairs
        if entity.dxftype() == "LWPOLYLINE"
        and (data.get("route_id") or data.get("fixture_id"))
    ]
    assert not [
        data["route_id"] for _entity, data in paper_leaders if data.get("route_id")
    ]
    assert {
        data["fixture_id"] for _entity, data in paper_leaders if data.get("fixture_id")
    } == expected_plan_fixture_ids
    assert all(
        len(list(entity.get_points("xy"))) >= 2
        and data.get("display_id")
        and data.get("source_status")
        for entity, data in paper_leaders
    )
    assert all(
        any(
            "FIXTURE KEY: WC WATER CLOSET" in str(entity.dxf.text)
            for entity in sanitary.layout(sheet_id).query("TEXT")
        )
        for sheet_id in ("P-201", "P-202")
    )
    assert all(
        any(
            "PIPE KEY: CW COLD WATER | DR DRAINAGE | VT VENT"
            in str(entity.dxf.text)
            for entity in sanitary.layout(sheet_id).query("TEXT")
        )
        for sheet_id in ("P-201", "P-202")
    )
    for sheet_id in ("P-201", "P-202"):
        sheet_viewport = next(
            viewport
            for viewport in sanitary.layout(sheet_id).query("VIEWPORT")
            if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
        )
        sheet_viewport_left = float(sheet_viewport.dxf.center.x) - (
            float(sheet_viewport.dxf.width) / 2.0
        )
        sheet_viewport_right = float(sheet_viewport.dxf.center.x) + (
            float(sheet_viewport.dxf.width) / 2.0
        )
        sheet_viewport_bottom = float(sheet_viewport.dxf.center.y) - (
            float(sheet_viewport.dxf.height) / 2.0
        )
        sheet_viewport_top = float(sheet_viewport.dxf.center.y) + (
            float(sheet_viewport.dxf.height) / 2.0
        )
        paper_text = list(sanitary.layout(sheet_id).query("TEXT"))
        rail_labels = [
            entity
            for entity in paper_text
            if paper_xdata(entity).get("callout_placement") == "paper_space_rail"
            and paper_xdata(entity).get("display_id")
        ]
        legend_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(("FIXTURE KEY:", "PIPE KEY:"))
        ]
        assert rail_labels and legend_rows
        assert all(
            float(entity.dxf.insert.x) < sheet_viewport_left
            or float(entity.dxf.insert.x) > sheet_viewport_right
            or float(entity.dxf.insert.y) < sheet_viewport_bottom
            or float(entity.dxf.insert.y) > sheet_viewport_top
            for entity in rail_labels
        )
        sheet_leaders = [
            entity
            for entity, data in paper_callout_pairs
            if entity.dxftype() == "LWPOLYLINE"
            and data.get("cad_sheet_id") == sheet_id
            and data.get("display_id")
        ]
        assert all(
            (float(list(entity.get_points("xy"))[-1][0]) < sheet_viewport_left)
            or (float(list(entity.get_points("xy"))[-1][0]) > sheet_viewport_right)
            or (float(list(entity.get_points("xy"))[-1][1]) < sheet_viewport_bottom)
            or (float(list(entity.get_points("xy"))[-1][1]) > sheet_viewport_top)
            for entity in sheet_leaders
        )
        legend_top = max(
            float(entity.dxf.insert.y) + float(entity.dxf.height)
            for entity in legend_rows
        )
        assert min(float(entity.dxf.insert.y) for entity in rail_labels) >= (
            legend_top + 2.5
        )
        contract_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(
                ("NOT FOR CONSTRUCTION", "SOURCE:", "GAPS:")
            )
        ]
        delivery_rows = [
            entity
            for entity in paper_text
            if str(entity.dxf.text).startswith(
                ("WCS ORIGIN", "SCAFFOLD-BIM", "PRELIMINARY")
            )
        ]
        assert len(contract_rows) == 3
        assert len(delivery_rows) == 3
        assert max(float(entity.dxf.insert.y) for entity in delivery_rows) <= 42.0
        assert min(float(entity.dxf.insert.y) for entity in contract_rows) >= 48.0
    assert not [
        entity
        for entity in sanitary.modelspace().query("TEXT MTEXT LWPOLYLINE")
        if _xdata(entity).get("cad_sheet_id") in {"P-201", "P-202"}
        and _xdata(entity).get("callout_display_status")
    ]
    sanitary_contract = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    route_schedule_contract = next(
        row for row in sanitary_contract["sheets"] if row["sheet_id"] == "P-602"
    )
    assert route_schedule_contract["viewport_scale"] == "1:100"
    assert min(float(entity.dxf.get("char_height" if entity.dxftype() == "MTEXT" else "height"))
               / 100.0 for entity in route_schedule_entities) >= 2.5
    schedule_rules = [
        entity for entity in sanitary.modelspace().query("LWPOLYLINE")
        if _xdata(entity).get("cad_sheet_id", "").startswith("P-602")
        and _has_xdata_marker(entity, "SCHEDULE_GRID")
    ]
    assert schedule_rules
    for cell in route_schedule_entities:
        if not _has_xdata_marker(cell, "SCHEDULE_CELL"):
            continue
        matching = [rule for rule in schedule_rules
                    if all(_xdata(rule).get(key) == _xdata(cell).get(key)
                           for key in ("cad_sheet_id", "route_id", "schedule_field", "header"))]
        assert len(matching) == 1
        text_box, grid_box = bbox.extents([cell], fast=False), bbox.extents(matching, fast=False)
        assert grid_box.extmin.x < text_box.extmin.x < text_box.extmax.x < grid_box.extmax.x
        assert grid_box.extmin.y < text_box.extmin.y < text_box.extmax.y < grid_box.extmax.y
    architecture_contract = next(
        row
        for row in package["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row for row in architecture_contract["sheets"] if row["sheet_id"] == "A-101"
    )
    elevation_contract = next(
        row for row in architecture_contract["sheets"] if row["sheet_id"] == "A-401"
    )
    assert site_contract["viewport_scale"] == "1:100"
    site_dimension_labels = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-101"
        and _has_xdata_marker(entity, "SITE_DIMENSION")
    ]
    assert len(site_dimension_labels) == 2
    assert min(float(entity.dxf.height) / 100.0 for entity in site_dimension_labels) >= 2.5
    elevation_scale = int(elevation_contract["viewport_scale"].split(":", 1)[1])
    elevation_titles = [
        entity
        for entity in architecture.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "A-401"
        and _has_xdata_marker(entity, "ELEVATION_TITLE")
    ]
    assert len(elevation_titles) == 4
    assert min(
        float(entity.dxf.height) / elevation_scale for entity in elevation_titles
    ) >= 2.5
    assert not any(
        str(entity.dxf.get("layer", "")).startswith("S-")
        for entity in electrical.modelspace()
    )
    assert not any(
        str(entity.dxf.get("layer", "")).startswith("E-")
        for entity in sanitary.modelspace()
    )
    assert all(
        data.get("cad_sheet_id") and data.get("source_layer")
        for document in documents.values()
        for entity in document.modelspace()
        for data in [_xdata(entity)]
    )
    assert all(
        document.dxfversion >= "AC1024"
        and document.header.get("$INSUNITS") == 4
        and not list(document.audit().errors)
        for document in documents.values()
    )


@pytest.mark.asyncio
async def test_discipline_plan_entities_apply_brief_bearing_to_wcs() -> None:
    spec = _three_phase_spec()
    spec["orientation"] = "east"
    input_data = await _input_from_spec(spec)
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        bundle = {name: package.read(name) for name in package.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    package_contract = json.loads(bundle["proofs/cad_package_contract.json"])
    coordinate = package_contract["coordinate_system"]
    # The access edge faces local -Y. To face east (+X), rotate 270 degrees
    # clockwise about the WCS origin. The point transform is (x,y) -> (-y,x).
    assert coordinate == {
        "units": "millimeters",
        "x_axis": "EAST",
        "y_axis": "NORTH",
        "origin": [0.0, 0.0, 0.0],
        "orientation": "east",
        "building_rotation_deg": 270.0,
        "orientation_basis": "source_access_frontage",
        "frontage_edge": [0, 1],
        "local_front_vector": [0.0, -1.0],
        "source_status": "explicit_design_input",
        "export_tolerance_mm": 1.0,
    }

    report = build_discipline_cad_truth_report(manifest, bundle)
    assert report["verdict"] == "PASS", report["errors"]
    assert any(
        check["check"] == "P-SANITARY.dxf:plan_entities_registered_in_wcs"
        and check["pass"]
        for check in report["checks"]
    )

    sanitary = ezdxf.read(
        io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    source_fixture = input_data.dxf_composition.fixtures[0]
    fixture_entity = next(
        entity
        for entity in sanitary.modelspace().query("CIRCLE")
        if _xdata(entity).get("fixture_id") == source_fixture.fixture_id
        and _xdata(entity).get("cad_sheet_id")
        == f"P-20{source_fixture.floor_number}"
    )
    fixture_center = fixture_entity.dxf.center
    assert float(fixture_center.x) == pytest.approx(
        -float(source_fixture.y_mm), abs=1.0
    )
    assert float(fixture_center.y) == pytest.approx(
        float(source_fixture.x_mm), abs=1.0
    )
    assert _xdata(fixture_entity)["coordinate_frame"] == "WCS"
    assert _xdata(fixture_entity)["wcs_rotation_deg"] == "270"

    detail_sheets = [
        row for file_contract in package_contract["files"]
        if file_contract["file_name"] == "P-SANITARY.dxf"
        for row in file_contract["sheets"] if row["model_kind"] == "wet_room_detail"
    ]
    for detail in detail_sheets:
        source_id = detail["viewport_crop_source_id"]
        expected = {
            fixture.fixture_id: (-float(fixture.y_mm), float(fixture.x_mm))
            for fixture in input_data.dxf_composition.fixtures if fixture.room_id == source_id
        }
        actual = {
            _xdata(entity)["fixture_id"]: entity
            for entity in sanitary.modelspace().query("CIRCLE")
            if _xdata(entity).get("cad_sheet_id") == detail["sheet_id"]
            and _xdata(entity).get("fixture_id")
        }
        assert actual.keys() == expected.keys()
        for fixture_id, entity in actual.items():
            assert (entity.dxf.center.x, entity.dxf.center.y) == pytest.approx(
                expected[fixture_id], abs=1.0
            ), "Wet-room details must retain the same WCS as their parent plan"
        viewport = next(vp for vp in sanitary.layout(detail["sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0)
        layout = sanitary.layout(detail["sheet_id"])
        assert layout.dxf.plot_origin_x_offset == pytest.approx(-layout.dxf.left_margin)
        assert layout.dxf.plot_origin_y_offset == pytest.approx(-layout.dxf.bottom_margin)
        assert (
            layout.dxf.top_margin, layout.dxf.right_margin,
            layout.dxf.bottom_margin, layout.dxf.left_margin,
        ) == pytest.approx((10.0, 10.0, 10.0, 10.0))
        crop = tuple(float(value) for value in _xdata(viewport)["viewport_crop_bounds_mm"].split(","))
        room = next(entity for entity in sanitary.modelspace().query("LWPOLYLINE")
                    if _xdata(entity).get("cad_sheet_id") == detail["sheet_id"]
                    and _xdata(entity).get("source_layer") == "A-ROOM"
                    and _xdata(entity).get("room_id") == source_id)
        assert all(crop[0] <= x <= crop[2] and crop[1] <= y <= crop[3]
                   for x, y in room.get_points("xy"))

    north_stems = [
        entity
        for layout in sanitary.layouts if layout.name != "Model"
        for entity in layout.query("LINE")
        if _xdata(entity).get("north_component") == "stem"
    ]
    assert not [entity for entity in sanitary.modelspace()
                if _has_xdata_marker(entity, "WCS_NORTH")]
    sanitary_plan_sheets = {
        row["sheet_id"]
        for file_contract in package_contract["files"]
        if file_contract["file_name"] == "P-SANITARY.dxf"
        for row in file_contract["sheets"]
        if row["model_kind"]
        in {"sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}
    }
    assert {_xdata(entity)["cad_sheet_id"] for entity in north_stems} == (
        sanitary_plan_sheets
    )
    assert len(north_stems) == len(sanitary_plan_sheets)
    for stem in north_stems:
        viewport = next(vp for vp in sanitary.layout(_xdata(stem)["cad_sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1)
        twist = math.radians(float(viewport.dxf.view_twist_angle))
        dx, dy = stem.dxf.end.x - stem.dxf.start.x, stem.dxf.end.y - stem.dxf.start.y
        # Undo paper-space twist; the printed vector must still be true north.
        assert dx * math.cos(twist) + dy * math.sin(twist) == pytest.approx(0, abs=1e-6)
        assert -dx * math.sin(twist) + dy * math.cos(twist) > 0
    for detail in detail_sheets:
        viewport = next(vp for vp in sanitary.layout(detail["sheet_id"]).query("VIEWPORT")
                        if int(vp.dxf.id) > 1 and int(vp.dxf.status) > 0)
        stem = next(entity for entity in north_stems if _xdata(entity)["cad_sheet_id"] == detail["sheet_id"])
        center, width, height = viewport.dxf.center, viewport.dxf.width, viewport.dxf.height
        assert all(center.x - width / 2 <= point.x <= center.x + width / 2
                   and center.y - height / 2 <= point.y <= center.y + height / 2
                   for point in (stem.dxf.start, stem.dxf.end)), "Detail north must be visible on paper"

    tampered_bundle = dict(bundle)
    tampered_manifest = deepcopy(manifest)
    tags = [
        (
            tag.code,
            "wcs_rotation_deg=0"
            if str(tag.value).startswith("wcs_rotation_deg=")
            else tag.value,
        )
        for tag in fixture_entity.get_xdata("SCAFFOLD")
    ]
    fixture_entity.set_xdata("SCAFFOLD", tags)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(
        row
        for row in tampered_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(
        tampered_manifest,
        tampered_bundle,
    )
    assert tampered_report["verdict"] == "FAIL"
    assert any(
        "declared WCS rotation" in error
        for error in tampered_report["errors"]
    )

    # A correct plan copy must not hide a displaced detail copy of the fixture.
    sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
    detail_fixture = next(entity for entity in sanitary.modelspace().query("CIRCLE")
                          if _xdata(entity).get("cad_sheet_id") == detail_sheets[0]["sheet_id"]
                          and _xdata(entity).get("fixture_id"))
    detail_fixture.translate(25.0, 0.0, 0.0)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(row for row in tampered_manifest["cad_package_contract"]["discipline_files"]
         if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(tampered_manifest, tampered_bundle)
    assert tampered_report["verdict"] == "FAIL"
    assert any("fixture positions differ" in error for error in tampered_report["errors"])

    sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
    room = next(entity for entity in sanitary.modelspace().query("LWPOLYLINE")
                if _xdata(entity).get("cad_sheet_id") == detail_sheets[0]["sheet_id"]
                and _xdata(entity).get("source_layer") == "A-ROOM")
    room.translate(25.0, 0.0, 0.0)
    stream = io.StringIO()
    sanitary.write(stream)
    tampered_bytes = stream.getvalue().encode("utf-8")
    tampered_bundle["P-SANITARY.dxf"] = tampered_bytes
    next(row for row in tampered_manifest["cad_package_contract"]["discipline_files"]
         if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(tampered_bytes).hexdigest()
    tampered_report = build_discipline_cad_truth_report(tampered_manifest, tampered_bundle)
    assert tampered_report["verdict"] == "FAIL"
    assert any("detail architectural context differs" in error for error in tampered_report["errors"])


@pytest.mark.asyncio
async def test_site_annotations_follow_final_rotated_viewport_scale() -> None:
    spec = _scenario_spec(
        floors=2,
        bedrooms=4,
        bathrooms=3,
        phases=3,
        solar_intent="ready",
        layout_variant="wet_core_right",
    )
    spec["orientation"] = "east"
    generated = await DXFGenerator().generate(await _input_from_spec(spec))

    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        architecture = ezdxf.read(
            io.StringIO(package.read("A-ARCH.dxf").decode("utf-8"))
        )

    architecture_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row
        for row in architecture_contract["sheets"]
        if row["sheet_id"] == "A-101"
    )
    scale = int(site_contract["viewport_scale"].split(":", 1)[1])
    # The smaller title/information band makes 1:100 fit after the final WCS
    # rotation. It is more legible than the former 1:150 fallback; retain the
    # meaningful contract: a supported scale with 2.5 mm plotted text.
    assert scale in {100, 150, 200, 250, 500}
    site_text_entities = [
        entity
        for entity in architecture.modelspace()
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "A-101"
    ]
    assert site_text_entities
    assert min(
        float(
            entity.dxf.get(
                "char_height" if entity.dxftype() == "MTEXT" else "height",
                0.0,
            )
        )
        / scale
        for entity in site_text_entities
    ) >= 2.5
    assert all(
        not (95.0 < (float(entity.dxf.get("rotation", 0.0)) % 360.0) < 275.0)
        for entity in site_text_entities
    )


@pytest.mark.asyncio
async def test_site_annotation_lanes_separate_multiple_frontages_and_services() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    site = input_data.dxf_composition.site_boundary
    assert site is not None
    site.road_frontages = [
        {
            "road_id": "edge-0-1",
            "start_vertex_index": 0,
            "end_vertex_index": 1,
            "road_name": "ROAD FRONTAGE",
            "road_width_m": None,
            "source_status": "needs_data",
        },
        {
            "road_id": "edge-1-2",
            "start_vertex_index": 1,
            "end_vertex_index": 2,
            "road_name": "ROAD FRONTAGE",
            "road_width_m": None,
            "source_status": "needs_data",
        },
    ]
    site.utility_connections = [
        {
            "feature_id": "utility-water-candidate",
            "feature_type": "water_service_candidate",
            "label": "PRELIMINARY WATER CONNECTION",
            "x_mm": 1_953.0,
            "y_mm": 80.0,
            "source_status": "derived_preliminary",
        },
        {
            "feature_id": "utility-electrical-candidate",
            "feature_type": "electrical_service_candidate",
            "label": "PRELIMINARY ELECTRICAL CONNECTION",
            "x_mm": 10_038.0,
            "y_mm": 80.0,
            "source_status": "derived_preliminary",
        },
    ]

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        architecture = ezdxf.read(
            io.StringIO(package.read("A-ARCH.dxf").decode("utf-8"))
        )
    architecture_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "A-ARCH.dxf"
    )
    site_contract = next(
        row
        for row in architecture_contract["sheets"]
        if row["sheet_id"] == "A-101"
    )

    metrics = _model_metrics(architecture, site_contract)
    assert metrics["collision_pair_count"] == 0, metrics["collision_examples"]
    assert metrics["text_zone_overflow_count"] == 0


@pytest.mark.asyncio
async def test_structural_preliminary_plan_exposes_source_limits_on_the_sheet() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    source_footings = [
        {
            "id": f"65000000-0000-0000-0000-{index:012d}",
            "column_id": f"66000000-0000-0000-0000-{index:012d}",
            "footing_type": "isolated",
            "x_mm": x_mm,
            "y_mm": y_mm,
            "width_mm": 1_200.0,
            "length_mm": 1_200.0,
            "depth_mm": 300.0,
            "source_status": "preliminary",
        }
        for index, (x_mm, y_mm) in enumerate(
            (
                (-600.0, -600.0),
                (9_400.0, -600.0),
                (-600.0, 8_400.0),
                (9_400.0, 8_400.0),
            ),
            start=1,
        )
    ]
    input_data.dxf_composition.footings = DXFFootingInput(footings=source_footings)
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        manifest = json.loads(package.read("manifest.json"))
        structural = ezdxf.read(
            io.StringIO(
                package.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8")
            )
        )
    structural_contract = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "S-STRUCTURAL-PRELIM.dxf"
    )
    foundation_contract = next(
        row
        for row in structural_contract["sheets"]
        if row["sheet_id"] == "S-101"
    )
    visible_notes = [
        entity.dxf.text
        for entity in structural.modelspace().query("TEXT")
        if _xdata(entity).get("cad_sheet_id") == "S-101"
    ]

    assert any("PRELIMINARY" in value for value in visible_notes)
    assert any("NEEDS ENGINEER INPUT" in value for value in visible_notes)
    metrics = _model_metrics(structural, foundation_contract)
    assert metrics["text_count"] >= 2
    assert metrics["editable_entity_count"] >= 5

    footing_labels = {
        _xdata(entity)["footing_id"]: entity.dxf.text
        for entity in structural.modelspace().query("TEXT")
        if _has_xdata_marker(entity, "STRUCTURAL_FOOTING_LABEL")
    }
    reversed_input = await _input_from_spec(_three_phase_spec())
    reversed_input.dxf_composition.footings = DXFFootingInput(
        footings=list(reversed(source_footings))
    )
    reversed_generated = await DXFGenerator().generate(reversed_input)
    with zipfile.ZipFile(io.BytesIO(reversed_generated.content)) as package:
        reversed_structural = ezdxf.read(
            io.StringIO(
                package.read("S-STRUCTURAL-PRELIM.dxf").decode("utf-8")
            )
        )
    reversed_labels = {
        _xdata(entity)["footing_id"]: entity.dxf.text
        for entity in reversed_structural.modelspace().query("TEXT")
        if _has_xdata_marker(entity, "STRUCTURAL_FOOTING_LABEL")
    }
    assert reversed_labels == footing_labels


@pytest.mark.asyncio
async def test_discipline_truth_gate_rejects_false_scale_with_valid_source_and_hash() -> (
    None
):
    generated = await DXFGenerator().generate(
        await _input_from_spec(_three_phase_spec())
    )
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        bundle = {name: package.read(name) for name in package.namelist()}
    manifest = json.loads(bundle["manifest.json"])
    baseline = build_discipline_cad_truth_report(manifest, bundle)
    assert baseline["verdict"] == "PASS", baseline["errors"]

    for mutation, failed_check in (
        ("viewport", "viewport_physical_scale"),
        ("title", "viewport_physical_scale"),
        ("nts_disguise", "viewport_physical_scale"),
        ("plot", "paper_plot_scale"),
        ("standard_plot", "paper_plot_scale"),
        ("bar_geometry", "scale_bar_metrology"),
        ("bar_label", "scale_bar_metrology"),
        ("source_policy", "viewport_physical_scale"),
    ):
        file_name, sheet_id = (
            ("P-SANITARY.dxf", "P-701")
            if mutation == "source_policy"
            else ("A-ARCH.dxf", "A-201")
        )
        document = ezdxf.read(io.StringIO(bundle[file_name].decode("utf-8")))
        layout = document.layout(sheet_id)
        changed_manifest = deepcopy(manifest)
        file_row = next(
            row
            for row in changed_manifest["cad_package_contract"]["discipline_files"]
            if row["file_name"] == file_name
        )
        if mutation == "viewport":
            viewport = next(vp for vp in layout.query("VIEWPORT") if vp.dxf.id > 1)
            viewport.dxf.view_height *= 2.0
        elif mutation in {"title", "nts_disguise"}:
            title = next(iter(layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]')))
            title.get_attrib("SCALE").dxf.text = (
                "NTS" if mutation == "nts_disguise" else "1:999"
            )
            if mutation == "nts_disguise":
                next(row for row in file_row["sheets"] if row["sheet_id"] == "A-201")[
                    "display_scale"
                ] = "NTS"
        elif mutation == "plot":
            layout.dxf.scale_numerator = 2.0
        elif mutation == "standard_plot":
            layout.use_standard_scale(True)
            layout.dxf.standard_scale_type = (
                0  # Scale to fit, despite custom 1:1 fields.
            )
        elif mutation == "bar_geometry":
            for segment in layout.query('LWPOLYLINE[layer=="X-SCBAR"]'):
                segment.set_points(
                    [(10.0 + (x - 10.0) * 2.0, y) for x, y in segment.get_points("xy")]
                )
        elif mutation == "source_policy":
            viewport = next(vp for vp in layout.query("VIEWPORT") if vp.dxf.id > 1)
            assert viewport.dxf.view_height / viewport.dxf.height == pytest.approx(25.0)
            viewport.dxf.view_height = viewport.dxf.height * 100.0
            title = next(iter(layout.query('INSERT[name=="SCAFFOLD-TITLEBLOCK"]')))
            title.get_attrib("SCALE").dxf.text = "1:100"
            summary = next(row for row in file_row["sheets"] if row["sheet_id"] == sheet_id)
            summary["display_scale"] = summary["viewport_scale"] = "1:100"
            for segment in layout.query('LWPOLYLINE[layer=="X-SCBAR"]'):
                segment.set_points(
                    [(10.0 + (x - 10.0) / 4.0, y) for x, y in segment.get_points("xy")]
                )
            next(iter(layout.query('TEXT[layer=="X-SCBAR"]'))).dxf.text = (
                "0 1 2 3 4 5 m SCALE 1:100"
            )
        else:
            next(
                iter(layout.query('TEXT[layer=="X-SCBAR"]'))
            ).dxf.text = "0 1 2 3 4 5 m SCALE 1:999"
        stream = io.StringIO()
        document.write(stream)
        changed_bundle = {**bundle, file_name: stream.getvalue().encode("utf-8")}
        file_row["sha256"] = hashlib.sha256(changed_bundle[file_name]).hexdigest()
        report = build_discipline_cad_truth_report(changed_manifest, changed_bundle)
        assert report["verdict"] == "FAIL", mutation
        assert any(
            check["check"] == f"{file_name}:{sheet_id}:{failed_check}" and not check["pass"]
            for check in report["checks"]
        ), (mutation, report["errors"])
        if mutation == "source_policy":
            for check_name in ("paper_plot_scale", "scale_bar_metrology"):
                assert next(
                    check for check in report["checks"]
                    if check["check"] == f"{file_name}:{sheet_id}:{check_name}"
                )["pass"], report["errors"]


@pytest.mark.asyncio
async def test_discipline_truth_gate_reads_delivered_bytes_and_rejects_tampering() -> (
    None
):
    input_data = await _input_from_spec(_three_phase_spec())
    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as package:
        bundle = {name: package.read(name) for name in package.namelist()}
    manifest = json.loads(bundle["manifest.json"])

    report = build_discipline_cad_truth_report(manifest, bundle)
    assert report["verdict"] == "PASS", report["errors"]
    assert report["truth_score"] == 100.0
    assert {row["file_name"] for row in report["files"]} == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    }
    assert all(row["verdict"] == "PASS" for row in report["files"])

    drawing_set_proof = json.loads(bundle["proofs/drawing_set_model.json"])
    assert drawing_set_proof["lineage"] == {
        key: manifest[key]
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }

    for mutation in (
        "alias_text",
        "alias_metadata",
        "human_name",
        "gap_caption",
        "context_geometry",
    ):
        alias_bundle = dict(bundle)
        alias_manifest = deepcopy(manifest)
        sanitary = ezdxf.read(io.StringIO(bundle["P-SANITARY.dxf"].decode("utf-8")))
        if mutation == "context_geometry":
            context = next(entity for entity in sanitary.modelspace()
                           if _xdata(entity).get("cad_sheet_id") == "P-201"
                           and _xdata(entity).get("source_layer") == "A-FIXT"
                           and not _xdata(entity).get("presentation_fixture_type"))
            sanitary.modelspace().delete_entity(context)
        elif mutation == "gap_caption":
            label = next(entity for entity in sanitary.layout("P-201").query("TEXT")
                         if str(entity.dxf.text).startswith("GAPS:"))
            contract = json.loads(bundle["proofs/cad_package_contract.json"])
            sanitary_contract, = [row for row in contract["files"] if row["discipline"] == "sanitary"]
            overview, = [row for row in sanitary_contract["sheets"] if row["sheet_id"] == "P-201"]
            expected_codes = {"ARCH_DOOR_SOURCE_GAP", "SANITARY_FIXTURE_HOST_SOURCE_GAP",
                              "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
                              "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP"}
            assert len(overview["gap_codes"]) == 4 and set(overview["gap_codes"]) == expected_codes
            assert expected_codes <= {row["code"] for row in sanitary_contract["gaps"]}
            assert str(label.dxf.text) == "GAPS: 4 - SEE ASSUMPTIONS PDF"
            label.dxf.text = "GAPS: NONE DECLARED"
        else:
            role = "name" if mutation == "human_name" else "reference"
            label = next(
                entity for entity in sanitary.layout("P-201").query("TEXT")
                if _xdata(entity).get("fixture_id")
                and _xdata(entity).get("display_id")
                and _xdata(entity).get("callout_label_role") == role
            )
            label.dxf.text = "Wrong fixture name" if mutation == "human_name" else "L01-LAV-99"
        if mutation == "alias_metadata":
            label.set_xdata("SCAFFOLD", [
                (tag.code, "display_id=L01-LAV-99" if str(tag.value).startswith("display_id=") else tag.value)
                for tag in label.get_xdata("SCAFFOLD")
            ])
        stream = io.StringIO()
        sanitary.write(stream)
        alias_bundle["P-SANITARY.dxf"] = stream.getvalue().encode("utf-8")
        next(row for row in alias_manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(alias_bundle["P-SANITARY.dxf"]).hexdigest()
        alias_report = build_discipline_cad_truth_report(alias_manifest, alias_bundle)
        assert alias_report["verdict"] == "FAIL"
        expected_error = {
            "gap_caption": "gap note",
            "context_geometry": "architectural context",
            "human_name": "fixture name",
        }.get(mutation, "printed reference")
        assert any(expected_error in error for error in alias_report["errors"])
        if mutation == "gap_caption":
            failed = [row["check"] for row in alias_report["checks"] if not row["pass"]]
            assert failed == ["P-SANITARY.dxf:P-201:visible_source_gaps"], alias_report["errors"]

    missing_support_bundle = dict(bundle)
    missing_support_bundle.pop("cross-artifact-trace.json")
    missing_support_report = build_discipline_cad_truth_report(
        manifest,
        missing_support_bundle,
    )
    assert missing_support_report["verdict"] == "FAIL"
    assert any(
        "support files" in error.lower()
        for error in missing_support_report["errors"]
    )

    ctb_bundle = dict(bundle)
    ctb_bundle["plot-styles/SCAFFOLD-MONO.ctb"] = b"not-a-native-ctb"
    ctb_report = build_discipline_cad_truth_report(manifest, ctb_bundle)
    assert ctb_report["verdict"] == "FAIL"
    assert any("dws/ctb" in error.lower() for error in ctb_report["errors"])

    riser_bundle = dict(bundle)
    riser_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(riser_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    riser_line = next(
        entity
        for entity in sanitary.modelspace().query("LINE")
        if _has_xdata_marker(entity, "SANITARY_RISER")
        and _xdata(entity).get("route_id")
    )
    sanitary.modelspace().delete_entity(riser_line)
    stream = io.StringIO()
    sanitary.write(stream)
    riser_bytes = stream.getvalue().encode("utf-8")
    riser_bundle["P-SANITARY.dxf"] = riser_bytes
    next(
        row
        for row in riser_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(riser_bytes).hexdigest()
    riser_report = build_discipline_cad_truth_report(riser_manifest, riser_bundle)
    assert riser_report["verdict"] == "FAIL"
    assert any("riser route coverage" in error.lower() for error in riser_report["errors"])

    hash_manifest = deepcopy(manifest)
    hash_manifest["cad_package_contract"]["discipline_files"][0]["sha256"] = "0" * 64
    hash_report = build_discipline_cad_truth_report(hash_manifest, bundle)
    assert hash_report["verdict"] == "FAIL"
    assert any("sha256" in error.lower() for error in hash_report["errors"])

    circuit_bundle = dict(bundle)
    circuit_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(circuit_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    circuit_entity = next(
        entity
        for entity in electrical.modelspace()
        if _xdata(entity).get("circuit_id")
    )
    circuit_tags = [
        (
            tag.code,
            "circuit_id=TAMPERED-CIRCUIT"
            if str(tag.value).startswith("circuit_id=")
            else tag.value,
        )
        for tag in circuit_entity.get_xdata("SCAFFOLD")
    ]
    circuit_entity.set_xdata("SCAFFOLD", circuit_tags)
    circuit_stream = io.StringIO()
    electrical.write(circuit_stream)
    circuit_bytes = circuit_stream.getvalue().encode("utf-8")
    circuit_bundle["E-ELECTRICAL.dxf"] = circuit_bytes
    next(
        row
        for row in circuit_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(circuit_bytes).hexdigest()
    circuit_report = build_discipline_cad_truth_report(
        circuit_manifest,
        circuit_bundle,
    )
    assert circuit_report["verdict"] == "FAIL"
    assert any("circuit" in error.lower() for error in circuit_report["errors"])

    breaker_bundle = dict(bundle)
    breaker_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(breaker_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    breaker_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype() == "INSERT"
        and _xdata(entity).get("breaker_a")
    )
    breaker_tags = [
        (
            tag.code,
            "breaker_a=999"
            if str(tag.value).startswith("breaker_a=")
            else tag.value,
        )
        for tag in breaker_entity.get_xdata("SCAFFOLD")
    ]
    breaker_entity.set_xdata("SCAFFOLD", breaker_tags)
    breaker_stream = io.StringIO()
    electrical.write(breaker_stream)
    breaker_bytes = breaker_stream.getvalue().encode("utf-8")
    breaker_bundle["E-ELECTRICAL.dxf"] = breaker_bytes
    next(
        row
        for row in breaker_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(breaker_bytes).hexdigest()
    breaker_report = build_discipline_cad_truth_report(
        breaker_manifest,
        breaker_bundle,
    )
    assert breaker_report["verdict"] == "FAIL"
    assert any("breaker_a" in error for error in breaker_report["errors"])

    slope_bundle = dict(bundle)
    slope_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(slope_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    slope_entity = next(
        entity
        for entity in sanitary.modelspace().query("LWPOLYLINE")
        if _xdata(entity).get("route_id")
        and _xdata(entity).get("slope_percent")
    )
    slope_tags = [
        (
            tag.code,
            "slope_percent=99"
            if str(tag.value).startswith("slope_percent=")
            else tag.value,
        )
        for tag in slope_entity.get_xdata("SCAFFOLD")
    ]
    slope_entity.set_xdata("SCAFFOLD", slope_tags)
    slope_stream = io.StringIO()
    sanitary.write(slope_stream)
    slope_bytes = slope_stream.getvalue().encode("utf-8")
    slope_bundle["P-SANITARY.dxf"] = slope_bytes
    next(
        row
        for row in slope_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(slope_bytes).hexdigest()
    slope_report = build_discipline_cad_truth_report(slope_manifest, slope_bundle)
    assert slope_report["verdict"] == "FAIL"
    assert any("slope_percent" in error for error in slope_report["errors"])

    crop_bundle = dict(bundle)
    crop_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(crop_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    wet_room_viewport = next(
        viewport
        for viewport in sanitary.layout("P-701").query("VIEWPORT")
        if int(viewport.dxf.id) > 1 and int(viewport.dxf.status) > 0
    )
    crop_tags = [
        (
            tag.code,
            "viewport_crop_mode=untrusted"
            if str(tag.value).startswith("viewport_crop_mode=")
            else tag.value,
        )
        for tag in wet_room_viewport.get_xdata("SCAFFOLD")
    ]
    wet_room_viewport.set_xdata("SCAFFOLD", crop_tags)
    crop_stream = io.StringIO()
    sanitary.write(crop_stream)
    crop_bytes = crop_stream.getvalue().encode("utf-8")
    crop_bundle["P-SANITARY.dxf"] = crop_bytes
    next(
        row
        for row in crop_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(crop_bytes).hexdigest()
    crop_report = build_discipline_cad_truth_report(crop_manifest, crop_bundle)
    assert crop_report["verdict"] == "FAIL"
    assert any("crop is not visible" in error.lower() for error in crop_report["errors"])

    annotation_bundle = dict(bundle)
    annotation_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(annotation_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    annotation_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("cad_sheet_id") == "E-201"
        and _xdata(entity).get("room_id")
    )
    annotation_entity.translate(10.0, 0.0, 0.0)
    annotation_stream = io.StringIO()
    electrical.write(annotation_stream)
    annotation_bytes = annotation_stream.getvalue().encode("utf-8")
    annotation_bundle["E-ELECTRICAL.dxf"] = annotation_bytes
    next(
        row
        for row in annotation_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(annotation_bytes).hexdigest()
    annotation_report = build_discipline_cad_truth_report(
        annotation_manifest,
        annotation_bundle,
    )
    assert annotation_report["verdict"] == "PASS", annotation_report["errors"]

    coordinate_bundle = dict(bundle)
    coordinate_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(coordinate_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    context_entity = next(
        entity
        for entity in electrical.modelspace()
        if entity.dxftype()
        in {"ARC", "CIRCLE", "ELLIPSE", "INSERT", "LINE", "LWPOLYLINE", "POLYLINE", "SPLINE"}
        and _xdata(entity).get("cad_sheet_id") == "E-201"
        and _xdata(entity).get("room_id")
    )
    context_entity.translate(10.0, 0.0, 0.0)
    coordinate_stream = io.StringIO()
    electrical.write(coordinate_stream)
    coordinate_bytes = coordinate_stream.getvalue().encode("utf-8")
    coordinate_bundle["E-ELECTRICAL.dxf"] = coordinate_bytes
    next(
        row
        for row in coordinate_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(coordinate_bytes).hexdigest()
    coordinate_report = build_discipline_cad_truth_report(
        coordinate_manifest,
        coordinate_bundle,
    )
    assert coordinate_report["verdict"] == "FAIL"
    assert any(
        "differs from a-arch" in error.lower()
        for error in coordinate_report["errors"]
    ), coordinate_report["errors"]

    layout_bundle = dict(bundle)
    layout_manifest = deepcopy(manifest)
    sanitary = ezdxf.read(
        io.StringIO(layout_bundle["P-SANITARY.dxf"].decode("utf-8"))
    )
    sanitary.layouts.delete("P-202")
    layout_stream = io.StringIO()
    sanitary.write(layout_stream)
    layout_bytes = layout_stream.getvalue().encode("utf-8")
    layout_bundle["P-SANITARY.dxf"] = layout_bytes
    next(
        row
        for row in layout_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )["sha256"] = hashlib.sha256(layout_bytes).hexdigest()
    layout_report = build_discipline_cad_truth_report(layout_manifest, layout_bundle)
    assert layout_report["verdict"] == "FAIL"
    assert any("P-202" in error for error in layout_report["errors"])

    visible_lineage_bundle = dict(bundle)
    visible_lineage_manifest = deepcopy(manifest)
    electrical = ezdxf.read(
        io.StringIO(visible_lineage_bundle["E-ELECTRICAL.dxf"].decode("utf-8"))
    )
    leaked_lineage = electrical.layout("E-201").add_text(
        "30000000-0000-0000-0000-000000000028",
        dxfattribs={"height": 2.5, "layer": "X-NOTE"},
    )
    leaked_lineage.set_placement((10.0, 10.0))
    lineage_stream = io.StringIO()
    electrical.write(lineage_stream)
    lineage_bytes = lineage_stream.getvalue().encode("utf-8")
    visible_lineage_bundle["E-ELECTRICAL.dxf"] = lineage_bytes
    next(
        row
        for row in visible_lineage_manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "E-ELECTRICAL.dxf"
    )["sha256"] = hashlib.sha256(lineage_bytes).hexdigest()
    visible_lineage_report = build_discipline_cad_truth_report(
        visible_lineage_manifest,
        visible_lineage_bundle,
    )
    assert visible_lineage_report["verdict"] == "FAIL"
    assert any(
        "raw uuid/hash lineage" in error.lower()
        for error in visible_lineage_report["errors"]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("solar_intent", "expected_solar_types", "ct_required"),
    [
        ("none", set(), False),
        ("none", set(), True),
        ("ready", {"future_connection"}, False),
        (
            "installed",
            {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
            False,
        ),
    ],
)
async def test_dxf_sld_uses_the_same_topology_symbols_and_connections(
    solar_intent: str,
    expected_solar_types: set[str],
    ct_required: bool,
) -> None:
    input_data = await _input_from_spec(
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent=solar_intent,
            layout_variant="wet_core_left",
        )
    )
    if ct_required:
        input_data.mep_design_basis["effective_rules"]["electrical"]["service_equipment"] = {
            "profile_id": "test-ct-service/1", "metering_type": "ct",
            "incoming_fuse_required": True, "phase_indicator_required": True,
            "main_breaker_type": "MCCB", "main_breaker_poles": 4,
        }
        input_data.dxf_composition = synchronize_dxf_composition_with_mep(input_data)
    topology, _panel = build_electrical_models(input_data)
    topology_payload = topology.to_payload()
    expected_devices = {
        device.device_id: device.semantic_type for device in topology.devices
    }
    expected_connections = {
        connection.connection_id for connection in topology.connections
    }
    assert {
        device.semantic_type
        for device in topology.devices
        if device.device_id.startswith("PV-")
    } == expected_solar_types

    composition = input_data.dxf_composition
    assert composition is not None
    mapped_solar = {
        str(device.topology_device_id): str(device.semantic_type)
        for device in composition.devices
        if device.topology_device_id
    }
    expected_solar_devices = {
        device_id: semantic_type
        for device_id, semantic_type in expected_devices.items()
        if device_id.startswith("PV-")
    }
    assert mapped_solar == expected_solar_devices

    generated = await DXFGenerator().generate(input_data)
    actual_devices: dict[str, tuple[str, str]] = {}
    actual_connections: set[str] = set()
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        scorecards = json.loads(bundle.read("proofs/drawing_sheet_scorecards.json"))
        package_bytes = {name: bundle.read(name) for name in bundle.namelist()}
        panel_registry = manifest["panel_schedule"]
        panel_content = package_bytes[panel_registry["proof"]]
        panel_proof = json.loads(panel_content)
        assert hashlib.sha256(panel_content).hexdigest() == panel_registry["sha256"]
        assert panel_proof == _panel.to_payload()
        load_export = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
        assert load_export.metadata["panel_schedule_model_hash"] == panel_registry["model_hash"]
        assert load_export.metadata["panel_basis"] == panel_proof["panel_basis"]
        assert load_export.metadata["panel_layout"] == panel_proof["panel_layout"]
        electrical_sheets = [
            sheet
            for floor in manifest["floors"]
            for sheet in floor["auxiliary_sheets"]
            if sheet["layout_name"] == "E-SLD"
        ]
        assert len(electrical_sheets) == 1
        legacy_document = ezdxf.read(
            io.StringIO(bundle.read("dxf/floor-1.dxf").decode("utf-8"))
        )
        legacy_layout = legacy_document.layout("E-SLD")
        legacy_viewport = next(
            viewport
            for viewport in legacy_layout.query("VIEWPORT")
            if int(viewport.dxf.get("status", 0)) > 0
            and str(viewport.dxf.get("layer", "")) == "X-VPORT"
        )
        legacy_entities = [
            entity
            for entity in legacy_document.modelspace()
            if _xdata(entity).get("sheet_layout") == "E-SLD"
        ]
        legacy_extents = bbox.extents(legacy_entities, fast=True)
        legacy_center = legacy_viewport.dxf.view_center_point
        legacy_half_height = float(legacy_viewport.dxf.view_height) / 2.0
        legacy_half_width = legacy_half_height * (
            float(legacy_viewport.dxf.width) / float(legacy_viewport.dxf.height)
        )
        assert legacy_extents.has_data
        assert float(legacy_extents.extmin.x) >= (
            float(legacy_center.x) - legacy_half_width - 1.0
        )
        assert float(legacy_extents.extmax.x) <= (
            float(legacy_center.x) + legacy_half_width + 1.0
        )
        assert float(legacy_extents.extmin.y) >= (
            float(legacy_center.y) - legacy_half_height - 1.0
        )
        assert float(legacy_extents.extmax.y) <= (
            float(legacy_center.y) + legacy_half_height + 1.0
        )
        discipline_contract = next(
            item
            for item in manifest["cad_package_contract"]["discipline_files"]
            if item["file_name"] == "E-ELECTRICAL.dxf"
        )
        discipline_document = ezdxf.read(
            io.StringIO(bundle.read("E-ELECTRICAL.dxf").decode("utf-8"))
        )
        for sheet in discipline_contract["sheets"]:
            if sheet["model_kind"] in {"lighting_rcp", "power_plan"}:
                metrics = _model_metrics(discipline_document, sheet)
                assert metrics["room_label_wall_clearance_violation_count"] == 0, (
                    sheet["sheet_id"], metrics["room_label_wall_clearance_examples"],
                )
            if sheet["model_kind"] == "lighting_rcp":
                assert_actual_annotation_crossing_contract(discipline_document, sheet, metrics)
                assert metrics["leader_overlap_count"] == 0, metrics
                assert metrics["rcp_device_annotation_error_count"] == 0, metrics
        room_truth = build_discipline_cad_truth_report(manifest, package_bytes)
        electrical_room_checks = [row for row in room_truth["checks"]
                                  if row["check"].startswith("E-ELECTRICAL.dxf:")
                                  and "_room_readable_bounds:" in row["check"]]
        assert electrical_room_checks and all(row["pass"] for row in electrical_room_checks), electrical_room_checks
        if solar_intent == "none" and not ct_required:
            # Mutate delivered ink, not the placement helper or a declared score.
            broken = ezdxf.read(io.StringIO(package_bytes["E-ELECTRICAL.dxf"].decode("utf-8")))
            room_name = next(entity for entity in broken.modelspace().query("MTEXT")
                             if _xdata(entity).get("cad_sheet_id") == "E-101"
                             and _xdata(entity).get("room_label_field") == "name"
                             and entity.plain_text() == "Kitchen")
            boundary = next(entity for entity in broken.modelspace().query("LWPOLYLINE")
                            if _xdata(entity).get("cad_sheet_id") == "E-101"
                            and _has_xdata_marker(entity, "RCP_ROOM")
                            and _xdata(entity).get("room_id") == _xdata(room_name)["room_id"])
            viewport = next(entity for entity in broken.layout("E-101").query("VIEWPORT") if entity.dxf.id > 1)
            scale = float(viewport.dxf.view_height / viewport.dxf.height)
            room_name.translate(bbox.extents([boundary]).extmin.x + .5 * scale
                                - bbox.extents([room_name]).extmin.x, 0, 0)
            output = io.StringIO()
            broken.write(output)
            changed_bundle = {**package_bytes, "E-ELECTRICAL.dxf": output.getvalue().encode("utf-8")}
            bad_truth = build_discipline_cad_truth_report(manifest, changed_bundle)
            assert any(row["check"] == "E-ELECTRICAL.dxf:rcp_room_readable_bounds:E-101"
                       and not row["pass"] for row in bad_truth["checks"]), bad_truth["errors"]

            broken = ezdxf.read(io.StringIO(package_bytes["E-ELECTRICAL.dxf"].decode("utf-8")))
            room_name = next(entity for entity in broken.modelspace().query("MTEXT")
                             if _xdata(entity).get("cad_sheet_id") == "E-201"
                             and _xdata(entity).get("room_label_field") == "name")
            wall = next(entity for entity in broken.modelspace().query("LINE")
                        if _xdata(entity).get("cad_sheet_id") == "E-201"
                        and entity.dxf.layer.startswith("A-WALL"))
            wall_mid = (wall.dxf.start + wall.dxf.end) / 2
            ink_mid = bbox.extents([room_name]).center
            room_name.translate(wall_mid.x - ink_mid.x, wall_mid.y - ink_mid.y, 0)
            power_contract = next(row for row in discipline_contract["sheets"] if row["sheet_id"] == "E-201")
            bad_metrics = _model_metrics(broken, power_contract)
            assert bad_metrics["room_label_wall_clearance_violation_count"] > 0, bad_metrics
        sld_contract = next(
            sheet for sheet in discipline_contract["sheets"]
            if sheet["sheet_id"] == "E-601"
        )
        for affected in ("E-000", "E-601", "E-602"):
            contract = next(sheet for sheet in discipline_contract["sheets"] if sheet["sheet_id"] == affected)
            if not ct_required:
                assert "ELECTRICAL_SERVICE_MAIN_BREAKER_TYPE_GAP" in contract["gap_codes"]
                assert "ELECTRICAL_SERVICE_MAIN_BREAKER_POLES_GAP" in contract["gap_codes"]
                if contract["sheet_id"] == "E-602":
                    assert "ELECTRICAL_PANEL_BUS_RATING_A_GAP" in contract["gap_codes"]
                    assert "ELECTRICAL_PANEL_USABLE_WAYS_GAP" in contract["gap_codes"]
                    assert "ELECTRICAL_PANEL_WAY_LAYOUT_GAP" in contract["gap_codes"]
                assert contract["source_status"] == "needs_engineer_input"
        sld_metrics = _model_metrics(discipline_document, sld_contract)
        assert sld_metrics["collision_pair_count"] == 0, sld_metrics.get(
            "collision_examples", sld_metrics,
        )
        sld_layout = discipline_document.layout("E-601")
        active_viewport = next(viewport for viewport in sld_layout.query("VIEWPORT")
                               if int(viewport.dxf.get("id", 0)) > 1)
        meter_insert = next(entity for entity in discipline_document.modelspace().query("INSERT")
                            if _xdata(entity).get("cad_sheet_id") == "E-601"
                            and _xdata(entity).get("topology_device_id") == "METER")
        meter_ring = next(iter(discipline_document.blocks.get(meter_insert.dxf.name).query("CIRCLE")))
        paper_ratio = float(active_viewport.dxf.height) / float(active_viewport.dxf.view_height)
        # Reviewer-owned drawing recipe: 8 mm meter ring, independently
        # measured from delivered primitives and viewport, not registry claims.
        assert 2 * float(meter_ring.dxf.radius) * float(meter_insert.dxf.xscale) * paper_ratio == pytest.approx(8.0, abs=0.05)
        assert float(meter_insert.dxf.xscale) == float(meter_insert.dxf.yscale)
        assert sld_metrics["sld_invalid_symbol_recipe_count"] == 0
        assert sld_metrics["sld_disconnected_connection_count"] == 0
        assert sld_metrics["sld_symbol_label_overlap_count"] == 0
        assert sld_metrics["sld_wire_label_collision_count"] == 0
        if solar_intent == "ready":
            for mutation in ("shrink_meter", "delete_meter_stub", "delete_breaker_trip", "move_breaker_trip", "caption_on_meter", "caption_on_wire"):
                changed_document = ezdxf.read(io.StringIO(package_bytes["E-ELECTRICAL.dxf"].decode("utf-8")))
                meter = next(entity for entity in changed_document.modelspace().query("INSERT")
                             if _xdata(entity).get("cad_sheet_id") == "E-601"
                             and _xdata(entity).get("topology_device_id") == "METER")
                if mutation == "shrink_meter":
                    meter.dxf.xscale *= 0.5
                    meter.dxf.yscale *= 0.5
                elif mutation == "delete_meter_stub":
                    block = changed_document.blocks.get(meter.dxf.name)
                    block.delete_entity(next(iter(block.query("LINE"))))
                elif mutation in {"delete_breaker_trip", "move_breaker_trip"}:
                    main = next(entity for entity in changed_document.modelspace().query("INSERT")
                                if _xdata(entity).get("cad_sheet_id") == "E-601"
                                and _xdata(entity).get("topology_device_id") == "MAIN-BREAKER")
                    block = changed_document.blocks.get(main.dxf.name)
                    trip = list(block.query("LINE"))[-2]
                    if mutation == "delete_breaker_trip":
                        block.delete_entity(trip)
                    else:
                        trip.dxf.start = (float(trip.dxf.start.x) + 150.0, float(trip.dxf.start.y), 0.0)
                        trip.dxf.end = (float(trip.dxf.end.x) + 150.0, float(trip.dxf.end.y), 0.0)
                else:
                    caption = next(entity for entity in changed_document.modelspace().query("MTEXT")
                                   if _xdata(entity).get("cad_sheet_id") == "E-601"
                                   and _xdata(entity).get("topology_device_id") == "METER")
                    if mutation == "caption_on_meter":
                        caption.set_location((float(meter.dxf.insert.x), float(meter.dxf.insert.y)))
                    else:
                        incoming = next(entity for entity in changed_document.modelspace().query("LWPOLYLINE")
                                        if _xdata(entity).get("cad_sheet_id") == "E-601"
                                        and _xdata(entity).get("from_device_id") == "UTILITY"
                                        and _xdata(entity).get("to_device_id") == "METER")
                        points = list(incoming.get_points("xy"))
                        caption.set_location((float(points[0][0]) - 1 / paper_ratio,
                                              (float(points[0][1]) + float(points[-1][1])) / 2 + 2 / paper_ratio))
                mutated_metrics = _model_metrics(changed_document, sld_contract)
                if mutation == "caption_on_wire":
                    assert mutated_metrics["sld_wire_label_collision_count"] > 0
                elif mutation == "caption_on_meter":
                    assert mutated_metrics["sld_symbol_label_overlap_count"] > 0
                else:
                    assert mutated_metrics["sld_invalid_symbol_recipe_count"] > 0, mutation
                if mutation == "shrink_meter":
                    assert mutated_metrics["sld_disconnected_connection_count"] > 0
        assert not list(sld_layout.query('*[layer=="X-SCBAR"]'))
        assert any(
            "SCALE NTS" in str(entity.dxf.get("text", ""))
            for entity in sld_layout.query("TEXT")
        )
        for name in bundle.namelist():
            if not name.endswith(".dxf"):
                continue
            document = ezdxf.read(io.StringIO(bundle.read(name).decode("utf-8")))
            for entity in document.modelspace():
                data = _xdata(entity)
                topology_device_id = data.get("topology_device_id")
                if topology_device_id and entity.dxftype() == "INSERT":
                    actual_devices[topology_device_id] = (
                        str(data.get("semantic_type") or ""),
                        str(entity.dxf.name),
                    )
                connection_id = data.get("connection_id")
                if connection_id:
                    actual_connections.add(connection_id)

    assert set(actual_devices) == set(expected_devices)
    assert {
        device_id: semantic_type
        for device_id, (semantic_type, _block_name) in actual_devices.items()
    } == expected_devices
    assert all(block_name.startswith("SCAFFOLD-E-") for _, block_name in actual_devices.values())
    assert actual_connections == expected_connections
    assert all(
        _xdata_source_hash == str(topology_payload["model_hash"])
        for _xdata_source_hash in {
            str(device.source_ref.get("source_model_hash") or "")
            for device in composition.devices
            if device.topology_device_id
        }
    )
    electrical_score = next(
        score
        for score in scorecards["scorecards"]
        if score["layout_name"] == "E-SLD"
    )
    assert electrical_score["score"] >= 80.0
    # Device/connection parity is not source completeness: these fixtures have
    # no panel capacity or physical way map, even when CT/main poles are known.
    assert electrical_score["local_verdict"] == "FAIL", electrical_score
    assert topology.source_status == "needs_data"
    assert "unresolved_source_status:needs_data" in electrical_score["hard_failures"]
    for field in ("bus_rating_a", "usable_ways", "module_capacity"):
        source = topology_payload["panel_basis"][field]
        assert source["value"] is None and source["source_status"] == "needs_data"
        assert f"electrical_source_unresolved:panel_basis.{field}" in electrical_score["hard_failures"]
    assert "electrical_source_unresolved:panel_layout" in electrical_score["hard_failures"]
    unresolved_main = "electrical_source_unresolved:service_equipment.main_breaker_poles"
    assert (unresolved_main in electrical_score["hard_failures"]) is (not ct_required)
    assert ("CT" in expected_devices) is ct_required
    assert ("INCOMING-FUSE" in expected_devices) is ct_required
    assert ("PHASE-INDICATOR" in expected_devices) is ct_required

    if ct_required:
        from app.services.generators.drawing_sheet_scorecard import _score_sheet

        document = ezdxf.read(io.StringIO(package_bytes["dxf/floor-1.dxf"].decode("utf-8")))
        summary = next(row for row in manifest["floors"][0]["auxiliary_sheets"]
                       if row["layout_name"] == "E-SLD")
        forged = _score_sheet(document, {**summary, "source_status": "verified"}, topology_payload)
        assert forged["local_verdict"] == "FAIL", forged
        assert "electrical_source_unresolved:panel_basis.bus_rating_a" in forged["hard_failures"]
        for invalid_status in (None, {}, [], "invented_verified"):
            invalid = deepcopy(topology_payload)
            invalid["panel_basis"]["upstream_panel"]["source_status"] = invalid_status
            report = _score_sheet(document, summary, invalid)
            assert "electrical_source_unresolved:panel_basis.upstream_panel" in report["hard_failures"]
            invalid = deepcopy(topology_payload)
            invalid["panel_layout"]["source_status"] = invalid_status
            report = _score_sheet(document, summary, invalid)
            assert "electrical_source_unresolved:panel_layout" in report["hard_failures"]

    if solar_intent == "none":
        # Reuse this export and mutate delivered entities, not the placement
        # algorithm or the source model used to generate the drawing.
        tampered = ezdxf.read(io.StringIO(package_bytes["dxf/floor-1.dxf"].decode("utf-8")))
        if ct_required:
            target = next(entity for entity in tampered.modelspace().query("INSERT")
                          if _xdata(entity).get("topology_device_id") == "CT")
            tampered.modelspace().delete_entity(target)
        else:
            target = next(entity for entity in tampered.modelspace().query("INSERT")
                          if _xdata(entity).get("topology_device_id") == "METER")
            extra = target.copy()
            tampered.modelspace().add_entity(extra)
            extra.set_xdata("SCAFFOLD", [(1000, value) for value in (
                "E_SLD_CURRENT_TRANSFORMER", "sheet_layout=E-SLD",
                "topology_device_id=CT", "semantic_type=current_transformer",
            )])
        stream = io.StringIO()
        tampered.write(stream)
        changed = dict(package_bytes)
        changed["dxf/floor-1.dxf"] = stream.getvalue().encode("utf-8")
        report = build_auxiliary_sheet_scorecards(manifest, changed)
        sld_score = next(row for row in report["scorecards"] if row["layout_name"] == "E-SLD")
        assert "electrical_device_inventory_mismatch" in sld_score["hard_failures"]
        assert report["local_verdict"] == "FAIL"

        bad_manifest = deepcopy(manifest)
        bad_manifest["electrical_topology"]["sha256"] = "0" * 64
        hash_report = build_auxiliary_sheet_scorecards(bad_manifest, package_bytes)
        assert hash_report["local_verdict"] == "FAIL"
        assert any("topology proof hash mismatch" in error.lower() for error in hash_report["errors"])


@pytest.mark.asyncio
async def test_engineer_artifacts_share_exact_mep_trace() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    sld = await SLDGenerator().generate(input_data)
    load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
    pipe = await PipeLayoutGenerator().generate(input_data)
    dxf = await DXFGenerator().generate(input_data)
    fixture_schedule = await ScheduleGenerator("FIXTURE-SCHEDULE").generate(input_data)
    sld_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(sld.content)).pages)
    assert "รอวิศวกรระบุชนิดเมน" in sld_text
    assert "TYPE NEEDS ENGINEER INPUT" not in sld_text
    route_model = build_sanitary_route_model(input_data)
    expected_aliases = {fixture.fixture_id: fixture.display_id for fixture in route_model.fixtures}
    assert len(set(expected_aliases.values())) == len(expected_aliases)
    workbook = load_workbook(io.BytesIO(fixture_schedule.content), data_only=False)
    metadata = workbook["metadata"]
    assert metadata.sheet_state == "hidden"
    raw_map, = [row[1] for row in metadata.iter_rows(values_only=True) if row[0] == "fixture_ids_by_tag"]
    sources = json.loads(raw_map)
    assert sources == {tag: identity for identity, tag in expected_aliases.items()}
    visible = [(row[1], row[9]) for row in workbook.active.iter_rows(values_only=True)
               if isinstance(row[0], int) and len(row) >= 10]
    assert sorted(visible) == sorted((tag, tag) for tag in sources)
    assert {sources[tag]: ref for tag, ref in visible} == expected_aliases
    pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pipe.content)).pages)
    assert all(alias in pdf_text for alias in expected_aliases.values())
    schedule_text = " ".join(pdf_text.split())
    assert "Soil DN100 1:100" in schedule_text and "Drain DN50 1:50" in schedule_text
    assert "(Preliminary)" in pdf_text and "รอวิศวกรสุขาภิบาลยืนยัน" in pdf_text
    with zipfile.ZipFile(io.BytesIO(dxf.content)) as archive:
        sanitary_dxf = ezdxf.read(io.StringIO(archive.read("P-SANITARY.dxf").decode("utf-8")))
    dxf_aliases = {
        _xdata(entity)["fixture_id"]: entity.plain_text() if entity.dxftype() == "MTEXT" else str(entity.dxf.text)
        for layout in sanitary_dxf.layouts for entity in layout
        if entity.dxftype() in {"TEXT", "MTEXT"}
        and _xdata(entity).get("fixture_id") in expected_aliases
        and _xdata(entity).get("schedule_field") == "FIXTURE ID"
    }
    assert dxf_aliases == expected_aliases

    export_map = {
        "SLD": _export_for_parity(input_data, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
        "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "PASS", proof["errors"]
    assert proof["actual_source_completeness"] == {
        "electrical_pct": 100.0,
        "sanitary_pct": 100.0,
        "overall_pct": 100.0,
    }
    assert proof["proof_hash"]
    assert all(check["pass"] for check in proof["checks"])


@pytest.mark.asyncio
async def test_one_light_inventory_reaches_real_pdf_dxf_and_schedule_geometry(tmp_path: Path) -> None:
    spec = _one_phase_spec()
    spec["solar_intent"] = "none"
    spec["rooms"][0].update(type="bedroom", name="Bedroom", width=5.0, length=5.0)
    spec["rooms"][1].update(width=3.0, length=3.0)
    spec["electrical"]["lighting"] = {"watt_per_point": 18}
    source = await _input_from_spec(spec)
    assert source.dxf_composition is not None
    floor = source.dxf_composition.floors[0]
    room_rows = [{**deepcopy(room), "floor_id": floor.floor_id,
                  "source_spec_id": source.spec_id, "floor_source_spec_id": source.spec_id,
                  "boundary_points": [(x / 1000, y / 1000) for x, y in room["boundary_vertices"]]}
                 for room in floor.rooms]
    lights = [row for row in source.calc_results["electrical"]["circuits"] if row["type"] == "lighting"]
    assert len(lights) == 1 and lights[0]["quantity"] == 2
    assert lights[0]["power_w"] == 36
    assert lights[0]["connected_load_va"] == pytest.approx(36 / .85, abs=.01)
    assert lights[0]["source_ref"]["photometry_status"] == "NEEDS_ENGINEER_INPUT"
    assert lights[0]["engineer_review_required"] is True
    placement = build_electrical_placement_model(
        design_run_id=source.design_run_id, circuits=source.calc_results["electrical"]["circuits"],
        rooms=room_rows, source_model_hash=build_electrical_models(source)[0].to_payload()["model_hash"],
    )
    # Exercise the production row-to-DXF adapter without claiming DB persistence.
    rows = [SimpleNamespace(id=item.id, floor_id=floor.floor_id, circuit_id=None,
            device_type=item.device_type, mounting=item.mounting, x_m=item.x_m, y_m=item.y_m,
            z_m=None, label=item.label, room_id=item.room_id, status=item.source_status,
            properties={**item.properties, "circuit_id": item.circuit_key},
            host_wall_segment_id=None, mounting_height_m=None, catalog_ref=None)
            for item in placement.placements]
    adapted = _map_dxf_composition(
        SimpleNamespace(id=source.design_run_id, project_id=source.project_id,
                        spec_id=source.spec_id, input_snapshot=source.spec_json),
        SimpleNamespace(id=source.project_id), room_rows, {"electrical_device_placements": rows},
    )
    source = replace(source, dxf_composition=replace(source.dxf_composition, devices=adapted.devices),
                     geometry_data=GeometryData(room_boundary_vertices=[
                         RoomBoundary(x_m=x / 1000, y_m=y / 1000, vertex_order=order, room_id=str(room["id"]))
                         for room in floor.rooms for order, (x, y) in enumerate(room["boundary_vertices"])]))
    source = replace(source, dxf_composition=synchronize_dxf_composition_with_mep(source))
    generated = await DXFGenerator().generate(source)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as archive:
        document = ezdxf.read(io.StringIO(archive.read("E-ELECTRICAL.dxf").decode("utf-8")))
        package_contract = json.loads(archive.read("proofs/cad_package_contract.json"))
    expected_rooms = {str(room["id"]): 1 for room in floor.rooms}
    ceiling_violations = []
    if any(_has_xdata_marker(line, "RCP_ROOM")
           for line in document.modelspace().query("LINE")):
        ceiling_violations.append("DXF invents ceiling grid without a ceiling source")

    def assert_actual_light_shapes(drawing: Any) -> None:
        actual = {}
        for circle in drawing.modelspace().query("CIRCLE"):
            data = _xdata(circle)
            if data.get("sheet_layout") != "RCP-F1" or not _has_xdata_marker(circle, "RCP_LIGHT"):
                continue
            assert circle.dxf.radius > 0
            strokes = [line for line in drawing.modelspace().query("LINE")
                       if _xdata(line).get("device_id") == data["device_id"]
                       and _xdata(line).get("sheet_layout") == "RCP-F1"]
            assert len(strokes) == 2
            actual[data["room_id"]] = actual.get(data["room_id"], 0) + 1
        assert actual == expected_rooms

    assert_actual_light_shapes(document)

    expected_device_codes = {str(item.id): item.label for item in placement.placements
                             if item.device_type in {"light", "switch"}}

    def assert_actual_device_codes(drawing: Any) -> None:
        labels = [entity for entity in drawing.modelspace().query("TEXT MTEXT")
                  if _xdata(entity).get("sheet_layout") == "RCP-F1"
                  and any(_has_xdata_marker(entity, marker)
                          for marker in ("RCP_LIGHT", "RCP_SWITCH"))]
        actual = {}
        for entity in labels:
            device_id = _xdata(entity)["device_id"]
            primary = "Lighting fixture" if _has_xdata_marker(entity, "RCP_LIGHT") else "Switch"
            assert entity.plain_text().splitlines() == [primary, expected_device_codes[device_id]]
            assert device_id not in actual
            actual[device_id] = entity.plain_text().splitlines()
        external = [entity for entity in drawing.layout("E-101").query("TEXT MTEXT")
                    if entity.has_xdata("SCAFFOLD") and _has_xdata_marker(entity, "RCP_DEVICE_CALLOUT")]
        for device_id in {_xdata(entity)["device_id"] for entity in external}:
            fields = [entity for entity in external if _xdata(entity)["device_id"] == device_id]
            assert len(fields) == 2 and device_id not in actual
            values = {_xdata(entity)["device_label_field"]: entity.plain_text() for entity in fields}
            expected_primary = "Lighting fixture" if expected_device_codes[device_id].startswith("L-") else "Switch"
            assert values == {"name": expected_primary, "reference": expected_device_codes[device_id]}
            actual[device_id] = [values["name"], values["reference"]]
        assert set(actual) == set(expected_device_codes)
        assert len({tuple(lines) for lines in actual.values()}) == len(actual)
        rcp_contract = next(sheet for file in package_contract["files"]
                            for sheet in file["sheets"] if sheet["sheet_id"] == "E-101")
        metrics = _model_metrics(drawing, rcp_contract, expected_device_codes)
        assert metrics["rcp_device_annotation_error_count"] == 0, metrics["rcp_device_annotation_error_examples"]

    assert_actual_device_codes(document)
    label_victim = next(entity for entity in document.modelspace().query("TEXT MTEXT")
                        if _xdata(entity).get("sheet_layout") == "RCP-F1"
                        and _has_xdata_marker(entity, "RCP_LIGHT"))
    original_label = label_victim.text if label_victim.dxftype() == "MTEXT" else label_victim.dxf.text
    original_code = expected_device_codes[_xdata(label_victim)["device_id"]]
    wrong_label = "Lighting fixture\\P" + next(code for code in expected_device_codes.values()
                                               if code != original_code)
    if label_victim.dxftype() == "MTEXT":
        label_victim.text = wrong_label
    else:
        label_victim.dxf.text = wrong_label
    with pytest.raises(AssertionError):
        assert_actual_device_codes(document)
    if label_victim.dxftype() == "MTEXT":
        label_victim.text = original_label
    else:
        label_victim.dxf.text = original_label

    def assert_rcp_paper_notes(drawing: Any) -> None:
        layout = drawing.layout("E-101")
        viewport = next(entity for entity in layout.query("VIEWPORT")
                        if int(entity.dxf.id) > 1)
        bottom = float(viewport.dxf.center.y) - float(viewport.dxf.height) / 2
        top = float(viewport.dxf.center.y) + float(viewport.dxf.height) / 2
        note_markers = {"RCP_NOTE", "RCP_LEGEND", "RCP_MATERIAL_SCHEDULE"}
        paper_rows = [entity for entity in layout.query("TEXT MTEXT")
                      if any(_has_xdata_marker(entity, marker) for marker in note_markers)]
        assert len(paper_rows) == 7, "All two source notes and five source legend rows must survive"
        assert not any(any(_has_xdata_marker(entity, marker) for marker in note_markers)
                       for entity in drawing.modelspace().query("TEXT MTEXT")), "RCP sheet notes must not shrink the model viewport"
        for entity in paper_rows:
            bounds = bbox.extents([entity])
            assert float(entity.dxf.char_height if entity.dxftype() == "MTEXT" else entity.dxf.height) >= 2.5
            assert bounds.extmin.x >= 10 and bounds.extmax.x <= 410
            if _has_xdata_marker(entity, "RCP_NOTE"):
                assert top + 1 <= bounds.extmin.y < bounds.extmax.y <= top + 16
            else:
                assert bottom - 32 <= bounds.extmin.y < bounds.extmax.y <= bottom - 1
        assert any("CEILING FINISH / GRID NOT SPECIFIED" in entity.plain_text()
                   for entity in paper_rows)
        assert any(entity.plain_text() == "LIGHT FIXTURES: 2" for entity in paper_rows)
        assert float(viewport.dxf.view_height) / float(viewport.dxf.height) == pytest.approx(50)

    assert_rcp_paper_notes(document)
    paper_victim = next(entity for entity in document.layout("E-101").query("TEXT MTEXT")
                        if _has_xdata_marker(entity, "RCP_NOTE"))
    original_position = paper_victim.dxf.insert
    paper_victim.dxf.insert = (200, 170, 0)
    with pytest.raises(AssertionError):
        assert_rcp_paper_notes(document)
    paper_victim.dxf.insert = original_position
    room_text = [entity for entity in document.modelspace().query("TEXT MTEXT")
                 if _has_xdata_marker(entity, "RCP_ROOM")]
    room_text_bounds = [bbox.extents([entity]) for entity in room_text]
    switch_bounds = [bbox.extents([entity]) for entity in document.modelspace().query("CIRCLE")
                     if _has_xdata_marker(entity, "RCP_SWITCH")]
    assert len(room_text_bounds) == 4 and len(switch_bounds) == 2
    assert {(str(_xdata(entity)["room_id"]), _xdata(entity)["room_label_field"])
            for entity in room_text} == {(room_id, field) for room_id in expected_rooms
                                        for field in ("name", "ceiling")}
    for entity in room_text:
        field = _xdata(entity)["room_label_field"]
        assert entity.dxf.char_height / 50 >= (3.5 if field == "name" else 2.5)
        if field == "ceiling":
            assert entity.plain_text() == "CLG VERIFY"
    switch_clearance_bounds = [bbox.extents([entity]) for entity in document.modelspace().query("CIRCLE")
                               if _has_xdata_marker(entity, "RCP_SWITCH")]
    for bounds in switch_clearance_bounds:
        bounds.grow(50)
    assert not any(first.has_intersection(second) for first in room_text_bounds
                   for second in switch_clearance_bounds), "RCP room text must clear device symbols by 1 mm on paper"
    room_boundaries = {_xdata(entity)["room_id"]: bbox.extents([entity])
                       for entity in document.modelspace().query("LWPOLYLINE")
                       if _has_xdata_marker(entity, "RCP_ROOM")}
    for entity, bounds in zip(room_text, room_text_bounds):
        boundary = room_boundaries[_xdata(entity)["room_id"]]
        assert boundary.extmin.x + 50 <= bounds.extmin.x
        assert boundary.extmin.y + 50 <= bounds.extmin.y
        assert bounds.extmax.x <= boundary.extmax.x - 50
        assert bounds.extmax.y <= boundary.extmax.y - 50
    assert not any(first.has_intersection(second) for first in room_text_bounds
                       for second in switch_bounds), "Actual RCP room text overlaps a switch symbol"
    victim = next(entity for entity in document.modelspace().query("CIRCLE")
                  if _xdata(entity).get("sheet_layout") == "RCP-F1"
                  and _has_xdata_marker(entity, "RCP_LIGHT"))
    document.modelspace().delete_entity(victim)
    with pytest.raises(AssertionError):
        assert_actual_light_shapes(document)

    pdf = await LightingRCPGenerator().generate(source)
    with fitz.open(stream=pdf.content, filetype="pdf") as plotted:
        circles = [path for page in plotted for path in page.get_drawings()
                   if path["fill"] == pytest.approx((241/255, 245/255, 249/255), abs=.001)
                   and path["color"] == pytest.approx((30/255, 36/255, 44/255), abs=.001)
                   and path["rect"].width == pytest.approx(6 * 72 / 25.4, abs=.01)
                   and path["rect"].height == pytest.approx(6 * 72 / 25.4, abs=.01)
                   and len([item for item in path["items"] if item[0] == "c"]) == 4]
        assert len(circles) == 2, "Count actual plotted circles, not generator fixture_count metadata"
        outlines = [path["rect"] for page in plotted for path in page.get_drawings()
                    if path["type"] == "s" and path["color"] == pytest.approx((.2, .2, .2), abs=.001)]
        measured_rooms = sorted((round(rect.width * 25.4 / 72, 6),
                                 round(rect.height * 25.4 / 72, 6)) for rect in outlines)
        assert len(measured_rooms) == 2
        for measured, expected in zip(measured_rooms, [(60.0, 60.0), (100.0, 100.0)]):
            assert measured == pytest.approx(expected, rel=0, abs=.0001), "1:50 must be measured from room vectors"
        if any(path["color"] == pytest.approx((.75, .75, .75), abs=.001)
               and path["type"] == "s" and path["dashes"] != "[] 0"
               for page in plotted for path in page.get_drawings()):
            ceiling_violations.append("PDF invents ceiling grid without a ceiling source")
        pdf_text = "\n".join(page.get_text() for page in plotted)
        for code in expected_device_codes.values():
            assert pdf_text.splitlines().count(code) == 1, "Each source device code must be visible exactly once"
        status_spans = [span for page in plotted for block in page.get_text("dict")["blocks"]
                        if "lines" in block for line in block["lines"] for span in line["spans"]
                        if "รอข้อมูลเพิ่มเติม" in span["text"]]
        assert len(status_spans) == 1
        assert "ห้ามใช้ก่อสร้าง" in "".join(pdf_text.split())
        assert status_spans[0]["bbox"][3] < plotted[0].rect.height - 10 * 72 / 25.4
    assert not ceiling_violations, ceiling_violations
    assert "CEILING FINISH / GRID NOT SPECIFIED" in pdf_text
    assert "SCALE 1:50" in pdf_text
    assert any("CEILING FINISH / GRID NOT SPECIFIED" in entity.plain_text()
               for entity in document.layout("E-101").query("TEXT MTEXT"))
    electrical_file = next(row for row in package_contract["files"]
                           if row["file_name"] == "E-ELECTRICAL.dxf")
    rcp_sheet = next(row for row in electrical_file["sheets"] if row["sheet_id"] == "E-101")
    assert "CEILING_FINISH_SOURCE_GAP" in rcp_sheet["gap_codes"]
    assert rcp_sheet["source_status"] == "needs_engineer_input"
    schedule = await ScheduleGenerator("LOAD-SCHEDULE").generate(source)
    workbook = load_workbook(io.BytesIO(schedule.content), data_only=False)
    actual_va = {row[0]: row[4] for row in workbook["PER-ROOM-LOAD"].iter_rows(min_row=4, values_only=True)}
    assert actual_va[lights[0]["circuit_id"]] == lights[0]["connected_load_va"]
    panel_text = "\n".join(entity.plain_text() for entity in document.modelspace().query("MTEXT")
                           if _xdata(entity).get("schedule_field") == "protective_detail"
                           and _xdata(entity).get("circuit_id") == lights[0]["circuit_id"])
    assert f"Connected {lights[0]['connected_load_va']} VA" in panel_text
    assert "Lumen, optics, mounting and illumination: NEEDS ENGINEER INPUT" in panel_text
    assert "profile_default" not in panel_text and "derived_preliminary" not in panel_text
    assert any("รอวิศวกรระบุข้อมูลโคม การติดตั้ง และความส่องสว่าง" in str(cell.value).replace("\n", " ")
               for sheet in workbook for row in sheet for cell in row)
    sld = await SLDGenerator().generate(source)
    pipe = await PipeLayoutGenerator().generate(source)
    proof = build_engineer_package_parity({code: _export_for_parity(source, artifact, index)
        for index, (code, artifact) in enumerate([
            ("SLD", sld), ("LOAD-SCHEDULE", schedule), ("PIPE-LAYOUT", pipe), ("FLR-PLAN-DXF", generated)], 1)})
    assert proof["verdict"] == "PASS", proof["errors"]
    evidence = tmp_path / "input"
    evidence.mkdir()
    for filename, artifact in (("local-lighting.zip", generated), ("local-rcp.pdf", pdf),
                               ("local-load-schedule.xlsx", schedule), ("local-sld.pdf", sld)):
        (evidence / filename).write_bytes(artifact.content)
    (evidence / "package-index.json").write_text(json.dumps({"packages": [{
        "scope": "LOCAL_FIXTURE_ONLY", "scenario": "canonical", "package": "local-lighting.zip",
        "sha256": hashlib.sha256(generated.content).hexdigest(),
        "design_run_id": str(source.design_run_id), "export_id": str(source.export_id),
    }]}), encoding="utf-8")
    (evidence / "frozen-lighting-source.json").write_text(json.dumps({
        "scope": "LOCAL_FIXTURE_ONLY", "spec": spec, "rooms": room_rows,
        "lighting_circuits": lights, "expected_light_counts": expected_rooms,
        "source_placement_ids": [str(item.id) for item in placement.placements if item.device_type == "light"],
        "actual_pdf_circle_count": len(circles), "parity": proof,
        "actual_pdf_room_sizes_mm": measured_rooms, "actual_pdf_scale": 50,
        "photometry_status": "NEEDS_ENGINEER_INPUT", "db_persistence": "NOT_TESTED",
        "negative_control": "actual DXF light circle deletion rejected after original passes",
    }, indent=2, default=str), encoding="utf-8")


@pytest.mark.asyncio
async def test_electrical_completeness_rejects_missing_rendered_value() -> None:
    input_data = await _input_from_spec(_three_phase_spec())
    topology, panel = build_electrical_models(input_data)
    broken_topology_circuits = list(topology.circuits)
    broken_panel_circuits = list(panel.circuits)
    broken_topology_circuits[0] = replace(
        broken_topology_circuits[0],
        breaker_a=None,
    )
    broken_panel_circuits[0] = replace(
        broken_panel_circuits[0],
        breaker_a=None,
    )

    trace = build_electrical_artifact_trace(
        replace(topology, circuits=broken_topology_circuits),
        replace(panel, circuits=broken_panel_circuits),
    )

    assert trace["actual_source_completeness_pct"] < 100.0


@pytest.mark.asyncio
async def test_engineer_parity_rejects_valid_trace_from_other_brief() -> None:
    three_phase = await _input_from_spec(_three_phase_spec())
    one_phase = await _input_from_spec(_one_phase_spec())
    sld = await SLDGenerator().generate(three_phase)
    load_from_other_brief = await ScheduleGenerator("LOAD-SCHEDULE").generate(
        one_phase
    )
    pipe = await PipeLayoutGenerator().generate(three_phase)
    dxf = await DXFGenerator().generate(three_phase)

    export_map = {
        "SLD": _export_for_parity(three_phase, sld, 1),
        "LOAD-SCHEDULE": _export_for_parity(
            three_phase,
            load_from_other_brief,
            2,
        ),
        "PIPE-LAYOUT": _export_for_parity(three_phase, pipe, 3),
        "FLR-PLAN-DXF": _export_for_parity(three_phase, dxf, 4),
    }
    proof = build_engineer_package_parity(export_map)

    assert proof["verdict"] == "FAIL"
    assert "SLD and LOAD-SCHEDULE electrical traces differ" in proof["errors"]


def _assert_power_room_ink_mutations_rejected(package: bytes, sheet_id: str) -> None:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    for mutation, rule in (("name", "source_names"), ("area", "source_names"),
                           ("hidden", "readable_bounds"), ("overlap", "label_clearance")):
        document = ezdxf.read(io.StringIO(members["E-ELECTRICAL.dxf"].decode("utf-8")))
        labels = [entity for entity in (*document.modelspace(), *document.layout(sheet_id))
                  if entity.dxftype() in {"TEXT", "MTEXT"}
                  and _xdata(entity).get("cad_sheet_id") == sheet_id
                  and _xdata(entity).get("room_label_field") == ("area" if mutation == "area" else "name")]
        label = next((row for row in labels if row.get_layout() is document.modelspace()), labels[0])
        original_tags = list(label.get_xdata("SCAFFOLD"))
        if mutation in {"name", "area"}:
            value = "Wrong room" if mutation == "name" else "999.9 m2"
            if label.dxftype() == "MTEXT":
                label.text = value
            else:
                label.dxf.text = value
        elif mutation == "hidden":
            label.dxf.invisible = 1
        else:
            device = next(entity for entity in document.modelspace().query("INSERT")
                          if _xdata(entity).get("cad_sheet_id") == sheet_id
                          and _xdata(entity).get("device_id"))
            target = bbox.extents([device]).center
            if label.get_layout() is not document.modelspace():
                viewport = next(entity for entity in document.layout(sheet_id).query("VIEWPORT")
                                if int(entity.dxf.id) > 1)
                target = viewport.get_transformation_matrix().transform(target)
            ink = bbox.extents([label]).center
            label.translate(target.x - ink.x, target.y - ink.y, 0)
        assert list(label.get_xdata("SCAFFOLD")) == original_tags
        stream = io.StringIO()
        document.write(stream)
        changed = {**members, "E-ELECTRICAL.dxf": stream.getvalue().encode("utf-8")}
        manifest = json.loads(members["manifest.json"])
        next(row for row in manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "E-ELECTRICAL.dxf")["sha256"] = hashlib.sha256(changed["E-ELECTRICAL.dxf"]).hexdigest()
        changed["manifest.json"] = json.dumps(manifest).encode("utf-8")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in changed.items():
                archive.writestr(name, content)
        report = verify_cad_package_truth(output.getvalue())
        check = next(row for row in report["checks"]
                     if row["check"] == f"E-ELECTRICAL.dxf:power_room_{rule}:{sheet_id}")
        assert report["verdict"] == "FAIL" and not check["pass"], (mutation, check)


def _assert_sanitary_context_omission_mutations_rejected(package: bytes, sheet_id: str) -> None:
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    for mutation, rule in (("missing_room_pair", f"sanitary_room_context:{sheet_id}"),
                           ("hidden_fixture", "full_fixture_view_coverage")):
        document = ezdxf.read(io.StringIO(members["P-SANITARY.dxf"].decode("utf-8")))
        if mutation == "missing_room_pair":
            name = next(e for e in document.layout(sheet_id).query("TEXT")
                        if _xdata(e).get("callout_label_role") == "name"
                        and _xdata(e).get("room_id"))
            room_id = _xdata(name)["room_id"]
            selected = [e for e in (*document.modelspace(), *document.layout(sheet_id))
                        if e.has_xdata("SCAFFOLD") and _xdata(e).get("cad_sheet_id") == sheet_id
                        and _xdata(e).get("room_id") == room_id
                        and (_has_xdata_marker(e, "ROOM") or _has_xdata_marker(e, "SANITARY_ROOM_CALLOUT"))]
            assert len(selected) >= 3
            for entity in selected:
                entity.get_layout().delete_entity(entity)
        else:
            fixture = next(e for e in document.modelspace().query("CIRCLE")
                           if _xdata(e).get("cad_sheet_id") == sheet_id and _xdata(e).get("fixture_id"))
            fixture_id = _xdata(fixture)["fixture_id"]
            for entity in document.modelspace():
                if (entity.has_xdata("SCAFFOLD") and _xdata(entity).get("cad_sheet_id") == sheet_id
                        and _xdata(entity).get("fixture_id") == fixture_id):
                    entity.dxf.invisible = 1
        stream = io.StringIO()
        document.write(stream)
        changed = {**members, "P-SANITARY.dxf": stream.getvalue().encode("utf-8")}
        manifest = json.loads(members["manifest.json"])
        next(row for row in manifest["cad_package_contract"]["discipline_files"]
             if row["file_name"] == "P-SANITARY.dxf")["sha256"] = hashlib.sha256(changed["P-SANITARY.dxf"]).hexdigest()
        changed["manifest.json"] = json.dumps(manifest).encode("utf-8")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, body in changed.items():
                archive.writestr(name, body)
        report = verify_cad_package_truth(output.getvalue())
        check = next(row for row in report["checks"] if row["check"] == f"P-SANITARY.dxf:{rule}")
        assert report["verdict"] == "FAIL" and not check["pass"], (mutation, check)


@pytest.mark.asyncio
async def test_phase28_house_variation_matrix_is_source_driven(tmp_path: Path) -> None:
    scenarios = (
        _scenario_spec(
            floors=1,
            bedrooms=2,
            bathrooms=1,
            phases=1,
            solar_intent="none",
            layout_variant="area_rows",
        ),
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=1,
            solar_intent="ready",
            layout_variant="wet_core_left",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=3,
            bathrooms=2,
            phases=3,
            solar_intent="none",
            layout_variant="wet_core_right",
        ),
        _scenario_spec(
            floors=2,
            bedrooms=4,
            bathrooms=3,
            phases=3,
            solar_intent="installed",
            layout_variant="area_rows",
        ),
    )
    model_signatures: set[tuple[str, str, str]] = set()

    for scenario_index, spec in enumerate(scenarios, start=1):
        spec["orientation"] = ("north", "east", "south", "west")[scenario_index - 1]
        input_data = await _input_from_spec(spec)
        evidence = tmp_path / f"scenario-{scenario_index}"
        evidence.mkdir()
        (evidence / "spec.json").write_text(json.dumps(spec, indent=2, default=str), encoding="utf-8")
        (evidence / "source-input.json").write_text(
            json.dumps(asdict(input_data), indent=2, default=str), encoding="utf-8")
        topology, _panel = build_electrical_models(input_data)
        route_model = build_sanitary_route_model(input_data)
        drawing_set = build_drawing_set_model(input_data)
        sld = await SLDGenerator().generate(input_data)
        (evidence / "sld.pdf").write_bytes(sld.content)
        load = await ScheduleGenerator("LOAD-SCHEDULE").generate(input_data)
        (evidence / "load-schedule.xlsx").write_bytes(load.content)
        pipe = await PipeLayoutGenerator().generate(input_data)
        (evidence / "pipe-layout.pdf").write_bytes(pipe.content)
        dxf = await DXFGenerator().generate(input_data)
        (evidence / "package.zip").write_bytes(dxf.content)
        export_map = {
            "SLD": _export_for_parity(input_data, sld, 1),
            "LOAD-SCHEDULE": _export_for_parity(input_data, load, 2),
            "PIPE-LAYOUT": _export_for_parity(input_data, pipe, 3),
            "FLR-PLAN-DXF": _export_for_parity(input_data, dxf, 4),
        }
        parity = build_engineer_package_parity(export_map)
        (evidence / "parity.json").write_text(json.dumps(parity, indent=2), encoding="utf-8")

        assert topology.phase_count == int(
            spec["electrical"]["supply"]["phases"]
        )
        expected_solar_types = {
            "none": set(),
            "ready": {"future_connection"},
            "installed": {
                "pv_array",
                "dc_isolator",
                "inverter",
                "ac_isolator",
                "pv_protection",
            },
        }[str(spec["solar_intent"])]
        actual_solar_types = {
            device.semantic_type
            for device in topology.devices
            if device.device_id.startswith("PV-")
        }
        assert actual_solar_types == expected_solar_types
        assert sld.metadata["circuit_count"] == load.metadata["circuit_count"]
        assert pipe.metadata["fixture_count"] == len(route_model.fixtures)
        assert parity["verdict"] == "PASS", {
            "scenario": scenario_index,
            "errors": parity["errors"],
        }
        assert parity["actual_source_completeness"]["overall_pct"] == 100.0

        with zipfile.ZipFile(io.BytesIO(dxf.content)) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            scorecards = json.loads(
                bundle.read("proofs/drawing_sheet_scorecards.json")
            )
            cad_truth = json.loads(bundle.read("proofs/cad_discipline_truth.json"))
            architecture_document = ezdxf.read(
                io.StringIO(bundle.read("A-ARCH.dxf").decode("utf-8"))
            )
            sanitary_document = ezdxf.read(
                io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
            )
            electrical_document = ezdxf.read(
                io.StringIO(bundle.read("E-ELECTRICAL.dxf").decode("utf-8"))
            )
        annotation_metrics = []
        for file_name, document in (("A-ARCH.dxf", architecture_document),
                                    ("E-ELECTRICAL.dxf", electrical_document),
                                    ("P-SANITARY.dxf", sanitary_document)):
            file_contract = next(f for f in manifest["cad_package_contract"]["discipline_files"]
                                 if f["file_name"] == file_name)
            for sheet in file_contract["sheets"]:
                if sheet["model_kind"] not in {"floor_plan", "lighting_rcp", "power_plan",
                                              "sanitary_plan", "sanitary_plan_zone", "wet_room_detail"}:
                    continue
                metrics = _model_metrics(document, sheet)
                annotation_metrics.append({"file": file_name, "sheet_id": sheet["sheet_id"], "metrics": metrics})
        (evidence / "annotation-metrics.json").write_text(
            json.dumps(annotation_metrics, indent=2), encoding="utf-8")
        for row in annotation_metrics:
            for metric in ("parallel_leader_ink_violation", "leader_text_clearance_violation",
                           "leader_overlap", "power_device_annotation_error"):
                assert row["metrics"][f"{metric}_count"] == 0, {
                    "scenario": scenario_index, "file": row["file"], "sheet": row["sheet_id"],
                    "error": metric, "examples": row["metrics"][f"{metric}_examples"],
                }
        for floor in input_data.dxf_composition.floors:
            sheet_id = f"E-1{floor.floor_number:02d}"
            layout = electrical_document.layout(sheet_id)
            viewport = next(entity for entity in layout.query("VIEWPORT") if int(entity.dxf.id) > 1)
            scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
            room_labels = [entity for entity in electrical_document.modelspace().query("MTEXT")
                           if _xdata(entity).get("cad_sheet_id") == sheet_id
                           and _has_xdata_marker(entity, "RCP_ROOM")]
            expected_room_names = {str(room["id"]): room["name"] for room in floor.rooms}
            actual_room_names = {_xdata(entity)["room_id"]: " ".join(entity.plain_text().splitlines())
                                 for entity in room_labels if _xdata(entity)["room_label_field"] == "name"}
            assert actual_room_names == expected_room_names, (scenario_index, sheet_id)
            assert len(room_labels) == 2 * len(floor.rooms)
            boundaries = {_xdata(entity)["room_id"]: bbox.extents([entity])
                          for entity in electrical_document.modelspace().query("LWPOLYLINE")
                          if _xdata(entity).get("cad_sheet_id") == sheet_id
                          and _has_xdata_marker(entity, "RCP_ROOM")}
            device_bounds = [bbox.extents([entity]) for entity in electrical_document.modelspace().query("CIRCLE INSERT")
                             if _xdata(entity).get("cad_sheet_id") == sheet_id
                             and any(_has_xdata_marker(entity, marker) for marker in ("RCP_LIGHT", "RCP_SWITCH"))]
            for bounds in device_bounds:
                bounds.grow(scale)
            for entity in room_labels:
                bounds = bbox.extents([entity])
                room = boundaries[_xdata(entity)["room_id"]]
                assert entity.dxf.char_height / scale >= (3.5 if _xdata(entity)["room_label_field"] == "name" else 2.5)
                assert room.extmin.x + scale <= bounds.extmin.x <= bounds.extmax.x <= room.extmax.x - scale
                assert room.extmin.y + scale <= bounds.extmin.y <= bounds.extmax.y <= room.extmax.y - scale
                assert not any(_boxes_overlap_xy(bounds, device) for device in device_bounds), (scenario_index, sheet_id, entity.plain_text())
        architecture_file = next(
            file for file in manifest["cad_package_contract"]["discipline_files"]
            if file["file_name"] == "A-ARCH.dxf"
        )
        electrical_file = next(
            file for file in manifest["cad_package_contract"]["discipline_files"]
            if file["file_name"] == "E-ELECTRICAL.dxf"
        )
        for sheet in electrical_file["sheets"]:
            if sheet["model_kind"] == "lighting_rcp":
                metrics = _model_metrics(electrical_document, sheet)
                for metric in ("leader_intersection", "leader_overlap"):
                    assert metrics[f"{metric}_count"] == 0, (
                        scenario_index, sheet["sheet_id"], metric, metrics[f"{metric}_examples"]
                    )
                assert metrics["rcp_device_annotation_error_count"] == 0, (
                    scenario_index, sheet["sheet_id"], metrics["rcp_device_annotation_error_examples"]
                )
            if sheet["model_kind"] != "power_plan":
                continue
            viewport = next(v for v in electrical_document.layout(sheet["sheet_id"]).query("VIEWPORT")
                            if v.dxf.id > 1 and v.dxf.status > 0)
            visible = _visible_viewport_entities(electrical_document, viewport)
            foreign = [(e.dxftype(), e.dxf.handle, e.dxf.layer, _xdata(e).get("cad_sheet_id"))
                       for e in visible if _xdata(e).get("cad_sheet_id") != sheet["sheet_id"]]
            assert not foreign, (scenario_index, sheet["sheet_id"], "foreign_power_view_ink", foreign)
            metrics = _model_metrics(electrical_document, sheet)
            assert metrics["collision_pair_count"] == 0, (
                scenario_index, sheet["sheet_id"], metrics["collision_examples"]
            )
            assert metrics["small_text_count"] == 0, (scenario_index, sheet["sheet_id"])
            assert metrics["room_label_fixture_overlap_count"] == 0, (
                scenario_index, sheet["sheet_id"], metrics["room_label_fixture_overlap_examples"]
            )
        actual_truth = verify_cad_package_truth(dxf.content)
        (evidence / "cad-truth.json").write_text(json.dumps(actual_truth, indent=2), encoding="utf-8")
        assert actual_truth["verdict"] == "PASS", {"scenario": scenario_index, "errors": actual_truth["errors"]}
        power_room_checks = [row for row in actual_truth["checks"] if ":power_room_" in row["check"]]
        power_sheet_ids = {sheet["sheet_id"] for sheet in electrical_file["sheets"]
                           if sheet["model_kind"] == "power_plan"}
        expected_power_checks = {f"E-ELECTRICAL.dxf:power_room_{suffix}:{sheet_id}"
                                 for sheet_id in power_sheet_ids for suffix in (
                                     "source_names", "source_outlines", "leader_targets",
                                     "readable_bounds", "label_clearance",
                                 )}
        assert {row["check"] for row in power_room_checks} == expected_power_checks
        assert len(power_room_checks) == len(expected_power_checks)
        assert all(row["pass"] for row in power_room_checks), (scenario_index, power_room_checks)
        _assert_power_room_ink_mutations_rejected(dxf.content, "E-201")
        architectural_room_checks = [row for row in actual_truth["checks"] if ":arch_room_" in row["check"]]
        assert len(architectural_room_checks) == 5 * len(input_data.dxf_composition.floors)
        assert all(row["pass"] for row in architectural_room_checks), (scenario_index, architectural_room_checks)
        for sheet in architecture_file["sheets"]:
            if sheet["model_kind"] == "floor_plan":
                metrics = _model_metrics(architecture_document, sheet)
                assert_actual_annotation_crossing_contract(architecture_document, sheet, metrics)
                for metric in ("room_label_opening_overlap", "room_leader_obstacle_overlap",
                               "paper_callout_text_collision", "paper_annotation_viewport_overlap",
                               "leader_overlap"):
                    assert metrics[f"{metric}_count"] == 0, (scenario_index, sheet["sheet_id"], metric, metrics)
                assert metrics["room_label_dimension_overlap_count"] == 0, (
                    scenario_index, sheet["sheet_id"]
                )
                assert metrics["room_label_fixture_overlap_count"] == 0, (
                    scenario_index, sheet["sheet_id"]
                )
        details = [sheet for file in manifest["cad_package_contract"]["discipline_files"]
                   for sheet in file["sheets"] if sheet["model_kind"] == "wet_room_detail"]
        assert {sheet["viewport_crop"]["source_id"] for sheet in details} == {
            fixture.room_id for fixture in route_model.fixtures
        }
        assert all(sheet["viewport_scale"] == "1:25" for sheet in details)
        sanitary_file = next(
            file
            for file in manifest["cad_package_contract"]["discipline_files"]
            if file["file_name"] == "P-SANITARY.dxf"
        )
        sanitary_zones = [
            sheet
            for sheet in sanitary_file["sheets"]
            if sheet["model_kind"] == "sanitary_plan_zone"
        ]
        expected_sanitary_room_checks = {
            f"P-SANITARY.dxf:sanitary_room_context:{sheet['sheet_id']}"
            for sheet in sanitary_file["sheets"]
            if sheet["model_kind"] in {"sanitary_plan", "sanitary_plan_zone"}
        }
        sanitary_room_checks = [row for row in actual_truth["checks"] if ":sanitary_room_context:" in row["check"]]
        assert {row["check"] for row in sanitary_room_checks} == expected_sanitary_room_checks
        assert len(sanitary_room_checks) == len(expected_sanitary_room_checks)
        assert all(row["pass"] for row in sanitary_room_checks), (scenario_index, sanitary_room_checks)
        if scenario_index == 1:
            _assert_sanitary_context_omission_mutations_rejected(dxf.content, "P-201")
        for overview in (
            sheet
            for sheet in sanitary_file["sheets"]
            if sheet["model_kind"] == "sanitary_plan"
        ):
            floor_zones = [
                zone
                for zone in sanitary_zones
                if zone["floor_number"] == overview["floor_number"]
            ]
            if overview["viewport_scale"] != "1:50":
                assert floor_zones
                assert all(zone["viewport_scale"] == "1:50" for zone in floor_zones)
                assert all(zone["viewport_twist_deg"] == 0 for zone in floor_zones)
                for zone in floor_zones:
                    metrics = _model_metrics(sanitary_document, zone)
                    assert metrics["viewport_clipped_entity_count"] == 0, {
                        "scenario": scenario_index,
                        "sheet_id": zone["sheet_id"],
                        "metrics": metrics,
                    }
                    assert metrics["collision_pair_count"] == 0, {
                        "scenario": scenario_index,
                        "sheet_id": zone["sheet_id"],
                        "metrics": metrics,
                    }
        assert cad_truth["verdict"] == "PASS", {"scenario": scenario_index, "errors": cad_truth["errors"]}
        # Variations intentionally retain legacy unsolved roof input. No
        # fabricated elevation profile may make the semantic aggregate pass.
        assert scorecards["local_verdict"] == "FAIL"
        elevations = [row for row in scorecards["scorecards"] if row["model_kind"] == "building_elevation"]
        assert len(elevations) == 4
        assert all(not next(c for c in row["criteria"] if c["name"] == "roof_profile")["pass"]
                   for row in elevations)
        assert all(
            float(scorecard["score"]) >= 80.0
            for scorecard in scorecards["scorecards"]
            if scorecard["model_kind"] != "building_elevation"
        )
        model_signatures.add(
            (
                str(topology.to_payload()["model_hash"]),
                str(route_model.to_payload()["model_hash"]),
                drawing_set.model_hash,
            )
        )

    assert len(model_signatures) == len(scenarios)


@pytest.mark.asyncio
async def test_live_scenario_b_room_program_fits_readable_sanitary_scales(tmp_path: Path) -> None:
    """Protect the exact 2-floor room-program shape that failed live export."""
    spec = _scenario_spec(
        floors=2,
        bedrooms=2,
        bathrooms=2,
        phases=1,
        solar_intent="none",
        layout_variant="wet_core_right",
    )
    room_program = build_residential_room_program(
        floor_count=2,
        bedroom_count=2,
        bathroom_count=2,
        car_count=1,
    )
    spec["rooms"] = [
        {
            "id": f"52000000-0000-0000-0000-{index:012d}",
            "name": room["name"],
            "type": room["room_type"],
            "floor_number": room["floor_number"],
            "width": room["width_m"],
            "length": room["length_m"],
        }
        for index, room in enumerate(
            (room for floor_rooms in room_program for room in floor_rooms), start=1
        )
    ]
    spec["orientation"] = "east"

    source = await _input_from_spec(spec)
    before_calculations = deepcopy(source.calc_results)
    generated = await DXFGenerator().generate(source)
    assert source.calc_results == before_calculations
    (tmp_path / "generated-cad-package.zip").write_bytes(generated.content)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        sanitary_document = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )
        electrical_bytes = bundle.read("E-ELECTRICAL.dxf")
        original_bundle = {name: bundle.read(name) for name in bundle.namelist()}
    sanitary = next(
        file
        for file in manifest["cad_package_contract"]["discipline_files"]
        if file["file_name"] == "P-SANITARY.dxf"
    )
    sheets = sanitary["sheets"]
    overviews = [
        sheet for sheet in sheets if sheet["model_kind"] == "sanitary_plan"
    ]
    zones = [
        sheet for sheet in sheets if sheet["model_kind"] == "sanitary_plan_zone"
    ]
    details = [
        sheet for sheet in sheets if sheet["model_kind"] == "wet_room_detail"
    ]

    assert {sheet["floor_number"] for sheet in overviews} == {1, 2}
    assert all(
        sheet["viewport_scale"] in {"1:50", "1:75", "1:100"}
        for sheet in overviews
    )
    assert all(sheet["viewport_scale"] == "1:50" for sheet in zones)
    assert all(sheet["viewport_scale"] == "1:25" for sheet in details)
    assert all(
        float(sheet["viewport_policy"]["bottom_annotation_band_height_mm"])
        >= 17.0
        for sheet in [*overviews, *zones, *details]
    )
    zone_layer_sets = [set(sheet["active_layers"]) for sheet in zones]
    assert all(
        left.isdisjoint(right)
        for index, left in enumerate(zone_layer_sets)
        for right in zone_layer_sets[index + 1 :]
    )
    for overview in overviews:
        assert _model_metrics(sanitary_document, overview)[
            "paper_annotation_viewport_overlap_count"
        ] == 0
        if overview["viewport_scale"] != "1:50":
            assert any(
                zone["floor_number"] == overview["floor_number"] for zone in zones
            )
    for sheet in [*zones, *details]:
        assert _model_metrics(sanitary_document, sheet)[
            "paper_annotation_viewport_overlap_count"
        ] == 0

    drawing_set = build_drawing_set_model(source).to_payload()
    # Use the same downloaded-byte verifier that live file-open executes.
    native_contour_rule = "P-SANITARY.dxf:sanitary_fixture_native_contours"
    clean_truth = verify_cad_package_truth(generated.content)
    clean_contours = next(row for row in clean_truth["checks"] if row["check"] == native_contour_rule)
    assert clean_contours["pass"], clean_contours
    sanitary_mutations: dict[str, dict[str, Any]] = {}
    for part, mutation in (("seat_inner", "invisible"), ("tap_handle", "layer_nonplot"),
                           ("shower_head", "viewport_frozen"), ("grating_frame", "transparent")):
        broken = ezdxf.read(io.StringIO(original_bundle["P-SANITARY.dxf"].decode("utf-8")))
        target = next(entity for entity in broken.modelspace()
                      if _xdata(entity).get("contour_role") == part
                      and _xdata(entity).get("cad_sheet_id") in {row["sheet_id"] for row in details})
        target_data = _xdata(target)
        if mutation == "invisible":
            target.dxf.invisible = 1
        elif mutation == "layer_nonplot":
            broken.layers.get(target.dxf.layer).dxf.plot = 0
        elif mutation == "viewport_frozen":
            layout = broken.layout(target_data["cad_sheet_id"])
            viewport = next(row for row in layout.query("VIEWPORT") if row.dxf.id > 1)
            viewport.frozen_layers = [*viewport.frozen_layers, target.dxf.layer]
        else:
            target.transparency = 1.0
        content = io.StringIO()
        broken.write(content)
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, body in original_bundle.items():
                archive.writestr(name, content.getvalue().encode("utf-8") if name == "P-SANITARY.dxf" else body)
        bad_truth = verify_cad_package_truth(output.getvalue())
        bad_contours = next(row for row in bad_truth["checks"] if row["check"] == native_contour_rule)
        assert bad_truth["verdict"] == "FAIL" and not bad_contours["pass"], (mutation, bad_truth)
        assert any(f"{target_data['cad_sheet_id']}/{target_data['fixture_id']}" in issue and part in issue
                   for issue in bad_contours["evidence"]["failures"]), bad_contours
        sanitary_mutations[mutation] = bad_contours
    assert source.calc_results == before_calculations
    electrical_contract = next(row for row in manifest["cad_package_contract"]["discipline_files"]
                               if row["file_name"] == "E-ELECTRICAL.dxf")

    # Source frontage points south. East is a clockwise 270-degree rotation.
    frame = json.loads(original_bundle["proofs/cad_package_contract.json"])["coordinate_system"]
    assert frame["local_front_vector"] == [0.0, -1.0]
    assert frame["building_rotation_deg"] == 270.0

    def inspect_rcp(document: Any) -> tuple[list[dict[str, Any]], list[str]]:
        checks: list[dict[str, Any]] = []
        errors: list[str] = []
        _verify_rcp_room_annotations(
            document=document, file_name="E-ELECTRICAL.dxf", composition=drawing_set["composition"],
            contract=electrical_contract, building_rotation_deg=270., tolerance_mm=1.,
            checks=checks, errors=errors,
        )
        return checks, errors

    def load_electrical() -> Any:
        return ezdxf.read(io.StringIO(electrical_bytes.decode("utf-8")))

    electrical_document = load_electrical()
    checks, errors = inspect_rcp(electrical_document)
    assert not errors, errors
    assert len(checks) == 10 and all(row["pass"] for row in checks)
    external_names = [e for sheet in electrical_contract["sheets"] if sheet["model_kind"] == "lighting_rcp"
                      for e in electrical_document.layout(sheet["sheet_id"]).query("TEXT")
                      if _has_xdata_marker(e, "RCP_ROOM_CALLOUT") and _xdata(e).get("room_label_field") == "name"]
    assert external_names, "The dense source program must exercise real paper-space fallback"
    for sheet in electrical_contract["sheets"]:
        if sheet["model_kind"] == "lighting_rcp":
            metrics = _model_metrics(electrical_document, sheet)
            assert metrics["paper_annotation_viewport_overlap_count"] == 0
            assert metrics["paper_callout_text_collision_count"] == 0, metrics["paper_callout_text_collision_examples"]
            assert metrics["rcp_device_annotation_error_count"] == 0, metrics["rcp_device_annotation_error_examples"]
            assert metrics["room_label_callout_clearance_violation_count"] == 0, metrics["room_label_callout_clearance_examples"]
            assert_actual_annotation_crossing_contract(electrical_document, sheet, metrics)
            assert metrics["leader_overlap_count"] == 0, metrics["leader_overlap_examples"]
    from app.services.generators.cad_rendered_drafting_gate import _rcp_device_annotation_errors
    external_devices = [e for sheet in electrical_contract["sheets"] if sheet["model_kind"] == "lighting_rcp"
                        for e in electrical_document.layout(sheet["sheet_id"])
                        if e.has_xdata("SCAFFOLD") and _has_xdata_marker(e, "RCP_DEVICE_CALLOUT") and _xdata(e).get("device_label_field") == "name"]
    assert external_devices, "Fuller room program must exercise real device rails"
    selected_device = external_devices[0]
    device_sheet = _xdata(selected_device)["cad_sheet_id"]
    device_id = _xdata(selected_device)["device_id"]
    selected_contract = next(row for row in electrical_contract["sheets"] if row["sheet_id"] == device_sheet)
    for mutation in ("wrong_name", "wrong_circuit", "missing_label", "missing_leader", "wrong_target",
                     "wrong_dot", "detached_landing", "short_landing", "symbol_crossing"):
        broken = load_electrical()
        device_layout = broken.layout(device_sheet)
        parts = [e for e in device_layout if e.has_xdata("SCAFFOLD") and _has_xdata_marker(e, "RCP_DEVICE_CALLOUT")
                 and _xdata(e).get("device_id") == device_id]
        device_name = next(e for e in parts if _xdata(e).get("device_label_field") == "name")
        device_circuit = next(e for e in parts if _xdata(e).get("device_label_field") == "reference")
        device_leader = next(e for e in parts if e.dxftype() == "LWPOLYLINE")
        device_dot = next(e for e in parts if e.dxftype() == "CIRCLE")
        if mutation == "wrong_name":
            device_name.dxf.text = "Receptacle"
        elif mutation == "wrong_circuit":
            device_circuit.dxf.text = "WRONG-CIRCUIT"
        elif mutation == "missing_label":
            device_layout.delete_entity(device_name)
        elif mutation == "missing_leader":
            device_layout.delete_entity(device_leader)
        elif mutation == "wrong_dot":
            device_dot.translate(8, 7, 0)
        elif mutation in {"short_landing", "symbol_crossing"}:
            points = list(device_leader.get_points("xy"))
            if mutation == "short_landing":
                points[-2] = (points[-1][0] + 1.0, points[-1][1])
            else:
                other = next(e for e in broken.modelspace().query("CIRCLE INSERT")
                             if _xdata(e).get("cad_sheet_id") == device_sheet
                             and _xdata(e).get("device_id") not in {None, device_id}
                             and any(_has_xdata_marker(e, marker) for marker in ("RCP_LIGHT", "RCP_SWITCH")))
                vp = next(e for e in device_layout.query("VIEWPORT") if int(e.dxf.id) > 1)
                center = bbox.extents([other]).center
                target = vp.get_transformation_matrix().transform(center)
                points.insert(1, (target.x, target.y))
            device_leader.set_points(points, format="xy")
        else:
            points = list(device_leader.get_points("xy"))
            index = 0 if mutation == "wrong_target" else -1
            points[index] = (points[index][0] + 15, points[index][1] + 10)
            device_leader.set_points(points, format="xy")
        serialized = io.StringIO()
        broken.write(serialized)
        readback = ezdxf.read(io.StringIO(serialized.getvalue()))
        errors = _rcp_device_annotation_errors(readback, selected_contract)
        assert errors, mutation
        if mutation == "symbol_crossing":
            assert any("CAD_CALLOUT_OBSTACLE_COLLISION" in error and f"device={device_id}" in error
                       for error in errors), errors
        elif mutation == "short_landing":
            assert any("horizontal landing" in error for error in errors), errors
    targets = {
        "wrong_name": "source_names", "deleted_ceiling": "source_names",
        "deleted_leader": "leader_targets", "wrong_anchor": "leader_targets",
        "wrong_dot": "leader_targets", "tiny_font": "readable_bounds",
        "over_viewport": "readable_bounds", "wrong_outline": "source_outlines",
        "overlapping_fields": "label_clearance",
    }
    mutations: dict[str, list[str]] = {}
    selected = external_names[0]
    sheet_id, room_id = _xdata(selected)["cad_sheet_id"], _xdata(selected)["room_id"]
    for mutation, failed_rule in targets.items():
        broken = load_electrical()
        layout = broken.layout(sheet_id)
        components = [e for e in layout if e.has_xdata("SCAFFOLD") and _has_xdata_marker(e, "RCP_ROOM_CALLOUT")
                      and _xdata(e).get("room_id") == room_id]
        name = next(e for e in components if _xdata(e).get("room_label_field") == "name")
        ceiling = next(e for e in components if _xdata(e).get("room_label_field") == "ceiling")
        leader = next(e for e in components if e.dxftype() == "LWPOLYLINE")
        dot = next(e for e in components if e.dxftype() == "CIRCLE")
        if mutation == "wrong_name":
            name.dxf.text = "Unrelated room"
        elif mutation == "deleted_ceiling":
            layout.delete_entity(ceiling)
        elif mutation == "deleted_leader":
            layout.delete_entity(leader)
        elif mutation == "wrong_anchor":
            points = list(leader.get_points("xy"))
            points[0] = (points[0][0] + 12, points[0][1] + 7)
            leader.set_points(points, format="xy")
        elif mutation == "wrong_dot":
            dot.dxf.center = (dot.dxf.center.x + 12, dot.dxf.center.y + 7, 0)
        elif mutation == "tiny_font":
            name.dxf.height = 1.
        elif mutation == "over_viewport":
            viewport = next(v for v in layout.query("VIEWPORT") if int(v.dxf.id) > 1)
            name.translate(viewport.dxf.center.x - name.dxf.insert.x,
                           viewport.dxf.center.y - name.dxf.insert.y, 0)
        elif mutation == "wrong_outline":
            outline = next(e for e in broken.modelspace().query("LWPOLYLINE")
                           if _has_xdata_marker(e, "RCP_ROOM") and _xdata(e).get("room_id") == room_id
                           and _xdata(e).get("cad_sheet_id") == sheet_id)
            outline.translate(250, 0, 0)
        elif mutation == "overlapping_fields":
            ceiling.translate(name.dxf.insert.x - ceiling.dxf.insert.x,
                              name.dxf.insert.y - ceiling.dxf.insert.y, 0)
        bad_checks, bad_errors = inspect_rcp(broken)
        assert bad_errors, mutation
        assert any(not row["pass"] and f"rcp_room_{failed_rule}:{sheet_id}" in row["check"]
                   for row in bad_checks), (mutation, bad_checks)
        if mutation == "overlapping_fields":
            sheet = next(row for row in electrical_contract["sheets"] if row["sheet_id"] == sheet_id)
            assert _model_metrics(broken, sheet)["paper_callout_text_collision_count"] > 0
        mutations[mutation] = [row["check"] for row in bad_checks if not row["pass"]]
    evidence = tmp_path / "input"
    evidence.mkdir()
    (evidence / "local-rcp-rails.zip").write_bytes(generated.content)
    (evidence / "package-index.json").write_text(json.dumps({"packages": [{
        "scope": "LOCAL_FIXTURE_ONLY", "scenario": "B", "package": "local-rcp-rails.zip",
        "sha256": hashlib.sha256(generated.content).hexdigest(),
        "design_run_id": str(source.design_run_id), "export_id": str(source.export_id),
    }]}), encoding="utf-8")
    (evidence / "frozen-rcp-rail-source.json").write_text(json.dumps({
        "scope": "LOCAL_FIXTURE_ONLY", "spec": spec, "drawing_set": drawing_set,
        "checks": checks, "negative_controls": mutations, "db_persistence": "NOT_TESTED",
        "sanitary_native_contours": clean_contours, "sanitary_visibility_mutations": sanitary_mutations,
        "numeric_ceiling_parity": "NEEDS_EVIDENCE: no frozen ceiling-height field",
    }, indent=2, default=str), encoding="utf-8")


@pytest.mark.asyncio
async def test_layout_variant_changes_geometry_without_recalculating_loads() -> None:
    base = _scenario_spec(
        floors=1,
        bedrooms=3,
        bathrooms=2,
        phases=1,
        solar_intent="none",
        layout_variant="area_rows",
    )
    inputs: list[GeneratorInput] = []
    for variant in ("area_rows", "wet_core_left", "wet_core_right"):
        candidate = deepcopy(base)
        candidate["program"]["layout_variant"]["value"] = variant
        inputs.append(await _input_from_spec(candidate))

    topologies = [build_electrical_models(item)[0] for item in inputs]
    topology_hashes = {
        str(topology.to_payload()["model_hash"])
        for topology in topologies
    }
    load_signatures = {
        (
            topology.connected_load_va,
            topology.demand_load_va,
            tuple(
                (circuit.circuit_id, circuit.load_va, circuit.demand_load_va)
                for circuit in topology.circuits
            ),
        )
        for topology in topologies
    }
    route_signatures = {
        tuple(
            (circuit.circuit_id, circuit.route_length_m, circuit.voltage_drop_pct)
            for circuit in topology.circuits
        )
        for topology in topologies
    }
    route_hashes = {
        str(build_sanitary_route_model(item).to_payload()["model_hash"])
        for item in inputs
    }
    drawing_hashes = {
        build_drawing_set_model(item).model_hash
        for item in inputs
    }

    assert len(load_signatures) == 1
    assert len(route_signatures) == 3
    assert len(topology_hashes) == 3
    assert len(route_hashes) == 3
    assert len(drawing_hashes) == 3

    repeated = await _input_from_spec(base)
    assert (
        build_drawing_set_model(repeated).model_hash
        == build_drawing_set_model(inputs[0]).model_hash
    )


@pytest.mark.asyncio
async def test_oversized_sanitary_plan_emits_source_backed_enlarged_zones_at_1_50() -> None:
    input_data = await _input_from_spec(
        _scenario_spec(
            floors=1,
            bedrooms=3,
            bathrooms=2,
            phases=1,
            solar_intent="ready",
            layout_variant="area_rows",
        )
    )
    route_model = build_sanitary_route_model(input_data)

    generated = await DXFGenerator().generate(input_data)
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        sanitary = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )

    sanitary_manifest = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    overview = next(
        row for row in sanitary_manifest["sheets"] if row["sheet_id"] == "P-201"
    )
    assert overview["viewport_scale"] in {"1:75", "1:100"}

    zones = [
        row
        for row in sanitary_manifest["sheets"]
        if row["model_kind"] == "sanitary_plan_zone"
    ]
    assert zones
    assert all(row["requested_scale"] == "1:50" for row in zones)
    assert all(row["viewport_scale"] == "1:50" for row in zones)
    assert all(row["viewport_twist_deg"] == 0 for row in zones)
    assert all(row["viewport_crop"]["mode"] == "source_plan_zone" for row in zones)
    assert all(row["viewport_crop"]["source_kind"] == "plan_zone" for row in zones)
    assert all(row["viewport_crop"]["source_id"] for row in zones)
    assert all(len(row["viewport_crop"]["bounds_mm"]) == 4 for row in zones)

    zone_ids = {row["sheet_id"] for row in zones}
    zone_fixture_ids = {
        data["fixture_id"]
        for entity in sanitary.modelspace()
        for data in [_xdata(entity)]
        if data.get("cad_sheet_id") in zone_ids and data.get("fixture_id")
    }
    assert zone_fixture_ids == {
        fixture.fixture_id
        for fixture in route_model.fixtures
        if fixture.floor_number == 1
    }

    for plan_sheet in [overview, *zones]:
        plan_layout = sanitary.layout(plan_sheet["sheet_id"])
        assert not any(
            entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_ROUTE_CALLOUT")
            for entity in plan_layout
        )
        assert any(
            entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_PLAN_ROUTE_REFERENCE")
            and "SEE P-602" in str(entity.dxf.get("text", ""))
            for entity in plan_layout.query("TEXT")
        )

    for zone in zones:
        zone_entities = [
            entity
            for entity in sanitary.modelspace()
            if _xdata(entity).get("cad_sheet_id") == zone["sheet_id"]
        ]
        assert any(
            _xdata(entity).get("fixture_id") or _xdata(entity).get("route_id")
            for entity in zone_entities
        ), f'{zone["sheet_id"]} is an empty sanitary coordination zone'
        metrics = _model_metrics(sanitary, zone)
        assert metrics["text_count"] >= 2, {
            "sheet_id": zone["sheet_id"],
            "metrics": metrics,
        }
        assert metrics["viewport_clipped_entity_count"] == 0, (
            f'{zone["sheet_id"]} crop={zone["viewport_crop"]["bounds_mm"]}: '
            f'{metrics["viewport_clipped_entity_examples"]}'
        )
        assert metrics["collision_pair_count"] == 0, {
            "sheet_id": zone["sheet_id"],
            "metrics": metrics,
        }
        viewport = next(
            entity
            for entity in sanitary.layout(zone["sheet_id"]).query("VIEWPORT")
            if int(entity.dxf.id) > 1 and int(entity.dxf.status) > 0
        )
        viewport_data = _xdata(viewport)
        assert viewport_data["viewport_crop_mode"] == "source_plan_zone"
        assert viewport_data["viewport_crop_source_kind"] == "plan_zone"
        assert viewport_data["viewport_crop_source_id"] == zone["viewport_crop"][
            "source_id"
        ]


@pytest.mark.asyncio
async def test_oversized_wet_room_subdivides_into_fixture_backed_details_at_1_25() -> None:
    spec = _one_phase_spec()
    wet_room = next(room for room in spec["rooms"] if room["type"] == "bathroom")
    wet_room["width"] = 16.0
    wet_room["length"] = 10.0
    input_data = await _input_from_spec(spec)
    assert input_data.dxf_composition is not None

    generated = await DXFGenerator().generate(input_data)
    fixture_truth = [row for row in verify_cad_package_truth(generated.content)["checks"]
                     if row["check"].startswith("P-SANITARY.dxf:") and (
                         row["check"].endswith("fixture_coordinate_parity")
                         or row["check"].endswith("full_fixture_view_coverage"))]
    assert len(fixture_truth) == 2 and all(row["pass"] for row in fixture_truth), fixture_truth
    with zipfile.ZipFile(io.BytesIO(generated.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        frame = json.loads(bundle.read("proofs/cad_package_contract.json"))["coordinate_system"]
        assert frame["orientation"] == "north"
        assert frame["local_front_vector"] == [0.0, -1.0]
        assert frame["building_rotation_deg"] == 180.0
        engineering_gaps = json.loads(
            bundle.read("proofs/engineering_gaps.json")
        )["gaps"]
        sanitary = ezdxf.read(
            io.StringIO(bundle.read("P-SANITARY.dxf").decode("utf-8"))
        )

    sanitary_manifest = next(
        row
        for row in manifest["cad_package_contract"]["discipline_files"]
        if row["file_name"] == "P-SANITARY.dxf"
    )
    details = [
        row
        for row in sanitary_manifest["sheets"]
        if row["model_kind"] == "wet_room_detail"
        and row["viewport_crop"]["source_id"] == wet_room["id"]
    ]
    assert len(details) >= 2, "An oversized wet room must be split, not omitted or reduced"
    assert all(row["requested_scale"] == "1:25" for row in details)
    assert all(row["viewport_scale"] == "1:25" for row in details)
    assert all(row["viewport_crop"]["mode"] == "source_wet_room" for row in details)
    assert all(len(row["viewport_crop"]["bounds_mm"]) == 4 for row in details)
    assert len({tuple(row["viewport_crop"]["bounds_mm"]) for row in details}) == len(
        details
    )
    assert not any(
        str(gap["code"]).startswith("SANITARY_DETAIL_PAPER_LIMIT")
        and str(gap.get("source_path") or "").endswith(f"[id={wet_room['id']}]")
        for gap in engineering_gaps
    )

    fixtures = [
        fixture
        for fixture in input_data.dxf_composition.fixtures
        if fixture.room_id == wet_room["id"]
    ]
    assert fixtures
    # Bounds are in WCS. The source fixture coordinates are in the local frame.
    # A half turn maps each (x, y) to (-x, -y) about the WCS origin.
    detail_bounds = [tuple(row["viewport_crop"]["bounds_mm"]) for row in details]
    assert all(
        any(
            bounds[0] <= -float(fixture.x_mm) <= bounds[2]
            and bounds[1] <= -float(fixture.y_mm) <= bounds[3]
            for bounds in detail_bounds
        )
        for fixture in fixtures
    ), "Every source fixture must be visible in at least one 1:25 detail zone"

    for detail in details:
        bounds = tuple(detail["viewport_crop"]["bounds_mm"])
        expected_ids = {
            fixture.fixture_id
            for fixture in fixtures
            if bounds[0] <= -float(fixture.x_mm) <= bounds[2]
            and bounds[1] <= -float(fixture.y_mm) <= bounds[3]
        }
        assert expected_ids
        actual_ids = {
            _xdata(entity).get("fixture_id")
            for entity in sanitary.layout(detail["sheet_id"])
            if entity.has_xdata("SCAFFOLD")
            and _has_xdata_marker(entity, "SANITARY_FIXTURE_CALLOUT")
            and _xdata(entity).get("fixture_id")
        }
        assert actual_ids == expected_ids, {
            "sheet_id": detail["sheet_id"],
            "expected": sorted(expected_ids),
            "actual": sorted(actual_ids),
        }

def _export_for_parity(
    input_data: GeneratorInput,
    result: Any,
    ordinal: int,
) -> SimpleNamespace:
    basis_hash = str(input_data.mep_design_basis["design_basis_hash"])
    return SimpleNamespace(
        id=uuid.uuid5(input_data.export_id, f"parity-{ordinal}"),
        design_run_id=input_data.design_run_id,
        format=result.file_format,
        content=result.content,
        export_metadata={
            **result.metadata,
            "design_basis_hash": basis_hash,
            "source_model_hash": (
                result.metadata.get("topology_model_hash")
                or result.metadata.get("panel_schedule_model_hash")
                or result.metadata.get("route_model_hash")
                or result.metadata.get("drawing_set_model_hash")
            ),
        },
    )


def _xdata(entity: Any) -> dict[str, str]:
    values: dict[str, str] = {}
    for code, raw_value in entity.get_xdata("SCAFFOLD"):
        if code != 1000 or "=" not in str(raw_value):
            continue
        key, value = str(raw_value).split("=", 1)
        values[key] = value
    return values


def _has_xdata_marker(entity: Any, marker: str) -> bool:
    return any(
        code == 1000 and str(raw_value) == marker
        for code, raw_value in entity.get_xdata("SCAFFOLD")
    )


if __name__ == "__main__":
    asyncio.run(_input_from_spec(_one_phase_spec()))
