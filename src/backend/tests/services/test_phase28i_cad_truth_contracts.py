"""Phase 28I contracts that prevent semantic-only CAD acceptance."""

from __future__ import annotations



import hashlib
import io
import json
import math
import zipfile
from copy import deepcopy

import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import Matrix44
import fitz
import pytest

from app.services.generators.cad_package_contract import (
    CadPackageContract,
    CadSheetContract,
    CadViewportPolicy,
    build_cad_package_contract,
)
from app.services.generators.discipline_dxf_package import _presentation_bay_translation
from app.services.generators.cad_truth_gate import (
    CadDraftingSheetResult,
    CadGateResult,
    _verify_device_coordinates,
    _verify_power_zone_coverage,
    _plan_sheet_by_floor,
    _verify_rcp_room_annotations,
    _verify_fixture_coordinates,
    _verify_plan_coordinate_parity,
    _verify_sheet_metrology,
    aggregate_cad_acceptance,
    extract_cad_package_truth_facts,
)
from app.services.generators.cad_rendered_drafting_gate import (
    build_presentation_isolation_report,
    build_rendered_cad_drafting_report,
    rendered_image_key,
)
from app.services.generators.dxf_generator import _normalize_source_status
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.cad_native_scale_proof import build_native_scale_report


@pytest.mark.parametrize("marker", ("POWER_DEVICE_CALLOUT", "ARCH_ROOM_CALLOUT", "SANITARY_FIXTURE_CALLOUT"))
@pytest.mark.parametrize("frame", ("model", "paper"))
@pytest.mark.parametrize("kind", ("dimension", "scale_note"))
@pytest.mark.parametrize("twist", (0, 90))
def test_actual_leaders_cannot_cover_dimension_numbers_or_scale_notes(marker, frame, kind, twist):
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    layout = document.layouts.new("CHECK")
    viewport = layout.add_viewport(center=(100., 100.), size=(200., 100.),
                                   view_center_point=(0., 0.), view_height=5000.)
    viewport.dxf.view_twist_angle = twist
    owner = document.modelspace() if frame == "model" else layout
    factor = 50. if frame == "model" else 1.
    x, y = (0., 0.) if frame == "model" else (100., 100.)
    if kind == "dimension":
        dimension = owner.add_linear_dim(base=(x, y), p1=(x-10*factor, y-10*factor),
            p2=(x+10*factor, y-10*factor), angle=0., location=(x, y),
            override={"dimtxt": 3.*factor, "dimtad": 0, "dimgap": 0., "dimasz": .5*factor})
        dimension.render()
        parent = dimension.dimension
        text = next(e for e in parent.virtual_entities() if e.dxftype() == "MTEXT")
    else:
        parent = text = owner.add_text("SCALE 1:50", dxfattribs={"insert": (x, y), "height": 3.*factor})
    parent.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=CHECK")])
    from ezdxf import bbox
    bounds = bbox.extents((text,), fast=False)
    center = bounds.center
    if frame == "model":
        center = viewport.get_transformation_matrix().transform(center)
    key = "device_id" if marker.startswith("POWER") else "fixture_id" if marker.startswith("SANITARY") else "room_id"
    leader = layout.add_lwpolyline([(center.x-10., center.y), (center.x+10., center.y)])
    leader.set_xdata("SCAFFOLD", [(1000, marker), (1000, f"{key}=source-01"),
                                (1000, "cad_sheet_id=CHECK"), (1000, "coordinate_frame=PAPER_SPACE")])
    stream = io.StringIO()
    document.write(stream)
    stream.seek(0)
    document = ezdxf.read(stream)
    sheet = {"sheet_id": "CHECK", "model_kind": "sanitary_plan", "viewport_scale": "1:50"}
    bad = _model_metrics(document, sheet)
    errors = bad["leader_text_clearance_violation_examples"]
    assert bad["leader_text_clearance_violation_count"] > 0
    assert errors and all("source=source-01" in error and "sheet=CHECK" in error for error in errors)
    from app.services.generators.cad_rendered_drafting_gate import RenderedSheetMetrics, _category_scores, _pixel_metrics
    _, _, images = _drafting_fixture()
    metrics = RenderedSheetMetrics(**{**_pixel_metrics(next(iter(images.values()))), **bad})
    assert _category_scores(document=document, sheet=sheet, metrics=metrics)["readability"] == 0.
    # Move only the leader beyond the printed numerical ink; all text remains.
    parent_before = str(document.entitydb[parent.dxf.handle].dxf.all_existing_dxf_attribs())
    recovered = document.entitydb[leader.dxf.handle]
    recovered.set_points([(p[0], p[1]+50.) for p in recovered.get_points("xy")])
    clear = _model_metrics(document, sheet)
    assert clear["leader_text_clearance_violation_count"] == 0
    # A readable bank may keep a close separate leader; do not impose the
    # power-specific1mm cosmetic clearance on every other discipline.
    corners = [(px, py, 0.) for px in (bounds.extmin.x, bounds.extmax.x)
               for py in (bounds.extmin.y, bounds.extmax.y)]
    if frame == "model":
        corners = [viewport.get_transformation_matrix().transform(p) for p in corners]
    safe_y = max(p[1] for p in corners)+.25
    recovered.set_points([(center.x-10., safe_y), (center.x+10., safe_y)])
    close_but_readable = _model_metrics(document, sheet)
    assert close_but_readable["leader_text_clearance_violation_count"] == 0
    assert str(document.entitydb[parent.dxf.handle].dxf.all_existing_dxf_attribs()) == parent_before


@pytest.mark.parametrize("paper_scale", (.01, .02, 1.))
@pytest.mark.parametrize("marker", ("POWER_DEVICE_CALLOUT", "SANITARY_FIXTURE_CALLOUT", "SANITARY_ROOM_CALLOUT"))
@pytest.mark.parametrize("twist", (0, 90))
def test_native_model_metrics_include_actual_paper_leaders_for_each_discipline(paper_scale, marker, twist):
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("INK", dxfattribs={"lineweight": 13})
    sheet_id = "E-201" if marker.startswith("POWER") else "P-201"
    layout = document.layouts.new(sheet_id)
    viewport = layout.add_viewport(center=(100., 100.), size=(200., 100.),
        view_center_point=(0., 0.), view_height=100./paper_scale)
    viewport.dxf.view_twist_angle = twist
    for identity, y in (("first", 90.), ("second", 90.4)):
        leader = layout.add_lwpolyline([(80., y), (120., y)], dxfattribs={"layer": "INK"})
        key = "device_id" if marker.startswith("POWER") else "room_id" if marker == "SANITARY_ROOM_CALLOUT" else "fixture_id"
        leader.set_xdata("SCAFFOLD", [(1000, marker), (1000, f"{key}={identity}"),
                                    (1000, f"cad_sheet_id={sheet_id}"), (1000, "coordinate_frame=PAPER_SPACE")])
    metrics = _model_metrics(document, {"sheet_id": sheet_id, "scale": "1:50",
        "model_kind": "power_plan" if marker.startswith("POWER") else "sanitary_plan"})
    assert metrics["leader_count"] == 2
    assert metrics["parallel_leader_ink_violation_count"] >= 1
    assert any("CAD_LEADER_PARALLEL_INK" in error for error in metrics["parallel_leader_ink_violation_examples"])


@pytest.mark.parametrize("paper_scale", (.01, .02, 1.))
@pytest.mark.parametrize("weight", (13, 25, 50))
@pytest.mark.parametrize("rotation", (0, 90))
def test_actual_leader_ink_reader_rejects_short_close_spans_at_native_paper_scale(paper_scale, weight, rotation):
    from app.services.generators.cad_rendered_drafting_gate import _parallel_leader_ink_errors

    document = ezdxf.new()
    document.appids.new("SCAFFOLD")
    document.layers.new("E-INK", dxfattribs={"lineweight": weight})
    required = max(.5, .3+weight/100.)
    def point(x, y):
        return (x/paper_scale, y/paper_scale) if rotation == 0 else (-y/paper_scale, x/paper_scale)
    def leader(identity, a, b):
        entity = document.modelspace().add_lwpolyline([point(*a), point(*b)], dxfattribs={"layer": "E-INK"})
        entity.set_xdata("SCAFFOLD", [(1000, "POWER_DEVICE_CALLOUT"), (1000, f"device_id={identity}")])
        return entity
    first = leader("first", (0., 10.), (.2, 10.))
    near = leader("second", (.1, 10.+required-.001), (.3, 10.+required-.001))
    errors = _parallel_leader_ink_errors([first, near], document, paper_scale)
    assert len(errors) == 1 and "CAD_LEADER_PARALLEL_INK" in errors[0]
    assert "first" in errors[0] and "second" in errors[0] and "paper" in errors[0]
    near.set_points([point(.1, 10.+required), point(.3, 10.+required)], format="xy")
    assert _parallel_leader_ink_errors([first, near], document, paper_scale) == ()
    near.set_points([point(.15, 9.), point(.15, 11.)], format="xy")
    assert _parallel_leader_ink_errors([first, near], document, paper_scale) == ()


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("mutation", (None, "off_contour", "interior", "hidden_circle", "white_circle", "transparent_circle",
                                     "frozen_circle_layer", "white_symbol", "transparent_symbol", "bylayer_white_symbol",
                                     "bylayer_transparent_symbol", "byblock_opaque_symbol", "byobject_opaque_circle",
                                     "dot", "metadata_only", "inward", "zero_segment"))
def test_power_overview_outline_reader_requires_actual_own_visible_circle(twist, mutation):
    from dataclasses import asdict
    from app.services.generators.cad_rendered_drafting_gate import _power_device_annotation_errors
    from app.services.generators.discipline_dxf_package import _PowerDevicePaperCallout, _draw_rcp_room_paper_callouts

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(210., 188.), size=(200., 150.),
                                 view_center_point=(0., 0.), view_height=22500.)
    viewport.dxf.view_twist_angle = twist
    block = document.blocks.new("VISIBLE-SOURCE-CIRCLE")
    ring = block.add_circle((0, 0), 100)
    symbol = document.modelspace().add_blockref(block.name, (0, 0))
    tags = ((1000, "DEVICE"), (1000, "device_id=own-device"), (1000, "circuit_id=C-01"),
            (1000, "semantic_type=outlet"), (1000, "cad_sheet_id=E-201"))
    symbol.set_xdata("SCAFFOLD", tags)
    source_before = (tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD")), ring.dxf.all_existing_dxf_attribs())
    sheet = CadSheetContract("E-201", "E-201", "Power", "power_plan", 1, (), "derived_preliminary", "1:150",
        power_annotation_mode="linked_overview", power_detail_sheet_ids=("E-201-Z01",),
        viewport_policy=CadViewportPolicy(annotation_rail_width_mm=45., top_annotation_band_height_mm=20.,
                                         bottom_annotation_band_height_mm=32.))
    _draw_rcp_room_paper_callouts(paper, sheet, (), viewport, (
        _PowerDevicePaperCallout("own-device", "R-01", "", (0., 0.), tags, compact_reference=True),
    ))
    assert source_before == (tuple(symbol.dxf.insert), tuple(symbol.get_xdata("SCAFFOLD")), ring.dxf.all_existing_dxf_attribs())
    leader, = paper.query("LWPOLYLINE")
    dot, = paper.query("CIRCLE")
    points = list(leader.get_points("xy"))
    centre = points[0]
    first_length = math.dist(points[0], points[1])
    radius = 100 / 150
    assert first_length > radius
    direction = ((points[1][0]-centre[0])/first_length, (points[1][1]-centre[1])/first_length)
    port = (centre[0]+radius*direction[0], centre[1]+radius*direction[1])
    points[0] = port
    dot.dxf.center = (*port, 0.)
    if mutation in {"off_contour", "interior", "metadata_only"}:
        factor = .5 if mutation == "interior" else 1.5
        points[0] = (centre[0]+factor*radius*direction[0], centre[1]+factor*radius*direction[1])
        dot.dxf.center = (*points[0], 0.)
        if mutation == "metadata_only":
            leader.set_xdata("SCAFFOLD", [*leader.get_xdata("SCAFFOLD"), (1000, "target_policy=OWN_OUTLINE_VALIDATED")])
    elif mutation == "hidden_circle":
        ring.dxf.invisible = 1
    elif mutation == "white_circle":
        ring.dxf.true_color = 0xFFFFFF
    elif mutation == "transparent_circle":
        ring.transparency = 1
    elif mutation == "frozen_circle_layer":
        document.layers.new("HIDDEN-RING")
        ring.dxf.layer = "HIDDEN-RING"
        viewport.freeze("HIDDEN-RING")
    elif mutation == "white_symbol":
        ring.dxf.color = 0
        symbol.dxf.true_color = 0xFFFFFF
    elif mutation == "transparent_symbol":
        ring.dxf.transparency = 0x01000000
        symbol.transparency = 1
    elif mutation == "bylayer_white_symbol":
        symbol.dxf.true_color = 0xFFFFFF
    elif mutation == "bylayer_transparent_symbol":
        symbol.transparency = 1
    elif mutation == "byblock_opaque_symbol":
        ring.dxf.color = 0
        ring.dxf.transparency = 0x01000000
        symbol.dxf.true_color = 0x000000
        symbol.transparency = 0
    elif mutation == "byobject_opaque_circle":
        layer = document.layers.new("WHITE-TRANSPARENT")
        layer.dxf.true_color = 0xFFFFFF
        layer.transparency = 1
        ring.dxf.layer = layer.dxf.name
        ring.dxf.true_color = 0x000000
        ring.transparency = 0
    elif mutation == "dot":
        dot.dxf.center = (*centre, 0.)
    elif mutation == "inward":
        points = [port, centre, (centre[0], points[1][1]), *points[1:]]
    elif mutation == "zero_segment":
        points.insert(1, points[0])
    leader.set_points(points, format="xy")
    # Exercise producer visibility separately. Never use its port list as the
    # oracle's expected contour or as the manually constructed leader target.
    from app.services.generators.discipline_dxf_package import _power_circle_outline_targets

    ports, _ = _power_circle_outline_targets(symbol, viewport)
    if mutation in {"hidden_circle", "white_circle", "transparent_circle", "frozen_circle_layer", "white_symbol", "transparent_symbol"}:
        assert not ports
    else:
        assert len(ports) == 8
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    errors = _power_device_annotation_errors(reopened, {**asdict(sheet), "viewport_scale": "1:150"},
                                             {"own-device": "R-01"}, {"own-device": "receptacle"})
    if mutation in {None, "bylayer_white_symbol", "bylayer_transparent_symbol", "byblock_opaque_symbol", "byobject_opaque_circle"}:
        assert not errors, errors
    else:
        assert any("device=own-device" in error for error in errors), errors
        if mutation == "inward":
            assert any("source outline" in error for error in errors), errors
        elif mutation == "zero_segment":
            assert any("zero-length leader segment" in error for error in errors), errors


@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("building_rotation", (0, 90, 37))
@pytest.mark.parametrize("subdivided", (False, True))
@pytest.mark.parametrize("mutation", (None, "missing", "shifted", "hidden", "frozen", "nonplot", "invalid_crop", "missing_layout", "invalid_final_crop", "missing_final_crop_bounds"))
def test_wet_detail_parity_requires_neighbor_owned_wall_ink(
    twist: int, building_rotation: int, subdivided: bool, mutation: str | None,
) -> None:
    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    viewport = document.layouts.new("P-701").add_viewport(
        center=(120, 100), size=(220, 170),
        view_center_point=(2000, 1500) if twist == 0 else (-1500, 2000),
        view_height=5000,
    )
    viewport.dxf.view_twist_angle = twist
    modelspace = document.modelspace()
    walls = []
    for sheet_id in ("P-201", "P-701"):
        layer = f"A-WALL-{sheet_id}"
        document.layers.new(layer)
        room = modelspace.add_lwpolyline([(0, 0), (4000, 0), (4000, 3000), (0, 3000)], close=True)
        room.set_xdata("SCAFFOLD", [(1000, f"cad_sheet_id={sheet_id}"),
            (1000, "room_id=bath-1"), (1000, "source_layer=A-ROOM")])
        for start, end in (((-2000, 1000), (9000, 1000)), ((1500, -4000), (1500, 8000))):
            wall = modelspace.add_line(start, end, dxfattribs={"layer": layer})
            wall.set_xdata("SCAFFOLD", [(1000, f"cad_sheet_id={sheet_id}"),
                (1000, "room_id=living-1"), (1000, "source_layer=A-WALL")])
            if sheet_id == "P-701":
                walls.append(wall)
        if sheet_id == "P-201":
            segments = [((8000, 8100), (9000, 8100))]
            if subdivided:
                # Visible in the wider viewport, but outside the source subdivision.
                segments.append(((0, 500), (0, 2500)))
            for start, end in segments:
                outside = modelspace.add_line(start, end, dxfattribs={"layer": layer})
                outside.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=P-201"),
                    (1000, "room_id=living-1"), (1000, "source_layer=A-WALL")])
    if mutation == "missing":
        modelspace.delete_entity(walls[0])
    elif mutation == "shifted":
        walls[0].translate(0, 25, 0)
    elif mutation == "hidden":
        walls[0].dxf.invisible = 1
    elif mutation == "frozen":
        viewport.freeze("A-WALL-P-701")
    elif mutation == "nonplot":
        document.layers.get("A-WALL-P-701").dxf.plot = 0
    world = Matrix44.z_rotate(math.radians(-building_rotation))
    for entity in modelspace:
        entity.transform(world)
    center = world.transform((2000, 1500, 0))
    viewport.dxf.view_center_point = ((center.x, center.y) if twist == 0 else (-center.y, center.x))
    if mutation == "missing_layout":
        document.layouts.delete("P-701")
    stream = io.StringIO()
    document.write(stream)
    delivered = ezdxf.read(io.StringIO(stream.getvalue()))
    detail = {"sheet_id": "P-701", "model_kind": "wet_room_detail", "floor_number": 1,
              "viewport_crop_source_id": "bath-1"}
    if subdivided:
        detail["viewport_crop_bounds_mm"] = (700, 200, 3000, 2800)
    if mutation == "invalid_crop":
        detail["viewport_crop_bounds_mm"] = (700, 200, float("nan"), 2800)
    elif mutation == "invalid_final_crop":
        detail["viewport_crop"] = {"bounds_mm": (0, 0, float("nan"), 3000)}
    elif mutation == "missing_final_crop_bounds":
        detail["viewport_crop"] = {"source_id": "bath-1"}
    checks, errors = [], []
    _verify_plan_coordinate_parity(
        documents={"A-ARCH.dxf": ezdxf.new(), "P-SANITARY.dxf": delivered},
        contracts={"A-ARCH.dxf": {"sheets": []}, "P-SANITARY.dxf": {"sheets": [
            {"sheet_id": "P-201", "model_kind": "sanitary_plan", "floor_number": 1}, detail,
        ]}}, sanitary_fixture_types=frozenset(), tolerance_mm=1,
        building_rotation_deg=building_rotation,
        checks=checks, errors=errors,
    )
    check = next(row for row in checks if row["check"] == "P-SANITARY.dxf:P-701:detail_wcs_coordinate_parity")
    assert check["pass"] is (mutation is None), (twist, building_rotation, subdivided, mutation, check, errors)
    if mutation == "missing_layout":
        assert any("P-701" in error and "missing" in error.lower() for error in errors)


def _sanitary_schedule_source() -> dict:
    return {"model_hash": "local-schedule-test", "composition": {
        "floors": [{"floor_number": 1, "rooms": [{"id": "bath-1", "name":
            "Accessible guest bathroom beside the north entrance and service corridor"}]}],
        "fixtures": [{"fixture_id": "basin-1", "fixture_type": "lavatory", "room_id": "bath-1",
            "floor_number": 1, "catalog_ref": "BASIN-650-NORTH", "drain_size_mm": 50,
            "supply_size_mm": 15, "vent_size_mm": 50, "dfu": 1, "wsfu": 1,
            "source_status": "explicit_design_input", "source_ref": {"display_id": "L01-LAV-01"}}],
        "routes": [{"source_route_id": "water-1", "route_type": "supply_cold", "floor_number": 1,
            "diameter_mm": 15, "slope_percent": None, "material": "Copper Type L",
            "direction_label": "to fixture", "source_status": "derived_preliminary",
            "source_ref": {"display_id": "L01-CW-01"}}],
    }}


def test_sanitary_fixture_schedule_prints_full_names_not_type_codes() -> None:
    from app.services.generators.discipline_dxf_package import _fixture_pipe_schedule_rows

    fixture_rows, _, _, _ = _fixture_pipe_schedule_rows(_sanitary_schedule_source())
    assert "Wash basin" in fixture_rows[0], fixture_rows[0]


def test_sanitary_schedule_does_not_ellipsis_source_room_names() -> None:
    from app.services.generators.discipline_dxf_package import _draw_schedule_for_sheet

    source = _sanitary_schedule_source()
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    sheet = CadSheetContract("P-601", "P-601", "FIXTURE SCHEDULE", "fixture_schedule",
                             None, (), "explicit_design_input", "NTS")
    _draw_schedule_for_sheet(document, document.modelspace(), sheet=sheet, discipline="sanitary",
                             drawing_set_payload=source, electrical_topology=None)
    printed = [entity.plain_text() if entity.dxftype() == "MTEXT" else entity.dxf.text
               for entity in document.modelspace() if entity.dxftype() in {"TEXT", "MTEXT"}]
    assert not any("..." in text for text in printed), printed
    room_name = source["composition"]["floors"][0]["rooms"][0]["name"]
    assert room_name in " ".join(" ".join(text.split()) for text in printed)


def _serialized_sanitary_schedules(source: dict):
    from dataclasses import asdict
    from app.services.generators.discipline_dxf_package import _draw_schedule_for_sheet
    from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation

    presentation = build_sanitary_schedule_presentation(source)
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    sheets = []
    for index, page in enumerate(presentation.pages):
        sheet = CadSheetContract(page.sheet_id, page.sheet_id, page.title, page.model_kind, None,
                                 (), "explicit_design_input", "NTS", page_number=page.page_number,
                                 page_count=page.page_count, gap_codes=page.gap_codes)
        sheets.append(asdict(sheet))
        cursor = len(list(document.modelspace()))
        _draw_schedule_for_sheet(document, document.modelspace(), sheet=sheet, discipline="sanitary",
                                 drawing_set_payload=source, electrical_topology=None,
                                 sanitary_presentation=presentation)
        for entity in list(document.modelspace())[cursor:]:
            entity.translate(index * 100000, 0, 0)
        layout = document.layouts.new(page.sheet_id)
        layout.add_viewport(center=(210, 182.5), size=(400, 215), view_center_point=(21000+index*100000, 18250),
                            view_height=21500, status=2)
    stream = io.StringIO()
    document.write(stream)
    return ezdxf.read(io.StringIO(stream.getvalue())), {"sheets": sheets}


