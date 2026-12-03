"""PDF Site Plan Generator (X3) — site boundary, setbacks, road frontage, utilities."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import asdict
from decimal import Decimal

from reportlab.lib.pagesizes import A0, A1, A2, A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.pdfgen.pathobject import PDFPathObject

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    extract_orientation,
)
from app.services.generators.geometry_loader import GeometryData, load_geometry
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.site_footprint import (
    FootprintSourceError, SiteFootprintModel, simple_region,
)

logger = logging.getLogger("scaffold.generators.site_plan_pdf")

MM_PER_M = 1000.0


def _distance_label(value: float) -> str:
    return format(Decimal(str(value)).normalize(), "f")


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _draw_source_path(c: pdf_canvas.Canvas, rings: list[list[tuple[float, float]]],
                      *, close: bool = False, fill: int = 0) -> None:
    """Retain model precision instead of short significant-digit path formatting."""
    code = ["n"]
    for ring in rings:
        if not ring or not all(math.isfinite(value) for point in ring for value in point):
            raise ValueError("Site PDF path requires finite source points")
        code.append(f"{ring[0][0]:.10f} {ring[0][1]:.10f} m")
        code.extend(f"{x:.10f} {y:.10f} l" for x, y in ring[1:])
        if close:
            code.append("h")
    c.drawPath(PDFPathObject(code=code), stroke=1, fill=fill, fillMode=0)


def _site_bounds(geo: GeometryData) -> tuple[float, float, float, float]:
    points = [(0., 0.), *((v.x_m, v.y_m) for v in geo.site_boundary), *geo.building_footprint_vertices]
    if geo.site_footprint is not None:
        points.extend(point for region in geo.site_footprint.regions for point in region.exterior_m)
    if not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("Site plan requires finite source coordinates")
    return (min(p[0] for p in points)-2., min(p[1] for p in points)-2.,
            max(p[0] for p in points)+2., max(p[1] for p in points)+2.)


def _site_sheet(geo: GeometryData) -> tuple[str, tuple[float, float]]:
    min_x, min_y, max_x, max_y = _site_bounds(geo)
    width = (max_x-min_x)*MM_PER_M/DEFAULT_DRAWING_SCALE*mm
    height = (max_y-min_y)*MM_PER_M/DEFAULT_DRAWING_SCALE*mm
    # Match the protected drawing area, keeping physical scale and source ink.
    for name, size in (("A3", A3), ("A2", A2), ("A1", A1), ("A0", A0)):
        page = landscape(size)
        available_width = page[0]-(2*SHEET_MARGIN_MM+TITLE_BLOCK_WIDTH_MM+10.)*mm
        available_height = page[1]-(2*SHEET_MARGIN_MM+TITLE_BLOCK_HEIGHT_MM+35.)*mm
        if width <= available_width and height <= available_height:
            return name, page
    raise ValueError("Site plan and context do not fit standard sheets at declared scale; no geometry reduced")


class SitePlanGenerator(BaseGenerator):
    """Generate a fixed-scale site plan on a fitting standard landscape sheet."""

    def document_code(self) -> str:
        return "X3"

    def document_name(self) -> str:
        return "Site Plan"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        if geo.site_footprint is None:
            # Legacy callers may supply an ordered ring, but never an inferred enclosure.
            try:
                region = simple_region(geo.building_footprint_vertices)
                footprint = SiteFootprintModel(regions=(region,), gaps=("FP_LEGACY_OWNERSHIP_SOURCE_GAP",))
            except FootprintSourceError as exc:
                footprint = SiteFootprintModel(gaps=(str(exc),))
        else:
            footprint = geo.site_footprint
        sheet_name, page_size = _site_sheet(geo)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Site Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        is_prelim = self.is_preliminary(input_data.spec_json)
        source_status = self._compute_source_status({
            "site_boundary": len(geo.site_boundary) >= 3,
        }, geo=geo)
        if footprint.gaps:
            source_status = "needs_data"

        self._draw_site_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            footprint=footprint,
        )

        c.save()
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "site_vertex_count": len(geo.site_boundary),
                "footing_count": len(geo.footings),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": sheet_name,
                "drawing_scale": DEFAULT_DRAWING_SCALE,
                "source_status": source_status,
                "site_footprint_source": asdict(footprint),
            },
        )

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColorRGB(0.7, 0.7, 0.7)
        c.setLineWidth(0.5)
        c.rect(
            SHEET_MARGIN_MM * mm,
            SHEET_MARGIN_MM * mm,
            page_w - 2 * SHEET_MARGIN_MM * mm,
            page_h - 2 * SHEET_MARGIN_MM * mm,
            fill=0,
            stroke=1,
        )

    def _draw_site_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        footprint: SiteFootprintModel,
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)

        margin = SHEET_MARGIN_MM * mm
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        draw_left = margin
        draw_right = page_w - margin - tb_w - 10.0 * mm
        draw_bottom = margin + tb_h + 15.0 * mm
        draw_top = page_h - margin - 20.0 * mm
        draw_w = draw_right - draw_left
        draw_h = draw_top - draw_bottom

        scale = DEFAULT_DRAWING_SCALE

        has_site_data = len(geo.site_boundary) >= 3
        min_x, min_y, max_x, max_y = _site_bounds(geo)
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(0.0, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = draw_bottom + max(0.0, (draw_h - paper_h_mm * mm) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * paper_w_mm * mm
            py = origin_y + ((y_m - min_y) / total_h_m) * paper_h_mm * mm
            return px, py

        # ── Draw site boundary ────────────────────────────────────────────
        if geo.site_boundary:
            # Solid thick line for site boundary
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(1.0)
            first_v = geo.site_boundary[0]
            prev_px, prev_py = _to_pdf(first_v.x_m, first_v.y_m)
            for sv in geo.site_boundary[1:]:
                px, py = _to_pdf(sv.x_m, sv.y_m)
                _draw_source_path(c, [[(prev_px, prev_py), (px, py)]])
                prev_px, prev_py = px, py
            # Close boundary
            px, py = _to_pdf(first_v.x_m, first_v.y_m)
            _draw_source_path(c, [[(prev_px, prev_py), (px, py)]])

            # Site boundary label — always label the boundary line
            mid_sv = geo.site_boundary[len(geo.site_boundary) // 2]
            lbl_x, lbl_y = _to_pdf(mid_sv.x_m, mid_sv.y_m)
            c.setFont(_font(bold=True), 8)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(lbl_x + 3.0 * mm, lbl_y + 3.0 * mm, "Site Boundary")

            # ── Road frontage (thick line) ────────────────────────────────
            c.setStrokeColorRGB(0.0, 0.3, 0.6)
            c.setLineWidth(2.0)
            for rf in geo.road_frontages:
                if (0 <= rf.start_vertex_index < len(geo.site_boundary)
                        and 0 <= rf.end_vertex_index < len(geo.site_boundary)):
                    start_v = geo.site_boundary[rf.start_vertex_index]
                    end_v = geo.site_boundary[rf.end_vertex_index]
                    spx, spy = _to_pdf(start_v.x_m, start_v.y_m)
                    epx, epy = _to_pdf(end_v.x_m, end_v.y_m)
                    _draw_source_path(c, [[(spx, spy), (epx, epy)]])
                    cmx = (spx + epx) / 2.0
                    cmy = (spy + epy) / 2.0 - 8.0 * mm
                    c.setFont(_font(bold=True), 8)
                    c.setFillColorRGB(0.0, 0.3, 0.6)
                    c.drawCentredString(cmx, cmy, rf.road_name)

        # ── Setback lines (dashed) ────────────────────────────────────────
        if geo.site_boundary:
            # Compute bounding box from site boundary
            site_min_x = min(v.x_m for v in geo.site_boundary)
            site_max_x = max(v.x_m for v in geo.site_boundary)
            site_min_y = min(v.y_m for v in geo.site_boundary)
            site_max_y = max(v.y_m for v in geo.site_boundary)
            _site_w = site_max_x - site_min_x
            _site_h = site_max_y - site_min_y

            sr = geo.setback_rules
            c.saveState()
            c.setStrokeColorRGB(0.8, 0.4, 0.0)
            c.setLineWidth(0.4)
            c.setDash(3.0 * mm, 2.0 * mm)

            # Front setback (assumed front = bottom edge)
            fs_y = site_min_y + sr.front_m
            fx1, fy1 = _to_pdf(site_min_x, fs_y)
            fx2, fy2 = _to_pdf(site_max_x, fs_y)
            _draw_source_path(c, [[(fx1, fy1), (fx2, fy2)]])
            c.setFont(_font(), 6)
            c.setFillColorRGB(0.8, 0.4, 0.0)
            c.drawString(fx1 + 2.0 * mm, fy1 + 1.0 * mm, f"Front Setback {_distance_label(sr.front_m)}m")

            # Rear setback
            rs_y = site_max_y - sr.rear_m
            rx1, ry1 = _to_pdf(site_min_x, rs_y)
            rx2, ry2 = _to_pdf(site_max_x, rs_y)
            _draw_source_path(c, [[(rx1, ry1), (rx2, ry2)]])
            c.drawString(rx1 + 2.0 * mm, ry1 + 1.0 * mm, f"Rear Setback {_distance_label(sr.rear_m)}m")

            # Left setback
            ls_x = site_min_x + sr.left_m
            lx1, ly1 = _to_pdf(ls_x, site_min_y)
            lx2, ly2 = _to_pdf(ls_x, site_max_y)
            _draw_source_path(c, [[(lx1, ly1), (lx2, ly2)]])
            c.drawString(lx1 + 1.0 * mm, ly1 + 2.0 * mm, f"Left Setback {_distance_label(sr.left_m)}m")

            # Right setback
            rs_x = site_max_x - sr.right_m
            rx1, ry1 = _to_pdf(rs_x, site_min_y)
            rx2, ry2 = _to_pdf(rs_x, site_max_y)
            _draw_source_path(c, [[(rx1, ry1), (rx2, ry2)]])
            c.drawString(rx1 + 1.0 * mm, ry1 + 2.0 * mm, f"Right Setback {_distance_label(sr.right_m)}m")

            c.restoreState()

        # Compound paths preserve actual voids and disconnected source coverage.
        for region in footprint.regions:
            c.setFillColorRGB(0.85, 0.85, 0.88)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.6)
            _draw_source_path(c, [[_to_pdf(*point) for point in ring]
                for ring in (region.exterior_m, *region.holes_m)], close=True, fill=1)
            b_cx, b_cy = _to_pdf(*region.label_point_m)
            c.setFont(_font(bold=True), 9)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawCentredString(b_cx, b_cy, "GROUND ROOM COVERAGE")

        if footprint.gaps:
            c.setFillColorRGB(0.2, 0.2, 0.2)
            notes = ["BUILDING FOOTPRINT - PARTIAL SOURCE", "Ground floor room coverage only",
                "Exterior wall enclosure needs source", "Non-room floor surfaces need source"]
            for index, text in enumerate(notes):
                c.setFont(_font(bold=index == 0), 8)
                c.drawString(draw_right + 8*mm, draw_top - index*5*mm, text)

        # ── Utility meters ────────────────────────────────────────────────
        for meter in geo.utility_meters:
            mx, my = _to_pdf(meter.x_m, meter.y_m)
            c.setStrokeColorRGB(0.6, 0.6, 0.0)
            c.setFillColorRGB(0.9, 0.9, 0.2)
            c.setLineWidth(0.5)
            c.circle(mx, my, 2.5 * mm, fill=1, stroke=1)
            c.setFont(_font(), 5)
            c.setFillColorRGB(0.6, 0.6, 0.0)
            c.drawString(mx + 3.0 * mm, my - 2.0 * mm, meter.meter_type)

        # ── Lot dimensions ────────────────────────────────────────────────
        if len(geo.site_boundary) >= 2:
            v1 = geo.site_boundary[0]
            v2 = geo.site_boundary[1]
            px1, py1 = _to_pdf(v1.x_m, v1.y_m)
            px2, py2 = _to_pdf(v2.x_m, v2.y_m)
            dmx = (px1 + px2) / 2.0
            # Keep the dimension clear of the road name drawn below the same edge.
            dmy = (py1 + py2) / 2.0 - 14.0 * mm
            lot_width = math.hypot(v2.x_m - v1.x_m, v2.y_m - v1.y_m)
            c.setFont(_font(), 6)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawCentredString(dmx, dmy, f"Lot Width: {lot_width:.1f}m")

            if len(geo.site_boundary) >= 4:
                v3 = geo.site_boundary[1]
                v4 = geo.site_boundary[2]
                lot_depth = math.hypot(v3.x_m - v4.x_m, v3.y_m - v4.y_m)
                px3, py3 = _to_pdf(v3.x_m, v3.y_m)
                px4, py4 = _to_pdf(v4.x_m, v4.y_m)
                ddx = (px3 + px4) / 2.0 + 8.0 * mm
                ddy = (py3 + py4) / 2.0
                c.drawString(ddx, ddy, f"Lot Depth: {lot_depth:.1f}m")

        # ── Fallback site labels (when boundary data is absent) ──────────
        if not has_site_data:
            c.setFont(_font(bold=True), 9)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            cx_site = (draw_left + draw_right) / 2.0
            cy_site = (draw_bottom + draw_top) / 2.0
            c.drawCentredString(cx_site, cy_site + 30.0 * mm,
                                "Site Boundary — Data Pending")
            c.setFont(_font(), 8)
            c.drawCentredString(cx_site, cy_site + 18.0 * mm,
                                "Lot: no site boundary vertices loaded — reference coordinates below")
            c.drawCentredString(cx_site, cy_site + 8.0 * mm,
                                "Site: approximate location — final site survey required")
            c.drawCentredString(cx_site, cy_site - 2.0 * mm,
                                "Boundary: site boundary will appear when survey data is imported")
            c.drawCentredString(cx_site, cy_site - 12.0 * mm,
                                "Setback: front/rear/side setbacks shown when site boundary data loaded")

        # ── North arrow ───────────────────────────────────────────────────
        from app.services.generators.drawing_orientation import resolve_drawing_orientation
        frame = resolve_drawing_orientation(extract_orientation(input_data.spec_json),
            input_data.dxf_composition.site_boundary if input_data.dxf_composition else None)
        self._draw_north_arrow(c, draw_right - 30.0 * mm, draw_top - 25.0 * mm, rotation=frame.north_arrow_deg)

        # ── Title block ───────────────────────────────────────────────────
        self._draw_title_block(
            c, page_size, input_data, audit_tag, "SITE PLAN", 1, 1, source_status=source_status,
        )

        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            "Generated by SCAFFOLD. Preliminary until engineer sign-off.",
        )

        # ── Source status watermark ───────────────────────────────────────
        self._draw_source_status_watermark(c, page_size, source_status)

        # ── PRELIMINARY watermark ─────────────────────────────────────────
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_north_arrow(self, c: pdf_canvas.Canvas, x: float, y: float, *, rotation: float = 90.) -> None:
        """Draw a north arrow indicator."""
        size = 15.0 * mm
        angle = math.radians(rotation)
        tip_x = x + math.cos(angle) * size
        tip_y = y + math.sin(angle) * size

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1.0)
        c.circle(x, y, 10.0 * mm, fill=0, stroke=1)
        c.line(x, y, tip_x, tip_y)
        head_angle = math.radians(150)
        for sign in (1, -1):
            hx = tip_x + math.cos(angle + sign * head_angle) * size * 0.35
            hy = tip_y + math.sin(angle + sign * head_angle) * size * 0.35
            c.line(tip_x, tip_y, hx, hy)
        c.setFont(_font(bold=True), 7)
        c.drawCentredString(x + math.cos(angle) * (size + 5.0 * mm),
                            y + math.sin(angle) * (size + 5.0 * mm) - 1.5 * mm, "North")

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Draw source status watermark on sheet."""
        if source_status == "verified":
            return
        page_w, page_h = page_size
        c.saveState()
        c.setFont(_font(bold=True), 36)
        c.setFillColorRGB(0.85, 0.85, 0.85)
        if source_status == "needs_data":
            c.setFillColorRGB(1.0, 0.8, 0.8)
            text = "NEEDS DATA"
        else:
            text = "PRELIMINARY"
        c.translate(page_w / 2.0, page_h / 2.0)
        c.rotate(35)
        c.drawCentredString(0.0, 18.0 * mm, text)
        c.restoreState()

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        floor_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
    ) -> None:
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        fields = [
            ("SITE PLAN", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (floor_name, _font(), 7),
            (f"SHEET X-01 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 6),
            (audit_tag, _font(), 5),
        ]
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        row_h = tb_h / len(fields)
        for row_idx in range(1, len(fields)):
            y = tb_y + row_idx * row_h
            c.line(tb_x, y, tb_x + tb_w, y)

        for idx, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (idx + 0.68) * row_h, str(text))
