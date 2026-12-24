"""PDF Site Plan Generator (X3) — site boundary, setbacks, road frontage, utilities."""

from __future__ import annotations

import io
import logging
import math
from dataclasses import asdict
from decimal import Decimal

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
    build_audit_tag,
    choose_sheet_orientation,
    extract_orientation,
    paper_size_pt,
)
from app.services.generators.drawing_orientation import resolve_drawing_orientation
from app.services.generators.geometry_loader import GeometryData, load_geometry
from app.services.generators.pdf_design_system import (
    ARCH_FOOTING_FILL,
    ARCH_LOT_FILL,
    DRAFTING_INK,
    DRAFTING_SECONDARY,
    INK_PRIMARY,
    INK_SECONDARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_direction,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.site_footprint import (
    FootprintSourceError, SiteFootprintModel, simple_region,
)
from app.services.generators.site_setting_out_sheet import draw_site_setting_out, read_site_setting_out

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


def _site_sheet_and_scale(geo: GeometryData) -> tuple[str, tuple[float, float], int]:
    """Fit site plan cleanly onto Adaptive A3 Portrait/Landscape using standard metric scales."""
    min_x, min_y, max_x, max_y = _site_bounds(geo)
    total_w_m = max(max_x - min_x, 1.0)
    total_h_m = max(max_y - min_y, 1.0)
    orient = choose_sheet_orientation(total_w_m * MM_PER_M, total_h_m * MM_PER_M)
    plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm("A3", orient, plan_width_ratio=0.58)
    usable_w_mm = max(plan_w_mm - 12.0, 60.0)
    usable_h_mm = max(plan_h_mm - 22.0, 60.0)
    page_size = paper_size_pt("A3", orient)
    for candidate in (50, 75, 100, 150, 200, 250, 500):
        if (total_w_m * MM_PER_M / candidate) <= usable_w_mm and (
            total_h_m * MM_PER_M / candidate
        ) <= usable_h_mm:
            return "A3", page_size, candidate
    fallback_scale = max(
        int(math.ceil(total_w_m * MM_PER_M / usable_w_mm / 50.0)) * 50,
        int(math.ceil(total_h_m * MM_PER_M / usable_h_mm / 50.0)) * 50,
    )
    return "A3", page_size, fallback_scale


def _site_sheet(geo: GeometryData) -> tuple[str, tuple[float, float]]:
    sheet_name, page_size, _scale = _site_sheet_and_scale(geo)
    return sheet_name, page_size


class SitePlanGenerator(BaseGenerator):
    """Generate an IngeTrazo-grade A3 landscape Site Plan with 2-Zone layout."""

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
        sheet_name, page_size, drawing_scale = _site_sheet_and_scale(geo)
        sheet_orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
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

        placement = read_site_setting_out(input_data)
        self._draw_site_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            footprint=footprint,
            drawing_scale=drawing_scale,
            sheet_count=1 if placement is None else 2,
        )
        setting_out = None
        if placement is not None and input_data.dxf_composition is not None:
            c.showPage()
            setting_out = draw_site_setting_out(c, input_data, placement, audit_tag, preliminary=is_prelim)
            frame = resolve_drawing_orientation(
                extract_orientation(input_data.spec_json), input_data.dxf_composition.site_boundary)
            page_width = paper_size_pt("A3", "portrait")[0]
            self._draw_north_arrow(c, right=page_width * 0.62, top=105 * mm, rotation=frame.north_arrow_deg)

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
                "sheet_orientation": sheet_orientation,
                "drawing_scale": drawing_scale,
                "source_status": source_status,
                "site_footprint_source": asdict(footprint),
                "setting_out": setting_out,
            },
        )

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)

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
        drawing_scale: int = 100,
        sheet_count: int = 1,
    ) -> None:
        page_w, page_h = page_size
        is_portrait = page_h > page_w
        sheet_tag = "A3P" if is_portrait else "A3L"
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)

        left_zone, right_panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th="ผังบริเวณและระยะร่นอาคาร",
            drawing_title_en="SITE PLAN",
            scale_text=f"1:{drawing_scale}",
            sheet_no=f"X-01 (1/{sheet_count})",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=0.58,
            show_side_panel=True,
        )
        draw_left, draw_bottom, draw_w, draw_h = left_zone
        rp_x, rp_y, rp_w, rp_h = right_panel

        scale = drawing_scale
        plan_top = draw_go_eng_view_title(
            c, draw_left, draw_bottom + draw_h, "ผังบริเวณและระยะร่นอาคาร", "SITE PLAN & SETBACKS", f"1:{scale}", typo
        )
        plan_bottom = draw_bottom + 8.0 * mm
        plan_h = plan_top - plan_bottom

        has_site_data = len(geo.site_boundary) >= 3
        min_x, min_y, max_x, max_y = _site_bounds(geo)
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(4.0 * mm, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = plan_bottom + max(4.0 * mm, (plan_h - paper_h_mm * mm) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * paper_w_mm * mm
            py = origin_y + ((y_m - min_y) / total_h_m) * paper_h_mm * mm
            return px, py

        lot_width: float | None = None
        lot_depth: float | None = None
        lot_area_m2: float | None = None

        # ── Draw site boundary ────────────────────────────────────────────
        if geo.site_boundary:
            # Soft lot ground fill (PDF/A-2b safe solid tint)
            site_pts = [_to_pdf(sv.x_m, sv.y_m) for sv in geo.site_boundary]
            c.setFillColor(ARCH_LOT_FILL)
            c.setStrokeColor(DRAFTING_INK)
            c.setLineWidth(1.1)
            _draw_source_path(c, [site_pts], close=True, fill=1)

            # Individual boundary edges (preserves exact source path readback)
            c.setStrokeColor(DRAFTING_INK)
            c.setLineWidth(1.1)
            first_v = geo.site_boundary[0]
            prev_px, prev_py = _to_pdf(first_v.x_m, first_v.y_m)
            for sv in geo.site_boundary[1:]:
                px, py = _to_pdf(sv.x_m, sv.y_m)
                _draw_source_path(c, [[(prev_px, prev_py), (px, py)]])
                prev_px, prev_py = px, py
            px, py = _to_pdf(first_v.x_m, first_v.y_m)
            _draw_source_path(c, [[(prev_px, prev_py), (px, py)]])

            # Shoelace area in m^2
            verts_m = [(sv.x_m, sv.y_m) for sv in geo.site_boundary]
            lot_area_m2 = abs(
                sum(
                    verts_m[i][0] * verts_m[(i + 1) % len(verts_m)][1]
                    - verts_m[(i + 1) % len(verts_m)][0] * verts_m[i][1]
                    for i in range(len(verts_m))
                )
            ) / 2.0

            # Place the boundary caption above the plot within the plan column.
            lbl_x = min(x for x, _ in site_pts)
            lbl_y = max(y for _, y in site_pts) + 3.0 * mm
            c.setFont(_font(bold=True), 11.0)
            c.setFillColor(INK_PRIMARY)
            c.drawString(lbl_x, lbl_y, "แนวเขตที่ดิน (Site Boundary)")

            # ── Road frontage (heavy continuous line) ────────────────────
            c.setStrokeColor(DRAFTING_INK)
            c.setLineWidth(2.2)
            for rf in geo.road_frontages:
                if (0 <= rf.start_vertex_index < len(geo.site_boundary)
                        and 0 <= rf.end_vertex_index < len(geo.site_boundary)):
                    start_v = geo.site_boundary[rf.start_vertex_index]
                    end_v = geo.site_boundary[rf.end_vertex_index]
                    spx, spy = _to_pdf(start_v.x_m, start_v.y_m)
                    epx, epy = _to_pdf(end_v.x_m, end_v.y_m)
                    _draw_source_path(c, [[(spx, spy), (epx, epy)]])
                    cmx = (spx + epx) / 2.0
                    cmy = (spy + epy) / 2.0 - 7.5 * mm
                    c.setFont(_font(bold=True), 11.0)
                    c.setFillColor(DRAFTING_INK)
                    width_label = (
                        f"{rf.road_width_m:.2f}m" if rf.road_width_m is not None else "รอข้อมูลความกว้างถนน"
                    )
                    assumed = rf.source_status == "derived_preliminary" and rf.road_width_m is not None
                    kind = "ASSUMED WIDTH" if assumed else "WIDTH"
                    caption = f"{rf.road_name} / {kind} {width_label}"
                    c.drawCentredString(cmx, cmy, caption)

        # Compound paths preserve actual voids and disconnected source coverage.
        for region in footprint.regions:
            c.setFillColor(ARCH_FOOTING_FILL)
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.8)
            _draw_source_path(
                c,
                [[_to_pdf(*point) for point in ring] for ring in (region.exterior_m, *region.holes_m)],
                close=True,
                fill=1,
            )
            b_cx, b_cy = _to_pdf(*region.label_point_m)
            c.setFont(_font(bold=True), 12.0)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(b_cx, b_cy + 2.8 * mm, "ขอบเขตอาคารชั้นล่าง")
            c.setFont(_font(), 10.5)
            c.setFillColor(INK_SECONDARY)
            c.drawCentredString(b_cx, b_cy - 3.5 * mm, "GROUND ROOM COVERAGE")

        # ── Setback lines (dashed) ────────────────────────────────────────
        if geo.site_boundary:
            site_min_x = min(v.x_m for v in geo.site_boundary)
            site_max_x = max(v.x_m for v in geo.site_boundary)
            site_min_y = min(v.y_m for v in geo.site_boundary)
            site_max_y = max(v.y_m for v in geo.site_boundary)

            sr = geo.setback_rules
            c.saveState()
            c.setStrokeColor(DRAFTING_SECONDARY)
            c.setLineWidth(0.6)
            c.setDash(3.5 * mm, 2.0 * mm)

            # Front setback
            fs_y = site_min_y + sr.front_m
            fx1, fy1 = _to_pdf(site_min_x, fs_y)
            fx2, fy2 = _to_pdf(site_max_x, fs_y)
            _draw_source_path(c, [[(fx1, fy1), (fx2, fy2)]])
            c.setFont(_font(bold=True), 10.5)
            c.setFillColor(DRAFTING_SECONDARY)
            # Start beyond the left setback line, and stay in the front yard where the labels fit.
            label_x = _to_pdf(site_min_x + sr.left_m, fs_y)[0] + 1.5 * mm
            front_yard = fy1 - _to_pdf(site_min_x, site_min_y)[1]
            front_y = fy1 - 4.5 * mm if front_yard >= 16.0 * mm else fy1 + 1.8 * mm
            c.drawString(label_x, front_y, f"ระยะร่นหน้า / Front Setback {_distance_label(sr.front_m)}m")

            # Rear setback
            rs_y = site_max_y - sr.rear_m
            rx1, ry1 = _to_pdf(site_min_x, rs_y)
            rx2, ry2 = _to_pdf(site_max_x, rs_y)
            _draw_source_path(c, [[(rx1, ry1), (rx2, ry2)]])
            c.drawString(label_x, ry1 + 1.8 * mm, f"ระยะร่นหลัง / Rear Setback {_distance_label(sr.rear_m)}m")

            # Left setback
            ls_x = site_min_x + sr.left_m
            lx1, ly1 = _to_pdf(ls_x, site_min_y)
            lx2, ly2 = _to_pdf(ls_x, site_max_y)
            _draw_source_path(c, [[(lx1, ly1), (lx2, ly2)]])
            c.drawString(lx1 + 1.5 * mm, ly1 + 3.5 * mm, f"Left Setback {_distance_label(sr.left_m)}m")

            # Right setback
            rs_x = site_max_x - sr.right_m
            rx1, ry1 = _to_pdf(rs_x, site_min_y)
            rx2, ry2 = _to_pdf(rs_x, site_max_y)
            _draw_source_path(c, [[(rx1, ry1), (rx2, ry2)]])
            c.drawRightString(rx1 - 1.5 * mm, ry1 + 8.5 * mm, f"Right Setback {_distance_label(sr.right_m)}m")

            c.restoreState()

        # ── Utility meters ────────────────────────────────────────────────
        for meter in geo.utility_meters:
            mx, my = _to_pdf(meter.x_m, meter.y_m)
            c.setStrokeColorRGB(0.55, 0.45, 0.0)
            c.setFillColorRGB(0.95, 0.88, 0.35)
            c.setLineWidth(0.6)
            c.circle(mx, my, 3.0 * mm, fill=1, stroke=1)
            c.setFont(_font(bold=True), 10.0)
            c.setFillColor(INK_PRIMARY)
            c.drawString(mx + 3.5 * mm, my - 2.0 * mm, meter.meter_type)

        # ── Lot dimensions ────────────────────────────────────────────────
        if len(geo.site_boundary) >= 2:
            v1 = geo.site_boundary[0]
            v2 = geo.site_boundary[1]
            px1, py1 = _to_pdf(v1.x_m, v1.y_m)
            px2, py2 = _to_pdf(v2.x_m, v2.y_m)
            dmx = (px1 + px2) / 2.0
            dmy = (py1 + py2) / 2.0 - 13.5 * mm
            lot_width = math.hypot(v2.x_m - v1.x_m, v2.y_m - v1.y_m)
            c.setFont(_font(bold=True), 11.0)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(dmx, dmy, f"หน้ากว้างที่ดิน · Lot Width: {lot_width:.1f}m")

            if len(geo.site_boundary) >= 4:
                v3 = geo.site_boundary[1]
                v4 = geo.site_boundary[2]
                lot_depth = math.hypot(v3.x_m - v4.x_m, v3.y_m - v4.y_m)
                px3, py3 = _to_pdf(v3.x_m, v3.y_m)
                px4, py4 = _to_pdf(v4.x_m, v4.y_m)
                ddx = min((px3 + px4) / 2.0 + 4.0 * mm, draw_left + draw_w - 3.0 * mm)
                ddy = (py3 + py4) / 2.0
                c.saveState()
                c.translate(ddx, ddy)
                c.rotate(90)
                c.drawCentredString(0, 0, f"Lot Depth: {lot_depth:.1f}m")
                c.restoreState()

        # ── Fallback site labels (when boundary data is absent) ──────────
        if not has_site_data:
            c.setFont(_font(bold=True), 13.0)
            c.setFillColor(INK_SECONDARY)
            cx_site = draw_left + draw_w / 2.0
            cy_site = plan_bottom + plan_h / 2.0
            c.drawCentredString(cx_site, cy_site + 24.0 * mm, "Site Boundary — รอข้อมูลรังวัดเขตที่ดิน (Data Pending)")
            c.setFont(_font(), 11.0)
            c.drawCentredString(cx_site, cy_site + 12.0 * mm, "Lot: ยังไม่มีพิกัดหมุดโฉนดในแบบ — ต้องใช้ผลรังวัดจริงก่อนขออนุญาต")
            c.drawCentredString(cx_site, cy_site + 2.0 * mm, "Site Boundary & Setback: ระยะร่นหน้า/หลัง/ข้างจะแสดงเมื่อมีขอบเขตที่ดิน")

        # ── North arrow ───────────────────────────────────────────────────
        orientation = extract_orientation(input_data.spec_json)
        frame = resolve_drawing_orientation(
            orientation,
            input_data.dxf_composition.site_boundary if input_data.dxf_composition else None,
        )
        self._draw_north_arrow(
            c,
            right=draw_left + draw_w,
            top=plan_top,
            rotation=frame.north_arrow_deg,
        )

        # ── Right Info Panel: Site & Setback Compliance Summary (>= 10.5 pt) ──
        sr = geo.setback_rules
        site_rows: list[list[str]] = [
            ["หน้ากว้าง × ลึก", f"{lot_width:.1f} × {lot_depth:.1f} ม." if (lot_width and lot_depth) else "รอข้อมูลรังวัด"],
            ["ขนาดที่ดิน", f"{lot_area_m2 / 4.0:.1f} ตร.ว. ({lot_area_m2:.1f} ตร.ม.)" if lot_area_m2 else "รอข้อมูลรังวัด"],
            ["ทิศหน้าบ้าน", humanize_direction(orientation)],
            ["ระยะร่นหน้า", f"{_distance_label(sr.front_m)} ม."],
            ["ระยะร่นหลัง", f"{_distance_label(sr.rear_m)} ม."],
            ["ระยะร่นซ้าย", f"{_distance_label(sr.left_m)} ม."],
            ["ระยะร่นขวา", f"{_distance_label(sr.right_m)} ม."],
            ["มาตราส่วน", f"1:{scale}"],
        ]
        next_y = draw_go_eng_panel_table(
            c,
            rp_x,
            rp_y + rp_h,
            rp_w,
            section_title="ข้อมูลที่ดินและระยะร่น (SITE & SETBACKS)",
            headers=["รายการ", "ค่าอ้างอิง"],
            rows=site_rows,
            typo=typo,
            col_ratios=[0.46, 0.54],
            right_align_cols={1},
            font_size=typo.min_label,
            min_y=rp_y + 34.0 * mm,
        )

        notes: list[str] = [
            "แนวเขตและระยะร่นเป็นค่าร่าง ต้องเทียบผลรังวัด กฎหมาย และข้อบัญญัติท้องถิ่นของแปลงจริง",
            "เส้นทึบหนาแสดงแนวเขตติดถนนสาธารณะ (Road Frontage)",
            "เส้นประแสดงแนวระยะร่นอาคาร (Setback Envelope)",
        ]
        if any(road.source_status == "derived_preliminary" and road.road_width_m is not None
               for road in geo.road_frontages):
            notes.insert(0, "ความกว้างถนนที่ระบุ ASSUMED WIDTH เป็นค่าสมมติ ต้องสำรวจจริงก่อนยืนยันระยะร่น")
        if footprint.gaps:
            notes.extend([
                "ขอบเขตอาคารแสดงเฉพาะพื้นที่ห้องชั้นล่าง (Partial Source: Ground room coverage)",
                "รอยืนยันชายคาและผนังภายนอก (Roof overhang and exterior wall enclosure pending)",
            ])
        draw_go_eng_panel_notes(
            c,
            rp_x,
            next_y,
            rp_w,
            section_title="หมายเหตุผังบริเวณ (SITE PLAN NOTES)",
            notes=notes,
            typo=typo,
            font_size=typo.min_label,
            min_y=rp_y + 4.0,
        )

    def _draw_north_arrow(self, c: pdf_canvas.Canvas, *, right: float, top: float, rotation: float) -> None:
        """Keep the compass and its upright caption inside the plan column."""
        size = 11.0 * mm
        angle = math.radians(rotation)
        dx, dy = math.cos(angle), math.sin(angle)
        circle_radius = 7.5 * mm
        clearance = 4.0 * mm
        line_width = 1.1
        label = "North"
        label_font, label_size = _font(bold=True), 11.0
        label_half_width = c.stringWidth(label, label_font, label_size) / 2.0
        label_half_height = 0.7 * label_size
        # Keep the text box clear of the arrow tip even when it points horizontally.
        label_clearance = 2.5 * mm
        label_radius = (
            size + line_width / 2.0 + label_clearance
            + abs(dx) * label_half_width + abs(dy) * label_half_height
        )
        label_offset_x = dx * label_radius
        label_offset_y = dy * label_radius - 0.4 * label_size
        stroke_right = max(circle_radius, dx * size) + line_width / 2.0
        stroke_top = max(circle_radius, dy * size) + line_width / 2.0
        x = right - clearance - max(stroke_right, label_offset_x + label_half_width)
        y = top - clearance - max(stroke_top, label_offset_y + label_size)
        tip_x = x + dx * size
        tip_y = y + dy * size

        c.saveState()
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(INK_PRIMARY)
        c.setLineWidth(line_width)
        c.circle(x, y, circle_radius, fill=0, stroke=1)
        c.line(x, y, tip_x, tip_y)
        head_angle = math.radians(150)
        for sign in (1, -1):
            hx = tip_x + math.cos(angle + sign * head_angle) * size * 0.35
            hy = tip_y + math.sin(angle + sign * head_angle) * size * 0.35
            c.line(tip_x, tip_y, hx, hy)
        c.setFont(label_font, label_size)
        c.drawCentredString(x + label_offset_x, y + label_offset_y, label)
        c.restoreState()

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Retained as no-op: status is displayed cleanly in IngeTrazo header ribbon."""
        return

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
        """Retained for API compatibility; superseded by draw_ingetrazo_sheet_frame."""
        return