@pytest.mark.parametrize("mutation", [None, "wrong_name", "wrong_room", "wrong_catalog", "wrong_dfu",
    "wrong_qty", "wrong_system", "wrong_slope", "missing_field", "duplicate_cell", "hidden_text",
    "small_text", "clipped_text", "left_number", "cross_border", "viewport_shrink",
    "hidden_header", "missing_header", "wrong_header", "small_header", "missing_note", "hidden_note", "wrong_note"])
def test_sanitary_schedule_oracle_reads_printed_fields_and_real_cell_bounds(mutation) -> None:
    from app.services.generators.cad_truth_gate import _verify_sanitary_schedule_content, _xdata_mapping

    source = _sanitary_schedule_source()
    document, contract = _serialized_sanitary_schedules(source)
    texts = {(data.get("cad_sheet_id"), data.get("schedule_field")): entity
             for entity in document.modelspace() if entity.dxftype() == "MTEXT"
             and (data := _xdata_mapping(entity)).get("fixture_id")}
    target = texts[("P-601", "DFU")]
    if mutation in {"wrong_name", "wrong_room", "wrong_catalog", "wrong_dfu", "wrong_qty"}:
        field, value = {"wrong_name": ("TYPE", "Shower"), "wrong_room": ("ROOM", "Bedroom"),
                        "wrong_catalog": ("CATALOG", "BASIN-999"), "wrong_dfu": ("DFU", "9"),
                        "wrong_qty": ("QTY", "2")}[mutation]
        texts[("P-601", field)].text = value
    elif mutation in {"wrong_system", "wrong_slope"}:
        field = "SYSTEM" if mutation == "wrong_system" else "SLOPE"
        row = next(entity for entity in document.modelspace() if entity.dxftype() == "MTEXT"
                   and _xdata_mapping(entity).get("route_id") and _xdata_mapping(entity).get("schedule_field") == field)
        row.text = "Vent pipe" if mutation == "wrong_system" else "2"
    elif mutation == "missing_field":
        document.modelspace().delete_entity(texts[("P-601", "CATALOG")])
    elif mutation == "duplicate_cell":
        document.modelspace().add_entity(target.copy())
    elif mutation == "hidden_text":
        target.dxf.invisible = 1
    elif mutation == "small_text":
        target.dxf.char_height = 100
    elif mutation == "clipped_text":
        target.translate(100000, 0, 0)
    elif mutation == "left_number":
        target.dxf.attachment_point = 4
        target.text = "1"
    elif mutation == "cross_border":
        target.translate(0, 1200, 0)
    elif mutation == "viewport_shrink":
        viewport = next(row for row in document.layouts.get("P-601").query("VIEWPORT") if row.dxf.id > 1)
        viewport.dxf.view_height *= 2
    elif mutation in {"hidden_header", "missing_header", "wrong_header", "small_header"}:
        header = next(entity for entity in document.modelspace() if entity.dxftype() == "MTEXT"
                      and _xdata_mapping(entity).get("cad_sheet_id") == "P-602"
                      and _xdata_mapping(entity).get("header") == "true"
                      and _xdata_mapping(entity).get("schedule_field") == "SLOPE")
        if mutation == "missing_header":
            document.modelspace().delete_entity(header)
        elif mutation == "hidden_header":
            header.dxf.invisible = 1
        elif mutation == "small_header":
            header.dxf.char_height = 100
        else:
            header.text = "Length (m)"
    elif mutation in {"missing_note", "hidden_note", "wrong_note"}:
        note = next(entity for entity in document.modelspace() if entity.dxftype() == "MTEXT"
                    and _xdata_mapping(entity).get("cad_sheet_id") == "P-602"
                    and _xdata_mapping(entity).get("schedule_field") == "SCHEDULE_NOTE")
        if mutation == "missing_note":
            document.modelspace().delete_entity(note)
        elif mutation == "hidden_note":
            note.dxf.invisible = 1
        else:
            note.text = "All quantities verified for construction"
    checks, errors = [], []
    _verify_sanitary_schedule_content(document=document, file_name="P-SANITARY.dxf",
                                     composition=source["composition"], contract=contract, checks=checks, errors=errors)
    assert all(row["pass"] for row in checks) is (mutation is None), errors
    assert bool(errors) is (mutation is not None)
    if errors:
        assert "P-SANITARY.dxf" in errors[0]


def test_sanitary_schedule_dense_inventory_continues_without_omitting_source_rows() -> None:
    from app.services.generators.cad_truth_gate import _verify_sanitary_schedule_content
    from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation

    source = _sanitary_schedule_source()
    original = source["composition"]["fixtures"][0]
    source["composition"]["fixtures"] = [{**deepcopy(original), "fixture_id": f"basin-{index}",
        "source_ref": {"display_id": f"L01-LAV-{index:02d}"}} for index in range(1, 46)]
    frozen = deepcopy(source)
    presentation = build_sanitary_schedule_presentation(source)
    assert source == frozen
    assert build_sanitary_schedule_presentation(source) == presentation
    pages = [page for page in presentation.pages if page.model_kind == "fixture_schedule"]
    assert len(pages) > 1
    assert pages[0].sheet_id == "P-601" and pages[1].sheet_id == "P-601-02"
    assert all(page.page_count == len(pages) for page in pages)
    document, contract = _serialized_sanitary_schedules(source)
    checks, errors = [], []
    _verify_sanitary_schedule_content(document=document, file_name="P-SANITARY.dxf",
                                     composition=source["composition"], contract=contract, checks=checks, errors=errors)
    assert all(row["pass"] for row in checks), errors


def test_sanitary_schedule_does_not_split_oversize_numeric_values_into_digits() -> None:
    from app.services.generators.sanitary_schedule_presentation import build_sanitary_schedule_presentation

    source = _sanitary_schedule_source()
    source["composition"]["fixtures"][0]["dfu"] = 123456789012345
    with pytest.raises(ValueError, match="DFU.*single line"):
        build_sanitary_schedule_presentation(source)


def test_sanitary_schedule_preserves_source_significant_digits() -> None:
    from app.services.generators.sanitary_schedule_presentation import schedule_rows

    source = _sanitary_schedule_source()
    source["composition"]["fixtures"][0]["wsfu"] = 1.234567
    rows, _ = schedule_rows(source)
    assert rows[0].values[8] == "1.234567"
    document, contract = _serialized_sanitary_schedules(source)
    from app.services.generators.cad_truth_gate import _verify_sanitary_schedule_content
    checks, errors = [], []
    _verify_sanitary_schedule_content(document=document, file_name="P-SANITARY.dxf",
                                     composition=source["composition"], contract=contract, checks=checks, errors=errors)
    assert all(row["pass"] for row in checks), errors


