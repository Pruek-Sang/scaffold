"""Independent A3-to-A2/NTS historical migration; unaffected raw tags stay exact."""
from __future__ import annotations

from collections import Counter
import io
import math

import ezdxf
from ezdxf import bbox

from app.services.generators.cad_font_profile import canonical_cad_font
from app.services.generators.electrical_models import build_electrical_models
from app.services.generators.electrical_symbol_registry import DXF_SYMBOL_UNIT_MM, SLD_PAPER_UNITS_MM, get_electrical_symbol
from tests.helpers.historical_architecture_raw import assert_source_dimension_projection
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_sld_pdf import expected_sld_summary_notes


NTS_MODEL_PER_PAPER_MM = 150.
PAPER_MM = (594., 420.)
PAPER_MEDIA = "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
TOLERANCE = 1e-7


def _close(first, second):
    return math.isfinite(first) and math.isfinite(second) and math.isclose(first, second, rel_tol=0, abs_tol=TOLERANCE)


def _text(value):
    return "".join(value.replace("\\P", " ").split()).casefold()


def _patch(record, replacements=None, *, text=None, xdata=None):
    replacements, xdata = replacements or {}, xdata or {}
    result, text_written, seen = [], False, set()
    for code, value in record:
        if text is not None and code in {1, 3}:
            if not text_written:
                result.append((1, text))
                text_written = True
            continue
        if code == 1000:
            for prefix, replacement in xdata.items():
                if value.startswith(prefix):
                    assert prefix not in seen, "HISTORICAL_E_DUPLICATE_PRESENTATION_FIELD"
                    value = replacement
                    seen.add(prefix)
                    break
        result.append((code, replacements.get(code, value)))
    assert seen == set(xdata), ("HISTORICAL_E_PRESENTATION_FIELD_INVENTORY", seen, xdata)
    return tuple(result)


def _port(insert, name):
    spec = get_electrical_symbol(data(insert)["semantic_type"])
    port, = [row for row in spec.ports if row.name == name]
    point = insert.matrix44().transform((port.x * DXF_SYMBOL_UNIT_MM, port.y * DXF_SYMBOL_UNIT_MM, 0.))
    return point.x, point.y


def _connection(before, after, old_symbols, symbols):
    binding = data(after)
    points = [tuple(point) for point in before.get_points("xy")]
    actual = [tuple(point) for point in after.get_points("xy")]
    old_start = _port(old_symbols[binding["from_device_id"]], binding["from_port"])
    old_end = _port(old_symbols[binding["to_device_id"]], binding["to_port"])
    assert len(points) >= 2 and all(_close(a, b) for a, b in zip(points[0], old_start, strict=True)), "HISTORICAL_E_OLD_PORT_START"
    assert all(_close(a, b) for a, b in zip(points[-1], old_end, strict=True)), "HISTORICAL_E_OLD_PORT_END"
    start = _port(symbols[binding["from_device_id"]], binding["from_port"])
    end = _port(symbols[binding["to_device_id"]], binding["to_port"])
    if len(points) == 2:
        expected = [start, end] if _close(start[0], end[0]) or _close(start[1], end[1]) else [
            start, (start[0], (start[1] + end[1]) / 2), (end[0], (start[1] + end[1]) / 2), end]
    else:
        expected = list(points)
        expected[1] = (start[0], expected[1][1]) if _close(points[1][0], old_start[0]) else (expected[1][0], start[1])
        expected[-2] = (end[0], expected[-2][1]) if _close(points[-2][0], old_end[0]) else (expected[-2][0], end[1])
        expected[0], expected[-1] = start, end
    assert len(expected) == len(actual) and all(_close(a, b) for p, q in zip(expected, actual, strict=True)
                                              for a, b in zip(p, q, strict=True)), ("HISTORICAL_E_CONNECTION_GEOMETRY", binding["connection_id"])
    assert all(_close(p[0], q[0]) or _close(p[1], q[1]) for p, q in zip(actual, actual[1:])), "HISTORICAL_E_NONORTHOGONAL_CONNECTION"
    return expected


