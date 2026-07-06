"""PIPE-LAYOUT PDF generator.

The generator renders a SanitaryRouteModel. It does not calculate plumbing
routes directly; source normalization and preliminary route derivation live in
``sanitary_route_model.py`` so tests can inspect them before PDF rendering.
"""

from __future__ import annotations

import io
import logging
from collections.abc import Callable

from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModel,
    build_sanitary_route_model,
)

logger = logging.getLogger("scaffold.generators.pipe_layout")


class PipeLayoutGenerator(BaseGenerator):
    """Generate a source-driven sanitary/plumbing pipe layout PDF."""

    def document_code(self) -> str:
        return "PIPE-LAYOUT"

    def document_name(self) -> str:
        return "Pipe Layout (Sanitary/Plumbing)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate a PDF from a SanitaryRouteModel."""
        route_model = build_sanitary_route_model(input_data)
        model_payload = route_model.to_payload()

        buf = io.BytesIO()
        w, h = landscape(A3)
        is_prelim = self.is_preliminary(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))
        c.setTitle(f"Pipe Layout - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0, 0, w, h, fill=1)

        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 18)
        c.drawCentredString(w / 2, h - 30, "Pipe Layout - Sanitary/Plumbing")

        c.setFillColorRGB(0.15, 0.15, 0.15)
        c.setFont(get_pdf_font_name(), 10)
        c.drawCentredString(w / 2, h - 45, f"Project: {input_data.project_name}")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 58,
            f"Document Code: {self.document_code()} | Sheet: S-01 | Scale: 1:100",
        )

        self._draw_north_arrow(c, w - 50, h - 70, 20)
        self._draw_scale_bar(c, 30, 30)

        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        c.setFillColorRGB(0.25, 0.25, 0.25)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(w - 250, h - 55, f"Audit: {header['audit_tag']}")

        self._draw_summary(c, route_model, 30, h - 80)
        mapper = self._build_mapper(route_model, 255, 90, w - 310, h - 190)
        self._draw_route_model(c, route_model, mapper)
        self._draw_legend(c, 30, 86)

        if is_prelim:
            c.saveState()
            c.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.15)
            c.setFont(get_pdf_font_name(bold=True), 72)
            c.translate(w / 2, h / 2)
            c.rotate(45)
            c.drawCentredString(0, 0, "PRELIMINARY")
            c.restoreState()

        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(30, 20, self.get_disclaimer())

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
                "fixture_count": len(route_model.fixtures),
                "route_segment_count": len(route_model.segments),
                "system_classes": sorted({segment.system_class for segment in route_model.segments}),
                "route_model_status": route_model.source_status,
                "route_model_hash": model_payload["model_hash"],
                "fixture_ids": [fixture.fixture_id for fixture in route_model.fixtures],
                "route_model_counts": model_payload["counts"],
            },
        )

    def _draw_summary(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        x: float,
        y: float,
    ) -> None:
        total_dfu = sum(fixture.dfu for fixture in model.fixtures)
        total_wsfu = sum(fixture.wsfu for fixture in model.fixtures)
        classes = ", ".join(sorted({segment.system_class for segment in model.segments}))
        rows = [
            ("Fixture Count", str(len(model.fixtures))),
            ("Total DFU", f"{total_dfu:.1f}"),
            ("Total WSFU", f"{total_wsfu:.1f}"),
            ("Route Segments", str(len(model.segments))),
            ("System Classes", classes),
            ("Source Status", model.source_status),
        ]
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 11)
        c.drawString(x, y, "System Summary")
        c.setFont(get_pdf_font_name(), 8)
        cursor = y - 17
        for label, value in rows:
            c.drawString(x, cursor, label)
            c.drawString(x + 105, cursor, value[:42])
            cursor -= 14

        c.setFont(get_pdf_font_name(bold=True), 10)
        c.drawString(x, cursor - 8, "Pipe Route Contract")
        c.setFont(get_pdf_font_name(), 7)
        cursor -= 24
        for row in (
            "Supply / drain-soil / vent shown as separate systems",
            "DN diameter labels and 1:100 drain slope annotations",
            "Main stack, vent-to-roof, cleanout, fixture links",
        ):
            c.drawString(x, cursor, row)
            cursor -= 12

    def _draw_route_model(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        self._draw_rooms(c, model, mapper)
        self._draw_segments(c, model, mapper)
        self._draw_nodes_and_fixtures(c, model, mapper)
        self._draw_annotations(c, model, mapper)

    def _draw_rooms(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        for room in model.rooms:
            x1, y1 = mapper(room.x_m, room.y_m)
            x2, y2 = mapper(room.x_m + room.width_m, room.y_m + room.length_m)
            left, right = sorted((x1, x2))
            bottom, top = sorted((y1, y2))
            c.setFillColorRGB(0.97, 0.97, 0.96)
            c.setStrokeColorRGB(0.12, 0.12, 0.12)
            c.setLineWidth(1.2)
            c.rect(left, bottom, right - left, top - bottom, fill=1, stroke=1)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(bold=True), 7)
            c.drawString(left + 5, top - 12, room.room_name[:26])
            c.setFont(get_pdf_font_name(), 6)
            c.drawString(left + 5, top - 23, f"{room.width_m:g} x {room.length_m:g} m")

    def _draw_segments(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        for segment in model.segments:
            c.setStrokeColorRGB(*self._system_color(segment.system_class))
            c.setLineWidth(2.8 if segment.system_class in {"soil", "drain"} else 2.1)
            mapped_points = [mapper(x, y) for x, y in segment.points]
            for start, end in zip(mapped_points, mapped_points[1:], strict=False):
                c.line(start[0], start[1], end[0], end[1])
            if len(mapped_points) >= 2:
                lx, ly = mapped_points[min(1, len(mapped_points) - 1)]
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.setFont(get_pdf_font_name(), 6)
                c.drawString(lx + 4, ly + 4, segment.label[:42])

    def _draw_nodes_and_fixtures(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        fixture_ids = {fixture.fixture_id for fixture in model.fixtures}
        for fixture in model.fixtures:
            x, y = mapper(fixture.x_m, fixture.y_m)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setFillColorRGB(0.90, 0.96, 1.0)
            if fixture.fixture_type == "water_closet":
                c.ellipse(x - 9, y - 7, x + 9, y + 7, fill=1, stroke=1)
            elif fixture.fixture_type == "shower":
                c.roundRect(x - 16, y - 12, 32, 24, 4, fill=1, stroke=1)
            elif fixture.fixture_type == "floor_drain":
                c.rect(x - 5, y - 5, 10, 10, fill=1, stroke=1)
            else:
                c.circle(x, y, 7, fill=1, stroke=1)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(bold=True), 6)
            c.drawString(x + 10, y - 2, fixture.label[:18])

        for node in model.nodes:
            if node.node_id.replace("N-", "") in fixture_ids:
                continue
            x, y = mapper(node.x_m, node.y_m)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(1)
            c.circle(x, y, 6, fill=1, stroke=1)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(bold=True), 6)
            c.drawString(x + 8, y + 2, node.label[:24])

    def _draw_annotations(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(), 6)
        for annotation in model.annotations:
            x, y = mapper(annotation.x_m, annotation.y_m)
            c.drawString(x + 3, y + 3, annotation.text[:44])

    def _draw_legend(self, c: pdf_canvas.Canvas, x: float, y: float) -> None:
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 10)
        c.drawString(x, y, "Legend")
        cursor = y - 16
        for system_class, label in (
            ("supply", "Cold water supply"),
            ("drain", "Drain / waste branch"),
            ("soil", "Soil pipe to main stack"),
            ("vent", "Vent to roof"),
        ):
            c.setStrokeColorRGB(*self._system_color(system_class))
            c.setLineWidth(2.4)
            c.line(x, cursor + 3, x + 44, cursor + 3)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(), 8)
            c.drawString(x + 54, cursor, label)
            cursor -= 15

    def _build_mapper(
        self,
        model: SanitaryRouteModel,
        page_x: float,
        page_y: float,
        page_w: float,
        page_h: float,
    ) -> Callable[[float, float], tuple[float, float]]:
        min_x, min_y, max_x, max_y = self._model_bounds(model)
        model_w = max(max_x - min_x, 1.0)
        model_h = max(max_y - min_y, 1.0)
        scale = min(page_w / model_w, page_h / model_h)
        offset_x = page_x + (page_w - model_w * scale) / 2
        offset_y = page_y + (page_h - model_h * scale) / 2

        def mapper(x_m: float, y_m: float) -> tuple[float, float]:
            return (offset_x + (x_m - min_x) * scale, offset_y + (y_m - min_y) * scale)

        return mapper

    @staticmethod
    def _model_bounds(model: SanitaryRouteModel) -> tuple[float, float, float, float]:
        xs: list[float] = []
        ys: list[float] = []
        for room in model.rooms:
            xs.extend([room.x_m, room.x_m + room.width_m])
            ys.extend([room.y_m, room.y_m + room.length_m])
        for fixture in model.fixtures:
            xs.append(fixture.x_m)
            ys.append(fixture.y_m)
        for node in model.nodes:
            xs.append(node.x_m)
            ys.append(node.y_m)
        for segment in model.segments:
            for x_m, y_m in segment.points:
                xs.append(x_m)
                ys.append(y_m)
        if not xs or not ys:
            return (0.0, 0.0, 10.0, 10.0)
        return (min(xs) - 0.75, min(ys) - 0.75, max(xs) + 0.75, max(ys) + 0.75)

    @staticmethod
    def _system_color(system_class: str) -> tuple[float, float, float]:
        colors = {
            "supply": (0.05, 0.55, 0.90),
            "drain": (0.86, 0.12, 0.12),
            "soil": (0.72, 0.05, 0.05),
            "vent": (0.48, 0.12, 0.72),
        }
        return colors.get(system_class, (0.20, 0.20, 0.20))

    @staticmethod
    def _draw_north_arrow(
        c: pdf_canvas.Canvas,
        cx: float,
        cy: float,
        size: float,
    ) -> None:
        """Draw a simple north arrow."""
        c.saveState()
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1)
        path = c.beginPath()
        path.moveTo(cx, cy + size)
        path.lineTo(cx - size / 3, cy)
        path.lineTo(cx + size / 3, cy)
        path.close()
        c.drawPath(path, fill=1, stroke=1)
        c.setFont(get_pdf_font_name(bold=True), 8)
        c.drawCentredString(cx, cy + size + 4, "N")
        c.restoreState()

    @staticmethod
    def _draw_scale_bar(
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
    ) -> None:
        """Draw a simple 5 m scale bar."""
        c.saveState()
        segment_w = 20.0
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1)
        for index in range(5):
            fill = index % 2 == 0
            c.setFillColorRGB(0.05, 0.05, 0.05) if fill else c.setFillColorRGB(1.0, 1.0, 1.0)
            c.rect(x + index * segment_w, y, segment_w, 6, fill=1 if fill else 0, stroke=1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(x, y - 8, "0")
        c.drawString(x + 5 * segment_w, y - 8, "5m")
        c.restoreState()
