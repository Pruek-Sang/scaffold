"""Enlarged roof joints: water path, gutter level and proposed flashings drawn from the frozen cuts."""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.roof_joint_sections import CAP_LAP_MM, DRIP_MM, SHEET_MM, TRAY_MM, UPSTAND_MM
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    SheetTypography,
    draw_go_eng_view_title,
)

Row = dict[str, Any]
SCALE = 10
PER_PAGE = 2
RED = Color(0.78, 0.13, 0.10)
WATER = Color(0.10, 0.42, 0.75)
FILLS = {"sheet": Color(0.55, 0.62, 0.70), "steel": Color(0.80, 0.86, 0.93), "ring_beam": Color(0.86, 0.86, 0.84),
         "wall": Color(0.94, 0.90, 0.83), "gutter": Color(0.88, 0.95, 0.99), "fascia": Color(0.72, 0.56, 0.38)}
NAMES = {"sheet": "แผ่นมุง",
         "steel": "เหล็ก", "ring_beam": "คานคอนกรีต", "wall": "ผนัง", "gutter": "ราง", "fascia": "เชิงชาย"}
ORDER = ("wall", "ring_beam", "steel", "sheet", "fascia", "gutter")
TITLES = {"eave": ("ชายคาและรางน้ำ", "EAVE AND GUTTER"), "ridge": ("สันหลังคา", "RIDGE"), "hip": ("ตะเข้สัน", "HIP"),
          "valley": ("ตะเข้ราง", "VALLEY"), "step": ("รอยต่อหลังคาต่างระดับ", "ROOF STEP")}


def _level(value: float) -> str:
    return f"{value / 1000:+.3f}"


def section_notes(section: Row) -> list[str]:
    """What the cut shows and what is still missing, in the words of the sheet."""
    return [*_kind_notes(section), *_clash_notes(section)]


def _clash_notes(section: Row) -> list[str]:
    notes = []
    if section["clashes"]:
        rows = [f"{NAMES[c['kinds'][0]]}{'' if c['kinds'][0] == 'wall' else ' ' + c['ids'][0]} กับ {NAMES[c['kinds'][1]]} "
                f"{c['ids'][1]} {c['overlap_mm'][0]:.0f}×{c['overlap_mm'][1]:.0f} มม." for c in section["clashes"]]
        notes.append(f"ชิ้นส่วนทับกันในแนวตัด ต้องแก้ก่อนใช้แบบ: {', '.join(rows)}")
    room = (section.get("gutter") or {}).get("pipe_to_steel_mm")
    if room is not None and room < 0:
        notes.append(f"ท่อลงใต้รางทับเหล็กชายคา {-room:.0f} มม. ในแปลน ต้องร่นเหล็กเข้าหรือเลื่อนราง")
    return notes


def _kind_notes(section: Row) -> list[str]:
    kind = section["kind"]
    if kind == "eave":
        gutter = section["gutter"]
        if not gutter:
            return ["ไม่พบรางน้ำที่แนวตัดนี้ ต้องกำหนดทางน้ำก่อนใช้แบบ"]
        lip, water = gutter["lip_below_sheet_mm"], gutter["water_below_sheet_mm"]
        first = (f"ขอบรางต่ำกว่าปลายแผ่นมุง {lip:.0f} มม. ระดับน้ำออกแบบต่ำกว่า {water:.0f} มม. น้ำล้นตกด้านนอก"
                 if lip >= SHEET_MM else
                 f"ขอบรางอยู่ที่ {-lip:+.0f} มม. จากปลายแผ่นมุง น้ำล้นอาจย้อนเข้าใต้หลังคา ต้องลดระดับราง")
        return [first, f"แผ่นมุงต้องยื่นเลยเชิงชายเข้าในราง {DRIP_MM:.0f} มม. (ระยะร่าง) แบบตอนนี้จบที่แนวเชิงชาย",
                "ใช้รางนอกชายคา ไม่มีรางคอนกรีตหรือรางซ่อนในแบบ จึงไม่มีรอยต่อรางซ่อนให้ขยาย"]
    if kind in {"ridge", "hip"}:
        return [f"ครอบทับแผ่นมุงข้างละ {CAP_LAP_MM:.0f} มม. (ระยะร่าง) พร้อมแผ่นปิดลอนใต้ครอบ",
                "รุ่นครอบ สกรูและวัสดุกันซึม รอผู้ผลิตแผ่นมุงยืนยัน"]
    if kind == "valley":
        return [f"รางตะเข้รับน้ำสองผืน กว้างข้างละ {TRAY_MM:.0f} มม. (ระยะร่าง) สอดใต้แผ่นมุงทั้งสองด้าน",
                "ยังไม่ได้ตรวจความจุรางตะเข้ และรอยต่อปลายรางกับรางน้ำชายคา"]
    notes = [f"แผ่นปิดตั้งขึ้นผนัง {UPSTAND_MM:.0f} มม. (ระยะร่าง) "
             f"ปลายที่ผืนชิดกันสุดเหลือช่อง {section['least_clear_mm']:.0f} มม."]
    notes.append("ช่องพอสำหรับแผ่นปิดตลอดแนว" if section["upstand_fits"]
                 else "ปลายนั้นติดแผ่นตั้งเต็มความสูงไม่ได้ ต้องออกแบบปลายแนวหรือปรับระดับ")
    if section["wall_head_mm"] is None:
        notes.append("ไม่พบผนังหลังรอยต่อที่แนวตัดนี้ ต้องมีแผงรับแผ่นปิด")
    else:
        notes.append(f"หัวผนังหลังรอยต่อ {_level(section['wall_head_mm'])} ส่วนปิดเหนือหัวผนังถึงใต้หลังคาบนยังไม่มีแบบวัสดุ")
    return notes


