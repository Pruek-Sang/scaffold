"""Internet, television, WiFi and camera plans of E4, read from the points frozen in the Run."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, box
from shapely.geometry.base import BaseGeometry
from shapely.ops import polygonize, unary_union

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M, select_plan_drawing_scale
from app.services.generators.electrical_route_sheet import _name_spot
from app.services.generators.lighting_rcp_generator import _short_room_caption
from app.services.generators.pdf_design_system import (
    INK_PRIMARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.site_works_sheet import TEXT, _Labels

Row = dict[str, Any]
Box = tuple[float, float, float, float]
INK = {"data_tv": HexColor("#0B6E99"), "wifi": HexColor("#2E7D32"), "cctv": HexColor("#B3261E"),
       "rack": HexColor("#37474F"), "riser": HexColor("#37474F"), "entry": HexColor("#6A1B9A")}
KIND_TH = {"data_tv": "เน็ต/ทีวี", "wifi": "WiFi", "cctv": "กล้อง", "rack": "ตู้พักสาย", "entry": "จุดรับเน็ต"}
HALF = 5.0
ARROW = 24.0  # The direction of the provider's line, not its length.


def _layout(input_data: GeneratorInput) -> Row:
    return ((input_data.calc_results or {}).get("electrical") or {}).get("communication_layout") or {}


def communication_pages(input_data: GeneratorInput) -> list[Row]:
    """One plan for each storey that has a point, then the riser. Earlier Runs have none."""
    layout, spec = _layout(input_data), input_data.spec_json
    geometry = (spec if isinstance(spec, dict) else {}).get("architecture_geometry") or {}
    if not layout.get("rack") or not geometry.get("floors"):
        return []
    floors = sorted(geometry["floors"], key=lambda row: row["floor_number"])
    pages: list[Row] = []
    for floor in floors:
        points = [point for point in layout["points"] if point["floor_id"] == floor["id"]]
        rack = layout["rack"] if layout["rack"]["floor_id"] == floor["id"] else None
        source = next((row["floor_number"] for row in floors if row["id"] == layout["rack"]["floor_id"]), None)
        # On another storey the conduits come through the slab over the rack.
        riser = None if rack or not any(point["path"] for point in points) else {
            **layout["rack"], "from": f"{layout['rack']['mark']} ชั้น {source}"}
        if points or rack:
            pages.append({"kind": "communication", "floor": floor, "points": points, "rack": rack, "riser": riser, "layout": layout,
                          "thai": f"อินเทอร์เน็ต ทีวี และกล้อง ชั้น {floor['floor_number']}",
                          "english": f"COMMUNICATION PLAN L{floor['floor_number']}"})
    pages.append({"kind": "communication", "floor": None, "floors": floors, "layout": layout,
                  "thai": "ผังเดินสายสื่อสาร", "english": "COMMUNICATION RISER"})
    return pages


def draw_communication_page(
    c: pdf_canvas.Canvas, page_size: tuple[float, float], input_data: GeneratorInput, page: Row,
    *, audit_tag: str, is_prelim: bool, sheet_no: str,
) -> int | None:
    """Draw one storey or the riser. Returns the plan scale, or nothing for the riser."""
    w, h = page_size
    portrait = h > w
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
    geometry = input_data.spec_json["architecture_geometry"]
    names = {str(room["id"]): _short_room_caption(str(room["name"])) for room in geometry["rooms"]}
    walls: list[Row] = []
    scale, bounds = None, (0.0, 0.0, 0.0, 0.0)
    if page["floor"]:
        walls = [r for r in geometry["walls"] if r["floor_id"] == page["floor"]["id"]]
        spots = [(float(r[f"{k}_x_m"]), float(r[f"{k}_y_m"])) for r in walls for k in ("start", "end")]
        spots += [(float(p["x_m"]), float(p["y_m"])) for p in page["points"]]
        bounds = (min(p[0] for p in spots), min(p[1] for p in spots), max(p[0] for p in spots), max(p[1] for p in spots))
        plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(
            "A3", "portrait" if portrait else "landscape", plan_width_ratio=0.56)
        scale = select_plan_drawing_scale(
            (0.0, 0.0, (bounds[2] - bounds[0]) * MM_PER_M, (bounds[3] - bounds[1]) * MM_PER_M),
            viewport_width_mm=max(plan_w - 24.0, 40.0), viewport_height_mm=max(plan_h - 34.0, 40.0))
    label = f"1:{scale}" if scale else "NTS"
    plan, side, typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
        project_code=input_data.project_code or "-", drawing_title_th=page["thai"], drawing_title_en=page["english"],
        scale_text=label, sheet_no=sheet_no, sheet_tag="A3P" if portrait else "A3L",
        status_text=status, short_ref=short_audit_ref(audit_tag), plan_width_ratio=0.56, show_side_panel=True)
    x, y, width, height = plan
    top = draw_go_eng_view_title(c, x, y + height, page["thai"], page["english"], label, typo, max_width=width - 2 * mm)
    c.saveState()
    if scale:
        unnamed = _draw_floor(c, (x, y, width, top - y), page, geometry, walls, bounds, scale)
        c.restoreState()
        _draw_floor_panel(c, side, typo, page, names, unnamed)
    else:
        _draw_riser(c, (x, y, width, top - y), page)
        c.restoreState()
        _draw_riser_panel(c, side, typo, page, names)
    return scale


def _symbol(c: pdf_canvas.Canvas, kind: str, x: float, y: float) -> None:
    c.setStrokeColor(INK[kind])
    c.setFillColor(white)
    c.setLineWidth(1.0)
    if kind == "wifi":
        c.circle(x, y, HALF, fill=1, stroke=1)
        c.setFillColor(INK[kind])
        c.circle(x, y, 1.6, fill=1, stroke=0)
    elif kind == "rack":
        c.rect(x - HALF, y - HALF, 2 * HALF, 2 * HALF, fill=1, stroke=1)
        for offset in (-2, 0, 2):
            c.line(x - 3, y + offset, x + 3, y + offset)
    elif kind == "riser":
        c.circle(x, y, HALF, fill=1, stroke=1)
        c.line(x, y - 3, x, y + 3)
        for turn in (-1, 1):
            c.line(x, y + 3, x + 2 * turn, y + 0.5)
    elif kind == "entry":
        path = c.beginPath()
        path.moveTo(x, y + HALF)
        for dx, dy in ((HALF, 0), (0, -HALF), (-HALF, 0)):
            path.lineTo(x + dx, y + dy)
        path.close()
        c.drawPath(path, fill=1, stroke=1)
    else:
        path = c.beginPath()
        corners = ((-HALF, -4), (HALF, -4), (0, HALF)) if kind == "data_tv" else ((-HALF, 0), (HALF, HALF), (HALF, -HALF))
        path.moveTo(x + corners[0][0], y + corners[0][1])
        for dx, dy in corners[1:]:
            path.lineTo(x + dx, y + dy)
        path.close()
        c.drawPath(path, fill=1, stroke=1)


def _draw_floor(
    c: pdf_canvas.Canvas, plan: Box, page: Row, geometry: Row, walls: list[Row], bounds: Box, scale: int,
) -> list[str]:
    x, y, width, height = plan
    unit = MM_PER_M * mm / scale
    left = x + (width - (bounds[2] - bounds[0]) * unit) / 2
    low = y + (height - (bounds[3] - bounds[1]) * unit) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (float(px) - bounds[0]) * unit, low + (float(py) - bounds[1]) * unit

    labels = _Labels(c, (x + 2, y + 2, x + width - 2, y + height - 2))
    sides: dict[str, list[LineString]] = {}
    c.setStrokeColor(HexColor("#A9B2BA"))
    for wall in walls:
        a, b = (at(wall[f"{k}_x_m"], wall[f"{k}_y_m"]) for k in ("start", "end"))
        c.setLineWidth(max(1.0, float(wall["thickness_m"]) * unit))
        c.line(*a, *b)
        sides.setdefault(str(wall["room_id"]), []).append(LineString((a, b)))
    marks = [(*at(row["x_m"], row["y_m"]), row["mark"], row.get("kind", "rack"))
             for row in [*([page["rack"]] if page["rack"] else []), *page["points"]]]
    if riser := page["riser"]:
        marks.append((*at(riser["x_m"], riser["y_m"]), f"จาก {riser['from']}", "riser"))
    lines = [(at(*a[:2]), at(*b[:2]), point["kind"]) for point in page["points"]
             for a, b in pairwise(point["path"] or ()) if a[:2] != b[:2]]
    arrows = []
    for point in page["points"]:
        if drop := point.get("drop"):
            (rx, ry, _rz), (ex, ey, _ez) = drop["path"]
            run = math.dist((rx, ry), (ex, ey))
            px, py = at(ex, ey)
            arrows.append((px, py, (rx - ex) / run, (ry - ey) / run))
    ink: list[BaseGeometry] = [LineString((a, b)) for a, b, _kind in lines]
    ink += [LineString(((px, py), (px + u * ARROW, py + v * ARROW))) for px, py, u, v in arrows]
    ink += [box(px - HALF, py - HALF, px + HALF, py + HALF) for px, py, _mark, _kind in marks]
    busy = unary_union(ink)
    font = get_pdf_font_name(bold=False)
    names: list[tuple[float, float, float, str]] = []
    for room in geometry["rooms"]:
        if edges := sides.get(str(room["id"])):
            outline = unary_union(edges)
            shape = max(polygonize(outline), key=lambda part: part.area, default=box(*outline.bounds))
            name = _short_room_caption(str(room["name"]))
            half = c.stringWidth(name, font, TEXT) / 2 + 3
            cx, cy = _name_spot(shape, half, busy)
            names.append((cx, cy, half, name))
            labels.taken.append((cx - half, cy - 7, cx + half, cy + 8))
    c.setLineWidth(0.7)
    c.setDash(3, 2)
    for a, b, kind in lines:
        c.setStrokeColor(INK[kind])
        c.line(*a, *b)
    c.setDash()
    # A narrow room has no clear strip, so the conduit breaks behind the name of that room.
    c.setFont(font, TEXT)
    for cx, cy, half, name in names:
        if busy.intersects(box(cx - half, cy - 6, cx + half, cy + 6)):
            c.setFillColor(white)
            c.rect(cx - half, cy - 6, 2 * half, 12, fill=1, stroke=0)
        c.setFillColor(HexColor("#66727D"))
        c.drawCentredString(cx, cy - 4, name)
    c.setStrokeColor(INK["entry"])
    for px, py, u, v in arrows:
        # The tip lies at the house, because the line arrives there from the road.
        c.line(px + u * ARROW, py + v * ARROW, px + u * HALF, py + v * HALF)
        for turn in (-1, 1):
            c.line(px + u * HALF, py + v * HALF, px + u * (HALF + 5) - v * 3 * turn, py + v * (HALF + 5) + u * 3 * turn)
    for px, py, _mark, kind in marks:
        _symbol(c, kind, px, py)
        labels.hold(px, py, HALF)
    unnamed: list[str] = []
    for px, py, mark, _kind in marks:
        try:
            labels.put(px, py, mark, HALF)
        except ValueError:
            unnamed.append(mark)
    return unnamed


def _length(point: Row) -> str:
    return "รอข้อมูล" if point["length_m"] is None else f"{point['length_m']:.2f}"


def _draw_floor_panel(c: pdf_canvas.Canvas, side: Box, typo: Any, page: Row, names: dict[str, str],
                      unnamed: list[str]) -> None:
    sx, sy, sw, sh = side
    rows: list[tuple[Any, ...]] = []
    if rack := page["rack"]:
        rows.append((rack["mark"], KIND_TH["rack"], names[str(rack["room_id"])], f"{rack['height_m']:.2f}", "–", "–"))
    rows += [(p["mark"], KIND_TH[p["kind"]], names[str(p["room_id"])], f"{p['height_m']:.2f}", p["cables"], _length(p))
             for p in page["points"]]
    cursor = draw_go_eng_panel_table(
        c, sx, sy + sh - 4, sw, section_title="จุดสื่อสารในชั้นนี้",
        headers=("รหัส", "ชนิด", "ห้อง", "สูง (ม.)", "สาย", "ท่อ (ม.)"), rows=rows,
        col_ratios=(48, 58, 84, 44, 34, 50), right_align_cols={3, 4, 5}, font_size=TEXT, typo=typo, min_y=sy,
        require_complete=True) - 6
    notes = ["สามเหลี่ยมตั้งคือเต้ารับเน็ต/ทีวี วงกลมคือ WiFi ติดฝ้า สามเหลี่ยมนอนคือกล้อง สี่เหลี่ยมคือตู้พักสาย",
             "เส้นประคือท่อเหนือฝ้าจากตู้พักสายไปแต่ละจุด หลบคาน เสา ท่อน้ำ บันได และท่อไฟในแบบ",
             "ความสูงวัดจากพื้นสำเร็จของชั้น"]
    if page["riser"]:
        notes.append(f"วงกลมมีลูกศรคือจุดที่ท่อขึ้นจาก {page['riser']['from']}")
    if len(page["points"]) > 1:
        notes.append("ท่อที่ไปทางเดียวกันเขียนทับเป็นเส้นเดียว งานจริงเป็นท่อแยก หนึ่งเส้นต่อหนึ่งจุด")
    if any(p["kind"] == "cctv" for p in page["points"]):
        notes.append("กล้องที่ประตูระบุห้องด้านในของประตูนั้น ตัวกล้องอยู่นอกบ้าน")
    for point in page["points"]:
        if drop := point.get("drop"):
            text = (f"สี่เหลี่ยมข้าวหลามตัดคือจุดรับสายเน็ต ลูกศรคือสายจากแนวเขตด้านถนน ยาว "
                    f"{drop['length_m']:.2f} ม. ผู้ให้บริการเป็นผู้เดินสาย")
            notes.append(text + (" แนวนี้ผ่านเหนือส่วนของบ้าน ต้องตรวจก่อน" if drop["over_house"] else ""))
    if crossed := [p["mark"] for p in page["points"] if p.get("crosses")]:
        notes.append("ท่อยังผ่านคาน เสา ท่อน้ำ หรือท่อไฟ ต้องย้ายแนว " + ", ".join(crossed))
    notes += [f"ยังวางไม่ได้ {gap['reason']}" for gap in page["layout"]["gaps"] if gap["floor_id"] == page["floor"]["id"]]
    if unnamed:
        notes.append("ไม่มีที่ว่างเขียนรหัส " + ", ".join(unnamed))
    draw_go_eng_panel_notes(c, sx, cursor, sw, section_title="การอ่านแบบ", notes=notes, typo=typo, min_y=sy + 4)


def _draw_riser(c: pdf_canvas.Canvas, plan: Box, page: Row) -> None:
    """The rack at the foot of one trunk, and every point of each storey on its own branch."""
    x, y, width, height = plan
    rack, floors = page["layout"]["rack"], page["floors"]
    bold, regular = get_pdf_font_name(bold=True), get_pdf_font_name(bold=False)
    band = min((height - 30) / len(floors), 190.0)
    foot = y + (height - band * len(floors)) / 2
    trunk = x + 78
    tops: list[float] = []
    for index, floor in enumerate(floors):
        base = foot + index * band
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(1.2)
        c.line(x + 4, base, x + width - 6, base)
        c.setFillColor(INK_PRIMARY)
        c.setFont(regular, TEXT)
        c.drawString(x + 6, base + 5, f"ชั้น {floor['floor_number']}")
        points = [p for p in page["layout"]["points"] if p["floor_id"] == floor["id"]]
        if not points:
            continue
        run = base + band - 26
        tops.append(run)
        step = (x + width - 20 - trunk - 24) / len(points)
        c.setLineWidth(0.9)
        c.line(trunk, run, trunk + 24 + step * (len(points) - 0.5), run)
        for place, point in enumerate(points):
            px = trunk + 24 + step * (place + 0.5)
            c.setStrokeColor(INK[point["kind"]])
            c.line(px, run, px, base + 46 + HALF)
            _symbol(c, point["kind"], px, base + 46)
            c.setFillColor(INK_PRIMARY)
            c.setFont(bold, TEXT)
            c.drawCentredString(px, base + 28, point["mark"])
            c.setFont(regular, TEXT)
            c.drawCentredString(px, base + 15, f"{point['cables']}xCat6" if point["cables"] else "Fiber")
            c.setStrokeColor(INK_PRIMARY)
    level = foot + 40
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(1.2)
    if tops:
        c.line(trunk, level, trunk, max(tops))
    c.setFillColor(HexColor("#E8EEF4"))
    c.rect(trunk - 26, level - 9, 52, 18, fill=1, stroke=1)
    c.setFillColor(INK_PRIMARY)
    c.setFont(bold, TEXT)
    c.drawCentredString(trunk, level - 4, rack["mark"])


def _draw_riser_panel(c: pdf_canvas.Canvas, side: Box, typo: Any, page: Row, names: dict[str, str]) -> None:
    sx, sy, sw, sh = side
    layout = page["layout"]
    totals, counts = layout["quantities"], layout["quantities"]["points"]

    def shown(value: Any, unit: str) -> str:
        return "รอข้อมูล" if value is None else f"{value:g} {unit}"

    rows = [("ตู้พักสาย", "1 ตู้"), ("เต้ารับเน็ต/ทีวี", f"{counts['data_tv']} จุด"),
            ("WiFi ติดฝ้า", f"{counts['wifi']} จุด"), ("กล้องวงจรปิด", f"{counts['cctv']} จุด"),
            ("จุดรับสายเน็ตเข้าบ้าน", f"{counts['entry']} จุด"),
            ("สาย Cat6 ตามแนวร่าง", shown(totals["cable_m"], "ม.")),
            ("สาย Cat6 รวมเผื่อ", shown(totals["cable_with_spare_m"], "ม.")),
            ("ท่อ uPVC 1/2 นิ้ว", shown(totals["conduit_m"], "ม."))]
    cursor = draw_go_eng_panel_table(
        c, sx, sy + sh - 4, sw, section_title="จำนวนรวมทั้งหลัง", headers=("รายการ", "จำนวน"), rows=rows,
        col_ratios=(170, 90), right_align_cols={1}, font_size=TEXT, typo=typo, min_y=sy, require_complete=True) - 6
    notes = [f"ตู้พักสายอยู่ที่ {names[str(layout['rack']['room_id'])]} ข้างเต้ารับเดิม สายทุกเส้นเดินกลับตู้นี้",
             "ท่อหนึ่งเส้นต่อหนึ่งจุด ยังไม่รวมข้อต่อและกล่อง ท่อจุดรับเน็ตร้อยไฟเบอร์ของผู้ให้บริการ",
             "งบรวมเฉพาะตู้ เต้ารับ สาย ท่อ และค่าเดินสาย ไม่รวมตัวกล้อง เครื่องบันทึก และเครื่อง WiFi",
             *(str(text) for text in layout["holds"])]
    draw_go_eng_panel_notes(c, sx, cursor, sw, section_title="ข้อกำหนดและงานที่รอ", notes=notes, typo=typo, min_y=sy + 4)
