"""PDF floor-plan generator for convention-compliant drawing sheets."""

from __future__ import annotations

import io
import logging
import math
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.layout_engine import generate_layout
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    A3_LANDSCAPE_MM,
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    SCALE_BAR_LENGTH_MM,
    SCALE_BAR_MODEL_LENGTH_M,
    SCALE_BAR_SEGMENTS,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_SHEET_NO,
    TITLE_BLOCK_TITLE,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    coerce_uuid,
    extract_orientation,
    meters_to_snapped_mm,
    north_arrow_rotation_deg,
    safe_float,
    safe_int,
)

logger = logging.getLogger("scaffold.generators.floor_plan_pdf")

SCAFFOLD_ROOT = Path(__file__).resolve().parents[5]
THAI_FONT_NAME = "Sarabun"
THAI_FONT_BOLD_NAME = "Sarabun-Bold"
FALLBACK_FONT_NAME = "Helvetica"
FALLBACK_FONT_BOLD_NAME = "Helvetica-Bold"
THAI_FONT_CANDIDATES: tuple[Path, ...] = (
    SCAFFOLD_ROOT / "src" / "backend" / "app" / "assets" / "fonts" / "Sarabun-Regular.ttf",
    SCAFFOLD_ROOT / "src" / "backend" / "app" / "assets" / "fonts" / "THSarabunNew.ttf",
    Path("/usr/share/fonts/truetype/sarabun/Sarabun-Regular.ttf"),
    Path("/usr/share/fonts/truetype/thai/Sarabun-Regular.ttf"),
)
THAI_BOLD_FONT_CANDIDATES: tuple[Path, ...] = (
    SCAFFOLD_ROOT / "src" / "backend" / "app" / "assets" / "fonts" / "Sarabun-Bold.ttf",
    SCAFFOLD_ROOT / "src" / "backend" / "app" / "assets" / "fonts" / "THSarabunNew-Bold.ttf",
    Path("/usr/share/fonts/truetype/sarabun/Sarabun-Bold.ttf"),
    Path("/usr/share/fonts/truetype/thai/Sarabun-Bold.ttf"),
)


def _register_font_once(font_name: str, candidates: tuple[Path, ...]) -> str | None:
    """Register Sarabun if a packaged/system TTF exists; otherwise return None.

    v1.1 requires Thai-readable PDFs before GA. The current image does not yet
    bundle Sarabun, so this function is a real product hook: once the font asset
    is added to any candidate path, ReportLab will embed/use it automatically.
    Until then, Helvetica remains the explicit fallback and the gap stays tracked
    by `test_v1_1_sarabun_font_gap_is_tracked`.
    """
    if font_name in pdfmetrics.getRegisteredFontNames():
        return font_name
    for font_path in candidates:
        if not font_path.exists():
            continue
        try:
            pdfmetrics.registerFont(TTFont(font_name, str(font_path)))
            logger.info("registered_pdf_font", extra={"font": font_name, "path": str(font_path)})
            return font_name
        except Exception as exc:  # pragma: no cover - depends on external font file validity
            logger.warning(
                "failed_register_pdf_font",
                extra={"font": font_name, "path": str(font_path), "error": str(exc)},
            )
    return None


def _pdf_font_name(*, bold: bool = False) -> str:
    """Return Sarabun font when available, otherwise explicit Helvetica fallback."""
    if bold:
        return _register_font_once(THAI_FONT_BOLD_NAME, THAI_BOLD_FONT_CANDIDATES) or FALLBACK_FONT_BOLD_NAME
    return _register_font_once(THAI_FONT_NAME, THAI_FONT_CANDIDATES) or FALLBACK_FONT_NAME

