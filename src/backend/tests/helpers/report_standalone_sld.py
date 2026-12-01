"""Read saved standalone SLD paper, source captions, symbols and connected ports."""
from __future__ import annotations

from collections import Counter
import math

from ezdxf import bbox

from app.services.generators.cad_quality import _check_electrical_sld_bytes
from app.services.generators.electrical_symbol_registry import DXF_SYMBOL_UNIT_MM, SLD_PAPER_UNITS_MM
from tests.helpers.report_rcp_cad import data, markers
from tests.helpers.report_sld_pdf import verify_sld_summary_cad


def _text(value):
    return "".join(value.replace("\\P", " ").split()).casefold()


def _caption(device):
    attributes = device.attributes
    if device.semantic_type == "branch_breaker":
        return (f"{attributes['circuit_id']}/{attributes['phase']} "
                f"{attributes['poles']}P {attributes['breaker_a']}AT IC {attributes['ic_ka']}kA")
    if device.semantic_type == "load_terminal":
        return (f"{attributes.get('description', device.label)} {attributes['load_va']}VA "
                f"{attributes['wire_label']} {attributes['conduit_label']}")
    if device.semantic_type == "rcd":
        return str(attributes.get("rcd_type") or "RCD 30mA")
    return device.label.replace(" / ", " ")


def verify_standalone_sld(document, topology, summary):
    layout = document.layout("E-SLD")
    for layer_name in ("E-TEXT", "E-PANEL", "X-TBLK"):
        layer = document.layers.get(layer_name)
        assert layer.dxf.color == 7 and not layer.dxf.hasattr("true_color"), (
            "SLD_ADAPTIVE_CONTRAST_LAYER", layer_name, layer.dxf.color)
    assert summary.get("display_scale") == "NTS", "STANDALONE_SLD_FALSE_PHYSICAL_SCALE"
    title, = list(layout.query("INSERT"))
    assert title.get_attrib_text("SCALE") == "NTS", "STANDALONE_SLD_TITLEBLOCK_SCALE"
    assert not [entity for entity in layout if "SCALE_BAR" in markers(entity)], "STANDALONE_SLD_METRIC_SCALE_BAR"
    assert (layout.dxf_layout.dxf.paper_width, layout.dxf_layout.dxf.paper_height) == (594., 420.), "STANDALONE_SLD_A2_PAPER"
    viewport, = [entity for entity in layout.query("VIEWPORT") if entity.dxf.id > 1]
    scale = viewport.dxf.view_height / viewport.dxf.height
    assert math.isfinite(scale) and scale > 0 and summary["drawing_scale"] == f"1:{scale:g}", "STANDALONE_SLD_INTERNAL_TRANSFORM_MISMATCH"
    entities = [entity for entity in document.modelspace() if data(entity).get("sheet_layout") == "E-SLD"]
    assert len(entities) == summary["entity_count"], "STANDALONE_SLD_ENTITY_INVENTORY"
    rows = verify_sld_summary_cad(document, topology, entities, scale=scale, viewport=viewport)
    note, = [entity for entity in entities if "E_SLD_NOTE" in markers(entity)]
    measured = bbox.extents([note], fast=False)
    body = bbox.extents([entity for entity in entities if entity is not note], fast=False)
    assert measured.extmin.y >= body.extmax.y + 3. * scale - 1e-7, "STANDALONE_SLD_SUMMARY_BODY_CLEARANCE"
    labels = [entity for entity in entities if "E_SLD_LABEL" in markers(entity)]
    devices = {device.device_id: device for device in topology.devices}
    assert Counter(data(entity)["topology_device_id"] for entity in labels) == Counter({key: 1 for key in devices}), "STANDALONE_SLD_CAPTION_INVENTORY"
    for label in labels:
        identity = data(label)["topology_device_id"]
        assert label.dxf.char_height / scale >= 2.5 - 1e-9, ("STANDALONE_SLD_CAPTION_TINY", identity)
        assert _text(label.text) == _text(_caption(devices[identity])), ("STANDALONE_SLD_CAPTION_SOURCE", identity)
    for symbol in (entity for entity in entities if entity.dxftype() == "INSERT"):
        unit = SLD_PAPER_UNITS_MM[data(symbol)["semantic_type"]]
        assert all(math.isclose(symbol.dxf.get(axis) * DXF_SYMBOL_UNIT_MM / scale, unit,
                               rel_tol=0, abs_tol=1e-7) for axis in ("xscale", "yscale", "zscale")), "STANDALONE_SLD_SYMBOL_PHYSICAL_SIZE"
    checks, errors = _check_electrical_sld_bytes(document, 1, topology.to_payload())
    assert errors == [] and checks and all(row["pass"] for row in checks), ("STANDALONE_SLD_TOPOLOGY_OR_PORTS", errors)
    all_ink = bbox.extents(entities, fast=False)
    center = viewport.dxf.view_center_point
    assert (all_ink.extmin.x >= center.x - viewport.dxf.width * scale / 2 - 1e-6
            and all_ink.extmax.x <= center.x + viewport.dxf.width * scale / 2 + 1e-6
            and all_ink.extmin.y >= center.y - viewport.dxf.view_height / 2 - 1e-6
            and all_ink.extmax.y <= center.y + viewport.dxf.view_height / 2 + 1e-6), "STANDALONE_SLD_VIEWPORT_CLIPS_INK"
    for entity in document.modelspace():
        if data(entity).get("sheet_layout") == "E-SLD":
            continue
        layer = document.layers.get(entity.dxf.layer)
        if layer.is_off() or layer.is_frozen() or entity.dxf.layer in viewport.frozen_layers or not layer.dxf.get("plot", 1):
            continue
        foreign = bbox.extents([entity], fast=True)
        if foreign.has_data:
            assert (foreign.extmax.x < center.x - viewport.dxf.width * scale / 2
                    or foreign.extmin.x > center.x + viewport.dxf.width * scale / 2
                    or foreign.extmax.y < center.y - viewport.dxf.view_height / 2
                    or foreign.extmin.y > center.y + viewport.dxf.view_height / 2), (
                        "STANDALONE_SLD_FOREIGN_VIEW_INK", entity.dxf.handle, entity.dxf.layer, data(entity).get("sheet_layout"))
    return {"symbols": len(devices), "captions": len(labels), "connections": len(topology.connections),
            "source_summary_fields": len(rows), "paper_mm": (594., 420.), "display_scale": "NTS",
            "model_per_paper_mm": scale, "minimum_caption_mm": min(label.dxf.char_height / scale for label in labels),
            "summary_clearance_mm": (measured.extmin.y - body.extmax.y) / scale}