def _sanitary_native_pdf_fixture(mutation: str = "valid") -> tuple[bytes, bytes, list[str]]:
    """Independent PDF mechanics with embedded glyphs, not AutoCAD/live proof."""
    from pathlib import Path
    import pymupdf
    import reportlab
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont
    from app.services.generators.cad_truth_gate import _xdata_mapping

    source = _sanitary_schedule_source()
    source["composition"]["floors"][0]["rooms"][0]["name"] = "Guest bathroom"
    document, _contract = _serialized_sanitary_schedules(source)
    document.layouts.delete("Layout1")
    pdf = pymupdf.open()
    point = 72 / 25.4
    font_path = Path(reportlab.__file__).parent / "fonts/Vera.ttf"
    font = TTFont(font_path)
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    pen = BoundsPen(glyphs)
    glyphs[cmap[ord("H")]].draw(pen)
    cap = pen.bounds[3] - pen.bounds[1]
    sheet_ids = document.layouts.names_in_taborder()[1:]
    title = document.blocks.new("TEST-SCHEDULE-TITLE")
    title.add_lwpolyline([(230, 10), (410, 10), (410, 65), (230, 65)], close=True,
                        dxfattribs={"layer": "X-TBLK"})
    for index, sheet in enumerate(sheet_ids):
        document.layout(sheet).add_blockref(title.name, (0, 0))
        page = pdf.new_page(width=420 * point, height=297 * point)
        title_layer = pdf.add_ocg("X-TBLK")
        hidden_layer = pdf.add_ocg("Hidden schedule text", on=False) if mutation == "hidden_pdf_layer" else 0
        page.insert_font(fontname="ScheduleFixture", fontfile=str(font_path))
        def pdf_xy(x: float, y: float) -> tuple[float, float]:
            return ((x / 100 - index * 1000 - 5) * point, (297 - y / 100 - .15) * point)
        page.draw_rect(pymupdf.Rect(225 * point, (297 - 65 - .15) * point,
                                    405 * point, (297 - 10 - .15) * point), color=(0, 0, 0), oc=title_layer)
        for entity in document.modelspace():
            data = _xdata_mapping(entity)
            if data.get("cad_sheet_id") != sheet or not data.get("schedule_field"):
                continue
            target = sheet == "P-601" and data.get("fixture_id") and data["schedule_field"] == "DFU"
            hidden_header = mutation == "hidden_header" and sheet == "P-602" and data.get("header") == "true"
            if entity.dxftype() == "LWPOLYLINE":
                points = [pdf_xy(x, y) for x, y in entity.get_points("xy")]
                rect = pymupdf.Rect(min(x for x, y in points), min(y for x, y in points),
                                     max(x for x, y in points), max(y for x, y in points))
                if target and mutation == "missing_grid":
                    continue
                if target and mutation == "shifted_grid":
                    rect += (2 * point, 0, 2 * point, 0)
                page.draw_rect(rect, color=(0, 0, 0))
            elif entity.dxftype() == "MTEXT":
                if (target and mutation == "missing_text") or hidden_header:
                    continue
                lines = entity.plain_text().splitlines()
                if target and mutation == "wrong_value":
                    lines = ["9"]
                x, y = pdf_xy(entity.dxf.insert.x, entity.dxf.insert.y)
                if target and mutation == "shifted_number":
                    x += 2 * point
                if target and mutation == "tiny_text":
                    factor = 1 * point / cap
                else:
                    factor = float(entity.dxf.char_height) / 100 * point / cap
                for line_index, line in enumerate(lines):
                    advance, boxes = 0, []
                    for character in line:
                        name = cmap[ord(character)]
                        pen = BoundsPen(glyphs)
                        glyphs[name].draw(pen)
                        if pen.bounds:
                            boxes.append((pen.bounds[0] + advance, pen.bounds[1], pen.bounds[2] + advance, pen.bounds[3]))
                        advance += font["hmtx"][name][0]
                    ink_center_x = (min(b[0] for b in boxes) + max(b[2] for b in boxes)) / 2
                    ink_center_y = (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
                    centered = entity.dxf.attachment_point == 5
                    origin_x = x - ink_center_x * factor if centered else x
                    line_y = y + (line_index - (len(lines) - 1) / 2) * 4.25 * point
                    page.insert_text((origin_x, line_y + ink_center_y * factor), line,
                                     fontname="helv" if target and mutation == "font_missing" else "ScheduleFixture",
                                     fontsize=font["head"].unitsPerEm * factor,
                                     color=(1, 1, 1) if target and mutation == "white_text" else (0, 0, 0),
                                     oc=hidden_layer if target else 0)
    stream = io.StringIO()
    document.write(stream)
    body = pdf.tobytes()
    pdf.close()
    return stream.getvalue().encode(), body, sheet_ids


@pytest.mark.parametrize("mutation", ["valid", "wrong_value", "tiny_text", "missing_text", "missing_grid",
                                      "shifted_grid", "shifted_number", "white_text", "font_missing", "hidden_header", "hidden_pdf_layer"])
def test_sanitary_native_schedule_reads_actual_pdf_glyphs_and_grid(mutation: str) -> None:
    from app.services.generators.sanitary_schedule_native_proof import build_native_sanitary_schedule_report

    dxf, pdf, sheets = _sanitary_native_pdf_fixture(mutation)
    result = build_native_sanitary_schedule_report(dxf, pdf, sheets)
    assert result["source_dxf_sha256"] == hashlib.sha256(dxf).hexdigest()
    assert result["native_pdf_sha256"] == hashlib.sha256(pdf).hexdigest()
    assert result["verdict"] == ("PASS" if mutation == "valid" else "FAIL"), result["errors"]
    assert bool(result["errors"]) is (mutation != "valid")
    assert len(result["sheets"]) == 2


@pytest.fixture(autouse=True)
def seed_roles() -> None:
    """Keep pure CAD contract tests independent from DB role seeding."""


@pytest.mark.parametrize("mutation", [None, "move_switch", "drop_switch", "swap_device_ids"])
def test_device_coordinate_oracle_checks_switch_shape_and_each_device_identity(mutation) -> None:
    """Independent oracle mechanics, not native/full-house acceptance evidence."""
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    shapes = []
    rows = [{"id": "light-1", "circuit_id": "C-01", "x_mm": 100, "y_mm": 200},
            {"id": "switch-1", "circuit_id": "C-01", "x_mm": 300, "y_mm": 400}]
    for row, marker in zip(rows, ("RCP_LIGHT", "RCP_SWITCH"), strict=True):
        shape = document.modelspace().add_circle((row["x_mm"], row["y_mm"]), radius=100)
        shape.set_xdata(APPID_SCAFFOLD, [(1000, marker), (1000, f"device_id={row['id']}"),
                                       (1000, "circuit_id=C-01")])
        shapes.append(shape)
    baseline_checks, baseline_errors = [], []
    _verify_device_coordinates(document=document, file_name="E-ELECTRICAL.dxf", devices=rows,
        tolerance_mm=1, building_rotation_deg=0, checks=baseline_checks, errors=baseline_errors)
    assert baseline_checks[0]["pass"] and not baseline_errors
    if mutation == "move_switch":
        shapes[1].dxf.center = (310, 400, 0)
    elif mutation == "drop_switch":
        document.modelspace().delete_entity(shapes[1])
    elif mutation == "swap_device_ids":
        for shape, marker, device_id in zip(shapes, ("RCP_LIGHT", "RCP_SWITCH"),
                                            ("switch-1", "light-1"), strict=True):
            shape.set_xdata(APPID_SCAFFOLD, [(1000, marker), (1000, f"device_id={device_id}"),
                                           (1000, "circuit_id=C-01")])
    checks, errors = [], []
    _verify_device_coordinates(document=document, file_name="E-ELECTRICAL.dxf", devices=rows,
        tolerance_mm=1, building_rotation_deg=0, checks=checks, errors=errors)
    assert checks[0]["pass"] is (mutation is None), errors
    assert bool(errors) is (mutation is not None)


def test_device_coordinate_parity_accepts_only_submicroscopic_view_roundoff() -> None:
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    model = document.modelspace()
    document.blocks.new("POWER")
    rows = [{"id": "light-1", "circuit_id": "C-01", "x_mm": 333.3, "y_mm": 5443.6},
            {"id": "light-2", "circuit_id": "C-01", "x_mm": 1333.3, "y_mm": 7443.6}]
    copies = []
    for row in rows:
        tags = [(1000, f"device_id={row['id']}"), (1000, "circuit_id=C-01")]
        circle = model.add_circle((row["x_mm"], row["y_mm"]), 50)
        circle.set_xdata(APPID_SCAFFOLD, [(1000, "RCP_LIGHT"), *tags])
        copied = model.add_blockref("POWER", (row["x_mm"] + 5e-12, row["y_mm"] - 5e-12))
        copied.set_xdata(APPID_SCAFFOLD, [(1000, "DEVICE"), *tags])
        copies.append(copied)
    def errors() -> list[str]:
        checks, issues = [], []
        _verify_device_coordinates(document=document, file_name="E-ELECTRICAL.dxf", devices=rows,
            tolerance_mm=1, building_rotation_deg=0, checks=checks, errors=issues)
        return issues
    assert not errors(), "Floating roundoff in another source-bound view is not an extra device"
    copies[0].dxf.insert = (rows[0]["x_mm"] + 1.01, rows[0]["y_mm"], 0)
    assert errors(), "A shifted copy must fail even when its other view remains correct"
    copies[0].dxf.insert = (rows[0]["x_mm"], rows[0]["y_mm"], 0)
    extra = model.add_circle((2333.3, 7443.6), 50)
    extra.set_xdata(APPID_SCAFFOLD, [(1000, "RCP_LIGHT"), (1000, "device_id=unexpected"),
                                   (1000, "circuit_id=C-01")])
    assert errors(), "Same-circuit extra geometry must not be dismissed as another view"


def test_solved_roof_gaps_remain_visible_on_roof_elevations_and_sections() -> None:
    drawing = _drawing_payload(structural=False)
    codes = {"ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT", "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"}
    drawing["composition"]["roof"] = {"planes": [{"id": "R1", "properties": {"gaps": sorted(codes)}}]}
    package = build_cad_package_contract(drawing)
    architecture = next(file for file in package.files if file.discipline == "architecture")
    assert codes <= {gap.code for gap in architecture.gaps}
    assert architecture.final_status == "NEEDS_ENGINEER_INPUT"
    for sheet in architecture.sheets:
        if sheet.model_kind in {"roof_plan", "building_elevations", "building_section"}:
            assert codes <= set(sheet.gap_codes)
            assert sheet.source_status == "needs_engineer_input"


@pytest.mark.parametrize(
    ("denominator", "bar_width_mm"), [(25, 200.0), (50, 100.0), (100, 50.0)],
)
@pytest.mark.parametrize("twist", [0.0, 90.0])
def test_metrology_gate_mechanics_allow_exact_scale_and_native_standard_plot(
    denominator: int,
    bar_width_mm: float,
    twist: float,
) -> None:
    """Gate mechanics only: generated rectangles are not house/native proof."""
    document = ezdxf.new()
    document.layers.add("X-SCBAR")
    layout = document.layout()
    layout.page_setup(size=(420.0, 297.0), scale=(1, 1), units="mm")
    layout.set_plot_type(5)
    layout.use_standard_scale(True)
    layout.dxf.standard_scale_type = 16
    viewport = layout.add_viewport(
        center=(200.0, 150.0),
        size=(300.0, 200.0),
        view_center_point=(0, 0),
        view_height=denominator * 200.0,
        dxfattribs={"status": 1, "view_twist_angle": twist},
    )
    viewport.dxf.id = 2
    for i in range(5):
        left, right = 10.0 + i * bar_width_mm / 5, 10.0 + (i + 1) * bar_width_mm / 5
        layout.add_lwpolyline(
            [(left, 10), (right, 10), (right, 15), (left, 15)],
            close=True,
            dxfattribs={"layer": "X-SCBAR"},
        )
    for i in range(6):
        tick = layout.add_text(str(i), dxfattribs={"layer": "X-SCBAR"})
        tick.set_placement((10.0 + i * bar_width_mm / 5, 6.0), align=TextEntityAlignment.CENTER)
    layout.add_text(f"m SCALE 1:{denominator}", dxfattribs={"layer": "X-SCBAR"}).set_placement(
        (13.0 + bar_width_mm, 6.0)
    )
    checks, errors = [], []
    _verify_sheet_metrology(
        layout=layout,
        sheet={"sheet_id": "TEST", "scale": f"1:{denominator}"},
        summary={
            "viewport_scale": f"1:{denominator}",
            "display_scale": f"1:{denominator}",
        },
        title_scale=f"1:{denominator}",
        file_name="TEST.dxf",
        checks=checks,
        errors=errors,
    )
    assert not errors
    assert len(checks) == 3 and all(check["pass"] for check in checks)
    assert checks[2]["evidence"]["expected_width_mm"] == pytest.approx(bar_width_mm, abs=1e-6)


def _native_scale_pdf_fixture(mutation=None, paper_size=(420, 297)):
    """Synthetic PDF proves reader mechanics, not a real AutoCAD plot."""
    document = ezdxf.new()
    document.layers.add("X-SCBAR")
    document.layouts.rename("Layout1", "T-001")
    layout = document.layout("T-001")
    layout.page_setup(size=paper_size, scale=(1, 1), units="mm")
    viewport = layout.add_viewport(
        center=(200, 150), size=(300, 200), view_center_point=(0, 0),
        view_height=10_000 if mutation != "wrong_viewport" else 12_000,
        dxfattribs={"status": 1},
    )
    viewport.dxf.id = 2
    for index in range(0 if mutation == "nts_empty" else 5):
        left = 10 + index * 20
        right = left + (22 if mutation == "wrong_source_bar" else 20)
        layout.add_lwpolyline([(left, 10), (right, 10), (right, 15), (left, 15)],
                             close=True, dxfattribs={"layer": "X-SCBAR"})
    stream = io.StringIO()
    document.write(stream)
    points_per_mm = 72 / 25.4
    pdf = fitz.open()
    page = pdf.new_page(width=(400 if mutation == "page_fit" else paper_size[0]) * points_per_mm,
                        height=paper_size[1] * points_per_mm)
    layer = pdf.add_ocg("X-SCBAR")
    for index in range(0 if mutation == "nts_empty" else 4 if mutation == "segment_missing" else 5):
        left = 10 + index * (21 if mutation == "bar_scaled" else 20)
        right = left + (21 if mutation == "bar_scaled" else 20)
        page.draw_rect(fitz.Rect(left * points_per_mm, (paper_size[1]-17) * points_per_mm,
                                 right * points_per_mm, (paper_size[1]-12) * points_per_mm),
                       color=(1, 1, 1) if mutation == "white_bar" else (0, 0, 0), oc=layer)
    pdf_bytes = pdf.tobytes()
    pdf.close()
    return stream.getvalue().encode("utf-8"), pdf_bytes, [
        {"sheet_id": "T-001", "viewport_scale": "1:50",
         "display_scale": "NTS" if mutation in {"nts_bar", "nts_empty"} else "1:50"}]


@pytest.mark.parametrize(
    "mutation", [None, "nts_empty", "bar_scaled", "segment_missing", "white_bar", "page_fit", "wrong_viewport", "wrong_source_bar", "nts_bar"],
)
def test_native_scale_reader_measures_pdf_vectors_not_declared_scale(mutation) -> None:
    result = build_native_scale_report(*_native_scale_pdf_fixture(mutation))
    assert result["verdict"] == ("PASS" if mutation in {None, "nts_empty"} else "FAIL"), result
    if mutation is None:
        assert result["checks"][0]["measured_width_mm"] == pytest.approx(100, abs=0.01)
    elif mutation != "nts_empty":
        assert result["errors"]


@pytest.mark.parametrize("mutation", (None, "undeclared", "wrong_pdf_size", "wrong_dxf_size", "wrong_scale", "wrong_scope"))
def test_native_a2_reader_requires_actual_paper_and_approved_overview(mutation):
    """Synthetic controls test the reader, not native acceptance."""
    dxf, pdf, sheets = _native_scale_pdf_fixture(paper_size=(594, 420))
    document = ezdxf.read(io.StringIO(dxf.decode()))
    viewport = next(v for v in document.layout("T-001").query("VIEWPORT") if v.dxf.id > 1)
    viewport.dxf.view_height = viewport.dxf.height * 100
    # Keep the100mm synthetic scale bar meaningful at1:100: it represents10m
    # before mutation; redraw it to the required5m/50mm below.
    layout = document.layout("T-001")
    for index, segment in enumerate(layout.query('LWPOLYLINE[layer=="X-SCBAR"]')):
        x = 10+index*10
        segment.set_points([(x,10), (x+10,10), (x+10,15), (x,15)])
    ppm = 72/25.4
    page_doc = fitz.open()
    page = page_doc.new_page(width=(420 if mutation == "wrong_pdf_size" else 594)*ppm,
                             height=(297 if mutation == "wrong_pdf_size" else 420)*ppm)
    layer = page_doc.add_ocg("X-SCBAR")
    for index in range(5):
        page.draw_rect(fitz.Rect((10+index*10)*ppm, page.rect.height-15*ppm,
                                 (20+index*10)*ppm, page.rect.height-10*ppm), color=(0,0,0), oc=layer)
    document.layers.add("A-WALL-F1")
    document.modelspace().add_lwpolyline([(-1000,-1000), (1000,-1000), (1000,1000), (-1000,1000)],
        close=True, dxfattribs={"layer":"A-WALL-F1"})
    wall_layer = page_doc.add_ocg("A-WALL-F1")
    page.draw_rect(fitz.Rect(190*ppm, page.rect.height-160*ppm,
                             210*ppm, page.rect.height-140*ppm), color=(0,0,0), oc=wall_layer)
    pdf = page_doc.tobytes()
    page_doc.close()
    sheets[0].update(model_kind="power_plan", power_annotation_mode="linked_overview",
        viewport_scale="1:100", display_scale="1:100", active_layers=["A-WALL-F1"], viewport_policy={
            "paper_format": "A2", "preferred_scale": 100, "allowed_scales": [100]})
    if mutation == "undeclared":
        sheets[0]["viewport_policy"].pop("paper_format")
    elif mutation == "wrong_dxf_size":
        layout.dxf.paper_width = 420
        layout.dxf.paper_height = 297
    elif mutation == "wrong_scale":
        viewport.dxf.view_height = viewport.dxf.height * 150
    elif mutation == "wrong_scope":
        sheets[0]["model_kind"] = "panel_load_schedule"
    stream = io.StringIO()
    document.write(stream)
    result = build_native_scale_report(stream.getvalue().encode(), pdf, sheets)
    assert result["verdict"] == ("PASS" if mutation is None else "FAIL"), result["errors"]


def _native_model_pdf_fixture(mutation=None):
    """Known wall dimensions, independently printed synthetic vector controls."""
    dxf, pdf_bytes, sheets = _native_scale_pdf_fixture()
    document = ezdxf.read(io.StringIO(dxf.decode()))
    document.layers.add("A-WALL-F1")
    corners = [(-2500, -1500), (2500, -1500), (2500, 1500), (-2500, 1500)]
    pairs = list(zip(corners, corners[1:] + corners[:1]))
    if mutation == "one_axis":
        pairs = pairs[:1]
    for a, b in pairs:
        document.modelspace().add_line(a, b, dxfattribs={"layer": "A-WALL-F1"})
    if mutation == "rotation":
        document.layout("T-001").query("VIEWPORT")[-1].dxf.view_twist_angle = 90
    stream = io.StringIO()
    document.write(stream)
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    oc = pdf.add_ocg("OTHER" if mutation == "wrong_layer" else "A-WALL-F1")
    ppm = 72 / 25.4

    def native(point):
        x, y = point
        if mutation == "rotation":
            x, y = -y, x
        denominator = 48 if mutation == "scaled" else 50
        # Synthetic bar registration: DXF y=10 is printed at PDF y=285.
        return fitz.Point((200 + x / denominator + (2 if mutation == "shifted" else 0)) * ppm,
                          (297 - (150 + y / denominator + 2)) * ppm)

    for index, (a, b) in enumerate(pairs):
        if mutation == "missing" and index == 0:
            continue
        pdf[0].draw_line(native(a), native(b), color=(1, 1, 1) if mutation == "white" else (0, 0, 0), oc=oc)
    native_bytes = pdf.tobytes()
    pdf.close()
    source = stream.getvalue().encode()
    sheets[0].update(model_kind="floor_plan", active_layers=["A-WALL-F1"])
    return source, native_bytes, sheets


@pytest.mark.parametrize("mutation", [None, "rotation", "scaled", "shifted", "missing", "wrong_layer", "white", "one_axis"])
def test_native_model_scale_cannot_pass_from_correct_paper_bar_alone(mutation):
    source, native_bytes, sheets = _native_model_pdf_fixture(mutation)
    # Explicitly demonstrate the former blind spot: the unchanged bar still passes.
    bar_only = build_native_scale_report(source, native_bytes,
                                       [{key: value for key, value in sheet.items() if key != "model_kind"}
                                        for sheet in sheets])
    assert bar_only["verdict"] == "PASS", bar_only
    report = build_native_scale_report(source, native_bytes, sheets)
    assert report["verdict"] == ("PASS" if mutation in {None, "rotation"} else "FAIL"), report
    assert report["model_checks"]
    if mutation not in {None, "rotation"}:
        assert any("CAD_NATIVE_MODEL_" in error and "T-001" in error for error in report["errors"])


def _native_parallel_wall_pdf_fixture(rotation=0, mutation=None):
    """Two real parallel edges constrain length and thickness independently."""
    source, pdf_bytes, sheets = _native_scale_pdf_fixture()
    document = ezdxf.read(io.StringIO(source.decode()))
    document.layers.add("A-WALL-F1")
    pairs = [((-2500, -150), (2500, -150)), ((-2500, 150), (2500, 150))]
    if mutation == "one_axis":
        pairs = pairs[:1]
    for a, b in pairs:
        document.modelspace().add_line(a, b, dxfattribs={"layer": "A-WALL-F1"})
    document.layout("T-001").query("VIEWPORT")[-1].dxf.view_twist_angle = rotation
    stream = io.StringIO()
    document.write(stream)
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    oc = pdf.add_ocg("A-WALL-F1")
    ppm = 72 / 25.4

    def native(point):
        x = point[0] / (48 if mutation == "long_scaled" else 50)
        if mutation == "precision_shortened":
            x *= (100 - .052837) / 100
        y = point[1] / 50 * (1.01 if mutation == "normal_scaled" else 1)
        if rotation:
            x, y = -y, x
        return fitz.Point((200 + x + (2 if mutation == "shifted" else 0)) * ppm,
                          (297 - (152 + y)) * ppm)

    for index, (a, b) in enumerate(pairs):
        if mutation == "missing" and index == 1:
            continue
        pdf[0].draw_line(native(a), native(b),
                         color=(1, 1, 1) if mutation == "white" else (0, 0, 0), oc=oc)
    sheets[0].update(model_kind="wet_room_detail", active_layers=["A-WALL-F1"])
    result = stream.getvalue().encode(), pdf.tobytes(), sheets
    pdf.close()
    return result


@pytest.mark.parametrize("rotation", [0, 90])
@pytest.mark.parametrize("mutation", [None, "normal_scaled", "long_scaled", "missing", "one_axis", "shifted", "white", "precision_shortened"])
def test_native_parallel_walls_prove_real_thickness_not_crop_span(rotation, mutation):
    report = build_native_scale_report(*_native_parallel_wall_pdf_fixture(rotation, mutation))
    assert report["checks"][0]["pass"], "correct paper bar cannot waive wrong model scale"
    assert report["verdict"] == ("PASS" if mutation is None else "FAIL"), report
    walls = report["model_checks"][0]
    assert walls["tolerance_mm"] == .05
    if mutation in {None, "normal_scaled"}:
        constraint = walls["parallel_wall_constraints"][0]
        assert constraint["expected_separation_mm"] == pytest.approx(6)
        assert constraint["measured_separation_mm"] == pytest.approx(6.06 if mutation else 6, abs=.001)
        assert constraint["pass"] is (mutation is None)
    if mutation == "normal_scaled":
        # Each endpoint error is only .03 mm; the actual thickness error is .06.
        assert all(row["pass"] for row in walls["measurements"])
        assert any("CAD_NATIVE_MODEL_WALL_SEPARATION" in error for error in report["errors"])
    if mutation == "precision_shortened":
        # A correct bar and in-tolerance endpoints must not waive 0.052837 mm length error.
        assert walls['parallel_wall_constraints'][0]['pass']
        assert all(row['endpoint_error_mm'] < .05 for row in walls['measurements'])
        assert all(not row['pass'] for row in walls['measurements'])
        assert all(abs(row['expected_length_mm'] - row['measured_length_mm']) > .05
                   for row in walls['measurements'])


@pytest.mark.parametrize("geometry", ["LINE", "LWPOLYLINE"])
@pytest.mark.parametrize("mutation", [None, "rotation", "scaled", "shifted", "missing", "white",
                                     "one_axis", "bulge", "native_crop", "wrong_native_crop",
                                     "hidden_clip", "nonrect_clip"])
def test_native_scale_reads_cropped_source_edges_without_fitting_model(geometry, mutation):
    """Hand-calculated visible endpoints; no renderer or reader clipping reuse."""
    source, pdf_bytes, sheets = _native_scale_pdf_fixture()
    document = ezdxf.read(io.StringIO(source.decode()))
    document.layers.add("A-WALL-F1")
    points = [(-10_000, -2500), (2500, -2500), (2500, 7000), (-10_000, 7000)]
    if mutation == "one_axis":
        points = points[:2]
    if geometry == "LINE":
        for a, b in zip(points, points[1:] + (points[:1] if len(points) > 2 else [])):
            document.modelspace().add_line(a, b, dxfattribs={"layer": "A-WALL-F1"})
    else:
        vertices = [(x, y, .1 if mutation == "bulge" and index == 0 else 0)
                    for index, (x, y) in enumerate(points)]
        document.modelspace().add_lwpolyline(vertices, format="xyb", close=len(points) > 2,
                                           dxfattribs={"layer": "A-WALL-F1"})
    viewport = document.layout("T-001").query("VIEWPORT")[-1]
    if mutation == "rotation":
        viewport.dxf.view_twist_angle = 90
        visible = [((2500, -5000), (2500, 2500)),
                   ((2500, 2500), (-7000, 2500)),
                   ((-7000, 2500), (-7000, -5000))]
    else:
        visible = [((-7500, -2500), (2500, -2500)),
                   ((2500, -2500), (2500, 5000))]
    if mutation == "one_axis":
        visible = visible[:1]
    stream = io.StringIO()
    document.write(stream)
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    oc = pdf.add_ocg("A-WALL-F1")
    ppm = 72 / 25.4

    def native(point):
        denominator = 48 if mutation == "scaled" else 50
        return fitz.Point((200 + point[0] / denominator + (2 if mutation == "shifted" else 0)) * ppm,
                          (297 - (152 + point[1] / denominator)) * ppm)

    draw_pairs = (list(zip(points, points[1:] + points[:1]))
                  if mutation in {"native_crop", "wrong_native_crop"} else visible)
    for index, (a, b) in enumerate(draw_pairs):
        if mutation == "missing" and index == 0:
            continue
        pdf[0].draw_line(native(a), native(b),
                         color=(1, 1, 1) if mutation == "white" else (0, 0, 0), oc=oc)
        if mutation in {"native_crop", "wrong_native_crop", "hidden_clip", "nonrect_clip"}:
            xref = pdf[0].get_contents()[-1]
            if mutation == "hidden_clip":
                crop = "0 0 1 1 re W n"
            elif mutation == "nonrect_clip":
                crop = "0 0 m 1200 0 l 0 900 l h W n"
            else:
                left = 51 if mutation == "wrong_native_crop" else 50
                crop = f"{left * ppm} {52 * ppm} {(350 - left) * ppm} {200 * ppm} re W n"
            pdf.update_stream(xref, b"q\n" + crop.encode() + b"\n" + pdf.xref_stream(xref) + b"\nQ")
    sheets[0].update(model_kind="sanitary_plan_zone", active_layers=["A-WALL-F1"])
    result = build_native_scale_report(stream.getvalue().encode(), pdf.tobytes(), sheets)
    pdf.close()
    assert result["checks"][0]["pass"], "paper bar is unchanged even when model ink is wrong"
    healthy = mutation in {None, "rotation", "native_crop"} or (mutation == "bulge" and geometry == "LINE")
    assert result["verdict"] == ("PASS" if healthy else "FAIL"), result
    walls = result["model_checks"][0]
    assert walls["tolerance_mm"] == .05
    if healthy:
        assert len(walls["measurements"]) == len(visible)
        assert sorted(row["expected_length_mm"] for row in walls["measurements"]) == pytest.approx(
            sorted(math.dist(a, b) / 50 for a, b in visible))
    else:
        assert any("CAD_NATIVE_MODEL_" in error and "T-001" in error for error in result["errors"])


@pytest.mark.parametrize("fixture_rotation,building_rotation", [(0, 0), (90, 0), (30, 90)])
@pytest.mark.parametrize("mutation", [None, "missing_overview", "missing_zone", "missing_detail",
                                     "partial_fixture", "shifted", "hidden", "clipped", "duplicate"])
def test_sanitary_crop_coverage_requires_visible_full_source_fixtures(fixture_rotation, building_rotation, mutation):
    """No generated house: a source-edge fixture belongs to the adjacent full zone."""
    from app.services.generators.sanitary_fixture_presentation import draw_fixture_contours
    document = ezdxf.new()
    document.appids.add(APPID_SCAFFOLD)
    document.layers.add("P-FIXT")
    rows = [
        {"fixture_id": "edge-basin", "fixture_type": "lavatory", "room_id": "bath", "floor_number": 1,
         "x_mm": 950, "y_mm": 500, "rotation_deg": fixture_rotation,
         "presentation": {"width_mm": 200, "depth_mm": 200, "recipe_id": "SCAFFOLD-SAN-CONTOUR/1"}},
        {"fixture_id": "inner-drain", "fixture_type": "floor_drain", "room_id": "bath", "floor_number": 1,
         "x_mm": 200, "y_mm": 300, "rotation_deg": fixture_rotation,
         "presentation": {"width_mm": 100, "depth_mm": 100, "recipe_id": "SCAFFOLD-SAN-CONTOUR/1"}},
    ]
    sheets = [
        {"sheet_id": "P-201", "model_kind": "sanitary_plan", "floor_number": 1},
        {"sheet_id": "P-211", "model_kind": "sanitary_plan_zone", "floor_number": 1,
         "viewport_crop_bounds_mm": [0, 0, 1000, 1000]},
        {"sheet_id": "P-212", "model_kind": "sanitary_plan_zone", "floor_number": 1,
         "viewport_crop_bounds_mm": [800, 0, 1800, 1000]},
        {"sheet_id": "P-701", "model_kind": "wet_room_detail", "floor_number": 1,
         "viewport_crop_source_id": "bath", "viewport_crop_bounds_mm": [0, 0, 1200, 1000]},
    ]
    ids = {"P-201": ["edge-basin", "inner-drain"], "P-211": ["inner-drain"],
           "P-212": ["edge-basin"], "P-701": ["edge-basin", "inner-drain"]}
    if mutation == "partial_fixture":
        ids["P-211"].append("edge-basin")
    for sheet in sheets:
        identity = sheet["sheet_id"]
        layout = document.layouts.new(identity)
        viewport = layout.add_viewport(center=(200, 150), size=(300, 200), view_center_point=(0, 0),
                                       view_height=20_000, dxfattribs={"status": 1})
        viewport.dxf.id = 2
        if mutation == "clipped" and identity == "P-701":
            viewport.dxf.view_height = 100
        for row in rows:
            identifier = row["fixture_id"]
            if identifier not in ids[identity] or (identifier == "edge-basin" and (
                (mutation == "missing_overview" and identity == "P-201")
                or (mutation == "missing_zone" and identity == "P-212")
                or (mutation == "missing_detail" and identity == "P-701"))):
                continue
            bearing = math.radians(-building_rotation)
            x, y = row["x_mm"], row["y_mm"]
            center = (x * math.cos(bearing) - y * math.sin(bearing),
                      x * math.sin(bearing) + y * math.cos(bearing))
            parts = draw_fixture_contours(document.modelspace(), fixture_type=row["fixture_type"],
                presentation=row["presentation"], center=center,
                rotation_deg=fixture_rotation-building_rotation, layer="P-FIXT",
                xdata=[(1000, "SANITARY_FIXTURE"), (1000, f"fixture_id={identifier}"),
                       (1000, f"cad_sheet_id={identity}")])
            if mutation in {"shifted", "hidden", "duplicate"} and identity == "P-701" and identifier == "edge-basin":
                if mutation == "duplicate":
                    document.modelspace().add_entity(parts[0].copy())
                for part in parts:
                    if mutation == "shifted":
                        part.translate(2, 0, 0)
                    elif mutation == "hidden":
                        part.dxf.invisible = 1
    serialized = io.StringIO()
    document.write(serialized)
    checks, errors = [], []
    _verify_fixture_coordinates(document=ezdxf.read(io.StringIO(serialized.getvalue())), file_name="P-SANITARY.dxf",
        fixtures=rows, contract={"sheets": sheets}, tolerance_mm=1, building_rotation_deg=building_rotation,
        checks=checks, errors=errors)
    assert bool(errors) is (mutation is not None), (checks, errors)
    if mutation is None:
        assert all(row["pass"] for row in checks), checks
        parity = next(row for row in checks if row["check"].endswith("coordinate_parity"))
        assert parity["evidence"]["expected_fixtures"] == parity["evidence"]["actual_fixtures"] == 6
        coverage = next(row for row in checks if row["check"].endswith("full_fixture_view_coverage"))
        assert coverage["evidence"]["covered_fixture_count"] == 2
    elif mutation in {"missing_zone", "missing_detail", "hidden", "clipped"}:
        assert any(not row["pass"] and ("coverage" in row["check"]) for row in checks), checks


@pytest.mark.parametrize("bearing", (0, 90))
@pytest.mark.parametrize("mutation", (None, "missing_zone", "missing_overview", "partial", "duplicate", "hidden", "shifted", "footprint", "scale", "clipped", "nonplot"))
def test_power_zone_coverage_reads_full_visible_devices_not_declared_inventory(mutation, bearing):
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("E-POWER")
    block = document.blocks.new("OUTLET")
    block.add_circle((0, 0), 100)
    devices = [{"id": "inner", "device_type": "receptacle", "floor_number": 1,
                "x_mm": 200, "y_mm": 300, "circuit_id": "C-01"},
               {"id": "edge", "device_type": "receptacle", "floor_number": 1,
                "x_mm": 950, "y_mm": 500, "circuit_id": "C-01"}]
    sheets = [{"sheet_id": "E-201", "model_kind": "power_plan", "floor_number": 1},
              {"sheet_id": "E-211", "model_kind": "power_plan", "floor_number": 1,
               "viewport_crop_mode": "source_plan_zone", "viewport_crop_source_id": "F1-Z1",
               "viewport_crop_bounds_mm": [0, 0, 1000, 1000]},
              {"sheet_id": "E-212", "model_kind": "power_plan", "floor_number": 1,
               "viewport_crop_mode": "source_plan_zone", "viewport_crop_source_id": "F1-Z2",
               "viewport_crop_bounds_mm": [800, 0, 1800, 1000]}]
    inventory = {"E-201": ["inner", "edge"], "E-211": ["inner"], "E-212": ["edge"]}
    if mutation == "partial":
        inventory["E-211"].append("edge")
    for sheet in sheets:
        identity = sheet["sheet_id"]
        layout = document.layouts.new(identity)
        angle = math.radians(-bearing)
        view_center = (500 * math.cos(angle) - 500 * math.sin(angle),
                       500 * math.sin(angle) + 500 * math.cos(angle))
        viewport = layout.add_viewport(center=(200, 150), size=(200, 100),
                                       view_center_point=view_center, view_height=5000,
                                       dxfattribs={"status": 1})
        viewport.dxf.id = 2
        if identity == "E-212" and mutation == "scale":
            viewport.dxf.view_height = 7500
        if identity == "E-212" and mutation == "clipped":
            viewport.dxf.view_center_point = (50000, 50000)
        for row in devices:
            if (row["id"] not in inventory[identity]
                    or mutation == "missing_zone" and identity == "E-212"
                    or mutation == "missing_overview" and identity == "E-201"):
                continue
            x, y = row["x_mm"], row["y_mm"]
            point = (x * math.cos(angle) - y * math.sin(angle),
                     x * math.sin(angle) + y * math.cos(angle))
            insert = document.modelspace().add_blockref("OUTLET", point,
                                                        dxfattribs={"layer": "E-POWER"})
            insert.set_xdata(APPID_SCAFFOLD, [(1000, "DEVICE"), (1000, f"device_id={row['id']}"),
                              (1000, "circuit_id=C-01"), (1000, f"cad_sheet_id={identity}")])
            if identity == "E-212":
                if mutation == "duplicate":
                    document.modelspace().add_entity(insert.copy())
                elif mutation == "hidden":
                    insert.dxf.invisible = 1
                elif mutation == "shifted":
                    insert.translate(2, 0, 0)
                elif mutation == "footprint":
                    insert.dxf.xscale = 2
                elif mutation == "nonplot":
                    document.layers.new("E-NONPLOT", dxfattribs={"plot": 0})
                    insert.dxf.layer = "E-NONPLOT"
    serialized = io.StringIO()
    document.write(serialized)
    checks, errors = [], []
    _verify_device_coordinates(document=ezdxf.read(io.StringIO(serialized.getvalue())),
        file_name="E-ELECTRICAL.dxf", devices=devices, tolerance_mm=1,
        building_rotation_deg=bearing, checks=checks, errors=errors, contract={"sheets": sheets})
    assert bool(errors) is (mutation is not None), (checks, errors)


def test_power_overview_authority_is_not_overwritten_by_last_zone():
    sheets = [{"sheet_id": "E-201", "model_kind": "power_plan", "floor_number": 1},
              {"sheet_id": "E-211", "model_kind": "power_plan", "floor_number": 1,
               "viewport_crop_mode": "source_plan_zone"}]
    assert _plan_sheet_by_floor({"sheets": sheets}, "power_plan") == {1: "E-201"}
    assert _plan_sheet_by_floor({"sheets": sheets[1:]}, "power_plan") == {}


@pytest.mark.parametrize("mutation", (
    None, "missing_link", "missing_detail", "missing_legend", "wrong_legend",
    "missing_name", "reference_only", "wrong_reference", "wrong_name", "wrong_anchor",
    "small", "hidden", "scale", "wrong_floor", "missing_device", "erase_mode",
    "false_declaration", "legend_overlap", "link_nonplot", "hidden_reference", "hidden_leader", "hidden_dot",
    "erase_all_declarations", "erase_all_declarations_scale50",
    "unregistered_legend",
))
def test_linked_power_overview_requires_actual_legend_links_and_full_details(mutation):
    document = ezdxf.new("R2010")
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("E-TEXT")
    document.styles.new("Arial", dxfattribs={"font": "Arial.ttf"})
    block = document.blocks.new("OUTLET")
    block.add_circle((0, 0), 100)
    devices = [{"id": "outlet-1", "label": "R-C01-1", "device_type": "receptacle",
                "floor_number": 1, "x_mm": 1000, "y_mm": 1000, "circuit_id": "C-01"},
               {"id": "outlet-2", "label": "R-C01-2", "device_type": "receptacle",
                "floor_number": 1, "x_mm": 4000, "y_mm": 1000, "circuit_id": "C-01"}]
    sheets = [{"sheet_id": "E-201", "model_kind": "power_plan", "floor_number": 1,
               "power_annotation_mode": "linked_overview",
               "power_detail_sheet_ids": ["E-201-Z01", "E-201-Z02"]}]
    for index in (1, 2):
        sheets.append({"sheet_id": f"E-201-Z0{index}", "model_kind": "power_plan", "floor_number": 1,
            "viewport_crop_mode": "source_plan_zone", "viewport_crop_source_id": f"F1-Z{index}",
            "viewport_crop_bounds_mm": [(index-1)*2500, 0, index*2500, 2000],
            "viewport_policy": {"annotation_rail_width_mm": 45,
                "top_annotation_band_height_mm": 20, "bottom_annotation_band_height_mm": 32}})
    paper_rows = {}
    for sheet in sheets:
        sheet_id = sheet["sheet_id"]
        layer = f"E-POWER-{sheet_id}"
        document.layers.new(layer)
        layout = document.layouts.new(sheet_id)
        viewport = layout.add_viewport(center=(200, 150), size=(100, 100),
            view_center_point=(2500, 1000), view_height=10000 if sheet_id == "E-201" else 5000,
            dxfattribs={"status": 1})
        viewport.dxf.id = 2
        if sheet_id != "E-201":
            viewport.dxf.view_center_point = (1250 if sheet_id.endswith("01") else 3750, 1000)
        for row in devices:
            if sheet_id != "E-201" and not sheet_id.endswith("01" if row["id"] == "outlet-1" else "02"):
                continue
            tags = [(1000, "DEVICE"), (1000, f"device_id={row['id']}"),
                    (1000, "semantic_type=outlet"), (1000, "type=receptacle"),
                    (1000, "circuit_id=C-01"), (1000, f"cad_sheet_id={sheet_id}")]
            symbol = document.modelspace().add_blockref("OUTLET", (row["x_mm"], row["y_mm"]),
                dxfattribs={"layer": layer})
            symbol.set_xdata(APPID_SCAFFOLD, tags)
            if sheet_id == "E-201":
                label = document.modelspace().add_text(row["label"],
                    dxfattribs={"layer": layer, "height": 250, "insert": (row["x_mm"]+300, 1400)})
                label.set_xdata(APPID_SCAFFOLD, tags)
                continue
            target = viewport.get_transformation_matrix().transform(symbol.dxf.insert)
            callout_tags = [*tags, (1000, "POWER_DEVICE_CALLOUT"), (1000, "callout_side=left")]
            parts = []
            for field, text, y, height in (("name", "Receptacle outlet", 156, 3),
                                            ("reference", row["label"], 152, 2.5)):
                part = layout.add_text(text, dxfattribs={"layer": "E-TEXT", "style": "Arial",
                    "height": height, "insert": (108, y)})
                part.set_xdata(APPID_SCAFFOLD, [*callout_tags, (1000, f"device_label_field={field}")])
                parts.append(part)
            leader = layout.add_lwpolyline([(target.x, target.y), (144, target.y), (144, 147),
                                           (102, 147), (102, 151.5), (106, 151.5)],
                dxfattribs={"layer": "E-TEXT"})
            leader.set_xdata(APPID_SCAFFOLD, callout_tags)
            dot = layout.add_circle((target.x, target.y), .4, dxfattribs={"layer": "E-TEXT"})
            dot.set_xdata(APPID_SCAFFOLD, callout_tags)
            paper_rows[sheet_id] = (parts, leader, symbol)
    for sheet in sheets:
        viewport = next(iter(document.layout(sheet["sheet_id"]).query("VIEWPORT")))
        viewport.frozen_layers = [f"E-POWER-{other['sheet_id']}" for other in sheets
                                 if other["sheet_id"] != sheet["sheet_id"]]
    overview = document.layout("E-201")
    legend = overview.add_text("R - Receptacle outlet", dxfattribs={"layer": "E-TEXT", "style": "Arial",
        "height": 3, "insert": (30, 60)})
    legend.set_xdata(APPID_SCAFFOLD, [(1000, "POWER_OVERVIEW_LEGEND"), (1000, "semantic_type=outlet")])
    links = []
    for index, target in enumerate(sheets[0]["power_detail_sheet_ids"]):
        link = overview.add_text(f"Detail: {target} (1:50)", dxfattribs={"layer": "E-TEXT", "style": "Arial",
            "height": 2.5, "insert": (30, 54-index*5)})
        link.set_xdata(APPID_SCAFFOLD, [(1000, "POWER_OVERVIEW_LINK"), (1000, f"detail_sheet_id={target}")])
        links.append(link)
    parts, leader, symbol = paper_rows["E-201-Z01"]
    if mutation == "missing_link":
        overview.delete_entity(links[0])
    elif mutation == "missing_detail":
        document.layouts.delete("E-201-Z01")
    elif mutation == "missing_legend":
        overview.delete_entity(legend)
    elif mutation == "wrong_legend":
        legend.dxf.text = "R - Water heater"
    elif mutation == "missing_name":
        document.layout("E-201-Z01").delete_entity(parts[0])
    elif mutation == "reference_only":
        parts[0].dxf.text = "R-C01-1"
    elif mutation == "wrong_reference":
        parts[1].dxf.text = "R-C01-2"
    elif mutation == "wrong_name":
        parts[0].dxf.text = "Water heater"
    elif mutation == "wrong_anchor":
        points = list(leader.get_points("xy"))
        points[0] = (points[0][0]+5, points[0][1])
        leader.set_points(points, format="xy")
    elif mutation == "small":
        parts[0].dxf.height = 1
    elif mutation == "hidden":
        parts[0].dxf.invisible = 1
    elif mutation == "hidden_reference":
        parts[1].dxf.invisible = 1
    elif mutation == "hidden_leader":
        leader.dxf.invisible = 1
    elif mutation == "hidden_dot":
        next(iter(document.layout("E-201-Z01").query("CIRCLE"))).dxf.invisible = 1
    elif mutation == "scale":
        next(iter(document.layout("E-201-Z01").query("VIEWPORT"))).dxf.view_height = 10000
    elif mutation == "wrong_floor":
        sheets[1]["floor_number"] = 2
    elif mutation == "missing_device":
        document.modelspace().delete_entity(symbol)
    elif mutation == "erase_mode":
        del sheets[0]["power_annotation_mode"]
        parts[0].dxf.text = "R-C01-1"
    elif mutation == "false_declaration":
        for link in links:
            overview.delete_entity(link)
        overview.delete_entity(legend)
    elif mutation in {"erase_all_declarations", "erase_all_declarations_scale50"}:
        for link in links:
            overview.delete_entity(link)
        overview.delete_entity(legend)
        for sheet in sheets:
            sheet.pop("power_annotation_mode", None)
            sheet.pop("power_detail_sheet_ids", None)
        if mutation == "erase_all_declarations_scale50":
            next(iter(overview.query("VIEWPORT"))).dxf.view_height = 5000
    elif mutation == "legend_overlap":
        links[0].dxf.insert = legend.dxf.insert
    elif mutation == "link_nonplot":
        document.layers.new("E-HIDDEN", dxfattribs={"plot": 0})
        links[0].dxf.layer = "E-HIDDEN"
    elif mutation == "unregistered_legend":
        legend.dxf.layer = "E-UNREGISTERED"
    stream = io.StringIO()
    document.write(stream)
    checks, errors = [], []
    _verify_power_zone_coverage(document=ezdxf.read(io.StringIO(stream.getvalue())),
        file_name="E-ELECTRICAL.dxf", devices=devices, contract={"sheets": sheets},
        building_rotation_deg=0, tolerance_mm=1, checks=checks, errors=errors,
        composition={"floors": [{"floor_number": 1, "rooms": [{"boundary_vertices":
            [(0, 0), (20000, 0), (20000, 12000), (0, 12000)]}]}]}
        if mutation == "erase_all_declarations_scale50" else None)
    proof = next((row for row in checks if row["check"].endswith("power_linked_overview_proof")), None)
    assert proof is not None, checks
    assert proof["pass"] is (mutation is None), (proof, errors)
    assert bool(errors) is (mutation is not None), (checks, errors)


@pytest.mark.parametrize("bearing", (0, 90))
def test_power_contract_requires_source_sized_zones_and_missing_all_zones_fails(bearing):
    from dataclasses import asdict
    from app.services.generators.cad_package_contract import _electrical_contract
    from app.services.generators.discipline_dxf_package import _select_viewport_solution

    source = {"devices": [{"id": "outlet", "floor_number": 1, "device_type": "receptacle",
                            "x_mm": 1000, "y_mm": 1000, "circuit_id": "C-01"}],
              "floors": [{"floor_number": 1, "rooms": [{"id": "hall", "name": "Hall",
                "boundary_vertices": [(0, 0), (20000, 0), (20000, 12000), (0, 12000)]}]}]}
    source["devices"].append({"id": "lamp", "floor_number": 1, "device_type": "light_fixture",
                              "x_mm": 1500, "y_mm": 1500, "circuit_id": "C-02"})
    source["devices"].append({"id": "inverter", "floor_number": 1, "device_type": "inverter",
                              "x_mm": 1500, "y_mm": 1500,
                              "properties": {"render_scope": "electrical_sld"}})
    original = deepcopy(source)
    contract = _electrical_contract(source, (1,), building_rotation_deg=bearing)
    assert contract is not None
    zones = [sheet for sheet in contract.sheets if sheet.viewport_crop_mode == "source_plan_zone"]
    assert len(zones) > 1
    assert all(sheet.viewport_policy.allowed_scales == (50,) for sheet in zones)
    assert all(sheet.viewport_crop_source_id and sheet.viewport_crop_bounds_mm for sheet in zones)
    for sheet in zones:
        bounds = sheet.viewport_crop_bounds_mm
        if bearing == 90:
            bounds = (bounds[1], -bounds[2], bounds[3], -bounds[0])
        solution = _select_viewport_solution(bounds, "1:50", viewport_policy=sheet.viewport_policy)
        assert solution.scale == 50, sheet.sheet_id
    assert len({sheet.sheet_id for sheet in contract.sheets}) == len(contract.sheets)
    assert source == original
    document = ezdxf.new()
    checks, errors = [], []
    altered = asdict(contract)
    altered["sheets"] = [row for row in altered["sheets"] if row["viewport_crop_mode"] is None]
    _verify_power_zone_coverage(document=document, file_name="E-ELECTRICAL.dxf",
        devices=source["devices"], composition=source, contract=altered, building_rotation_deg=bearing,
        tolerance_mm=1, checks=checks, errors=errors)
    assert any(row["check"].endswith("power_zone_requirement") and not row["pass"] for row in checks)
    assert errors
    small = deepcopy(source)
    small["floors"][0]["rooms"][0]["boundary_vertices"] = [(0, 0), (5000, 0), (5000, 4000), (0, 4000)]
    compact = _electrical_contract(small, (1,), building_rotation_deg=bearing)
    small_zones = [sheet for sheet in compact.sheets if sheet.viewport_crop_mode == "source_plan_zone"]
    assert len(small_zones) == 1
    assert small_zones[0].power_annotation_mode == "full_detail"
    small_overview = next(sheet for sheet in compact.sheets if sheet.sheet_id == "E-201")
    assert small_overview.power_detail_sheet_ids == (small_zones[0].sheet_id,)
    checks, errors = [], []
    _verify_power_zone_coverage(document=document, file_name="E-ELECTRICAL.dxf",
        devices=small["devices"], composition=small, contract=json.loads(json.dumps(asdict(compact))), building_rotation_deg=bearing,
        tolerance_mm=1, checks=checks, errors=errors)
    assert errors, "Empty declared linked views cannot prove the approved small-floor detail coverage"


@pytest.mark.parametrize("mutation", (None, "missing", "wrong_name", "partial_room", "bad_crop",
                                     "missing_partial_outline", "shift_partial_outline", "hidden_partial_outline"))
def test_power_zone_room_oracle_uses_source_crop_not_whole_floor(mutation):
    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("A-ROOM")
    layout = document.layouts.new("E-211")
    viewport = layout.add_viewport(center=(200, 150), size=(200, 100),
                                   view_center_point=(3000, 2000), view_height=5000)
    viewport.dxf.id = 2
    rooms = [{"id": "inside", "name": "Living", "area_m2": 20,
              "boundary_vertices": [(0, 0), (5000, 0), (5000, 4000), (0, 4000)]},
             {"id": "edge", "name": "Bedroom", "area_m2": 8,
              "boundary_vertices": [(5500, 0), (7500, 0), (7500, 4000), (5500, 4000)]}]
    for room in rooms:
        if room["id"] == "edge" and mutation == "missing_partial_outline":
            continue
        outline = document.modelspace().add_lwpolyline(room["boundary_vertices"], close=True,
                                                       dxfattribs={"layer": "A-ROOM"})
        outline.set_xdata(APPID_SCAFFOLD, [(1000, "ROOM"), (1000, f"room_id={room['id']}"),
                                         (1000, "cad_sheet_id=E-211")])
        if room["id"] == "edge":
            if mutation == "shift_partial_outline":
                outline.translate(20., 0., 0.)
            elif mutation == "hidden_partial_outline":
                outline.dxf.invisible = 1
            if mutation != "partial_room":
                continue
        for field, value, y, height in (("name", room["name"], 2400, 175),
                                       ("area", f"{room['area_m2']:.1f} m2", 1800, 125)):
            if mutation == "missing" and field == "name":
                continue
            label = document.modelspace().add_text("Wrong" if mutation == "wrong_name" and field == "name" else value,
                                                   dxfattribs={"layer": "A-ROOM", "height": height})
            label.dxf.insert = (2000 if room["id"] == "inside" else 6000, y)
            label.set_xdata(APPID_SCAFFOLD, [(1000, "ROOM"), (1000, f"room_id={room['id']}"),
                (1000, f"room_label_field={field}"), (1000, "cad_sheet_id=E-211")])
    stream = io.StringIO()
    document.write(stream)
    checks, errors = [], []
    _verify_rcp_room_annotations(document=ezdxf.read(io.StringIO(stream.getvalue())),
        file_name="E-ELECTRICAL.dxf", composition={"floors": [{"floor_number": 1, "rooms": rooms}]},
        contract={"sheets": [{"sheet_id": "E-211", "model_kind": "power_plan", "floor_number": 1,
            "viewport_crop_mode": "source_plan_zone", "viewport_crop_source_id": "F1-Z1",
            "viewport_crop_bounds_mm": [0, 0, "invalid", 4000] if mutation == "bad_crop" else [0, 0, 6000, 4000]}]},
        building_rotation_deg=0, tolerance_mm=1, checks=checks, errors=errors, power_plan=True)
    assert bool(errors) is (mutation is not None), (checks, errors)


@pytest.mark.parametrize("side", ("left", "right"))
@pytest.mark.parametrize("twist", (0, 90))
@pytest.mark.parametrize("mutation", (None, "over_source", "outside_reservation", "legacy_policy"))
@pytest.mark.parametrize("context", (None, "visible_fixture", "frozen_fixture"))
def test_power_room_truth_accepts_only_source_clear_local_banks(side, twist, mutation, context):
    from ezdxf.enums import TextEntityAlignment

    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("A-ROOM")
    document.layers.new("A-WALL")
    paper = document.layouts.new("E-201")
    viewport = paper.add_viewport(center=(200, 150), size=(200, 100),
        view_center_point=(2500, 2000), view_height=5000)
    viewport.dxf.id = 2
    viewport.dxf.view_twist_angle = twist
    if twist == 90:
        viewport.dxf.view_center_point = (-2000, 2500)
    points = [(0, 0), (5000, 0), (5000, 4000), (0, 4000)]
    outline = document.modelspace().add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
    outline.set_xdata(APPID_SCAFFOLD, [(1000, "ROOM"), (1000, "room_id=inside"),
                                     (1000, "cad_sheet_id=E-201")])
    document.modelspace().add_lwpolyline(points, close=True, dxfattribs={"layer": "A-WALL"})
    matrix = viewport.get_transformation_matrix()
    projected = [matrix.transform((*p, 0)) for p in points]
    edge = (min if side == "left" else max)(p.x for p in projected)
    x = edge + (-10 if side == "left" else 10)
    if mutation == "over_source":
        x = 200
    elif mutation == "outside_reservation":
        x = 10 if side == "left" else 390
    align = TextEntityAlignment.MIDDLE_RIGHT if side == "left" else TextEntityAlignment.MIDDLE_LEFT
    tags = [(1000, "ARCH_ROOM_CALLOUT"), (1000, "room_id=inside"), (1000, f"callout_side={side}")]
    for field, text, y, height in (("name", "Living", 160, 3.5), ("area", "20.0 m2", 150, 2.5)):
        label = paper.add_text(text, dxfattribs={"height": height})
        label.set_placement((x, y), align=align)
        label.set_xdata(APPID_SCAFFOLD, [*tags, (1000, f"room_label_field={field}")])
    # The target is on the real projected room edge; text admission is tested
    # separately from routing, whose independent mutation tests cover clearance.
    anchor = (edge, 150)
    for entity in (paper.add_lwpolyline([anchor, (x, 160)]), paper.add_circle(anchor, .4)):
        entity.set_xdata(APPID_SCAFFOLD, tags)
    if context:
        document.layers.new("A-FIXT-E201")
        inverse = viewport.get_transformation_matrix()
        inverse.inverse()
        midpoint = inverse.transform(((edge + x) / 2, 155, 0))
        fixture = document.modelspace().add_circle(midpoint, 50, dxfattribs={"layer": "A-FIXT-E201"})
        fixture.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=E-201")])
        if context == "frozen_fixture":
            viewport.frozen_layers = ["A-FIXT-E201"]
    stream = io.StringIO()
    document.write(stream)
    checks, errors = [], []
    _verify_rcp_room_annotations(document=ezdxf.read(io.StringIO(stream.getvalue())),
        file_name="E-ELECTRICAL.dxf", composition={"floors": [{"floor_number": 1, "rooms": [{
            "id": "inside", "name": "Living", "area_m2": 20, "boundary_vertices": points}]}]},
        contract={"sheets": [{"sheet_id": "E-201", "model_kind": "power_plan", "floor_number": 1,
            "viewport_policy": {"annotation_rail_width_mm": 45,
                "local_source_annotation_banks": mutation != "legacy_policy"}}]},
        building_rotation_deg=0, tolerance_mm=1, checks=checks, errors=errors, power_plan=True)
    bounds = next(row for row in checks if ":power_room_readable_bounds:" in row["check"])
    assert bounds["pass"] is (mutation is None), (checks, errors)
    if mutation is None:
        if context == "visible_fixture":
            targets = next(row for row in checks if ":power_room_leader_targets:" in row["check"])
            assert not targets["pass"] and any("crosses_fixture_or_door" in e for e in errors), (checks, errors)
        else:
            assert not errors, errors


@pytest.mark.parametrize("bearing", (0, 90))
@pytest.mark.parametrize("mutation", (None, "missing_pair", "partial_room", "wrong_name", "wrong_area",
                                     "hidden_name", "frozen_outline", "shift_outline", "bad_crop", "missing_layout"))
def test_sanitary_room_context_requires_source_inventory_not_remaining_dxf_ids(bearing, mutation):
    from app.services.generators.cad_truth_gate import _verify_sanitary_room_context

    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    document.layers.new("A-ROOM")
    layout = document.layouts.new("P-211")
    viewport = layout.add_viewport(center=(200, 150), size=(300, 200),
                                   view_center_point=(0, 0), view_height=20000)
    viewport.dxf.id = 2
    rooms = [{"id": "inside", "name": "Kitchen", "area_m2": 7.5,
              "boundary_vertices": [(0, 0), (3000, 0), (3000, 2500), (0, 2500)]},
             {"id": "partial", "name": "Bedroom", "area_m2": 5,
              "boundary_vertices": [(4000, 0), (6000, 0), (6000, 2500), (4000, 2500)]}]
    for room in rooms:
        if mutation == "missing_pair" or room["id"] == "partial" and mutation != "partial_room":
            continue
        points = room["boundary_vertices"]
        if bearing == 90:
            points = [(y, -x) for x, y in points]
        outline = document.modelspace().add_lwpolyline(points, close=True, dxfattribs={"layer": "A-ROOM"})
        outline.set_xdata(APPID_SCAFFOLD, [(1000, "ROOM"), (1000, "cad_sheet_id=P-211"),
                                         (1000, f"room_id={room['id']}")])
        if mutation == "shift_outline":
            outline.translate(25, 0, 0)
        if mutation == "frozen_outline":
            viewport.frozen_layers = ["A-ROOM"]
        for role, value in (("name", room["name"]), ("reference", f"{room['area_m2']:.1f} m2")):
            if mutation == "wrong_name" and role == "name":
                value = "Wrong room"
            if mutation == "wrong_area" and role == "reference":
                value = "999.9 m2"
            label = layout.add_text(value, dxfattribs={"height": 3.5})
            label.dxf.insert = (10, 10 if role == "name" else 5)
            label.set_xdata(APPID_SCAFFOLD, [(1000, "SANITARY_ROOM_CALLOUT"),
                (1000, f"room_id={room['id']}"), (1000, f"callout_label_role={role}")])
            if mutation == "hidden_name" and role == "name":
                label.dxf.invisible = 1
    if mutation == "missing_layout":
        document.layouts.delete("P-211")
    stream = io.StringIO()
    document.write(stream)
    checks, errors = [], []
    _verify_sanitary_room_context(document=ezdxf.read(io.StringIO(stream.getvalue())),
        file_name="P-SANITARY.dxf", composition={"floors": [{"floor_number": 1, "rooms": rooms}]},
        contract={"sheets": [{"sheet_id": "P-211", "model_kind": "sanitary_plan_zone", "floor_number": 1,
            "viewport_crop_mode": "source_plan_zone", "viewport_crop_source_id": "F1-Z1",
            "viewport_crop_bounds_mm": [0, 0, "bad", 3000] if mutation == "bad_crop" else [0, 0, 5000, 3000]}]},
        building_rotation_deg=bearing, tolerance_mm=1, checks=checks, errors=errors)
    assert len(checks) == 1
    assert bool(errors) is (mutation is not None), (checks, errors)
    if mutation == "missing_layout":
        assert "P-211" in errors[0] and "missing" in errors[0].lower()
    if mutation is None:
        assert checks[0]["evidence"]["expected_room_ids"] == ["inside"]


@pytest.mark.parametrize("model_kind", ("floor_plan", "lighting_rcp", "power_plan"))
def test_room_annotation_reader_reports_missing_layout_without_crashing(model_kind: str) -> None:
    document = ezdxf.new("R2010")
    document.layouts.new("Unrelated")
    stream = io.StringIO()
    document.write(stream)
    checks, errors = [], []
    _verify_rcp_room_annotations(
        document=ezdxf.read(io.StringIO(stream.getvalue())), file_name="missing-layout.dxf",
        composition={"floors": [{"floor_number": 1, "rooms": []}]},
        contract={"sheets": [{"sheet_id": "required-plan", "model_kind": model_kind, "floor_number": 1}]},
        building_rotation_deg=0, tolerance_mm=1, checks=checks, errors=errors,
        architecture=model_kind == "floor_plan", power_plan=model_kind == "power_plan",
    )
    assert len(checks) == 1 and not checks[0]["pass"]
    assert len(errors) == 1 and "required-plan" in errors[0] and "missing" in errors[0].lower()


@pytest.mark.parametrize("mutation", [None, "missing", "scaled", "white"])
@pytest.mark.parametrize("view", ["floor_plan", "building_section", "transverse_section"])
def test_native_stair_ink_is_measured_separately_from_walls_and_scale_bar(mutation, view):
    source, pdf_bytes, sheets = _native_model_pdf_fixture()
    doc = ezdxf.read(io.StringIO(source.decode()))
    doc.layers.add("A-STAIR-F1")
    points = ([(-130, 0), (130, 0), (130, 175), (-130, 175)] if view == "building_section"
              else [(-1000, -500), (1000, -500), (1000, 500), (-1000, 500)])
    pairs = list(zip(points, points[1:] + points[:1]))
    if view == "transverse_section":
        pairs = [((-1000, 0), (0, 0)), ((200, 1500), (1200, 1500))]
    for a, b in pairs:
        doc.modelspace().add_line(a, b, dxfattribs={"layer": "A-STAIR-F1"})
    stream = io.StringIO()
    doc.write(stream)
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    oc = pdf.add_ocg("A-STAIR-F1")
    ppm = 72 / 25.4

    def paper(point):
        scale = 48 if mutation == "scaled" else 50
        return fitz.Point((200 + point[0] / scale) * ppm, (297 - (152 + point[1] / scale)) * ppm)

    for index, (a, b) in enumerate(pairs):
        if mutation == "missing" and index == 0:
            continue
        pdf[0].draw_line(paper(a), paper(b), color=(1, 1, 1) if mutation == "white" else (0, 0, 0), oc=oc)
    sheets[0]["active_layers"].append("A-STAIR-F1")
    sheets[0]["model_kind"] = "building_section" if view == "transverse_section" else view
    report = build_native_scale_report(stream.getvalue().encode(), pdf.tobytes(), sheets)
    pdf.close()
    assert report["checks"][0]["pass"], "unchanged paper bar remains correct"
    if view == "floor_plan":
        walls = next(row for row in report["model_checks"] if row["check"] == "native_model_wall_projection")
        assert walls["pass"], walls
    kind = "stair" if view == "floor_plan" else "stair_section"
    stairs = next(row for row in report["model_checks"] if row["check"] == f"native_model_{kind}_projection")
    assert stairs["pass"] is (mutation is None), stairs


@pytest.mark.parametrize("scale", [100, 150, 200])
def test_elevation_source_gap_notes_reflow_after_font_scale_without_losing_truth(scale):
    from app.services.generators.discipline_dxf_package import _entity_bounds, _reflow_sheet_annotations

    document = ezdxf.new()
    document.appids.new(APPID_SCAFFOLD)
    notes = []
    for text, marker, y in (
        ("Opening assembly missing; verify frame/leaf source", "ELEVATION_DETAIL_GAP", -400),
        ("Slab/storey source incomplete; see assumptions", "ELEVATION_STOREY_GAP", -600),
    ):
        note = document.modelspace().add_text(text, dxfattribs={"height": 2.5 * scale, "insert": (0, y)})
        note.set_xdata(APPID_SCAFFOLD, [(1000, marker), (1000, "direction=SOUTH")])
        notes.append(note)
    wall = document.modelspace().add_line((0, 0), (8000, 0))
    wall.set_xdata(APPID_SCAFFOLD, [(1000, "ELEVATION_GROUND"), (1000, "direction=SOUTH")])
    source_text = [note.dxf.text for note in notes]
    _reflow_sheet_annotations([*notes, wall], "building_elevations", clearance_mm=float(scale))
    assert _entity_bounds((notes[0],))[1] - _entity_bounds((notes[1],))[3] >= 2 * scale - 1e-6
    assert _entity_bounds((notes[0],))[3] <= -2 * scale + 1e-6
    assert [note.dxf.text for note in notes] == source_text
    assert tuple(wall.dxf.start) == (0, 0, 0) and tuple(wall.dxf.end) == (8000, 0, 0)


def _drawing_payload(*, structural: bool = True) -> dict[str, object]:
    return {
        "schema": "scaffold.drawing_set_model/1",
        "lineage": {
            "project_id": "10000000-0000-0000-0000-000000000001",
            "spec_id": "20000000-0000-0000-0000-000000000001",
            "design_run_id": "30000000-0000-0000-0000-000000000001",
            "export_id": "40000000-0000-0000-0000-000000000001",
        },
        "source_status": "derived_preliminary",
        "model_hash": "a" * 64,
        "validation": {
            "status": "PASS_WITH_WARNINGS" if structural else "PASS",
            "warnings": (
                [
                    {
                        "code": "column_intersection_needs_source_geometry",
                        "severity": "warning",
                        "source_path": "dxf_composition.footings[0]",
                        "message": "Column coordinates are absent.",
                        "entity_id": "F-01",
                    }
                ]
                if structural
                else []
            ),
            "errors": [],
            "counts": {},
        },
        "composition": {
            "floor_count": 2,
            "floors": [
                {
                    "floor_number": 1,
                    "rooms": [{"id": "ROOM-01", "room_type": "bathroom"}],
                    "openings": [
                        {
                            "id": "DOOR-01",
                            "opening_type": "door",
                            "width_mm": 900.0,
                            "swing_side": "left",
                            "swing_direction": "inward",
                        }
                    ],
                    "wall_segments": [{"id": "WALL-01"}],
                },
                {
                    "floor_number": 2,
                    "rooms": [{"id": "ROOM-02", "room_type": "bedroom"}],
                    "openings": [
                        {"id": "WINDOW-01", "opening_type": "window", "width_mm": 1200.0}
                    ],
                    "wall_segments": [{"id": "WALL-02"}],
                },
            ],
            "devices": [
                {"circuit_id": "C-01", "floor_number": 1},
                {"circuit_id": "C-02", "floor_number": 2},
            ],
            "fixtures": [
                {"fixture_id": "SAN-FX-01", "floor_number": 1, "room_id": "ROOM-01"}
            ],
            "routes": [
                {
                    "source_route_id": "SAN-RT-01",
                    "route_type": "drain",
                    "floor_number": 1,
                }
            ],
            "site_boundary": {"vertices": [[0, 0], [10000, 0], [10000, 12000], [0, 12000]]},
            "roof": {"planes": [{"id": "ROOF-01"}]},
            "section_lines": [{"section_id": "A-A"}, {"section_id": "B-B"}],
            "footings": ({"footings": [{"id": "F-01", "column_id": "C-01"}]} if structural else None),
        },
    }


def test_new_power_contract_uses_local_banks_for_overviews_and_details_only():
    """Contract mechanics only; this skeletal payload is not house evidence."""
    drawing = _drawing_payload()
    for floor in drawing["composition"]["floors"]:
        floor["rooms"][0]["boundary_vertices"] = [[0., 0.], [10000., 0.], [10000., 11500.], [0., 11500.]]
    contract = build_cad_package_contract(drawing)
    power = [s for f in contract.files for s in f.sheets if s.model_kind == "power_plan"]
    assert {s.floor_number for s in power} == {1, 2}
    assert any(s.viewport_crop_mode == "source_plan_zone" for s in power)
    assert all(s.viewport_policy.local_source_annotation_banks is True for s in power)
    assert all(not s.viewport_policy.local_source_annotation_banks for f in contract.files for s in f.sheets
               if s.model_kind != "power_plan" and s.viewport_policy is not None)
    assert CadViewportPolicy().local_source_annotation_banks is False


@pytest.mark.parametrize("depth", (6000., 13000., 20000.))
def test_power_overview_grows_paper_instead_of_reducing_approved_scale(depth):
    from app.services.generators.cad_package_contract import usable_cad_viewport_size_mm
    from app.services.generators.discipline_dxf_package import _select_viewport_solution

    drawing = _drawing_payload()
    for floor in drawing["composition"]["floors"]:
        floor["rooms"][0]["boundary_vertices"] = [[0.,0.], [10000.,0.], [10000.,depth], [0.,depth]]
    before = deepcopy(drawing)
    package = build_cad_package_contract(drawing)
    assert drawing == before
    sheets = next(f for f in package.files if f.discipline == "electrical").sheets
    for sheet in sheets:
        if sheet.model_kind == "electrical_single_line_diagram":
            assert sheet.scale == "NTS" and sheet.viewport_policy.paper_format == "A2"
            assert sheet.viewport_policy.preferred_scale is None
            assert sheet.viewport_policy.allowed_twists_deg == (0,)
            assert sheet.viewport_policy.oversize_fallback == "fail_closed"
        elif sheet.model_kind != "power_plan":
            assert sheet.viewport_policy is None or sheet.viewport_policy.paper_format == "A3"
        elif sheet.viewport_crop_mode:
            assert sheet.scale == "1:50" and sheet.viewport_policy.paper_format == "A3"
            assert sheet.viewport_policy.allowed_scales == (50,)
        else:
            assert sheet.viewport_policy.paper_format == "A2"
            assert sheet.power_annotation_mode == "linked_overview"
            assert sheet.viewport_policy.allowed_scales == (100,)
            solution = _select_viewport_solution((0,0,10000,depth), sheet.scale, viewport_policy=sheet.viewport_policy)
            assert solution.scale == 100 and sheet.scale == "1:100"
            assert usable_cad_viewport_size_mm(sheet.viewport_policy)[1] > 210
            with pytest.raises(ValueError, match="A2 scales"):
                _select_viewport_solution((0,0,10000,100000), sheet.scale, viewport_policy=sheet.viewport_policy)


@pytest.mark.parametrize(
    ("source_status", "expected_display_status"),
    (
        ("verified", "verified"),
        ("db_verified", "verified"),
        ("calculated", "preliminary"),
        ("derived_preliminary", "preliminary"),
        ("explicit_design_input", "preliminary"),
        ("profile_default", "preliminary"),
        ("needs_engineer_input", "needs_data"),
        (None, "needs_data"),
    ),
)
def test_titleblock_source_status_preserves_valid_preliminary_provenance(
    source_status: str | None,
    expected_display_status: str,
) -> None:
    """A valid model must not be plotted as missing data by display mapping."""

    assert _normalize_source_status(source_status) == expected_display_status


def _cad_truth_facts_package(
    *,
    tamper_model_hash: bool = False,
    tamper_proof_hash: bool = False,
    tamper_truth_count: bool = False,
    room_bounds_without_footprint: bool = False,
) -> bytes:
    drawing = _drawing_payload(structural=False)
    composition = drawing["composition"]
    assert isinstance(composition, dict)
    floors = composition["floors"]
    assert isinstance(floors, list)
    floors[0]["footprint"] = [[0, 0], [10000, 0], [10000, 12000], [0, 12000]]
    floors[0]["rooms"][0]["boundary_vertices"] = [
        [0, 0],
        [2000, 0],
        [2000, 3000],
        [0, 3000],
    ]
    if room_bounds_without_footprint:
        floors[0]["footprint"] = []
        floors[0]["rooms"].append(
            {
                "id": "ROOM-03",
                "room_type": "bedroom",
                "boundary_vertices": [
                    [6000, 0],
                    [10000, 0],
                    [10000, 4000],
                    [6000, 4000],
                ],
            }
        )
    floors[1]["footprint"] = [[0, 0], [10000, 0], [10000, 10000], [0, 10000]]
    floors[1]["rooms"][0]["boundary_vertices"] = [
        [5000, 0],
        [9000, 0],
        [9000, 4000],
        [5000, 4000],
    ]
    contract = build_cad_package_contract(
        drawing,
        orientation="north",
        orientation_source_status="explicit_design_input",
    )
    contract_payload = contract.to_payload()
    truth_payload = contract.truth_manifest.to_payload()
    if tamper_truth_count:
        truth_payload["exact_counts"]["rooms"] = 999

    proof_content = {
        "proofs/drawing_set_model.json": json.dumps(
            drawing, sort_keys=True, separators=(",", ":")
        ).encode(),
        "proofs/cad_package_contract.json": json.dumps(
            contract_payload, sort_keys=True, separators=(",", ":")
        ).encode(),
        "proofs/cad_truth_manifest.json": json.dumps(
            truth_payload, sort_keys=True, separators=(",", ":")
        ).encode(),
    }
    proof_hashes = {
        path: hashlib.sha256(content).hexdigest()
        for path, content in proof_content.items()
    }
    if tamper_proof_hash:
        proof_hashes["proofs/drawing_set_model.json"] = "0" * 64
    lineage = drawing["lineage"]
    assert isinstance(lineage, dict)
    manifest = {
        "project_id": lineage["project_id"],
        "spec_id": lineage["spec_id"],
        "design_run_id": lineage["design_run_id"],
        "export_id": lineage["export_id"],
        "floor_count": 2,
        "drawing_set": {
            "model_hash": "b" * 64 if tamper_model_hash else drawing["model_hash"],
            "proofs": {"model": "proofs/drawing_set_model.json"},
            "proof_hashes": {"model": proof_hashes["proofs/drawing_set_model.json"]},
        },
        "cad_package_contract": {
            "target_files": [item.file_name for item in contract.files],
            "proofs": {
                "package_contract": "proofs/cad_package_contract.json",
                "truth_manifest": "proofs/cad_truth_manifest.json",
            },
            "proof_hashes": {
                "package_contract": proof_hashes[
                    "proofs/cad_package_contract.json"
                ],
                "truth_manifest": proof_hashes["proofs/cad_truth_manifest.json"],
            },
        },
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "manifest.json",
            json.dumps(manifest, sort_keys=True, separators=(",", ":")),
        )
        for path, content in proof_content.items():
            archive.writestr(path, content)
    return output.getvalue()


def _drafting_fixture() -> tuple[dict[str, object], dict[str, bytes], dict[str, bytes]]:
    document = ezdxf.new("R2010")
    document.units = ezdxf.units.MM
    document.appids.add(APPID_SCAFFOLD)
    modelspace = document.modelspace()
    for index in range(6):
        entity = modelspace.add_line(
            (0.0, index * 700.0),
            (9_000.0, index * 700.0),
        )
        entity.set_xdata(
            APPID_SCAFFOLD,
            [(1000, "cad_sheet_id=T-001")],
        )
    for index in range(3):
        entity = modelspace.add_text(
            f"LABEL-{index + 1}",
            dxfattribs={"height": 300.0},
        )
        entity.set_placement((600.0 + index * 2_800.0, 4_800.0))
        entity.set_xdata(
            APPID_SCAFFOLD,
            [(1000, "cad_sheet_id=T-001")],
        )

    document.layouts.rename("Layout1", "T-001")
    layout = document.layouts.get("T-001")
    layout.dxf.plot_configuration_file = "AutoCAD PDF (High Quality Print).pc3"
    layout.dxf.paper_size = "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    layout.set_plot_style("SCAFFOLD-MONO.ctb", show=True)
    viewport = layout.add_viewport(
        center=(140.0, 100.0),
        size=(250.0, 160.0),
        view_center_point=(4_500.0, 2_500.0),
        view_height=7_000.0,
        dxfattribs={"status": 1},
    )
    viewport.dxf.id = 2
    stream = io.StringIO()
    document.write(stream)
    dxf_bytes = stream.getvalue().encode("utf-8")

    image_document = fitz.open()
    page = image_document.new_page(width=1_200, height=800)
    page.draw_rect(fitz.Rect(90, 70, 1_110, 650), color=(0.0, 0.0, 0.0))
    for offset in range(140, 650, 60):
        page.draw_line(
            fitz.Point(130, offset),
            fitz.Point(1_070, offset),
            color=(0.0, 0.0, 0.0),
            width=2.0,
        )
    image_bytes = page.get_pixmap(alpha=False).tobytes("png")
    image_document.close()

    sheet = {
        "sheet_id": "T-001",
        "viewport_scale": "1:100",
    }
    manifest: dict[str, object] = {
        "cad_package_contract": {
            "discipline_files": [
                {
                    "file_name": "T-TEST.dxf",
                    "discipline": "test",
                    "sheets": [sheet],
                }
            ]
        }
    }
    return (
        manifest,
        {"T-TEST.dxf": dxf_bytes},
        {rendered_image_key("T-TEST.dxf", "T-001"): image_bytes},
    )


def _sld_drafting_fixture() -> tuple[dict[str, object], dict[str, bytes], dict[str, bytes]]:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    utility_block = document.blocks.new("SCAFFOLD-E-UTILITY")
    utility_block.add_line((-120.0, 0.0), (120.0, 0.0))
    utility_block.add_line((0.0, 0.0), (0.0, -150.0))
    fuse_block = document.blocks.new("SCAFFOLD-E-FUSE")
    fuse_block.add_lwpolyline(((-45.0, -90.0), (45.0, -90.0),
                              (45.0, 90.0), (-45.0, 90.0)), close=True)
    fuse_block.add_line((0.0, 150.0), (0.0, 90.0))
    fuse_block.add_line((0.0, 90.0), (0.0, -90.0))
    fuse_block.add_line((0.0, -90.0), (0.0, -150.0))

    utility = modelspace.add_blockref("SCAFFOLD-E-UTILITY", (1_000.0, 5_000.0))
    utility.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_UTILITY_SUPPLY"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "topology_device_id=UTILITY"),
            (1000, "semantic_type=utility_supply"),
            (1000, "port_names=outgoing"),
        ],
    )
    fuse = modelspace.add_blockref("SCAFFOLD-E-FUSE", (1_000.0, 3_000.0))
    fuse.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_FUSE"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "topology_device_id=FUSE"),
            (1000, "semantic_type=fuse"),
            (1000, "port_names=incoming,outgoing"),
        ],
    )
    connection = modelspace.add_lwpolyline(
        ((1_000.0, 4_850.0), (1_000.0, 3_150.0))
    )
    connection.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "E_SLD_CONNECTION"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "connection_id=CONN-1"),
            (1000, "from_device_id=UTILITY"),
            (1000, "from_port=outgoing"),
            (1000, "to_device_id=FUSE"),
            (1000, "to_port=incoming"),
        ],
    )
    for device_id, y in (("UTILITY", 5_600.0), ("FUSE", 2_400.0)):
        label = modelspace.add_text(device_id, dxfattribs={"height": 300.0})
        label.set_placement((1_500.0, y))
        label.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "E_SLD_LABEL"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"topology_device_id={device_id}"),
                (1000, "cad_text_contract=true"),
                (1000, "text_zone_width_mm=2000"),
                (1000, "text_zone_height_mm=600"),
            ],
        )

    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    sheet["model_kind"] = "electrical_single_line_diagram"
    stream = io.StringIO()
    document.write(stream)
    return manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images


