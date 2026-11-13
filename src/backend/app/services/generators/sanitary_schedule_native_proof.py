"""Cross-medium schedule proof on actual native PDF grid and embedded font ink."""

from __future__ import annotations

import hashlib
import io
import re
from typing import Any

from app.services.generators.electrical_panel_native_proof import _native_glyphs, _tags
from app.services.generators.cad_font_profile import FONT_FILENAME, canonical_cad_font


def _reading_order(glyphs: list[dict[str, Any]]) -> str:
    lines: list[list[dict[str, Any]]] = []
    for glyph in sorted(glyphs, key=lambda item: (item["origin"][1], item["origin"][0])):
        if not lines or abs(glyph["origin"][1] - lines[-1][0]["origin"][1]) > .5:
            lines.append([])
        lines[-1].append(glyph)
    return "\n".join("".join(item["text"] for item in sorted(line, key=lambda item: item["origin"][0]))
                     for line in lines)


def check_native_sanitary_schedule_cells(page: Any, document: Any, sheet_id: str) -> dict[str, Any]:
    """Pair with the frozen-source oracle; correct DXF tags cannot prove PDF ink."""
    import pymupdf
    from app.services.generators.cad_rendered_drafting_gate import _entity_bounds

    # Standalone native readers cannot borrow another consumer's font cache.
    if any(str(style.dxf.font).casefold() == FONT_FILENAME.casefold() for style in document.styles):
        canonical_cad_font(1.)
    checks, errors = [], []
    layout = document.layout(sheet_id)
    viewports = [v for v in layout.query("VIEWPORT") if int(v.dxf.id) > 1]
    if len(viewports) != 1:
        return {"checks": [], "errors": [f"CAD_NATIVE_CELL_TRANSFORM_UNPROVEN: {sheet_id}"], "verdict": "FAIL"}
    viewport = viewports[0]
    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    if abs(scale - 100) > 1e-6 or abs(float(viewport.dxf.get("view_twist_angle", 0))) > 1e-6:
        return {"checks": [], "errors": [f"CAD_NATIVE_CELL_TRANSFORM_UNPROVEN: {sheet_id}: NTS bay"], "verdict": "FAIL"}
    point = 72 / 25.4
    drawings = page.get_drawings()
    frames = [part for insert in layout.query("INSERT") for part in insert.virtual_entities()
              if part.dxftype() == "LWPOLYLINE" and part.dxf.layer == "X-TBLK"]
    if len(frames) != 1:
        return {"checks": [], "errors": [f"CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}"], "verdict": "FAIL"}
    coordinates = [(x * point, page.rect.height - y * point) for x, y in frames[0].get_points("xy")]
    frame = pymupdf.Rect(min(x for x, y in coordinates), min(y for x, y in coordinates),
                         max(x for x, y in coordinates), max(y for x, y in coordinates))
    visible_drawings = [draw for draw in drawings if draw["type"] == "s"
                        and draw.get("stroke_opacity", 1) >= .9 and draw.get("color") != (1., 1., 1.)]
    landmarks = [draw["rect"] for draw in visible_drawings if draw.get("layer") == "X-TBLK"
                 and abs(draw["rect"].width - frame.width) <= .25 * point
                 and abs(draw["rect"].height - frame.height) <= .25 * point]
    if len(landmarks) != 1:
        return {"checks": [], "errors": [f"CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}: title frame"], "verdict": "FAIL"}
    dx, dy = landmarks[0].x0 - frame.x0, landmarks[0].y0 - frame.y0
    if max(abs(dx), abs(dy)) > 10 * point:
        return {"checks": [], "errors": [f"CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}: printer offset"], "verdict": "FAIL"}

    def pdf_point(x: float, y: float) -> tuple[float, float]:
        px, py, _ = viewport.dxf.center
        return ((px + (x - viewport.dxf.view_center_point.x) / scale) * point + dx,
                page.rect.height - (py + (y - viewport.dxf.view_center_point.y) / scale) * point + dy)

    def pdf_rect(bounds: tuple[float, float, float, float]) -> Any:
        x0, y1 = pdf_point(bounds[0], bounds[1])
        x1, y0 = pdf_point(bounds[2], bounds[3])
        return pymupdf.Rect(x0, y0, x1, y1)

    try:
        glyphs = _native_glyphs(page)
    except (ValueError, KeyError) as exc:
        return {"checks": [], "errors": [f"{sheet_id}: {exc}"], "verdict": "FAIL"}
    grids: dict[tuple[str, str], list[Any]] = {}
    for entity in document.modelspace().query("LWPOLYLINE"):
        data = _tags(entity)
        if data.get("cad_sheet_id") != sheet_id or not data.get("schedule_field"):
            continue
        bounds = _entity_bounds(entity)
        if bounds is not None and entity.closed:
            identity = data.get("fixture_id") or data.get("route_id") or "header"
            grids.setdefault((identity, data["schedule_field"]), []).append(pdf_rect(bounds))
    required_headers = {"FIXTURE ID", "TYPE", "FL", "ROOM", "CATALOG", "QTY", "D/S/V mm", "DFU", "WSFU", "STATUS"}
    if sheet_id.startswith("P-602"):
        required_headers = {"PIPE ID", "SYSTEM", "FL", "DN mm", "SLOPE", "FLOW", "MAT", "STATUS"}
    headers, notes, titles, cells = [], 0, 0, 0
    numeric = {"FL", "QTY", "D/S/V mm", "DFU", "WSFU", "DN mm", "SLOPE"}
    for entity in document.modelspace().query("MTEXT"):
        data = _tags(entity)
        field = data.get("schedule_field", "")
        if data.get("cad_sheet_id") != sheet_id or not field:
            continue
        identity = data.get("fixture_id") or data.get("route_id") or "header"
        label = f"{sheet_id}/{identity}/{field}/handle={entity.dxf.handle}"
        text = entity.plain_text()
        unframed = field in {"SCHEDULE_TITLE", "SCHEDULE_NOTE", "SCHEDULE_EMPTY"}
        if field == "SCHEDULE_NOTE":
            notes += 1
        elif field == "SCHEDULE_TITLE":
            titles += 1
        elif data.get("header") == "true":
            headers.append(field)
        else:
            cells += 1
        if unframed:
            bounds = _entity_bounds(entity)
            if bounds is None:
                errors.append(f"CAD_NATIVE_CELL_TEXT: {label}: no DXF envelope")
                continue
            # Glyph origins may precede their ink (positive left bearings).
            # Use the native MTEXT allocation, not its first glyph's ink edge.
            expected = pdf_rect((float(entity.dxf.insert.x) - scale, bounds[1],
                                 float(entity.dxf.insert.x) + float(entity.dxf.width) + scale, bounds[3]))
            rect = expected + (-.25 * point, -.25 * point, .25 * point, .25 * point)
        else:
            candidates = grids.get((identity, field), [])
            if len(candidates) != 1:
                errors.append(f"CAD_NATIVE_CELL_GRID: {label}: missing/duplicate DXF cell")
                continue
            expected = candidates[0]
            matches = [draw["rect"] for draw in visible_drawings
                       if max(abs(a - b) for a, b in zip(draw["rect"], expected)) <= .25 * point]
            if len(matches) != 1:
                errors.append(f"CAD_NATIVE_CELL_GRID: {label}: missing/displaced/hidden native grid")
                continue
            rect = matches[0]
        selected = [glyph for glyph in glyphs if rect.contains(glyph["origin"])]
        observed = _reading_order(selected)
        normalize = (lambda value: re.sub(r"\s+", "", value)) if field == "CATALOG" else (lambda value: " ".join(value.split()))
        ink_boxes = [pymupdf.Rect(glyph["ink"]) for glyph in selected if glyph["ink"] is not None]
        if normalize(observed) != normalize(text) or not ink_boxes:
            errors.append(f"CAD_NATIVE_CELL_TEXT: {label}: DXF {text!r}, native {observed!r}")
            continue
        ink = pymupdf.Rect(min(box.x0 for box in ink_boxes), min(box.y0 for box in ink_boxes),
                           max(box.x1 for box in ink_boxes), max(box.y1 for box in ink_boxes))
        cap_height = min(glyph["cap_height_points"] for glyph in selected) / point
        minimum = 3.5 if field == "SCHEDULE_TITLE" else 2.5
        delta = [((ink.x0 + ink.x1) - (rect.x0 + rect.x1)) / (2 * point),
                 ((ink.y0 + ink.y1) - (rect.y0 + rect.y1)) / (2 * point)]
        centered = not unframed and identity != "header" and field in numeric
        passed = rect.contains(ink) and cap_height >= minimum - 1e-3 and (not centered or max(abs(v) for v in delta) <= .5)
        checks.append({"sheet_id": sheet_id, "source_id": identity, "field": field,
                       "check": "native_schedule_cell_ink", "expected_text": text, "observed_text": observed,
                       "cell_points": [rect.x0, rect.y0, rect.x1, rect.y1],
                       "ink_points": [ink.x0, ink.y0, ink.x1, ink.y1], "cap_height_mm": cap_height,
                       "numeric_center_delta_mm": delta if centered else None, "pass": passed})
        if not rect.contains(ink):
            errors.append(f"CAD_CELL_OVERFLOW: native/{label}: glyph crosses actual cell/zone")
        if cap_height < minimum - 1e-3:
            errors.append(f"CAD_TEXT_TOO_SMALL: native/{label}: cap height {cap_height:.4f} mm; minimum {minimum}")
        if centered and max(abs(v) for v in delta) > .5:
            errors.append(f"CAD_CELL_ALIGNMENT: native/{label}: delta {delta} mm; limit .5")
    if set(headers) != required_headers or len(headers) != len(required_headers) or notes != 1 or titles != 1:
        errors.append(f"CAD_REQUIRED_CHECK_NOT_EXECUTED: native/{sheet_id}: header/title/note inventory")
    if not cells and not any(row["field"] == "SCHEDULE_EMPTY" for row in checks):
        errors.append(f"CAD_REQUIRED_CHECK_NOT_EXECUTED: native/{sheet_id}: source cells")
    return {"checks": checks, "errors": errors, "verdict": "FAIL" if errors else "PASS",
            "page_registration": {"translation_points": [dx, dy], "title_frame_points": list(landmarks[0])}}


