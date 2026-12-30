"""Detail sheets for an open deck and for the utility room, added behind the opening cards of A-11.

Black lines are values of the Run. Dashed red lines are a draft for review: a fall, a step and outlets that
the Run does not hold. The sheets change no level, pipe, opening or quantity.
"""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color, white
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.terrace_deck import GUARD_ABOVE_CURB, OUTLET_BODY, ponding_minutes
from app.services.calculators.utility_room import FRONT_CLEAR, MACHINE_DEPTH, MACHINE_WIDTH
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    short_audit_ref,
)
from app.services.generators.house_locator import HouseLocatorContext, draw_chrome_house_locator
from app.services.generators.pdf_fonts import get_pdf_font_name

Row = dict[str, Any]
Box = tuple[float, float, float, float]
PLAN_RATIO = 0.62
SCALES = (10, 15, 20, 25, 30, 40, 50, 75, 100)
DRAFT = Color(0.78, 0.13, 0.10)
CONCRETE = Color(0.80, 0.81, 0.82)
WALL = Color(0.62, 0.64, 0.67)
WATER = Color(0.13, 0.42, 0.72)
DRAIN = Color(0.50, 0.33, 0.16)
PALE = Color(0.95, 0.96, 0.97)
WALL_NAMES = {"y_max": "ผนังหน้าต่าง", "y_min": "ผนังตรงข้าม", "x_min": "ผนังซ้าย", "x_max": "ผนังขวา"}
OPEN_TEXT = {
    "no_outlet": ("ไม่มีจุดระบายน้ำที่พื้น", "เลือกตะแกรง ท่อลง และจุดทิ้ง"),
    "water_over_sill": ("น้ำขังได้สูงกว่า พื้นหน้าประตู", "ทำช่องน้ำล้น และลดระดับพื้น"),
    "no_step": ("พื้นนอกเสมอพื้นใน", "ลดระดับหรือยกธรณี"),
    "guard_not_designed": ("ราวกันตก ยังไม่มีผลิตภัณฑ์ และจุดยึด", "วิศวกรออกแบบราว และฐานยึด"),
    "guard_review": ("ราวกันตก คำนวณเบื้องต้น", "วิศวกรตรวจแรง จุดยึด กระจก"),
    "slab_drop": ("ท้องพื้นต้อง ลดระดับตามร่าง", "วิศวกรตรวจพื้น และคานรอบ"),
    "not_in_bill": ("กันซึม รอเลือกระบบ", "ยืนยันระบบ แล้วขอใบเสนอราคา"),
}
UNITS = {"L/min": "ล./นาที", "mm": "มม.", "m": "ม.", "m2": "ม²"}


class DetailView:
    """Maps millimetres of the building to one scaled view and draws the few marks both sheets share."""

    def __init__(self, c: pdf_canvas.Canvas, typo: SheetTypography, origin: tuple[float, float],
                 start: tuple[float, float], scale: float) -> None:
        self.c, self.typo, self.origin, self.start, self.unit = c, typo, origin, start, mm / scale
        self.font, self.size = get_pdf_font_name(), typo.min_label

    def at(self, x: float, y: float) -> tuple[float, float]:
        return self.origin[0] + (x - self.start[0]) * self.unit, self.origin[1] + (y - self.start[1]) * self.unit

    def pen(self, colour: Color = INK_PRIMARY, width: float = 0.6, dash: tuple[float, ...] = ()) -> None:
        self.c.setStrokeColor(colour)
        self.c.setLineWidth(width)
        if dash:
            self.c.setDash(*dash)
        else:
            self.c.setDash()

    def shape(self, points: list[Any], fill: Color | None = None, stroke: bool = True) -> None:
        path = self.c.beginPath()
        path.moveTo(*self.at(*points[0][:2]))
        for point in points[1:]:
            path.lineTo(*self.at(*point[:2]))
        path.close()
        if fill is not None:
            self.c.setFillColor(fill)
        self.c.drawPath(path, fill=int(fill is not None), stroke=int(stroke))

    def box(self, x0: float, y0: float, x1: float, y1: float, fill: Color | None = None, stroke: bool = True) -> None:
        self.shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, stroke)

    def line(self, *points: tuple[float, float]) -> None:
        for first, second in zip(points, points[1:]):
            self.c.line(*self.at(*first), *self.at(*second))

    def text(self, x: float, y: float, value: str, *, colour: Color = INK_PRIMARY, side: str = "left",
             shift: tuple[float, float] = (0.0, 0.0)) -> None:
        """Write on a white strip. `shift` moves the text on paper, in points."""
        px, py = self.at(x, y)
        px, py = px + shift[0], py + shift[1]
        width = stringWidth(value, self.font, self.size)
        px -= {"left": 0.0, "centre": width / 2, "right": width}[side]
        self.c.setFillColor(white)
        self.c.rect(px - 1, py - self.size * 0.28, width + 2, self.size * 1.2, fill=1, stroke=0)
        self.c.setFillColor(colour)
        self.c.setFont(self.font, self.size)
        self.c.drawString(px, py, value)

    def dimension(self, first: tuple[float, float], second: tuple[float, float], away: float, value: str,
                  colour: Color = INK_PRIMARY) -> None:
        """Dimension of a horizontal or vertical length. `away` is the paper distance from the object."""
        ax, ay = self.at(*first)
        bx, by = self.at(*second)
        level = abs(ay - by) < 0.01
        dx, dy = (0.0, away) if level else (away, 0.0)
        self.pen(colour, 0.35)
        for x, y in ((ax, ay), (bx, by)):
            self.c.line(x + dx * 0.25, y + dy * 0.25, x + dx * 1.12, y + dy * 1.12)
            self.c.line(x + dx - 1.6, y + dy - 1.6, x + dx + 1.6, y + dy + 1.6)
        self.c.line(ax + dx, ay + dy, bx + dx, by + dy)
        width = stringWidth(value, self.font, self.size)
        self.c.saveState()
        self.c.translate((ax + bx) / 2 + dx, (ay + by) / 2 + dy)
        if not level:
            self.c.rotate(90)
        self.c.setFillColor(white)
        self.c.rect(-width / 2 - 1, 1.2, width + 2, self.size, fill=1, stroke=0)
        self.c.setFillColor(colour)
        self.c.setFont(self.font, self.size)
        self.c.drawCentredString(0, 2.4, value)
        self.c.restoreState()


