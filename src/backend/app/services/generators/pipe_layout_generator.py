"""PIPE-LAYOUT PDF generator.

The generator renders a SanitaryRouteModel. It does not calculate plumbing
routes directly; source normalization and preliminary route derivation live in
``sanitary_route_model.py`` so tests can inspect them before PDF rendering.
"""

from __future__ import annotations

import io
import logging
import math
import re
from collections.abc import Callable
from dataclasses import replace

from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, box

from app.services.cross_artifact_trace import build_sanitary_artifact_trace
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModel,
    SanitaryRoom,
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
        artifact_trace = build_sanitary_artifact_trace(route_model)

        buf = io.BytesIO()
        w, h = landscape(A3)
        is_prelim = (
            self.is_preliminary(input_data.spec_json)
            or route_model.source_status != "engineer_verified"
        )
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))
        c.setTitle(f"Pipe Layout - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        wet_rooms = self._wet_rooms(route_model)
        self._draw_overview_sheet(c, w, h, input_data, route_model, header, is_prelim)
        detail_sheets = math.ceil(len(wet_rooms) / 2)
        for sheet_index in range(detail_sheets):
            c.showPage()
            room_pair = wet_rooms[sheet_index * 2 : sheet_index * 2 + 2]
            self._draw_detail_sheet(
                c,
                w,
                h,
                input_data,
                route_model,
                room_pair,
                header,
                sheet_number=sheet_index + 2,
                is_prelim=is_prelim,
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
                "fixture_count": len(route_model.fixtures),
                "route_segment_count": len(route_model.segments),
                "system_classes": sorted({segment.system_class for segment in route_model.segments}),
                "route_model_status": route_model.source_status,
                "source_status": route_model.source_status,
                "route_model_hash": model_payload["model_hash"],
                "route_validation": model_payload["validation"],
                "fixture_ids": [fixture.fixture_id for fixture in route_model.fixtures],
                "route_model_counts": model_payload["counts"],
                "source_notes": list(route_model.source_notes),
                "wet_room_count": len(wet_rooms),
                "sheet_count": 1 + detail_sheets,
                "detail_sheet_count": detail_sheets,
                "sanitary_artifact_trace": artifact_trace,
            },
        )

    def _draw_overview_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        model: SanitaryRouteModel,
        header: dict[str, str],
        is_prelim: bool,
    ) -> None:
        self._begin_sheet(
            c,
            w,
            h,
            input_data,
            header,
            title="Sanitary Pipe Layout - Whole-House Overview",
            sheet_code="S-01",
        )
        self._draw_summary(c, model, 30, h - 92)
        self._draw_legend(c, 30, 170)

        floors = sorted({fixture.floor_number for fixture in model.fixtures})
        panel_x = 245.0
        panel_y = 88.0
        panel_w = w - panel_x - 35.0
        panel_h = h - panel_y - 92.0
        columns = 2 if len(floors) > 1 else 1
        rows = max(1, math.ceil(len(floors) / columns))
        gap = 12.0
        cell_w = (panel_w - gap * (columns - 1)) / columns
        cell_h = (panel_h - gap * (rows - 1)) / rows
        for index, floor_number in enumerate(floors):
            column = index % columns
            row = index // columns
            x = panel_x + column * (cell_w + gap)
            y = panel_y + (rows - row - 1) * (cell_h + gap)
            floor_model = self._floor_view(model, floor_number)
            self._draw_panel_frame(c, x, y, cell_w, cell_h, f"Floor {floor_number} - wet rooms and risers")
            mapper = self._build_mapper(floor_model, x + 12, y + 18, cell_w - 24, cell_h - 44)
            self._draw_route_model(c, floor_model, mapper, show_segment_labels=False, show_annotations=False)

        self._finish_sheet(c, w, h, input_data, "S-01", is_prelim)

    def _draw_detail_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        model: SanitaryRouteModel,
        rooms: list[SanitaryRoom],
        header: dict[str, str],
        *,
        sheet_number: int,
        is_prelim: bool,
    ) -> None:
        sheet_code = f"S-{sheet_number:02d}"
        self._begin_sheet(
            c,
            w,
            h,
            input_data,
            header,
            title="Sanitary Pipe Layout - Wet-Room Details",
            sheet_code=sheet_code,
        )
        margin = 30.0
        panel_y = 78.0
        panel_h = h - 170.0
        gap = 18.0 if len(rooms) > 1 else 0.0
        if len(rooms) == 1:
            # A portrait wet room in a full-width landscape panel becomes a
            # small island. A centred 62% panel preserves drawing scale while
            # leaving an explicit sheet margin for engineer markup.
            panel_w = (w - margin * 2) * 0.62
            first_x = (w - panel_w) / 2
        else:
            panel_w = (w - margin * 2 - gap) / 2
            first_x = margin
        for index, room in enumerate(rooms):
            x = first_x + index * (panel_w + gap)
            detail = self._room_view(model, room.room_id)
            self._draw_panel_frame(
                c,
                x,
                panel_y,
                panel_w,
                panel_h,
                f"F{room.floor_number} {room.room_name} - fixture branches",
            )
            notes_h = 112.0
            mapper = self._build_mapper(
                detail,
                x + 18,
                panel_y + notes_h + 22,
                panel_w - 36,
                panel_h - notes_h - 66,
            )
            self._draw_route_model(c, detail, mapper, show_segment_labels=True, show_annotations=False)
            self._draw_route_notes(c, detail, x + 18, panel_y + notes_h - 16, panel_w - 36)
        self._finish_sheet(c, w, h, input_data, sheet_code, is_prelim)

    def _begin_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        header: dict[str, str],
        *,
        title: str,
        sheet_code: str,
    ) -> None:
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setStrokeColorRGB(0.08, 0.08, 0.08)
        c.setLineWidth(1.0)
        c.rect(18, 18, w - 36, h - 36, fill=0, stroke=1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 17)
        c.drawCentredString(w / 2, h - 31, title)
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 47,
            f"Project: {input_data.project_name} | Document: PIPE-LAYOUT | Sheet: {sheet_code} | Scale: diagrammatic",
        )
        c.setFont(get_pdf_font_name(), 6)
        c.drawRightString(w - 34, h - 47, f"Audit: {header['audit_tag']}")
        self._draw_north_arrow(c, w - 54, h - 80, 15)

    def _finish_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        sheet_code: str,
        is_prelim: bool,
    ) -> None:
        self._draw_scale_bar(c, 30, 42)
        self._draw_title_block(c, w, input_data, sheet_code)
        if is_prelim:
            c.setFillColorRGB(0.30, 0.30, 0.30)
            c.setFont(get_pdf_font_name(bold=True), 6)
            c.drawRightString(
                w - 30,
                20,
                "PRELIMINARY - ENGINEER REVIEW REQUIRED",
            )

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        input_data: GeneratorInput,
        sheet_code: str,
    ) -> None:
        x = 145.0
        y = 26.0
        width = w - x - 28.0
        height = 36.0
        c.setStrokeColorRGB(0.10, 0.10, 0.10)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(x, y, width, height, fill=1, stroke=1)
        for ratio in (0.38, 0.58, 0.76, 0.88):
            c.line(x + width * ratio, y, x + width * ratio, y + height)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 6)
        c.drawString(x + 5, y + 23, "PROJECT")
        c.drawString(x + width * 0.38 + 5, y + 23, "DOC")
        c.drawString(x + width * 0.58 + 5, y + 23, "REV")
        c.drawString(x + width * 0.76 + 5, y + 23, "SCALE")
        c.drawString(x + width * 0.88 + 5, y + 23, "SHEET")
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(x + 5, y + 8, input_data.project_name[:42])
        c.drawString(x + width * 0.38 + 5, y + 8, "PIPE-LAYOUT")
        c.drawString(x + width * 0.58 + 5, y + 8, f"v{input_data.spec_version}")
        c.drawString(x + width * 0.76 + 5, y + 8, "diagrammatic")
        c.drawString(x + width * 0.88 + 5, y + 8, sheet_code)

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
        *,
        show_segment_labels: bool,
        show_annotations: bool,
    ) -> None:
        room_label_boxes = self._draw_rooms(c, model, mapper, draw_labels=False)
        self._draw_segments(
            c,
            model,
            mapper,
            show_labels=show_segment_labels,
            extra_occupied=room_label_boxes,
        )
        self._draw_nodes_and_fixtures(c, model, mapper)
        self._draw_rooms(c, model, mapper, draw_boxes=False, draw_labels=True)
        if show_annotations:
            self._draw_annotations(c, model, mapper)

    def _draw_rooms(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        *,
        draw_boxes: bool = True,
        draw_labels: bool = True,
    ) -> list[tuple[float, float, float, float]]:
        label_boxes: list[tuple[float, float, float, float]] = []
        route_lines = [
            LineString([mapper(x, y) for x, y in segment.points])
            for segment in model.segments if len(segment.points) >= 2
        ]
        bold_font = get_pdf_font_name(bold=True)
        reg_font = get_pdf_font_name()
        for room in model.rooms:
            x1, y1 = mapper(room.x_m, room.y_m)
            x2, y2 = mapper(room.x_m + room.width_m, room.y_m + room.length_m)
            left, right = sorted((x1, x2))
            bottom, top = sorted((y1, y2))
            if draw_boxes:
                c.setFillColorRGB(0.97, 0.97, 0.96)
                c.setStrokeColorRGB(0.12, 0.12, 0.12)
                c.setLineWidth(1.2)
                c.rect(left, bottom, right - left, top - bottom, fill=1, stroke=1)
            title_text = room.room_name[:26]
            dim_text = f"{room.width_m:g} x {room.length_m:g} m"
            text_w = max(
                pdfmetrics.stringWidth(title_text, bold_font, 7),
                pdfmetrics.stringWidth(dim_text, reg_font, 6),
            )
            box_w = text_w + 8.0
            box_h = 21.0
            corners = [
                (left + 5.0, top - box_h - 4.0),
                (max(left + 5.0, right - box_w - 5.0), top - box_h - 4.0),
                (left + 5.0, bottom + 4.0),
                (max(left + 5.0, right - box_w - 5.0), bottom + 4.0),
            ]
            def route_crossings(corner: tuple[float, float]) -> int:
                x, y = corner
                label_zone = box(x - 6.0, y - 6.0, x + box_w + 6.0, y + box_h + 6.0)
                return sum(line.intersects(label_zone) for line in route_lines)

            bx, by = min(corners, key=route_crossings)
            label_boxes.append((bx - 2.0, by - 2.0, bx + box_w + 2.0, by + box_h + 2.0))
            if draw_labels:
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setStrokeColorRGB(0.85, 0.85, 0.85)
                c.setLineWidth(0.35)
                c.rect(bx - 1.5, by, box_w, box_h, fill=1, stroke=1)
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.setFont(bold_font, 7)
                c.drawString(bx + 2.0, by + 12.0, title_text)
                c.setFont(reg_font, 6)
                c.drawString(bx + 2.0, by + 3.0, dim_text)
        return label_boxes

    def _draw_segments(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        *,
        show_labels: bool,
        extra_occupied: list[tuple[float, float, float, float]] | None = None,
    ) -> None:
        drawn_label_classes: set[tuple[str, int, str | None]] = set()
        occupied_label_boxes = self._fixture_label_boxes(model, mapper)
        if extra_occupied:
            occupied_label_boxes.extend(extra_occupied)
        for room in model.rooms:
            x1, y1 = mapper(room.x_m, room.y_m)
            x2, y2 = mapper(room.x_m + room.width_m, room.y_m + room.length_m)
            left, right = sorted((x1, x2))
            bottom, top = sorted((y1, y2))
            occupied_label_boxes.extend([
                (left - 2.0, bottom, left + 2.0, top),
                (right - 2.0, bottom, right + 2.0, top),
                (left, bottom - 2.0, right, bottom + 2.0),
                (left, top - 2.0, right, top + 2.0),
            ])
        for segment in model.segments:
            c.setStrokeColorRGB(*self._system_color(segment.system_class))
            c.setLineWidth(2.8 if segment.system_class in {"soil", "drain"} else 2.1)
            if segment.source_status == "derived_preliminary":
                c.setDash(7, 3)
            else:
                c.setDash()
            mapped_points = [mapper(x, y) for x, y in segment.points]
            for start, end in zip(mapped_points, mapped_points[1:], strict=False):
                c.line(start[0], start[1], end[0], end[1])
            c.setDash()
            label_key = (segment.system_class, segment.diameter_mm, segment.slope_label)
            if show_labels and len(mapped_points) >= 2 and label_key not in drawn_label_classes:
                drawn_label_classes.add(label_key)
                lx, ly = mapped_points[min(1, len(mapped_points) - 1)]
                label = (
                    f"{segment.display_id} DN{segment.diameter_mm} "
                    f"{segment.slope_label or segment.system_class}"
                    if segment.display_id else segment.label[:42]
                )
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.setFont(get_pdf_font_name(), 6)
                label_x, label_y, label_box = self._place_route_label(
                    label,
                    lx,
                    ly,
                    occupied_label_boxes,
                )
                if abs(label_y - ly) > 8:
                    c.setStrokeColorRGB(0.35, 0.35, 0.35)
                    c.setLineWidth(0.45)
                    c.line(lx, ly, label_x - 2, label_y + 2)
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.drawString(label_x, label_y, label)
                occupied_label_boxes.append(label_box)

    @staticmethod
    def _fixture_label_boxes(
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> list[tuple[float, float, float, float]]:
        boxes: list[tuple[float, float, float, float]] = []
        font_name = get_pdf_font_name()
        for fixture in model.fixtures:
            x, y = mapper(fixture.x_m, fixture.y_m)
            text = fixture.display_id or fixture.label[:18]
            width = pdfmetrics.stringWidth(text, font_name, 6)
            boxes.append((x + 8, y - 5, x + 10 + width, y + 5))
        return boxes

    @staticmethod
    def _place_route_label(
        text: str,
        anchor_x: float,
        anchor_y: float,
        occupied: list[tuple[float, float, float, float]],
    ) -> tuple[float, float, tuple[float, float, float, float]]:
        """Place one route label in a deterministic lane without collisions."""
        font_name = get_pdf_font_name()
        width = pdfmetrics.stringWidth(text, font_name, 6)
        height = 8.0
        candidates = (
            (4.0, 5.0),
            (4.0, 16.0),
            (4.0, -8.0),
            (4.0, 27.0),
            (-width - 5.0, 5.0),
            (-width - 5.0, 16.0),
            (-width - 5.0, -8.0),
            (4.0, -19.0),
        )
        for delta_x, delta_y in candidates:
            x = anchor_x + delta_x
            y = anchor_y + delta_y
            box = (x - 2, y - 2, x + width + 2, y + height + 2)
            if not any(PipeLayoutGenerator._boxes_intersect(box, other) for other in occupied):
                return x, y, box
        x = anchor_x + 4.0
        y = anchor_y + 38.0
        return x, y, (x - 2, y - 2, x + width + 2, y + height + 2)

    @staticmethod
    def _boxes_intersect(
        left: tuple[float, float, float, float],
        right: tuple[float, float, float, float],
    ) -> bool:
        return not (
            left[2] < right[0]
            or right[2] < left[0]
            or left[3] < right[1]
            or right[3] < left[1]
        )

    @staticmethod
    def _wet_rooms(model: SanitaryRouteModel) -> list:
        room_ids = {fixture.room_id for fixture in model.fixtures}
        return sorted(
            [room for room in model.rooms if room.room_id in room_ids],
            key=lambda room: (room.floor_number, room.room_name, room.room_id),
        )

    def _floor_view(self, model: SanitaryRouteModel, floor_number: int) -> SanitaryRouteModel:
        fixtures = [fixture for fixture in model.fixtures if fixture.floor_number == floor_number]
        fixture_ids = {fixture.fixture_id for fixture in fixtures}
        room_ids = {fixture.room_id for fixture in fixtures}
        nodes = [node for node in model.nodes if node.floor_number == floor_number]
        segments = [
            segment
            for segment in model.segments
            if segment.fixture_id in fixture_ids
            or segment.floor_number == floor_number
            or (segment.floor_number is None and "RISER" in segment.segment_id)
        ]
        annotations = [
            annotation
            for annotation in model.annotations
            if annotation.annotation_id.endswith(f"F{floor_number:02d}")
            or (annotation.annotation_id == "A-CO" and floor_number == min({fixture.floor_number for fixture in model.fixtures}))
            or any(fixture_id in annotation.annotation_id for fixture_id in fixture_ids)
        ]
        return replace(
            model,
            rooms=[room for room in model.rooms if room.room_id in room_ids],
            fixtures=fixtures,
            nodes=nodes,
            segments=segments,
            annotations=annotations,
        )

    def _room_view(self, model: SanitaryRouteModel, room_id: str) -> SanitaryRouteModel:
        room = next(room for room in model.rooms if room.room_id == room_id)
        fixtures = [fixture for fixture in model.fixtures if fixture.room_id == room_id]
        fixture_ids = {fixture.fixture_id for fixture in fixtures}
        segments = []
        x_min, x_max = room.x_m - 0.35, room.x_m + room.width_m + 0.35
        y_min, y_max = room.y_m - 0.35, room.y_m + room.length_m + 0.35
        for segment in model.segments:
            if segment.fixture_id not in fixture_ids:
                continue
            # Detail sheets are a presentation crop of the immutable route.
            # Clamp off-room points to the service boundary so the fixture plan
            # remains readable while the schedule retains the original route id.
            clipped: list[tuple[float, float]] = []
            for point_x, point_y in segment.points:
                point = (
                    min(max(point_x, x_min), x_max),
                    min(max(point_y, y_min), y_max),
                )
                if not clipped or point != clipped[-1]:
                    clipped.append(point)
            if len(clipped) >= 2:
                segments.append(replace(segment, points=clipped))
        annotations = [
            annotation
            for annotation in model.annotations
            if any(fixture_id in annotation.annotation_id for fixture_id in fixture_ids)
        ]
        return replace(
            model,
            rooms=[room],
            fixtures=fixtures,
            nodes=[],
            segments=segments,
            annotations=annotations,
        )

    def _draw_panel_frame(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        width: float,
        height: float,
        title: str,
    ) -> None:
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.setLineWidth(0.8)
        c.rect(x, y, width, height, fill=1, stroke=1)
        c.setFillColorRGB(0.94, 0.95, 0.96)
        c.rect(x, y + height - 24, width, 24, fill=1, stroke=0)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 8)
        c.drawString(x + 8, y + height - 16, title[:76])

    def _draw_route_notes(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        x: float,
        y: float,
        width: float,
    ) -> None:
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawString(x, y, "Route schedule")
        route_col_w = min(205.0, max(120.0, width * 0.34))
        fixture_x = x + route_col_w * 2 + 18.0
        route_x = x
        route_y = y - 14
        c.setFont(get_pdf_font_name(), 6)
        seen: set[tuple[str, int, str | None]] = set()
        for segment in model.segments:
            key = (segment.system_class, segment.diameter_mm, segment.slope_label)
            if key in seen:
                continue
            seen.add(key)
            status_label = (
                "DERIVED DRAFT"
                if segment.source_status == "derived_preliminary"
                else segment.source_status.upper()
            )
            label = (
                f"{segment.system_class.upper()} DN{segment.diameter_mm} "
                f"[{status_label}]"
            )
            if segment.slope_label:
                label += f" slope {segment.slope_label}"
            c.setStrokeColorRGB(*self._system_color(segment.system_class))
            c.setLineWidth(2.2)
            c.line(route_x, route_y + 2, route_x + 18, route_y + 2)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            self._draw_fitted_text(
                c, route_x + 24, route_y, label, route_col_w - 28.0,
                preferred_size=6.0, minimum_size=5.0,
            )
            route_y -= 14
            if route_y < y - 58 and route_x == x:
                route_x = x + route_col_w
                route_y = y - 14
        fixture_cursor = y - 14
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawString(fixture_x, fixture_cursor, "Fixtures")
        fixture_cursor -= 13
        fixture_width = max(40.0, x + width - fixture_x)
        for fixture in model.fixtures:
            has_uuid = bool(re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-", str(fixture.fixture_id)))
            primary_id = (
                f"{fixture.display_id} ({fixture.fixture_type.replace('_', ' ').title()})"
                if has_uuid and fixture.display_id
                else (fixture.label if has_uuid else fixture.fixture_id)
            )
            secondary_text = (
                f"{fixture.dfu:g} DFU / {fixture.wsfu:g} WSFU"
                if has_uuid and fixture.display_id
                else f"{fixture.display_id or fixture.label} | {fixture.dfu:g} DFU / {fixture.wsfu:g} WSFU"
            )
            self._draw_fitted_text(
                c,
                fixture_x,
                fixture_cursor,
                primary_id,
                fixture_width,
                preferred_size=5.4,
                minimum_size=4.2,
            )
            self._draw_fitted_text(
                c,
                fixture_x,
                fixture_cursor - 7,
                secondary_text,
                fixture_width,
                preferred_size=5.0,
                minimum_size=4.2,
            )
            fixture_cursor -= 18

    @staticmethod
    def _draw_fitted_text(
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        text: str,
        max_width: float,
        *,
        preferred_size: float,
        minimum_size: float,
    ) -> None:
        """Draw complete audit text without clipping or silent truncation."""
        font_name = get_pdf_font_name()
        font_size = preferred_size
        while (
            font_size > minimum_size
            and pdfmetrics.stringWidth(text, font_name, font_size) > max_width
        ):
            font_size = max(minimum_size, font_size - 0.2)
        if pdfmetrics.stringWidth(text, font_name, font_size) > max_width:
            raise ValueError(
                f"PIPE-LAYOUT fixture audit text exceeds its panel width: {text!r}"
            )
        c.setFont(font_name, font_size)
        c.drawString(x, y, text)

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
            self._draw_label_callout(c, x, y, fixture.display_id or fixture.label[:18], dx=14, dy=self._fixture_label_offset(fixture.fixture_type))

        for node in model.nodes:
            if node.node_id.replace("N-", "") in fixture_ids:
                continue
            x, y = mapper(node.x_m, node.y_m)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(1)
            c.circle(x, y, 6, fill=1, stroke=1)
            self._draw_label_callout(c, x, y, self._display_label(node.label)[:24], dx=9, dy=8)

    @staticmethod
    def _display_label(label: str) -> str:
        labels = {
            "main stack": "Main Stack",
            "vent riser": "Vent riser",
            "cleanout": "Cleanout",
            "main water supply": "Main water supply",
        }
        return labels.get(label.strip().lower(), label)

    @staticmethod
    def _fixture_label_offset(fixture_type: str) -> float:
        offsets = {
            "water_closet": 8.0,
            "lavatory": -14.0,
            "shower": -18.0,
            "floor_drain": 12.0,
            "kitchen_sink": -14.0,
        }
        return offsets.get(fixture_type, 8.0)

    @staticmethod
    def _draw_label_callout(
        c: pdf_canvas.Canvas,
        anchor_x: float,
        anchor_y: float,
        text: str,
        *,
        dx: float,
        dy: float,
    ) -> None:
        label_x = anchor_x + dx
        label_y = anchor_y + dy
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.4)
        c.line(anchor_x, anchor_y, label_x - 2, label_y + 2)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        text_width = max(26.0, c.stringWidth(text, get_pdf_font_name(bold=True), 6) + 4)
        c.rect(label_x - 1, label_y - 4, text_width, 8, fill=1, stroke=0)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 6)
        c.drawString(label_x, label_y - 2, text)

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
        c.setStrokeColorRGB(0.25, 0.25, 0.25)
        c.setLineWidth(1.5)
        c.setDash(7, 3)
        c.line(x, cursor + 3, x + 44, cursor + 3)
        c.setDash()
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(), 8)
        c.drawString(x + 54, cursor, "Derived preliminary route")
        c.drawString(x + 54, cursor - 11, "(engineer verify)")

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