def _points(record, points):
    assert not any(code in {40, 41, 42} for code, _ in record), "HISTORICAL_E_UNSUPPORTED_VERTEX_WIDTH_OR_BULGE"
    result, written = [], False
    for code, value in record:
        if code in {10, 20}:
            if not written:
                result.extend((axis, coordinate) for point in points for axis, coordinate in zip((10, 20), point, strict=True))
                written = True
            continue
        result.append((code, str(len(points)) if code == 90 else value))
    return tuple(result)


def _label(old, current, symbols):
    binding = data(current)
    assert _text(old.text) == _text(current.text), ("HISTORICAL_E_LABEL_SOURCE_TEXT", binding["topology_device_id"])
    insert = symbols[binding["topology_device_id"]]
    kind = data(insert)["semantic_type"]
    scale, unit = NTS_MODEL_PER_PAPER_MM, SLD_PAPER_UNITS_MM[kind]
    x, y = insert.dxf.insert.x, insert.dxf.insert.y
    width = old.dxf.width
    lines = current.text.split("\\P")
    if kind in {"branch_breaker", "load_terminal", "rcd"}:
        right = (unit + 1.) * scale
        pitch = min((other.dxf.insert.x - x for other in symbols.values()
                     if data(other)["semantic_type"] == "branch_breaker" and other.dxf.insert.x > x
                     and abs(other.dxf.insert.y - y) < 5000.), default=5000.)
        width = min(4000., pitch - right - scale)
        x, y = x + right, y + (8. if kind == "branch_breaker" else 0. if kind == "rcd" else 4.) * scale
    elif kind in {"pv_array", "dc_isolator", "inverter", "ac_isolator", "pv_protection", "future_connection"}:
        x, y = x - width / 2, y + (unit + 2. + len(lines) * 3.75) * scale
    elif kind == "main_breaker" or kind in {"earth", "neutral_bus"}:
        x, y = old.dxf.insert.x, old.dxf.insert.y
    else:
        x, y = x + (unit + 1.) * scale, y + (-7. if kind == "panel_bus" else 2.5) * scale
        if kind == "panel_bus":
            x = insert.dxf.insert.x - 35. * scale
        if kind == "phase_indicator":
            x = insert.dxf.insert.x + 20. * scale
    assert width > 0 and _close(current.dxf.width, width) and _close(current.dxf.char_height, 2.5 * scale), "HISTORICAL_E_LABEL_PHYSICAL_SIZE"
    assert _close(current.dxf.insert.x, x) and _close(current.dxf.insert.y, y), ("HISTORICAL_E_LABEL_ANCHOR", binding["topology_device_id"])
    font = canonical_cad_font(2.5 * scale)
    assert lines and all(line and font.text_width(line) <= .95 * width + TOLERANCE for line in lines), "HISTORICAL_E_LABEL_LINE_WIDTH"
    return {10: x, 20: y, 40: 2.5 * scale, 41: width}, {
        "text_zone_width_mm=": f"text_zone_width_mm={width:g}",
        "text_zone_height_mm=": f"text_zone_height_mm={len(lines) * 3.75 * scale:g}"}


