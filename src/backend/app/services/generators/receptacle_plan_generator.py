"""PDF Receptacle Plan Generator (E4) — adaptive GO-Engineering outlet plan with schedule."""

from __future__ import annotations

import io
import logging
import math
from collections import Counter, defaultdict
from collections.abc import Sequence
from itertools import product
from typing import Any

from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import getAscentDescent
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import nearest_points, unary_union

from app.services.electrical_route_review import routed_circuits
from app.services.generators.base import (
    BaseGenerator,
    DXFDeviceInput,
    DXFFloorInput,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.communication_sheet import communication_pages, draw_communication_page
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    build_audit_tag,
    choose_sheet_orientation,
    paper_size_pt,
    safe_float,
    select_plan_drawing_scale,
)
from app.services.generators.electrical_route_sheet import draw_route_page, route_pages
from app.services.generators.electrical_symbol_registry import device_inward_normal
from app.services.generators.geometry_loader import (
    GeometryData,
    WallSegment,
    load_geometry,
)
from app.services.generators.lighting_rcp_generator import (
    RCPLayoutCapacityError,
    _room_leader_anchor,
    _short_room_caption,
)
from app.services.generators.mechanical_sheet import draw_mechanical_page, mechanical_pages
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    DRAFTING_INK,
    INK_PRIMARY,
    SURFACE_CARD,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.panel_review_notes import panel_swing_warning
from app.services.generators.power_annotation_layout import Bounds, ink_conflicts
from app.services.wall_outlet_review import covered_devices

logger = logging.getLogger("scaffold.generators.receptacle_plan_pdf")

MM_PER_M = 1000.0


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _fit_outlet_radius_mm(
    center: tuple[float, float], radius_mm: float, fixed_ink: Sequence[BaseGeometry],
) -> float:
    """Fit the paper symbol outside a door swing or cabinet without moving its Run point."""
    point = Point(center)
    space = min((point.distance(mark) for mark in fixed_ink), default=math.inf)
    # Allow for the circle's half stroke and 0.15 mm of white paper. At Ø3 mm
    # the two 0.55 pt slot strokes still have over 1 mm of clear space between them.
    available = (space - .55 / 2) / mm - .15
    return available if 1.5 <= available < radius_mm else radius_mm


def _short_tag_leader(x: float, y: float, radius: float, bounds: Bounds) -> LineString | None:
    """Use the same circle-to-label segment for placement and drawing, in points."""
    x0, y0, x1, y1 = bounds
    ex, ey = max(x0, min(x, x1)), max(y0, min(y, y1))
    span = math.hypot(ex - x, ey - y)
    if span <= radius + .5 * mm:
        return None
    return LineString([(x + (ex - x) * radius / span, y + (ey - y) * radius / span), (ex, ey)])


def _place_short_tag(
    canvas: pdf_canvas.Canvas,
    x: float,
    y: float,
    tag: str,
    font_size: float,
    occupied: list[Bounds],
    left: float,
    right: float,
    bottom: float,
    top: float,
    *,
    radius: float | None = None,
    other_ink: Sequence[BaseGeometry] = (),
) -> tuple[float, float]:
    half_w = canvas.stringWidth(tag, _font(bold=True), font_size) / 2.0 + 1.0
    h_above = font_size * 0.95
    h_below = font_size * 0.30
    # Search from the symbol outwards. Centre offsets refer to the ink, not
    # the baseline. Horizontal positions keep tags clear of vertical walls.
    offsets = product((0, 6, -6, 9, -9, 13, -13, 17, -17, 22, -22),
                      (0, -6, 6, -9, 9, -13, 13, -17, 17, -22, 22))
    fallback = None
    for dx, dy in sorted(offsets, key=lambda p: math.hypot(*p)):
        if dx == dy == 0:
            continue
        tx, ty = x + dx * mm, y + dy * mm - (h_above - h_below) / 2
        bounds = (tx - half_w, ty - h_below, tx + half_w, ty + h_above)
        if (
            left <= bounds[0]
            and bounds[2] <= right
            and bottom <= bounds[1]
            and bounds[3] <= top
            and not any(ink_conflicts(bounds, box, 0.5) for box in occupied)
        ):
            if radius is not None:
                # Keep the nearest readable label if every route is obstructed.
                if fallback is None:
                    fallback = (tx, ty, bounds)
                leader = _short_tag_leader(x, y, radius, bounds)
                label = box(*bounds)
                if any(label.distance(mark) < .5 or (leader is not None and leader.distance(mark) < .5)
                       for mark in other_ink):
                    continue
            occupied.append(bounds)
            return tx, ty
    if fallback is not None:
        tx, ty, bounds = fallback
        occupied.append(bounds)
        return tx, ty
    raise ValueError(f"E4 has no readable position for {tag} at the issued scale")


