"""PDF Receptacle Plan Generator (E4) — outlet placement plan with circuit homeruns."""

from __future__ import annotations

import io
import logging
import math
from collections import Counter, defaultdict
from collections.abc import Sequence
from itertools import product
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import (
    BaseGenerator,
    DXFDeviceInput,
    DXFFloorInput,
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
    visible_audit_tag,
    safe_float,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    WallSegment,
    load_geometry,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.power_annotation_layout import Bounds, ink_conflicts

logger = logging.getLogger("scaffold.generators.receptacle_plan_pdf")

MM_PER_M = 1000.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _place_source_outlet_note(
    canvas: pdf_canvas.Canvas,
    x: float,
    y: float,
    note: str,
    occupied: list[Bounds],
    left: float,
    right: float,
) -> tuple[float, float]:
    half_width = canvas.stringWidth(note, _font(bold=True), 4) / 2
    for dx, dy in product((0, -6, 6, -10, 10), (-4, 5, -6, 7, -9, 10)):
        note_x, note_y = x + dx * mm, y + dy * mm
        bounds = (note_x - half_width, note_y - 1.5, note_x + half_width, note_y + 4)
        if left <= bounds[0] and bounds[2] <= right and not any(
            ink_conflicts(bounds, box, 0.25) for box in occupied
        ):
            occupied.append(bounds)
            return note_x, note_y
    # Keep the circuit and protection text available when a local reflow cannot fit.
    occupied.append((x - half_width, y - 4 * mm - 1.5, x + half_width, y - 4 * mm + 4))
    return x, y - 4 * mm


def _wall_length_m(w: WallSegment) -> float:
    """Compute wall segment length in meters."""
    dx = w.end_x_m - w.start_x_m
    dy = w.end_y_m - w.start_y_m
    return math.sqrt(dx * dx + dy * dy)


def _compute_outlets_for_room(
    wall_segments: list[WallSegment],
    room_type: str,
    room_area: float,
) -> int:
    """Compute number of outlets for a room based on type and area."""
    # Compute total wall length for this room
    total_wall_m = sum(_wall_length_m(w) for w in wall_segments)

    if room_type in ("kitchen",):
        # Kitchen: 1 outlet per 1.5m of wall
        return max(4, int(total_wall_m / 1.5 + 0.5))
    elif room_type in ("bathroom", "toilet", "restroom"):
        # Bathroom: 1 outlet, GFCI
        return 1
    else:
        # Living, bedroom, dining, etc: 1 per 3m, minimum 2
        return max(2, int(total_wall_m / 3.0 + 0.5))


class ReceptaclePlanGenerator(BaseGenerator):
    """Generate A3 landscape PDF showing receptacle/outlet placement plan."""

    def document_code(self) -> str:
        return "E4"

    def document_name(self) -> str:
        return "Receptacle Plan (แปลนเต้ารับ)"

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
        c.setTitle(f"Receptacle Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        composition = input_data.dxf_composition
        comp_floors = composition.floors if composition is not None else []
        checks = {"rooms": bool(input_data.rooms), "walls": bool(geo.walls)}
        receptacles_by_floor: dict[int, list[DXFDeviceInput]] = defaultdict(list)
        if composition is not None and comp_floors:
            rooms_by_floor = {
                floor.floor_number: {str(room["id"]) for room in floor.rooms if room.get("id")}
                for floor in comp_floors
            }
            placement_complete = True
            seen: set[str] = set()
            for device in composition.devices:
                if device.device_type.lower() not in {"receptacle", "outlet"}:
                    continue
                floor_num = device.floor_number
                identity = str(device.id)
                if (floor_num is None or floor_num not in rooms_by_floor or identity in seen
                        or device.source_status == "needs_data"
                        or not (math.isfinite(device.x_mm) and math.isfinite(device.y_mm))):
                    placement_complete = False
                    continue
                seen.add(identity)
                if device.room_id is not None and device.room_id not in rooms_by_floor[floor_num]:
                    placement_complete = False
                receptacles_by_floor[floor_num].append(device)
            checks = {
                "rooms": all(floor.rooms for floor in comp_floors),
                "walls": all(floor.wall_segments or floor.footprint for floor in comp_floors),
                "receptacle_placements": placement_complete and all(
                    receptacles_by_floor[floor.floor_number] for floor in comp_floors
                ),
            }
        if composition is not None and not comp_floors:
            checks["floor_layout"] = False
        source_status = self._compute_source_status(checks, geo=geo)
        if source_status == "verified" and any(
            device.source_status not in {"verified", "engineer_verified"}
            for devices in receptacles_by_floor.values() for device in devices
        ):
            source_status = "preliminary"

        if not comp_floors and (composition is not None or not input_data.rooms):
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
            )
        elif comp_floors:
            sheet_count = len(comp_floors)
            for idx, comp_floor in enumerate(comp_floors, start=1):
                if idx > 1:
                    c.showPage()
                self._draw_receptacle_sheet(
                    c=c,
                    page_size=page_size,
                    input_data=input_data,
                    audit_tag=audit_tag,
                    is_prelim=is_prelim,
                    source_status=source_status,
                    geo=geo,
                    comp_floor=comp_floor,
                    source_devices=receptacles_by_floor[comp_floor.floor_number],
                    sheet_index=idx,
                    sheet_count=sheet_count,
                )
        else:
            self._draw_receptacle_sheet(
                c=c,
                page_size=page_size,
                input_data=input_data,
                audit_tag=audit_tag,
                is_prelim=is_prelim,
                source_status=source_status,
                geo=geo,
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
        c.drawCentredString(page_w / 2.0, page_h / 2.0, "No receptacle plan data available")
        c.setFont(_font(), 7)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(
            SHEET_MARGIN_MM * mm, 12.0 * mm,
            "Units: dimensions in mm.",
        )
        self._draw_title_block(
            c, page_size, input_data, audit_tag, "NO DATA",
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
            fill=0, stroke=1,
        )

    def _draw_receptacle_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        comp_floor: DXFFloorInput | None = None,
        source_devices: Sequence[DXFDeviceInput] = (),
        sheet_index: int = 1,
        sheet_count: int = 1,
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

        # Collect wall segments and rooms for this floor
        wall_segments_m: list[tuple[float, float, float, float, str]] = []
        rooms_list: list[dict[str, Any]] = []
        room_polys_m: dict[str, list[tuple[float, float]]] = {}
        view_name = "RECEPTACLE PLAN"

        if comp_floor is not None:
            view_name = f"RECEPTACLE PLAN - LEVEL {comp_floor.floor_number}"
            for ws in comp_floor.wall_segments:
                sx = safe_float(ws.get("start_x_mm", 0.0), 0.0) / 1000.0
                sy = safe_float(ws.get("start_y_mm", 0.0), 0.0) / 1000.0
                ex = safe_float(ws.get("end_x_mm", 0.0), 0.0) / 1000.0
                ey = safe_float(ws.get("end_y_mm", 0.0), 0.0) / 1000.0
                wall_segments_m.append((sx, sy, ex, ey, str(ws.get("room_id") or "")))
            for rm in comp_floor.rooms:
                rooms_list.append(rm)
                rid = str(rm.get("id") or rm.get("name") or "")
                verts = rm.get("boundary_vertices") or rm.get("vertices") or []
                poly: list[tuple[float, float]] = []
                for pt in verts:
                    if isinstance(pt, dict) and "x_mm" in pt and "y_mm" in pt:
                        poly.append((float(pt["x_mm"]) / 1000.0, float(pt["y_mm"]) / 1000.0))
                    elif isinstance(pt, dict) and "x_m" in pt and "y_m" in pt:
                        poly.append((float(pt["x_m"]), float(pt["y_m"])))
                    elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                        vx, vy = float(pt[0]), float(pt[1])
                        if abs(vx) > 200.0 or abs(vy) > 200.0:
                            vx, vy = vx / 1000.0, vy / 1000.0
                        poly.append((vx, vy))
                if poly:
                    room_polys_m[rid] = poly
                    if not wall_segments_m:
                        for i in range(len(poly)):
                            p1 = poly[i]
                            p2 = poly[(i + 1) % len(poly)]
                            wall_segments_m.append((p1[0], p1[1], p2[0], p2[1], rid))
        else:
            for w in geo.walls:
                wall_segments_m.append(
                    (w.start_x_m, w.start_y_m, w.end_x_m, w.end_y_m, str(getattr(w, "room_id", "")))
                )
            rooms_list = list(input_data.rooms)

        all_x: list[float] = []
        all_y: list[float] = []
        for sx, sy, ex, ey, _ in wall_segments_m:
            all_x.extend([sx, ex])
            all_y.extend([sy, ey])
        for poly in room_polys_m.values():
            for px, py in poly:
                all_x.append(px)
                all_y.append(py)
        if not all_x:
            self._draw_empty_sheet(c, page_size, input_data, audit_tag, is_prelim, source_status)
            return
        all_x.extend(device.x_mm / MM_PER_M for device in source_devices)
        all_y.extend(device.y_mm / MM_PER_M for device in source_devices)

        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)
        extent_x = max(max_x - min_x, 5.0)
        extent_y = max(max_y - min_y, 5.0)

        plan_scale = min(
            (draw_w - 40.0 * mm) / extent_x,
            (draw_h - 40.0 * mm) / extent_y,
        )
        plan_w_pt = extent_x * plan_scale
        plan_h_pt = extent_y * plan_scale
        origin_x = draw_left + max(20.0 * mm, (draw_w - plan_w_pt) / 2.0)
        origin_y = draw_bottom + max(20.0 * mm, (draw_h - plan_h_pt) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            px = origin_x + (x_m - min_x) * plan_scale
            py = origin_y + (y_m - min_y) * plan_scale
            return px, py

        # Draw room fills and walls
        for poly in room_polys_m.values():
            if len(poly) >= 3:
                path = c.beginPath()
                p0 = _to_pdf(*poly[0])
                path.moveTo(*p0)
                for pt in poly[1:]:
                    path.lineTo(*_to_pdf(*pt))
                path.close()
                c.setFillColorRGB(0.97, 0.98, 0.99)
                c.setStrokeColorRGB(0.45, 0.48, 0.52)
                c.setLineWidth(0.35)
                c.drawPath(path, fill=1, stroke=1)

        for sx, sy, ex, ey, _ in wall_segments_m:
            px1, py1 = _to_pdf(sx, sy)
            px2, py2 = _to_pdf(ex, ey)
            c.setStrokeColorRGB(0.2, 0.2, 0.2)
            c.setLineWidth(0.55)
            c.line(px1, py1, px2, py2)

        outlet_counter = 0

        # Resolve electrical panel location and clamp inside plan bounds if default (0, 0) is outside
        panel_x: float | None = None
        panel_y: float | None = None
        elec_data = input_data.calc_results.get("electrical", {})
        if isinstance(elec_data, dict):
            panel = elec_data.get("panel_location", {})
            if isinstance(panel, dict) and "x_m" in panel and "y_m" in panel:
                panel_x = safe_float(panel.get("x_m", 0.0), 0.0)
                panel_y = safe_float(panel.get("y_m", 0.0), 0.0)
        elif input_data.spec_json:
            elec_spec = input_data.spec_json.get("electrical", {})
            if isinstance(elec_spec, dict):
                panel = elec_spec.get("panel_location", {})
                if isinstance(panel, dict) and "x_m" in panel and "y_m" in panel:
                    panel_x = safe_float(panel.get("x_m", 0.0), 0.0)
                    panel_y = safe_float(panel.get("y_m", 0.0), 0.0)
        panel_in_plan = (
            panel_x is not None and panel_y is not None
            and min_x - 0.5 <= panel_x <= max_x + 0.5
            and min_y - 0.5 <= panel_y <= max_y + 0.5
        )
        if not panel_in_plan and comp_floor is None:
            panel_x = min_x + 0.35
            panel_y = min_y + 0.35

        panel_pdf = None
        if panel_x is not None and panel_y is not None and (comp_floor is None or (panel_in_plan and sheet_index == 1)):
            panel_pdf = _to_pdf(panel_x, panel_y)
            ppx, ppy = panel_pdf
            c.setFillColorRGB(0.8, 0.3, 0.1)
            c.setStrokeColorRGB(0.3, 0.1, 0.05)
            c.setLineWidth(0.5)
            c.rect(ppx - 4.0 * mm, ppy - 3.0 * mm, 8.0 * mm, 6.0 * mm, fill=1, stroke=1)
            c.setFont(_font(bold=True), 6)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.drawCentredString(ppx, ppy - 1.5 * mm, "Panel")

        source_room_counts = Counter(device.room_id for device in source_devices)
        source_symbols: list[tuple[float, float, str]] = []
        occupied: list[Bounds] = []
        if panel_pdf is not None:
            ppx, ppy = panel_pdf
            occupied.append((ppx - 5 * mm, ppy - 4 * mm, ppx + 5 * mm, ppy + 4 * mm))
        for device in source_devices:
            opx, opy = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            note = device.label or device.circuit_id or ""
            if device.requires_rcd:
                protection = "RCD" if device.rcd_type else "RCD pending"
                note = " / ".join(filter(None, (note, protection)))
            source_symbols.append((opx, opy, note))
            occupied.append((opx - 2.4 * mm, opy - 2.4 * mm, opx + 2.4 * mm, opy + 2.4 * mm))

        source_note_positions = [
            _place_source_outlet_note(c, opx, opy, note, occupied, draw_left, draw_right)
            if note else None
            for opx, opy, note in source_symbols
        ]

        # Process each room
        fallback_room_count = max(len(rooms_list), 1)
        for rm_idx, rm in enumerate(rooms_list):
            room_type = str(rm.get("type", rm.get("room_type", "living"))).lower()
            room_name = str(rm.get("name", "Room"))
            room_area = safe_float(rm.get("area_m2", 24.0), 24.0)
            is_wet_room = room_type in ("bathroom", "toilet", "restroom", "kitchen")
            rid = str(rm.get("id") or rm.get("name") or "")

            room_polygon = room_polys_m.get(rid)
            room_walls = [(sx, sy, ex, ey) for sx, sy, ex, ey, owner in wall_segments_m if rid and owner == rid]

            # Determine room centroid for label and edge segments for outlets FIRST
            # so outlet counts use only this room's perimeter (never whole-house walls).
            room_edges: list[tuple[float, float, float, float]] = []
            if room_polygon and len(room_polygon) >= 3:
                cx = sum(pt[0] for pt in room_polygon) / len(room_polygon)
                cy = sum(pt[1] for pt in room_polygon) / len(room_polygon)
                for i in range(len(room_polygon)):
                    p1 = room_polygon[i]
                    p2 = room_polygon[(i + 1) % len(room_polygon)]
                    room_edges.append((p1[0], p1[1], p2[0], p2[1]))
            elif room_walls:
                xs = [x for sx, _, ex, _ in room_walls for x in (sx, ex)]
                ys = [y for _, sy, _, ey in room_walls for y in (sy, ey)]
                cx = (min(xs) + max(xs)) / 2.0
                cy = (min(ys) + max(ys)) / 2.0
                room_edges = room_walls
            else:
                cx = (min_x + max_x) / 2.0
                frac = (rm_idx + 1) / (fallback_room_count + 1)
                cy = min_y + frac * (max_y - min_y)

            # Place outlets along room walls/edges
            placed_in_room = source_room_counts[rid]
            if comp_floor is None and room_edges:
                edge_walls = [
                    WallSegment(start_x_m=sx, start_y_m=sy, end_x_m=ex, end_y_m=ey)
                    for sx, sy, ex, ey in room_edges
                ]
                outlet_count = _compute_outlets_for_room(edge_walls, room_type, room_area)
                for sx, sy, ex, ey in room_edges:
                    if placed_in_room >= outlet_count or outlet_counter >= 50:
                        break
                    edge_len = math.hypot(ex - sx, ey - sy)
                    if edge_len < 0.6:
                        continue
                    placed_in_room += 1
                    outlet_counter += 1
                    mx = (sx + ex) / 2.0
                    my = (sy + ey) / 2.0
                    # Step slightly inward toward room centroid
                    dx, dy = cx - mx, cy - my
                    dist = math.hypot(dx, dy) or 1.0
                    ox_m = mx + 0.18 * (dx / dist)
                    oy_m = my + 0.18 * (dy / dist)
                    opx, opy = _to_pdf(ox_m, oy_m)

                    self._draw_outlet_symbol(c, opx, opy, outlet_counter, "GFCI" if is_wet_room else "")

                    if panel_pdf is not None:
                        c.setStrokeColorRGB(0.65, 0.35, 0.15)
                        c.setLineWidth(0.18)
                        c.setDash(3, 2)
                        c.line(opx, opy, *panel_pdf)
                        c.setDash()

            # Label room cleanly at its own centroid with actual room outlet count
            outlet_noun = "outlet" if placed_in_room == 1 else "outlets"
            outlet_note = f"{placed_in_room} {outlet_noun}" if placed_in_room else "Outlets pending"
            cpx, cpy = _to_pdf(cx, cy)
            if source_symbols:
                name_half_width = c.stringWidth(room_name, _font(bold=True), 7.5) / 2
                count_half_width = c.stringWidth(outlet_note, _font(), 6) / 2
                for offset_x, offset_y in product(
                    (0, -6, 6, -10, 10, -16, 16), (0, 6.5, -7.5, 11, -12, 16, -16),
                ):
                    label_x, label_y = cpx + offset_x * mm, cpy + offset_y * mm
                    label_bounds = (
                        (label_x - name_half_width, label_y + mm,
                         label_x + name_half_width, label_y + 5 * mm),
                        (label_x - count_half_width, label_y - 4 * mm,
                         label_x + count_half_width, label_y - 0.35 * mm),
                    )
                    if all(
                        draw_left <= bound[0] and bound[2] <= draw_right
                        and draw_bottom <= bound[1] and bound[3] <= draw_top
                        and not any(ink_conflicts(bound, box, 0.25) for box in occupied)
                        for bound in label_bounds
                    ):
                        cpx, cpy = label_x, label_y
                        occupied.extend(label_bounds)
                        break
            c.setFont(_font(bold=True), 7.5)
            c.setFillColorRGB(0.1, 0.1, 0.3)
            c.drawCentredString(cpx, cpy + 2.0 * mm, room_name)
            c.setFont(_font(), 6)
            c.setFillColorRGB(0.35, 0.35, 0.35)
            c.drawCentredString(cpx, cpy - 2.5 * mm, outlet_note)

        for index, ((opx, opy, note), note_position) in enumerate(
            zip(source_symbols, source_note_positions, strict=True), start=1,
        ):
            if note_position is not None and note_position != (opx, opy - 4 * mm):
                label_x, label_y = note_position
                c.setStrokeColorRGB(0.35, 0.35, 0.35)
                c.setLineWidth(0.3)
                c.line(opx, opy, label_x, label_y + (0.8 * mm if label_y < opy else -mm))
            self._draw_outlet_symbol(c, opx, opy, index, "")
            if note_position is not None:
                c.setFont(_font(bold=True), 4)
                c.drawCentredString(*note_position, note)

        # Legend
        legend_x = draw_left + 5.0 * mm
        legend_y = draw_bottom - 8.0 * mm
        c.setFont(_font(bold=True), 7)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        legend = ("R = Receptacle (Outlet)   Labels link to circuit schedule" if comp_floor is not None
                  else "R = Receptacle (Outlet)   --- = Circuit Homerun")
        c.drawString(legend_x, legend_y, legend)
        c.drawString(legend_x, legend_y - 3.5 * mm, "Panel = Electrical Distribution Panel")
        protection_legend = ("RCD = Circuit protection. See circuit schedule for RCBO/GFCI type."
                             if comp_floor is not None else "GFCI = Wet-area protected receptacle")
        c.drawString(legend_x, legend_y - 7.0 * mm, protection_legend)
        c.drawString(
            legend_x,
            legend_y - 10.5 * mm,
            "Units: room dimensions in m; receptacle mounting heights and conduit sizes in mm",
        )
        if comp_floor is None:
            c.drawString(
                legend_x,
                legend_y - 14.0 * mm,
                "Typical mounting: dry area 300 mm AFFL; wet-area GFCI 1200 mm AFFL; conduit 20 mm PVC",
            )

        # Title block
        self._draw_title_block(
            c, page_size, input_data, audit_tag,
            view_name, sheet_index, sheet_count,
            source_status=source_status,
        )

        # Info text
        c.setFont(_font(), 6)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawString(
            SHEET_MARGIN_MM * mm, 5.0 * mm,
            f"Generated by SCAFFOLD. Preliminary until engineer sign-off. "
            f"Scale: 1:{DEFAULT_DRAWING_SCALE}. Outlet spacing per NEC (วสท.).",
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

    @staticmethod
    def _draw_outlet_symbol(
        c: pdf_canvas.Canvas, x: float, y: float, number: int, note: str,
    ) -> None:
        c.setFillColorRGB(1.0, 0.9, 0.4)
        c.setStrokeColorRGB(0.3, 0.3, 0.1)
        c.setLineWidth(0.4)
        c.circle(x, y, 2.2 * mm, fill=1, stroke=1)
        c.setFont(_font(), 5)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawCentredString(x, y - 1.4 * mm, f"R{number}")
        if note:
            c.setFont(_font(bold=True), 4)
            c.drawCentredString(x, y - 4.0 * mm, note)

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

        fields = [
            ("RECEPTACLE PLAN (E4)", _font(bold=True), 10),
            (input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT", _font(), 8),
            (view_name, _font(), 7),
            (f"SHEET E-04 ({sheet_index}/{sheet_count})", _font(), 7),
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
