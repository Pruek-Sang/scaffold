"""Paper-size SLD glyphs and their existing connection endpoints together.

This adapter has no Brief, DB or calculation access. Model coordinates for
the house are untouched; only schematic INSERT transforms are changed.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from ezdxf import bbox

from app.services.generators.cad_font_profile import apply_cad_font_style, canonical_cad_font

from app.services.generators.drawing_conventions import APPID_SCAFFOLD
from app.services.generators.electrical_symbol_registry import (
    DXF_SYMBOL_UNIT_MM,
    SLD_PAPER_UNITS_MM,
    SLD_PRESENTATION_PROFILE,
    get_electrical_symbol,
)


def _data(entity: Any) -> dict[str, str]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return {}
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata(APPID_SCAFFOLD)
                if tag.code == 1000 and "=" in str(tag.value))


def _port(insert: Any, semantic_type: str, name: str) -> tuple[float, float]:
    port = next(port for port in get_electrical_symbol(semantic_type).ports if port.name == name)
    point = insert.matrix44().transform((port.x * DXF_SYMBOL_UNIT_MM,
                                        port.y * DXF_SYMBOL_UNIT_MM, 0.0))
    return float(point.x), float(point.y)


def _retarget(points: list[tuple[float, float]], start: tuple[float, float],
              end: tuple[float, float]) -> list[tuple[float, float]]:
    if len(points) < 2:
        raise ValueError("SLD connection has fewer than two vertices")
    if len(points) == 2:
        if math.isclose(start[0], end[0], abs_tol=0.001) or math.isclose(start[1], end[1], abs_tol=0.001):
            return [start, end]
        middle_y = (start[1] + end[1]) / 2
        return [start, (start[0], middle_y), (end[0], middle_y), end]
    old_start, old_end = points[0], points[-1]
    points[1] = ((start[0], points[1][1]) if math.isclose(old_start[0], points[1][0], abs_tol=0.001)
                 else (points[1][0], start[1]))
    points[-2] = ((end[0], points[-2][1]) if math.isclose(old_end[0], points[-2][0], abs_tol=0.001)
                  else (points[-2][0], end[1]))
    points[0], points[-1] = start, end
    return points


def fit_sld_symbols_to_paper(entities: Sequence[Any], model_per_paper_mm: float) -> None:
    if not math.isfinite(model_per_paper_mm) or model_per_paper_mm <= 0:
        raise ValueError("SLD paper transform must be positive and finite")
    inserts: dict[str, Any] = {}
    for entity in entities:
        data = _data(entity)
        if entity.dxftype() != "INSERT" or data.get("sheet_layout") != "E-SLD":
            continue
        semantic_type = data.get("semantic_type", "")
        unit = SLD_PAPER_UNITS_MM[semantic_type]
        scale = unit * model_per_paper_mm / DXF_SYMBOL_UNIT_MM
        entity.dxf.xscale = scale
        entity.dxf.yscale = scale
        entity.dxf.zscale = scale
        tags = [(tag.code, tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)
                if not str(tag.value).startswith("presentation_profile=")]
        entity.set_xdata(APPID_SCAFFOLD, [*tags, (1000, f"presentation_profile={SLD_PRESENTATION_PROFILE}")])
        inserts[data["topology_device_id"]] = entity

    for entity in entities:
        data = _data(entity)
        if entity.dxftype() != "MTEXT" or data.get("sheet_layout") != "E-SLD":
            continue
        device = inserts.get(data.get("topology_device_id", ""))
        if device is None:
            continue
        semantic_type = _data(device)["semantic_type"]
        doc = entity.doc
        style_name = "SCAFFOLD-SLD-SANS"
        apply_cad_font_style(doc, style_name)
        entity.dxf.style = style_name
        entity.dxf.char_height = 2.5 * model_per_paper_mm
        unit = SLD_PAPER_UNITS_MM[semantic_type]
        x, y = float(device.dxf.insert.x), float(device.dxf.insert.y)
        if semantic_type in {"branch_breaker", "load_terminal", "rcd", "surge_breaker", "surge_protection"}:
            right = (unit + 1.0) * model_per_paper_mm
            same_row = [other for other in inserts.values()
                        if _data(other)["semantic_type"] == "branch_breaker"
                        and float(other.dxf.insert.x) > x
                        and abs(float(other.dxf.insert.y) - y) < 5000]
            pitch = min((float(other.dxf.insert.x) - x for other in same_row), default=5000.0)
            entity.dxf.width = min(4000.0, pitch - right - model_per_paper_mm)
            label_x = x + right
            label_y = y + (8.0 if semantic_type in {"branch_breaker", "surge_breaker"} else
                           0.0 if semantic_type == "rcd" else 4.0) * model_per_paper_mm
        elif semantic_type in {"pv_array", "dc_isolator", "inverter", "ac_isolator", "pv_protection", "future_connection"}:
            label_x = x - float(entity.dxf.width) / 2
            label_y = y
        elif semantic_type == "main_breaker" or semantic_type in {"earth", "neutral_bus"}:
            label_x, label_y = float(entity.dxf.insert.x), float(entity.dxf.insert.y)
        else:
            label_x = x + (unit + 1.0) * model_per_paper_mm
            label_y = y + (-7.0 if semantic_type == "panel_bus" else 2.5) * model_per_paper_mm
            if semantic_type == "panel_bus":
                label_x = x - 35.0 * model_per_paper_mm
            if semantic_type == "phase_indicator":
                # Separate the optional indicator caption from the CT/main
                # incoming column without moving the source device itself.
                label_x = x + 20.0 * model_per_paper_mm
        width = float(entity.dxf.width)
        if width <= 0:
            raise ValueError("SLD caption has no usable width")
        font = canonical_cad_font(float(entity.dxf.char_height))
        wrapped: list[str] = []
        paragraphs = entity.text.split("\\P")
        if semantic_type in {"pv_array", "dc_isolator", "inverter", "ac_isolator", "pv_protection", "future_connection"}:
            paragraphs = [" ".join(word.title() if word.isalpha() and word.isupper() and len(word) > 3
                                    else word for word in paragraph.split()) for paragraph in paragraphs]
        for paragraph in paragraphs:
            line = ""
            for word in paragraph.split():
                candidate = f"{line} {word}".strip()
                if font.text_width(candidate) <= width * 0.95:
                    line = candidate
                    continue
                if line:
                    wrapped.append(line)
                    line = ""
                # Native MText will not break an over-wide single word.
                for character in word:
                    if line and font.text_width(line + character) > width * 0.95:
                        wrapped.append(line)
                        line = ""
                    line += character
            if line:
                wrapped.append(line)
        entity.text = "\\P".join(wrapped)
        if semantic_type in {"pv_array", "dc_isolator", "inverter", "ac_isolator", "pv_protection", "future_connection"}:
            label_y += (unit + 2.0 + len(wrapped) * 3.75) * model_per_paper_mm
        entity.set_location((label_x, label_y))
        tags = [(tag.code, tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD)
                if not str(tag.value).startswith(("text_zone_width_mm=", "text_zone_height_mm="))]
        entity.set_xdata(APPID_SCAFFOLD, [*tags, (1000, f"text_zone_width_mm={width:g}"),
                                          (1000, f"text_zone_height_mm={len(wrapped) * 3.75 * model_per_paper_mm:g}")])

    for entity in entities:
        data = _data(entity)
        if entity.dxftype() != "LWPOLYLINE" or not data.get("connection_id"):
            continue
        source, target = inserts[data["from_device_id"]], inserts[data["to_device_id"]]
        start = _port(source, _data(source)["semantic_type"], data["from_port"])
        end = _port(target, _data(target)["semantic_type"], data["to_port"])
        points = [(float(row[0]), float(row[1])) for row in entity.get_points("xy")]
        entity.set_points(_retarget(points, start, end))

    position_sld_notes(entities, gap=3.0 * model_per_paper_mm)


def position_sld_notes(entities: Sequence[Any], *, gap: float) -> None:
    """Clear the measured SLD body both before and after paper fitting."""
    notes = [entity for entity in entities if entity.dxftype() == "MTEXT"
             and _data(entity).get("sheet_layout") == "E-SLD"
             and any(tag.code == 1000 and tag.value == "E_SLD_NOTE"
                     for tag in entity.get_xdata(APPID_SCAFFOLD))]
    if notes:
        body = bbox.extents([entity for entity in entities if entity not in notes], fast=True)
        if not body.has_data:
            raise ValueError("SLD disclosure band has no measurable drawing body")
        top = float(body.extmax.y)
        for note in notes:
            measured = bbox.extents([note], fast=False)
            if not measured.has_data:
                raise ValueError("SLD disclosure text has no measurable ink")
            bottom_offset = float(note.dxf.insert.y) - float(measured.extmin.y)
            if not math.isfinite(bottom_offset) or bottom_offset <= 0:
                raise ValueError("SLD disclosure text has no measurable height")
            top += gap + bottom_offset
            note.set_location((float(note.dxf.insert.x), top), attachment_point=1)