def assert_electrical_raw_migration(expected, actual, previous_bytes, current_bytes, source):
    canonical_cad_font(1.)
    previous = ezdxf.read(io.StringIO(previous_bytes.decode("utf-8-sig")))
    current = ezdxf.read(io.StringIO(current_bytes.decode("utf-8-sig")))
    topology, _panel = build_electrical_models(source)
    entities = [entity for entity in current.modelspace() if data(entity).get("cad_sheet_id") == "E-601"]
    assert Counter(data(entity).get("topology_device_id") for entity in entities if entity.dxftype() == "INSERT") == Counter(
        {device.device_id: 1 for device in topology.devices}), "HISTORICAL_E_SOURCE_DEVICE_INVENTORY"
    symbols = {data(entity)["topology_device_id"]: entity for entity in entities if entity.dxftype() == "INSERT"}
    labels_inventory = Counter(data(entity).get("topology_device_id") for entity in entities if "E_SLD_LABEL" in markers(entity))
    assert labels_inventory == Counter({key: 1 for key in symbols}), "HISTORICAL_E_SOURCE_LABEL_INVENTORY"
    old_symbols = {data(entity)["topology_device_id"]: entity for entity in previous.modelspace()
                   if entity.dxftype() == "INSERT" and data(entity).get("cad_sheet_id") == "E-601"}
    edges = {edge.connection_id: edge for edge in topology.connections}
    connections = [entity for entity in entities if data(entity).get("connection_id")]
    assert Counter(data(entity)["connection_id"] for entity in connections) == Counter({key: 1 for key in edges}), "HISTORICAL_E_SOURCE_EDGE_INVENTORY"
    for entity in connections:
        binding, edge = data(entity), edges[data(entity)["connection_id"]]
        assert all(binding[key] == getattr(edge, key) for key in ("from_device_id", "from_port", "to_device_id", "to_port", "line_style")), "HISTORICAL_E_SOURCE_EDGE_FIELDS"
    for entity in entities:
        if data(entity).get("source_model_hash"):
            assert data(entity)["source_model_hash"] == topology.to_payload()["model_hash"], "HISTORICAL_E_SOURCE_MODEL_HASH"
    layout = current.layout("E-601")
    assert layout.dxf_layout.dxf.paper_width == PAPER_MM[0] and layout.dxf_layout.dxf.paper_height == PAPER_MM[1], "HISTORICAL_E_A2_PAPER"
    assert layout.dxf_layout.dxf.paper_size == PAPER_MEDIA, "HISTORICAL_E_A2_MEDIA"
    viewport, = [entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1]
    assert _close(viewport.dxf.view_height / viewport.dxf.height, NTS_MODEL_PER_PAPER_MM), "HISTORICAL_E_NTS_PRESENTATION_RATIO"
    viewports = {entity.dxf.handle for entity in layout.query("VIEWPORT")}
    title, = list(layout.query("INSERT"))
    title_handles = {title.dxf.handle, *(child.dxf.handle for child in title.attribs)}
    body = bbox.extents(entities, fast=False)
    center, scale = viewport.dxf.view_center_point, NTS_MODEL_PER_PAPER_MM
    assert (body.has_data and body.extmin.x >= center.x - viewport.dxf.width * scale / 2 - .01 * scale
            and body.extmax.x <= center.x + viewport.dxf.width * scale / 2 + .01 * scale
            and body.extmin.y >= center.y - viewport.dxf.view_height / 2 - .01 * scale
            and body.extmax.y <= center.y + viewport.dxf.view_height / 2 + .01 * scale), "HISTORICAL_E_VIEWPORT_CLIPS_INK"
    assert _close(viewport.dxf.center.x, PAPER_MM[0] / 2) and _close(viewport.dxf.width, PAPER_MM[0] - 20.), "HISTORICAL_E_VIEWPORT_HORIZONTAL_FRAME"
    assert _close(viewport.dxf.center.y + viewport.dxf.height / 2, PAPER_MM[1] - 10.) and viewport.dxf.center.y - viewport.dxf.height / 2 >= 75., "HISTORICAL_E_VIEWPORT_VERTICAL_FRAME"
    notes = [entity for entity in entities if "E_SLD_NOTE" in markers(entity)]
    assert len(notes) == 1, "HISTORICAL_E_SUMMARY_NOTE_INVENTORY"
    note, = notes
    old_note, = [entity for entity in previous.modelspace()
                 if data(entity).get("cad_sheet_id") == "E-601" and "E_SLD_NOTE" in markers(entity)]
    summary = expected_sld_summary_notes(topology)
    full_note = old_note.text + "\\P" + "\\P".join(summary.values())
    assert _text(note.text) == _text(full_note), "HISTORICAL_E_SUMMARY_SOURCE_FIELDS"
    assert _close(note.dxf.char_height, 2.5 * scale) and _close(note.dxf.width, old_note.dxf.width), "HISTORICAL_E_SUMMARY_PHYSICAL_SIZE"
    drawing = bbox.extents([entity for entity in entities if entity is not note], fast=True)
    measured = bbox.extents([note], fast=False)
    assert measured.has_data and measured.extmin.y >= drawing.extmax.y + 3 * scale - TOLERANCE, "HISTORICAL_E_SUMMARY_BODY_CLEARANCE"
    assert_source_dimension_projection(previous, current, source, view_deltas={},
                                       geometry_error="HISTORICAL_E_DIMENSION_GEOMETRY")
    assert len(expected) == len(actual) and all(before[0] == after[0] for before, after in zip(expected, actual, strict=True)), "HISTORICAL_E_RAW_RECORD_INVENTORY"
    labels = points = 0
    for before, after in zip(expected, actual, strict=True):
        handle = next((value for code, value in before if code == 5), None)
        migrated, observed = before, after
        entity = current.entitydb.get(handle)
        old = previous.entitydb.get(handle)
        binding = data(entity) if entity is not None else {}
        if entity is not None and handle in title_handles:
            migrated = _patch(before, {code: float(value) + 174. for code, value in before if code in {10, 11}})
        elif entity is not None and handle in viewports:
            if entity.dxf.id == 1:
                migrated = _patch(before, {10: 297., 20: 210., 12: 297., 22: 210., 40: 594. * 1.1, 41: 420. * 1.1, 45: 420. * 1.1})
            else:
                migrated = _patch(before, {10: 297., 20: entity.dxf.center.y, 40: 574., 41: entity.dxf.height,
                    12: center.x, 22: center.y, 45: scale * entity.dxf.height}, xdata={"scale=": "scale=1:150"})
        elif before[0] == (0, "LAYOUT") and (1, "E-601") in before:
            migrated = _patch(before, {4: PAPER_MEDIA, 44: 594., 45: 420., 11: 594., 21: 420.})
        elif entity is not None and binding.get("cad_sheet_id") == "E-601":
            if entity.dxftype() == "INSERT":
                unit = SLD_PAPER_UNITS_MM[binding["semantic_type"]] * scale / DXF_SYMBOL_UNIT_MM
                assert all(_close(entity.dxf.get(axis), unit) for axis in ("xscale", "yscale", "zscale")), "HISTORICAL_E_SYMBOL_PHYSICAL_SIZE"
                migrated = _patch(before, {41: unit, 42: unit, 43: unit})
            elif entity.dxftype() == "MTEXT" and "E_SLD_LABEL" in markers(entity):
                replacements, zones = _label(old, entity, symbols)
                migrated = _patch(before, replacements, text=_text(old.text), xdata=zones)
                observed = _patch(after, text=_text(entity.text))
                labels += 1
            elif entity.dxftype() == "MTEXT" and entity is note:
                migrated = _patch(before, {20: entity.dxf.insert.y, 40: 2.5 * scale}, text=_text(full_note))
                observed = _patch(after, text=_text(note.text))
            elif entity.dxftype() == "LWPOLYLINE" and binding.get("connection_id"):
                route = _connection(old, entity, old_symbols, symbols)
                migrated = _points(before, route)
                points += len(route)
        assert len(migrated) == len(observed), ("HISTORICAL_E_RAW_TAG_INVENTORY", before[0], handle)
        for (code, value), (other_code, actual_value) in zip(migrated, observed, strict=True):
            assert code == other_code, ("HISTORICAL_E_RAW_TAG_ORDER", before[0], handle, code, other_code)
            if isinstance(value, float):
                assert _close(value, float(actual_value)), ("HISTORICAL_E_RAW_GEOMETRY_CHANGED", before[0], handle, code, value, actual_value)
            else:
                assert value == actual_value, ("HISTORICAL_E_RAW_TAG_CHANGED", before[0], handle, code, value, actual_value)
    return {"raw_records_compared": len(expected), "source_symbols": len(symbols), "source_connections": len(connections),
            "source_circuits": len(topology.circuits), "labels": labels, "connection_vertices": points,
            "summary_fields": len(summary), "paper_mm": PAPER_MM, "schematic": "NTS"}
