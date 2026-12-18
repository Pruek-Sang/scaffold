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
from reportlab.lib.pagesizes import A0, A1, A2, A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.cross_artifact_trace import build_electrical_artifact_trace
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.electrical_models import (
    LOAD_CLASS_THAI,
    ElectricalCircuitModel,
    ElectricalDeviceModel,
    ElectricalTopologyModel,
    build_electrical_models,
)
from app.services.generators.electrical_symbol_registry import (
    ElectricalSymbolDefinition,
    SLD_PAPER_UNITS_MM,
    get_electrical_symbol,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf

logger = logging.getLogger("scaffold.generators.sld")

GOLD = colors.HexColor("#111827")
PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
MAX_DIAGRAM_CIRCUITS_PER_PAGE = 6
MAX_SCHEDULE_CIRCUITS_PER_PAGE = 18
SLD_TEXT_SIZE_PT = 10.2
SLD_TEXT_LEADING = 4.8 * mm
GROUNDING_NOTE_HEIGHT = 88 * mm
GROUNDING_NOTE_CAPACITY = math.floor((GROUNDING_NOTE_HEIGHT - 23 * mm) / SLD_TEXT_LEADING) + 1


def _load_type_label(value: str) -> str:
    labels = {"air_conditioner": "Air conditioner", "water_heater": "Water heater",
              "ev_charger": "EV charger", "water_pump": "Water pump"}
    return labels.get(value, value.replace("_", " "))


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
        schedule_widths = self._source_schedule_widths(c, topology)
        for paper in (A3, A2, A1, A0):
            w, h = landscape(paper)
            if sum(schedule_widths) <= w - 44 * mm:
                c.setPageSize((w, h))
                break
        else:
            raise ValueError("SLD schedule exceeds readable standard-paper capacity")
        c.setTitle(f"Single Line Diagram - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        note_messages = list(topology.summary_note_messages.values())
        note_font = get_pdf_font_name()
        narrow_word_fits = all(c.stringWidth(word, note_font, SLD_TEXT_SIZE_PT) <= 60 * mm
                              for message in note_messages for word in message.split())
        narrow_notes = [line for message in note_messages for line in self._wrap_text(c, message, 60 * mm)] if narrow_word_fits else []
        needs_note_sheets = not narrow_word_fits or len(narrow_notes) > GROUNDING_NOTE_CAPACITY
        grounding_chunks: list[list[str]] = []
        if needs_note_sheets:
            full_notes = [line for message in note_messages for line in self._wrap_text(c, message, w - 52 * mm)]
            capacity = math.floor((h - 110 * mm) / SLD_TEXT_LEADING)
            grounding_chunks = [full_notes[index:index + capacity] for index in range(0, len(full_notes), capacity)]

        diagram_chunks = [
            topology.circuits[index : index + MAX_DIAGRAM_CIRCUITS_PER_PAGE]
            for index in range(0, len(topology.circuits), MAX_DIAGRAM_CIRCUITS_PER_PAGE)
        ]
        schedule_chunks: list[list[ElectricalCircuitModel]] = []
        current: list[ElectricalCircuitModel] = []
        warning_lines = self._solar_warning_lines(c, topology, w - 52 * mm)
        schedule_height = h - 140 * mm - len(warning_lines) * SLD_TEXT_LEADING
        remaining_height = schedule_height
        for circuit in topology.circuits:
            row_height = self._row_height(
                c, self._schedule_values(circuit), schedule_widths
            )
            if current and (
                row_height > remaining_height
                or len(current) >= MAX_SCHEDULE_CIRCUITS_PER_PAGE
            ):
                schedule_chunks.append(current)
                current = []
                remaining_height = schedule_height
            if row_height > remaining_height:
                raise ValueError(
                    f"SLD schedule row exceeds paper capacity: {circuit.circuit_id}"
                )
            current.append(circuit)
            remaining_height -= row_height
        if current:
            schedule_chunks.append(current)
        for page_index, circuits in enumerate(diagram_chunks, start=1):
            if page_index > 1:
                c.showPage()
            page_topology = self._page_topology(topology, circuits)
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
                column_widths=schedule_widths,
                title_sheet_index=len(diagram_chunks) + page_index,
                total_circuit_count=len(topology.circuits),
            )
            if is_prelim:
                self._draw_preliminary(c, w, h)
        for page_index, lines in enumerate(grounding_chunks, start=1):
            c.showPage()
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 16)
            c.drawString(26 * mm, h - 28 * mm, "SLD Grounding / Protection Continuation")
            c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
            c.drawString(26 * mm, h - 38 * mm, f"Note sheet {page_index}/{len(grounding_chunks)} | Panel {topology.panel_id}")
            for index, line in enumerate(lines):
                c.drawString(26 * mm, h - 52 * mm - index * SLD_TEXT_LEADING, line)
            self._draw_title_block(c, w, h, input_data, topology,
                                   sheet_index=len(diagram_chunks) + len(schedule_chunks) + page_index)
            if is_prelim:
                self._draw_preliminary(c, w, h)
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
                "circuit_count": len(topology.circuits),
                "branch_count": len(topology.circuits),
                "main_breaker_a": topology.main_breaker_a,
                "main_current_a": topology.main_current_a,
                "main_current_basis": topology.main_current_basis,
                "total_demand_va": topology.demand_load_va,
                "connected_load_va": topology.connected_load_va,
                "phase_demand_totals_va": dict(topology.phase_demand_totals_va),
                "phase_demand_currents_a": dict(topology.phase_demand_currents_a),
                "demand_power_kw": topology.demand_power_kw,
                "connected_power_kw": topology.connected_power_kw,
                "service_type": topology.service_type,
                "panel_id": topology.panel_id,
                "topology_model_hash": payload["model_hash"],
                "source_status": topology.source_status,
                "circuit_ids": [circuit.circuit_id for circuit in topology.circuits],
                "optional_equipment": list(topology.optional_equipment),
                "formal_device_types": sorted(
                    {device.semantic_type for device in topology.devices}
                ),
                "formal_symbol_count": len(topology.devices),
                "formal_connection_count": len(topology.connections),
                "topology_devices": payload["devices"],
                "topology_connections": payload["connections"],
                "solar": dict(topology.solar),
                "diagram_sheet_count": len(diagram_chunks),
                "schedule_sheet_count": len(schedule_chunks),
                "grounding_sheet_count": len(grounding_chunks),
                "sheet_count": len(diagram_chunks) + len(schedule_chunks) + len(grounding_chunks),
                "paper_size_mm": [w / mm, h / mm],
                "electrical_artifact_trace": artifact_trace,
            },
        )

    @staticmethod
    def _page_topology(
        topology: ElectricalTopologyModel,
        circuits: list[ElectricalCircuitModel],
    ) -> ElectricalTopologyModel:
        """Keep shared equipment plus only branch devices rendered on this sheet."""

        circuit_ids = {circuit.circuit_id for circuit in circuits}
        devices = [
            device
            for device in topology.devices
            if not device.attributes.get("circuit_id")
            or str(device.attributes.get("circuit_id")) in circuit_ids
        ]
        device_ids = {device.device_id for device in devices}
        connections = [
            connection
            for connection in topology.connections
            if connection.from_device_id in device_ids
            and connection.to_device_id in device_ids
        ]
        return replace(
            topology,
            circuits=circuits,
            devices=devices,
            connections=connections,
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
        notes_box = (w - margin - 78 * mm, margin + 46 * mm, 68 * mm, GROUNDING_NOTE_HEIGHT)
        self._draw_topology_graph(c, topology, graph_box)
        self._draw_symbol_legend(c, legend_box, topology)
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

        device_by_id = {device.device_id: device for device in topology.devices}
        circuit_by_id = {circuit.circuit_id: circuit for circuit in topology.circuits}
        positions, scales = self._topology_layout(topology, box)
        port_points: dict[tuple[str, str], tuple[float, float]] = {}
        for device_id, position in positions.items():
            device = device_by_id[device_id]
            x_scale, y_scale = scales[device_id]
            definition = get_electrical_symbol(device.semantic_type)
            for port in definition.ports:
                port_points[(device_id, port.name)] = (
                    position[0] + port.x * x_scale,
                    position[1] + port.y * y_scale,
                )

        branch_port = port_points[("PANEL-BUS", "branch")]
        branch_xs = [
            port_points[(edge.to_device_id, edge.to_port)][0]
            for edge in topology.connections
            if edge.from_device_id == "PANEL-BUS"
            and edge.to_device_id.startswith("BREAKER-")
        ]
        if branch_xs:
            # Branch starts must touch real, contiguous distribution-bus ink.
            self._draw_connection(
                c,
                (min(branch_port[0], *branch_xs), branch_port[1]),
                (max(branch_port[0], *branch_xs), branch_port[1]),
                dashed=False,
            )
        for connection in topology.connections:
            start = port_points[(connection.from_device_id, connection.from_port)]
            end = port_points[(connection.to_device_id, connection.to_port)]
            if (
                connection.connection_id.startswith("EDGE-CIRCUIT-")
                and connection.to_port == "incoming"
            ):
                start = (end[0], port_points[("PANEL-BUS", "branch")][1])
            self._draw_connection(
                c, start, end, dashed=connection.line_style == "dashed"
            )

        for device_id, position in positions.items():
            device = device_by_id[device_id]
            x_scale, y_scale = scales[device_id]
            self._draw_registry_symbol(
                c,
                position[0],
                position[1],
                get_electrical_symbol(device.semantic_type),
                x_scale=x_scale,
                y_scale=y_scale,
            )
            self._draw_device_label(
                c, device, position, scales[device_id],
                circuit_by_id.get(str(device.attributes.get("circuit_id") or "")),
            )

    def _topology_layout(
        self,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
    ) -> tuple[
        dict[str, tuple[float, float]],
        dict[str, tuple[float, float]],
    ]:
        x, y, bw, bh = box
        center_x = x + bw * 0.5
        panel_y = y + bh * 0.57
        positions: dict[str, tuple[float, float]] = {}
        scales: dict[str, tuple[float, float]] = {}

        incoming_ids = (
            "UTILITY",
            "INCOMING-FUSE",
            "METER",
            "CT",
            "MAIN-BREAKER",
            "PANEL-BUS",
        )
        top = y + bh - 15 * mm
        incoming_gap = max(10 * mm, min(14 * mm, (top - panel_y) / 5))
        inventory_ids = {device.device_id for device in topology.devices}
        for index, device_id in enumerate(incoming_ids):
            if device_id not in inventory_ids:
                continue
            positions[device_id] = (center_x, top - index * incoming_gap)
            scales[device_id] = (
                (25 * mm, 4.5 * mm)
                if device_id == "PANEL-BUS"
                else (4.5 * mm, 4.5 * mm)
            )

        if "PHASE-INDICATOR" in inventory_ids:
            positions["PHASE-INDICATOR"] = (x + bw * 0.72, panel_y + 8 * mm)
            scales["PHASE-INDICATOR"] = (4 * mm, 4 * mm)
        positions["NEUTRAL-BUS"] = (x + bw * 0.72, panel_y + 38 * mm)
        scales["NEUTRAL-BUS"] = (8 * mm, 3 * mm)
        positions["GROUND-BUS"] = (x + bw * 0.80, panel_y + 38 * mm)
        scales["GROUND-BUS"] = (8 * mm, 3 * mm)
        positions["EARTH"] = (x + bw * 0.80, panel_y + 20 * mm)
        scales["EARTH"] = (4 * mm, 4 * mm)

        circuits_per_row = min(12, max(1, len(topology.circuits)))
        row_count = math.ceil(len(topology.circuits) / circuits_per_row)
        branch_left = x + 12 * mm
        branch_right = x + bw - 26 * mm
        branch_width = branch_right - branch_left
        row_gap = 38 * mm if row_count > 1 else 0.0
        first_bus_y = panel_y - 13 * mm
        for index, circuit in enumerate(topology.circuits):
            row = index // circuits_per_row
            column = index % circuits_per_row
            row_size = min(
                circuits_per_row, len(topology.circuits) - row * circuits_per_row
            )
            step = branch_width / max(row_size, 1)
            branch_x = branch_left + step * (column + 0.5)
            bus_y = first_bus_y - row * row_gap
            breaker_id = f"BREAKER-{circuit.circuit_id}"
            positions[breaker_id] = (branch_x, bus_y - 8 * mm)
            scales[breaker_id] = (3.5 * mm, 3 * mm)
            load_id = f"LOAD-{circuit.circuit_id}"
            load_y = bus_y - (25 * mm if circuit.has_separate_rcd else 18 * mm)
            positions[load_id] = (branch_x, load_y)
            scales[load_id] = (3.5 * mm, 3.5 * mm)
            if circuit.has_separate_rcd:
                rcd_id = f"RCD-{circuit.circuit_id}"
                positions[rcd_id] = (branch_x, bus_y - 16 * mm)
                scales[rcd_id] = (3.5 * mm, 3 * mm)

        solar_ids = [
            device.device_id
            for device in topology.devices
            if device.device_id.startswith("PV-")
        ]
        if solar_ids:
            solar_y = panel_y + 30 * mm
            solar_left = x + 10 * mm
            solar_step = min(15 * mm, bw * 0.22 / max(len(solar_ids), 1))
            for index, device_id in enumerate(solar_ids):
                positions[device_id] = (solar_left + index * solar_step, solar_y)
                scales[device_id] = (4.5 * mm, 4 * mm)

        missing = {device.device_id for device in topology.devices} - set(positions)
        if missing:
            raise ValueError(
                f"SLD layout has no position for devices: {sorted(missing)}"
            )
        for device in topology.devices:
            unit = SLD_PAPER_UNITS_MM[device.semantic_type] * mm
            scales[device.device_id] = (unit, unit)
        return positions, scales

    def _draw_connection(
        self,
        c: pdf_canvas.Canvas,
        start: tuple[float, float],
        end: tuple[float, float],
        *,
        dashed: bool,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.75)
        c.setDash(3, 2) if dashed else c.setDash()
        midpoint_y = (start[1] + end[1]) / 2
        path = c.beginPath()
        path.moveTo(start[0], start[1])
        path.lineTo(start[0], midpoint_y)
        path.lineTo(end[0], midpoint_y)
        path.lineTo(end[0], end[1])
        c.drawPath(path, fill=0, stroke=1)
        c.setDash()

    def _draw_device_label(
        self,
        c: pdf_canvas.Canvas,
        device: ElectricalDeviceModel,
        position: tuple[float, float],
        scale: tuple[float, float],
        circuit: ElectricalCircuitModel | None = None,
    ) -> None:
        x, y = position
        x_scale, y_scale = scale
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), SLD_TEXT_SIZE_PT)
        if device.semantic_type in {"branch_breaker", "rcd", "load_terminal"}:
            if device.semantic_type == "branch_breaker":
                circuit_id = str(device.attributes.get("circuit_id") or "")
                breaker = (
                    circuit.breaker_display_type if circuit is not None
                    else str(device.attributes.get("breaker_type") or "")
                )
                breaker_a = device.attributes.get("breaker_a")
                if isinstance(breaker_a, (int, float)):
                    # Stack rating and protection type across two compact lines at full
                    # SLD_TEXT_SIZE_PT so branch labels never clip adjacent vertical feeders
                    # or the right graph border while keeping circuit_id prefix intact.
                    label_x = x + x_scale + 0.7 * mm
                    c.drawString(label_x, y + 1.8 * mm, f"{circuit_id} {breaker_a:g}A")
                    if breaker:
                        c.drawString(label_x, y - 3.0 * mm, breaker)
                else:
                    c.drawString(x + x_scale + 0.7 * mm, y + 0.5 * mm, device.label)
            elif device.semantic_type == "rcd":
                c.drawString(x + x_scale + 0.7 * mm, y, device.label)
            else:
                attributes = device.attributes
                data_label = (
                    f"LOAD {attributes.get('circuit_id', '')} {_load_type_label(str(attributes.get('load_type', '')))} | CIRCUIT DETAIL | "
                    f"{attributes.get('phase', '')} | "
                    f"{attributes.get('wire_label', '')} | "
                    f"{attributes.get('conduit_label', '')} | "
                    f"{attributes.get('load_va', '')} VA"
                )
                if circuit is not None:
                    data_label += f" | {LOAD_CLASS_THAI[circuit.load_class]}"
                c.saveState()
                c.translate(x + 1.2 * mm, y - y_scale - 1.5 * mm)
                c.rotate(-90)
                for index, line in enumerate(
                    self._wrap_text(c, data_label, 55 * mm, bold=True)
                ):
                    c.drawString(0, -index * SLD_TEXT_LEADING, line)
                c.restoreState()
        elif device.device_id.startswith("PV-"):
            c.saveState()
            # Keep PV captions above both the earth return and the feeder bus.
            # The A3 graph has room for two 42 mm lines per PV symbol.
            lines = self._wrap_text(c, device.label, 42 * mm, bold=True)
            c.translate(x + 1.0 * mm, y + max(y_scale, 4 * mm) + 2.5 * mm)
            c.rotate(-90)
            for index, line in enumerate(lines):
                offset = ((len(lines) - 1) / 2 - index) * SLD_TEXT_LEADING
                c.drawRightString(0, offset, line)
            c.restoreState()
        elif device.semantic_type == "main_breaker":
            title, separator, warning = device.label.partition(" (")
            c.drawString(x + x_scale + 1.5 * mm, y - 1.5 * mm, title)
            if separator:
                label = warning.rstrip(")")
                if label == "TYPE NEEDS ENGINEER INPUT":
                    label = "รอวิศวกรระบุชนิดเมน"
                c.drawString(x + x_scale + 1.5 * mm, y - 6.3 * mm, label)
        elif device.semantic_type == "panel_bus":
            # Branch drops leave below the bus. Keep its caption above the
            # distribution line so the breaker feeds remain visibly continuous.
            c.drawString(x + x_scale + 1.5 * mm, y + 3.0 * mm, device.label)
        else:
            c.drawString(x + x_scale + 1.5 * mm, y - 1.5 * mm, device.label)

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
            f"{circuit.breaker_display_type} {circuit.breaker_a:g}A | {circuit.wire_label} | "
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

    def _draw_registry_symbol(
        self,
        c: pdf_canvas.Canvas,
        cx: float,
        cy: float,
        definition: ElectricalSymbolDefinition,
        *,
        x_scale: float,
        y_scale: float,
    ) -> None:
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.setLineWidth(0.8)
        for primitive in definition.primitives:
            c.setDash(2, 2) if primitive.dashed else c.setDash()
            if primitive.kind == "line" and len(primitive.points) == 2:
                start, end = primitive.points
                c.line(
                    cx + start[0] * x_scale,
                    cy + start[1] * y_scale,
                    cx + end[0] * x_scale,
                    cy + end[1] * y_scale,
                )
            elif primitive.kind == "circle":
                c.circle(
                    cx,
                    cy,
                    primitive.radius * min(x_scale, y_scale),
                    fill=0,
                    stroke=1,
                )
            elif primitive.kind == "rect":
                width = primitive.width * x_scale
                height = primitive.height * y_scale
                c.rect(
                    cx - width / 2,
                    cy - height / 2,
                    width,
                    height,
                    fill=0,
                    stroke=1,
                )
            else:
                raise ValueError(
                    f"Unsupported symbol primitive {primitive.kind!r} for "
                    f"{definition.semantic_type}."
                )
        c.setDash()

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
        c.drawCentredString(
            x,
            y - 3 * mm,
            f"Ground / Earth <= {topology.grounding['earth_resistance_ohm']:g} ohm",
        )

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

    def _draw_symbol_legend(
        self, c: pdf_canvas.Canvas, box: tuple[float, float, float, float], topology: ElectricalTopologyModel,
    ) -> None:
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
            ("utility_supply", "Utility"),
            ("fuse", "Fuse"),
            ("energy_meter", "Meter"),
            ("current_transformer", "CT"),
            ("main_breaker", "MCCB"),
            ("panel_bus", "MDB bus"),
            ("branch_breaker", "/".join(sorted({c.breaker_type for c in topology.circuits}))),
            ("rcd", "RCD"),
            ("load_terminal", "Load"),
            ("pv_array", "PV array"),
            ("inverter", "Inverter"),
            ("earth", "Earth"),
        ]
        row_y = y + h - 16 * mm
        for symbol_type, label in rows:
            definition = get_electrical_symbol(symbol_type)
            self._draw_registry_symbol(
                c,
                x + 12 * mm,
                row_y + 1.2 * mm,
                definition,
                x_scale=2.8 * mm,
                y_scale=2.4 * mm,
            )
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(), 5.4)
            c.drawString(x + 19 * mm, row_y, label)
            c.drawString(x + 38 * mm, row_y, definition.label[:26])
            row_y -= 5.8 * mm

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
        c.setFont(get_pdf_font_name(bold=True), SLD_TEXT_SIZE_PT)
        c.drawString(x + 4 * mm, y + h - 8 * mm, "Grounding / Protection")
        c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
        messages = list(topology.summary_note_messages.values())
        font = get_pdf_font_name()
        fits_words = all(c.stringWidth(word, font, SLD_TEXT_SIZE_PT) <= w - 8 * mm
                         for message in messages for word in message.split())
        lines = [line for message in messages for line in self._wrap_text(c, message, w - 8 * mm)] if fits_words else []
        if not fits_words or len(lines) > GROUNDING_NOTE_CAPACITY:
            lines = ["See grounding note sheets"]
        yy = y + h - 17 * mm
        for line in lines:
            c.drawString(x + 4 * mm, yy, line)
            yy -= SLD_TEXT_LEADING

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
        proj_font = get_pdf_font_name()
        c.setFont(proj_font, 6)
        project_code = input_data.project_code or input_data.project_name[:28]
        max_width = tw * 0.18 - 8 * mm
        code_line = ""
        code_lines: list[str] = []
        for character in project_code:
            if code_line and c.stringWidth(code_line + character, proj_font, 6) > max_width:
                code_lines.append(code_line)
                code_line = ""
            code_line += character
        if code_line:
            code_lines.append(code_line)
        for index, line in enumerate(code_lines):
            offset = (5.0 + (len(code_lines) - 1) * 1.5 - index * 3.0) * mm
            c.drawString(x + 4 * mm, y + offset, line)
        c.drawString(x + tw * 0.18 + 4 * mm, y + 5 * mm, topology.panel_id)
        c.drawString(x + tw * 0.36 + 4 * mm, y + 5 * mm, topology.service_type)
        c.drawString(
            x + tw * 0.55 + 4 * mm, y + 5 * mm, f"{topology.demand_load_va:g} VA"
        )
        from app.services.generators.pdf_design_system import short_audit_ref

        run_ref = short_audit_ref(str(input_data.design_run_id)) if input_data.design_run_id else ""
        rev_label = f"v{input_data.spec_version}" if not run_ref or run_ref == "REF: SCAFFOLD" else f"v{input_data.spec_version} · {run_ref}"
        c.drawString(x + tw * 0.74 + 4 * mm, y + 5 * mm, rev_label)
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
        column_widths: list[float],
        title_sheet_index: int | None = None,
        total_circuit_count: int | None = None,
    ) -> None:
        c.setFillColor(colors.white)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setStrokeColor(TEXT_SOFT)
        c.setLineWidth(0.8)
        c.rect(12 * mm, 12 * mm, w - 24 * mm, h - 24 * mm, fill=0, stroke=1)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 16)
        c.drawCentredString(w / 2, h - 22 * mm, "SLD Circuit Detail Schedule")
        c.setFont(get_pdf_font_name(), 8)
        c.drawCentredString(
            w / 2,
            h - 28 * mm,
            f"{input_data.project_name} | {topology.panel_id} | Page {sheet_index}/{sheet_count}",
        )

        headers = [
            "Ckt",
            "Description",
            "Type",
            "Ph",
            "P",
            "Conn VA",
            "Dem VA",
            "I (A)",
            "CB AT",
            "IC kA",
            "Wire",
            "C",
            "G mm2",
            "Conduit",
            "L m",
            "VD %",
            "RCD",
        ]
        widths = column_widths
        if sum(widths) > w - 44 * mm:
            raise ValueError("SLD schedule columns exceed their selected paper")
        x = 22 * mm
        y = h - 46 * mm
        header_height = self._row_height(c, headers, widths, header=True)
        self._draw_row(c, x, y, headers, widths, header=True)
        for circuit in topology.circuits:
            values = self._schedule_values(circuit)
            row_height = self._row_height(c, values, widths)
            y -= row_height
            self._draw_row(c, x, y, values, widths)

        # Header extends upward; body rows grow downward by their measured height.
        warning_lines = self._solar_warning_lines(c, topology, w - 52 * mm)
        body_bottom = 90 * mm + len(warning_lines) * SLD_TEXT_LEADING
        if y < body_bottom or y + header_height > h - 28 * mm:
            raise ValueError("SLD schedule overlaps its summary or heading")
        if warning_lines:
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
            for index, line in enumerate(warning_lines):
                c.drawString(
                    26 * mm, body_bottom - 4 * mm - index * SLD_TEXT_LEADING, line
                )
        summary_y = 48 * mm
        summary_h = 38 * mm
        summary_w = w - 44 * mm
        self._draw_schedule_summary(
            c,
            topology,
            (22 * mm, summary_y, summary_w, summary_h),
            total_circuit_count=total_circuit_count,
        )
        self._draw_title_block(
            c,
            w,
            h,
            input_data,
            topology,
            sheet_index=title_sheet_index if title_sheet_index is not None else sheet_index,
        )

    @staticmethod
    def _schedule_widths() -> list[float]:
        return [
            13 * mm,
            43 * mm,
            27 * mm,
            10 * mm,
            8 * mm,
            19 * mm,
            19 * mm,
            14 * mm,
            20 * mm,
            14 * mm,
            40 * mm,
            11 * mm,
            14 * mm,
            27 * mm,
            13 * mm,
            13 * mm,
            26 * mm,
        ]

    def _source_schedule_widths(
        self, c: pdf_canvas.Canvas, topology: ElectricalTopologyModel,
    ) -> list[float]:
        widths = self._schedule_widths()
        font = get_pdf_font_name()
        for circuit in topology.circuits:
            for index, value in enumerate(self._schedule_values(circuit)):
                for word in value.split():
                    widths[index] = max(widths[index], c.stringWidth(word, font, SLD_TEXT_SIZE_PT) + 2.2 * mm)
        return widths

    def _solar_warning_lines(
        self, c: pdf_canvas.Canvas, topology: ElectricalTopologyModel, width: float
    ) -> list[str]:
        return [
            line
            for message in topology.solar_limitation_messages
            for line in self._wrap_text(c, message, width)
        ]

    @staticmethod
    def _schedule_values(circuit: ElectricalCircuitModel) -> list[str]:
        return [
            circuit.circuit_id,
            circuit.description,
            _load_type_label(circuit.load_type),
            circuit.phase,
            f"{circuit.poles}",
            f"{circuit.load_va:g}",
            f"{circuit.demand_load_va:g}",
            f"{circuit.current_a:.2f}",
            f"{circuit.breaker_display_type} {circuit.breaker_a:g}A",
            f"{circuit.ic_ka:g}",
            circuit.wire_label,
            f"{circuit.conductor_count}",
            f"{circuit.ground_wire_mm2:g}",
            circuit.conduit_label,
            f"{circuit.route_length_m:g}"
            if circuit.route_length_m is not None
            else "N/A",
            f"{circuit.voltage_drop_pct:.2f}"
            if circuit.voltage_drop_pct is not None
            else "N/A",
            circuit.rcd_type if circuit.requires_rcd else "NONE",
        ]

    def _draw_schedule_summary(
        self,
        c: pdf_canvas.Canvas,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
        *,
        total_circuit_count: int | None = None,
    ) -> None:
        x, y, w, h = box
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.white)
        c.rect(x, y, w, h, fill=1, stroke=1)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 7)
        c.drawString(x + 4 * mm, y + h - 7 * mm, "Panel / Load Summary")
        c.setFont(get_pdf_font_name(), 6)
        page_rows = len(topology.circuits)
        total_rows = total_circuit_count if total_circuit_count is not None else page_rows
        circuit_rows_text = (
            f"{page_rows} on sheet ({total_rows} total)"
            if total_rows > page_rows
            else str(total_rows)
        )
        rows = [
            ("Service", topology.service_type),
            ("Panel", topology.panel_id),
            ("Main breaker", f"{topology.main_breaker_a:g} A"),
            ("Connected load", f"{topology.connected_load_va:g} VA"),
            ("Demand load", f"{topology.demand_load_va:g} VA"),
            ("Circuit rows", circuit_rows_text),
        ]
        column_width = w / 2.0
        for index, (label, value) in enumerate(rows):
            column = index % 2
            row = index // 2
            xx = x + 4 * mm + column * column_width
            yy = y + h - 15 * mm - row * 7 * mm
            c.setFont(get_pdf_font_name(bold=True), 5.8)
            c.drawString(xx, yy, f"{label}:")
            c.setFont(get_pdf_font_name(), 5.8)
            c.drawString(xx + 25 * mm, yy, value[:34])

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
        row_h = self._row_height(c, values, widths, header=header)
        xx = x
        c.setStrokeColor(TEXT_SOFT)
        c.setLineWidth(0.65)
        c.setFillColor(HEADER_BG if header else colors.white)
        c.rect(x, y, sum(widths), row_h, fill=1, stroke=0)
        font_name = get_pdf_font_name(bold=header)
        c.setFillColor(TEXT_COLOR)
        for value, width in zip(values, widths, strict=False):
            c.rect(xx, y, width, row_h, fill=0)
            lines = self._wrap_text(c, str(value), width - 2.2 * mm, bold=header)
            c.setFont(font_name, SLD_TEXT_SIZE_PT)
            for index, line in enumerate(lines):
                c.drawString(
                    xx + 1.1 * mm, y + row_h - 4 * mm - index * SLD_TEXT_LEADING, line
                )
            xx += width

    @staticmethod
    def _wrap_text(
        c: pdf_canvas.Canvas, text: str, width: float, *, bold: bool = False
    ) -> list[str]:
        font = get_pdf_font_name(bold=bold)
        lines: list[str] = []
        current = ""
        for word in text.split():
            if c.stringWidth(word, font, SLD_TEXT_SIZE_PT) > width:
                raise ValueError(
                    f"SLD word does not fit readable paper width: {word!r}"
                )
            candidate = f"{current} {word}" if current else word
            if current and c.stringWidth(candidate, font, SLD_TEXT_SIZE_PT) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        return [*lines, current] if current else lines or [""]

    def _row_height(
        self,
        c: pdf_canvas.Canvas,
        values: list[str],
        widths: list[float],
        *,
        header: bool = False,
    ) -> float:
        count = max(
            len(self._wrap_text(c, str(value), width - 2.2 * mm, bold=header))
            for value, width in zip(values, widths, strict=True)
        )
        return float(max(8 * mm, (count - 1) * SLD_TEXT_LEADING + 8 * mm))

    def _draw_arrow(
        self, c: pdf_canvas.Canvas, x1: float, y1: float, x2: float, y2: float
    ) -> None:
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