def test_semantic_presence_cannot_produce_final_pass_without_hard_gates() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="A-201",
                score=92.0,
                category_scores={
                    "composition": 90.0,
                    "readability": 90.0,
                    "drafting_conventions": 90.0,
                    "editability": 90.0,
                },
            ),
        ),
        native=None,
        human=None,
    )

    assert verdict.verdict == "NEEDS_EVIDENCE"
    assert verdict.semantic_presence_score == 100.0
    assert verdict.blocking_gates == ("native", "human")


def test_truth_failure_is_hard_failure_even_when_every_other_gate_passes() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.fail("truth", "circuit C-02 breaker mismatch", score=99.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="E-601",
                score=100.0,
                category_scores={"all": 100.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "FAIL"
    assert "truth" in verdict.blocking_gates
    assert "circuit C-02 breaker mismatch" in verdict.failure_reasons


def test_drafting_requires_each_sheet_and_each_category_to_reach_80() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=100.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="P-201",
                score=88.0,
                category_scores={"composition": 92.0, "readability": 79.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "FAIL"
    assert "drafting" in verdict.blocking_gates
    assert any("P-201" in reason and "readability" in reason for reason in verdict.failure_reasons)


def test_final_pass_requires_truth_drafting_native_and_human_evidence() -> None:
    verdict = aggregate_cad_acceptance(
        semantic_presence=CadGateResult.pass_("semantic_presence", score=91.0),
        truth=CadGateResult.pass_("truth", score=100.0),
        drafting_sheets=(
            CadDraftingSheetResult(
                sheet_id="A-201",
                score=82.0,
                category_scores={"composition": 80.0, "readability": 84.0},
            ),
        ),
        native=CadGateResult.pass_("native"),
        human=CadGateResult.pass_("human"),
    )

    assert verdict.verdict == "PASS"
    assert verdict.blocking_gates == ()


def test_wet_room_details_are_source_bound_per_room_and_fail_closed() -> None:
    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    composition["floors"][0]["rooms"] = [
        {"id": "BATH-1", "name": "Bathroom 1", "boundary_vertices": [[0, 0], [2000, 0], [2000, 2500], [0, 2500]]},
        {"id": "BATH-2", "name": "Bathroom 2", "boundary_vertices": [[3000, 0], [5000, 0], [5000, 2500], [3000, 2500]]},
        {"id": "BATH-GAP", "name": "Unresolved room"},
    ]
    composition["floors"][1]["rooms"] = [
        {"id": "BATH-3", "name": "Bathroom 3", "boundary_vertices": [[0, 0], [2000, 0], [2000, 2500], [0, 2500]]},
    ]
    composition["fixtures"] = [
        {"fixture_id": f"FX-{index}", "room_id": room, "floor_number": floor}
        for index, (floor, room) in enumerate(((1, "BATH-1"), (1, "BATH-1"), (1, "BATH-2"), (2, "BATH-3"), (1, "BATH-GAP"), (1, "MISSING")))
    ]
    contract = build_cad_package_contract(payload)
    sanitary = next(file for file in contract.files if file.discipline == "sanitary")
    details = [sheet for sheet in sanitary.sheets if sheet.model_kind == "wet_room_detail"]
    assert len(details) == 3
    assert {(sheet.floor_number, sheet.viewport_crop_source_id) for sheet in details} == {
        (1, "BATH-1"), (1, "BATH-2"), (2, "BATH-3"),
    }
    assert all(sheet.scale == "1:25" for sheet in details)
    assert {gap.code for gap in sanitary.gaps} >= {
        "SANITARY_DETAIL_SOURCE_MISSING_F1_R03", "SANITARY_DETAIL_SOURCE_MISSING_F1_R04",
    }
    reordered = deepcopy(payload)
    reordered["composition"]["fixtures"].reverse()
    other = next(file for file in build_cad_package_contract(reordered).files if file.discipline == "sanitary")
    assert [sheet for sheet in other.sheets if sheet.model_kind == "wet_room_detail"] == details
    oversized = deepcopy(payload)
    oversized["composition"]["floors"][0]["rooms"][0]["boundary_vertices"] = [
        [0, 0], [20000, 0], [20000, 20000], [0, 20000],
    ]
    large = next(file for file in build_cad_package_contract(oversized).files if file.discipline == "sanitary")
    assert not any(sheet.viewport_crop_source_id == "BATH-1" for sheet in large.sheets)
    assert any(
        gap.code == "SANITARY_DETAIL_FIXTURE_COORDINATES_MISSING_F1_R01"
        for gap in large.gaps
    ), "An oversized room without fixture coordinates must fail closed, not emit empty tiles"


@pytest.mark.parametrize("rotation", [0, 90])
def test_oversized_wet_room_contract_covers_full_fixture_at_previous_crop_edge(rotation) -> None:
    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    composition["floors"][0]["rooms"] = [{"id": "BATH-EDGE", "name": "Bathroom",
        "boundary_vertices": [[0, 0], [20000, 0], [20000, 20000], [0, 20000]]}]
    first = {"fixture_id": "first-shower", "room_id": "BATH-EDGE", "floor_number": 1,
             "fixture_type": "shower", "x_mm": 8000, "y_mm": 12000, "rotation_deg": rotation,
             "presentation": {"width_mm": 300, "depth_mm": 600, "recipe_id": "SCAFFOLD-SAN-CONTOUR/1"}}
    composition["fixtures"] = [first]
    sanitary = next(file for file in build_cad_package_contract(payload).files if file.discipline == "sanitary")
    previous = next(sheet.viewport_crop_bounds_mm for sheet in sanitary.sheets if sheet.model_kind == "wet_room_detail")
    # The next anchor is inside the previous window, but its body crosses it.
    edge = {**first, "fixture_id": "edge-shower", "y_mm": previous[1] + 10}
    composition["fixtures"].append(edge)
    sanitary = next(file for file in build_cad_package_contract(payload).files if file.discipline == "sanitary")
    details = [sheet for sheet in sanitary.sheets if sheet.model_kind == "wet_room_detail"]
    half_x, half_y = ((150, 300) if rotation == 0 else (300, 150))
    for fixture in (first, edge):
        x, y = fixture["x_mm"], fixture["y_mm"]
        assert any(bounds[0] <= x-half_x and bounds[1] <= y-half_y
                   and x+half_x <= bounds[2] and y+half_y <= bounds[3]
                   for sheet in details if (bounds := sheet.viewport_crop_bounds_mm)), (
                       fixture["fixture_id"], [sheet.viewport_crop_bounds_mm for sheet in details])
    assert all(sheet.scale == "1:25" for sheet in details)
    from app.services.generators.discipline_dxf_package import _sheet_source_groups, _xdata_value
    from app.services.generators.sanitary_fixture_presentation import draw_fixture_contours
    document = ezdxf.new()
    document.appids.add(APPID_SCAFFOLD)
    document.layers.add("A-ROOM")
    document.layers.add("S-FIXT")
    room = document.modelspace().add_lwpolyline([[0, 0], [20000, 0], [20000, 20000], [0, 20000]],
                                               close=True, dxfattribs={"layer": "A-ROOM"})
    room.set_xdata(APPID_SCAFFOLD, [(1000, "ROOM"), (1000, "room_id=BATH-EDGE")])
    for fixture in (first, edge):
        draw_fixture_contours(document.modelspace(), fixture_type="shower", presentation=fixture["presentation"],
            center=(fixture["x_mm"], fixture["y_mm"]), rotation_deg=rotation, layer="S-FIXT",
            xdata=[(1000, "SANITARY_FIXTURE"), (1000, f"fixture_id={fixture['fixture_id']}"),
                   (1000, "room_id=BATH-EDGE"), (1000, "fixture_type=shower")])
    stream = io.StringIO()
    document.write(stream)
    source = ezdxf.read(io.StringIO(stream.getvalue()))
    for sheet in details:
        selected = _sheet_source_groups(sheet, "sanitary", {1: source}, payload)[0].entities
        bounds = sheet.viewport_crop_bounds_mm
        for fixture in (first, edge):
            x, y = fixture["x_mm"], fixture["y_mm"]
            expected = bounds[0] <= x-half_x and bounds[1] <= y-half_y and x+half_x <= bounds[2] and y+half_y <= bounds[3]
            actual = [entity for entity in selected if _xdata_value(entity, "fixture_id") == fixture["fixture_id"]]
            original = [entity for entity in source.modelspace() if _xdata_value(entity, "fixture_id") == fixture["fixture_id"]]
            assert len(actual) == (len(original) if expected else 0), (sheet.sheet_id, fixture["fixture_id"])
    reordered = deepcopy(payload)
    reordered["composition"]["fixtures"].reverse()
    other = next(file for file in build_cad_package_contract(reordered).files if file.discipline == "sanitary")
    assert [sheet for sheet in other.sheets if sheet.model_kind == "wet_room_detail"] == details


def test_package_contract_is_discipline_based_and_model_driven() -> None:
    contract = build_cad_package_contract(
        _drawing_payload(),
        orientation=None,
        orientation_source_status=None,
    )

    assert isinstance(contract, CadPackageContract)
    files = {item.discipline: item for item in contract.files}
    assert {item.file_name for item in files.values()} == {
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
        "S-STRUCTURAL-PRELIM.dxf",
    }
    assert {sheet.floor_number for sheet in files["architecture"].sheets if sheet.model_kind == "floor_plan"} == {1, 2}
    assert {sheet.floor_number for sheet in files["electrical"].sheets if sheet.model_kind == "lighting_rcp"} == {1, 2}
    assert {sheet.floor_number for sheet in files["sanitary"].sheets if sheet.model_kind == "sanitary_plan"} == {1, 2}
    assert not any(
        sheet.model_kind == "sanitary_riser_diagram"
        for sheet in files["sanitary"].sheets
    )
    architecture_kinds = [sheet.model_kind for sheet in files["architecture"].sheets]
    assert architecture_kinds == [
        "architecture_index",
        "site_plan",
        "floor_plan",
        "floor_plan",
        "roof_plan",
        "building_elevations",
        "building_section",
        "building_section",
        "opening_schedule",
    ]
    assert {gap.code for gap in files["architecture"].gaps} == {"ARCH_STOREY_SOURCE_GAP", "ARCH_SECTION_DETAIL_SOURCE_GAP"}
    assert all("ARCH_SECTION_DETAIL_SOURCE_GAP" in sheet.gap_codes
               for sheet in files["architecture"].sheets if sheet.model_kind == "building_section")
    assert all(gap.blocks_final for gap in files["architecture"].gaps)
    assert files["architecture"].final_status == "NEEDS_ENGINEER_INPUT"
    assert files["structural"].final_status == "NEEDS_ENGINEER_INPUT"
    assert contract.coordinate_system.units == "millimeters"
    assert contract.coordinate_system.x_axis == "EAST"
    assert contract.coordinate_system.y_axis == "NORTH"
    assert contract.coordinate_system.orientation == "north"
    assert contract.coordinate_system.source_status == "derived_preliminary"
    assert set(contract.required_package_files) == {
        "manifest.json",
        "cross-artifact-trace.json",
        "standards-report.json",
        "assumptions-and-gaps.pdf",
        "SCAFFOLD.dws",
        "plot-styles/SCAFFOLD-MONO.ctb",
        "fonts/cad-font-profile.json",
        "fonts/Sarabun-Regular.ttf",
        "fonts/OFL-Sarabun.txt",
    }


def test_architecture_contract_fails_closed_when_sheet_sources_are_missing() -> None:
    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    assert isinstance(composition, dict)
    composition["site_boundary"] = None
    composition["roof"] = {"planes": []}
    composition["section_lines"] = []
    floors = composition["floors"]
    assert isinstance(floors, list)
    for floor in floors:
        floor["wall_segments"] = []
        floor["openings"] = []

    contract = build_cad_package_contract(payload)
    architecture = next(
        item for item in contract.files if item.discipline == "architecture"
    )

    assert architecture.final_status == "NEEDS_ENGINEER_INPUT"
    assert {gap.code for gap in architecture.gaps} == {
        "ARCH_SITE_SOURCE_GAP",
        "ARCH_ROOF_SOURCE_GAP",
        "ARCH_ELEVATION_SOURCE_GAP",
        "ARCH_SECTION_SOURCE_GAP",
        "ARCH_OPENING_SOURCE_GAP",
    }
    assert [sheet.model_kind for sheet in architecture.sheets] == [
        "architecture_index",
        "floor_plan",
        "floor_plan",
    ]


@pytest.mark.parametrize("width", [None, 12.5])
@pytest.mark.parametrize("civil_v2", [False, True])
def test_site_sheet_discloses_missing_road_width(width: float | None, civil_v2: bool) -> None:
    from app.services.generators.cad_package_contract import _architecture_contract

    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    assert isinstance(composition, dict)
    site = composition["site_boundary"]
    assert isinstance(site, dict)
    site["road_frontage_edges"] = [[0, 1]]
    site["road_frontages"] = [{"start_vertex_index": 0, "end_vertex_index": 1, "road_width_m": width}]
    if civil_v2:
        composition["structural_v2"] = {"ground_floor": 1}
    architecture = _architecture_contract(composition, (1, 2))
    sheet = next(sheet for sheet in architecture.sheets if sheet.sheet_id == "A-101")
    code = "ARCH_ROAD_WIDTH_SOURCE_GAP"
    assert (code in sheet.gap_codes) is (civil_v2 and width is None)
    assert any(gap.code == code and gap.blocks_final for gap in architecture.gaps) is (civil_v2 and width is None)


def test_architecture_contract_reports_missing_opening_type_without_fabricating() -> None:
    for supplied_type, expected_gap in (
        ("door", "ARCH_WINDOW_SOURCE_GAP"),
        ("window", "ARCH_DOOR_SOURCE_GAP"),
    ):
        payload = _drawing_payload(structural=False)
        composition = payload["composition"]
        assert isinstance(composition, dict)
        floors = composition["floors"]
        assert isinstance(floors, list)
        for floor in floors:
            floor["openings"] = [
                {
                    "id": f"{supplied_type.upper()}-{floor['floor_number']}",
                    "opening_type": supplied_type,
                }
            ]

        contract = build_cad_package_contract(payload)
        architecture = next(
            item for item in contract.files if item.discipline == "architecture"
        )

        assert architecture.final_status == "NEEDS_ENGINEER_INPUT"
        assert expected_gap in {gap.code for gap in architecture.gaps}
        assert any(
            sheet.model_kind == "opening_schedule"
            for sheet in architecture.sheets
        )
        context_kinds = {"floor_plan", "lighting_rcp", "power_plan", "sanitary_plan", "wet_room_detail", "opening_schedule"}
        for discipline in contract.files:
            for sheet in discipline.sheets:
                if sheet.model_kind in context_kinds:
                    assert expected_gap in sheet.gap_codes
                    assert sheet.source_status == "needs_engineer_input"


@pytest.mark.parametrize(
    ("field", "replacement", "expected_gap"),
    (
        ("swing_side", None, "ARCH_DOOR_SWING_SOURCE_GAP"),
        ("swing_direction", None, "ARCH_DOOR_SWING_SOURCE_GAP"),
        ("swing_direction", "sliding", "ARCH_DOOR_SWING_SOURCE_GAP"),
        ("width_mm", None, "ARCH_OPENING_WIDTH_SOURCE_GAP"),
        ("width_mm", 0.005, "ARCH_OPENING_WIDTH_SOURCE_GAP"),
    ),
)
def test_architecture_contract_exposes_incomplete_opening_source_on_coordination_sheets(
    field: str,
    replacement: str | float | None,
    expected_gap: str,
) -> None:
    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    assert isinstance(composition, dict)
    floors = composition["floors"]
    assert isinstance(floors, list)
    if replacement is None:
        floors[0]["openings"][0].pop(field)
    else:
        floors[0]["openings"][0][field] = replacement

    contract = build_cad_package_contract(payload)
    for discipline in contract.files:
        context_sheets = [
            sheet
            for sheet in discipline.sheets
            if sheet.model_kind in {
                "floor_plan", "lighting_rcp", "power_plan", "sanitary_plan",
                "sanitary_plan_zone", "wet_room_detail", "opening_schedule",
            }
        ]
        if context_sheets:
            assert discipline.final_status == "NEEDS_ENGINEER_INPUT"
            assert expected_gap in {gap.code for gap in discipline.gaps}
            assert all(expected_gap in sheet.gap_codes for sheet in context_sheets)


def test_architecture_contract_requires_two_source_section_lines() -> None:
    payload = _drawing_payload(structural=False)
    composition = payload["composition"]
    assert isinstance(composition, dict)
    composition["section_lines"] = [{"section_id": "A-A"}]

    contract = build_cad_package_contract(payload)
    architecture = next(
        item for item in contract.files if item.discipline == "architecture"
    )

    assert architecture.final_status == "NEEDS_ENGINEER_INPUT"
    assert {gap.code for gap in architecture.gaps} == {
        "ARCH_SECTION_COVERAGE_INCOMPLETE", "ARCH_STOREY_SOURCE_GAP", "ARCH_SECTION_DETAIL_SOURCE_GAP"
    }


def test_structural_file_is_not_generated_without_structural_source() -> None:
    contract = build_cad_package_contract(
        _drawing_payload(structural=False),
        orientation="east",
        orientation_source_status="explicit_design_input",
    )

    assert all(item.discipline != "structural" for item in contract.files)
    assert contract.not_generated[0].discipline == "structural"
    assert contract.not_generated[0].status == "NOT_GENERATED"
    assert contract.coordinate_system.orientation == "east"
    assert contract.coordinate_system.source_status == "explicit_design_input"


def test_contract_payload_is_deterministic_and_contains_required_lineage() -> None:
    first = build_cad_package_contract(_drawing_payload()).to_payload()
    second = build_cad_package_contract(_drawing_payload()).to_payload()

    assert first == second
    assert first["schema"] == "scaffold.cad_package_contract/2"
    assert first["lineage"]["design_run_id"] == "30000000-0000-0000-0000-000000000001"
    assert first["drawing_model_hash"] == "a" * 64
    assert "HVAC" in first["unsupported_capabilities"]
    assert "FIRE_PROTECTION" in first["unsupported_capabilities"]


def test_cad_truth_fact_extractor_recomputes_spatial_and_count_contracts() -> None:
    package = _cad_truth_facts_package()

    facts = extract_cad_package_truth_facts(package)

    assert facts["package_sha256"] == hashlib.sha256(package).hexdigest()
    assert facts["drawing_model_hash"] == "a" * 64
    assert facts["floor_count"] == 2
    assert facts["floor_numbers"] == [1, 2]
    assert facts["room_count"] == 2
    assert facts["bathroom_count"] == 1
    assert facts["wet_core_side_by_floor"] == {"1": "left", "2": "none"}
    assert facts["site_boundary_bbox_mm"] == {
        "min_x": 0.0,
        "min_y": 0.0,
        "max_x": 10000.0,
        "max_y": 12000.0,
        "width": 10000.0,
        "depth": 12000.0,
    }
    assert facts["coordinate_contract"]["units"] == "millimeters"
    assert facts["coordinate_contract"]["orientation"] == "north"
    assert facts["target_files"] == [
        "A-ARCH.dxf",
        "E-ELECTRICAL.dxf",
        "P-SANITARY.dxf",
    ]
    assert len(facts["floor_geometry_hash"]) == 64
    assert len(facts["spatial_contract_hash"]) == 64


def test_cad_truth_fact_extractor_uses_source_room_bounds_without_footprint() -> None:
    facts = extract_cad_package_truth_facts(
        _cad_truth_facts_package(room_bounds_without_footprint=True)
    )

    assert facts["wet_core_side_by_floor"] == {"1": "left", "2": "none"}


def test_cad_truth_fact_extractor_rejects_proof_hash_tampering() -> None:
    with pytest.raises(ValueError, match="CAD proof hash mismatch"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_proof_hash=True)
        )


def test_cad_truth_fact_extractor_rejects_model_and_count_drift() -> None:
    with pytest.raises(ValueError, match="CAD drawing model hash drift"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_model_hash=True)
        )
    with pytest.raises(ValueError, match="CAD rooms count drift"):
        extract_cad_package_truth_facts(
            _cad_truth_facts_package(tamper_truth_count=True)
        )


@pytest.mark.parametrize("mutation", (None, "wrong_media", "wrong_dimensions", "undeclared", "wrong_scope", "wrong_scale_policy"))
def test_a2_dxf_plot_contract_is_sheet_specific_not_a_whitelist(mutation):
    from app.services.generators.cad_truth_gate import _verify_sheet_contracts

    manifest, bundle, _ = _drafting_fixture()
    contract = manifest["cad_package_contract"]["discipline_files"][0]
    sheet = contract["sheets"][0]
    sheet.update(model_kind="power_plan", power_annotation_mode="linked_overview",
        viewport_policy={"paper_format":"A2", "preferred_scale":100, "allowed_scales":[100]})
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode()))
    layout = document.layout("T-001")
    layout.dxf.paper_width = 594
    layout.dxf.paper_height = 420
    layout.dxf.paper_size = "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
    if mutation == "wrong_media":
        layout.dxf.paper_size = "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    elif mutation == "wrong_dimensions":
        layout.dxf.paper_width = 420
    elif mutation == "undeclared":
        sheet["viewport_policy"].pop("paper_format")
    elif mutation == "wrong_scope":
        sheet["model_kind"] = "panel_load_schedule"
    elif mutation == "wrong_scale_policy":
        sheet["viewport_policy"]["allowed_scales"] = [100,150]
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    checks, errors = [], []
    _verify_sheet_contracts(document=reopened, file_name="T-TEST.dxf", discipline="test",
        contract=contract, sheet_summaries=[], lineage={}, drawing_model_hash="", composition={},
        checks=checks, errors=errors)
    plot_check = next(row for row in checks if row["check"].endswith(":plot_style_contract"))
    assert plot_check["pass"] is (mutation is None), plot_check


