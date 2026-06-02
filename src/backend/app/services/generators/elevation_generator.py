"""PDF Elevation Generator (A2) — building elevation views with wall faces and openings."""

from __future__ import annotations

import io
import logging
import math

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
    Opening,
    WallSegment,
    load_geometry,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

logger = logging.getLogger("scaffold.generators.elevation_pdf")

MM_PER_M = 1000.0
AZIMUTH_TOLERANCE_DEG = 15.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _compute_wall_azimuth(w: WallSegment) -> float:
    """Compute azimuth (degrees clockwise from north) of a wall segment.

    Azimuth 0 = north, 90 = east, 180 = south, 270 = west.
    The wall direction is from start to end. Exterior walls are drawn
    facing outward, so we offset by 90 degrees to get the outward face.
    """
    dx = w.end_x_m - w.start_x_m
    dy = w.end_y_m - w.start_y_m
    angle_rad = math.atan2(dx, dy)  # angle from north in rad (Y-up)
    azimuth = math.degrees(angle_rad)
    if azimuth < 0:
        azimuth += 360.0
    return azimuth


def _group_walls_by_azimuth(
    exterior_walls: list[WallSegment],
) -> list[tuple[str, float, list[WallSegment]]]:
    """Group exterior walls by azimuth direction.

    Returns list of (direction_label, avg_azimuth, walls) tuples.
    """
    if not exterior_walls:
        return []

    # Compute azimuth for each wall
    wall_azimuths: list[tuple[float, WallSegment]] = []
    for w in exterior_walls:
        az = _compute_wall_azimuth(w)
        wall_azimuths.append((az, w))

    # Sort by azimuth
    wall_azimuths.sort(key=lambda x: x[0])

    groups: list[list[WallSegment]] = []
    group_azimuths: list[list[float]] = []

    for az, w in wall_azimuths:
        placed = False
        for g_idx, g_az_list in enumerate(group_azimuths):
            avg_az = sum(g_az_list) / len(g_az_list)
            # Handle azimuth wrapping (0/360 boundary)
            diff = abs(az - avg_az)
            if diff > 180.0:
                diff = 360.0 - diff
            if diff <= AZIMUTH_TOLERANCE_DEG:
                groups[g_idx].append(w)
                g_az_list.append(az)
                placed = True
                break
        if not placed:
            groups.append([w])
            group_azimuths.append([az])

    # Assign direction labels
    result: list[tuple[str, float, list[WallSegment]]] = []
    for g_idx, wall_group in enumerate(groups):
        avg_az = sum(group_azimuths[g_idx]) / len(group_azimuths[g_idx])
        label = _azimuth_to_label(avg_az)
        result.append((label, avg_az, wall_group))

    return result


def _azimuth_to_label(azimuth: float) -> str:
    """Convert azimuth to compass direction label."""
    if azimuth < 22.5 or azimuth >= 337.5:
        return "North"
    if azimuth < 67.5:
        return "Northeast"
    if azimuth < 112.5:
        return "East"
    if azimuth < 157.5:
        return "Southeast"
    if azimuth < 202.5:
        return "South"
    if azimuth < 247.5:
        return "Southwest"
    if azimuth < 292.5:
        return "West"
    return "Northwest"


class ElevationGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing building elevations with wall faces and openings."""

    def document_code(self) -> str:
        return "A2"

    def document_name(self) -> str:
        return "Building Elevations"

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
        c.setTitle(f"Building Elevations - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        source_status = self._compute_source_status({
            "exterior_walls": len([w for w in geo.walls if w.is_exterior]) > 0,
            "floors": len(geo.floors) > 0,
            "openings": len(geo.openings) > 0,
        }, geo=geo)

        exterior_walls = [w for w in geo.walls if w.is_exterior]
        if not exterior_walls:
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
            )
        else:
            groups = _group_walls_by_azimuth(exterior_walls)
            for idx, (direction_label, avg_azimuth, wall_group) in enumerate(groups):
                if idx > 0:
                    c.showPage()
                self._draw_elevation_view(
                    c=c,
                    page_size=page_size,
                    input_data=input_data,
                    audit_tag=audit_tag,
                    is_prelim=is_prelim,
                    source_status=source_status,
                    geo=geo,
                    direction_label=direction_label,
                    walls=wall_group,
                    sheet_index=idx + 1,
                    sheet_count=len(groups),
                )

        c.save()
        buf.seek(0)
        content = buf.getvalue()
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "elevation_view_count": len(groups) if exterior_walls else 0,
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "source_status": source_status,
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
        c.setFont(_font(), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No elevation data available")
        c.setFont(_font(), 7)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(
            SHEET_MARGIN_MM * mm, 12.0 * mm,
            "Units: dimensions in mm, elevations in m.",
        )
        self._draw_title_block(
            c, page_size, input_data, audit_tag, "NO ELEVATION",
            1, 1, source_status=source_status,
        )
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
        c.drawCentredString(0.0, 0.0, text)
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
            fill=0, stroke=1,
        )

    def _draw_elevation_view(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        direction_label: str,
        walls: list[WallSegment],
        sheet_index: int,
        sheet_count: int,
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

        # Determine vertical extent from floors
        max_z = 0.0
        min_z = 0.0
        for fl in geo.floors:
            top_m = fl.z_top_mm / MM_PER_M
            bot_m = (fl.z_top_mm - fl.slab_thickness_mm) / MM_PER_M
            if top_m > max_z:
                max_z = top_m
            if bot_m < min_z:
                min_z = bot_m
        # Add roof ridge if available
        for rp in geo.roof_planes:
            if rp.ridge_elevation_m > max_z:
                max_z = rp.ridge_elevation_m + 1.0
        max_z = max(max_z, 10.0)
        total_h_m = max_z - min_z

        # Determine horizontal extent from walls in this group
        if walls:
            min_x = min(min(w.start_x_m, w.end_x_m) for w in walls)
            max_x = max(max(w.start_x_m, w.end_x_m) for w in walls)
        else:
            min_x = 0.0
            max_x = 10.0
        if max_x - min_x < 1.0:
            max_x = min_x + 10.0
        total_w_m = max_x - min_x

        # Project walls onto a common 2D viewing plane
        # For each group, render walls as rectangles in elevation view
        # We'll position walls side-by-side along the drawing width
        origin_x = draw_left + max(0.0, (draw_w - total_w_m * MM_PER_M / scale * mm) / 2.0)
        origin_y = draw_bottom + max(0.0, (draw_h - total_h_m * MM_PER_M / scale * mm) / 2.0)

        # Draw each wall face
        for w in walls:
            self._draw_wall_elevation(
                c, origin_x, origin_y, scale, w, min_x, min_z,
                total_w_m, total_h_m,
            )

        # Draw openings within the walls
        for op in geo.openings:
            self._draw_opening_elevation(
                c, origin_x, origin_y, scale, op, walls, geo,
                min_x, min_z, total_w_m, total_h_m,
            )

        # Draw roof profile in background
        for rp in geo.roof_planes:
            if rp.boundary_vertices:
                verts = rp.boundary_vertices
                c.setStrokeColorRGB(0.4, 0.1, 0.1)
                c.setLineWidth(0.8)
                for i in range(len(verts) - 1):
                    v1, v2 = verts[i], verts[i + 1]
                    px1 = origin_x + ((v1[0] - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
                    py1 = origin_y + ((v1[2] - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
                    px2 = origin_y + ((v2[0] - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
                    py2 = origin_y + ((v2[2] - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
                    c.line(px1, py1, px2, py2)

        # Floor level markers
        for fl in geo.floors:
            z_m = fl.z_top_mm / MM_PER_M
            y_pos = origin_y + ((z_m - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
            c.setFont(_font(), 7)
            c.setFillColorRGB(0.0, 0.3, 0.6)
            label = f"FFL {fl.name} +{z_m:.2f}m"
            c.drawString(draw_left + 5.0 * mm, y_pos - 2.0 * mm, label)
            # Marker line
            c.setStrokeColorRGB(0.0, 0.3, 0.6)
            c.setLineWidth(0.3)
            c.line(draw_left + 60.0 * mm, y_pos, draw_left + 70.0 * mm, y_pos)

        # Grid line references
        for grid in geo.structural_grids:
            pos_m = grid.position_m
            if pos_m < min_x - 1.0 or pos_m > max_x + 1.0:
                continue
            x_pos = origin_x + ((pos_m - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
            if 0 < x_pos < draw_right:
                c.setStrokeColorRGB(0.5, 0.5, 0.5)
                c.setLineWidth(0.2)
                c.setDash(3, 3)  # dashed
                c.line(x_pos, draw_bottom, x_pos, draw_top)
                c.setDash()  # solid
                c.setFont(_font(), 6)
                c.setFillColorRGB(0.5, 0.5, 0.5)
                c.drawString(x_pos - 4.0 * mm, draw_bottom - 8.0 * mm, grid.axis_label)

        # Title block
        self._draw_title_block(
            c, page_size, input_data, audit_tag,
            f"{direction_label} ELEVATION", sheet_index, sheet_count,
            source_status=source_status,
        )

        # Info text
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            f"Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            f"All dimensions in mm unless noted. Scale 1:{scale}.",
        )

        # Watermarks
        self._draw_source_status_watermark(c, page_size, source_status)
        if is_prelim:
            c.saveState()
            c.setFont(_font(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY — NOT FOR CONSTRUCTION")
            c.restoreState()

    def _draw_wall_elevation(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        scale: int,
        w: WallSegment,
        min_x: float,
        min_z: float,
        total_w_m: float,
        total_h_m: float,
    ) -> None:
        """Draw a single wall face as a rectangle in the elevation view."""
        if total_w_m <= 0 or total_h_m <= 0:
            return

        w_left = min(w.start_x_m, w.end_x_m)
        w_right = max(w.start_x_m, w.end_x_m)
        w_width = w_right - w_left
        if w_width < 0.01:
            w_width = 0.15  # Minimum visible width

        x_pdf = origin_x + ((w_left - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
        w_pdf = (w_width / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
        h_pdf = (w.height_m / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
        y_pdf = origin_y + ((0.0 - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm

        # Wall fill
        c.setFillColorRGB(0.85, 0.82, 0.78)
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.5)
        c.rect(x_pdf, y_pdf, w_pdf, h_pdf, fill=1, stroke=1)

        # Wall type label
        mid_x = x_pdf + w_pdf / 2.0
        mid_y = y_pdf + h_pdf / 2.0
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(mid_x, mid_y, str(getattr(w, "wall_type_code", "wall")))

    def _draw_opening_elevation(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        scale: int,
        op: Opening,
        walls: list[WallSegment],
        geo: GeometryData,
        min_x: float,
        min_z: float,
        total_w_m: float,
        total_h_m: float,
    ) -> None:
        """Draw an opening (door/window) as a rectangle within a wall face."""
        if total_w_m <= 0 or total_h_m <= 0:
            return

        # Use position_along_wall_m to place opening within the first matching wall
        if not walls:
            return
        # Place opening at approximate position
        op_x = min_x + 1.0 + (safe_float(op.position_along_wall_m, 1.0) / total_w_m) * (total_w_m - 2.0)
        op_w = safe_float(op.width_m, 0.9)
        op_h = safe_float(op.height_m, 2.1)
        op_sill = safe_float(op.sill_height_m, 0.0)

        x_pdf = origin_x + ((op_x - min_x) / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
        w_pdf = (op_w / total_w_m) * (total_w_m * MM_PER_M / scale) * mm
        h_pdf = (op_h / total_h_m) * (total_h_m * MM_PER_M / scale) * mm
        y_pdf = origin_y + ((op_sill - min_z) / total_h_m) * (total_h_m * MM_PER_M / scale) * mm

        c.setFillColorRGB(0.9, 0.95, 1.0)  # Light blue for openings
        c.setStrokeColorRGB(0.2, 0.4, 0.6)
        c.setLineWidth(0.6)
        c.rect(x_pdf, y_pdf, w_pdf, h_pdf, fill=1, stroke=1)

        # Opening type label
        c.setFont(_font(), 5)
        c.setFillColorRGB(0.2, 0.4, 0.6)
        label = "D" if op.opening_type == "door" else "W"
        c.drawCentredString(x_pdf + w_pdf / 2.0, y_pdf + h_pdf / 2.0, label)

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        view_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
    ) -> None:
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        for offset_mm in (18.0, 32.0, 46.0, 60.0):
            y = tb_y + offset_mm * mm
            c.line(tb_x, y, tb_x + tb_w, y)

        fields = [
            ("BUILDING ELEVATIONS", _font(bold=True), 11),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (view_name, _font(), 7),
            (f"SHEET A-02 ({sheet_index}/{sheet_count}) / DOC {self.document_code()}", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 5),
            (audit_tag, _font(), 5),
        ]
        for idx, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (10.0 + idx * 10.5) * mm, str(text))