def _name_outside(
    c: pdf_canvas.Canvas, name: str, room: Polygon, house: BaseGeometry, font_size: float,
    occupied: list[Bounds], wall_count: int, limits: Bounds, *, subtitle: str = "",
) -> bool:
    """Name a room that is too narrow for its caption beside the plan, with a leader to a clear spot inside.

    The first `wall_count` boxes in `occupied` are walls. Only the leader may cross them.
    """
    centre = room.centroid
    try:
        anchor = Point(_room_leader_anchor((centre.x, centre.y), list(room.exterior.coords)[:-1], occupied))
    except RCPLayoutCapacityError:
        return False
    half_w, half_h = c.stringWidth(name, _font(bold=True), font_size) / 2 + 1, font_size * .62
    name_offset = -.34 * font_size
    subtitle_offset = 0.0
    if subtitle:
        ascent, descent = getAscentDescent(_font(bold=True), font_size)
        sub_ascent, sub_descent = getAscentDescent(_font(), font_size)
        # Keep both lines inside the leader's exclusion box at the actual font metrics.
        leading = max(1.0, font_size * .18)
        block = ascent - descent + leading + sub_ascent - sub_descent
        name_offset = block / 2 - ascent
        subtitle_offset = -block / 2 - sub_descent
        half_w = max(half_w, c.stringWidth(subtitle, _font(), font_size) / 2 + 1)
        half_h = block / 2 + 1
    marks = [box(*area) for area in occupied[wall_count:]]
    # A door swing can block every path to the centre of a long hallway.
    # Leave space for the 0.35 mm dot and 1 mm of clear paper at its near end.
    clearance = (1.0 + .35) * mm
    interior = room.buffer(-1.5 * mm)
    left, bottom, right, top = limits
    step = 2 * mm
    spots = [(left + half_w + i * step, bottom + half_h + j * step)
             for i in range(max(0, int((right - left - 2 * half_w) / step) + 1))
             for j in range(max(0, int((top - bottom - 2 * half_h) / step) + 1))]
    for x, y in sorted(spots, key=lambda spot: anchor.distance(box(
            spot[0] - half_w, spot[1] - half_h, spot[0] + half_w, spot[1] + half_h))):
        area = (x - half_w, y - half_h, x + half_w, y + half_h)
        label = box(*area)
        if label.distance(house) < 1.5 * mm or any(ink_conflicts(area, used, 0.5) for used in occupied):
            continue
        target = anchor
        end = nearest_points(target, label)[1]
        leader = LineString([target, end])
        if any(leader.intersects(mark) for mark in marks):
            if interior.is_empty:
                continue
            target = nearest_points(interior, Point(x, y))[0]
            dot = (target.x, target.y, target.x, target.y)
            if any(ink_conflicts(dot, used, clearance) for used in occupied):
                continue
            end = nearest_points(target, label)[1]
            leader = LineString([target, end])
            if any(leader.intersects(mark) for mark in marks):
                continue
        occupied.append(area)
        c.saveState()
        c.setStrokeColorRGB(.35, .35, .35)
        c.setFillColorRGB(.35, .35, .35)
        c.setLineWidth(.35)
        c.line(target.x, target.y, end.x, end.y)
        c.circle(target.x, target.y, .35 * mm, fill=1, stroke=0)
        c.setFont(_font(bold=True), font_size)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(x, y + name_offset, name)
        if subtitle:
            c.setFont(_font(), font_size)
            c.setFillColor(ACCENT_NAVY)
            c.drawCentredString(x, y + subtitle_offset, subtitle)
        c.restoreState()
        return True
    return False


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
    total_wall_m = sum(_wall_length_m(w) for w in wall_segments)
    if room_type in ("kitchen",):
        return max(4, int(total_wall_m / 1.5 + 0.5))
    if room_type in ("bathroom", "toilet", "restroom"):
        return 1
    return max(2, int(total_wall_m / 3.0 + 0.5))


def _infer_e4_orientation(
    comp_floors: Sequence[DXFFloorInput],
    geo: GeometryData,
) -> str:
    xs: list[float] = []
    ys: list[float] = []
    for floor in comp_floors:
        for ws in floor.wall_segments:
            xs.extend([safe_float(ws.get("start_x_mm"), 0.0), safe_float(ws.get("end_x_mm"), 0.0)])
            ys.extend([safe_float(ws.get("start_y_mm"), 0.0), safe_float(ws.get("end_y_mm"), 0.0)])
        for rm in floor.rooms:
            for pt in rm.get("boundary_vertices") or rm.get("vertices") or []:
                if isinstance(pt, dict) and "x_mm" in pt and "y_mm" in pt:
                    xs.append(float(pt["x_mm"]))
                    ys.append(float(pt["y_mm"]))
                elif isinstance(pt, dict) and "x_m" in pt and "y_m" in pt:
                    xs.append(float(pt["x_m"]) * MM_PER_M)
                    ys.append(float(pt["y_m"]) * MM_PER_M)
                elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    vx, vy = float(pt[0]), float(pt[1])
                    if abs(vx) <= 200.0 and abs(vy) <= 200.0:
                        vx, vy = vx * MM_PER_M, vy * MM_PER_M
                    xs.append(vx)
                    ys.append(vy)
    if not xs:
        for w in geo.walls:
            xs.extend([w.start_x_m * MM_PER_M, w.end_x_m * MM_PER_M])
            ys.extend([w.start_y_m * MM_PER_M, w.end_y_m * MM_PER_M])
    if xs and ys:
        return choose_sheet_orientation(max(xs) - min(xs), max(ys) - min(ys))
    return "landscape"