def fit_scale(width_mm: float, height_mm: float, room_w: float, room_h: float) -> int:
    need = max(width_mm * mm / room_w, height_mm * mm / room_h)
    return next((s for s in SCALES if need <= s), math.ceil(need))


def level_text(value: float) -> str:
    return f"{value / 1000:+.3f}"


def deck_notes(deck: Row) -> list[str]:
    draft = deck["draft"]
    curb = min(e["curb_mm"] for e in deck["edges"])
    drained = all(r["code"] != "no_outlet" for r in deck["open"])
    notes = [f"ขอบสูง {curb:.0f} มม. ล้อมพื้นระเบียง"] if drained or deck["flow_lpm"] <= 0 else [
             f"ขอบสูง {curb:.0f} มม. ล้อมพื้นโดยไม่มีจุดระบาย ฝน {deck['rain_mm_h']:g} มม./ชม. (ค่าสมมติของหลังคา) "
             f"บนส่วนไม่มีหลังคา {deck['open_to_sky_m2']:.2f} ม² ทำให้น้ำขึ้นถึงขอบใน {ponding_minutes(curb, deck):.0f} นาที "
             "ถ้าไม่มีน้ำออก"]
    if draft:
        notes += [
            f"ร่าง: ลาด 1:100 จากประตูไปขอบไกล {draft['fall_run_mm'] / 1000:.2f} ม. ลดลง {draft['fall_mm']:.0f} มม. "
            f"ตะแกรง DN{draft['outlet_dn_mm']:.0f} จำนวน {len(draft['outlets_mm'])} จุด วางพ้นคานและเสาในแบบ",
            f"ร่าง: ช่องน้ำล้นที่ระดับ {level_text(draft['overflow_mm'])} ต่ำกว่าพื้นใน {draft['step_mm']:.0f} มม.",
            f"ถ้าใช้ร่างนี้ ท้องพื้นต้องลดประมาณ {draft['slab_drop_mm']:.0f} มม. ซึ่งเปลี่ยนพื้นและคานที่คำนวณไว้ "
            "อีกทางคือยกธรณีประตู ต้องให้วิศวกรและสถาปนิกเลือก"]
    guards = [e["guard"] for e in deck["edges"] if "guard" in e]
    if guards:
        guard = max(guards, key=lambda g: g["post"]["stress_mpa"])
        post, anchor = guard["post"], guard["anchors"][0]
        notes += [
            f"ราว {' '.join(g['code'] for g in guards)} เสา {post['section']} สเตนเลส 304 ทุก {post['spacing_mm']:.0f} มม. "
            f"หน่วยแรง {post['stress_mpa']:.0f} จาก {post['allowable_mpa']:.0f} MPa เอน {post['movement_mm']:.0f} มม. "
            f"กระจกลามิเนต {guard['infill']['glass']}",
            f"แผ่นฐาน {anchor['plate_mm']:.0f}x{anchor['plate_mm']:.0f} {anchor['bars']} หล่อฝังในคาน {anchor['embedment_needed_mm']:.0f} มม. "
            f"แรงดึง {anchor['pull_kn']:.0f} จาก {anchor['pull_capacity_kn']:.0f} kN เสาทะลุขอบก่อลงถึงคาน ห้ามยึดกับขอบก่อ",
            "แรงที่ราวใช้ ASCE 7 เพราะกฎกระทรวง 2566 ไม่ได้กำหนดค่านี้ ผลเป็นเบื้องต้น รอวิศวกรยืนยัน"]
    else:
        notes.append(f"ราวสูง {GUARD_ABOVE_CURB:.0f} มม. เหนือขอบเป็นค่าที่ภาพ A-12 ใช้ ยังไม่ใช่ราวที่ออกแบบรับแรงแล้ว")
    if deck.get("below"):
        notes.append(f"ท่อลงจะผ่าน {', '.join(deck['below'])} ชั้นล่าง ยังไม่มีแนวท่อในข้อมูล")
    return notes