# Room-type fill colours: muted architectural tones for white/light CAD sheets.
# Derived from the original dark-theme palette, lightened for print readability.
ROOM_COLORS: dict[str, tuple[float, float, float]] = {
    "living_room": (0.82, 0.87, 0.95),
    "dining": (0.82, 0.87, 0.95),
    "bedroom": (0.78, 0.84, 0.94),
    "master": (0.78, 0.84, 0.94),
    "kitchen": (0.94, 0.86, 0.80),
    "bathroom": (0.80, 0.92, 0.92),
    "study": (0.82, 0.87, 0.95),
    "roof": (0.90, 0.90, 0.93),
    "parking": (0.90, 0.90, 0.93),
    "stair": (0.92, 0.86, 0.82),
    "hallway": (0.90, 0.90, 0.93),
}
DEFAULT_ROOM_COLOR = (0.90, 0.90, 0.93)


class FloorPlanPDFGenerator(BaseGenerator):
    """Generate a vector PDF floor plan for review and evidence packets."""

    def document_code(self) -> str:
        return "FLR-PLAN-PDF"

    def document_name(self) -> str:
        return "Floor Plan PDF"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate a light A3 landscape drawing sheet per floor."""

        buf = io.BytesIO()
        page_size = landscape(A3)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        orientation = extract_orientation(input_data.spec_json)
        c.setTitle(f"{TITLE_BLOCK_TITLE} - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        floor_layouts = self._build_floor_layouts(input_data)
        if not floor_layouts:
            self._draw_empty_sheet(c, page_size, input_data, audit_tag, orientation)
        else:
            for index, floor_layout in enumerate(floor_layouts):
                if index > 0:
                    c.showPage()
                self._draw_floor_sheet(
                    c=c,
                    floor_layout=floor_layout,
                    page_size=page_size,
                    input_data=input_data,
                    audit_tag=audit_tag,
                    orientation=orientation,
                    is_prelim=self.is_preliminary(input_data.spec_json),
                    sheet_index=index + 1,
                    sheet_count=len(floor_layouts),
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
                "floor_count": len(floor_layouts),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_size_mm": A3_LANDSCAPE_MM,
                "scale": f"1:{DEFAULT_DRAWING_SCALE}",
                "orientation": orientation,
            },
        )

    def _build_floor_layouts(self, input_data: GeneratorInput) -> list[Any]:
        arch_data = input_data.calc_results.get("architecture", {})
        arch_rooms = arch_data.get("rooms", []) if isinstance(arch_data, dict) else []
        area_by_name = {
            str(room.get("name", "")).casefold(): safe_float(room.get("area_m2"), 0.0)
            for room in arch_rooms
            if isinstance(room, dict)
        }

        floors: dict[str, dict[str, Any]] = {}
        for room in input_data.rooms:
            floor_number = safe_int(room.get("floor_number"), 1)
            floor_key = str(room.get("floor_id") or f"floor-{floor_number}")
            floor_entry = floors.setdefault(
                floor_key,
                {
                    "floor_id": coerce_uuid(room.get("floor_id") or floor_key, "floor"),
                    "floor_name": str(room.get("floor_name") or f"Floor {floor_number}"),
                    "floor_number": floor_number,
                    "rooms": [],
                },
            )
            width_m = safe_float(room.get("width_m"), 3.0)
            length_m = safe_float(room.get("length_m"), 4.0)
            name = str(room.get("name") or "Room")
            room_area = safe_float(
                room.get("area_m2"),
                area_by_name.get(name.casefold(), width_m * length_m),
            )
            if room_area <= 0:
                room_area = area_by_name.get(name.casefold(), width_m * length_m)
            floor_entry["rooms"].append(
                {
                    "id": coerce_uuid(room.get("id") or name, f"{floor_key}:room"),
                    "name": name,
                    "width_m": width_m,
                    "length_m": length_m,
                    "area_m2": room_area,
                    "type": str(room.get("type") or room.get("room_type") or "unknown"),
                }
            )

        floor_entries = sorted(
            floors.values(),
            key=lambda floor: (safe_int(floor.get("floor_number"), 1), str(floor.get("floor_name", ""))),
        )
        return [
            generate_layout(
                rooms=floor["rooms"],
                floor_id=floor["floor_id"],
                floor_name=floor["floor_name"],
                floor_number=floor["floor_number"],
            )
            for floor in floor_entries
            if floor["rooms"]
        ]

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        orientation: str,
    ) -> None:
        self._draw_sheet_background(c, page_size)
        c.setFont(_pdf_font_name(), 14)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawCentredString(page_size[0] / 2.0, page_size[1] / 2.0, "No floor plan data available")
        self._draw_north_arrow(c, page_size[0] - 55 * mm, page_size[1] - 45 * mm, orientation)
        self._draw_title_block(c, page_size, input_data, audit_tag, "NO FLOOR", 1, 1)
        self._draw_scale_bar(c, page_size)

    def _draw_floor_sheet(
        self,
        c: pdf_canvas.Canvas,
        floor_layout: Any,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        orientation: str,
        is_prelim: bool,
        sheet_index: int,
        sheet_count: int,
    ) -> None:
        page_w, page_h = page_size
        self._draw_sheet_background(c, page_size)

        drawing_left = SHEET_MARGIN_MM * mm
        drawing_bottom = (SHEET_MARGIN_MM + TITLE_BLOCK_HEIGHT_MM + 15.0) * mm
        drawing_right = page_w - SHEET_MARGIN_MM * mm
        drawing_top = page_h - SHEET_MARGIN_MM * mm
        drawing_w = drawing_right - drawing_left
        drawing_h = drawing_top - drawing_bottom

        total_w_mm = max(1.0, meters_to_snapped_mm(floor_layout.total_width))
        total_h_mm = max(1.0, meters_to_snapped_mm(floor_layout.total_length))
        scale = DEFAULT_DRAWING_SCALE
        paper_w = total_w_mm / scale * mm
        paper_h = total_h_mm / scale * mm
        origin_x = drawing_left + max(0.0, (drawing_w - paper_w) / 2.0)
        origin_y = drawing_bottom + max(0.0, (drawing_h - paper_h) / 2.0)

        self._draw_grid(c, origin_x, origin_y, total_w_mm, total_h_mm, scale)
        for room in floor_layout.rooms:
            self._draw_room(c, origin_x, origin_y, scale, room)

        self._draw_north_arrow(c, drawing_right - 40.0 * mm, drawing_top - 38.0 * mm, orientation)
        self._draw_title_block(
            c,
            page_size,
            input_data,
            audit_tag,
            floor_layout.floor_name,
            sheet_index,
            sheet_count,
        )
        self._draw_scale_bar(c, page_size)

        c.setFont(_pdf_font_name(), 7)
        c.setFillColorRGB(0.18, 0.18, 0.18)
        c.drawString(drawing_left, page_h - 16.0 * mm, f"{floor_layout.floor_name} / {CONVENTION_VERSION}")
        c.drawString(drawing_left, page_h - 21.0 * mm, "Origin: bottom-left building footprint")
        if is_prelim:
            c.saveState()
            c.setFont(_pdf_font_name(bold=True), 42)
            c.setFillGray(0.85)
            c.translate(page_w / 2.0, page_h / 2.0)
            c.rotate(35)
            c.drawCentredString(0.0, 0.0, "PRELIMINARY")
            c.restoreState()

        c.setFont(_pdf_font_name(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm,
            5.0 * mm,
            "Generated by SCAFFOLD. Preliminary until engineer sign-off.",
        )

    def _draw_sheet_background(self, c: pdf_canvas.Canvas, page_size: tuple[float, float]) -> None:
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

    def _draw_grid(
        self,
        c: pdf_canvas.Canvas,
        origin_x: float,
        origin_y: float,
        total_w_mm: float,
        total_h_mm: float,
        scale: int,
    ) -> None:
        c.setStrokeColorRGB(0.88, 0.88, 0.88)
        c.setLineWidth(0.25)
        step_mm = 1000.0
        for gx in range(0, int(total_w_mm) + int(step_mm), int(step_mm)):
            x = origin_x + (gx / scale) * mm
            c.line(x, origin_y, x, origin_y + (total_h_mm / scale) * mm)
        for gy in range(0, int(total_h_mm) + int(step_mm), int(step_mm)):
            y = origin_y + (gy / scale) * mm
            c.line(origin_x, y, origin_x + (total_w_mm / scale) * mm, y)

    def _draw_room(self, c: pdf_canvas.Canvas, origin_x: float, origin_y: float, scale: int, room: Any) -> None:
        rx_mm = meters_to_snapped_mm(room.x)
        ry_mm = meters_to_snapped_mm(room.y)
        rw_mm = max(100.0, meters_to_snapped_mm(room.width))
        rh_mm = max(100.0, meters_to_snapped_mm(room.length))

        rx = origin_x + (rx_mm / scale) * mm
        ry = origin_y + (ry_mm / scale) * mm
        rw = (rw_mm / scale) * mm
        rh = (rh_mm / scale) * mm

        fill_color = ROOM_COLORS.get(room.room_type, DEFAULT_ROOM_COLOR)
        c.setFillColorRGB(*fill_color)
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.75)
        c.rect(rx, ry, rw, rh, fill=1, stroke=1)

        c.setFont(_pdf_font_name(bold=True), 7)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.drawCentredString(rx + rw / 2.0, ry + rh / 2.0 + 4.0, room.name)
        c.setFont(_pdf_font_name(), 6)
        c.drawCentredString(rx + rw / 2.0, ry + rh / 2.0 - 5.0, f"{room.area_m2:.1f} m\u00b2")

    def _draw_north_arrow(self, c: pdf_canvas.Canvas, x: float, y: float, orientation: str) -> None:
        rotation = north_arrow_rotation_deg(orientation)
        angle = math.radians(rotation)
        size = 20.0 * mm
        tip = (x + math.cos(angle) * size, y + math.sin(angle) * size)

        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1.2)
        c.circle(x, y, 12.5 * mm, fill=0, stroke=1)
        c.line(x, y, tip[0], tip[1])
        for head_angle in (angle + math.radians(150), angle - math.radians(150)):
            head = (
                tip[0] + math.cos(head_angle) * size * 0.35,
                tip[1] + math.sin(head_angle) * size * 0.35,
            )
            c.line(tip[0], tip[1], head[0], head[1])
        c.setFont(_pdf_font_name(bold=True), 8)
        c.drawCentredString(x, y + 15.0 * mm, "N")

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        floor_name: str,
        sheet_index: int,
        sheet_count: int,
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
            (TITLE_BLOCK_TITLE, _pdf_font_name(bold=True), 11),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _pdf_font_name(), 8),
            (floor_name, _pdf_font_name(), 7),
            (f"SHEET {TITLE_BLOCK_SHEET_NO} ({sheet_index}/{sheet_count})", _pdf_font_name(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _pdf_font_name(), 7),
            (audit_tag, _pdf_font_name(), 5),
        ]
        for index, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (10.0 + index * 10.5) * mm, str(text))

    def _draw_scale_bar(self, c: pdf_canvas.Canvas, page_size: tuple[float, float]) -> None:
        page_w, _page_h = page_size
        bar_w = SCALE_BAR_LENGTH_MM * mm
        bar_h = 5.0 * mm
        x = page_w - (SHEET_MARGIN_MM + TITLE_BLOCK_WIDTH_MM) * mm
        y = (SHEET_MARGIN_MM + TITLE_BLOCK_HEIGHT_MM + 8.0) * mm
        segment_w = bar_w / SCALE_BAR_SEGMENTS

        c.setLineWidth(0.4)
        for index in range(SCALE_BAR_SEGMENTS):
            if index % 2 == 0:
                c.setFillColorRGB(0.05, 0.05, 0.05)
            else:
                c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.rect(x + index * segment_w, y, segment_w, bar_h, fill=1, stroke=1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(_pdf_font_name(), 6)
        c.drawString(
            x,
            y - 4.0 * mm,
            f"0 1 2 3 4 {int(SCALE_BAR_MODEL_LENGTH_M)} m  SCALE 1:{DEFAULT_DRAWING_SCALE}",
        )