class ReceptaclePlanGenerator(BaseGenerator):
    """Generate adaptive A3 Portrait/Landscape PDF showing receptacle/outlet plan."""

    def document_code(self) -> str:
        return "E4"

    def document_name(self) -> str:
        return "Receptacle Plan (แปลนเต้ารับ)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        is_prelim = self.is_preliminary(input_data.spec_json)
        composition = input_data.dxf_composition
        comp_floors = composition.floors if composition is not None else []

        sheet_orientation = _infer_e4_orientation(comp_floors, geo)
        page_size = paper_size_pt("A3", sheet_orientation)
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
                if (
                    floor_num is None
                    or floor_num not in rooms_by_floor
                    or identity in seen
                    or device.source_status == "needs_data"
                    or not (math.isfinite(device.x_mm) and math.isfinite(device.y_mm))
                ):
                    placement_complete = False
                    continue
                seen.add(identity)
                if device.room_id is not None and device.room_id not in rooms_by_floor[floor_num]:
                    placement_complete = False
                receptacles_by_floor[floor_num].append(device)
            placements = [device for devices in receptacles_by_floor.values() for device in devices]
            checks = {
                "rooms": all(floor.rooms for floor in comp_floors),
                "walls": all(floor.wall_segments or floor.footprint for floor in comp_floors),
                "receptacle_placements": placement_complete and all(
                    receptacles_by_floor[floor.floor_number] for floor in comp_floors
                ),
                "circuit_assignments": all(device.circuit_id for device in placements),
                "protective_devices": all(not device.requires_rcd or device.rcd_type for device in placements),
            }
        if composition is not None and not comp_floors:
            checks["floor_layout"] = False
        source_status = self._compute_source_status(checks, geo=geo)
        if source_status == "verified" and any(
            device.source_status not in {"verified", "engineer_verified"}
            for devices in receptacles_by_floor.values()
            for device in devices
        ):
            source_status = "preliminary"

        drawing_scales: list[int] = []
        covered = self._covered_devices(input_data) if comp_floors else []
        routes = [*route_pages(input_data, covered), *mechanical_pages(input_data),
                  *communication_pages(input_data)] if comp_floors else []
        if not comp_floors and (composition is not None or not input_data.rooms):
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
                sheet_orientation=sheet_orientation,
            )
            drawing_scales.append(DEFAULT_DRAWING_SCALE)
        elif comp_floors:
            sheet_count = len(comp_floors) + len(routes)
            for idx, comp_floor in enumerate(comp_floors, start=1):
                if idx > 1:
                    c.showPage()
                scale = self._draw_receptacle_sheet(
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
                    sheet_orientation=sheet_orientation,
                )
                drawing_scales.append(scale)
            for number, page in enumerate(routes, start=len(comp_floors) + 1):
                c.showPage()
                draw_page = {"mechanical": draw_mechanical_page, "communication": draw_communication_page}.get(
                    page["kind"], draw_route_page)
                route_scale = draw_page(
                    c, page_size, input_data, page, audit_tag=audit_tag, is_prelim=is_prelim,
                    sheet_no=f"E-04 ({number}/{sheet_count})",
                )
                if route_scale is not None:
                    drawing_scales.append(route_scale)
        else:
            scale = self._draw_receptacle_sheet(
                c=c,
                page_size=page_size,
                input_data=input_data,
                audit_tag=audit_tag,
                is_prelim=is_prelim,
                source_status=source_status,
                geo=geo,
                sheet_orientation=sheet_orientation,
            )
            drawing_scales.append(scale)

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
                "sheet_orientation": sheet_orientation,
                "drawing_scales": drawing_scales,
                "drawing_scale": drawing_scales[0] if len(set(drawing_scales)) == 1 else None,
                "source_status": source_status,
                **({"conduit_route_sheets": [page["english"] for page in routes],
                    "covered_wall_devices": covered,
                    **next((page["counts"] for page in routes if "counts" in page), {})} if routes else {}),
            },
        )

    @staticmethod
    def _covered_devices(input_data: GeneratorInput) -> list[dict[str, Any]]:
        """Outlets and switches that the drawn furniture hides. Only Runs with drawn conduits have this review."""
        electrical = (input_data.calc_results or {}).get("electrical") or {}
        if not routed_circuits(electrical):
            return []
        from app.services.generators.floor_plan_pdf_generator import compile_plan_furniture

        pieces = [piece for rows in (compile_plan_furniture(input_data) or {}).values() for piece in rows]
        levels = {str(f["id"]): float(f["level_z_m"]) for f in input_data.spec_json["architecture_geometry"]["floors"]}
        return covered_devices(electrical["coordination_devices"], pieces, levels)

    def _draw_empty_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool = False,
        source_status: str = "needs_data",
        sheet_orientation: str = "landscape",
    ) -> None:
        page_w, page_h = page_size
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)
        sheet_tag = "A3P" if sheet_orientation == "portrait" else "A3L"
        plan_rect, _panel_rect, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th="แปลนปลั๊กไฟและเต้ารับ",
            drawing_title_en="RECEPTACLE PLAN (E4)",
            scale_text="NTS",
            sheet_no="E-04 (1/1)",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            show_side_panel=False,
        )
        px, py, pw, ph = plan_rect
        c.setFont(_font(bold=True), typo.section_heading)
        c.setFillColor(INK_PRIMARY)
        c.drawCentredString(px + pw / 2.0, py + ph / 2.0, "No receptacle plan data available")

    def _draw_receptacle_schedule_panel(
        self,
        c: pdf_canvas.Canvas,
        panel_rect: tuple[float, float, float, float],
        *,
        schedule_rows: list[tuple[str, str, str]],
        comp_floor: DXFFloorInput | None,
        heights_pending: bool,
        typo: SheetTypography,
        panel_notes: tuple[str, ...] = (),
    ) -> None:
        px, py_bot, pw, ph = panel_rect
        heading = "ตารางรายการเต้ารับ (RECEPTACLE SCHEDULE)"
        headers = ("TAG", "รหัสเต้ารับ / RCD / Circuit", "ห้อง / Room")
        font = _font()
        fs = typo.min_label
        notes = [
            "R# = เต้ารับไฟฟ้า (Receptacle) ระบุตำแหน่งบนผัง",
            "RCD = ระบบตัดไฟรั่ว ชนิดแสดงตามวงจรที่ระบุ",
            "Panel = ตู้ควบคุมไฟฟ้า (Distribution Panel)",
        ] if comp_floor is not None else [
            "R# = เต้ารับไฟฟ้า (Receptacle) · เส้นประ = Circuit Homerun",
            "GFCI = เต้ารับป้องกันไฟดูดพื้นที่เปียก (ห้องน้ำ/ครัว)",
            "Panel = ตู้ควบคุมไฟฟ้า (Distribution Panel)",
        ]
        if panel_notes:
            notes[-1:] = panel_notes
        if comp_floor is not None and heights_pending:
            notes.append("ความสูงเหนือพื้นสำเร็จ (mm) รอยืนยัน · Mounting height pending")
        line_count = sum(len(simpleSplit(f"• {note}", font, fs, pw - 4)) for note in notes)
        notes_space = typo.section_heading * 1.5 + (line_count + 1) * fs * 1.42 + 14.0
        min_table_y = py_bot + notes_space
        top = py_bot + ph
        try:
            cur_y = draw_go_eng_panel_table(
                c, px, top, pw, section_title=heading, headers=headers, rows=schedule_rows,
                col_ratios=(.13, .58, .29), typo=typo, font_size=fs,
                min_y=min_table_y, require_complete=True,
            )
        except ValueError:
            gap = 3.0 * mm
            half_width = (pw - gap) / 2
            midpoint = (len(schedule_rows) + 1) // 2
            cur_y = min(
                draw_go_eng_panel_table(
                    c, px + i * (half_width + gap), top, half_width,
                    section_title=f"รายการเต้ารับ {i+1}/2", headers=("TAG", "รหัส / Circuit", "ห้อง"), rows=rows,
                    col_ratios=(.18, .50, .32), typo=typo, font_size=fs,
                    min_y=min_table_y, require_complete=True,
                )
                for i, rows in enumerate((schedule_rows[:midpoint], schedule_rows[midpoint:]))
            )
        draw_go_eng_panel_notes(
            c, px, cur_y, pw, section_title="สัญลักษณ์และข้อกำหนดติดตั้ง (LEGEND & NOTES)",
            notes=notes, typo=typo, font_size=fs, min_y=py_bot,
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
        sheet_orientation: str = "landscape",
    ) -> int:
        page_w, page_h = page_size
        is_portrait = sheet_orientation == "portrait"

        wall_segments_m: list[tuple[float, float, float, float, str]] = []
        rooms_list: list[dict[str, Any]] = []
        room_polys_m: dict[str, list[tuple[float, float]]] = {}
        view_name_en = "RECEPTACLE PLAN"
        view_name_th = "แปลนปลั๊กไฟและเต้ารับ"

        if comp_floor is not None:
            view_name_en = f"RECEPTACLE PLAN - LEVEL {comp_floor.floor_number}"
            view_name_th = f"แปลนปลั๊กไฟและเต้ารับ ชั้น {comp_floor.floor_number}"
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
            self._draw_empty_sheet(
                c, page_size, input_data, audit_tag, is_prelim, source_status,
                sheet_orientation=sheet_orientation,
            )
            return DEFAULT_DRAWING_SCALE
        all_x.extend(device.x_mm / MM_PER_M for device in source_devices)
        all_y.extend(device.y_mm / MM_PER_M for device in source_devices)

        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)

        # Select true standard metric drawing scale matching actual Plan Zone!
        plan_ratio = 0.56 if is_portrait else 0.56
        plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm(
            "A3", sheet_orientation, plan_width_ratio=plan_ratio
        )
        drawing_scale = select_plan_drawing_scale(
            (min_x * MM_PER_M, min_y * MM_PER_M, max_x * MM_PER_M, max_y * MM_PER_M),
            viewport_width_mm=max(plan_w_mm - 12.0, 40.0),
            viewport_height_mm=max(plan_h_mm - 18.0, 40.0),
        )

        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)
        sheet_tag = "A3P" if is_portrait else "A3L"
        plan_rect, panel_rect, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th=view_name_th,
            drawing_title_en=view_name_en,
            scale_text=f"1:{drawing_scale}",
            sheet_no=f"E-04 ({sheet_index}/{sheet_count})",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=plan_ratio,
            show_side_panel=True,
        )

        draw_left, draw_bottom, draw_w, ph = plan_rect
        draw_right = draw_left + draw_w
        draw_top = draw_go_eng_view_title(
            c, draw_left, draw_bottom + ph, view_name_th, view_name_en, f"1:{drawing_scale}", typo,
            max_width=draw_w - 2.0 * mm,
        )
        draw_h = draw_top - draw_bottom

        # Exact true metric projection (uniform scale_x == scale_y == MM_PER_M * mm / drawing_scale)
        plan_scale = MM_PER_M * mm / drawing_scale
        plan_w_pt = (max_x - min_x) * plan_scale
        plan_h_pt = (max_y - min_y) * plan_scale
        origin_x = draw_left + max(4.0 * mm, (draw_w - plan_w_pt) / 2.0)
        origin_y = draw_bottom + max(4.0 * mm, (draw_h - plan_h_pt) / 2.0)

        def _to_pdf(x_m: float, y_m: float) -> tuple[float, float]:
            return (
                origin_x + (x_m - min_x) * plan_scale,
                origin_y + (y_m - min_y) * plan_scale,
            )

        # Draw room fills and walls (preserves 0.2,0.2,0.2 & width 0.55 for Live-27 wall readback!)
        for poly in room_polys_m.values():
            if len(poly) >= 3:
                path = c.beginPath()
                path.moveTo(*_to_pdf(*poly[0]))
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

        # Electrical panel location
        panel_x: float | None = None
        panel_y: float | None = None
        elec_data = input_data.calc_results.get("electrical", {})
        panel_label = "Panel"
        panel_notes: tuple[str, ...] = ()
        warning = None
        screen = None
        if isinstance(elec_data, dict):
            source_panel = elec_data.get("service_panel_placement")
            if isinstance(source_panel, dict) and comp_floor is not None:
                panels = [device for device in (input_data.dxf_composition.devices if input_data.dxf_composition else [])
                          if device.device_type == "distribution_panel"
                          and device.floor_number == comp_floor.floor_number]
                if len(panels) == 1:
                    panel_device = panels[0]
                    panel_label = panel_device.label or panel_label
                    warning = panel_swing_warning(source_panel)
                    if warning:
                        if (panel_label != source_panel["panel_id"]
                                or comp_floor.floor_number != source_panel["floor_number"]
                                or panel_device.host_wall_segment_id != source_panel["host_wall_segment_id"]
                                or math.dist((panel_device.x_mm, panel_device.y_mm),
                                             (source_panel["x_m"] * MM_PER_M, source_panel["y_m"] * MM_PER_M)) > .1):
                            raise ValueError("E4 panel device differs from the reviewed panel")
                        screen = source_panel["placement_review"]
                    panel_x, panel_y = panel_device.x_mm / MM_PER_M, panel_device.y_mm / MM_PER_M
            panel = elec_data.get("panel_location", {}) if not source_panel else {}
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
            panel_x is not None
            and panel_y is not None
            and min_x - 0.5 <= panel_x <= max_x + 0.5
            and min_y - 0.5 <= panel_y <= max_y + 0.5
        )
        if not panel_in_plan and comp_floor is None:
            panel_x = min_x + 0.35
            panel_y = min_y + 0.35

        occupied: list[Bounds] = []
        if comp_floor is not None:
            for sx, sy, ex, ey, _ in wall_segments_m:
                x1, y1 = _to_pdf(sx, sy)
                x2, y2 = _to_pdf(ex, ey)
                occupied.append((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))

        wall_count = len(occupied)
        unnamed_rooms: list[tuple[str, str, Polygon]] = []

        zones: list[Polygon] = []
        fixed_ink: list[BaseGeometry] = []
        panel_pdf = None
        if screen and warning and panel_in_plan:
            c.saveState()
            for key, colour in (("working_xy_m", (1., .89, .69)), ("cabinet_xy_m", (.69, .24, .08))):
                outline = Polygon([_to_pdf(*p) for p in screen[key]])
                zones.append(outline)
                if key == "cabinet_xy_m":
                    fixed_ink.append(outline.buffer(.55 / 2))
                occupied.append(outline.bounds)
                path = c.beginPath()
                points = list(outline.exterior.coords)
                path.moveTo(*points[0])
                for point in points[1:-1]:
                    path.lineTo(*point)
                path.close()
                c.setFillColorRGB(*colour)
                c.setStrokeColorRGB(.50, .18, .04)
                c.setDash([2, 1] if key == "working_xy_m" else [])
                c.setLineWidth(.55)
                c.drawPath(path, fill=1, stroke=1)
            c.restoreState()
            # On the entry wall, keep the full label below the plan so it
            # cannot conceal the cabinet, the swept leaf or the work zone.
            cabinet_left, cabinet_bottom, cabinet_right, _ = zones[1].bounds
            mid = (cabinet_left + cabinet_right) / 2
            label_y = origin_y - 9 * mm
            if label_y >= draw_bottom + 2 * mm and cabinet_bottom - origin_y < 20 * mm:
                c.saveState()
                c.setFont(_font(bold=True), typo.min_label)
                c.setFillColorRGB(.50, .18, .04)
                c.setStrokeColorRGB(.50, .18, .04)
                c.setLineWidth(.45)
                c.line(mid, cabinet_bottom, mid, label_y + 4 * mm)
                c.drawCentredString(mid, label_y, panel_label)
                c.restoreState()
                occupied.append((mid - 6 * mm, label_y - mm, mid + 6 * mm, label_y + 4 * mm))
                occupied.append((mid - .3 * mm, label_y + 4 * mm, mid + .3 * mm, cabinet_bottom))
            work = screen["working_xy_m"]
            width, depth = math.dist(work[0], work[1]), math.dist(work[1], work[2])
            height = screen["mounting_center_above_floor_m"]
            panel_notes = (
                f"{warning[0]}  ·  {warning[1]}",
                f"สีส้มอ่อน {width:.2f} x {depth:.2f} ม.  ·  กึ่งกลางตู้สูง {height:.2f} ม. จากพื้น",
                "ตรวจตำแหน่งตู้และทิศเปิดประตูก่อนติดตั้ง",
            )
        elif panel_x is not None and panel_y is not None and (comp_floor is None or (panel_in_plan and sheet_index == 1)):
            panel_pdf = _to_pdf(panel_x, panel_y)
            ppx, ppy = panel_pdf
            c.setFillColorRGB(0.8, 0.3, 0.1)
            c.setStrokeColorRGB(0.3, 0.1, 0.05)
            c.setLineWidth(0.6)
            c.rect(ppx - 5.5 * mm, ppy - 3.5 * mm, 11.0 * mm, 7.0 * mm, fill=1, stroke=1)
            fixed_ink.append(box(ppx - 5.5 * mm, ppy - 3.5 * mm, ppx + 5.5 * mm, ppy + 3.5 * mm).buffer(.6 / 2))
            c.setFont(_font(bold=True), typo.min_label)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.drawCentredString(ppx, ppy - 1.5 * mm, panel_label)

        # Sort source devices deterministically by coordinates for crisp R1, R2... tags
        sorted_sources = sorted(
            source_devices,
            key=lambda d: (round(d.x_mm, 2), round(d.y_mm, 2), d.label or ""),
        )
        source_room_counts = Counter(device.room_id for device in sorted_sources)
        room_name_by_id = {
            str(rm.get("id") or rm.get("name") or ""): str(rm.get("name", "Room"))
            for rm in rooms_list
        }
        if comp_floor is not None:
            from app.services.generators.floor_plan_pdf_generator import FloorPlanPDFGenerator

            swings = FloorPlanPDFGenerator._paper_door_swings(
                comp_floor.wall_segments, comp_floor.openings,
                lambda point: _to_pdf(point[0] / MM_PER_M, point[1] / MM_PER_M), drawing_scale,
            )
            c.saveState()
            for swing in swings.values():
                sector = swing.clearance()
                hit = any(sector.intersects(zone) for zone in zones)
                if hit:
                    c.setStrokeColorRGB(.75, .19, .10)
                else:
                    c.setStrokeGray(.65)
                stroke = 1.15 if hit else .4
                c.setLineWidth(stroke)
                # The swing sector also includes the open floor and the threshold.
                # Only the leaf and the arc are stroked on this sheet.
                fixed_ink.append(LineString([swing.hinge, swing.leaf_end]).buffer(stroke / 2))
                fixed_ink.append(LineString(sector.exterior.coords[1:-1]).buffer(stroke / 2))
                hx, hy = swing.hinge
                r = swing.radius
                c.line(hx, hy, *swing.leaf_end)
                c.arc(hx - r, hy - r, hx + r, hy + r, startAng=swing.start_angle,
                      extent=swing.end_angle - swing.start_angle)
                occupied.append(sector.bounds)
            c.restoreState()
        if panel_pdf is not None:
            ppx, ppy = panel_pdf
            occupied.append((ppx - 6.0 * mm, ppy - 4.5 * mm, ppx + 6.0 * mm, ppy + 4.5 * mm))
        centers = [_to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M) for device in sorted_sources]
        outlet_radii = [
            min(2.6, (min((math.dist(point, other) for j, other in enumerate(centers) if i != j),
                          default=math.inf) / mm - .45) / 2)
            for i, point in enumerate(centers)
        ]
        outlet_radii = [_fit_outlet_radius_mm(center, radius, fixed_ink)
                        for center, radius in zip(centers, outlet_radii, strict=True)]
        symbols = []
        for (opx, opy), radius in zip(centers, outlet_radii, strict=True):
            if radius <= 0:
                raise ValueError("E4 outlet symbols share a source point at the issued scale")
            symbols.append(Point(opx, opy).buffer(radius * mm))
            clearance = (radius + .7) * mm
            occupied.append((opx - clearance, opy - clearance, opx + clearance, opy + clearance))

        # Draw rooms FIRST (so room_name + "{count} outlet(s)" stays first in PDF text stream for Live-27!)
        fallback_room_count = max(len(rooms_list), 1)
        schedule_rows: list[tuple[str, str, str]] = []
        for rm_idx, rm in enumerate(rooms_list):
            room_type = str(rm.get("type", rm.get("room_type", "living"))).lower()
            room_name = str(rm.get("name", "Room"))
            room_area = safe_float(rm.get("area_m2", 24.0), 24.0)
            is_wet_room = room_type in ("bathroom", "toilet", "restroom", "kitchen")
            rid = str(rm.get("id") or rm.get("name") or "")

            room_polygon = room_polys_m.get(rid)
            room_walls = [(sx, sy, ex, ey) for sx, sy, ex, ey, owner in wall_segments_m if rid and owner == rid]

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
                    dx, dy = cx - mx, cy - my
                    dist = math.hypot(dx, dy) or 1.0
                    ox_m = mx + 0.18 * (dx / dist)
                    oy_m = my + 0.18 * (dy / dist)
                    opx, opy = _to_pdf(ox_m, oy_m)

                    self._draw_outlet_symbol(c, opx, opy, outlet_counter, "")
                    tag = f"R{outlet_counter}"
                    tx, ty = _place_short_tag(
                        c, opx, opy, tag, typo.min_label, occupied,
                        draw_left, draw_right, draw_bottom, draw_top,
                    )
                    c.setFont(_font(bold=True), typo.min_label)
                    c.setFillColor(INK_PRIMARY)
                    c.drawCentredString(tx, ty, tag)
                    schedule_rows.append((tag, "GFCI (Wet Area)" if is_wet_room else "Duplex 16A", room_name))

                    if panel_pdf is not None:
                        c.setStrokeColorRGB(0.65, 0.35, 0.15)
                        c.setLineWidth(0.25)
                        c.setDash(3, 2)
                        c.line(opx, opy, *panel_pdf)
                        c.setDash()

            outlet_noun = "outlet" if placed_in_room == 1 else "outlets"
            outlet_note = f"{placed_in_room} {outlet_noun}" if placed_in_room else "Outlets pending"
            cpx, cpy = _to_pdf(cx, cy)
            rm_fs = typo.room_name  # 13.5 pt Bold on A3
            sub_fs = typo.min_label  # 10.5 pt on A3
            room_caption = room_name
            sub_half_w = c.stringWidth(outlet_note, _font(), sub_fs) / 2.0
            if sorted_sources and room_polygon:
                paper_room = Polygon([_to_pdf(*point) for point in room_polygon]).buffer(-.3 * mm)
                label = None
                for caption in dict.fromkeys((room_name, _short_room_caption(room_name))):
                    name_half_w = c.stringWidth(caption, _font(bold=True), rm_fs) / 2.0
                    for offset_x, offset_y in product(
                        (0, -3, 3, -6, 6, -12, 12, -18, 18),
                        (0, 3, -3, 7, -8, 13, -14, 19, -19),
                    ):
                        lx, ly = cpx + offset_x * mm, cpy + offset_y * mm
                        bounds = (
                            (lx - name_half_w, ly + 1.0 * mm, lx + name_half_w, ly + 6.5 * mm),
                            (lx - sub_half_w, ly - 5.2 * mm, lx + sub_half_w, ly - 0.5 * mm),
                        )
                        if all(paper_room.covers(box(*area))
                               and not any(ink_conflicts(area, used, 0.4) for used in occupied)
                               for area in bounds):
                            label = (lx, ly, caption)
                            occupied.extend(bounds)
                            break
                    if label is not None:
                        break
                if label is None:
                    # Never print a caption across a wall or symbol. The name goes beside the plan,
                    # after the outlet tags have taken their places.
                    unnamed_rooms.append((room_name, outlet_note, Polygon([_to_pdf(*point) for point in room_polygon])))
                    continue
                cpx, cpy, room_caption = label
            c.setFont(_font(bold=True), rm_fs)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(cpx, cpy + 2.2 * mm, room_caption)
            c.setFont(_font(), sub_fs)
            c.setFillColor(ACCENT_NAVY)
            c.drawCentredString(cpx, cpy - 3.6 * mm, outlet_note)

        # Draw source-backed outlets at EXACT coordinates with crisp bold R1/R2... plan tags
        tag_ink: list[BaseGeometry] = []
        for index, device in enumerate(sorted_sources, start=1):
            opx, opy = _to_pdf(device.x_mm / MM_PER_M, device.y_mm / MM_PER_M)
            tag = f"R{index}"
            full_note = device.label or device.circuit_id or tag
            protection = (device.rcd_type or "RCD pending") if device.requires_rcd else ""
            circuit = (device.circuit_id or "Circuit pending") if device.circuit_id != full_note else ""
            height = (f"{device.mounting_height_mm:g} mm"
                      if device.mounting_height_mm is not None and math.isfinite(device.mounting_height_mm)
                      else "")
            full_note = " / ".join(part for part in (full_note, protection, circuit, height) if part)
            rm_name = room_name_by_id.get(str(device.room_id or ""), "")
            schedule_rows.append((tag, full_note, rm_name))

            facing = device_inward_normal(device.properties)
            self._draw_outlet_symbol(c, opx, opy, index, "", facing=facing,
                                     radius_mm=outlet_radii[index - 1])
            radius = outlet_radii[index - 1] * mm
            tx, ty = _place_short_tag(
                c, opx, opy, tag, typo.min_label, occupied,
                draw_left, draw_right, draw_bottom, draw_top,
                radius=radius, other_ink=[*tag_ink, *symbols[:index - 1], *symbols[index:]],
            )
            tag_ink.append(box(*occupied[-1]))
            leader = _short_tag_leader(opx, opy, radius, occupied[-1])
            if leader is not None:
                tag_ink.append(leader)
                c.setStrokeColorRGB(0.35, 0.35, 0.35)
                c.setLineWidth(0.35)
                c.line(*leader.coords[0], *leader.coords[1])
            c.setFont(_font(bold=True), typo.min_label)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(tx, ty, tag)

        house = unary_union([Polygon([_to_pdf(*point) for point in outline])
                             for outline in room_polys_m.values() if len(outline) >= 3])
        for name, subtitle, room in unnamed_rooms:
            if not _name_outside(c, name, room, house, typo.min_label, occupied, wall_count,
                                 (draw_left, draw_bottom, draw_right, draw_top), subtitle=subtitle):
                logger.warning("E4 names %s in the schedule only", name)

        # Draw Right Panel with Full Untruncated Outlet & RCD Schedule + Legend (>= 10.5 pt!)
        self._draw_receptacle_schedule_panel(
            c,
            panel_rect,
            schedule_rows=schedule_rows,
            comp_floor=comp_floor,
            panel_notes=panel_notes,
            heights_pending=not sorted_sources or any(device.mounting_height_mm is None
                                                       or not math.isfinite(device.mounting_height_mm)
                                                       for device in sorted_sources),
            typo=typo,
        )
        return drawing_scale

    @staticmethod
    def _draw_outlet_symbol(
        c: pdf_canvas.Canvas, x: float, y: float, number: int, note: str,
        *, facing: tuple[float, float] | None = None, radius_mm: float = 2.6,
    ) -> None:
        radius = radius_mm * mm
        if facing is not None:
            nx, ny = facing
            c.setStrokeColor(DRAFTING_INK)
            c.setLineWidth(0.65)
            tip = radius + .6 * mm
            stem = radius * (1.4 / 2.6)
            c.line(x - tip * nx, y - tip * ny, x - stem * nx, y - stem * ny)
        c.setFillColor(SURFACE_CARD)
        c.setStrokeColor(DRAFTING_INK)
        c.setLineWidth(0.55)
        c.circle(x, y, radius, fill=1, stroke=1)
        c.setLineWidth(0.55)
        spacing, half_height = radius * (1.1 / 2.6), radius * (0.8 / 2.6)
        c.line(x - spacing, y - half_height, x - spacing, y + half_height)
        c.line(x + spacing, y - half_height, x + spacing, y + half_height)
        if note:
            c.setFont(_font(bold=True), 10.5)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(x, y - 5.2 * mm, note)