def section_labels(section: Row, roles: dict[str, str]) -> list[Row]:
    """One numbered label for every kind of part in the cut. Nothing drawn stays without a name."""
    groups: dict[tuple[str, str], list[Row]] = {}
    for kind in reversed(ORDER):
        for part in section["parts"]:
            if part["kind"] == kind:
                groups.setdefault((kind, part.get("role", "")), []).append(part)
    labels: list[Row] = []
    for (kind, role), parts in groups.items():
        names = ", ".join(sorted({p["id"] for p in parts}))
        if kind == "steel":
            sections = sorted({p["section"] + (f" ×{p['plies']}" if p["plies"] > 1 else "") for p in parts})
            text = f"{roles[role]} {names} {' · '.join(sections)}"
        elif kind == "gutter":
            text = f"ราง {names} ขอบ {_level(parts[0]['lip_mm'])} ก้น {_level(parts[0]['invert_mm'])}"
        elif kind == "wall":
            text = "ผนังชั้นบน หัวผนัง " + " · ".join(sorted({_level(p["head_mm"]) for p in parts}))
        else:
            text = {"sheet": f"แผ่นมุง {names} หนาตามลอน {SHEET_MM:.0f} มม.", "ring_beam": f"คานคอนกรีต {names}",
                    "fascia": f"เชิงชาย {names}"}[kind]
        labels.append({"number": len(labels) + 1, "text": text, "parts": parts, "kind": kind})
    for cover in section["flashings"]:
        labels.append({"number": len(labels) + 1, "text": f"{cover['name']} (เสนอ ยังไม่อยู่ในราคา)", "line": cover["line"],
                       "kind": "flashing"})
    return labels


def joint_pages(sections: list[Row]) -> list[list[Row]]:
    return [sections[i:i + PER_PAGE] for i in range(0, len(sections), PER_PAGE)]


def draw_joint_page(c: pdf_canvas.Canvas, zone: tuple[float, float, float, float], width: float, typo: SheetTypography,
                    sections: list[Row], roles: dict[str, str], fonts: tuple[str, str]) -> list[Row]:
    """Draw up to two cuts at 1:10 with their key beside them."""
    left, bottom, _, height = zone
    each = height / PER_PAGE
    return [_draw_section(c, (left, bottom + height - each * (i + 1), width, each), typo, section, roles, fonts)
            for i, section in enumerate(sections)]