@pytest.mark.parametrize(("plot_device", "plot_media"), [
    ("AutoCAD PDF (High Quality Print).pc3", "ISO_full_bleed_A3_(420.00_x_297.00_MM)"),
    ("DWG To PDF.pc3", "ISO_full_bleed_A3_(420.00_x_297.00_MM)"),
    ("", "ISO_full_bleed_A3_(420.00_x_297.00_MM)"),
    ("AutoCAD PDF (High Quality Print).pc3", "ezdxf_(420.00_x_297.00_MM)"),
    ("AutoCAD PDF (High Quality Print).pc3", "ISO_full_bleed_A3_(297.00_x_420.00_MM)"),
    ("AutoCAD PDF (High Quality Print).pc3", "ISO_full_bleed_A4_(297.00_x_210.00_MM)"),
    ("AutoCAD PDF (High Quality Print).pc3", ""),
])
def test_rendered_drafting_gate_reads_exact_dxf_and_png_sheet_set(
    plot_device: str, plot_media: str,
) -> None:
    from app.services.generators.cad_truth_gate import _verify_sheet_contracts

    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layout("T-001").dxf.plot_configuration_file = plot_device
    document.layout("T-001").dxf.paper_size = plot_media
    stream = io.StringIO()
    document.write(stream)
    bundle["T-TEST.dxf"] = stream.getvalue().encode("utf-8")

    checks, errors = [], []
    _verify_sheet_contracts(
        document=document, file_name="T-TEST.dxf", discipline="test",
        contract=manifest["cad_package_contract"]["discipline_files"][0],
        sheet_summaries=[], lineage={}, drawing_model_hash="",
        composition={}, checks=checks, errors=errors,
    )
    plot_check = next(row for row in checks if row["check"].endswith(":plot_style_contract"))
    expected_pass = (
        plot_device == "AutoCAD PDF (High Quality Print).pc3"
        and plot_media == "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
    )
    assert plot_check["pass"] is expected_pass, plot_check

    report = build_rendered_cad_drafting_report(manifest, bundle, images)

    assert report["verdict"] == ("PASS" if expected_pass else "FAIL"), report["errors"]
    if not expected_pass:
        assert report["sheets"][0]["category_scores"]["drafting_conventions"] < 80.0
        assert any("T-TEST.dxf T-001" in error for error in errors)
        return
    assert report["expected_sheet_count"] == 1
    assert report["evaluated_sheet_count"] == 1
    assert report["minimum_sheet_score"] >= 80.0
    assert report["minimum_category_score"] >= 80.0
    assert report["sheets"][0]["metrics"]["text_count"] == 3


