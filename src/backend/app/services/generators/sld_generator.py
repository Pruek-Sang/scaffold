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
from reportlab.lib.pagesizes import A0, A1, A2, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.cross_artifact_trace import build_electrical_artifact_trace
from app.services.generators.artifact_render import CONSTRUCTION_NOTICE, render_source_date_label, render_source_time
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.document_labels import short_ids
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
from app.services.generators.sld_supply_sheet import draw_supply_page, supply_pages

logger = logging.getLogger("scaffold.generators.sld")

PANEL_BG2 = colors.white
TEXT_COLOR = colors.HexColor("#111827")
TEXT_SOFT = colors.HexColor("#374151")
LINE_COLOR = colors.HexColor("#D1D5DB")
HEADER_BG = colors.HexColor("#F3F4F6")
MAX_BAYS_PER_ROW = 14
# A1 holds at most 39 single-line rows. Measured height governs smaller sheets.
MAX_SCHEDULE_CIRCUITS_PER_PAGE = 40
SLD_TEXT_SIZE_PT = 14.0
FEEDER_MIN_PT = 15.0
FEEDER_MAX_PT = 26.0
SCHEDULE_PT = 17.0
SCHEDULE_LEADING = 8.1 * mm
SLD_TEXT_LEADING = 6.8 * mm


