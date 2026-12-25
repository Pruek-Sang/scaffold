"""Two opposite parallel views of the roof steel on its ring beam and column heads, with a counted key."""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import box

from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    SheetTypography,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
)

Row = dict[str, Any]
Point3 = tuple[float, float, float]
AZIMUTHS = (235.0, 55.0)
ELEVATION = 28.0
COLUMN_SHOWN_MM = 900.0
RED = Color(0.78, 0.13, 0.10)
INKS = {"support": (ACCENT_NAVY, 1.5), "rafter": (Color(0.10, 0.36, 0.62), 0.9), "purlin": (Color(0.20, 0.47, 0.30), 0.6),
        "tie": (Color(0.45, 0.45, 0.45), 2.4), "column": (INK_SECONDARY, 2.4), "post": (RED, 1.0),
        "seat": (ACCENT_NAVY, 1.9), "stand": (ACCENT_NAVY, 1.9)}
KEY_HEADERS = ("เลข", "หลังคา", "ชนิด", "จำนวน", "รวม (ม.)")
KEY_RATIOS = (0.10, 0.25, 0.33, 0.14, 0.18)


def project(point: Point3, azimuth: float) -> Point3:
    """Right, up and nearness of a model point for a viewer standing at this plan bearing, all in millimetres."""
    turn, tilt = math.radians(azimuth), math.radians(ELEVATION)
    toward = point[0] * math.cos(turn) + point[1] * math.sin(turn)
    return (-point[0] * math.sin(turn) + point[1] * math.cos(turn),
            point[2] * math.cos(tilt) - toward * math.sin(tilt), toward * math.cos(tilt) + point[2] * math.sin(tilt))


def frame_sets(roof: Row, roles: dict[str, str]) -> list[Row]:
    """Numbered sets of the two views. Every steel member, ring beam, column head and missing post is in one set."""
    ties, columns = roof["ties"], roof["columns"]
    heads = {c["code"]: c for c in columns}
    sets: list[Row] = []

    def add(kind: str, label: str, name: str, items: list[Row], plies: int = 1) -> None:
        if items:
            length = sum(math.dist(i["a"], i["b"]) for i in items) * plies / 1000
            sets.append({"number": len(sets) + 1, "kind": kind, "roof": label, "name": name, "count": len(items),
                         "total_m": None if kind in {"column", "post", "stand"} else round(length, 2), "items": items})

    for plane in roof["planes"]:
        kinds = dict.fromkeys((m["layer"], m["role"], m["plies"]) for m in plane["members"])
        for layer, role, plies in kinds:
            # Verge rafters can have more channels than the inner ones. The key then names the count.
            built = f" {plies} ชั้น" if sum(kind[:2] == (layer, role) for kind in kinds) > 1 else ""
            add(layer, plane["label"], f"{roles[role]}{built}", [
                {"id": m["id"], "a": tuple(m["axis_mm"][0]), "b": tuple(m["axis_mm"][1])} for m in plane["members"]
                if (m["layer"], m["role"], m["plies"]) == (layer, role, plies)], plies)
    add("tie", "คอนกรีต", "คานรัดหัวเสา RB", [
        {"id": t["code"], "a": (*t["start_mm"], (t["top_m"] + t["bottom_m"]) * 500),
         "b": (*t["end_mm"], (t["top_m"] + t["bottom_m"]) * 500)} for t in ties])
    add("column", "คอนกรีต", "หัวเสา", [
        {"id": q["code"], "a": (q["x_mm"], q["y_mm"], q["top_m"] * 1000 - COLUMN_SHOWN_MM),
         "b": (q["x_mm"], q["y_mm"], q["top_m"] * 1000)} for q in columns])
    missing = []
    for plane in roof["planes"]:
        floor = min((t["top_m"] for t in ties), default=min(q["top_m"] for q in columns)) * 1000
        missing += [{"id": p["id"], "a": (p["x_mm"], p["y_mm"], floor), "b": (p["x_mm"], p["y_mm"], p["top_m"] * 1000)}
                    for p in plane["posts"] if not p["beam"]]
        for item in plane["open"]:
            if item["code"] == "post_needed":
                q = heads[item["on"]]
                missing.append({"id": f"{item['id']} / {q['code']}", "a": (q["x_mm"], q["y_mm"], q["top_m"] * 1000),
                                "b": (q["x_mm"], q["y_mm"], item["level_m"] * 1000)})
    add("post", "ต้องออกแบบ", "เสาตั้งที่ยังขาด", missing)
    structure = roof.get("structure") or {"tie_beams": [], "posts": []}
    add("seat", "เหล็ก", "คานขื่อ TB", [
        {"id": t["code"], "a": (*t["start_mm"], t["top_mm"]), "b": (*t["end_mm"], t["top_mm"])} for t in structure["tie_beams"]])
    add("stand", "เหล็ก", "เสาตั้งรับหลังคา", [
        {"id": p["code"], "a": (p["x_mm"], p["y_mm"], p["bottom_mm"]), "b": (p["x_mm"], p["y_mm"], p["top_mm"])}
        for p in structure["posts"] if p["design"]])
    return sets