def _draw_section(c: pdf_canvas.Canvas, cell: tuple[float, float, float, float], typo: SheetTypography, section: Row,
                  roles: dict[str, str], fonts: tuple[str, str]) -> Row:
    left, bottom, width, height = cell
    regular, bold = fonts
    x0, z0, x1, z1 = section["window"]
    unit = mm / SCALE
    thai, english = TITLES[section["kind"]]
    top = draw_go_eng_view_title(c, left, bottom + height - 4, f"{thai} {section['roof']}",
                                 f"DETAIL {section['number']} {english}", f"1:{SCALE}", typo, max_width=width)
    high = (z1 - z0) * unit
    if top - 4 - high < bottom + 2 or (x1 - x0) * unit + 55 * mm > width:
        raise ValueError("Roof joint detail does not fit its sheet")
    ox, oy = left + 2 * mm, top - 4 - high

    def at(point: Any) -> tuple[float, float]:
        return ox + (point[0] - x0) * unit, oy + (point[1] - z0) * unit

    labels = section_labels(section, roles)
    c.saveState()
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.4)
    c.setDash(4, 3)
    c.rect(ox, oy, (x1 - x0) * unit, high, fill=0, stroke=1)
    c.setDash()
    c.setLineJoin(1)
    for kind in ORDER:
        for part in section["parts"]:
            if part["kind"] != kind:
                continue
            c.setFillColor(FILLS[kind])
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.9 if kind in {"ring_beam", "wall"} else 0.6)
            for outline in part["outlines"]:
                path = c.beginPath()
                path.moveTo(*at(outline[0]))
                for point in outline[1:]:
                    path.lineTo(*at(point))
                path.close()
                c.drawPath(path, fill=1, stroke=0 if kind == "gutter" else 1)
                if kind == "gutter":
                    # A gutter is open on top. The design water line stands inside it.
                    (sx, low), (ex, high_z) = (min(p[0] for p in outline), min(p[1] for p in outline)), (
                        max(p[0] for p in outline), max(p[1] for p in outline))
                    c.setLineWidth(1.4)
                    corners = [at(p) for p in ((sx, high_z), (sx, low), (ex, low), (ex, high_z))]
                    c.lines([(*p, *q) for p, q in zip(corners, corners[1:])])
                    c.setStrokeColor(WATER)
                    c.setLineWidth(0.7)
                    c.line(*at((sx, part["water_mm"])), *at((ex, part["water_mm"])))
    c.setStrokeColor(RED)
    c.setLineWidth(1.5)
    for cover in section["flashings"]:
        path = c.beginPath()
        path.moveTo(*at(cover["line"][0]))
        for point in cover["line"][1:]:
            path.lineTo(*at(point))
        c.drawPath(path, fill=0, stroke=1)
    c.setStrokeColor(WATER)
    c.setFillColor(WATER)
    c.setLineWidth(1.0)
    for start, end in section["water"]:
        (ax, ay), (bx, by) = at(start), at(end)
        turn = math.atan2(by - ay, bx - ax)
        c.line(ax, ay, bx, by)
        path = c.beginPath()
        path.moveTo(bx, by)
        for way in (-1, 1):
            path.lineTo(bx - 6 * math.cos(turn + way * 0.4), by - 6 * math.sin(turn + way * 0.4))
        path.close()
        c.drawPath(path, fill=1, stroke=0)

    frame = box(ox + 6, oy + 6, ox + (x1 - x0) * unit - 6, oy + high - 6)
    solids = [Polygon([at(p) for p in o]) for part in section["parts"] for o in part["outlines"]]
    covers = [LineString([at(p) for p in cover["line"]]).buffer(3) for cover in section["flashings"]]
    taken: list[Any] = [LineString([at(p) for p in arrow]).buffer(4) for arrow in section["water"]]
    missing = []
    for label in labels:
        if label["kind"] == "flashing":
            targets = [Point(at(label["line"][-1])), Point(at(label["line"][0]))]
            others: list[Any] = []
        else:
            # Point at a spot that no later part covers.
            over = unary_union([Polygon([at(p) for p in o]) for part in section["parts"] for o in part["outlines"]
                                if ORDER.index(part["kind"]) > ORDER.index(label["kind"])])
            seen = [Polygon([at(p) for p in o]).difference(over) for part in label["parts"] for o in part["outlines"]]
            targets = [max(getattr(s, "geoms", [s]), key=lambda g: g.area).representative_point() for s in seen if s.area > 1]
            others = covers
        ink = RED if label["kind"] == "flashing" else ACCENT_NAVY
        ringed = (*taken, *covers, *solids)
        spot = next(((t, x, y) for reach in (24, 34, 46, 60, 78, 98) for t in targets for step in range(12)
                     for x, y in [(t.x + reach * math.cos(step * math.pi / 6), t.y + reach * math.sin(step * math.pi / 6))]
                     if frame.contains(ring := Point(x, y).buffer(8.5)) and not any(ring.intersects(o) for o in ringed)
                     and not any(LineString([(t.x, t.y), (x, y)]).intersects(o) for o in (*taken, *others))), None)
        if spot is None:
            missing.append(label["number"])
            continue
        target, x, y = spot
        taken += [Point(x, y).buffer(8.5), LineString([(target.x, target.y), (x, y)]).buffer(1.5)]
        c.setStrokeColor(ink)
        c.setLineWidth(0.6)
        c.line(target.x, target.y, x, y)
        c.setFillColor(ink)
        c.circle(target.x, target.y, 1.4, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.circle(x, y, 7.5, fill=1, stroke=1)
        c.setFillColor(ink)
        c.setFont(bold, typo.min_label)
        c.drawCentredString(x, y - typo.min_label * 0.34, str(label["number"]))

    column = ox + (x1 - x0) * unit + 5 * mm
    room, size = left + width - column - 2, typo.min_label
    y = top - 4 - size
    lines = [(f"{label['number']}  {label['text']}", INK_PRIMARY) for label in labels]
    lines += [(note, INK_SECONDARY) for note in section_notes(section)]
    if missing:
        lines.append((f"ไม่มีที่วางเลขในรูป: {', '.join(map(str, missing))}", INK_SECONDARY))
    c.setFont(regular, size)
    for text, ink in lines:
        c.setFillColor(ink)
        for part_line in simpleSplit(text, regular, size, room):
            if y < bottom + 2:
                raise ValueError("Roof joint notes do not fit their sheet")
            c.drawString(column, y, part_line)
            y -= size * 1.38
        y -= size * 0.25
    c.restoreState()
    return {"number": section["number"], "kind": section["kind"], "roof": section["roof"], "unlabelled": missing,
            "parts": sorted({f"{p['kind']}:{p['id']}" for p in section["parts"] if p["kind"] != "wall"}),
            "flashings": [f["name"] for f in section["flashings"]],
            **{k: section[k] for k in ("clashes", "gutter", "step_mm", "least_clear_mm", "upstand_fits") if k in section}}