def _load_type_label(value: str) -> str:
    labels = {"air_conditioner": "Air conditioner", "water_heater": "Water heater",
              "ev_charger": "EV charger", "water_pump": "Water pump",
              "ventilation_fan": "Exhaust fan"}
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
        """Generate a landscape SLD from the electrical topology model."""
        topology, schedule = build_electrical_models(input_data)
        payload = topology.to_payload()
        artifact_trace = build_electrical_artifact_trace(topology, schedule)

        buf = io.BytesIO()
        w, h = landscape(A2)
        is_prelim = self.is_preliminary(input_data.spec_json)
        c = pdf_canvas.Canvas(buf, pagesize=landscape(A2))
        schedule_widths = self._source_schedule_widths(c, topology)
        for paper in (A2, A1, A0):
            w, h = landscape(paper)
            capacity = self._row_capacity(c, topology, w, h)
            if capacity and sum(schedule_widths) <= w - 44 * mm:
                c.setPageSize((w, h))
                break
        else:
            raise ValueError("SLD schedule exceeds readable standard-paper capacity")
        scale = (w - 44 * mm) / sum(schedule_widths)
        schedule_widths = [value * scale for value in schedule_widths]
        c.setTitle(f"Single Line Diagram - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        note_messages = list(topology.summary_note_messages.values())
        needs_note_sheets = not self._note_columns(c, topology, w)
        grounding_chunks: list[list[str]] = []
        if needs_note_sheets:
            full_notes = [line for message in note_messages for line in self._wrap_text(c, message, w - 52 * mm)]
            note_capacity = math.floor((h - 110 * mm) / SLD_TEXT_LEADING)
            grounding_chunks = [full_notes[index:index + note_capacity] for index in range(0, len(full_notes), note_capacity)]

        rows = math.ceil(len(topology.circuits) / capacity)
        per_row = math.ceil(len(topology.circuits) / rows)
        per_sheet = 2 * per_row
        diagram_chunks = [
            topology.circuits[index : index + per_sheet]
            for index in range(0, len(topology.circuits), per_sheet)
        ]
        schedule_chunks: list[list[ElectricalCircuitModel]] = []
        current: list[ElectricalCircuitModel] = []
        warning_lines = self._solar_warning_lines(c, topology, w - 52 * mm)
        schedule_height = h - 147 * mm - len(warning_lines) * SLD_TEXT_LEADING
        remaining_height = schedule_height
        heights: dict[str, float] = {}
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
            heights[circuit.circuit_id] = row_height
            current.append(circuit)
            remaining_height -= row_height
        if current:
            schedule_chunks.append(current)
        # Fill the fewest sheets first, then share rows with a sparse final sheet.
        # Move only a contiguous suffix so sheet order and wrapped row heights survive.
        for index in range(len(schedule_chunks) - 1, 0, -1):
            previous, following = schedule_chunks[index - 1], schedule_chunks[index]
            free = schedule_height - sum(heights[row.circuit_id] for row in following)
            while len(previous) > len(following) + 1:
                needed = heights[previous[-1].circuit_id]
                if needed > free:
                    break
                following.insert(0, previous.pop())
                free -= needed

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
                row_capacity=per_row,
            )
            self._draw_issue_footer(c, w, is_prelim)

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
            self._draw_issue_footer(c, w, is_prelim)
        for page_index, lines in enumerate(grounding_chunks, start=1):
            c.showPage()
            c.setFillColor(TEXT_COLOR)
            c.setFont(get_pdf_font_name(bold=True), 16)
            c.drawString(26 * mm, h - 28 * mm, "SLD Grounding / Protection Continuation")
            c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
            c.drawString(26 * mm, h - 38 * mm, f"Note sheet {page_index}/{len(grounding_chunks)} | Panel {topology.panel_id}")
            for index, line in enumerate(lines):
                c.drawString(26 * mm, h - 55 * mm - index * SLD_TEXT_LEADING, line)
            self._draw_title_block(c, w, h, input_data, topology,
                                   sheet_index=len(diagram_chunks) + len(schedule_chunks) + page_index)
            self._draw_issue_footer(c, w, is_prelim)
        checks = supply_pages(self, c, w, h, input_data, topology)
        issued = len(diagram_chunks) + len(schedule_chunks) + len(grounding_chunks)
        for page_index, tables in enumerate(checks, start=1):
            c.showPage()
            draw_supply_page(self, c, w, h, input_data, topology, tables,
                             index=page_index, count=len(checks), sheet_index=issued + page_index)
            self._draw_issue_footer(c, w, is_prelim)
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
                "diagram_row_count": rows,
                "diagram_layout": "distribution-bus-v2",
                "schedule_sheet_count": len(schedule_chunks),
                "grounding_sheet_count": len(grounding_chunks),
                "supply_check_sheet_count": len(checks),
                "sheet_count": issued + len(checks),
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

    @staticmethod
    def _feeder_lines(circuit: ElectricalCircuitModel) -> tuple[str, ...]:
        return (
            f"{circuit.breaker_display_type} {circuit.breaker_a:g}A {circuit.poles}P",
            f"{circuit.phase}   |   IC {circuit.ic_ka:g} kA",
            circuit.wire_label,
            _load_type_label(circuit.load_type),
            circuit.conduit_label,
        )

    @staticmethod
    def _load_name(circuit: ElectricalCircuitModel) -> str:
        """A fan keeps the motor class of the calculation, but the reader needs its own name."""
        fan = circuit.load_type == "ventilation_fan"
        return "พัดลมระบายอากาศ" if fan else LOAD_CLASS_THAI[circuit.load_class]

    @staticmethod
    def _bay_width(c: pdf_canvas.Canvas, circuit: ElectricalCircuitModel) -> float:
        def width(value: str, bold: bool = False) -> float:
            return float(c.stringWidth(value, get_pdf_font_name(bold=bold), FEEDER_MIN_PT))

        return float(max(
            34 * mm,
            2 * width(circuit.circuit_id, True) + 6.1 * mm,
            width(f"LOAD {circuit.circuit_id}", True) + 5 * mm,
            width(SLDGenerator._load_name(circuit)) + 5 * mm,
            width(f"{circuit.load_va:g} VA") + 3 * mm,
            width(circuit.rcd_type) + 6 * mm if circuit.has_separate_rcd else 0.,
        ))

    @staticmethod
    def _bus_inset(topology: ElectricalTopologyModel) -> float:
        # Leave clearance above the PV bank for its upright captions.
        return float((101 if any(d.device_id.startswith("PV-") for d in topology.devices) else 96) * mm)

    def _text_extent(self, c: pdf_canvas.Canvas, circuit: ElectricalCircuitModel) -> float:
        widths = [float(c.stringWidth(text, get_pdf_font_name(bold=i == 0), 1))
                  for i, text in enumerate(self._feeder_lines(circuit))]
        return max(*widths[:4], widths[1] + widths[4] + .22 * mm)

    def _row_capacity(self, c: pdf_canvas.Canvas, topology: ElectricalTopologyModel,
                      w: float, h: float) -> int:
        # Reserve space for a second row only when the actual panel needs it.
        width = max(self._bay_width(c, circuit) for circuit in topology.circuits)
        capacity = min(MAX_BAYS_PER_ROW, math.floor((w - 80 * mm) / width))
        depth = h - 24 * mm - self._bus_inset(topology) - 85 * mm
        if len(topology.circuits) > capacity:
            depth -= (h - 174 * mm) / 2
        for circuit in topology.circuits:
            available = depth - (32 if circuit.has_separate_rcd else 23) * mm
            if self._text_extent(c, circuit) * FEEDER_MIN_PT > available:
                return 0
        return capacity

    @staticmethod
    def _note_columns(c: pdf_canvas.Canvas, topology: ElectricalTopologyModel, w: float) -> list[list[str]]:
        width = (w - 156 * mm) / 2 - 10 * mm
        messages = list(topology.summary_note_messages.values())
        if any(c.stringWidth(word, get_pdf_font_name(), SLD_TEXT_SIZE_PT) > width
               for message in messages for word in message.split()):
            return []
        columns = [[line for message in group for line in SLDGenerator._wrap_text(c, message, width)]
                   for group in (messages[:5], messages[5:])]
        return columns if max(map(len, columns)) <= 5 else []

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
        row_capacity: int,
    ) -> None:
        margin = 12 * mm
        frame = (margin, margin, w - 2 * margin, h - 2 * margin)
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.8)
        c.rect(*frame)
        c.setFillColor(colors.black)
        c.setFont(get_pdf_font_name(bold=True), 28)
        c.drawRightString(w - 18 * mm, h - 25 * mm, "SCAFFOLD - SINGLE LINE DIAGRAM")
        c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
        c.drawRightString(w - 18 * mm, h - 34 * mm,
                          f"แผนภาพเส้นเดียว     /     {topology.panel_id}     /     แผ่นแผนภาพ {sheet_index} จาก {sheet_count}")
        if sheet_index > 1:
            c.setFont(get_pdf_font_name(bold=True), 18)
            c.drawString(24 * mm, h - 30 * mm, f"MAIN BUSBAR    /    PANEL {topology.panel_id} BUS    /    {topology.voltage_label}")
            c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
            c.drawString(24 * mm, h - 38 * mm, "วงจรต่อเนื่องจากแผ่นก่อนหน้า    /    ดูอุปกรณ์ต้นทางที่ E-SLD-1")
        size = len(topology.circuits)
        row_count = 2 if size > row_capacity else 1
        for row, row_box in enumerate(self._row_boxes(frame, row_count)):
            subset = topology.circuits[row * row_capacity:(row + 1) * row_capacity]
            segment = self._page_topology(topology, subset)
            self._draw_topology_graph(c, segment, row_box, incoming=sheet_index == 1 and row == 0)
            x, y, width, height = row_box
            bus = y + height - self._bus_inset(topology)
            c.setFont(get_pdf_font_name(bold=True), SLD_TEXT_SIZE_PT)
            c.setFillColor(colors.black)
            if row or sheet_index > 1:
                source = "ABOVE RIGHT" if row else f"E-SLD-{sheet_index - 1}"
                c.drawString(x + 5 * mm, bus + 4 * mm, f"FROM {source}")
                c.drawString(x + 5 * mm, bus - 7 * mm, f"{topology.panel_id}    /    SAME BUS")
            if row + 1 < row_count or sheet_index < sheet_count:
                target = "BELOW LEFT" if row + 1 < row_count else f"E-SLD-{sheet_index + 1}"
                if row:
                    c.drawString(x + 5 * mm, bus - 20 * mm, "CONTINUED TO")
                    c.drawString(x + 5 * mm, bus - 28 * mm, target)
                else:
                    # The PV tie lands 6 mm inside the frame. Keep its vertical
                    # stroke clear of the last glyph of the continuation note.
                    c.drawRightString(x + width - 10 * mm, bus + 3 * mm, f"CONTINUED TO {target}")
        self._draw_diagram_footer(c, w, input_data, topology, sheet_index)

    def _draw_diagram_footer(self, c: pdf_canvas.Canvas, w: float, data: GeneratorInput,
                             topology: ElectricalTopologyModel, index: int) -> None:
        from app.services.generators.pdf_design_system import short_audit_ref

        x = w - 144 * mm
        c.setStrokeColor(colors.black)
        c.setFillColor(colors.black)
        c.setLineWidth(.65)
        c.rect(12 * mm, 12 * mm, x - 12 * mm, 52 * mm)
        c.setFont(get_pdf_font_name(bold=True), SLD_TEXT_SIZE_PT)
        c.drawString(17 * mm, 57 * mm, "Grounding / Protection")
        c.drawString((x + 12 * mm) / 2 + 5 * mm, 57 * mm, "สรุปโหลด / Panel totals")
        c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
        columns = self._note_columns(c, topology, w) or [["See grounding note sheets"]]
        for i, lines in enumerate(columns):
            for j, line in enumerate(lines):
                c.setFont(get_pdf_font_name(), 15 if i else 14)
                c.drawString(17 * mm + i * (x - 12 * mm) / 2, (50 - (7.4 if i else 6.7) * j) * mm, line)
        c.setFont(get_pdf_font_name(), 14)
        c.drawString(17 * mm, 16 * mm,
                     "หมายเหตุ   ค่าใต้กรอบเป็นโหลดติดตั้ง (VA)    |    รายละเอียดสายและอุปกรณ์ดูตารางวงจรแนบท้าย")
        c.rect(x, 12 * mm, 132 * mm, 52 * mm)
        for y in (26, 38, 51):
            c.line(x, y * mm, w - 12 * mm, y * mm)
        c.line(x + 92 * mm, 12 * mm, x + 92 * mm, 26 * mm)
        c.setFont(get_pdf_font_name(bold=True), SLD_TEXT_SIZE_PT)
        c.drawString(x + 4 * mm, 56 * mm, "ระบบไฟฟ้า / SINGLE LINE DIAGRAM")
        c.drawRightString(w - 16 * mm, 56 * mm, "NTS")
        font = get_pdf_font_name()
        c.setFont(font, SLD_TEXT_SIZE_PT)
        run_ref = short_audit_ref(str(data.design_run_id)) if data.design_run_id else ""
        c.drawString(x + 4 * mm, 30.5 * mm, f"{topology.panel_id}    |    {topology.service_type}    |    v{data.spec_version}")
        c.drawRightString(w - 16 * mm, 30.5 * mm, run_ref)
        c.drawCentredString(x + 112 * mm, 18 * mm, f"E-SLD-{index}")
        for label, width, center in ((short_ids(data.project_name), 124, 44.5),
                                     (short_ids(data.project_code or data.project_name), 84, 19)):
            # Codes have no reliable word boundaries. Preserve every character.
            for size, rows in ((SLD_TEXT_SIZE_PT, 2), (8, 3), (6, 4)):
                lines = [""]
                for char in label:
                    if c.stringWidth(lines[-1] + char, font, size) > width * mm:
                        lines.append("")
                    lines[-1] += char
                if len(lines) <= rows:
                    break
            else:
                raise ValueError("SLD project identification exceeds the title block")
            c.setFont(font, size)
            for i, line in enumerate(lines):
                c.drawString(x + 4 * mm, center * mm - size * .32 + ((len(lines) - 1) / 2 - i) * size * 1.45, line)

    @staticmethod
    def _row_boxes(frame: tuple[float, float, float, float], count: int):
        x, y, w, h = frame
        stride = (h - 150 * mm) / 2 if count == 2 else 0.
        return [(x, y + (count - 1 - i) * stride, w, h - stride) for i in range(count)]

    def _draw_topology_graph(
        self,
        c: pdf_canvas.Canvas,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
        *, incoming: bool,
    ) -> None:
        x, y, bw, bh = box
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
            # All outgoing taps touch the same bus. Continuations have no second incomer.
            self._draw_connection(
                c,
                (branch_port[0] if incoming else x + 4 * mm, branch_port[1]),
                (x + bw - 5 * mm, branch_port[1]),
                dashed=False,
            )
        for connection in topology.connections:
            if not incoming and not device_by_id[connection.to_device_id].attributes.get("circuit_id"):
                continue
            start = port_points[(connection.from_device_id, connection.from_port)]
            end = port_points[(connection.to_device_id, connection.to_port)]
            if connection.from_device_id == "PANEL-BUS" and connection.to_device_id.startswith("BREAKER-"):
                start = (end[0], branch_port[1])
            elif connection.connection_id in {"EDGE-NEUTRAL", "EDGE-GROUND-BUS"}:
                drop = (6 if connection.connection_id == "EDGE-NEUTRAL" else 11) * mm
                self._draw_polyline(c, [start, (start[0], start[1] - drop), (end[0], start[1] - drop), end])
                continue
            elif connection.connection_id == "EDGE-SPD-BUS":
                # Rise from the far part of the bus, over and down into the breaker.
                tap = end[0] - 12 * mm
                self._draw_polyline(c, [(tap, branch_port[1]), (tap, end[1] + 3 * mm), (end[0], end[1] + 3 * mm), end])
                continue
            elif connection.connection_id == "EDGE-INDICATOR":
                # Keep the indicator on its own short return to the bus.
                self._draw_polyline(c, [start, (start[0] + 2 * mm, start[1]),
                                        (start[0] + 2 * mm, end[1] + 8 * mm),
                                        (end[0] - 3 * mm, end[1] + 8 * mm),
                                        (end[0] - 3 * mm, end[1]), end])
                continue
            elif connection.connection_id in {"EDGE-PV-TIE", "EDGE-PV-FUTURE"}:
                # Land the supply at the far end of this same distribution bus.
                tap = x + bw - 6 * mm
                self._draw_polyline(c, [start, (tap, start[1]), (tap, end[1])],
                                    dashed=connection.line_style == "dashed")
                continue
            elif connection.connection_id == "EDGE-PV-EARTH":
                # Route outside the incoming stack and the feeder annotations.
                return_x = x + 4 * mm
                self._draw_polyline(c, [start, (start[0], start[1] - 9 * mm),
                                        (return_x, start[1] - 9 * mm), (return_x, end[1] + 5 * mm),
                                        (end[0], end[1] + 5 * mm), end])
                continue
            self._draw_connection(
                c, start, end, dashed=connection.line_style == "dashed"
            )

        for device_id, position in positions.items():
            device = device_by_id[device_id]
            x_scale, y_scale = scales[device_id]
            if not incoming and not device.attributes.get("circuit_id"):
                continue
            self._draw_registry_symbol(
                c,
                position[0],
                position[1],
                get_electrical_symbol(device.semantic_type),
                x_scale=x_scale,
                y_scale=y_scale,
            )
            self._draw_device_label(
                c, device, position, topology,
                circuit_by_id.get(str(device.attributes.get("circuit_id") or "")),
                self._bay_pitch(box, len(topology.circuits)),
                positions["PANEL-BUS"][1],
                positions["SPD"][0] if "SPD" in positions else None,
            )

    def _topology_layout(
        self,
        topology: ElectricalTopologyModel,
        box: tuple[float, float, float, float],
    ) -> tuple[dict[str, tuple[float, float]], dict[str, tuple[float, float]]]:
        x, y, bw, bh = box
        mast = x + 38 * mm
        bus = y + bh - self._bus_inset(topology)
        ids = {d.device_id for d in topology.devices}
        incoming = [key for key in ("UTILITY", "INCOMING-FUSE", "METER", "CT", "MAIN-BREAKER") if key in ids]
        positions = {"PANEL-BUS": (mast, bus)}
        for i, key in enumerate(incoming):
            positions[key] = (mast, bus + (84 - 62 * i / (len(incoming) - 1)) * mm)
        positions["NEUTRAL-BUS"] = (x + 10 * mm, bus - 25 * mm)
        positions["GROUND-BUS"] = (x + 25 * mm, bus - 25 * mm)
        positions["EARTH"] = (x + 25 * mm, bus - 43 * mm)
        if "PHASE-INDICATOR" in ids:
            positions["PHASE-INDICATOR"] = (mast + 4 * mm, bus - 60 * mm)
        step = self._bay_pitch(box, len(topology.circuits))
        for i, circuit in enumerate(topology.circuits):
            axis = x + 46 * mm + step * (i + .5)
            positions[f"BREAKER-{circuit.circuit_id}"] = (axis, bus - 13 * mm)
            if circuit.has_separate_rcd:
                positions[f"RCD-{circuit.circuit_id}"] = (axis, bus - 22 * mm)
            positions[f"LOAD-{circuit.circuit_id}"] = (axis, y + 85 * mm)
        if "SPD" in ids:
            # Clear of the bus text on its left and of the longest PV row on its right.
            positions["SPD"] = (x + bw - 137 * mm, bus + 17.5 * mm)
            positions["SPD-BREAKER"] = (x + bw - 137 * mm, bus + 27 * mm)
        solar = [device.device_id for device in topology.devices if device.device_id.startswith("PV-")]
        for i, solar_id in enumerate(reversed(solar)):
            positions[solar_id] = (x + bw - (23 + i * 22) * mm, bus + 25 * mm)
        if ids != positions.keys():
            raise ValueError(f"SLD device inventory differs: {sorted(ids ^ positions.keys())}")
        scales = {}
        for device in topology.devices:
            unit = SLD_PAPER_UNITS_MM[device.semantic_type] * mm
            scales[device.device_id] = (unit, unit)
        return positions, scales

    @staticmethod
    def _bay_pitch(box: tuple[float, float, float, float], count: int) -> float:
        return float((box[2] - 56 * mm) / max(1, count))

    @staticmethod
    def _draw_polyline(c: pdf_canvas.Canvas, points: list[tuple[float, float]], *, dashed: bool = False) -> None:
        c.setStrokeColor(colors.black)
        c.setLineWidth(.75)
        c.setDash(3, 2) if dashed else c.setDash()
        path = c.beginPath()
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
        c.drawPath(path, fill=0, stroke=1)
        c.setDash()

    def _draw_connection(
        self,
        c: pdf_canvas.Canvas,
        start: tuple[float, float],
        end: tuple[float, float],
        *,
        dashed: bool,
    ) -> None:
        if start[0] == end[0] or start[1] == end[1]:
            self._draw_polyline(c, [start, end], dashed=dashed)
            return
        mid = (start[1] + end[1]) / 2
        self._draw_polyline(c, [start, (start[0], mid), (end[0], mid), end], dashed=dashed)

    def _draw_device_label(
        self,
        c: pdf_canvas.Canvas,
        device: ElectricalDeviceModel,
        position: tuple[float, float],
        topology: ElectricalTopologyModel,
        circuit: ElectricalCircuitModel | None,
        pitch: float,
        bus_y: float,
        surge: float | None = None,
    ) -> None:
        x, y = position
        regular, bold = get_pdf_font_name(), get_pdf_font_name(bold=True)
        c.setFillColor(colors.black)
        c.setFont(regular, SLD_TEXT_SIZE_PT)
        if device.semantic_type in {"branch_breaker", "load_terminal", "rcd"} and circuit is None:
            raise ValueError(f"SLD branch lacks a circuit: {device.device_id}")
        if device.semantic_type == "branch_breaker" and circuit is not None:
            c.setFont(bold, min(21., (pitch / 2 - 3 * mm) / c.stringWidth(circuit.circuit_id, bold, 1)))
            c.drawString(x + 2 * mm, y + 5 * mm, circuit.circuit_id)
        elif device.semantic_type == "rcd" and circuit is not None:
            c.drawString(x + 4 * mm, y - 1.2 * mm, circuit.rcd_type)
        elif device.semantic_type == "load_terminal" and circuit is not None:
            usable = bus_y - y - (32 if circuit.has_separate_rcd else 23) * mm
            # Tall bays use the reference's two text columns. On shallower
            # rows spread the same five fields across four columns if larger.
            feeder = self._feeder_lines(circuit)
            widths = [c.stringWidth(label, bold if i == 0 else regular, 1)
                      for i, label in enumerate(feeder)]
            gap = .35 * mm
            paired = max(widths[0] + widths[1] + widths[4] + 2 * gap, widths[2] + widths[3] + gap)
            two = min(FEEDER_MAX_PT, (pitch / mm - 4) / 1.12, usable / paired)
            four = min(FEEDER_MAX_PT, (pitch / mm - 4) / 2, usable / self._text_extent(c, circuit))
            size = max(two, four)
            if size < FEEDER_MIN_PT - .01:
                raise ValueError(f"Feeder lettering exceeds bay capacity for {circuit.circuit_id}")
            columns = (((-.18, (0, 1, 4)), (.46, (2, 3))) if two >= four else
                       ((-.68, (0,)), (-.18, (1, 4)), (.46, (2,)), (.96, (3,))))
            for factor, fields in columns:
                c.saveState()
                c.translate(x + factor * size * mm, y + 5 * mm)
                c.rotate(90)
                cursor = 0.
                for i in fields:
                    c.setFont(bold if i == 0 else regular, size)
                    c.drawString(cursor, 0, feeder[i])
                    cursor += size * (widths[i] + (gap if two >= four else .22 * mm))
                c.restoreState()
            width = min(pitch - 2 * mm, max(42 * mm, self._bay_width(c, circuit) - 2 * mm))
            c.setLineWidth(.8)
            c.line(x, y - 1.26 * mm, x, y - 3 * mm)
            c.rect(x - width / 2, y - 20 * mm, width, 17 * mm)
            for value, face, offset, limit in ((f"LOAD {circuit.circuit_id}", bold, 10, 17),
                                                (self._load_name(circuit), regular, 17.8, 16),
                                                (f"{circuit.load_va:g} VA", bold, 27.5, 18)):
                c.setFont(face, min(limit, (width - 2 * mm) / c.stringWidth(value, face, 1)))
                c.drawCentredString(x, y - offset * mm, value)
        elif device.device_id.startswith("PV-"):
            c.saveState()
            lines = self._wrap_text(c, device.label, 41 * mm)
            c.translate(x + 1 * mm, y + 7 * mm)
            c.rotate(90)
            for i, line in enumerate(lines):
                c.drawString(0, ((len(lines) - 1) / 2 - i) * 6.9 * mm, line)
            c.restoreState()
        elif device.device_id == "PANEL-BUS":
            rating = topology.panel_basis.get("bus_rating_a", {}).get("value")
            label = f"MAIN BUSBAR    /    {device.label}    /    {topology.voltage_label}   {topology.phase_count} เฟส"
            if rating is not None:
                label += f"    /    พิกัดบัส {rating:g} A"
            label += f"    /    โหลดดีมานด์ {topology.demand_load_va:g} VA    /    กระแสเมน {topology.main_current_a:g} A"
            size = 17.
            if surge is not None:
                size = min(size, (surge - 15 * mm - x - 10 * mm) / c.stringWidth(label, bold, 1))
                if size < SLD_TEXT_SIZE_PT:
                    raise ValueError("SLD bus lettering reaches the surge device")
            c.setFont(bold, size)
            c.drawString(x + 10 * mm, y + 3 * mm, label)
        elif device.device_id == "MAIN-BREAKER":
            title, _, warning = device.label.partition(" (")
            poles = device.attributes.get("poles")
            ic = topology.panel_basis.get("main_ic_ka", {}).get("value")
            if poles is not None:
                title += f"    {poles}P"
            if ic is not None:
                title += f"    IC {ic:g} kA"
            c.setFont(bold, 21)
            c.drawString(x + 8 * mm, y, title)
            c.setFont(regular, SLD_TEXT_SIZE_PT)
            c.drawString(x + 8 * mm, y - 7 * mm, "Main breaker / รอวิศวกรระบุชนิดเมน" if warning else "เมนป้องกัน / Main breaker")
        elif device.device_id == "SPD-BREAKER":
            c.drawRightString(x - 15 * mm, y - 1.5 * mm, device.label)
        elif device.device_id == "SPD":
            rating = device.attributes
            c.setFont(bold, SLD_TEXT_SIZE_PT)
            c.drawRightString(x - 15 * mm, y + 1 * mm, f"{device.label}   {rating['type']}")
            c.setFont(regular, SLD_TEXT_SIZE_PT)
            c.drawRightString(x - 15 * mm, y - 5.5 * mm,
                              f"Imax {rating['imax_ka']:g} kA   Up {rating['up_kv']:g} kV   สายดินเข้า G BUS")
        elif device.device_id in {"NEUTRAL-BUS", "GROUND-BUS"}:
            if device.device_id == "NEUTRAL-BUS":
                c.drawCentredString(x, y - 10 * mm, device.label)
            else:
                c.drawString(x + 3 * mm, y - 10 * mm, device.label)
        elif device.device_id in {"EARTH", "PHASE-INDICATOR"}:
            c.drawRightString(x + (1 if device.device_id == "PHASE-INDICATOR" else 13) * mm, y - 8 * mm, device.label)
        else:
            label = device.label
            if device.device_id == "METER" and "meter" not in device.label.casefold():
                label = f"Meter    /    {label}"
            if device.device_id == "UTILITY":
                label = f"ระบบ {topology.voltage_label}   {topology.phase_count} เฟส     /     {label}"
            c.setFont(regular, 21)
            c.drawString(x + 8 * mm, y - 1.5 * mm, label)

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
        c.setFillColor(PANEL_BG2)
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
        c.setFont(get_pdf_font_name(bold=True), 14)
        c.drawString(x + 4 * mm, y + th - 8 * mm, "PROJECT")
        c.drawString(x + tw * 0.18 + 4 * mm, y + th - 8 * mm, "PANEL")
        c.drawString(x + tw * 0.36 + 4 * mm, y + th - 8 * mm, "SERVICE")
        c.drawString(x + tw * 0.55 + 4 * mm, y + th - 8 * mm, "LOAD")
        c.drawString(x + tw * 0.74 + 4 * mm, y + th - 8 * mm, "REV")
        c.drawString(x + tw * 0.88 + 4 * mm, y + th - 8 * mm, "SHEET")
        proj_font = get_pdf_font_name()
        c.setFont(proj_font, 14)
        project_code = short_ids(input_data.project_code or input_data.project_name)
        max_width = tw * 0.18 - 8 * mm
        project_size = min(14., max_width * 1.90 / max(1, c.stringWidth(project_code, proj_font, 1)))
        c.setFont(proj_font, project_size)
        code_line = ""
        code_lines: list[str] = []
        for character in project_code:
            if code_line and c.stringWidth(code_line + character, proj_font, project_size) > max_width:
                code_lines.append(code_line)
                code_line = ""
            code_line += character
        if code_line:
            code_lines.append(code_line)
        for index, line in enumerate(code_lines):
            offset = (5.8 + (len(code_lines) - 1) * 3.4 - index * 6.8) * mm
            c.drawString(x + 4 * mm, y + offset, line)
        c.setFont(proj_font, 14)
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
        c.setFillColor(PANEL_BG2)
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setStrokeColor(TEXT_SOFT)
        c.setLineWidth(0.8)
        c.rect(12 * mm, 12 * mm, w - 24 * mm, h - 24 * mm, fill=0, stroke=1)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 23)
        c.drawCentredString(w / 2, h - 22 * mm, "SLD Circuit Detail Schedule")
        c.setFont(get_pdf_font_name(), 17)
        c.drawCentredString(
            w / 2,
            h - 31 * mm,
            f"{short_ids(input_data.project_name)} | {topology.panel_id} | Page {sheet_index}/{sheet_count}",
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
        if sum(widths) > w - 44 * mm + .001:
            raise ValueError("SLD schedule columns exceed their selected paper")
        x = 22 * mm
        y = h - 53 * mm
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
        widths = [col * 1.20 for col in self._schedule_widths()]
        font = get_pdf_font_name()
        for circuit in topology.circuits:
            for index, value in enumerate(self._schedule_values(circuit)):
                for word in value.split():
                    widths[index] = max(widths[index], c.stringWidth(word, font, SCHEDULE_PT) + 2.2 * mm)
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
        c.setFillColor(PANEL_BG2)
        c.rect(x, y, w, h, fill=1, stroke=1)
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 15)
        c.drawString(x + 4 * mm, y + h - 7 * mm, "Panel / Load Summary")
        c.setFont(get_pdf_font_name(), 14)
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
            c.setFont(get_pdf_font_name(bold=True), 14)
            c.drawString(xx, yy, f"{label}:")
            c.setFont(get_pdf_font_name(), 14)
            c.drawString(xx + 56 * mm, yy, value)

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
        c.setFillColor(HEADER_BG if header else PANEL_BG2)
        c.rect(x, y, sum(widths), row_h, fill=1, stroke=0)
        font_name = get_pdf_font_name(bold=header)
        c.setFillColor(TEXT_COLOR)
        for value, width in zip(values, widths, strict=False):
            c.rect(xx, y, width, row_h, fill=0)
            lines = self._wrap_text(c, str(value), width - 2.2 * mm, bold=header, size=SCHEDULE_PT)
            c.setFont(font_name, SCHEDULE_PT)
            for index, line in enumerate(lines):
                c.drawString(
                    xx + 1.1 * mm, y + row_h - 7.2 * mm - index * SCHEDULE_LEADING, line
                )
            xx += width

    @staticmethod
    def _wrap_text(
        c: pdf_canvas.Canvas, text: str, width: float, *, bold: bool = False, size: float = SLD_TEXT_SIZE_PT
    ) -> list[str]:
        font = get_pdf_font_name(bold=bold)
        lines: list[str] = []
        current = ""
        for word in text.split():
            if c.stringWidth(word, font, size) > width:
                raise ValueError(
                    f"SLD word does not fit readable paper width: {word!r}"
                )
            candidate = f"{current} {word}" if current else word
            if current and c.stringWidth(candidate, font, size) > width:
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
            len(self._wrap_text(c, str(value), width - 2.2 * mm, bold=header, size=SCHEDULE_PT))
            for value, width in zip(values, widths, strict=True)
        )
        return float((count - 1) * SCHEDULE_LEADING + 11.4 * mm)

    @staticmethod
    def _draw_issue_footer(c: pdf_canvas.Canvas, w: float, is_prelim: bool) -> None:
        notice = "PRELIMINARY ENGINEER HANDOFF - VERIFY BEFORE CONSTRUCTION · NOT FOR CONSTRUCTION · " if is_prelim else (
            f"{CONSTRUCTION_NOTICE} · ")
        date = render_source_time().strftime("%d %b %Y").upper()
        fields = "รุ่น ____   ผู้เขียน __________   ผู้ตรวจ __________   ผู้รับรอง __________   เลขใบอนุญาต __________"
        c.saveState()
        c.setFillColor(TEXT_SOFT)
        c.setFont(get_pdf_font_name(bold=True), 12)
        c.drawRightString(
            w - 18 * mm,
            7 * mm,
            f"{notice}{render_source_date_label()} {date}    ·    {fields}",
        )
        c.restoreState()
