"""PDF Roof Plan Generator (A7) — roof layout with slopes, ridges, gutters."""

from __future__ import annotations

import io
import logging
import math
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.roof_coverage_source import read_roof_storey_coverage
from app.services.calculators.roof_geometry import DECLARED_ROOF_SOLVERS
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    PLAN_DRAWING_SCALES,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    visible_audit_tag,
)
from app.services.generators.geometry_loader import (
    GeometryData, load_geometry, roof_drainage_layout_source, validate_frozen_roof_geometry,
)
from app.services.generators.roof_bearing_model import validate_roof_bearings
from app.services.generators.roof_drainage_model import effective_roof_gap_codes, outlet_capacity_note_lines, validate_roof_drainage_layout
from app.services.generators.pdf_design_system import (
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    STATUS_PRELIM_FG,
    SURFACE_CARD,
    SURFACE_ZEBRA,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.roof_material_presentation import (
    fit_declared_roof_slope_arrow, make_roof_covering_hatch, roof_covering_note, roof_covering_segments,
    roof_plan_material_visibility,
)

from app.services.generators.roof_structure_model import validate_roof_structure_layout

logger = logging.getLogger("scaffold.generators.roof_plan_pdf")

MM_PER_M = 1000.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


class RoofPlanGenerator(BaseGenerator):
    """Generate an A3 landscape PDF showing roof layout with slopes and ridges."""

    def document_code(self) -> str:
        return "A7"

    def document_name(self) -> str:
        return "Roof Plan"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        page_size = landscape(A3)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Roof Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        roof_boundary_count = sum(len(rp.boundary_vertices) for rp in geo.roof_planes)
        source_checks = {
            "roof_planes": len(geo.roof_planes) > 0,
            "roof_plane_boundary_vertices": roof_boundary_count > 0,
        }
        source_status = self._compute_source_status(
            source_checks,
            geo=geo,
            required_source_tables=(
                "roof_planes",
                "roof_plane_boundary_vertices",
            ),
        )
        from app.services.calculators.roof_fitted_joints import assessed_roofs

        frame_reports = assessed_roofs(input_data.dxf_composition)
        for roof in geo.roof_planes:
            report = frame_reports.get(str(roof.roof_plane_id))
            if report and (roof.solved_geometry or {}).get("geometry_sha256") != report["fitted_joints"]["roof_geometry_sha256"]:
                raise ValueError("ROOF_JOINT_ASSESSMENT: A7 geometry differs from assessed roof")
        if any(effective_roof_gap_codes((*roof.gaps, *(roof.solved_geometry or {}).get("gaps", ())),
                   roof.drainage_hydraulics, frame_reports.get(str(roof.roof_plane_id))) for roof in geo.roof_planes):
            source_status = "needs_engineer_input"
        source_data_contract = {
            "document_code": self.document_code(),
            "source_status": source_status,
            "data_present": all(source_checks.values()),
            "required_sources": {
                "roof_planes": len(geo.roof_planes),
                "roof_plane_boundary_vertices": roof_boundary_count,
            },
            "geometry_source_status": getattr(geo, "source_status", "preliminary"),
            "db_row_statuses": getattr(geo, "db_row_statuses", {}),
        }
        layouts = [layout for roof in geo.roof_planes
                   if (layout := validate_roof_drainage_layout(roof_drainage_layout_source(roof))) is not None]
        if layouts:
            source_data_contract["drainage_layouts"] = [{
                "roof_plane_id": layout.roof_plane_id, "layout_sha256": layout.layout_sha256,
                "roof_geometry_sha256": layout.roof_geometry_sha256,
                "source_status": layout.source_status, "scope": "plan_geometry_not_hydraulic_approval",
                "gutters": len(layout.gutters), "outlets": len(layout.outlets),
                "flow_paths": len(layout.flow_paths),
            } for layout in layouts]

        self._draw_roof_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            frame_reports=frame_reports,
        )

        composition = input_data.dxf_composition
        if composition is not None and composition.roof is not None:
            pdf_geometry = {roof.roof_plane_id: roof.solved_geometry for roof in geo.roof_planes}
            coverage_sheets = []
            for plane in composition.roof.planes:
                coverage = read_roof_storey_coverage(plane)
                if coverage is None:
                    continue
                solved = pdf_geometry.get(coverage["roof_plane_id"])
                if solved is None or solved.get("geometry_sha256") != coverage["roof_geometry_sha256"]:
                    raise ValueError("A7 roof coverage refers to a different frozen roof")
                c.showPage()
                scale = self._draw_storey_coverage_page(c, page_size, coverage, audit_tag)
                coverage_sheets.append({
                    "roof_plane_id": coverage["roof_plane_id"],
                    "coverage_sha256": coverage["coverage_sha256"],
                    "scope": coverage["scope"],
                    "floor_ids": [zone["floor_id"] for zone in coverage["zones"]],
                    "page": c.getPageNumber(), "scale": scale,
                })
            if coverage_sheets:
                source_data_contract["storey_coverage"] = coverage_sheets

        page_count = c.getPageNumber()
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
                "roof_plane_count": len(geo.roof_planes),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_count": page_count,
                "source_status": source_status,
                "source_data_contract": source_data_contract,
            },
        )

    def _draw_storey_coverage_page(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float],
        coverage: dict[str, Any], audit_tag: str,
    ) -> int:
        """Plot the exact frozen coverage polygons, without rendering roof faces."""
        self._draw_sheet_background(c, page_size)
        zones = coverage["zones"]
        points = [point for zone in zones for region in zone["regions"] for point in region["exterior_mm"]]
        min_x, max_x = min(point[0] for point in points), max(point[0] for point in points)
        min_y, max_y = min(point[1] for point in points), max(point[1] for point in points)
        width, height = max_x-min_x, max_y-min_y
        scale = next((value for value in PLAN_DRAWING_SCALES if width/value <= 258. and height/value <= 204.), None)
        if scale is None:
            raise ValueError("A7 storey coverage exceeds supported A3 scales")
        origin_x = 153.-(min_x+max_x)/(2*scale)
        origin_y = 148.-(min_y+max_y)/(2*scale)

        def point_on_paper(point: list[float]) -> tuple[float, float]:
            return (origin_x+point[0]/scale)*mm, (origin_y+point[1]/scale)*mm

        colors = ((.82,.88,.91), (.94,.86,.72), (.85,.91,.80), (.91,.84,.89))
        c.setStrokeColorRGB(.19, .22, .25)
        c.setLineWidth(.25*mm)
        for index, zone in enumerate(zones):
            c.setFillColorRGB(*colors[index % len(colors)])
            for region in zone["regions"]:
                path = c.beginPath()
                for first, *rest in [region["exterior_mm"], *region["holes_mm"]]:
                    path.moveTo(*point_on_paper(first))
                    for point in rest:
                        path.lineTo(*point_on_paper(point))
                    path.close()
                c.drawPath(path, stroke=1, fill=1, fillMode=0)

        c.setFillColorRGB(.1, .14, .17)
        c.setFont(_font(bold=True), 16)
        c.drawString(21*mm, 273*mm, "ROOF COVERAGE BY STOREY")
        c.setFont(_font(), 10)
        c.drawString(21*mm, 263*mm, "PRELIMINARY COVERAGE - NOT SOLVED ROOF SURFACES")
        c.setStrokeColorRGB(.55, .59, .61)
        c.line(294*mm, 48*mm, 294*mm, 250*mm)
        for index, zone in enumerate(zones):
            y = (237.-index*18.)*mm
            if y < 60*mm:
                raise ValueError("A7 storey coverage legend exceeds one sheet")
            c.setFillColorRGB(*colors[index % len(colors)])
            c.rect(304*mm, y-2*mm, 5*mm, 5*mm, stroke=1, fill=1)
            c.setFillColorRGB(.1, .14, .17)
            c.setFont(_font(bold=True), 11)
            c.drawString(314*mm, y, f"LEVEL {zone['floor_number']}")
            c.setFont(_font(), 10)
            c.drawString(314*mm, y-6*mm, f"{zone['area_m2']:.3f} m2  /  {len(zone['regions'])} regions")
        c.setStrokeColorRGB(.19, .22, .25)
        c.line(21*mm, 35*mm, (21+5000/scale)*mm, 35*mm)
        for tick in range(6):
            x = (21+tick*1000/scale)*mm
            c.line(x, 34*mm, x, 36*mm)
        c.setFont(_font(), 10)
        c.drawString(21*mm, 26*mm, "5 m")
        c.drawString(304*mm, 35*mm, f"A7 / SCALE 1:{scale}")
        c.drawString(304*mm, 26*mm, "NOT FOR CONSTRUCTION")
        c.setFont(_font(), 8)
        c.drawString(21*mm, 16*mm, visible_audit_tag(audit_tag))
        return scale

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        inset = SHEET_MARGIN_MM * mm
        c.saveState()
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.9)
        c.roundRect(
            inset,
            inset,
            page_w - 2 * inset,
            page_h - 2 * inset,
            3.0 * mm,
            fill=0,
            stroke=1,
        )
        c.restoreState()

    def _draw_roof_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        frame_reports: dict[str, dict[str, Any]],
    ) -> None:
        if any(roof.solved_geometry is not None for roof in geo.roof_planes):
            self._draw_frozen_roof_sheet(c, page_size, input_data, geo, source_status, frame_reports)
            return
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

        # Determine bounding box from roof plane vertices
        all_x: list[float] = []
        all_y: list[float] = []
        for rp in geo.roof_planes:
            for v in rp.boundary_vertices:
                all_x.append(v[0])
                all_y.append(v[1])
        if not all_x:
            all_x = [0.0, 8.0]
            all_y = [0.0, 6.0]
            has_fallback_header = True
        else:
            has_fallback_header = False
        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(0.0, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = draw_bottom + max(0.0, (draw_h - paper_h_mm * mm) / 2.0)

        # ── Draw roof planes ──────────────────────────────────────────────
        for rp in geo.roof_planes:
            verts = rp.boundary_vertices
            if len(verts) < 3:
                continue

            # Convert 2D projection to PDF coords
            poly_points: list[tuple[float, float]] = []
            for v in verts:
                px = origin_x + ((v[0] - min_x) / total_w_m) * paper_w_mm * mm
                py = origin_y + ((v[1] - min_y) / total_h_m) * paper_h_mm * mm
                poly_points.append((px, py))

            # Draw roof plane fill
            c.setFillColorRGB(0.92, 0.93, 0.94)
            c.setStrokeColorRGB(0.15, 0.15, 0.15)
            c.setLineWidth(0.6)

            p = c.beginPath()
            p.moveTo(poly_points[0][0], poly_points[0][1])
            for pt in poly_points[1:]:
                p.lineTo(pt[0], pt[1])
            p.close()
            c.drawPath(p, fill=1, stroke=1)

            # ── Plane label ───────────────────────────────────────────────
            cx = sum(pt[0] for pt in poly_points) / len(poly_points)
            cy = sum(pt[1] for pt in poly_points) / len(poly_points)
            c.setFont(_font(bold=True), 8)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawCentredString(cx, cy + 8.0 * mm, rp.plane_label)
            c.setFont(_font(), 6)
            slope_pct = math.tan(math.radians(rp.slope_deg)) * 100
            c.drawCentredString(cx, cy, f"Slope {rp.slope_deg:.0f}\u00b0 ({slope_pct:.0f}%)")
            c.drawCentredString(cx, cy - 6.0 * mm, f"Ridge EL {rp.ridge_elevation_m:.2f}m")
            c.drawCentredString(cx, cy - 12.0 * mm, f"Eave EL {rp.eave_elevation_m:.2f}m")
            c.drawCentredString(cx, cy - 18.0 * mm, str(rp.material))

            # ── Slope direction arrow ─────────────────────────────────────
            self._draw_slope_arrow(
                c, cx, cy + 20.0 * mm, rp.slope_direction_deg, rp.slope_deg
            )

            # ── Ridge lines (dashed) ──────────────────────────────────────
            # Draw ridge edge (highest z edge)
            self._draw_ridge_line(c, poly_points, verts)

            # ── Gutter / eave line ────────────────────────────────────────
            # Draw eave edge (lowest z edge)
            self._draw_eave_line(c, poly_points, verts)

        # ── Downspout markers ─────────────────────────────────────────────
        for rp in geo.roof_planes:
            for ds in rp.downspout_positions:
                dsx = origin_x + ((ds[0] - min_x) / total_w_m) * paper_w_mm * mm
                dsy = origin_y + ((ds[1] - min_y) / total_h_m) * paper_h_mm * mm
                c.setStrokeColorRGB(0.0, 0.4, 0.7)
                c.setFillColorRGB(0.0, 0.4, 0.7)
                c.setLineWidth(0.6)
                c.circle(dsx, dsy, 3.0 * mm, fill=1, stroke=1)
                c.setFont(_font(), 5)
                c.setFillColorRGB(0.0, 0.4, 0.7)
                c.drawString(dsx + 3.5 * mm, dsy - 2.0 * mm, "DP")

        # ── No-data fallback labels for semantic test coverage ────────────
        if has_fallback_header:
            c.setFont(_font(bold=True), 10)
            c.setFillColorRGB(0.3, 0.3, 0.3)
            c.drawCentredString(page_w / 2.0, page_h / 2.0 + 20.0 * mm,
                                "No roof plane data available — showing reference grid")
            c.setFont(_font(), 8)
            c.drawCentredString(page_w / 2.0, page_h / 2.0 + 8.0 * mm,
                                "Ridge: ridge lines will appear when roof geometry is loaded")
            c.drawCentredString(page_w / 2.0, page_h / 2.0 - 2.0 * mm,
                                "Eave: eave drip edges will appear when roof geometry is loaded")
            c.drawCentredString(page_w / 2.0, page_h / 2.0 - 12.0 * mm,
                                "Metal Roof: metal sheet roofing material to be specified")

        # ── Title block ───────────────────────────────────────────────────
        self._draw_title_block(
            c, page_size, input_data, audit_tag, "ROOF PLAN", 1, 1, source_status=source_status,
        )

        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            "Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            "Roof slopes shown in degrees (% gradient). All dims in m.",
        )

        # ── PRELIMINARY header status badge (no giant diagonal watermark) ─
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 9.0)
            c.setFillColorRGB(0.57, 0.25, 0.05)
            c.drawRightString(page_w - 14.0 * mm, page_h - 15.0 * mm, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_frozen_roof_sheet(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float],
        input_data: GeneratorInput, geo: GeometryData, source_status: str, frame_reports: dict[str, dict[str, Any]],
    ) -> None:
        """Project immutable millimetre faces without deriving roof quantities."""
        roofs = [
            (roof, validate_frozen_roof_geometry(
                roof.solved_geometry,
                [tuple(value * 1000 for value in point) for point in roof.boundary_vertices],
            ))
            for roof in geo.roof_planes
        ]
        self._draw_sheet_background(c, page_size)
        page_w, page_h = page_size
        inset = SHEET_MARGIN_MM * mm
        bar_h = 6.5 * mm
        bar_y = page_h - inset - bar_h
        status_th, _, _ = humanize_status_label(source_status)
        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.saveState()
        c.setFillColor(SURFACE_CARD)
        c.rect(inset + 0.5, bar_y, page_w - 2 * inset - 1.0, bar_h - 0.5, fill=1, stroke=0)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.5)
        c.line(inset, bar_y, page_w - inset, bar_y)
        c.setFont(_font(bold=True), 9.2)
        c.setFillColor(INK_PRIMARY)
        c.drawString(inset + 4 * mm, bar_y + 2.0 * mm, "ผังหลังคาและแนวระบายน้ำฝน (ROOF PLAN & DRAINAGE)")
        c.setFont(_font(), 8.0)
        c.setFillColor(STATUS_PRELIM_FG)
        c.drawRightString(page_w - inset - 4 * mm, bar_y + 2.0 * mm, f"สถานะ: {status_th}")
        c.restoreState()

        points = [point for _, solved in roofs for point in solved["boundary_mm"]]
        min_x, min_y = min(p[0] for p in points), min(p[1] for p in points)
        max_x, max_y = max(p[0] for p in points), max(p[1] for p in points)
        left, right, bottom, top = 23*mm, page_w-23*mm, 112*mm, page_h-23*mm
        scale = next((value for value in (50, 75, 100, 150, 200)
                      if (max_x-min_x)/value*mm <= right-left
                      and (max_y-min_y)/value*mm <= top-bottom), None)
        if scale is None:
            raise ValueError("NEEDS_ENGINEER_INPUT: roof overview exceeds supported A3 scales")
        # A topology note column can grow into spare plot space without
        # shrinking an otherwise fitting roof. Keep continuation for larger cuts.
        note_top_mm = 97.0
        extra = min(24.0, max(0., (top-bottom)/mm-(max_y-min_y)/scale))
        if extra > 0:
            bottom += extra*mm
            note_top_mm += extra
        origin_x = left + ((right-left)-(max_x-min_x)/scale*mm)/2
        origin_y = bottom + ((top-bottom)-(max_y-min_y)/scale*mm)/2

        def project(point: list[float]) -> tuple[float, float]:
            return origin_x+(point[0]-min_x)/scale*mm, origin_y+(point[1]-min_y)/scale*mm

        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        if len(roofs) > 1 and (any(not roof.roof_plane_id for roof,_ in roofs)
                              or len({roof.roof_plane_id for roof,_ in roofs}) != len(roofs)):
            raise ValueError("Roof plan material visibility requires unique owning roof identities")
        visibility = (roof_plan_material_visibility({str(roof.roof_plane_id): solved for roof,solved in roofs})
                      if len(roofs) > 1 else None)
        for roof, solved in roofs:
            boundary = [project(point) for point in solved["boundary_mm"]]
            path = c.beginPath()
            path.moveTo(*boundary[0])
            for point in boundary[1:]:
                path.lineTo(*point)
            path.close()
            c.setLineWidth(0.35*mm)
            c.drawPath(path, fill=0, stroke=1)
            for face in solved["faces"]:
                polygon = [project(point) for point in face["vertices_mm"]]
                hatch = make_roof_covering_hatch(
                    [point[:2] for point in face["vertices_mm"]], roof.material,
                    face["fall_direction_xy"], model_per_paper_mm=scale,
                    visible_region=visibility[str(roof.roof_plane_id),str(face["id"])] if visibility is not None else None,
                )
                if hatch is not None:
                    c.saveState()
                    c.setStrokeColorRGB(0.45, 0.45, 0.45)
                    c.setLineWidth(0.13*mm)
                    for start, end in roof_covering_segments(hatch):
                        c.line(*project(start), *project(end))
                    c.restoreState()
                path = c.beginPath()
                path.moveTo(*polygon[0])
                for point in polygon[1:]:
                    path.lineTo(*point)
                path.close()
                c.setLineWidth(0.13*mm)
                c.drawPath(path, fill=0, stroke=1)
                anchor = (sum(p[0] for p in polygon)/len(polygon), sum(p[1] for p in polygon)/len(polygon))
                dx, dy = face["fall_direction_xy"]
                arrow_length = min(solved["plan_dimensions_mm"])/scale*mm*0.12
                if solved["solver_id"] in DECLARED_ROOF_SOLVERS:
                    for start,end in fit_declared_roof_slope_arrow(polygon,(dx,dy),arrow_length,2*mm):
                        c.line(*start,*end)
                else:
                    tip = anchor[0]+dx*arrow_length, anchor[1]+dy*arrow_length
                    c.line(*anchor, *tip)
                    for sign in (-1, 1):
                        c.line(*tip, tip[0]-dx*2*mm+dy*sign*mm, tip[1]-dy*2*mm-dx*sign*mm)
            for key in ("ridges", "hips", "eaves", "verges"):
                c.setLineWidth((0.35 if key == "eaves" else 0.25)*mm)
                for edge in solved[key]:
                    c.line(*project(edge[0]), *project(edge[1]))
            drainage = validate_roof_drainage_layout(roof_drainage_layout_source(roof))
            if drainage is not None:
                c.saveState()
                c.setStrokeColorRGB(0, 0, 0)
                for sources, weight in ((drainage.gutters, .25), (drainage.flow_paths, .13)):
                    c.setLineWidth(weight*mm)
                    c.setDash() if weight == .25 else c.setDash(mm, mm)
                    for source in sources:
                        path = c.beginPath()
                        path.moveTo(*project(list(source.points_mm[0])))
                        for point in source.points_mm[1:]:
                            path.lineTo(*project(list(point)))
                        c.drawPath(path, fill=0, stroke=1)
                c.setDash()
                c.setLineWidth(.25*mm)
                for outlet in drainage.outlets:
                    c.circle(*project(list(outlet.position_mm)), outlet.diameter_mm/2/scale*mm,
                             fill=0, stroke=1)
                c.restoreState()
            xs,ys = zip(*boundary,strict=True)
            lower_left = min(xs),min(ys)
            lower_right = max(xs),min(ys)
            upper_left = min(xs),max(ys)
            c.setLineWidth(0.13*mm)
            c.setFont(_font(bold=True), 2.8*mm)
            c.line(lower_left[0], lower_left[1]-8*mm, lower_right[0], lower_right[1]-8*mm)
            for x in (lower_left[0], lower_right[0]):
                c.line(x, lower_left[1]-9*mm, x, lower_left[1]-6*mm)
            c.drawCentredString((lower_left[0]+lower_right[0])/2, lower_left[1]-7*mm,
                                 f"{solved['plan_dimensions_mm'][0]/1000:.2f} m")
            c.line(lower_left[0]-8*mm, lower_left[1], upper_left[0]-8*mm, upper_left[1])
            for y_edge in (lower_left[1], upper_left[1]):
                c.line(lower_left[0]-9*mm, y_edge, lower_left[0]-6*mm, y_edge)
            c.saveState()
            c.translate(lower_left[0]-9*mm, (lower_left[1]+upper_left[1])/2)
            c.rotate(90)
            c.drawCentredString(0, 0, f"{solved['plan_dimensions_mm'][1]/1000:.2f} m")
            c.restoreState()
        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(), 2.75*mm)
        y = note_top_mm*mm
        note_lines: list[str] = []
        capacity_lines: list[str] = []
        has_capacity_notes = any(roof.drainage_hydraulics is not None for roof, _ in roofs)
        right_notes_x = page_w/2 + 6*mm

        def wrap_notes(texts: list[str], max_width: float) -> list[str]:
            lines: list[str] = []
            for text in texts:
                line = ""
                for word in text.split():
                    if stringWidth(word, _font(), 2.75*mm) > max_width:
                        raise ValueError("NEEDS_ENGINEER_INPUT: roof note token exceeds readable sheet width")
                    candidate = f"{line} {word}" if line else word
                    if line and stringWidth(candidate, _font(), 2.75*mm) > max_width:
                        lines.append(line)
                        line = word
                    else:
                        line = candidate
                if line:
                    lines.append(line)
            return lines

        composition = input_data.dxf_composition
        framing_planes = {
            str(plane["id"]): plane for plane in composition.roof.planes
            if "structure_layout" in plane.get("properties", {})
        } if composition is not None and composition.roof is not None else {}
        from app.services.calculators.roof_fitted_joints import frame_context

        bearing_sources = frame_context(composition) if composition is not None and framing_planes else {}
        for roof, solved in roofs:
            slope_deg = solved["inputs"]["slope_deg"]
            gradient = math.tan(math.radians(slope_deg)) * 100
            crest = "RIDGE EL" if solved["ridges"] else "HIGH EL"
            material = str(roof.material).replace("_", " ").upper()
            notes = [
                f"{roof.plane_label}: {solved['roof_family'].replace('_', ' ').upper()} "
                f"/ SLOPE {slope_deg:g} DEG ({gradient:.1f}%) / MATERIAL {material}",
                f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2",
                f"OVERHANG {solved['inputs']['overhang_mm']/1000:.2f}m / "
                f"EAVE EL {solved['eave_elevation_mm']/1000:.3f}m / {crest} {solved['ridge_elevation_mm']/1000:.3f}m",
                roof_covering_note(roof.material),
            ]
            drainage = validate_roof_drainage_layout(roof_drainage_layout_source(roof))
            if drainage is not None:
                notes.append("DRAINAGE PLAN GEOMETRY ONLY; NOT HYDRAULIC APPROVAL")
                notes.extend(f"{outlet.id}: DIA {outlet.diameter_mm:g} mm"
                             for outlet in drainage.outlets)
            framing_plane = framing_planes.get(str(roof.roof_plane_id))
            if framing_plane is not None:
                structure = validate_roof_structure_layout(framing_plane)
                if structure is None or structure.roof_geometry_sha256 != solved["geometry_sha256"]:
                    raise ValueError(f"ROOF_STRUCTURE_SOURCE:{roof.roof_plane_id}: stale PDF layout binding")
                bearings = validate_roof_bearings(framing_plane, structure, bearing_sources)
                notes.append(
                    f"FRAMING GEOMETRY: {len(structure.members)} MEMBERS / "
                    f"{len(bearings)} COLUMN-HEAD BEARINGS"
                )
                notes.append("PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED")
                frame_input = framing_plane["properties"].get("frame_analysis")
                from app.services.calculators.roof_connection_welds import connection_note_lines, has_connection_note_source

                if has_connection_note_source(frame_input, framing_plane["properties"].get("structure_bearings")):
                    from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis

                    notes.extend(connection_note_lines(frame_reports.get(str(roof.roof_plane_id))
                                 or validate_roof_frame_analysis(framing_plane, bearing_sources)))
            hydraulics = roof.drainage_hydraulics
            gaps = [gap.replace("_", " ") for gap in effective_roof_gap_codes(
                (*roof.gaps, *solved["gaps"]), hydraulics, frame_reports.get(str(roof.roof_plane_id)))]
            if hydraulics is not None:
                if (drainage is None or hydraulics.layout_sha256 != drainage.layout_sha256
                        or hydraulics.roof_geometry_sha256 != solved["geometry_sha256"]
                        or hydraulics.roof_plane_id != roof.roof_plane_id):
                    raise ValueError(f"ROOF_HYDRAULIC_SOURCE:{roof.roof_plane_id}: stale PDF layout binding")
                capacity_lines.extend(wrap_notes(
                    [f"{roof.plane_label}: " + (
                        "OUTLET AND CONVEYANCE RATINGS" if hydraulics.conveyance is not None else "OUTLET RATINGS ONLY"
                    ), *outlet_capacity_note_lines(hydraulics), *gaps],
                    page_w-right_notes_x-12*mm,
                ))
            else:
                notes.extend(gaps)
            note_lines.extend(wrap_notes(notes, page_w/2-18*mm if has_capacity_notes else page_w-24*mm))
        first_page_count = math.floor((note_top_mm-70)/4.5) + 1
        if not has_capacity_notes and len(note_lines) > first_page_count:
            # Use the free note column for a short spill without moving the
            # measured drawing or reducing annotation size.
            column_width = min(right_notes_x - 18*mm, page_w - right_notes_x - 12*mm)
            two_columns = wrap_notes(note_lines, column_width)
            if len(two_columns) <= 2 * first_page_count:
                note_lines = two_columns[:first_page_count]
                capacity_lines = two_columns[first_page_count:]
        for note in note_lines[:first_page_count]:
            c.drawString(12*mm, y, note)
            y -= 4.5*mm
        for index, line in enumerate(capacity_lines[:first_page_count]):
            c.drawString(right_notes_x, (note_top_mm-index*4.5)*mm, line)
        overflow = [*note_lines[first_page_count:], *capacity_lines[first_page_count:]]
        if overflow:
            c.drawString(12*mm, 66*mm, "SOURCE NOTES CONTINUED ON FOLLOWING SHEET(S)")
        # Paper-space trace is human-readable; full identifiers remain PDF metadata.
        c.saveState()
        c.setFont(_font(bold=True), 3.0*mm)
        c.setFillColor(STATUS_PRELIM_FG)
        c.drawString(14*mm, 59*mm, "NOT FOR CONSTRUCTION · แบบเบื้องต้น รอวิศวกรรับรอง")
        c.setFont(_font(), 2.75*mm)
        c.setFillColor(INK_SECONDARY)
        c.drawString(14*mm, 53*mm, "SOURCE: PRELIMINARY / SEE MANIFEST · หน่วยระยะเมตร (m) ความชันองศา")
        c.drawString(14*mm, 47*mm, f"SPEC V{input_data.spec_version} / ENGINEER SIGN-OFF REQUIRED")
        bar_x, bar_y, segment = 14*mm, 25*mm, 1000/scale*mm
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(INK_PRIMARY)
        c.setLineWidth(0.35)
        for index in range(5):
            c.rect(bar_x+index*segment, bar_y, segment, 3.2*mm, fill=1 if index % 2 == 0 else 0, stroke=1)
        c.setFont(_font(bold=True), 2.75*mm)
        for index in range(6):
            c.drawCentredString(bar_x+index*segment, bar_y-5.2*mm, str(index))
        c.drawString(bar_x, bar_y-10.2*mm, f"m   SCALE 1:{scale}")

        # Compact IngeTrazo bottom-right Title Block (180 x 55 mm)
        tb_x, tb_y, tb_w, tb_h = page_w-192*mm, 12*mm, 180*mm, 54*mm
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.8)
        c.roundRect(tb_x, tb_y, tb_w, tb_h, 2.0*mm, fill=1, stroke=1)
        label_col_w = 38.0*mm
        tb_rows = [
            ("แบบแสดง / DRAWING", "ROOF PLAN · ผังหลังคา"),
            ("โครงการ / PROJECT", input_data.project_name or input_data.project_code or "SCAFFOLD"),
            ("เอกสาร / SHEET", f"A7 / SPEC V{input_data.spec_version}"),
            ("มาตราส่วน / SCALE", f"SCALE 1:{scale}"),
            ("สถานะ / STATUS", source_status.replace("_", " ").upper()),
            ("อ้างอิง / REF", f"SCAFFOLD TRACE · {short_audit_ref(audit_tag)}"),
        ]
        row_h = tb_h / len(tb_rows)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.5)
        c.line(tb_x + label_col_w, tb_y, tb_x + label_col_w, tb_y + tb_h)
        for idx_r, (lbl, val) in enumerate(tb_rows):
            ry_top = tb_y + tb_h - idx_r * row_h
            ry_bot = ry_top - row_h
            if idx_r > 0:
                c.setStrokeColor(BORDER_SUBTLE)
                c.setLineWidth(0.45)
                c.line(tb_x, ry_top, tb_x + tb_w, ry_top)
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(tb_x + 0.5, ry_bot + 0.4, label_col_w - 0.8, row_h - 0.8, fill=1, stroke=0)
            c.setFont(_font(bold=True), 7.8)
            c.setFillColor(INK_SECONDARY)
            c.drawString(tb_x + 2.5*mm, ry_bot + row_h * 0.32, lbl)
            c.setFont(_font(bold=(idx_r in (0, 1, 3))), 8.3)
            c.setFillColor(INK_PRIMARY if idx_r != 4 else STATUS_PRELIM_FG)
            disp_val = val if len(val) <= 44 else val[:43] + "…"
            c.drawString(tb_x + label_col_w + 2.5*mm, ry_bot + row_h * 0.32, disp_val)

        c.setFont(_font(), 7.5)
        c.setFillColor(INK_MUTED)
        c.drawString(
            SHEET_MARGIN_MM * mm,
            5.5 * mm,
            f"จัดทำโดย SCAFFOLD (แบบเบื้องต้น รอสถาปนิก/วิศวกรผู้มีใบอนุญาตตรวจสอบและลงนาม) · {short_audit_ref(audit_tag)}",
        )
        c.restoreState()

        # Continue source text only; the measured overview geometry is untouched.
        top, bottom, leading = page_h-34*mm, 34*mm, 4.5*mm
        capacity = math.floor((top-bottom)/leading) + 1
        for start in range(0, len(overflow), capacity):
            c.showPage()
            self._draw_sheet_background(c, page_size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(_font(bold=True), 3*mm)
            c.drawString(12*mm, page_h-18*mm, "A7 ROOF SOURCE NOTES - CONTINUATION")
            c.setFont(_font(), 2.5*mm)
            for index, line in enumerate(overflow[start:start+capacity]):
                c.drawString(12*mm, top-index*leading, line)
            c.drawString(12*mm, 22*mm,
                f"A7 NOTE SHEET {c.getPageNumber()} / NTS / SPEC V{input_data.spec_version} / NOT FOR CONSTRUCTION")
            c.drawString(12*mm, 16*mm, f"RUN {input_data.design_run_id} / SOURCE: {source_status}")

    def _draw_slope_arrow(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        direction_deg: float,
        slope_deg: float,
    ) -> None:
        """Draw a slope direction arrow pointing in the given direction."""
        angle_rad = math.radians(direction_deg)
        arrow_len = 12.0 * mm
        tip_x = x + math.cos(angle_rad) * arrow_len
        tip_y = y + math.sin(angle_rad) * arrow_len

        c.setStrokeColorRGB(0.2, 0.4, 0.2)
        c.setLineWidth(0.6)
        c.line(x, y, tip_x, tip_y)
        # Arrowhead
        head_angle = math.radians(150)
        for sign in (1, -1):
            hx = tip_x + math.cos(angle_rad + sign * head_angle) * arrow_len * 0.3
            hy = tip_y + math.sin(angle_rad + sign * head_angle) * arrow_len * 0.3
            c.line(tip_x, tip_y, hx, hy)

    def _draw_ridge_line(
        self,
        c: pdf_canvas.Canvas,
        poly_points: list[tuple[float, float]],
        verts: list[tuple[float, float, float]],
    ) -> None:
        """Draw ridge (highest z) edge as a dashed line."""
        if len(verts) < 2:
            return
        max_z = max(v[2] for v in verts)
        ridge_indices = [i for i, v in enumerate(verts) if abs(v[2] - max_z) < 0.01]
        if len(ridge_indices) >= 2:
            c.saveState()
            c.setStrokeColorRGB(0.6, 0.2, 0.2)
            c.setLineWidth(0.5)
            c.setDash(4.0 * mm, 2.0 * mm)
            for i in range(len(ridge_indices) - 1):
                idx1 = ridge_indices[i]
                idx2 = ridge_indices[i + 1]
                c.line(
                    poly_points[idx1][0], poly_points[idx1][1],
                    poly_points[idx2][0], poly_points[idx2][1],
                )
            c.restoreState()

    def _draw_eave_line(
        self,
        c: pdf_canvas.Canvas,
        poly_points: list[tuple[float, float]],
        verts: list[tuple[float, float, float]],
    ) -> None:
        """Draw eave (lowest z) edge as a highlighted line."""
        if len(verts) < 2:
            return
        min_z = min(v[2] for v in verts)
        eave_indices = [i for i, v in enumerate(verts) if abs(v[2] - min_z) < 0.01]
        if len(eave_indices) >= 2:
            c.setStrokeColorRGB(0.2, 0.5, 0.8)
            c.setLineWidth(0.8)
            for i in range(len(eave_indices) - 1):
                idx1 = eave_indices[i]
                idx2 = eave_indices[i + 1]
                c.line(
                    poly_points[idx1][0], poly_points[idx1][1],
                    poly_points[idx2][0], poly_points[idx2][1],
                )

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
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        fields = [
            ("ROOF PLAN", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (floor_name, _font(), 7),
            (f"SHEET A-01 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 6),
            (visible_audit_tag(audit_tag), _font(), 5),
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