@pytest.mark.parametrize("mutation", [
    "foreign", "untagged", "outside", "frozen", "plan_context",
    "power_foreign", "power_untagged", "power_outside", "power_frozen",
])
def test_rendered_drafting_gate_requires_isolated_presentation_content(mutation: str) -> None:
    manifest, bundle, images = _drafting_fixture()
    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    sheet["model_kind"] = "sanitary_riser_diagram"
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    _assert_clear_drafting_baseline(manifest, document, images)
    document.layers.new("P-ANNO")
    foreign = document.modelspace().add_line(
        (3_000, 4_100), (4_000, 4_100), dxfattribs={"layer": "P-ANNO"},
    )
    if mutation != "untagged":
        foreign.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=P-601")])
    if mutation == "outside":
        foreign.translate(100_000, 0, 0)
    elif mutation == "frozen":
        viewport = next(v for v in document.layout("T-001").query("VIEWPORT") if v.dxf.id > 1)
        viewport.freeze("P-ANNO")
    elif mutation == "plan_context":
        sheet["model_kind"] = "wet_room_detail"
    if mutation.startswith("power_"):
        sheet["model_kind"] = "power_plan"
        if mutation == "power_untagged":
            foreign.discard_xdata(APPID_SCAFFOLD)
        elif mutation == "power_outside":
            foreign.translate(100_000, 0, 0)
        elif mutation == "power_frozen":
            viewport = next(v for v in document.layout("T-001").query("VIEWPORT") if v.dxf.id > 1)
            viewport.freeze("P-ANNO")
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )
    metrics = report["sheets"][0]["metrics"]
    if mutation.startswith("power_"):
        isolation = build_presentation_isolation_report(stream.getvalue().encode("utf-8"), [sheet])
        assert isolation["verdict"] == ("FAIL" if mutation in {"power_foreign", "power_untagged"} else "PASS")
        assert len(isolation["checks"]) == 1
    if mutation in {"foreign", "untagged", "power_foreign", "power_untagged"}:
        assert report["verdict"] == "FAIL"
        assert report["sheets"][0]["category_scores"]["composition"] == 0
        assert metrics["foreign_presentation_entity_count"] == 1
        assert any(foreign.dxf.handle in example and "P-ANNO" in example
                   for example in metrics["foreign_presentation_entity_examples"])
    else:
        assert report["verdict"] == "PASS", report["errors"]
        assert metrics["foreign_presentation_entity_count"] == 0