def _deck_plan(view: DetailView, deck: Row) -> None:
    c, size = view.c, view.size
    view.pen(WALL, 0.4)
    view.shape(deck["ring_mm"], PALE)
    view.pen(INK_PRIMARY, 0.6)
    view.shape(deck["clear_mm"], white)
    for edge in deck["edges"]:
        (ax, ay), (bx, by) = edge["line_mm"]
        length = math.dist((ax, ay), (bx, by))
        ux, uy, half = (bx - ax) / length, (by - ay) / length, edge["wall_mm"] / 2
        view.pen(INK_PRIMARY, 0.7)
        view.shape([(ax - uy * half, ay + ux * half), (bx - uy * half, by + ux * half),
                    (bx + uy * half, by - ux * half), (ax + uy * half, ay - ux * half)], CONCRETE)
        view.pen(ACCENT_NAVY, 1.0)
        view.line((ax, ay), (bx, by))
        for post in range(edge["bays"] + 1):
            x, y = ax + ux * length * post / edge["bays"], ay + uy * length * post / edge["bays"]
            view.box(x - 35, y - 35, x + 35, y + 35, ACCENT_NAVY)
    for door in deck["doors"]:
        (ax, ay), (bx, by) = door["line_mm"]
        length, half = math.dist((ax, ay), (bx, by)), door["wall_mm"] / 2
        nx, ny = -(by - ay) / length * half, (bx - ax) / length * half
        view.pen(INK_PRIMARY, 0.7)
        view.shape([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)], white)
        cx = sum(p[0] for p in deck["ring_mm"]) / len(deck["ring_mm"])
        cy = sum(p[1] for p in deck["ring_mm"]) / len(deck["ring_mm"])
        mx, my = (ax + bx) / 2, (ay + by) / 2
        out = 1 if (cx - mx) * nx + (cy - my) * ny > 0 else -1
        view.text(mx + out * nx * 5, my + out * ny * 5, f"ประตูกว้าง {door['width_mm'] / 1000:.2f}", side="centre",
                  shift=(0, -size * 0.35))
    x0, y0 = min(p[0] for p in deck["ring_mm"]), min(p[1] for p in deck["ring_mm"])
    x1, y1 = max(p[0] for p in deck["ring_mm"]), max(p[1] for p in deck["ring_mm"])
    view.dimension((x0, y0), (x1, y0), -13, f"{(x1 - x0) / 1000:.2f}")
    view.dimension((x0, y0), (x0, y1), -9, f"{(y1 - y0) / 1000:.2f}")
    middle = ((x0 + x1) / 2, (y0 + y1) / 2)
    view.text(*middle, f"{deck['name']} {level_text(deck['level_mm'])}", side="centre", shift=(0, size * 1.5))
    view.text(*middle, f"ในขอบ {deck['clear_m2']:.2f} ม²", side="centre")
    draft = deck["draft"]
    if not draft:
        return
    dx, dy = draft["fall_direction_xy"]
    for x, y in draft["outlets_mm"]:
        view.pen(DRAFT, 0.9)
        view.box(x - OUTLET_BODY / 2, y - OUTLET_BODY / 2, x + OUTLET_BODY / 2, y + OUTLET_BODY / 2, white)
        view.line((x - OUTLET_BODY / 2, y - OUTLET_BODY / 2), (x + OUTLET_BODY / 2, y + OUTLET_BODY / 2))
        toward = 1 if x < middle[0] else -1
        view.text(x + toward * 160, y, f"DN{draft['outlet_dn_mm']:.0f} ร่าง", colour=DRAFT,
                  side="left" if toward > 0 else "right")
    view.pen(DRAFT, 0.8, (3, 2))
    for part in (-1, 1):
        sx, sy = middle[0] + part * abs(dy) * 1500 - dx * 1100, middle[1] + part * abs(dx) * 1500 - dy * 1100
        view.line((sx, sy), (sx + dx * 2000, sy + dy * 2000))
        c.setDash()
        for wing in (-1, 1):
            view.line((sx + dx * 2000, sy + dy * 2000), (sx + dx * 1800 - wing * dy * 90, sy + dy * 1800 + wing * dx * 90))
        c.setDash(3, 2)
    c.setDash()
    view.text(*middle, "ลาด 1:100 (ร่าง)", colour=DRAFT, side="centre", shift=(0, -size * 2.6))


