"""Position of every ceiling lamp from the finished wall faces beside it, on its own scaled sheet."""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, box

from app.services.generators.ceiling_zone_sheets import SCALES, _read, _walls
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_SECONDARY,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

Row = dict[str, Any]
PLAN_RATIO = 0.54
REACH_MM = 50_000.0
SIDES = {"left": (-1, 0), "right": (1, 0), "down": (0, -1), "up": (0, 1)}
HEADERS = ("โคม", "รหัส", "ห้อง", "ซ้าย", "ขวา", "ล่าง", "บน", "วงบาน")
RATIOS = (0.08, 0.17, 0.21, 0.10, 0.10, 0.10, 0.10, 0.14)


def lamp_positions(composition: object, lamps: list[Row]) -> list[Row]:
    """Distance in mm along the plan axes from each lamp centre to the first wall face. None means open."""
    from app.services.generators.dxf_generator import architectural_door_sweeps

    result = []
    for floor in sorted(_read(composition, "floors"), key=lambda f: int(_read(f, "floor_number"))):
        number = int(_read(floor, "floor_number"))
        walls = _walls(floor)
        names = {str(r["id"]): str(r["name"]) for r in _read(floor, "rooms")}
        sweeps = [s for shapes in architectural_door_sweeps(
            _read(floor, "openings") or [], _read(floor, "wall_segments") or [], 0.0, 0.0).values() for s in shapes]
        rows = []
        for lamp in lamps:
            if lamp["floor_number"] != number:
                continue
            x, y = float(lamp["x_mm"]), float(lamp["y_mm"])
            spot = Point(x, y)
            faces: dict[str, float | None] = {}
            for side, (dx, dy) in SIDES.items():
                hit = LineString([(x, y), (x + dx * REACH_MM, y + dy * REACH_MM)]).intersection(walls)
                faces[side] = None if hit.is_empty else round(spot.distance(hit), 1)
            home = "ทางเข้า" if lamp.get("mounting") == "wall" else names.get(str(lamp.get("room_id") or ""), "ช่องบันได")
            rows.append({**lamp, "room": home, "faces": faces,
                         "in_door_swing": any(s.covers(spot) for s in sweeps)})
        result.append({"floor_number": number, "walls": walls, "sweeps": sweeps, "lamps": rows})
    return result


def _mm(value: float | None) -> str:
    return "เปิด" if value is None else f"{value:.0f}"


def draw_lamp_position_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], sheet_size: str, audit_tag: str,
                              floors: list[Row], *, project_name: str | None, project_code: str | None) -> list[Row]:
    """One sheet for every floor with a lamp. Raises ValueError when the schedule needs a larger sheet."""
    orientation = "portrait" if size[1] > size[0] else "landscape"
    k = SheetTypography.for_page(size).scale_factor
    pages = []
    for floor in floors:
        if not floor["lamps"]:
            continue
        plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(sheet_size, orientation, plan_width_ratio=PLAN_RATIO)
        x0, y0, x1, y1 = floor["walls"].union(LineString([(p["x_mm"], p["y_mm"]) for p in floor["lamps"]] * 2)).bounds
        need = max((x1 - x0) / (plan_w - 6), (y1 - y0) / (plan_h - 16 * k))
        scale = next((s for s in SCALES if need <= s), math.ceil(need))
        c.showPage()
        page = c.getPageNumber()
        zone, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, *size, project_name=project_name or project_code or "SCAFFOLD PROJECT", project_code=project_code or "-",
            drawing_title_th="ระยะดวงโคมจากผนัง", drawing_title_en="LAMP POSITIONS", scale_text=f"1:{scale}",
            sheet_no=f"E3/{page}", sheet_tag=f"{sheet_size}{'P' if orientation == 'portrait' else 'L'}",
            status_text="PRELIMINARY / REVIEW", short_ref=short_audit_ref(audit_tag), plan_width_ratio=PLAN_RATIO,
            show_side_panel=True)
        drawn = _draw_plan(c, zone, typo, floor, (x0, y0, x1, y1), scale)
        x, y, width, height = panel
        top = draw_go_eng_panel_table(
            c, x, y + height, width, section_title=f"ระยะถึงผิวผนัง ชั้น {floor['floor_number']} (มม.)", headers=HEADERS,
            rows=[(p["tag"], p["label"], p["room"], *(_mm(p["faces"][s]) for s in SIDES),
                   "อยู่ในวง" if p["in_door_swing"] else "-") for p in floor["lamps"]],
            typo=typo, col_ratios=RATIOS, font_size=typo.min_label, require_complete=True, min_y=y)
        swing = [p["tag"] for p in floor["lamps"] if p["in_door_swing"]]
        notes = ["วัดจากศูนย์กลางโคมตามแกนแปลนถึงผิวผนังแรก ผนังหักความหนาแล้ว ยังไม่รวมวัสดุตกแต่ง",
                 "คำว่า เปิด คือไม่มีผนังในทิศนั้น"]
        if any(p.get("mounting") == "wall" for p in floor["lamps"]):
            notes.append("โคมที่ทางเข้าเป็นโคมผนังภายนอก สูงประมาณ 2 ม. ระดับ รุ่น และค่า IP ให้วิศวกรยืนยัน")
        if drawn:
            notes.append("ตัวเลขที่ไม่มีที่ว่างในแปลนให้อ่านจากตาราง")
        if swing:
            notes.append(f"{' '.join(swing)} อยู่เหนือวงเปิดประตูในแปลน ตรวจระดับโคมกับขอบบนบานก่อนติดตั้ง")
        lines = sum(math.ceil(stringWidth(n, get_pdf_font_name(), typo.min_label) / (0.88 * width)) for n in notes)
        if top - typo.section_heading * 1.4 - (lines + 1) * typo.min_label * 1.5 - 4 * len(notes) < y:
            raise ValueError("Lamp position notes do not fit their sheet")
        draw_go_eng_panel_notes(c, x, top, width, section_title="ข้อสังเกต", notes=notes, typo=typo, min_y=y)
        pages.append({"page": page, "floor_number": floor["floor_number"], "scale": scale, "undimensioned": drawn,
                      "lamps": [{"id": p["id"], "tag": p["tag"], "faces_mm": p["faces"],
                                 "in_door_swing": p["in_door_swing"]} for p in floor["lamps"]]})
    return pages


