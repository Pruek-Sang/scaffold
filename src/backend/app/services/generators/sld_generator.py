"""SLD (Single Line Diagram) PDF generator.

The SLD is rendered from an ElectricalTopologyModel so the drawing, labels,
and numbers are the same source values used by LOAD-SCHEDULE.
"""

from __future__ import annotations

import io
import logging
import math

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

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
        topology, _schedule = build_electrical_models(input_data)
        payload = topology.to_payload()

        buf = io.BytesIO()
        w, h = landscape(A3)
        is_prelim = self.is_preliminary(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A3))
        c.setTitle(f"Single Line Diagram - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        self._draw_sheet(c, w, h, input_data, topology)
        if is_prelim:
            self._draw_preliminary(c, w, h)
        c.showPage()

        self._draw_schedule_page(c, w, h, input_data, topology)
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
                "total_demand_va": topology.demand_load_va,
                "connected_load_va": topology.connected_load_va,
                "demand_power_kw": topology.demand_power_kw,
                "connected_power_kw": topology.connected_power_kw,
                "service_type": topology.service_type,
                "panel_id": topology.panel_id,
                "topology_model_hash": payload["model_hash"],
                "source_status": topology.source_status,
                "circuit_ids": [circuit.circuit_id for circuit in topology.circuits],
            },
        )

    def _draw_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        topology: ElectricalTopologyModel,
    ) -> None:
        c.setFillColor(colors.white)
        c.rect(0, 0, w, h, fill=1, stroke=0)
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
            f"Document: SLD | Sheet: E-SLD | Scale: schematic",
        )

        graph_box = (margin + 12 * mm, margin + 46 * mm, w * 0.64, h - 96 * mm)
        legend_box = (w - margin - 78 * mm, h - 142 * mm, 68 * mm, 88 * mm)
        notes_box = (w - margin - 78 * mm, margin + 46 * mm, 68 * mm, 70 * mm)
        self._draw_topology_graph(c, topology, graph_box)
        self._draw_symbol_legend(c, legend_box)
        self._draw_grounding_notes(c, topology, notes_box)
        self._draw_title_block(c, w, h, input_data, topology)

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
        bus_x = x + bw * 0.46
        branch_x = x + bw * 0.82
        node_gap = 27 * mm
        main_nodes = [
            ("UTILITY", "From Electrical Public"),
            ("METER", topology.meter_label),
            ("MAIN", f"Main {topology.main_breaker_a:g}A {topology.voltage_label}"),
            ("PANEL", f"{topology.panel_id} Panel / {topology.service_type}"),
        ]

        c.setFont(get_pdf_font_name(), 8)
        node_points: dict[str, tuple[float, float]] = {}
        for idx, (node_id, label) in enumerate(main_nodes):
            ny = top - idx * node_gap
            node_points[node_id] = (center_x, ny)
            self._draw_node_box(c, center_x, ny, 42 * mm, 10 * mm, label)
            if idx > 0:
                prev_y = top - (idx - 1) * node_gap - 5 * mm
                c.setStrokeColor(colors.black)
                c.line(center_x, prev_y, center_x, ny + 5 * mm)
                self._draw_arrow(c, center_x, ny + 9 * mm, center_x, ny + 5 * mm)

        panel_y = node_points["PANEL"][1]
        c.setStrokeColor(colors.black)
        c.setLineWidth(2.0)
        c.line(bus_x, panel_y + 18 * mm, bus_x, y + 32 * mm)
        c.setLineWidth(0.8)
        c.line(center_x + 21 * mm, panel_y, bus_x, panel_y)
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawCentredString(bus_x, panel_y + 20 * mm, "Branch bus")

        branch_spacing = min(15 * mm, max(7 * mm, (bh - 72 * mm) / max(len(topology.circuits), 1)))
        branch_top = panel_y + 7 * mm
        for index, circuit in enumerate(topology.circuits):
            by = branch_top - index * branch_spacing
            if by < y + 30 * mm:
                by = y + 30 * mm + (index % 3) * 5 * mm
            self._draw_branch(c, bus_x, branch_x, by, circuit)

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
        c.line(bus_x, y, branch_x - 34 * mm, y)
        breaker_x = branch_x - 28 * mm
        c.rect(breaker_x, y - 3 * mm, 8 * mm, 6 * mm, fill=0)
        c.line(breaker_x + 8 * mm, y, branch_x, y)
        self._draw_arrow(c, branch_x - 4 * mm, y, branch_x, y)
        c.setFont(get_pdf_font_name(), 5.7)
        c.drawString(
            branch_x + 2 * mm,
            y + 1.5 * mm,
            f"{circuit.circuit_id} {circuit.description[:24]}",
        )
        c.drawString(
            branch_x + 2 * mm,
            y - 4.0 * mm,
            f"{circuit.breaker_type} {circuit.breaker_a:g}A | {circuit.wire_label} | "
            f"{circuit.load_va:g}VA | {circuit.phase}",
        )

    def _draw_node_box(
        self,
        c: pdf_canvas.Canvas,
        cx: float,
        cy: float,
        width: float,
        height: float,
        label: str,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.roundRect(cx - width / 2, cy - height / 2, width, height, 2 * mm, fill=0)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 6.5)
        c.drawCentredString(cx, cy - 2, label[:42])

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
        labels = []
        if any("solar" in circuit.load_type.lower() or "pv" in circuit.description.lower() for circuit in topology.circuits):
            labels.append("PV inverter tie-in")
        if any("ev" in circuit.load_type.lower() or "ev" in circuit.description.lower() for circuit in topology.circuits):
            labels.append("EV charger dedicated circuit")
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
            ("Utility", "Incoming public supply"),
            ("Meter", "MEA/PEA energy meter"),
            ("MCCB", "Main breaker"),
            ("MCB", "Branch circuit breaker"),
            ("MDB/LP", "Distribution panel"),
            ("Ground", "Grounding / earthing"),
            ("Load", "Branch circuit load"),
        ]
        row_y = y + h - 16 * mm
        c.setFont(get_pdf_font_name(), 6)
        for symbol, desc in rows:
            c.line(x + 5 * mm, row_y + 1.5 * mm, x + 18 * mm, row_y + 1.5 * mm)
            c.rect(x + 10 * mm, row_y - 1.5 * mm, 4 * mm, 5 * mm, fill=0)
            c.drawString(x + 21 * mm, row_y, symbol)
            c.drawString(x + 39 * mm, row_y, desc[:27])
            row_y -= 8 * mm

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
        c.drawString(x + tw * 0.88 + 4 * mm, y + 5 * mm, "E-SLD")

    def _draw_schedule_page(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        topology: ElectricalTopologyModel,
    ) -> None:
        c.setFillColor(colors.white)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 16)
        c.drawCentredString(w / 2, h - 22 * mm, "SLD Circuit Detail Schedule")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(w / 2, h - 28 * mm, f"{input_data.project_name} | {topology.panel_id}")

        headers = ["Ckt", "Description", "Phase", "Load VA", "Breaker", "Wire", "Conduit"]
        widths = [16 * mm, 82 * mm, 20 * mm, 25 * mm, 25 * mm, 34 * mm, 35 * mm]
        x = 22 * mm
        y = h - 46 * mm
        self._draw_row(c, x, y, headers, widths, header=True)
        y -= 8 * mm
        for circuit in topology.circuits[:28]:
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
        c.setStrokeColor(LINE_COLOR)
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
        c.setFillColorRGB(0.55, 0.55, 0.55, alpha=0.13)
        c.setFont(get_pdf_font_name(bold=True), 72)
        c.translate(w / 2, h / 2)
        c.rotate(35)
        c.drawCentredString(0, 0, "PRELIMINARY")
        c.restoreState()
