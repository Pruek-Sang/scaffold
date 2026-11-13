"""Independent numeric-cell metrology on actual AutoCAD PDF text and grid ink."""

from __future__ import annotations

import io
import hashlib
import re
from typing import Any

from app.services.generators.electrical_model_proof import _panel_centred_field


def _tags(entity: Any) -> dict[str, str]:
    if not entity.has_xdata("SCAFFOLD"):
        return {}
    return dict(str(tag.value).split("=", 1) for tag in entity.get_xdata("SCAFFOLD")
                if tag.code == 1000 and "=" in str(tag.value))


def _native_glyphs(page: Any) -> list[dict[str, Any]]:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont

    fonts = {}
    for xref, _ext, _type, name, *_rest in page.get_fonts(full=True):
        buffer = page.parent.extract_font(xref)[3]
        if buffer:
            font = TTFont(io.BytesIO(buffer))
            fonts[name.split("+")[-1]] = font
            postscript_name = font['name'].getDebugName(6)
            if postscript_name:
                fonts[postscript_name] = font
    result = []
    for span in page.get_texttrace():
        if (span["type"] != 0 or span.get("opacity", 1) < .9
                or span.get('color') in (0xFFFFFF, (1., 1., 1.))):
            continue
        font = fonts.get(span["font"].split("+")[-1])
        if font is None:
            raise ValueError(f"CAD_NATIVE_FONT_UNPROVEN: {span['font']}")
        glyphs = font.getGlyphSet()
        order = font.getGlyphOrder()
        factor = span["size"] / font["head"].unitsPerEm
        cap_name = font.getBestCmap().get(ord('H'))
        if not cap_name:
            raise ValueError(f"CAD_NATIVE_FONT_UNPROVEN: missing cap-height glyph in {span['font']}")
        cap_pen = BoundsPen(glyphs)
        glyphs[cap_name].draw(cap_pen)
        if cap_pen.bounds is None:
            raise ValueError(f"CAD_NATIVE_FONT_UNPROVEN: empty cap-height glyph in {span['font']}")
        cap_height = (cap_pen.bounds[3] - cap_pen.bounds[1]) * factor
        for code, gid, origin, _box in span["chars"]:
            if not 0 <= gid < len(order):
                raise ValueError(f"CAD_NATIVE_FONT_UNPROVEN: missing glyph {code}")
            pen = BoundsPen(glyphs)
            glyphs[order[gid]].draw(pen)
            ink = None
            if pen.bounds is not None:
                x0, y0, x1, y1 = pen.bounds
                ink = (origin[0] + x0 * factor, origin[1] - y1 * factor,
                       origin[0] + x1 * factor, origin[1] - y0 * factor)
            result.append({"text": chr(code), "origin": origin, "ink": ink,
                           "cap_height_points": cap_height})
    return result