def _edge_section(view: DetailView, deck: Row, edge: Row) -> None:
    """Cut through the curb. Outside is on the left, x = 0 is the wall centre and y = 0 the storey level."""
    half, curb, draft, slab = edge["wall_mm"] / 2, edge["curb_mm"], deck["draft"], deck["slab_mm"]
    beam, size, inner = edge["beam"], view.size, 700.0
    view.pen(INK_PRIMARY, 0.8)
    view.shape([(0, 0), (inner, 0), (inner, -slab), (0, -slab)], CONCRETE)
    if beam:
        view.box(-beam["width_mm"] / 2, -beam["depth_mm"], beam["width_mm"] / 2, 0, CONCRETE)
    view.box(-half, 0, half, curb, WALL)
    guard = edge.get("guard")
    view.pen(ACCENT_NAVY, 0.7, () if guard else (4, 1.5))
    if guard:
        wide, plate, deep = guard["post"]["side_mm"] / 2, guard["anchors"][0]["plate_mm"] / 2, guard["anchors"][0]["embedment_needed_mm"]
        view.box(-wide, 0, wide, curb + GUARD_ABOVE_CURB - 45)
        view.box(-plate, -10, plate, 0, ACCENT_NAVY)
        for bar in (-1, 1):
            view.line((bar * 50, 0), (bar * 50, -deep), (bar * 50 - bar * 90, -deep))
    view.box(-24, curb, 24, curb + 40)
    view.box(-9, curb + 40, 9, curb + GUARD_ABOVE_CURB - 45)
    view.box(-26, curb + GUARD_ABOVE_CURB - 45, 26, curb + GUARD_ABOVE_CURB)
    view.c.setDash()
    if draft:
        low = draft["finish_at_outlet_mm"] - deck["level_mm"]
        view.pen(DRAFT, 0.8, (3, 2))
        view.line((half, low), (inner, low + (inner - half) / 100))
        centre = half + 150
        view.box(centre - OUTLET_BODY / 2, -slab - 260, centre + OUTLET_BODY / 2, low)
        view.c.setDash()
        view.text(inner, low, f"ผิวร่าง {level_text(draft['finish_at_outlet_mm'])}", colour=DRAFT, shift=(3, -size * 0.35))
        view.text(centre + OUTLET_BODY / 2, -slab - 200, f"ท่อลง DN{draft['outlet_dn_mm']:.0f} (ร่าง)", colour=DRAFT,
                  shift=(4, 0))
    view.text(inner, 0, f"พื้นใน Run {level_text(deck['level_mm'])}", shift=(3, 2))
    view.text(half, curb, f"ขอบ {level_text(deck['level_mm'] + curb)}", shift=(4, -1))
    view.text(26, curb + GUARD_ABOVE_CURB, f"บนราว {level_text(deck['level_mm'] + edge['guard_top_mm'])}", shift=(4, -size))
    first, second = ((f"{guard['code']} {guard['post']['section']}", f"กระจก {guard['infill']['glass']}") if guard
                     else ("ราวกระจกตาม A-12", "รอออกแบบจุดยึด"))
    view.text(30 if guard else 9, curb + GUARD_ABOVE_CURB / 2, first, colour=ACCENT_NAVY, shift=(4, 0))
    view.text(30 if guard else 9, curb + GUARD_ABOVE_CURB / 2, second, colour=ACCENT_NAVY, shift=(4, -size * 1.4))
    left = -max(half, beam["width_mm"] / 2 if beam else 0)
    view.dimension((left, 0), (left, curb), -10, f"{curb:.0f}")
    view.dimension((left, curb), (left, curb + GUARD_ABOVE_CURB), -10, f"{GUARD_ABOVE_CURB:.0f}")
    view.dimension((left, 0), (left, edge["guard_top_mm"]), -26, f"{edge['guard_top_mm']:.0f}")
    if beam:
        view.dimension((left, -beam["depth_mm"]), (left, 0), -10, f"{beam['depth_mm']:.0f}")
        view.text(0, -beam["depth_mm"], beam["code"], side="centre", shift=(0, -size * 1.2))


