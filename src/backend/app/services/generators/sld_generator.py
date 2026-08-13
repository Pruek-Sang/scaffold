"""SLD (Single Line Diagram) PDF generator.

The SLD is rendered from an ElectricalTopologyModel so the drawing, labels,
and numbers are the same source values used by LOAD-SCHEDULE.
"""

from __future__ import annotations

import io
import logging
import math
from dataclasses import replace

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.cross_artifact_trace import build_electrical_artifact_trace
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.electrical_models import (
    ElectricalCircuitModel,
    ElectricalTopologyModel,
    build_electrical_models,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

logger = logging.getLogger("scaffold.generators.sld")

GOLD = colors.HexColor("#111827")
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
MAX_DIAGRAM_CIRCUITS_PER_PAGE = 24
MAX_DIAGRAM_CIRCUITS_PER_COLUMN = 8
MAX_SCHEDULE_CIRCUITS_PER_PAGE = 28


class SLDGenerator(BaseGenerator):
    """Generate a source-driven single-line diagram PDF."""

    def document_code(self) -> str:
        return "SLD"

    def document_name(self) -> str:
        return "Single Line Diagram"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate an A3 landscape SLD from the electrical topology model."""
        topology, schedule = build_electrical_models(input_data)
        payload = topology.to_payload()
        artifact_trace = build_electrical_artifact_trace(topology, schedule)

        buf = io.BytesIO()
        w, h = landscape(A3)
        is_prelim = self.is_preliminary(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))
        c.setTitle(f"Single Line Diagram - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        diagram_chunks = [
            topology.circuits[index : index + MAX_DIAGRAM_CIRCUITS_PER_PAGE]
            for index in range(0, len(topology.circuits), MAX_DIAGRAM_CIRCUITS_PER_PAGE)
        ]
        schedule_chunks = [
            topology.circuits[index : index + MAX_SCHEDULE_CIRCUITS_PER_PAGE]
            for index in range(0, len(topology.circuits), MAX_SCHEDULE_CIRCUITS_PER_PAGE)
        ]
        for page_index, circuits in enumerate(diagram_chunks, start=1):
            if page_index > 1:
                c.showPage()
            page_topology = replace(topology, circuits=circuits)
            self._draw_sheet(
                c,
                w,
                h,
                input_data,
                page_topology,
                sheet_index=page_index,
                sheet_count=len(diagram_chunks),
            )
            if is_prelim:
                self._draw_preliminary(c, w, h)

        for page_index, circuits in enumerate(schedule_chunks, start=1):
            c.showPage()
            page_topology = replace(topology, circuits=circuits)
            self._draw_schedule_page(
                c,
                w,
                h,
                input_data,
                page_topology,
                sheet_index=page_index,
                sheet_count=len(schedule_chunks),
            )
            if is_prelim:
                self._draw_preliminary(c, w, h)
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
                "circuit_count": len(topology.circuits),
                "branch_count": len(topology.circuits),
                "main_breaker_a": topology.main_breaker_a,
                "main_current_a": topology.main_current_a,
                "main_current_basis": topology.main_current_basis,
                "total_demand_va": topology.demand_load_va,
                "connected_load_va": topology.connected_load_va,
                "phase_demand_totals_va": dict(
                    topology.phase_demand_totals_va
                ),
                "phase_demand_currents_a": dict(
                    topology.phase_demand_currents_a
                ),
                "demand_power_kw": topology.demand_power_kw,
                "connected_power_kw": topology.connected_power_kw,
                "service_type": topology.service_type,
                "panel_id": topology.panel_id,
                "topology_model_hash": payload["model_hash"],
                "source_status": topology.source_status,
                "circuit_ids": [circuit.circuit_id for circuit in topology.circuits],
                "optional_equipment": list(topology.optional_equipment),
                "formal_device_types": [
                    "utility",
                    "meter",
                    "main_breaker",
                    "panel",
                    "branch_breaker",
                    "load_terminal",
                    "ground",
                ],
                "formal_symbol_count": 5 + (2 * len(topology.circuits)),
                "diagram_sheet_count": len(diagram_chunks),
                "schedule_sheet_count": len(schedule_chunks),
                "sheet_count": len(diagram_chunks) + len(schedule_chunks),
                "electrical_artifact_trace": artifact_trace,
            },
        )

    def _draw_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        topology: ElectricalTopologyModel,
        *,
        sheet_index: int,
        sheet_count: int,
    ) -> None:
        c.setFillColor(colors.white)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setStrokeColor(TEXT_SOFT)
        c.setLineWidth(0.8)
        c.rect(12 * mm, 12 * mm, w - 24 * mm, h - 24 * mm, fill=0, stroke=1)
        margin = 16 * mm
        c.setStrokeColor(colors.black)
        c.setLineWidth(1.2)
        c.rect(margin, margin, w - 2 * margin, h - 2 * margin, fill=0)

        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 20)
        c.drawCentredString(w / 2, h - 26 * mm, "SCAFFOLD - SINGLE LINE DIAGRAM")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 32 * mm,
            f"Project: {input_data.project_name} | Code: {input_data.project_code} | "
            f"Document: SLD | Sheet: E-SLD-{sheet_index}/{sheet_count} | Scale: schematic",
        )

        graph_box = (margin + 12 * mm, margin + 46 * mm, w * 0.64, h - 96 * mm)
        legend_box = (w - margin - 78 * mm, h - 142 * mm, 68 * mm, 88 * mm)
        notes_box = (w - margin - 78 * mm, margin + 46 * mm, 68 * mm, 70 * mm)
        self._draw_topology_graph(c, topology, graph_box)
        self._draw_symbol_legend(c, legend_box)
        self._draw_grounding_notes(c, topology, notes_box)
        self._draw_title_block(c, w, h, input_data, topology, sheet_index=sheet_index)

    def _draw_topology_graph(
        self,
        c: pdf_canvas.Canvas,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
    ) -> None:
        x, y, bw, bh = box
        c.setStrokeColor(colors.HexColor("#111827"))
        c.setFillColor(colors.white)
        c.setLineWidth(0.8)
        c.rect(x, y, bw, bh, fill=0)

        top = y + bh - 24 * mm
        center_x = x + bw * 0.34
        node_gap = 24 * mm
        main_nodes = [
            ("UTILITY", "From Electrical Public"),
            ("METER", topology.meter_label),
            ("MAIN", f"MCCB {topology.main_breaker_a:g}A | {topology.voltage_label}"),
            ("PANEL", f"{topology.panel_id} Panel / {topology.service_type}"),
        ]

        c.setFont(get_pdf_font_name(), 8)
        node_points: dict[str, tuple[float, float, float]] = {}
        for idx, (node_id, label) in enumerate(main_nodes):
            ny = top - idx * node_gap
            node_height = 12 * mm if node_id == "PANEL" else 10 * mm
            node_points[node_id] = (center_x, ny, node_height)
            self._draw_primary_device(
                c,
                center_x,
                ny,
                42 * mm,
                node_height,
                device_type=node_id,
                label=label,
            )
            if idx > 0:
                prev_cy = node_points[main_nodes[idx - 1][0]][1]
                prev_height = node_points[main_nodes[idx - 1][0]][2]
                prev_y = prev_cy - prev_height / 2
                current_top = ny + node_height / 2
                c.setStrokeColor(colors.black)
                c.line(center_x, prev_y, center_x, current_top)
                self._draw_arrow(c, center_x, current_top + 4 * mm, center_x, current_top)

        panel_y = node_points["PANEL"][1]
        # Split larger residential panels into deterministic branch columns.
        # This keeps every source circuit visible without overlapping rows.
        column_count = min(
            3,
            max(1, math.ceil(len(topology.circuits) / MAX_DIAGRAM_CIRCUITS_PER_COLUMN)),
        )
        rows_per_column = math.ceil(len(topology.circuits) / column_count)
        branch_top = panel_y - 20 * mm
        branch_bottom = y + 34 * mm
        branch_spacing = min(
            11 * mm,
            (branch_top - branch_bottom) / max(rows_per_column - 1, 1),
        )
        branch_spacing = max(branch_spacing, 5.5 * mm)

        for column in range(column_count):
            column_step = 0.90 / column_count
            column_left = 0.10 if column_count == 1 else 0.04
            column_x = x + bw * (column_left + column * column_step)
            column_branch_x = column_x + bw * min(0.14, column_step * 0.42)
            c.setStrokeColor(colors.black)
            c.setLineWidth(2.0)
            c.line(column_x, branch_top + 7 * mm, column_x, branch_bottom - 3 * mm)
            c.setLineWidth(0.8)
            c.line(center_x, panel_y - 5 * mm, center_x, branch_top + 7 * mm)
            c.line(center_x, branch_top + 7 * mm, column_x, branch_top + 7 * mm)
            c.setFont(get_pdf_font_name(bold=True), 7)
            c.drawCentredString(column_x, branch_top + 10 * mm, f"{topology.panel_id} BUS {column + 1}")

            start = column * rows_per_column
            end = min(start + rows_per_column, len(topology.circuits))
            for row, circuit in enumerate(topology.circuits[start:end]):
                by = branch_top - row * branch_spacing
                self._draw_branch(c, column_x, column_branch_x, by, circuit)

        self._draw_ground_symbol(c, center_x, y + 28 * mm, topology)
        self._draw_solar_ev_optional(c, x, y, topology)

    def _draw_branch(
        self,
        c: pdf_canvas.Canvas,
        bus_x: float,
        branch_x: float,
        y: float,
        circuit: ElectricalCircuitModel,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.black)
        c.setLineWidth(0.75)
        breaker_x = branch_x - 30 * mm
        c.line(bus_x, y, breaker_x, y)
        c.circle(breaker_x + 1.2 * mm, y, 0.8 * mm, fill=1, stroke=0)
        c.circle(breaker_x + 8.2 * mm, y, 0.8 * mm, fill=1, stroke=0)
        c.line(
            breaker_x + 1.9 * mm,
            y + 0.7 * mm,
            breaker_x + 7.0 * mm,
            y + 3.5 * mm,
        )
        c.line(breaker_x + 9 * mm, y, branch_x, y)
        c.circle(branch_x, y, 1.1 * mm, fill=0, stroke=1)
        self._draw_arrow(c, branch_x - 4 * mm, y, branch_x, y)
        c.setFont(get_pdf_font_name(), 5.7)
        c.drawString(
            branch_x + 2 * mm,
            y + 1.5 * mm,
            f"{circuit.circuit_id} {circuit.description[:24]}",
        )
        c.drawString(
            branch_x + 2 * mm,
            y - 2.5 * mm,
            f"{circuit.breaker_type} {circuit.breaker_a:g}A | {circuit.wire_label} | "
            f"{circuit.load_va:g}VA | {circuit.phase}",
        )

    def _draw_primary_device(
        self,
        c: pdf_canvas.Canvas,
        cx: float,
        cy: float,
        width: float,
        height: float,
        *,
        device_type: str,
        label: str,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.setLineWidth(0.9)
        if device_type == "UTILITY":
            c.line(cx - width * 0.28, cy, cx + width * 0.28, cy)
            c.line(cx - width * 0.24, cy, cx - width * 0.19, cy + 4 * mm)
            c.line(cx + width * 0.24, cy, cx + width * 0.19, cy + 4 * mm)
        elif device_type == "METER":
            c.circle(cx, cy, 4.5 * mm, fill=0, stroke=1)
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 5.2)
            c.drawCentredString(cx, cy - 1.8, "kWh")
        elif device_type == "MAIN":
            c.line(cx, cy + height / 2, cx, cy + 1.8 * mm)
            c.circle(cx, cy + 1.2 * mm, 0.7 * mm, fill=1, stroke=0)
            c.circle(cx, cy - 3.5 * mm, 0.7 * mm, fill=1, stroke=0)
            c.line(cx + 0.5 * mm, cy + 0.5 * mm, cx + 4 * mm, cy - 2.7 * mm)
            c.line(cx, cy - 4.2 * mm, cx, cy - height / 2)
        else:
            c.rect(cx - width / 2, cy - height / 2, width, height, fill=0)
            c.setLineWidth(1.4)
            c.line(cx - width * 0.38, cy + 1.5 * mm, cx - width * 0.12, cy + 1.5 * mm)
            c.line(cx - width * 0.38, cy - 1.5 * mm, cx - width * 0.12, cy - 1.5 * mm)
            c.setLineWidth(0.9)
        if device_type == "PANEL":
            panel_name, _, service = label.partition(" / ")
            label_x = cx + width * 0.16
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 6.5)
            c.drawCentredString(label_x, cy + 0.5 * mm, panel_name[:24])
            c.setFont(get_pdf_font_name(), 5.5)
            c.drawCentredString(label_x, cy - 2.5 * mm, service[:28])
        elif device_type == "UTILITY":
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 6.5)
            c.drawCentredString(cx, cy + 6 * mm, label[:42])
        else:
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 6.5)
            c.drawString(cx + 7 * mm, cy - 2, label[:42])

    def _draw_ground_symbol(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        topology: ElectricalTopologyModel,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.8)
        c.line(x, y + 16 * mm, x, y + 6 * mm)
        c.line(x - 6 * mm, y + 6 * mm, x + 6 * mm, y + 6 * mm)
        c.line(x - 4 * mm, y + 3.5 * mm, x + 4 * mm, y + 3.5 * mm)
        c.line(x - 2 * mm, y + 1.5 * mm, x + 2 * mm, y + 1.5 * mm)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(), 6)
        c.drawCentredString(x, y - 3 * mm, f"Ground / Earth <= {topology.grounding['earth_resistance_ohm']:g} ohm")

    def _draw_solar_ev_optional(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        topology: ElectricalTopologyModel,
    ) -> None:
        labels = list(topology.optional_equipment)
        if not labels:
            return
        c.setFont(get_pdf_font_name(), 6)
        for idx, label in enumerate(labels):
            c.drawString(x + 6 * mm, y + 20 * mm - idx * 5 * mm, label)

    def _draw_symbol_legend(self, c: pdf_canvas.Canvas, box: tuple[float, float, float, float]) -> None:
        x, y, w, h = box
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.rect(x, y, w, h, fill=0)
        c.setFillColor(HEADER_BG)
        c.rect(x, y + h - 9 * mm, w, 9 * mm, fill=1, stroke=0)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawCentredString(x + w / 2, y + h - 6 * mm, "Electrical System Symbols")
        rows = [
            ("UTILITY", "Utility", "Incoming public supply"),
            ("METER", "Meter", "MEA/PEA energy meter"),
            ("MAIN", "MCCB", "Main breaker"),
            ("BRANCH", "MCB", "Branch circuit breaker"),
            ("PANEL", "MDB/LP", "Distribution panel"),
            ("GROUND", "Ground", "Grounding / earthing"),
            ("LOAD", "Load", "Branch circuit load"),
        ]
        row_y = y + h - 16 * mm
        c.setFont(get_pdf_font_name(), 6)
        for symbol_type, symbol, desc in rows:
            self._draw_legend_symbol(c, x + 12 * mm, row_y + 1.5 * mm, symbol_type)
            c.drawString(x + 21 * mm, row_y, symbol)
            c.drawString(x + 39 * mm, row_y, desc[:27])
            row_y -= 8 * mm

    def _draw_legend_symbol(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        symbol_type: str,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.black)
        c.setLineWidth(0.7)
        if symbol_type == "UTILITY":
            c.line(x - 6 * mm, y, x + 6 * mm, y)
            c.line(x - 5 * mm, y, x - 3.5 * mm, y + 2.5 * mm)
            c.line(x + 5 * mm, y, x + 3.5 * mm, y + 2.5 * mm)
        elif symbol_type == "METER":
            c.circle(x, y, 2.3 * mm, fill=0, stroke=1)
        elif symbol_type in {"MAIN", "BRANCH"}:
            c.line(x - 5 * mm, y, x - 1.5 * mm, y)
            c.circle(x - 1 * mm, y, 0.5 * mm, fill=1, stroke=0)
            c.circle(x + 3 * mm, y, 0.5 * mm, fill=1, stroke=0)
            c.line(x - 0.5 * mm, y + 0.5 * mm, x + 2.2 * mm, y + 2.0 * mm)
            c.line(x + 3.5 * mm, y, x + 6 * mm, y)
        elif symbol_type == "PANEL":
            c.rect(x - 4 * mm, y - 2.5 * mm, 8 * mm, 5 * mm, fill=0)
            c.line(x - 2.5 * mm, y + 0.7 * mm, x + 2.5 * mm, y + 0.7 * mm)
            c.line(x - 2.5 * mm, y - 0.7 * mm, x + 2.5 * mm, y - 0.7 * mm)
        elif symbol_type == "GROUND":
            c.line(x, y + 3 * mm, x, y)
            c.line(x - 3 * mm, y, x + 3 * mm, y)
            c.line(x - 2 * mm, y - 1.2 * mm, x + 2 * mm, y - 1.2 * mm)
            c.line(x - 1 * mm, y - 2.3 * mm, x + 1 * mm, y - 2.3 * mm)
        else:
            c.circle(x, y, 1.4 * mm, fill=0, stroke=1)
            self._draw_arrow(c, x + 1.4 * mm, y, x + 6 * mm, y)

    def _draw_grounding_notes(
        self,
        c: pdf_canvas.Canvas,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
    ) -> None:
        x, y, w, h = box
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.rect(x, y, w, h, fill=0)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawString(x + 4 * mm, y + h - 8 * mm, "Grounding / Protection")
        c.setFont(get_pdf_font_name(), 6)
        lines = [
            f"System: {topology.grounding['system']}",
            f"Earth bar: {topology.grounding['earth_bar']}",
            f"Electrode: {topology.grounding['earth_electrode']}",
            f"Target: <= {topology.grounding['earth_resistance_ohm']:g} ohm",
            topology.grounding["elcb_rcd"],
            f"Demand: {topology.demand_load_va:g} VA",
            f"Connected: {topology.connected_load_va:g} VA",
        ]
        if topology.demand_power_kw is not None:
            lines.append(f"Demand real power: {topology.demand_power_kw:g} kW")
        if topology.connected_power_kw is not None:
            lines.append(f"Connected real power: {topology.connected_power_kw:g} kW")
        yy = y + h - 17 * mm
        for line in lines:
            c.drawString(x + 4 * mm, yy, line[:62])
            yy -= 6 * mm

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        topology: ElectricalTopologyModel,
        *,
        sheet_index: int,
    ) -> None:
        x = 16 * mm
        y = 16 * mm
        tw = w - 32 * mm
        th = 28 * mm
        c.setStrokeColor(colors.black)
        c.rect(x, y, tw, th, fill=0)
        cols = [0, 0.18, 0.36, 0.55, 0.74, 0.88, 1.0]
        for col in cols[1:-1]:
            c.line(x + tw * col, y, x + tw * col, y + th)
        c.line(x, y + th * 0.52, x + tw, y + th * 0.52)
        c.setFont(get_pdf_font_name(bold=True), 6)
        c.drawString(x + 4 * mm, y + th - 8 * mm, "PROJECT")
        c.drawString(x + tw * 0.18 + 4 * mm, y + th - 8 * mm, "PANEL")
        c.drawString(x + tw * 0.36 + 4 * mm, y + th - 8 * mm, "SERVICE")
        c.drawString(x + tw * 0.55 + 4 * mm, y + th - 8 * mm, "LOAD")
        c.drawString(x + tw * 0.74 + 4 * mm, y + th - 8 * mm, "REV")
        c.drawString(x + tw * 0.88 + 4 * mm, y + th - 8 * mm, "SHEET")
        c.setFont(get_pdf_font_name(), 6)
        c.drawString(x + 4 * mm, y + 5 * mm, input_data.project_name[:28])
        c.drawString(x + tw * 0.18 + 4 * mm, y + 5 * mm, topology.panel_id)
        c.drawString(x + tw * 0.36 + 4 * mm, y + 5 * mm, topology.service_type)
        c.drawString(x + tw * 0.55 + 4 * mm, y + 5 * mm, f"{topology.demand_load_va:g} VA")
        c.drawString(x + tw * 0.74 + 4 * mm, y + 5 * mm, f"v{input_data.spec_version}")
        c.drawString(x + tw * 0.88 + 4 * mm, y + 5 * mm, f"E-SLD-{sheet_index}")

    def _draw_schedule_page(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        topology: ElectricalTopologyModel,
        *,
        sheet_index: int,
        sheet_count: int,
    ) -> None:
        c.setFillColor(colors.white)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 16)
        c.drawCentredString(w / 2, h - 22 * mm, "SLD Circuit Detail Schedule")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 28 * mm,
            f"{input_data.project_name} | {topology.panel_id} | Page {sheet_index}/{sheet_count}",
        )

        headers = ["Ckt", "Description", "Phase", "Load VA", "Breaker", "Wire", "Conduit"]
        widths = [16 * mm, 82 * mm, 20 * mm, 25 * mm, 25 * mm, 34 * mm, 35 * mm]
        x = 22 * mm
        y = h - 46 * mm
        self._draw_row(c, x, y, headers, widths, header=True)
        y -= 8 * mm
        for circuit in topology.circuits:
            values = [
                circuit.circuit_id,
                circuit.description[:38],
                circuit.phase,
                f"{circuit.load_va:g}",
                f"{circuit.breaker_type} {circuit.breaker_a:g}A",
                circuit.wire_label,
                circuit.conduit_label,
            ]
            self._draw_row(c, x, y, values, widths)
            y -= 8 * mm

    def _draw_row(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        values: list[str],
        widths: list[float],
        *,
        header: bool = False,
    ) -> None:
        row_h = 8 * mm
        xx = x
        c.setStrokeColor(TEXT_SOFT)
        c.setLineWidth(0.65)
        c.setFillColor(HEADER_BG if header else colors.white)
        c.rect(x, y, sum(widths), row_h, fill=1, stroke=0)
        c.setFont(get_pdf_font_name(bold=header), 6)
        c.setFillColor(TEXT_COLOR)
        for value, width in zip(values, widths, strict=False):
            c.rect(xx, y, width, row_h, fill=0)
            c.drawString(xx + 1.5 * mm, y + 2.5 * mm, str(value)[:45])
            xx += width

    def _draw_arrow(self, c: pdf_canvas.Canvas, x1: float, y1: float, x2: float, y2: float) -> None:
        c.line(x1, y1, x2, y2)
        angle = math.atan2(y2 - y1, x2 - x1)
        size = 3.0
        left = angle + math.pi * 0.82
        right = angle - math.pi * 0.82
        c.line(x2, y2, x2 + size * math.cos(left), y2 + size * math.sin(left))
        c.line(x2, y2, x2 + size * math.cos(right), y2 + size * math.sin(right))

    def _draw_preliminary(self, c: pdf_canvas.Canvas, w: float, h: float) -> None:
        c.saveState()
        c.setFillColor(colors.HexColor("#6B7280"))
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawRightString(
            w - 18 * mm,
            10 * mm,
            "PRELIMINARY ENGINEER HANDOFF - VERIFY BEFORE CONSTRUCTION",
        )
        c.restoreState()