def check_native_panel_numeric_cells(page: Any, document: Any, sheet_id: str) -> dict[str, Any]:
    """Cross-medium proof; callers must also verify frozen source values and hashes."""
    import pymupdf

    checks, errors = [], []
    viewport = next((v for v in document.layout(sheet_id).query("VIEWPORT") if int(v.dxf.id) > 1), None)
    if viewport is None or abs(float(viewport.dxf.get("view_twist_angle", 0))) > 1e-6:
        return {"checks": [], "errors": [f"CAD_NATIVE_CELL_TRANSFORM_UNPROVEN: {sheet_id}"], "verdict": "FAIL"}
    scale = float(viewport.dxf.view_height) / float(viewport.dxf.height)
    if abs(scale - 100) > 1e-6:
        return {"checks": [], "errors": [f"CAD_NATIVE_CELL_TRANSFORM_UNPROVEN: {sheet_id}: NTS bay scale differs"], "verdict": "FAIL"}
    points_per_mm = 72 / 25.4
    native_drawings = page.get_drawings()
    # Register printer-origin translation from a separate paper-space landmark.
    # Do not fit table cells to themselves: that would hide grid displacement.
    title_frames = [part for insert in document.layout(sheet_id).query('INSERT')
                    for part in insert.virtual_entities()
                    if part.dxftype() == 'LWPOLYLINE' and part.dxf.layer == 'X-TBLK']
    if len(title_frames) != 1:
        return {'checks': [], 'errors': [f'CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}'], 'verdict': 'FAIL'}
    title_points = [(x * points_per_mm, page.rect.height - y * points_per_mm)
                    for x, y in title_frames[0].get_points('xy')]
    title_rect = pymupdf.Rect(min(x for x, y in title_points), min(y for x, y in title_points),
                             max(x for x, y in title_points), max(y for x, y in title_points))
    landmarks = [draw['rect'] for draw in native_drawings
                 if draw['type'] == 's' and draw.get('layer') == 'X-TBLK'
                 and draw.get('stroke_opacity', 1) >= .9 and draw.get('color') != (1., 1., 1.)
                 and abs(draw['rect'].width - title_rect.width) <= .25 * points_per_mm
                 and abs(draw['rect'].height - title_rect.height) <= .25 * points_per_mm]
    if len(landmarks) != 1:
        return {'checks': [], 'errors': [f'CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}: title frame scale'], 'verdict': 'FAIL'}
    shift_x = landmarks[0].x0 - title_rect.x0
    shift_y = landmarks[0].y0 - title_rect.y0
    if max(abs(shift_x), abs(shift_y)) > 10 * points_per_mm:
        return {'checks': [], 'errors': [f'CAD_NATIVE_PAGE_REGISTRATION_UNPROVEN: {sheet_id}: printer offset'], 'verdict': 'FAIL'}

    def pdf_point(x: float, y: float) -> tuple[float, float]:
        mx = viewport.dxf.view_center_point.x
        my = viewport.dxf.view_center_point.y
        px, py, _ = viewport.dxf.center
        return ((px + (x - mx) / scale) * points_per_mm + shift_x,
                page.rect.height - (py + (y - my) / scale) * points_per_mm + shift_y)

    grids: dict[tuple[str, str], list[Any]] = {}
    for border in document.modelspace().query("LWPOLYLINE"):
        tags = _tags(border)
        if tags.get("cad_sheet_id") != sheet_id or not tags.get("schedule_field"):
            continue
        points = [pdf_point(x, y) for x, y in border.get_points("xy")]
        grids.setdefault((tags.get("circuit_id", ""), tags["schedule_field"]), []).append(pymupdf.Rect(
            min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)))
    native_rects = [draw["rect"] for draw in native_drawings
                    if draw["type"] == "s" and draw.get('stroke_opacity', 1) >= .9
                    and draw.get('color') != (1., 1., 1.)
                    and draw["rect"].width > 1 and draw["rect"].height > 1]
    try:
        glyphs = _native_glyphs(page)
    except (ValueError, KeyError) as exc:
        return {"checks": [], "errors": [f'{sheet_id}: {exc}'], "verdict": "FAIL"}
    for entity in document.modelspace().query("MTEXT"):
        tags = _tags(entity)
        field = tags.get("schedule_field", "")
        text = entity.plain_text().strip()
        if (tags.get("cad_sheet_id") != sheet_id or not _panel_centred_field(field)
                or re.fullmatch(r"[-+]?[0-9]+(?:\.[0-9]+)?(?:\s+(?:VA|A|kA|mm))?", text) is None):
            continue
        identity = f"{sheet_id}/{tags.get('circuit_id', '')}/{field}"
        location = pdf_point(entity.dxf.insert.x, entity.dxf.insert.y)
        candidates = [rect for rect in grids.get((tags.get("circuit_id", ""), field), []) if rect.contains(location)]
        if len(candidates) != 1:
            errors.append(f"CAD_NATIVE_CELL_GRID: {identity}: missing/ambiguous DXF logical cell")
            continue
        expected = candidates[0]
        matches = [rect for rect in native_rects if max(abs(a - b) for a, b in zip(rect, expected)) <= .25 * points_per_mm]
        if len(matches) != 1:
            errors.append(f"CAD_NATIVE_CELL_GRID: {identity}: plotted logical grid differs")
            continue
        rect = matches[0]
        selected = sorted((glyph for glyph in glyphs if rect.contains(glyph["origin"])), key=lambda g: g["origin"][0])
        observed_text = "".join(glyph["text"] for glyph in selected).strip()
        boxes = [glyph["ink"] for glyph in selected if glyph["ink"] is not None]
        if observed_text != text or not boxes:
            errors.append(f"CAD_NATIVE_CELL_TEXT: {identity}: expected {text!r}, observed {observed_text!r}")
            continue
        ink = pymupdf.Rect(min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        dx = ((ink.x0 + ink.x1) - (rect.x0 + rect.x1)) / 2 / points_per_mm
        dy = ((ink.y0 + ink.y1) - (rect.y0 + rect.y1)) / 2 / points_per_mm
        glyph_height_mm = ink.height / points_per_mm
        plotted_text_height_mm = min(glyph['cap_height_points'] for glyph in selected) / points_per_mm
        aligned = abs(dx) <= .5 and abs(dy) <= .5 and rect.contains(ink)
        passed = aligned and plotted_text_height_mm >= 2.5
        checks.append({"sheet_id": sheet_id, "circuit_id": tags.get("circuit_id", ""), "field": field,
                       "check": "native_numeric_glyph_centre", "expected_text": text, "observed_text": observed_text,
                       "grid_points": [rect.x0, rect.y0, rect.x1, rect.y1],
                       "glyph_points": [ink.x0, ink.y0, ink.x1, ink.y1], "delta_mm": [dx, dy],
                       "glyph_height_mm": glyph_height_mm,
                       "plotted_text_height_mm": plotted_text_height_mm,
                       "tolerance_mm": .5, "pass": passed})
        if plotted_text_height_mm < 2.5:
            errors.append(f'CAD_TEXT_TOO_SMALL: native/{identity}: cap height {plotted_text_height_mm:.3f} paper mm; minimum 2.5')
        if not aligned:
            errors.append(f"CAD_CELL_ALIGNMENT: native/{identity}: actual glyph delta {dx:.3f},{dy:.3f} paper mm; limit 0.5")
    if not checks and not errors:
        # Protection-detail pages legitimately have no isolated numeric cells.
        if not sheet_id.startswith("E-602-D"):
            errors.append(f"CAD_REQUIRED_CHECK_NOT_EXECUTED: native/{sheet_id}/numeric_cells")
    return {"checks": checks, "errors": errors, "verdict": "FAIL" if errors else "PASS",
            "page_registration": {"translation_points": [shift_x, shift_y],
                                  "title_frame_points": list(landmarks[0])}}


def build_native_panel_numeric_report(
    dxf_bytes: bytes, pdf_bytes: bytes, sheet_ids: list[str],
) -> dict[str, Any]:
    """Read bound source DXF and real native PDF, including every continuation."""
    import ezdxf
    import pymupdf

    document = ezdxf.read(io.StringIO(dxf_bytes.decode('utf-8', errors='strict')))
    if document.layouts.names_in_taborder()[1:] != sheet_ids:
        raise ValueError('CAD_NATIVE_CELL_LAYOUT_INVENTORY: actual DXF tab order differs')
    reports = []
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
        if len(pdf) != len(sheet_ids):
            raise ValueError('CAD_NATIVE_CELL_LAYOUT_INVENTORY: actual native PDF pages differ')
        for index, sheet in enumerate(sheet_ids):
            if sheet.startswith('E-602'):
                reports.append({'sheet_id': sheet, 'page_index': index,
                                **check_native_panel_numeric_cells(pdf[index], document, sheet)})
    errors = [error for report in reports for error in report['errors']]
    if not reports:
        errors.append('CAD_REQUIRED_CHECK_NOT_EXECUTED: native/E-602')
    return {'schema': 'scaffold.native_panel_numeric_cells/1',
            'source_dxf_sha256': hashlib.sha256(dxf_bytes).hexdigest(),
            'native_pdf_sha256': hashlib.sha256(pdf_bytes).hexdigest(),
            'sheets': reports, 'errors': errors,
            'verdict': 'FAIL' if errors else 'PASS'}