@pytest.mark.parametrize("kind,offset", [
    ("sanitary_riser_diagram", (95_000.0, 15_000.0)),
    ("building_section", (-950_000.0, -125_000.0)),
    ("fixture_schedule", (0.0, 0.0)),
    ("floor_plan", (95_000.0, 15_000.0)),
])
def test_presentation_bays_rebase_source_offsets_without_scaling_or_moving_wcs(kind, offset) -> None:
    sheet = CadSheetContract("T-001", "T-001", "TEST", kind, None, (), "derived_preliminary", "NTS")
    bounds = (offset[0], offset[1], offset[0] + 20_000, offset[1] + 10_000)
    dx, dy = _presentation_bay_translation(sheet, 5, bounds)
    if kind == "floor_plan":
        assert (dx, dy) == (0, 0)
    else:
        assert (bounds[0] + bounds[2]) / 2 + dx == pytest.approx(600_000)
        assert (bounds[1] + bounds[3]) / 2 + dy == pytest.approx(0)
        assert (bounds[2] + dx) - (bounds[0] + dx) == pytest.approx(20_000)
        assert (bounds[3] + dy) - (bounds[1] + dy) == pytest.approx(10_000)


def test_rendered_drafting_gate_rejects_missing_and_blank_render() -> None:
    manifest, bundle, images = _drafting_fixture()
    missing_report = build_rendered_cad_drafting_report(manifest, bundle, {})
    assert missing_report["verdict"] == "FAIL"
    assert any("Missing AutoCAD-rendered PNG" in error for error in missing_report["errors"])

    image_document = fitz.open()
    page = image_document.new_page(width=1_200, height=800)
    blank_bytes = page.get_pixmap(alpha=False).tobytes("png")
    image_document.close()
    key = next(iter(images))
    blank_report = build_rendered_cad_drafting_report(
        manifest,
        bundle,
        {key: blank_bytes},
    )
    assert blank_report["verdict"] == "FAIL"
    assert blank_report["sheets"][0]["category_scores"]["composition"] < 80.0
    assert blank_report["sheets"][0]["category_scores"]["render_integrity"] < 80.0


@pytest.mark.parametrize("extra_clear_labels", [0, 24])
def test_rendered_drafting_gate_rejects_overlapping_text_from_dxf(
    extra_clear_labels: int,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    _add_clear_drafting_labels(document, extra_clear_labels)
    _assert_clear_drafting_baseline(manifest, document, images)
    duplicate = document.modelspace().add_text(
        "COLLISION",
        dxfattribs={"height": 300.0},
    )
    duplicate.set_placement((600.0, 4_800.0))
    duplicate.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["collision_pair_count"] >= 1
    assert sheet["category_scores"]["readability"] < 80.0
    assert any("IG-CRIT-TEXT-OVERLAP" in error for error in report["errors"])


@pytest.mark.parametrize(
    ("second_y", "collides"),
    [(150.0, True), (146.5, True), (144.79, True), (144.69, False)],
    ids=["overlap", "tight", "1.95mm-gap", "2.05mm-gap"],
)
def test_rendered_drafting_gate_enforces_paper_callout_clearance(
    second_y: float, collides: bool,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    for display_id, y in (("L01-WC-01", 150.0), ("L01-LAV-01", second_y)):
        label = layout.add_text(display_id, dxfattribs={"height": 2.5})
        label.set_placement((20.0, y))
        label.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "callout_placement=paper_space_rail"),
                (1000, f"display_id={display_id}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == ("FAIL" if collides else "PASS")
    sheet = report["sheets"][0]
    assert sheet["metrics"]["paper_callout_text_collision_count"] == int(collides)
    assert sheet["category_scores"]["readability"] == (0.0 if collides else 100.0)


def test_rendered_drafting_gate_rejects_sanitary_notes_inside_viewport() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    note = layout.add_text(
        "ROUTE IDS AND SLOPES: SEE P-602",
        dxfattribs={"height": 2.5},
    )
    note.set_placement((30.0, 100.0))
    note.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "SANITARY_PLAN_ROUTE_REFERENCE")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["paper_annotation_viewport_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_upside_down_model_text() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    text = next(
        entity
        for entity in document.modelspace().query("TEXT")
        if "cad_sheet_id=T-001"
        in [str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)]
    )
    text.dxf.rotation = 180.0
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["unreadable_text_rotation_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_room_label_on_grid_axis() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text(
        "BATHROOM",
        dxfattribs={"height": 300.0},
    )
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    grid = modelspace.add_line((0.0, 3_800.0), (9_000.0, 3_800.0))
    grid.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "GRID"), (1000, "cad_sheet_id=T-001")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_grid_clearance_violation_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_room_label_on_wall() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layers.new("A-WALL")
    modelspace = document.modelspace()
    room_label = modelspace.add_text("BATHROOM", dxfattribs={"height": 300.0})
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    modelspace.add_line(
        (500.0, 3_800.0), (3_000.0, 3_800.0),
        dxfattribs={"layer": "A-WALL"},
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )

    assert report["verdict"] == "FAIL"
    assert report["sheets"][0]["metrics"]["room_label_wall_clearance_violation_count"] == 1


@pytest.mark.parametrize("printed_name", ["Bedroom", None])
def test_rendered_drafting_gate_rejects_sanitary_room_name_drift(
    printed_name: str | None,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0][
        "model_kind"
    ] = "sanitary_plan"
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    boundary = document.modelspace().add_lwpolyline(
        ((1_000.0, 1_000.0), (3_000.0, 1_000.0),
         (3_000.0, 3_000.0), (1_000.0, 3_000.0)),
        close=True,
    )
    boundary.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001"),
         (1000, "room_id=R-001"), (1000, "name=Bathroom")],
    )
    if printed_name is not None:
        callout = document.layout("T-001").add_text(
            printed_name, dxfattribs={"height": 3.0},
        )
        callout.set_placement((10.0, 10.0))
        callout.set_xdata(
            APPID_SCAFFOLD,
            [(1000, "SANITARY_ROOM_CALLOUT"), (1000, "room_id=R-001"),
             (1000, "callout_label_role=name")],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_source_mismatch_count"] == 1


def test_rendered_drafting_gate_rejects_paper_leader_through_model_label() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text("BATHROOM", dxfattribs={"height": 300.0})
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    leader = document.layout("T-001").add_lwpolyline(
        ((70.0, 145.0), (70.0, 65.0)),
    )
    leader.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "SANITARY_FIXTURE_CALLOUT"), (1000, "fixture_id=F-001")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )

    assert report["verdict"] == "FAIL"
    assert (
        report["sheets"][0]["metrics"]["room_label_callout_clearance_violation_count"]
        == 1
    )


@pytest.mark.parametrize(
    ("fixture_layer", "source_tag"),
    (
        ("P-FIXT-F1", "fixture_id=F-001"),
        ("A-FIXT-F1", "quantity_source=false"),
    ),
)
def test_rendered_drafting_gate_rejects_room_label_over_source_fixture(
    fixture_layer: str, source_tag: str,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    if fixture_layer.startswith("A-"):
        manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0][
            "model_kind"
        ] = "floor_plan"
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layers.new(fixture_layer)
    modelspace = document.modelspace()
    room_label = modelspace.add_text("BATHROOM", dxfattribs={"height": 300.0})
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    fixture = modelspace.add_lwpolyline(
        ((900.0, 3_700.0), (3_000.0, 3_700.0), (3_000.0, 4_200.0),
         (900.0, 4_200.0)),
        close=True,
        dxfattribs={"layer": fixture_layer},
    )
    fixture.set_xdata(
        APPID_SCAFFOLD,
        [(1000, source_tag), (1000, "cad_sheet_id=T-001")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_fixture_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


def test_rendered_drafting_gate_rejects_pipe_through_room_label() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layers.new("P-PIPE-SAN-F1")
    modelspace = document.modelspace()
    room_label = modelspace.add_text("BATHROOM", dxfattribs={"height": 300.0})
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    pipe = modelspace.add_lwpolyline(
        ((500.0, 3_800.0), (2_000.0, 3_800.0)),
        dxfattribs={"layer": "P-PIPE-SAN-F1"},
    )
    pipe.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "route_id=DRAIN-01"), (1000, "cad_sheet_id=T-001")],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_route_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


@pytest.mark.parametrize("mutation", [None, "missing_block", "missing_text", "wrong_number",
                                    "invisible", "white", "layer_off", "override", "font", "small"])
def test_dimension_reader_requires_real_cached_numerical_ink(mutation) -> None:
    from app.services.generators.cad_quality import _dimension_graphics_errors
    from app.services.generators.dxf_generator import CompositeAssembler

    document = CompositeAssembler().doc
    dimension = document.modelspace().add_aligned_dim(
        (0, 0), (4000, 0), distance=300, dimstyle="SCAFFOLD-DIM-PLAN-1-50",
        dxfattribs={"layer": "A-DIMS"})
    dimension.render()
    entity = dimension.dimension
    text = next(e for e in document.blocks[entity.dxf.geometry] if e.dxftype() == "MTEXT")
    if mutation == "missing_block":
        entity.dxf.discard("geometry")
    elif mutation == "missing_text":
        document.blocks[entity.dxf.geometry].delete_entity(text)
    elif mutation == "wrong_number":
        text.text = "4500"
    elif mutation == "invisible":
        text.dxf.invisible = 1
    elif mutation == "white":
        text.dxf.true_color = 0xFFFFFF
    elif mutation == "layer_off":
        document.layers.get("A-DIMS").off()
    elif mutation == "override":
        entity.dxf.text = "4500"
    elif mutation == "font":
        entity.get_dim_style().dxf.dimtxsty = "missing-font-style"
    elif mutation == "small":
        text.dxf.char_height = 50
    errors = _dimension_graphics_errors(document, "DIM-CONTROL", default_scale=50)
    assert bool(errors) is (mutation is not None), errors
    assert all("CAD_DIMENSION_GRAPHICS: DIM-CONTROL/" in error for error in errors)


def test_fitted_viewport_updates_dimension_style_and_actual_cached_height() -> None:
    from app.services.generators.cad_quality import _dimension_graphics_errors
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.discipline_dxf_package import _normalize_text_for_scale

    document = CompositeAssembler().doc
    dimension = document.modelspace().add_aligned_dim(
        (0, 0), (30000, 0), distance=1000, dimstyle="SCAFFOLD-DIM-PLAN-1-50",
        dxfattribs={"layer": "A-DIMS"})
    dimension.render()
    before = tuple(dimension.dimension.dxf.defpoint2), tuple(dimension.dimension.dxf.defpoint3)
    _, solution = _normalize_text_for_scale([dimension.dimension], "1:50")
    assert solution.scale > 50
    assert dimension.dimension.dxf.dimstyle == f"SCAFFOLD-DIM-PLAN-1-{solution.scale}"
    assert before == (tuple(dimension.dimension.dxf.defpoint2), tuple(dimension.dimension.dxf.defpoint3))
    assert not _dimension_graphics_errors(document, "FITTED-DIM", default_scale=solution.scale)


def test_rendered_drafting_gate_counts_dimension_text_in_collisions() -> None:
    from app.services.generators.cad_rendered_drafting_gate import _entity_bounds

    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    dimension = document.modelspace().add_aligned_dim(
        (1000, 1000), (5000, 1000), distance=1000, override={"dimtxt": 250})
    dimension.render()
    dimension.dimension.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    text = next(e for e in dimension.dimension.virtual_entities() if e.dxftype() == "MTEXT")
    bounds = _entity_bounds(text)
    label = document.modelspace().add_mtext("GRID-B", dxfattribs={
        "insert": (bounds[0], bounds[3]), "char_height": 250, "width": 1000})
    label.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(manifest,
        {"T-TEST.dxf": stream.getvalue().encode()}, images)
    metrics = report["sheets"][0]["metrics"]
    assert metrics["collision_pair_count"] >= 1, metrics
    assert any("4000" in text and "GRID-B" in text for text in metrics["collision_examples"])
    assert report["sheets"][0]["category_scores"]["readability"] == 0


def test_rendered_drafting_gate_rejects_dimension_through_room_label() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text("BATHROOM", dxfattribs={"height": 300.0})
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    dimension = modelspace.add_linear_dim(
        base=(1_200.0, 0.0),
        p1=(900.0, 500.0),
        p2=(900.0, 5_000.0),
        angle=90.0,
    )
    # Native AutoCAD can draw a DIMENSION even when ezdxf has no geometry block.
    dimension.dimension.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["room_label_dimension_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


@pytest.mark.parametrize("kind", ["dimension_line", "closed_room_boundary", "untagged_line", "untagged_closed_boundary"])
@pytest.mark.parametrize("crosses", [False, True])
def test_rcp_device_boundary_gate_reads_planar_edges_without_trusting_labels(
    kind: str, crosses: bool,
) -> None:
    """Cheap gate mechanics, not a native/full-house acceptance substitute."""
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    label = modelspace.add_text("LIGHTING", dxfattribs={"height": 300.0})
    label.set_placement((1000.0, 3800.0))
    label.set_xdata(APPID_SCAFFOLD, [(1000, "RCP_LIGHT"), (1000, "cad_sheet_id=T-001"),
                                   (1000, "device_id=light-boundary-test")])
    x = 1400.0 if crosses else 8000.0
    if kind in {"dimension_line", "untagged_line"}:
        boundary = modelspace.add_line((x, 3200.0), (x, 4400.0))
        marker = "RCP_DIMENSION"
    else:
        # The intersecting side is the implicit closing edge, not points[1:].
        boundary = modelspace.add_lwpolyline(
            [(x, 3200.0), (x + 800.0, 3200.0), (x + 800.0, 4400.0), (x, 4400.0)], close=True,
        )
        marker = "RCP_ROOM"
    if kind.startswith("untagged"):
        manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]["model_kind"] = "lighting_rcp"
    else:
        boundary.set_xdata(APPID_SCAFFOLD, [(1000, marker), (1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )
    sheet = report["sheets"][0]
    assert sheet["metrics"]["rcp_device_boundary_overlap_count"] == int(crosses)
    if crosses:
        assert report["verdict"] == "FAIL"
        assert sheet["category_scores"]["readability"] == 0.0
        assert "device=light-boundary-test" in sheet["metrics"]["rcp_device_boundary_overlap_examples"][0]
    else:
        assert report["verdict"] == "PASS", report["errors"]


def test_rendered_drafting_gate_rejects_callout_through_room_label() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    room_label = modelspace.add_text(
        "BATHROOM",
        dxfattribs={"height": 300.0},
    )
    room_label.set_placement((1_000.0, 3_800.0))
    room_label.set_xdata(
        APPID_SCAFFOLD,
        [(1000, "ROOM"), (1000, "cad_sheet_id=T-001")],
    )
    leader = modelspace.add_lwpolyline(
        ((500.0, 3_800.0), (5_000.0, 3_800.0))
    )
    leader.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "SANITARY_ROUTE_CALLOUT"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "route_id=R-LABEL-COLLISION"),
        ],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert (
        sheet["metrics"]["room_label_callout_clearance_violation_count"] == 1
    )
    assert sheet["category_scores"]["readability"] == 0.0


@pytest.mark.parametrize("approved", (False, True))
@pytest.mark.parametrize("shape", ("crossing", "shared_trunk", "self_cross"))
@pytest.mark.parametrize("model_kind", ("floor_plan", "power_plan", "lighting_rcp", "sanitary_plan", "sanitary_plan_zone", "wet_room_detail"))
def test_actual_dxf_annotation_crossing_policy_keeps_self_and_trunk_failures(approved: bool, shape: str, model_kind: str) -> None:
    from app.services.generators.cad_package_contract import annotation_leader_crossings_allowed
    from app.services.generators.cad_rendered_drafting_gate import (
        _category_scores, _model_metrics, _pixel_metrics, RenderedSheetMetrics,
    )

    manifest, bundle, images = _drafting_fixture()
    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    sheet["model_kind"] = model_kind
    sheet["viewport_policy"] = {"allow_annotation_crossings": approved}
    assert annotation_leader_crossings_allowed(sheet) is approved
    assert not annotation_leader_crossings_allowed({**sheet, "model_kind": "electrical_single_line_diagram"})
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode()))
    paths = {
        "crossing": (((1000., 2000.), (7000., 2000.)), ((4000., 500.), (4000., 3500.))),
        "shared_trunk": (((1000., 2000.), (7000., 2000.)), ((3000., 2000.), (8000., 2000.))),
        "self_cross": (((1000., 1000.), (6000., 1000.), (6000., 3000.), (3000., 3000.), (3000., 500.)),),
    }[shape]
    for index, points in enumerate(paths):
        entity = document.modelspace().add_lwpolyline(points)
        marker = ("POWER_DEVICE_CALLOUT" if model_kind == "power_plan" else
                  "RCP_DEVICE_CALLOUT" if model_kind == "lighting_rcp" else
                  "ARCH_ROOM_CALLOUT" if model_kind == "floor_plan" else "SANITARY_FIXTURE_CALLOUT")
        key = "device_id" if model_kind in {"power_plan", "lighting_rcp"} else "room_id" if model_kind == "floor_plan" else "fixture_id"
        entity.set_xdata(APPID_SCAFFOLD, [(1000, marker),
            (1000, "cad_sheet_id=T-001"), (1000, f"{key}=ACTUAL-{index}")])
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    actual = _model_metrics(reopened, sheet)
    assert actual["leader_self_intersection_count"] == int(shape == "self_cross")
    assert actual["leader_overlap_count"] == int(shape == "shared_trunk")
    assert actual["leader_intersection_count"] == int(shape != "shared_trunk")
    assert actual["approved_leader_crossing_count"] == int(approved and shape == "crossing")
    metrics = RenderedSheetMetrics(**{**_pixel_metrics(next(iter(images.values()))), **actual})
    scores = _category_scores(document=reopened, sheet=sheet, metrics=metrics)
    assert (scores["readability"] >= 80) == (approved and shape == "crossing"), scores


@pytest.mark.parametrize("scale", [50., 100., 150.])
@pytest.mark.parametrize("gap,buffer,blocked", [(.51, .5, False), (.5, .5, True), (.49, .5, True),
                                           (-.01, .5, True), (.75, 1., True), (1.01, 1., False)])
def test_native_round_symbol_reader_measures_paper_clearance(scale, gap, buffer, blocked) -> None:
    from app.services.generators.cad_rendered_drafting_gate import _leader_obstructs_power_symbol

    document = ezdxf.new("R2010")
    block = document.blocks.new("ACTUAL-RING")
    block.add_circle((0., 0.), scale)
    block.add_line((-.7*scale, 0.), (.7*scale, 0.))
    document.modelspace().add_blockref(block.name, (10.*scale, 10.*scale))
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    symbol, = reopened.modelspace().query("INSERT")
    y = (11.+gap)*scale
    segments = (((5.*scale, y), (15.*scale, y)),)
    assert _leader_obstructs_power_symbol(symbol, segments, scale, circle_clearance=buffer*scale) == blocked
    # A rectangular symbol never inherits the circle exception.
    rect = reopened.blocks.new("ACTUAL-RECTANGLE")
    rect.add_lwpolyline([(9.*scale, 9.*scale), (11.*scale, 9.*scale),
                       (11.*scale, 11.*scale), (9.*scale, 11.*scale)], close=True)
    rectangular = reopened.modelspace().add_blockref(rect.name, (0., 0.))
    if gap <= 1.:
        assert _leader_obstructs_power_symbol(rectangular, segments, scale, circle_clearance=.5*scale)


@pytest.mark.parametrize("count,required", [(24, False), (25, False), (26, False), (27, True)])
def test_rcp_reader_capacity_matches_physical_full_name_reservations(count, required) -> None:
    from app.services.generators.cad_truth_gate import _verify_rcp_linked_overviews

    # Missing layouts are immaterial below the density threshold; ordinary
    # layout/inventory readers still check those sheets. Above it this reader
    # independently requires linked details, even when mode metadata is removed.
    source = {"floors": [{"floor_number": 1, "rooms": [{"id": f"room-{i}"} for i in range(count)]}], "devices": []}
    errors, checks = [], []
    _verify_rcp_linked_overviews(document=ezdxf.new("R2010"), file_name="E-ELECTRICAL.dxf", composition=source,
        contract={"sheets": [{"sheet_id": "E-101", "model_kind": "lighting_rcp", "floor_number": 1}]},
        checks=checks, errors=errors)
    assert bool(errors) == required and bool(checks) == required