def joint_notes(roof: Row) -> list[str]:
    if len(roof["planes"]) == 1:
        return ["หลังคาบ้านนี้มีชุดเดียว ไม่มีรอยต่อระหว่างผืนต่างระดับ"]
    if not roof["joints"]:
        return ["ไม่พบขอบหลังคาที่ชนกัน"]
    return [f"{j['upper']} ชนกับ {j['lower']} ยาว {j['length_m']:.2f} ม. ห่างในแปลน {j['gap_mm']:.0f} มม. "
            f"ผืน {j['upper']} สูงกว่า {j['step_mm'][0]:.0f} ถึง {j['step_mm'][1]:.0f} มม. "
            + ("มีช่วงที่ผืนตัดกัน ต้องแก้ระดับ" if j["step_mm"][0] <= 0 else "ต้องมีแผ่นปิดรอยต่อตลอดแนว")
            for j in roof["joints"]]


def draw_frame_views(c: pdf_canvas.Canvas, zone: tuple[float, float, float, float], panel: tuple[float, float, float, float],
                     typo: SheetTypography, roof: Row, roles: dict[str, str], font: str) -> Row:
    """Draw both views and the key. Returns what was drawn, so the readers can count it."""
    sets = frame_sets(roof, roles)
    left, bottom, width, height = zone
    each = height / len(AZIMUTHS)
    flat = [[project(p, turn) for s in sets for i in s["items"] for p in (i["a"], i["b"])] for turn in AZIMUTHS]
    room = (width - 16 * mm, each - 24 * mm)
    unit = min(min(room[0] / (max(p[0] for p in ps) - min(p[0] for p in ps)),
                   room[1] / (max(p[1] for p in ps) - min(p[1] for p in ps))) for ps in flat)
    views = []
    for index, (turn, points) in enumerate(zip(AZIMUTHS, flat, strict=True)):
        base = bottom + each * (len(AZIMUTHS) - 1 - index)
        near = max(roof["columns"], key=lambda q: project((q["x_mm"], q["y_mm"], 0.0), turn)[2])["code"]
        top = draw_go_eng_view_title(c, left, base + each - 2, f"มองจากมุมเสา {near}", f"ROOF FRAME VIEW {index + 1}", "NTS",
                                     typo, max_width=width)
        mid_x = (max(p[0] for p in points) + min(p[0] for p in points)) / 2
        mid_y = (max(p[1] for p in points) + min(p[1] for p in points)) / 2
        cx, cy = left + width / 2, (base + top) / 2

        def at(p: Point3, turn: float = turn, cx: float = cx, cy: float = cy, mid_x: float = mid_x,
               mid_y: float = mid_y) -> tuple[float, float]:
            flat_x, flat_y, _ = project(p, turn)
            return cx + (flat_x - mid_x) * unit, cy + (flat_y - mid_y) * unit

        lines = sorted(((project(i["a"], turn)[2] + project(i["b"], turn)[2]) / 2, s["kind"], at(i["a"]), at(i["b"]))
                       for s in sets for i in s["items"])
        c.saveState()
        c.setLineCap(0)
        for _, kind, a, b in lines:
            ink, thick = INKS[kind]
            # A white edge breaks the member behind, so crossings show which one is in front.
            c.setStrokeColorRGB(1, 1, 1)
            c.setLineWidth(thick + 1.6)
            c.line(*a, *b)
            c.setStrokeColor(ink)
            c.setLineWidth(thick)
            c.setDash(*((3, 2) if kind == "post" else ()))
            c.line(*a, *b)
            c.setDash()
        size, taken = typo.min_label, []
        c.setFont(font, size)
        for column in next(s for s in sets if s["kind"] == "column")["items"]:
            x, y = at(column["a"])
            half = c.stringWidth(column["id"], font, size) / 2
            c.setFillColorRGB(1, 1, 1)
            c.rect(x - half - 1, y - size * 1.25, 2 * half + 2, size * 1.2, fill=1, stroke=0)
            c.setFillColor(INK_SECONDARY)
            c.drawCentredString(x, y - size, column["id"])
            taken.append(box(x - half, y - size * 1.2, x + half, y))
        numbered = []
        radius = size * 0.8
        for s in sets:
            spots = [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                     for i in sorted(s["items"], key=lambda i: -project(i["b"], turn)[2])
                     for a, b in [(at(i["a"]), at(i["b"]))] for f in (0.5, 0.3, 0.7, 0.15, 0.85)]
            spot = next((q for q in spots if not any(box(q[0] - radius, q[1] - radius, q[0] + radius, q[1] + radius)
                                                     .buffer(1).intersects(t) for t in taken)), None)
            if spot is None:
                continue
            taken.append(box(spot[0] - radius, spot[1] - radius, spot[0] + radius, spot[1] + radius))
            numbered.append(s["number"])
            c.setFillColorRGB(1, 0.94, 0.72)
            c.setStrokeColor(INKS[s["kind"]][0])
            c.setLineWidth(0.8)
            c.circle(*spot, radius, fill=1, stroke=1)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(spot[0], spot[1] - size * 0.34, str(s["number"]))
        c.restoreState()
        views.append({"from_column": near, "azimuth_deg": turn, "lines": len(lines), "numbered": numbered})

    x, y, w, h = panel
    after = draw_go_eng_panel_table(
        c, x, y + h, w, section_title="ชุดชิ้นส่วนตามเลขในภาพ (KEY)", headers=KEY_HEADERS,
        rows=[(str(s["number"]), s["roof"], s["name"], str(s["count"]), "–" if s["total_m"] is None else f"{s['total_m']:.2f}")
              for s in sets],
        typo=typo, col_ratios=KEY_RATIOS, font_size=size, require_complete=True, min_y=y + 4)
    draw_go_eng_panel_notes(
        c, x, after, w, section_title="หมายเหตุ (NOTES)", typo=typo, font_size=size, min_y=y + 4, notes=[
            "ภาพขนานสองทิศตรงข้าม จากแกนชิ้นส่วนเดียวกับผังและตาราง ห้ามวัดระยะจากภาพ",
            "ชิ้นที่อยู่หน้าตัดเส้นของชิ้นหลัง เสาแสดงเฉพาะช่วงหัวเสา รหัสเสาอยู่ใต้ภาพเสา",
            "ความยาวรวมคิดทุกชั้นเหล็ก คาน RB คือความยาวระหว่างแกนเสา",
            *joint_notes(roof),
            *(["เส้นประแดงคือเสาตั้งที่แบบยังไม่มี วิศวกรต้องออกแบบก่อนใช้"] if any(s["kind"] == "post" for s in sets) else []),
        ])
    return {"sets": [{k: s[k] for k in ("number", "kind", "roof", "name", "count", "total_m")} for s in sets], "views": views,
            "joints": roof["joints"]}