def _door_section(view: DetailView, deck: Row, door: Row, curb: float) -> None:
    """Cut through the terrace door. The room is on the left and the deck on the right."""
    half, slab, draft, size = door["wall_mm"] / 2, deck["slab_mm"], deck["draft"], view.size
    view.pen(INK_PRIMARY, 0.8)
    view.box(-420, -slab, 480, 0, CONCRETE)
    view.pen(INK_SECONDARY, 0.5, (2, 2))
    view.line((-half, 0), (-half, 330))
    view.line((half, 0), (half, 330))
    view.pen(INK_PRIMARY, 1.0)
    view.box(-20, door["sill_mm"] + 8, 20, 330, white)
    view.pen(WATER, 0.9, (5, 2))
    view.line((half, curb), (480, curb))
    view.c.setDash()
    view.text(480, curb, f"น้ำขังถึงขอบ {level_text(deck['level_mm'] + curb)}", colour=WATER, side="right", shift=(0, 3))
    view.text(-420, 0, f"พื้นใน {level_text(deck['level_mm'])}", shift=(0, 3))
    view.text(0, 330, "บานประตู", side="centre", shift=(0, 3))
    view.text(480, 0, f"พื้นนอก ต่าง {door['sill_mm']:.0f} มม.", side="right", shift=(0, 3))
    if draft:
        view.pen(DRAFT, 0.9, (3, 2))
        view.line((half, -draft["step_mm"]), (480, -draft["step_mm"] - (480 - half) / 100))
        view.c.setDash()
        view.dimension((480, -draft["step_mm"]), (480, 0), 12, f"{draft['step_mm']:.0f}", DRAFT)
        view.text(480, -slab, f"ร่างผิวนอก {level_text(draft['finish_at_door_mm'])}", colour=DRAFT, side="right",
                  shift=(0, -size * 1.2))