@pytest.mark.parametrize("mutation", [None, "legend", "link", "detail", "symbol", "overview_symbol", "hidden_symbol", "name", "reference", "scale", "crop", "mode"])
def test_rcp_linked_reader_checks_actual_dxf_detail_ink(mutation) -> None:
    from app.services.generators.cad_truth_gate import _verify_rcp_linked_overviews
    from app.services.generators.cad_package_contract import (
        CadSheetContract, CadViewportPolicy, annotation_legend_vertical_layout,
    )
    from app.services.generators.dxf_architectural_views import _add_light_symbol
    from app.services.generators.discipline_dxf_package import (
        _draw_rcp_overview_legend, _reflow_rcp_device_annotations,
    )

    document = ezdxf.new("R2010")
    document.appids.new("SCAFFOLD")
    document.layers.new("E-TEXT")
    document.layers.new("E-LIGHT")
    document.styles.new("ARIAL", dxfattribs={"font": "Arial.ttf"})
    source = {"floors": [{"floor_number": 1, "rooms": [{"id": "room-1", "name": "Room 1",
        "boundary_vertices": [(0, 0), (4000, 0), (4000, 5000), (0, 5000)]}]}],
        "devices": [{"id": "light-1", "room_id": "room-1", "floor_number": 1, "device_type": "light", "label": "L-01"}]}
    overview = {"sheet_id": "E-101", "model_kind": "lighting_rcp", "floor_number": 1,
                "rcp_annotation_mode": "linked_overview", "rcp_detail_sheet_ids": ["E-101-R01"]}
    detail = {"sheet_id": "E-101-R01", "model_kind": "lighting_rcp", "floor_number": 1,
              "rcp_annotation_mode": "full_detail", "viewport_crop_mode": "source_rcp_room",
              "viewport_crop_source_id": "room-1", "viewport_crop_bounds_mm": (-400, -400, 4400, 5400)}
    layout = document.layouts.new("E-101")
    vp = layout.add_viewport(center=(210, 190), size=(300, 160), view_center_point=(2000, 2500), view_height=8000)
    sheet = CadSheetContract("E-101", "E-101", "RCP", "lighting_rcp", 1, (), "derived_preliminary", "1:50",
        rcp_annotation_mode="linked_overview", rcp_detail_sheet_ids=("E-101-R01",),
        viewport_policy=CadViewportPolicy(bottom_annotation_band_height_mm=32+annotation_legend_vertical_layout(2)[1],
            bottom_legend_reserved_height_mm=annotation_legend_vertical_layout(2)[1]))
    _draw_rcp_overview_legend(layout, sheet, vp)
    detail_layout = document.layouts.new("E-101-R01")
    detail_layout.add_viewport(center=(210, 190), size=(300, 160), view_center_point=(2000, 2500), view_height=8000)
    model = document.modelspace()
    _add_light_symbol(model, (2000, 2500), "L-01", [(1000, "RCP_LIGHT"), (1000, "device_id=light-1"),
        (1000, "room_id=room-1"), (1000, "circuit_id=C-01"), (1000, "cad_sheet_id=E-101-R01")])
    boundary = model.add_lwpolyline([(0, 0), (4000, 0), (4000, 5000), (0, 5000)], close=True)
    boundary.set_xdata("SCAFFOLD", [(1000, "RCP_ROOM"), (1000, "room_id=room-1"), (1000, "cad_sheet_id=E-101-R01")])
    for row in model.query("MTEXT"):
        row.dxf.style = "ARIAL"
    entities = list(model)
    _reflow_rcp_device_annotations(entities)
    symbol = next(iter(model.query("CIRCLE")))
    label = next(iter(model.query("MTEXT")))
    document.layers.new("E-LIGHT-OVERVIEW")
    overview_symbol = symbol.copy()
    overview_symbol.dxf.layer = "E-LIGHT-OVERVIEW"
    overview_symbol.set_xdata("SCAFFOLD", [(tag.code, "cad_sheet_id=E-101" if str(tag.value).startswith("cad_sheet_id=") else tag.value)
                                         for tag in symbol.get_xdata("SCAFFOLD")])
    model.add_entity(overview_symbol)
    vp.frozen_layers = ["E-LIGHT"]
    next(row for row in detail_layout.query("VIEWPORT") if row.dxf.id > 1).frozen_layers = ["E-LIGHT-OVERVIEW"]
    if mutation == "legend":
        layout.delete_entity(next(row for row in layout.query("TEXT") if "RCP_OVERVIEW_LEGEND" in [str(t.value) for t in row.get_xdata("SCAFFOLD")] ))
    elif mutation == "link":
        next(row for row in layout.query("TEXT") if row.dxf.text.startswith("Detail:")).dxf.text = "Wrong detail"
    elif mutation == "detail":
        document.layouts.delete("E-101-R01")
    elif mutation == "symbol":
        model.delete_entity(symbol)
    elif mutation == "overview_symbol":
        model.delete_entity(overview_symbol)
    elif mutation == "hidden_symbol":
        symbol.dxf.true_color = 0xFFFFFF
    elif mutation == "name":
        label.text = "Wrong fixture\\PL-01"
    elif mutation == "reference":
        label.text = "Lighting fixture\\PWRONG"
    elif mutation == "scale":
        next(row for row in detail_layout.query("VIEWPORT") if row.dxf.id > 1).dxf.view_height = 9000
    elif mutation == "crop":
        detail["viewport_crop_bounds_mm"] = (-400, -400, 4500, 5400)
    elif mutation == "mode":
        overview.pop("rcp_annotation_mode")
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    errors, checks = [], []
    _verify_rcp_linked_overviews(document=reopened, file_name="E-ELECTRICAL.dxf", composition=source,
        contract={"sheets": [overview, detail]}, checks=checks, errors=errors)
    assert len(checks) == 1
    assert bool(errors) == (mutation is not None), errors


def test_rendered_drafting_gate_rejects_crossing_sanitary_callouts() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (8_000.0, 4_000.0)),
            ((1_000.0, 4_000.0), (8_000.0, 1_000.0)),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_count"] == 2
    assert sheet["metrics"]["leader_intersection_count"] == 1
    assert sheet["category_scores"]["readability"] < 80.0


def test_rendered_drafting_gate_rejects_overlapping_sanitary_callouts() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (5_000.0, 1_000.0), (5_000.0, 3_000.0)),
            ((3_000.0, 1_000.0), (7_000.0, 1_000.0), (7_000.0, 4_000.0)),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_intersection_count"] == 0
    assert sheet["metrics"]["leader_overlap_count"] == 1
    assert sheet["category_scores"]["readability"] < 80.0


@pytest.mark.parametrize("scale", (50., 150.))
@pytest.mark.parametrize("angle", (0., 90.))
@pytest.mark.parametrize("near_tail", (False, True))
def test_drafting_reader_checks_own_landing_clearance_in_actual_paper_units(scale: float, angle: float, near_tail: bool) -> None:
    manifest, bundle, _images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode()))
    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    # Deliberately keep declared scale1:100: clearance must follow the actual
    # viewport projection, not a metadata declaration.
    layout = document.layout("T-001")
    viewport = next(v for v in layout.query("VIEWPORT") if v.dxf.id > 1)
    viewport.dxf.view_height = scale*float(viewport.dxf.height)
    viewport.dxf.view_twist_angle = angle
    gap = .05 if near_tail else 1.05
    leader = layout.add_lwpolyline(((100., 120.), (100., 100.+gap), (106., 100.+gap),
                                   (106., 100.), (102., 100.)))
    leader.set_xdata(APPID_SCAFFOLD, [(1000, "POWER_DEVICE_CALLOUT"),
        (1000, "cad_sheet_id=T-001"), (1000, "device_id=SOURCE-SELF")])
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics
    metrics = _model_metrics(reopened, sheet)
    assert metrics["leader_overlap_count"] == int(near_tail), (
        "Delivered DXF reader missed near-backtracking at0.05mm paper or falsely rejected1.05mm",
        scale, angle, metrics["leader_overlap_examples"],
    )
    if near_tail:
        assert any("SOURCE-SELF" in value and "self" in value for value in metrics["leader_overlap_examples"])


@pytest.mark.parametrize("shape", ["clear", "backtrack", "self-cross"])
def test_rendered_drafting_gate_reads_self_intersecting_leader_ink(shape: str) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    points = {
        "clear": ((1000., 1000.), (7000., 1000.), (7000., 3000.)),
        "backtrack": ((1000., 1000.), (7000., 1000.), (5000., 1000.), (5000., 3000.)),
        "self-cross": ((1000., 1000.), (6000., 1000.), (6000., 4000.), (3000., 4000.), (3000., 500.)),
    }[shape]
    leader = document.modelspace().add_lwpolyline(points)
    leader.set_xdata(APPID_SCAFFOLD, [
        (1000, "SANITARY_ROUTE_CALLOUT"), (1000, "cad_sheet_id=T-001"), (1000, "route_id=R-SELF"),
    ])
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images)
    assert report["verdict"] == ("PASS" if shape == "clear" else "FAIL"), report["errors"]
    metrics = report["sheets"][0]["metrics"]
    assert metrics["leader_intersection_count"] == int(shape == "self-cross")
    assert metrics["leader_overlap_count"] == int(shape == "backtrack")
    if shape != "clear":
        examples = metrics["leader_intersection_examples"] + metrics["leader_overlap_examples"]
        assert any("R-SELF" in item and "self" in item for item in examples)
        assert any("IG-CRIT-ANCHOR" in item for item in report["errors"])


@pytest.mark.parametrize("shared_trunk", [True, False])
def test_rendered_drafting_gate_distinguishes_shared_trunk_from_endpoint_touch(
    shared_trunk: bool,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    modelspace = document.modelspace()
    for index, points in enumerate(
        (
            ((1_000.0, 1_000.0), (5_000.0, 1_000.0), (5_000.0, 3_000.0)),
            (
                ((1_000.0, 1_000.0), (6_000.0, 1_000.0), (6_000.0, 4_000.0))
                if shared_trunk
                else ((1_000.0, 1_000.0), (1_000.0, 4_000.0), (6_000.0, 4_000.0))
            ),
        ),
        start=1,
    ):
        leader = modelspace.add_lwpolyline(points)
        leader.set_xdata(
            APPID_SCAFFOLD,
            [
                (1000, "SANITARY_ROUTE_CALLOUT"),
                (1000, "cad_sheet_id=T-001"),
                (1000, f"route_id=R-{index}"),
            ],
        )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == ("FAIL" if shared_trunk else "PASS"), report["errors"]
    sheet = report["sheets"][0]
    assert sheet["metrics"]["leader_intersection_count"] == 0
    assert sheet["metrics"]["leader_overlap_count"] == int(shared_trunk)
    if shared_trunk:
        assert "R-1 <> R-2" in sheet["metrics"]["leader_overlap_examples"][0]
        assert any("IG-CRIT-ANCHOR-TRUNK" in error for error in report["errors"])


def test_rendered_drafting_gate_rejects_sld_connection_off_symbol_ports() -> None:
    manifest, bundle, images = _sld_drafting_fixture()
    baseline = build_rendered_cad_drafting_report(manifest, bundle, images)
    assert baseline["verdict"] == "PASS", baseline["errors"]

    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    connection = next(
        entity
        for entity in document.modelspace().query("LWPOLYLINE")
        if "E_SLD_CONNECTION" in [
            str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)
        ]
    )
    connection.set_points(((1_000.0, 4_500.0), (1_000.0, 3_150.0)))
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["sld_disconnected_connection_count"] == 1
    assert sheet["category_scores"]["drafting_conventions"] == 0.0


def test_rendered_drafting_gate_rejects_truncated_schedule_cells() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    truncated = document.modelspace().add_text(
        "ROUTE-IDENTIFIER...",
        dxfattribs={"height": 300.0},
    )
    truncated.set_placement((600.0, 6_000.0))
    truncated.set_xdata(
        APPID_SCAFFOLD,
        [
            (1000, "SCHEDULE_CELL"),
            (1000, "cad_sheet_id=T-001"),
            (1000, "cad_text_contract=true"),
            (1000, "text_zone_width_mm=6000"),
            (1000, "text_zone_height_mm=700"),
            (1000, "schedule_field=PIPE ID"),
            (1000, "display_truncated=true"),
        ],
    )
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["truncated_schedule_cell_count"] == 1
    assert sheet["category_scores"]["readability"] == 0.0


@pytest.mark.parametrize("twist", [0., 90.])
@pytest.mark.parametrize("mutation", [None, "wrong_kind", "wrong_room", "bad_source_bounds", "missing_boundary", "outside_crop", "unknown_mode"])
def test_rcp_crop_requires_actual_room_source_in_truth_and_rendered_readers(twist, mutation) -> None:
    from app.services.generators.cad_truth_gate import _verify_sheet_contracts
    from app.services.generators.cad_rendered_drafting_gate import _source_crop_bounds

    manifest, bundle, _ = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode()))
    sheet = manifest["cad_package_contract"]["discipline_files"][0]["sheets"][0]
    crop = (-500., -500., 9500., 6000.)
    mode = "unknown_crop" if mutation == "unknown_mode" else "source_rcp_room"
    sheet.update(model_kind="lighting_rcp", floor_number=1, viewport_crop_mode=mode,
                 viewport_crop_source_id="room-1", viewport_crop_bounds_mm=crop)
    viewport = next(row for row in document.layout("T-001").query("VIEWPORT") if row.dxf.id > 1)
    viewport.dxf.center = (210., 150.)
    viewport.dxf.width, viewport.dxf.height, viewport.dxf.view_height = 300., 210., 10500.
    viewport.dxf.view_twist_angle = twist
    viewport.dxf.view_center_point = (4500., 2500.) if twist == 0. else (-2500., 4500.)
    viewport.set_xdata(APPID_SCAFFOLD, [(1000, f"viewport_crop_mode={mode}"),
        (1000, "viewport_crop_source_kind="+("plan_zone" if mutation == "wrong_kind" else "room_boundary")),
        (1000, "viewport_crop_source_id=room-1"),
        (1000, "viewport_crop_bounds_mm="+",".join(map(str, crop if mutation != "outside_crop" else (0., 0., 90000., 90000.)))),
        (1000, "viewport_crop_source_bounds_mm="+",".join(map(str, crop if mutation != "bad_source_bounds" else (0., 0., 1., 1.))))])
    if mutation != "missing_boundary":
        boundary = document.modelspace().add_lwpolyline([(0., 0.), (9000., 0.), (9000., 5000.), (0., 5000.)], close=True)
        boundary.set_xdata(APPID_SCAFFOLD, [(1000, "RCP_ROOM"), (1000, "cad_sheet_id=T-001"),
            (1000, "source_layer=A-CEILING"), (1000, "room_id="+("wrong-room" if mutation == "wrong_room" else "room-1"))])
    stream = io.StringIO()
    document.write(stream)
    reopened = ezdxf.read(io.StringIO(stream.getvalue()))
    checks, errors = [], []
    _verify_sheet_contracts(document=reopened, file_name="T-TEST.dxf", discipline="electrical",
        contract=manifest["cad_package_contract"]["discipline_files"][0], sheet_summaries=[], lineage={},
        drawing_model_hash="", composition={}, checks=checks, errors=errors)
    check, = [row for row in checks if row["check"].endswith(":source_proven_detail_crop")]
    assert check["pass"] == (mutation is None), check
    actual_view = next(row for row in reopened.layout("T-001").query("VIEWPORT") if row.dxf.id > 1)
    assert (_source_crop_bounds(sheet=sheet, viewport=actual_view, entities=list(reopened.modelspace())) is not None) == (mutation is None)


@pytest.mark.parametrize("entity_kind", ["text", "horizontal_line", "vertical_line"])
@pytest.mark.parametrize("visibility", ["plotted", "viewport_frozen", "layer_frozen", "off", "nonplot", "invisible"])
def test_rendered_drafting_gate_rejects_viewport_clipping(entity_kind: str, visibility: str) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    if entity_kind == "text":
        clipped = document.modelspace().add_text(
            "OUTSIDE VIEWPORT", dxfattribs={"height": 300.0},
        )
        clipped.set_placement((40_000.0, 40_000.0))
    else:
        end = (41_000.0, 40_000.0) if entity_kind == "horizontal_line" else (40_000.0, 41_000.0)
        clipped = document.modelspace().add_line((40_000.0, 40_000.0), end)
    clipped.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    document.layers.new("CLIPPING-CONTROL")
    clipped.dxf.layer = "CLIPPING-CONTROL"
    layer = document.layers.get("CLIPPING-CONTROL")
    if visibility == "viewport_frozen":
        viewport = next(v for v in document.layout("T-001").query("VIEWPORT") if v.dxf.id > 1)
        viewport.frozen_layers = ["CLIPPING-CONTROL"]
    elif visibility == "layer_frozen":
        layer.freeze()
    elif visibility == "off":
        layer.off()
    elif visibility == "nonplot":
        layer.dxf.plot = 0
    elif visibility == "invisible":
        clipped.dxf.invisible = 1
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == ("FAIL" if visibility == "plotted" else "PASS"), report["errors"]
    sheet = report["sheets"][0]
    assert sheet["metrics"]["viewport_clipped_entity_count"] == (1 if visibility == "plotted" else 0)
    assert sheet["category_scores"]["composition"] == (0.0 if visibility == "plotted" else 100.0)


@pytest.mark.parametrize("mutation", (None, "no_crop", "wrong_kind", "missing_room", "bad_source_bounds",
                                     "foreign_layer", "clipped_text", "outside_crop"))
def test_plan_zone_stair_crop_requires_actual_geometry_and_proven_source_scope(mutation):
    from app.services.generators.cad_rendered_drafting_gate import _model_metrics

    document = ezdxf.new("R2010")
    document.appids.new(APPID_SCAFFOLD)
    document.layouts.rename("Layout1", "P-211")
    layout = document.layouts.get("P-211")
    viewport = layout.add_viewport(center=(210., 140.), size=(125., 40.),
                                   view_center_point=(3000., 2200.), view_height=2000.)
    viewport.dxf.id = 2
    crop = (0., 1200., 6000., 3200.)
    metadata = [(1000, "viewport_crop_mode=source_plan_zone"), (1000, "viewport_crop_source_id=F1-Z1"),
                (1000, "viewport_crop_source_kind="+("room_boundary" if mutation == "wrong_kind" else "plan_zone")),
                (1000, "viewport_crop_bounds_mm="+",".join(map(str, crop))),
                (1000, "viewport_crop_source_bounds_mm="+(",".join(map(str, crop)) if mutation != "bad_source_bounds" else "0,0,1,1"))]
    viewport.set_xdata(APPID_SCAFFOLD, metadata)
    if mutation != "missing_room":
        room = document.modelspace().add_lwpolyline(((2000., 1500.), (3000., 1500.),
                    (3000., 2500.), (2000., 2500.)), close=True)
        room.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=P-211"), (1000, "source_layer=A-ROOM"),
                                      (1000, "room_id=actual-room")])
    if mutation == "clipped_text":
        stair = document.modelspace().add_text("DN", dxfattribs={"height": 100., "insert": (500., 1000.)})
    else:
        # The current P211/P212 source stair bounds, not a made-up crop declaration.
        stair = document.modelspace().add_lwpolyline(((500., 1000.), (1700., 1000.),
                    (1700., 3580.), (500., 3580.)), close=True)
        if mutation == "outside_crop":
            stair.translate(9000., 0., 0.)
    stair.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=P-211"),
        (1000, "source_layer="+("E-POWER" if mutation == "foreign_layer" else "A-STAIR"))])
    sheet = {"sheet_id": "P-211", "viewport_scale": "1:50", "model_kind": "sanitary_plan_zone", "viewport_crop_mode": None if mutation == "no_crop" else "source_plan_zone",
             "viewport_crop_source_id": "F1-Z1", "viewport_crop_bounds_mm": crop}
    stream = io.StringIO()
    document.write(stream)
    actual = _model_metrics(ezdxf.read(io.StringIO(stream.getvalue())), sheet)
    assert actual["viewport_clipped_entity_count"] == (0 if mutation is None else 1), actual
    assert actual["intentional_detail_crop_entity_count"] == (1 if mutation is None else 0), actual


def _add_clear_drafting_labels(document: ezdxf.document.Drawing, count: int) -> None:
    for index in range(count):
        label = document.modelspace().add_text(
            str(index), dxfattribs={"height": 300.0},
        )
        label.set_placement((2_500.0 + index % 6 * 1_000.0, 500.0 + index // 6 * 700.0))
        label.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])


def _assert_clear_drafting_baseline(manifest, document, images) -> None:
    stream = io.StringIO()
    document.write(stream)
    baseline = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )
    assert baseline["verdict"] == "PASS", baseline["errors"]
    assert baseline["sheets"][0]["metrics"]["collision_pair_count"] == 0


@pytest.mark.parametrize("extra_clear_labels", [0, 24])
def test_rendered_drafting_gate_rejects_model_text_below_2_5mm_on_paper(
    extra_clear_labels: int,
) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    _add_clear_drafting_labels(document, extra_clear_labels)
    _assert_clear_drafting_baseline(manifest, document, images)
    text = document.modelspace().add_text(
        "2.4 MM PAPER TEXT", dxfattribs={"height": 240.0},
    )
    text.set_placement((500.0, 4_000.0))
    text.set_xdata(APPID_SCAFFOLD, [(1000, "cad_sheet_id=T-001")])
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )
    assert report["verdict"] == "FAIL"
    assert report["sheets"][0]["metrics"]["small_text_count"] == 1
    assert any("IG-CRIT-TEXT-SIZE" in error for error in report["errors"])


@pytest.mark.parametrize("entity_kind", ["text", "line", "attribute", "nested_block", "hidden_attribute"])
def test_rendered_drafting_gate_checks_printable_paper_content(entity_kind: str) -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    # Reproduce the native title clipping: paper-edge coordinates, but a
    # 20 mm bottom printer margin. The model viewport itself still fits.
    layout.dxf.plot_origin_x_offset = -layout.dxf.left_margin
    layout.dxf.plot_origin_y_offset = -layout.dxf.bottom_margin
    if entity_kind == "text":
        layout.add_text("SCAFFOLD TRACE", dxfattribs={"height": 2.5, "insert": (160, 12)})
    elif entity_kind == "line":
        layout.add_line((160, 12), (180, 12))
    else:
        block = document.blocks.new("PAPER-CONTENT")
        if entity_kind == "nested_block":
            nested = document.blocks.new("PAPER-NESTED")
            nested.add_line((0, 0), (20, 0))
            block.add_blockref("PAPER-NESTED", (0, 0))
        reference = layout.add_blockref("PAPER-CONTENT", (160, 12))
        if entity_kind != "nested_block":
            attribute = reference.add_attrib("TRACE", "FULL-ID", (160, 12), dxfattribs={"height": 2.5})
            attribute.is_invisible = entity_kind == "hidden_attribute"
    stream = io.StringIO()
    document.write(stream)
    report = build_rendered_cad_drafting_report(
        manifest, {"T-TEST.dxf": stream.getvalue().encode("utf-8")}, images,
    )
    hidden = entity_kind == "hidden_attribute"
    assert report["verdict"] == ("PASS" if hidden else "FAIL")
    metrics = report["sheets"][0]["metrics"]
    assert metrics["paper_clipped_entity_count"] == (0 if hidden else 1)
    assert metrics["viewport_outside_printable_area_count"] == 0


def test_rendered_drafting_gate_rejects_viewport_outside_printable_area() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    layout.dxf.paper_width = 297.0
    layout.dxf.paper_height = 210.0
    layout.dxf.left_margin = 10.0
    layout.dxf.right_margin = 10.0
    layout.dxf.top_margin = 20.0
    layout.dxf.bottom_margin = 20.0
    viewport = next(entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1)
    viewport.dxf.center = (140.0, 170.0)
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["viewport_outside_printable_area_count"] == 1
    assert sheet["category_scores"]["composition"] == 0.0


def test_rendered_drafting_gate_honors_default_layout_margins() -> None:
    """DXF default margins are authoritative even when not stored as tags."""

    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    layout = document.layout("T-001")
    viewport = next(entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1)
    # A3 default margins are 7.5 mm left/right and 20 mm top/bottom. This
    # viewport crosses the actual top margin but not an artificial 0..297 box.
    # Top is 265 in layout coordinates but 285 on paper after the default
    # 20 mm printable-origin translation, beyond the 277 mm printable edge.
    viewport.dxf.center = (140.0, 160.0)
    viewport.dxf.height = 210.0
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    sheet = report["sheets"][0]
    assert sheet["metrics"]["viewport_outside_printable_area_count"] == 1


def test_rendered_drafting_gate_rejects_plot_contract_tampering() -> None:
    manifest, bundle, images = _drafting_fixture()
    document = ezdxf.read(io.StringIO(bundle["T-TEST.dxf"].decode("utf-8")))
    document.layout("T-001").dxf.current_style_sheet = ""
    stream = io.StringIO()
    document.write(stream)

    report = build_rendered_cad_drafting_report(
        manifest,
        {"T-TEST.dxf": stream.getvalue().encode("utf-8")},
        images,
    )

    assert report["verdict"] == "FAIL"
    assert report["sheets"][0]["category_scores"]["drafting_conventions"] < 80.0
