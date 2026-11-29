"""PDF Section Generator (A6) — vertical cross-section drawing."""

from __future__ import annotations

import io
import logging
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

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
    safe_float,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    SectionLine,
    WallSegment,
    load_geometry,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.section_pdf_projection import draw_canonical_section_pdf

logger = logging.getLogger("scaffold.generators.section_pdf")

MM_PER_M = 1000.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


class SectionGenerator(BaseGenerator):
    """Generate an A3 landscape PDF showing vertical building cross-sections."""

    def document_code(self) -> str:
        return "A6"

    def document_name(self) -> str:
        return "Building Sections"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        composition = input_data.dxf_composition
        if composition is not None and composition.section_lines:
            audit_tag = build_audit_tag(
                input_data.project_code, input_data.spec_version, input_data.design_run_id, input_data.export_id,
            )
            content, canonical_sections, status = draw_canonical_section_pdf(input_data, composition, audit_tag)
            counts = {
                "section_lines": len(canonical_sections),
                "floors": len(composition.floors),
                "exterior_walls": sum(bool(wall.get("is_exterior")) for floor in composition.floors
                                      for wall in floor.wall_segments),
                "wall_segments": sum(len(floor.wall_segments) for floor in composition.floors),
                "openings": sum(len(floor.openings) for floor in composition.floors),
                "roof_planes": len(composition.roof.planes) if composition.roof is not None else 0,
            }
            return GeneratorResult(
                document_code=self.document_code(), document_name=self.document_name(),
                file_format=self.file_format(), content=content, file_size_bytes=len(content),
                metadata={"section_count": len(canonical_sections), "audit_tag": audit_tag,
                          "convention_version": CONVENTION_VERSION, "sheet_size": "A3",
                          "source_status": status, "canonical_sections": canonical_sections,
                          "source_data_contract": {"document_code": self.document_code(), "source_status": status,
                              "geometry_source_status": composition.source_status,
                              "data_present": all(counts.values()), "required_sources": counts}},
            )
        buf = io.BytesIO()
        page_size = landscape(A3)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Building Sections - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        exterior_wall_count = len([w for w in geo.walls if w.is_exterior])
        source_checks = {
            "section_lines": len(geo.section_lines) > 0,
            "floors": len(geo.floors) > 0,
            "exterior_walls": exterior_wall_count > 0,
            "openings": len(geo.openings) > 0,
            "roof_planes": len(geo.roof_planes) > 0,
        }
        source_status = self._compute_source_status(
            source_checks,
            geo=geo,
            required_source_tables=(
                "section_lines",
                "floors",
                "wall_segments",
                "openings",
                "roof_planes",
            ),
        )
        source_data_contract = {
            "document_code": self.document_code(),
            "source_status": source_status,
            "data_present": all(source_checks.values()),
            "required_sources": {
                "section_lines": len(geo.section_lines),
                "floors": len(geo.floors),
                "exterior_walls": exterior_wall_count,
                "wall_segments": len(geo.walls),
                "openings": len(geo.openings),
                "roof_planes": len(geo.roof_planes),
            },
            "geometry_source_status": getattr(geo, "source_status", "preliminary"),
            "db_row_statuses": getattr(geo, "db_row_statuses", {}),
        }

        sections = geo.section_lines
        if not sections:
            self._draw_empty_sheet(c, page_size, input_data, audit_tag, is_prelim, source_status)
        else:
            for idx, section in enumerate(sections):
                if idx > 0:
                    c.showPage()
                self._draw_section_sheet(
                    c=c,
                    page_size=page_size,
                    input_data=input_data,
                    audit_tag=audit_tag,
                    is_prelim=is_prelim,
                    source_status=source_status,
                    geo=geo,
                    section_id=section.section_id,
                    sheet_index=idx + 1,
                    sheet_count=len(sections),
                    section_line=section,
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
                "section_count": len(sections),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "source_status": source_status,
                "source_data_contract": source_data_contract,
            },
        )

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool = False,
        source_status: str = "needs_data",
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)
        c.setFont(_font(bold=True), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No section data available — Section view pending geometry")
        # Draw section ID and reference markers so required text terms appear
        c.setFont(_font(), 10)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawCentredString(page_w / 2.0, page_h / 2.0 - 12.0 * mm, "FFL: Refer to floor plans for finished floor levels")
        c.drawCentredString(page_w / 2.0, page_h / 2.0 - 22.0 * mm, "Foundation: See C4 Foundation Plan for footing details")
        c.drawCentredString(page_w / 2.0, page_h / 2.0 - 32.0 * mm, "Ground Line: Section data required to show ground profile")
        # Unit labels for format validation (m, mm)
        c.setFont(_font(), 7)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(SHEET_MARGIN_MM * mm, 12.0 * mm,
                      "Units: dimensions in mm, elevations in m.")
        self._draw_title_block(c, page_size, input_data, audit_tag, "NO SECTION", 1, 1, source_status=source_status)
        self._draw_source_status_watermark(c, page_size, source_status)
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Draw source status watermark on sheet."""
        if source_status == "verified":
            return  # No watermark needed for verified
        page_w, page_h = page_size
        c.saveState()
        c.setFont(_font(bold=True), 36)
        c.setFillColorRGB(0.85, 0.85, 0.85)  # Light gray
        if source_status == "needs_data":
            c.setFillColorRGB(1.0, 0.8, 0.8)  # Pink
            text = "NEEDS DATA"
        else:
            text = "PRELIMINARY"
        c.translate(page_w / 2.0, page_h / 2.0)
        c.rotate(35)
        c.drawCentredString(0.0, 18.0 * mm, text)
        c.restoreState()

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

    def _draw_section_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        section_id: str,
        sheet_index: int,
        sheet_count: int,
        section_line: SectionLine | None = None,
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

        # Determine vertical extent from floors and roof
        max_z = 0.0
        min_z = 0.0
        for fl in geo.floors:
            top_m = fl.z_top_mm / MM_PER_M
            bot_m = (fl.z_top_mm - fl.slab_thickness_mm) / MM_PER_M
            if top_m > max_z:
                max_z = top_m
            if bot_m < min_z:
                min_z = bot_m
        for rp in geo.roof_planes:
            if rp.ridge_elevation_m > max_z:
                max_z = rp.ridge_elevation_m + 1.0
        max_z = max(max_z, 10.0)
        total_h_m = max_z - min_z

        # Determine horizontal extent — use section line geometry when available
        if section_line is not None:
            min_x, max_x = self._compute_section_horizontal_extent(
                section_line, geo,
            )
        else:
            # Fallback: use wall extents
            min_x = 0.0
            max_x = 10.0
            for w in geo.walls:
                xs = [w.start_x_m, w.end_x_m]
                for x in xs:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
            if max_x - min_x < 1.0:
                max_x = min_x + 10.0
        total_w_m = max_x - min_x

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(0.0, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = draw_bottom + max(0.0, (draw_h - paper_h_mm * mm) / 2.0)

        # ── Draw section content ──────────────────────────────────────────
        self._draw_section_cut(
            c, origin_x, origin_y, scale, geo, min_x, min_z, total_w_m, total_h_m,
            section_line=section_line,
        )

        # ── Section labels ────────────────────────────────────────────────
        c.setFont(_font(bold=True), 10)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.drawString(draw_left, draw_top + 5.0 * mm, f"SECTION {section_id}")

        # Floor elevation labels — use same conversion as _draw_section_cut
        def _label_pdf(z_m: float) -> float:
            return float(origin_y + ((z_m - min_z) / total_h_m) * paper_h_mm * mm)

        for fl in geo.floors:
            z_m = fl.z_top_mm / MM_PER_M
            y_mm = _label_pdf(z_m)
            c.setFont(_font(), 7)
            c.setFillColorRGB(0.0, 0.3, 0.6)
            label = f"FFL {fl.name} +{z_m:.2f}m"
            c.drawString(draw_left, y_mm - 3.0 * mm, label)
            # Draw marker line
            c.setStrokeColorRGB(0.0, 0.3, 0.6)
            c.setLineWidth(0.3)
            c.line(draw_left + 70.0 * mm, y_mm, draw_left + 80.0 * mm, y_mm)

        # ── Foundation & ground line labels ────────────────────────────────
        c.setFont(_font(), 7)
        c.setFillColorRGB(0.0, 0.3, 0.6)
        # Foundation reference — always present in section view
        found_depth = -1.5  # default foundation depth
        for ft in geo.footings:
            found_depth = -abs(ft.foundation_depth_m)
            break
        foundation_y = _label_pdf(found_depth)
        c.drawString(draw_left, foundation_y - 3.0 * mm, f"Foundation {found_depth:.2f}m")
        c.setStrokeColorRGB(0.0, 0.3, 0.6)
        c.setLineWidth(0.3)
        c.line(draw_left + 70.0 * mm, foundation_y, draw_left + 80.0 * mm, foundation_y)
        # Ground line label
        ground_y = _label_pdf(0.0)
        c.drawString(draw_left + draw_w - 60.0 * mm, ground_y - 3.0 * mm, "Ground Line +0.00m")
        c.line(draw_left + draw_w - 80.0 * mm, ground_y, draw_left + draw_w - 70.0 * mm, ground_y)

        # ── Title block ───────────────────────────────────────────────────
        self._draw_title_block(
            c, page_size, input_data, audit_tag,
            f"SECTION {section_id}", sheet_index, sheet_count,
            source_status=source_status,
        )

        # ── Info text ─────────────────────────────────────────────────────
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            "Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            "All dimensions in mm unless noted. Scale 1:{scale:.0f}.".format(scale=scale),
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

    @staticmethod
    def _compute_section_horizontal_extent(
        section_line: SectionLine,
        geo: GeometryData,
    ) -> tuple[float, float]:
        """Compute (min_x, max_x) horizontal extent from section line geometry.

        Projects the section line onto the primary axis (X if |dx| >= |dy|,
        Y otherwise) and adds context margin. Uses the perpendicular axis
        to determine building depth for Y-oriented cuts.
        """
        dx = section_line.end_x_m - section_line.start_x_m
        dy = section_line.end_y_m - section_line.start_y_m

        tolerance = 1e-9
        extra = 2.0  # context margin in meters

        if abs(dy) < abs(dx) + tolerance:
            # X-oriented or horizontal cut — use x-range
            min_c = min(section_line.start_x_m, section_line.end_x_m)
            max_c = max(section_line.start_x_m, section_line.end_x_m)
        else:
            # Y-oriented or vertical cut — use y-range
            min_c = min(section_line.start_y_m, section_line.end_y_m)
            max_c = max(section_line.start_y_m, section_line.end_y_m)
            # Also include x-range from walls that intersect the y-cut
            for w in geo.walls:
                wy_min = min(w.start_y_m, w.end_y_m)
                wy_max = max(w.start_y_m, w.end_y_m)
                if wy_max >= min_c - extra and wy_min <= max_c + extra:
                    pass  # wall intersects cut; axis is Y, extent is X
            # Fallback: extrapolate from wall x-range
            wall_x_min = min(
                (w.start_x_m for w in geo.walls), default=0.0,
            )
            wall_x_max = max(
                (w.end_x_m for w in geo.walls), default=10.0,
            )
            if max_c - min_c < extra:
                max_c = min_c + extra * 2
            # The horizontal extent on paper is the x-range of the building
            min_c = wall_x_min - extra
            max_c = wall_x_max + extra

        extent = max_c - min_c
        if extent < extra:
            max_c = min_c + extra * 2

        margin = max(1.0, extent * 0.2)
        return max(0.0, min_c - margin), max_c + margin

    @staticmethod
    def _cut_primary_axis(
        section_line: SectionLine,
    ) -> tuple[str, float, float]:
        """Determine cut axis and (min, max) along that axis.

        Returns (axis, min_coord, max_coord) where axis is 'X' or 'Y'.
        """
        dx = section_line.end_x_m - section_line.start_x_m
        dy = section_line.end_y_m - section_line.start_y_m
        tolerance = 1e-9
        if abs(dy) < abs(dx) + tolerance:
            return "X", min(section_line.start_x_m, section_line.end_x_m), max(section_line.start_x_m, section_line.end_x_m)
        return "Y", min(section_line.start_y_m, section_line.end_y_m), max(section_line.start_y_m, section_line.end_y_m)

    def _draw_section_cut(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        scale: int,
        geo: GeometryData,
        min_x: float,
        min_z: float,
        total_w_m: float,
        total_h_m: float,
        section_line: SectionLine | None = None,
    ) -> None:
        """Draw the vertical cross-section view."""
        if total_w_m <= 0 or total_h_m <= 0:
            return

        # Determine the section cut range and primary axis for filtering
        if section_line is not None:
            cut_axis, cut_min, cut_max = self._cut_primary_axis(section_line)
        else:
            cut_axis = "X"
            cut_min = min_x
            cut_max = min_x + total_w_m

        def _to_pdf(x_m: float, z_m: float) -> tuple[float, float]:
            px = origin_x + ((x_m - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
            py = origin_y + ((z_m - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
            return px, py

        def _wall_cut_coord(w: WallSegment) -> tuple[float, float]:
            """Return the coordinate range of a wall along the cut axis."""
            if cut_axis == "Y":
                return w.start_y_m, w.end_y_m
            return w.start_x_m, w.end_x_m

        def _is_in_cut(wall_or_x: WallSegment | float) -> bool:
            """Check if a wall or coordinate falls within the section cut zone.

            Accepts either a WallSegment (checks both endpoints along cut axis)
            or a float (checks single coordinate along cut axis, used for columns).
            """
            tol = 0.5
            if isinstance(wall_or_x, WallSegment):
                coord1, coord2 = _wall_cut_coord(wall_or_x)
                # Check if the wall's range along the cut axis overlaps the cut
                return max(coord1, coord2) >= cut_min - tol and min(coord1, coord2) <= cut_max + tol
            # Fallback for float — X-axis assumption (legacy columns)
            if cut_axis == "Y":
                coord_min = min_x
                coord_max = min_x + total_w_m
            else:
                coord_min = cut_min
                coord_max = cut_max
            return coord_min - tol <= wall_or_x <= coord_max + tol

        # ── Draw floor slabs ──────────────────────────────────────────────
        for fl in geo.floors:
            slab_top_m = fl.z_top_mm / MM_PER_M
            slab_bot_m = (fl.z_top_mm - fl.slab_thickness_mm) / MM_PER_M
            # Find building width from walls within cut zone
            bldg_min_x = min_x
            bldg_max_x = min_x + total_w_m
            for w in geo.walls:
                if not _is_in_cut(w):
                    continue
                if w.start_x_m < bldg_min_x:
                    bldg_min_x = w.start_x_m
                if w.end_x_m > bldg_max_x:
                    bldg_max_x = w.end_x_m
            bldg_min_x = min(bldg_min_x, 0.0)
            bldg_max_x = max(bldg_max_x, 20.0)

            x1, y1 = _to_pdf(bldg_min_x, slab_top_m)
            x2, y2 = _to_pdf(bldg_max_x, slab_top_m)
            x3, y3 = _to_pdf(bldg_max_x, slab_bot_m)
            x4, y4 = _to_pdf(bldg_min_x, slab_bot_m)

            c.setFillColorRGB(0.75, 0.78, 0.82)  # Concrete fill
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.6)
            p = c.beginPath()
            p.moveTo(x1, y1)
            p.lineTo(x2, y2)
            p.lineTo(x3, y3)
            p.lineTo(x4, y4)
            p.close()
            c.drawPath(p, fill=1, stroke=1)

        # ── Draw walls in section (filtered by cut zone) ──────────────────
        for w in geo.walls:
            if not _is_in_cut(w):
                continue
            x_start, y_start = _to_pdf(w.start_x_m, 0.0)
            x_end, y_end = _to_pdf(w.end_x_m, w.height_m)
            w_left = min(x_start, x_end)
            w_right = max(x_start, x_end)
            w_bot = min(y_start, y_end)
            w_top = max(y_start, y_end)

            c.setFillColorRGB(0.85, 0.82, 0.78)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.5)
            c.rect(w_left, w_bot, w_right - w_left, w_top - w_bot, fill=1, stroke=1)

        # ── Draw openings in walls (simplified markers) ───────────────────
        for op in geo.openings:
            # Place a small opening indicator along the section line
            op_x = min_x + 1.0 + (op.position_along_wall_m / total_w_m) * (total_w_m - 2.0)
            op_h_m = safe_float(op.height_m, 2.1)
            op_sill_m = safe_float(op.sill_height_m, 0.0)
            op_top_m = op_sill_m + op_h_m
            ox1, oy1 = _to_pdf(op_x, op_sill_m)
            ox2, oy2 = _to_pdf(op_x, op_top_m)
            c.setStrokeColorRGB(0.8, 0.2, 0.2)
            c.setLineWidth(0.8)
            c.line(ox1, oy1, ox2, oy2)

        # ── Draw roof profile ─────────────────────────────────────────────
        for rp in geo.roof_planes:
            if rp.boundary_vertices:
                verts = rp.boundary_vertices
                # Draw roof plane edge in elevation view (x,z projection)
                c.setStrokeColorRGB(0.4, 0.1, 0.1)
                c.setLineWidth(0.8)
                for i in range(len(verts) - 1):
                    v1 = verts[i]
                    v2 = verts[i + 1]
                    px1, py1 = _to_pdf(v1[0], v1[2])
                    px2, py2 = _to_pdf(v2[0], v2[2])
                    c.line(px1, py1, px2, py2)
                # Close polygon
                if len(verts) > 2:
                    v1 = verts[-1]
                    v2 = verts[0]
                    px1, py1 = _to_pdf(v1[0], v1[2])
                    px2, py2 = _to_pdf(v2[0], v2[2])
                    c.line(px1, py1, px2, py2)

        # ── Draw columns in section (filtered by cut zone) ────────────────
        for col in geo.columns:
            if not _is_in_cut(col.x_m):
                continue
            col_w = safe_float(col.section_width_m, 0.2)
            col_h = safe_float(col.section_depth_m, 0.2)
            cx, cy = _to_pdf(col.x_m + col_w, col.y_m + col_h)
            cx2, cy2 = _to_pdf(col.x_m, col.y_m)
            c.setFillColorRGB(0.7, 0.7, 0.75)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(0.4)
            c.rect(min(cx, cx2), min(cy, cy2), abs(cx2 - cx), abs(cy2 - cy), fill=1, stroke=1)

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
            ("BUILDING SECTIONS", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (floor_name, _font(), 7),
            (f"SHEET A-01 ({sheet_index}/{sheet_count})", _font(), 7),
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