def _utility_plan(view: DetailView, room: Row) -> None:
    size, c = view.size, view.c
    view.pen(INK_PRIMARY, 0.4)
    clear = room["clear_mm"]
    x0, y0 = min(p[0] for p in clear), min(p[1] for p in clear)
    x1, y1 = max(p[0] for p in clear), max(p[1] for p in clear)
    wall = max(p[0] for p in room["ring_mm"]) - x1
    view.box(x0 - 2 * wall, y0 - 2 * wall, x1 + 2 * wall, y1 + 2 * wall, WALL)
    # A leaf that opens into the next room is cut at the edge of this view.
    left, low = view.at(x0 - 3 * wall, y0 - 3 * wall)
    right, high = view.at(x1 + 3 * wall, y1 + 3 * wall)
    c.saveState()
    window = c.beginPath()
    window.rect(left, low, right - left, high - low)
    c.clipPath(window, stroke=0, fill=0)
    view.shape(clear, white)
    for opening in room["openings"]:
        (ax, ay), (bx, by) = opening["line_mm"]
        half, length = opening["wall_mm"] / 2, opening["width_mm"]
        nx, ny = -(by - ay) / length * half, (bx - ax) / length * half
        view.pen(INK_PRIMARY, 0.6)
        view.shape([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)], white)
        if opening["kind"] == "window":
            view.line((ax, ay), (bx, by))
        elif opening.get("swing_mm"):
            view.pen(INK_SECONDARY, 0.5, (2, 2))
            view.shape(opening["swing_mm"])
            c.setDash()
    c.restoreState()
    for counter in room["counters"]:
        view.pen(INK_PRIMARY, 0.6)
        cx0, cy0, cx1, cy1 = counter["box_mm"]
        view.box(cx0, cy0, cx1, cy1, PALE)
    for pipe in room["pipes"]:
        view.pen(WATER if pipe["system"] == "supply" else DRAIN, 1.1, (5, 2))
        view.line(*[(p[0], p[1]) for p in pipe["line_mm"]])
    c.setDash()
    spot = room["machine"]["with_counter"]
    if not spot["fits"] and room["machine"]["without_counter"]["fits"]:
        spot = room["machine"]["without_counter"]
    if spot["box_mm"]:
        view.pen(DRAFT, 0.9, (3, 2))
        view.box(*spot["box_mm"])
        c.setDash()
        bx0, by0, bx1, by1 = spot["box_mm"]
        view.text((bx0 + bx1) / 2, (by0 + by1) / 2, f"{MACHINE_WIDTH:.0f}×{spot['depth_mm']:.0f}", colour=DRAFT, side="centre")
    for index, device in enumerate(room["devices"], start=1):
        x, y = view.at(device["x_mm"], device["y_mm"])
        radius = size * 0.72
        c.setFillColor(DRAFT if device["behind_counter"] else ACCENT_NAVY)
        c.circle(x, y, radius, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont(view.font, size)
        c.drawCentredString(x, y - size * 0.33, str(index))
    view.dimension((x0, y0 - 2 * wall), (x1, y0 - 2 * wall), -11, f"{(x1 - x0) / 1000:.2f}")
    view.dimension((x0 - 2 * wall, y0), (x0 - 2 * wall, y1), -9, f"{(y1 - y0) / 1000:.2f}")


def _utility_wall(view: DetailView, room: Row) -> None:
    """Inside face of the wall behind the counter, seen from the room."""
    size = view.size
    x0, x1 = min(p[0] for p in room["clear_mm"]), max(p[0] for p in room["clear_mm"])
    y1 = max(p[1] for p in room["clear_mm"])
    top = 2400.0
    view.pen(INK_PRIMARY, 0.7)
    view.box(x0, 0, x1, top, white)
    for opening in room["openings"]:
        (ax, ay), (bx, by) = opening["line_mm"]
        if min(ay, by) < y1:
            continue
        low, high = sorted((ax, bx))
        view.pen(INK_PRIMARY, 0.7)
        view.box(low, opening["sill_mm"], high, opening["sill_mm"] + opening["height_mm"], PALE)
        view.dimension((x1, 0), (x1, opening["sill_mm"]), 24, f"{opening['sill_mm']:.0f}")
        view.text((low + high) / 2, opening["sill_mm"] + opening["height_mm"] / 2, "หน้าต่าง", side="centre")
    for counter in room["counters"]:
        left, _, right, _ = counter["box_mm"]
        view.pen(INK_PRIMARY, 0.7)
        view.box(left, 0, right, counter["height_mm"], PALE)
        view.dimension((x1, 0), (x1, counter["height_mm"]), 9, f"{counter['height_mm']:.0f}")
        view.text((left + right) / 2, counter["height_mm"], "เคาน์เตอร์", side="centre", shift=(0, -size * 1.4))
    for index, device in enumerate(room["devices"], start=1):
        if device["height_mm"] is None or y1 - device["y_mm"] > 120 or device["kind"] == "light":
            continue
        x, y = view.at(device["x_mm"], device["height_mm"])
        view.c.setFillColor(DRAFT if device["behind_counter"] else ACCENT_NAVY)
        view.c.circle(x, y, size * 0.72, fill=1, stroke=0)
        view.c.setFillColor(white)
        view.c.drawCentredString(x, y - size * 0.33, str(index))
        view.dimension((x0, 0), (x0, device["height_mm"]), -9, f"{device['height_mm']:.0f}")


def utility_notes(room: Row) -> list[str]:
    machine, notes = room["machine"], []
    kept, removed = machine["with_counter"], machine["without_counter"]
    size = f"เครื่อง {MACHINE_WIDTH:.0f}×{MACHINE_DEPTH:.0f} มม. รวมที่ต่อสาย และที่ยืนหน้าเครื่อง {FRONT_CLEAR:.0f} มม. (สมมติ)"
    if kept["fits"]:
        notes.append(f"{size} วางได้โดยคงเคาน์เตอร์ไว้")
    elif removed["fits"]:
        notes.append(f"{size} วางได้เมื่อตัดเคาน์เตอร์เท่านั้น ถ้าคงเคาน์เตอร์ ยังขาดความลึก {kept['short_mm']:.0f} มม.")
    else:
        notes.append(f"{size} วางไม่ได้ ลึกได้มากสุด {removed['depth_mm']:.0f} มม. ขาด {removed['short_mm']:.0f} มม. "
                     "ต้องเลือกเครื่องที่ตื้นกว่า หรือย้ายประตู")
    notes.append("Run นี้ไม่มีเครื่องซักผ้า ก๊อก จุดน้ำทิ้ง และความลาดพื้นในห้องนี้ จึงไม่วาดเป็นของจริง "
                 "เจ้าของต้องเลือกก่อนจึงเพิ่มท่อและวงจรได้")
    crossing = {p["system"] for p in room["pipes"]}
    if crossing:
        names = " และ".join(n for k, n in (("supply", "ท่อน้ำดี"), ("drain", "ท่อระบาย")) if k in crossing)
        notes.append(f"เส้นประสีคือ{names}ที่ผ่านห้องในแบบเดิม ยังไม่มีข้อต่อแยกให้ห้องนี้")
    for device in room["devices"]:
        if device["behind_counter"]:
            under = any(o["kind"] == "window" and min(p[0] for p in o["line_mm"]) <= device["x_mm"]
                        <= max(p[0] for p in o["line_mm"]) for o in room["openings"])
            notes.append(f"{device['label']} อยู่หลังเคาน์เตอร์ ใช้งานและตรวจไม่ได้ " + (
                "ด้านบนเป็นหน้าต่าง จึงยกขึ้นตรงนั้นไม่ได้ ต้องย้ายไปผนังข้าง" if under else "ควรยกขึ้นเหนือเคาน์เตอร์"))
    for counter in room["counters"]:
        for opening in room["openings"]:
            gap = opening["sill_mm"] - counter["height_mm"]
            if opening["kind"] == "window" and 0 <= gap < 100:
                notes.append(f"ขอบล่างหน้าต่างสูงกว่าเคาน์เตอร์เพียง {gap:.0f} มม. ต้องกำหนดบัวกันน้ำ")
    return notes


def detail_sheet(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, page: int, titles: tuple[str, str],
                 scale: str, project_name: str | None, project_code: str | None, *, code: str = "A-11") -> Any:
    """Start a new detail page. Returns the drawing area, the side panel and the type sizes."""
    c.showPage()
    return draw_go_eng_hybrid_sheet_chrome(
        c, *size, project_name=project_name or project_code or "SCAFFOLD PROJECT", project_code=project_code or "-",
        drawing_title_th=titles[0], drawing_title_en=titles[1], scale_text=scale, sheet_no=f"{code}/{page}",
        sheet_tag="A3L", status_text="PRELIMINARY / REVIEW", short_ref=short_audit_ref(audit_tag),
        plan_width_ratio=PLAN_RATIO, show_side_panel=True)


def detail_panel(c: pdf_canvas.Canvas, area: Box, typo: SheetTypography, tables: list[Row], notes: list[str]) -> float:
    """Tables and then notes in the side panel. Raises when they do not fit, so nothing is cut.

    Returns the height that stays free at the foot of the panel.
    """
    x, y, width, height = area
    top = y + height
    for table in tables:
        top = draw_go_eng_panel_table(c, x, top, width, typo=typo, font_size=typo.min_label, require_complete=True,
                                      min_y=y, **table)
    lines = sum(math.ceil(stringWidth(n, get_pdf_font_name(), typo.min_label) / (0.88 * width)) for n in notes)
    free = top - typo.section_heading * 1.4 - (lines + 1) * typo.min_label * 1.5 - 4 * len(notes) - y
    if free < 0:
        raise ValueError("Detail notes do not fit their sheet")
    draw_go_eng_panel_notes(c, x, top, width, section_title="ข้อสังเกต", notes=notes, typo=typo, min_y=y)
    return float(free)


def draw_open_area_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, decks: list[Row],
                          rooms: list[Row], *, project_name: str | None, project_code: str | None,
                          first_page: int, total: int,
                          locator_ctx: HouseLocatorContext | None = None,
                          locator_receipts: list[dict[str, Any]] | None = None) -> list[Row]:
    """One sheet per open deck and per utility room. Returns what each page shows."""
    pages: list[Row] = []
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)

    def sheet(titles: tuple[str, str], scale: str) -> Any:
        page = first_page + len(pages)
        return page, detail_sheet(c, size, audit_tag, page, titles, scale, project_name, project_code)

    def panel(area: Box, typo: SheetTypography, tables: list[Row], notes: list[str]) -> None:
        detail_panel(c, area, typo, tables, notes)

    for deck in decks:
        xs, ys = [p[0] for p in deck["ring_mm"]], [p[1] for p in deck["ring_mm"]]
        wide, deep = max(xs) - min(xs), max(ys) - min(ys)
        low_h = 105.0
        scale = fit_scale(wide, deep, (plan_w - 44) * mm, (plan_h - low_h - 28) * mm)
        page, (area, side, typo) = sheet(("แบบขยายระเบียงและขอบกันตก", "TERRACE EDGE AND WATER DETAIL"),
                                         f"1:{scale} / 1:20 / 1:10")
        if locator_ctx is not None:
            rec = draw_chrome_house_locator(
                c, size, locator_ctx, sheet_no=f"A-11/{page}",
                floor_number=int(deck["floor_number"]),
                target_codes=[str(deck["room_id"]), *(str(e["opening_id"]) for e in deck["edges"])],
            )
            if locator_receipts is not None:
                locator_receipts.append(rec)
        x, y, width, height = area
        c.saveState()
        draw_go_eng_view_title(c, x, y + height, f"ผังระเบียง ชั้น {deck['floor_number']}", "TERRACE PLAN", f"1:{scale}", typo,
                               max_width=width)
        unit = mm / scale
        _deck_plan(DetailView(c, typo, (x + (width - wide * unit) / 2, y + (low_h + 12) * mm), (min(xs), min(ys)), scale), deck)
        edge = deck["edges"][0]
        names = [(x, "ตัดขอบ", "EDGE", "1:20"), (x + width * 0.52, "ตัดประตู", "DOOR SILL", "1:10")]
        for left, thai, english, ratio in names[:1 + bool(deck["doors"])]:
            draw_go_eng_view_title(c, left, y + low_h * mm, thai, english, ratio, typo, max_width=width * 0.46)
        _edge_section(DetailView(c, typo, (x + 24 * mm, y + 33 * mm), (0, 0), 20), deck, edge)
        if deck["doors"]:
            cut = DetailView(c, typo, (x + width * 0.52 + 44 * mm, y + 45 * mm), (0, 0), 10)
            _door_section(cut, deck, deck["doors"][0], edge["curb_mm"])
        c.restoreState()
        rows = [(OPEN_TEXT[r["code"]][0], f"{round(r['value'], 2):g} {UNITS[r['unit']]}", OPEN_TEXT[r["code"]][1])
                for r in deck["open"]]
        panel(side, typo, [
            {"section_title": "ขอบและราว", "headers": ("คาน", "ช่อง (ม.)", "ขอบ", "ราวถึง", "ช่วงเสา"),
             "col_ratios": (0.20, 0.20, 0.18, 0.21, 0.21),
             "rows": [((e["beam"] or {}).get("code", "-"), f"{e['opening_mm'] / 1000:.2f}", f"{e['curb_mm']:.0f}",
                       f"{e['guard_top_mm']:.0f}", f"{e['bays']}×{e['post_spacing_mm']:.0f}") for e in deck["edges"]]},
            {"section_title": "สิ่งที่ยังขาด", "headers": ("รายการ", "ค่า", "ต้องทำ"), "col_ratios": (0.40, 0.22, 0.38),
             "rows": rows}], deck_notes(deck))
        pages.append({"page": page, "kind": "terrace", "scale": scale, **{k: deck[k] for k in (
            "room_id", "floor_number", "level_mm", "clear_m2", "open_to_sky_m2", "rain_mm_h", "flow_lpm", "guard_m",
            "draft", "open")},
            "opening_ids": [e["opening_id"] for e in deck["edges"]], "door_ids": [d["opening_id"] for d in deck["doors"]]})

    for room in rooms:
        xs, ys = [p[0] for p in room["ring_mm"]], [p[1] for p in room["ring_mm"]]
        wide, deep = max(xs) - min(xs), max(ys) - min(ys)
        half_w = plan_w / 2
        scale = fit_scale(wide + 150, max(deep + 150, 2400), (half_w - 27) * mm, (plan_h - 44) * mm)
        page, (area, side, typo) = sheet(("แบบขยายห้องซักล้าง", "UTILITY ROOM DETAIL"), f"1:{scale}")
        if locator_ctx is not None:
            rec = draw_chrome_house_locator(
                c, size, locator_ctx, sheet_no=f"A-11/{page}",
                floor_number=int(room["floor_number"]),
                target_codes=[str(room["room_id"])],
            )
            if locator_receipts is not None:
                locator_receipts.append(rec)
        x, y, width, height = area
        unit = mm / scale
        c.saveState()
        base = y + height - 26 * mm - max(deep + 150, 2400) * unit
        for left, thai, english in ((x, "ผังห้อง", "PLAN"), (x + width / 2, "ผนังหลังเคาน์เตอร์", "WALL")):
            draw_go_eng_view_title(c, left, y + height, thai, english, f"1:{scale}", typo, max_width=width * 0.47)
        _utility_plan(DetailView(c, typo, (x + 18 * mm, base), (min(xs), min(ys)), scale), room)
        _utility_wall(DetailView(c, typo, (x + width / 2 + 16 * mm, base), (min(p[0] for p in room["clear_mm"]), 0), scale), room)
        c.restoreState()
        kinds = {"light": "โคม", "switch": "สวิตช์", "receptacle": "เต้ารับ"}
        pipes = {"supply": "น้ำดี", "drain": "ระบาย"}
        panel(side, typo, [
            {"section_title": "อุปกรณ์ในห้อง", "headers": ("เลข", "รหัส", "ชนิด", "สูง (ม.)", "ตำแหน่ง"),
             "col_ratios": (0.10, 0.26, 0.18, 0.18, 0.28),
             "rows": [(str(i), d["label"], kinds.get(d["kind"], d["kind"]),
                       "-" if d["height_mm"] is None else f"{d['height_mm'] / 1000:.2f}",
                       "หลังเคาน์เตอร์" if d["behind_counter"] else "ไม่ถูกบัง") for i, d in enumerate(room["devices"], start=1)]
             or [("-", "-", "ไม่มีข้อมูล", "-", "-")]},
            {"section_title": "ท่อที่ใกล้ห้องที่สุด", "headers": ("ระบบ", "ขนาด", "ห่างห้อง (ม.)"),
             "col_ratios": (0.34, 0.30, 0.36),
             "rows": [(pipes[p["system"]], f"DN{p['dn_mm']:.0f}",
                       "ผ่านในห้อง" if p["distance_mm"] == 0 else f"{p['distance_mm'] / 1000:.2f}")
                      for p in room["nearest_pipes"]] or [("-", "-", "ไม่มีข้อมูล")]},
            {"section_title": "ลองวางเครื่องซักผ้า", "headers": ("กรณี", "ลึกได้ (มม.)", "ผล"), "col_ratios": (0.42, 0.28, 0.30),
             "rows": [(label, f"{m['depth_mm']:.0f}", "วางได้" if m["fits"] else f"ขาด {m['short_mm']:.0f}") for label, m in (
                 ("คงเคาน์เตอร์", room["machine"]["with_counter"]), ("ตัดเคาน์เตอร์", room["machine"]["without_counter"]))]},
        ], utility_notes(room))
        pages.append({"page": page, "kind": "utility", "scale": scale, **{k: room[k] for k in (
            "room_id", "floor_number", "clear_m2", "nearest_pipes", "machine")},
            "device_ids": [d["id"] for d in room["devices"]],
            "behind_counter": [d["id"] for d in room["devices"] if d["behind_counter"]]})
    if first_page + len(pages) - 1 != total:
        raise ValueError("A-11 page numbers differ from its sheet count")
    return pages