def build_native_sanitary_schedule_report(dxf_bytes: bytes, pdf_bytes: bytes, sheet_ids: list[str]) -> dict[str, Any]:
    import ezdxf
    import pymupdf

    document = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8", errors="strict")))
    if document.layouts.names_in_taborder()[1:] != sheet_ids:
        raise ValueError("CAD_NATIVE_CELL_LAYOUT_INVENTORY: sanitary DXF tab order differs")
    reports = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        if len(pdf) != len(sheet_ids):
            raise ValueError("CAD_NATIVE_CELL_LAYOUT_INVENTORY: sanitary native pages differ")
        for index, sheet in enumerate(sheet_ids):
            if sheet.startswith(("P-601", "P-602")):
                reports.append({"sheet_id": sheet, "page_index": index,
                                **check_native_sanitary_schedule_cells(pdf[index], document, sheet)})
    errors = [error for report in reports for error in report["errors"]]
    if not reports:
        errors.append("CAD_REQUIRED_CHECK_NOT_EXECUTED: native/sanitary schedules")
    return {"schema": "scaffold.native_sanitary_schedule_cells/1",
            "source_dxf_sha256": hashlib.sha256(dxf_bytes).hexdigest(),
            "native_pdf_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
            "sheets": reports, "errors": errors, "verdict": "FAIL" if errors else "PASS"}
