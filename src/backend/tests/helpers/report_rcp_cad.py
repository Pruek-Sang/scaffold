"""Actual RCP contributor and independent saved-edge/numeric-ink readers.

This is a modelspace component, not a full export, paper scale or cable routing
certification. All source values come from retained or fresh real export input.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf import bbox
from ezdxf.addons.drawing.properties import RenderContext
from ezdxf.path import make_path
from shapely.geometry import LineString, box

from app.services.generators.base import DXFDeviceInput, DXFFloorInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.dxf_architectural_views import draw_reflected_ceiling_view
from app.services.generators.dxf_generator import CompositeAssembler, WallContributor


def data(entity: Any) -> dict[str, str]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return {}
    return {key: value for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000
            and "=" in str(tag.value) for key, value in [str(tag.value).split("=", 1)]}


def markers(entity: Any) -> set[str]:
    return {str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000} if entity.has_xdata(APPID_SCAFFOLD) else set()


def render_actual_rcp(floor: DXFFloorInput, devices: list[DXFDeviceInput], directory: Path) -> Any:
    before = deepcopy((floor, devices))
    assembler = CompositeAssembler()
    WallContributor().contribute(assembler.msp, floor.wall_segments, floor.openings, 0, 0,
                                 "LOCAL_RCP_COMPONENT_NOT_FULL_EXPORT")
    result = draw_reflected_ceiling_view(
        assembler.msp, floor, devices, offset_x=0, offset_y=0,
        audit_tag="LOCAL_RCP_COMPONENT_NOT_FULL_EXPORT", ceiling_height_m=None,
    )
    assert result is not None and (floor, devices) == before
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"actual-rcp-floor-{floor.floor_number}.dxf"
    assembler.doc.saveas(path)
    return ezdxf.readfile(path)


def verify_rcp_control_source(document: Any, floor: DXFFloorInput, devices: list[DXFDeviceInput]) -> list[dict[str, Any]]:
    room_ids = {str(room["id"]) for room in floor.rooms}
    sources = {str(row.id): row for row in devices}
    assert len(sources) == len(devices)
    lights = {key: row for key, row in sources.items() if row.device_type == "light" and row.room_id in room_ids}
    switches = {key: row for key, row in sources.items() if row.device_type == "switch" and row.room_id in room_ids}
    assert lights and switches
    expected = {}
    for identity, switch in switches.items():
        targets = switch.properties["controlled_device_ids"]
        assert isinstance(targets, list) and len(set(targets)) == len(targets)
        for target in targets:
            assert str(target) in lights, "R16-RCP_SOURCE: cross-floor service needs separate linked detail evidence"
            light = lights[str(target)]
            assert light.floor_number == switch.floor_number == floor.floor_number
            expected[(identity, str(target))] = (switch, light)
    actual = [entity for entity in document.modelspace() if "RCP_CONTROL" in markers(entity)]
    edge_ids = [(data(entity)["switch_id"], data(entity)["controlled_device_id"]) for entity in actual]
    assert len(edge_ids) == len(set(edge_ids)) and set(edge_ids) == set(expected), (
        "R16-RCP_CONTROL_INVENTORY", floor.floor_number, sorted(expected), edge_ids)
    results = []
    for entity, pair in zip(actual, edge_ids, strict=True):
        switch, light = expected[pair]
        assert entity.dxftype() in {"LINE", "LWPOLYLINE", "ARC"}, "Unknown actual schematic control representation"
        points = list(make_path(entity).flattening(distance=.01))
        actual_start, actual_end = tuple(points[0])[:2], tuple(points[-1])[:2]
        assert math.dist(actual_start, (switch.x_mm, switch.y_mm)) < 1e-6, (
            "R16-RCP_CONTROL_ANCHOR", pair, "switch", actual_start, (switch.x_mm, switch.y_mm))
        assert math.dist(actual_end, (light.x_mm, light.y_mm)) < 1e-6, (
            "R16-RCP_CONTROL_ANCHOR", pair, "light", actual_end, (light.x_mm, light.y_mm))
        assert data(entity)["sheet_layout"] == f"RCP-F{floor.floor_number}"
        assert data(entity)["circuit_id"] == str(switch.circuit_id or light.circuit_id)
        results.append({"floor_number": floor.floor_number, "switch_id": pair[0], "light_id": pair[1],
                        "switch_room_id": switch.room_id, "light_room_id": light.room_id,
                        "start_mm": actual_start, "end_mm": actual_end,
                        "entity_handle": entity.dxf.handle, "scope": "LOGICAL_CONTROL_NOT_PHYSICAL_WIRING"})
    return results


def rcp_dimension_clearance(document: Any, floor: DXFFloorInput) -> dict[str, Any]:
    vertices = [point for room in floor.rooms for point in room["boundary_vertices"]]
    width = max(point[0] for point in vertices) - min(point[0] for point in vertices)
    depth = max(point[1] for point in vertices) - min(point[1] for point in vertices)
    entities = [entity for entity in document.modelspace() if "RCP_DIMENSION" in markers(entity)]
    labels = [entity for entity in entities if entity.dxftype() == "TEXT"]
    lines = [entity for entity in entities if entity.dxftype() == "LINE"]
    assert len(labels) == 2 and sorted(entity.dxf.text for entity in labels) == sorted(
        [f"{width / 1000:.2f} m", f"{depth / 1000:.2f} m"]), "R16-RCP_DIMENSION_VALUE"
    horizontal = [entity for entity in lines if abs(entity.dxf.end.y - entity.dxf.start.y) < 1e-6
                  and abs(abs(entity.dxf.end.x - entity.dxf.start.x) - width) < 1e-6]
    vertical = [entity for entity in lines if abs(entity.dxf.end.x - entity.dxf.start.x) < 1e-6
                and abs(abs(entity.dxf.end.y - entity.dxf.start.y) - depth) < 1e-6]
    assert len(horizontal) == len(vertical) == 1, "R16-RCP_DIMENSION_MEASUREMENT"
    bounds, collisions = [], []
    for label in labels:
        record = data(label)
        assert float(record["width_mm"]) == width and float(record["depth_mm"]) == depth
        actual_box = bbox.extents([label], fast=False)
        assert actual_box.has_data
        limits = (actual_box.extmin.x, actual_box.extmin.y, actual_box.extmax.x, actual_box.extmax.y)
        bounds.append({"text": label.dxf.text, "handle": label.dxf.handle, "bounds_model_mm": limits})
        for line in lines:
            segment = LineString([(line.dxf.start.x, line.dxf.start.y), (line.dxf.end.x, line.dxf.end.y)])
            inside_length = segment.intersection(box(*limits)).length
            if inside_length > 1e-6:
                collisions.append({"floor_number": floor.floor_number, "text": label.dxf.text,
                                   "text_handle": label.dxf.handle, "line_handle": line.dxf.handle,
                                   "bounds_model_mm": limits, "line_start_mm": tuple(line.dxf.start)[:2],
                                   "line_end_mm": tuple(line.dxf.end)[:2], "length_inside_text_bounds_mm": inside_length})
    return {"floor_number": floor.floor_number, "source_width_mm": width, "source_depth_mm": depth,
            "labels": bounds, "collisions": collisions, "scope": "ACTUAL_MODELSPACE_NOT_PAPER_NATIVE_SCALE_PROOF"}


def rcp_control_convention(document: Any, floor: DXFFloorInput,
                           devices: list[DXFDeviceInput]) -> list[dict[str, Any]]:
    """Measure real curve departure and resolved pattern, not an entity/layer name."""
    edges = verify_rcp_control_source(document, floor, devices)
    by_handle = {entity.dxf.handle: entity for entity in document.modelspace()}
    context = RenderContext(document)
    result = []
    for edge in edges:
        entity = by_handle[edge["entity_handle"]]
        points = list(make_path(entity).flattening(distance=.01))
        start, end = tuple(points[0])[:2], tuple(points[-1])[:2]
        dx, dy = end[0] - start[0], end[1] - start[1]
        chord = math.hypot(dx, dy)
        assert chord > 0, ("R16-RCP_DEGENERATE_CONTROL", edge)
        departure = max(abs(dx * (point.y - start[1]) - dy * (point.x - start[0]))
                        / chord for point in points)
        resolved = context.resolve_all(entity)
        pattern = [float(value) for value in resolved.linetype_pattern]
        assert math.isfinite(departure) and all(math.isfinite(value) and value > 0 for value in pattern)
        result.append({**edge, "entity_type": entity.dxftype(),
                       "maximum_chord_departure_model_mm": float(departure),
                       "resolved_pattern_model_units": pattern,
                       "resolved_lineweight_paper_mm": float(resolved.lineweight),
                       "curved": bool(departure > .1),
                       "dashed": bool(len(pattern) >= 2),
                       "scope": "SCHEMATIC_MODELSPACE_NOT_CABLE_OR_NATIVE_PLOT_PROOF"})
    return result