def _draw_plan(c: pdf_canvas.Canvas, zone: tuple[float, float, float, float], typo: SheetTypography, floor: Row,
               bounds: tuple[float, float, float, float], scale: int) -> list[str]:
    """Draw the nearest side in each direction. Return lamps whose figures only fit in the table."""
    left, bottom, width, height = zone
    k, (x0, y0, x1, y1) = typo.scale_factor, bounds
    level = floor["floor_number"]
    top = draw_go_eng_view_title(c, left, bottom + height, f"ชั้น {level}", f"LAMP POSITIONS FLOOR {level}",
                                 f"1:{scale}", typo, max_width=width)
    unit = mm / scale
    ox, oy = left + (width - (x1 - x0) * unit) / 2, bottom + (top - bottom - (y1 - y0) * unit) / 2

    def at(x: float, y: float) -> tuple[float, float]:
        return ox + (x - x0) * unit, oy + (y - y0) * unit

    c.saveState()
    path = c.beginPath()
    wall_ink = []
    for part in getattr(floor["walls"], "geoms", [floor["walls"]]):
        for ring in (part.exterior, *part.interiors):
            first, *rest = [at(*p[:2]) for p in ring.coords[:-1]]
            path.moveTo(*first)
            for point in rest:
                path.lineTo(*point)
            path.close()
            wall_ink.append(LineString([first, *rest, first]))
    c.setFillColor(Color(0.80, 0.82, 0.85))
    c.drawPath(path, fill=1, stroke=0, fillMode=0)
    font, bold, size = get_pdf_font_name(), get_pdf_font_name(bold=True), typo.min_label
    radius = 1.5 * mm
    taken = [Point(at(p["x_mm"], p["y_mm"])).buffer(radius + 0.5) for p in floor["lamps"]]
    missing = []

    def write(text: str, face: str, spots: list[tuple[float, float]]) -> tuple[float, float] | None:
        half_w, half_h = stringWidth(text, face, size) / 2 + 1.0, size * 0.55
        for x, y in spots:
            card = box(x - half_w, y - half_h, x + half_w, y + half_h)
            if any(card.intersects(t) for t in (*taken, *wall_ink)):
                continue
            taken.append(card)
            c.setFillColor(ACCENT_NAVY)
            c.setFont(face, size)
            c.drawCentredString(x, y - size * 0.32, text)
            return x, y
        return None

    c.setStrokeColor(Color(0.62, 0.66, 0.72))
    c.setLineWidth(0.4)
    for sweep in floor["sweeps"]:
        ring = [at(*p[:2]) for p in sweep.exterior.coords]
        for a, b in zip(ring, ring[1:], strict=False):
            c.line(*a, *b)
    for lamp in floor["lamps"]:  # Every tag comes before the first figure.
        x, y = at(lamp["x_mm"], lamp["y_mm"])
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.8)
        c.circle(x, y, radius, fill=0, stroke=1)
        reach = radius + size * 0.75
        wide = radius + stringWidth(lamp["tag"], bold, size) / 2 + 2
        close = [(x + sx * wide * m, y + sy * reach * m) for m in (1.0, 1.4, 1.9)
                 for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1), (0, 1.3), (0, -1.3), (1.2, 0), (-1.2, 0))]
        far = [(x + math.cos(a * math.pi / 12) * d * mm, y + math.sin(a * math.pi / 12) * d * mm)
               for d in range(8, 41, 2) for a in range(24)]
        spot = write(lamp["tag"], bold, [*close, *far])
        if spot is None:
            raise ValueError(f"No room for the tag of lamp {lamp['tag']}")
        if spot not in close:
            c.setLineWidth(0.35)
            away = math.dist(spot, (x, y))
            ux, uy = (spot[0] - x) / away, (spot[1] - y) / away
            c.line(x + ux * radius, y + uy * radius, spot[0] - ux * size * 0.9, spot[1] - uy * size * 0.9)
    for lamp in floor["lamps"]:
        x, y = at(lamp["x_mm"], lamp["y_mm"])
        complete = True
        for pair in (("left", "right"), ("down", "up")):
            known = [(lamp["faces"][s], s) for s in pair if lamp["faces"][s] is not None]
            if not known:
                continue
            distance, side = min(known)
            dx, dy = SIDES[side]
            end = (x + dx * distance * unit, y + dy * distance * unit)
            c.setStrokeColor(INK_SECONDARY)
            c.setLineWidth(0.35)
            c.line(x + dx * radius, y + dy * radius, *end)
            c.line(end[0] - 1.6 * k, end[1] - 1.6 * k, end[0] + 1.6 * k, end[1] + 1.6 * k)
            text = f"{distance:.0f}"
            near = size * 0.7 if dx else stringWidth(text, font, size) / 2 + 2.5
            spots = [(x + dx * distance * unit * f + (0 if dx else s * gap), y + dy * distance * unit * f + (s * gap if dx else 0))
                     for gap in (near, near + radius) for f in (0.5, 0.65, 0.35, 0.8, 0.2) for s in (1, -1)]
            complete = write(text, font, spots) is not None and complete
        if not complete:
            missing.append(lamp["tag"])
    c.restoreState()
    return missing
