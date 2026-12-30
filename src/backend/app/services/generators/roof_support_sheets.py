"""A7 sheets for the roof framing layers, their bearings and the concrete ring beam, plus the BOQ review sheet."""
from __future__ import annotations

import math
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from typing import Any

from openpyxl.styles import Alignment, Font
from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, box

from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG
from app.services.calculators.roof_support_register import roof_supports
from app.services.generators.base import GeneratorInput
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    fit_go_eng_panel_table_rows,
    short_audit_ref,
)
from app.services.generators.house_locator import build_house_locator_context, draw_chrome_house_locator
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_frame_views import draw_frame_views
from app.services.generators.roof_joint_sheets import SCALE as JOINT_SCALE, draw_joint_page, joint_pages
from app.services.generators.roof_structure_tables import (
    RING_PANEL_HEADERS, RING_PANEL_RATIOS, ring_panel_rows, structure_notes, structure_tables,
)

Row = dict[str, Any]
Size = tuple[float, float]
SHEET_NAME = "โครงหลังคารอตรวจ"
DESIGN_SHEET = "ออกแบบคานรับหลังคา"
SCALES = (50, 75, 100, 150, 200, 250)
PLAN_RATIO = 0.58
MARGIN_MM = 19.0
NOTES_MM = 46.0
RED = Color(0.78, 0.13, 0.10)
RAFTER_INK = Color(0.10, 0.36, 0.62)
PURLIN_INK = Color(0.20, 0.47, 0.30)
CONCRETE_INK = Color(0.55, 0.55, 0.55)
FAINT = Color(0.78, 0.80, 0.83)
ROLES = {
    "rafter": "จันทัน", "purlin": "แป", "eave": "เชิงชาย", "hip": "ตะเข้สัน", "valley": "ตะเข้ราง", "ridge": "สันหลังคา",
    "ridge_side_beam": "คานเหล็กข้างสัน", "canopy_purlin": "แปโรงรถ", "canopy_rafter": "จันทันโรงรถ",
    "canopy_side_rafter": "จันทันริมโรงรถ", "canopy_edge_beam": "คานริมโรงรถ", "canopy_ledger": "คานเกาะโรงรถ",
}
MEMBER_HEADERS = ("รายการ", "ชนิด", "หน้าตัด", "จำนวน", "ยาว (ม.)", "จุดรับและระดับใต้ท้อง", "ช่วง (ม.)", "ยื่น (ม.)")
MEMBER_RATIOS = (0.16, 0.11, 0.13, 0.07, 0.10, 0.27, 0.08, 0.08)
OPEN_HEADERS = ("หลังคา", "ชิ้นส่วน", "จุด", "ค่าที่วัด", "สิ่งที่พบ", "ต้องแก้หรือยืนยัน")
OPEN_RATIOS = (0.10, 0.21, 0.11, 0.12, 0.23, 0.23)
TIE_HEADERS = ("รหัส", "เสาหัวท้าย", "สุทธิ (ม.)", "ช่วง/ลึก", "ลบ.ม.")
TIE_RATIOS = (0.17, 0.33, 0.18, 0.16, 0.16)
# Spaces mark where a long Thai cell may wrap.
OPEN_TEXT = {
    "column_in_member": ("หัวเสาคอนกรีต สูงชนโครงเหล็ก", "ปรับระดับหัวเสาหรือโครง แล้วออกแบบแผ่นรับ"),
    "stub_needed": ("ใต้ท้องจันทัน ลอยเหนือหลังคาน", "ออกแบบตอรับหรือแผ่นรอง พร้อมจุดยึดแรงยก"),
    "beam_in_member": ("หลังคานล้ำเข้า ในโครงเหล็ก", "ปรับระดับคานหรือโครง"),
    "above_column": ("ใต้ท้องโครงสูงกว่าหัวเสา ยึดหน้าเสาไม่ได้", "ต่อหัวเสาหรือเพิ่มแผ่นรับ"),
    "ledger_above_beam": ("คานเกาะสูงพ้น หลังคานคอนกรีต", "ปรับระดับคานเกาะ หรือตำแหน่งสลัก"),
    "post_needed": ("คานเหล็กลอย เหนือหัวเสา", "ออกแบบเสาตั้ง และฐานรับบนหัวเสา"),
    "post_without_beam": ("เสาตั้งใต้สัน ไม่มีคานรับข้างใต้", "ออกแบบคานรับและเสาตั้ง"),
    "no_tie_beam": ("จันทันสั้น ไม่ผ่านแนวคาน RB", "ตรวจแรงผ่านเชิงชาย และตะเข้"),
    "no_support": ("ไม่พบจุดรับครบ", "เพิ่มจุดรับก่อนใช้แบบ"),
    "column_short": ("หัวเสาต่ำกว่า หลังคาน RB", "ยืนยันระดับหัวเสา และรอยต่อเสากับคาน"),
    "opening_in_beam": ("หัวช่องเปิดสูงล้ำ คาน RB", "ลดหัวช่องเปิด หรือปรับระดับคาน"),
    "untied_column": ("เสาไม่มีคาน RB มาเชื่อมสองทาง", "ตรวจการยึดหัวเสา"),
}


def _font(bold: bool = False) -> str:
    return str(get_pdf_font_name(bold=bold))


def _number(member_id: str) -> str:
    """Printed number of a repeated member. The full code stays in the table."""
    return member_id.split("-", 1)[1]


def id_ranges(ids: Iterable[str]) -> str:
    """HF-002, HF-003, HF-004 become one range so a long set stays readable."""
    def key(pair: tuple[int, str]) -> tuple[str, int]:
        stem = pair[1].rstrip("0123456789")
        return stem, int(pair[1][len(stem):] or 0) - pair[0]

    parts = []
    for _, run in groupby(enumerate(sorted(ids)), key):
        names = [name for _, name in run]
        parts.append(names[0] if len(names) == 1 else f"{names[0]} ถึง {names[-1]}")
    return ", ".join(parts)


def _span(values: list[float]) -> str:
    low, high = (f"{v / 1000:.2f}" for v in (min(values), max(values)))
    return low if low == high else f"{low}–{high}"


def _bearing(rows: list[Row], many: bool, names: dict[str, str]) -> str:
    """Bearings of one table row. A member over many carriers lists them as ranges."""
    if many:
        on = [r["on"] for r in rows]
        columns = [name for name in on if name not in names]
        kinds = [f"{ROLES[role]} {id_ranges({n for n in on if names.get(n) == role})}"
                 for role in dict.fromkeys(names[n] for n in on if n in names)]
        return " · ".join([*kinds, *(f"เสา {name}" for name in sorted(set(columns)))])
    parts = []
    for rest in rows:
        level = "" if rest["under_m"] is None else f" {rest['under_m']:+.3f}"
        kind = {"tie_beam": "คาน", "column": "เสา", "column_face": "หน้าเสา", "beam_face": "หน้าคาน",
                "node": "เสาตั้ง", "hinge": "", "member": ""}[rest["kind"]]
        if rest["kind"] == "hinge":
            parts.append("ชนจันทันอีกด้าน")
        elif rest["kind"] == "member":
            parts.append(f"{ROLES[names[rest['on']]]} {rest['on']}{level}")
        else:
            parts.append(f"{kind} {rest['on']}{level}")
    return " · ".join(dict.fromkeys(parts))


def member_rows(plane: Row) -> list[tuple[str, ...]]:
    """Table rows. Neighbours on one face with the same bearings share a row, and every code is listed."""
    names = {m["id"]: m["role"] for m in plane["members"]}

    def key(member: Row) -> tuple[Any, ...]:
        base = (member["layer"], member["group"], member["role"], member["section"], member["plies"], member["held"])
        if member["layer"] == "purlin":
            return base
        return (*base, _bearing(member["rests"], member["role"] == "eave", names))

    rows: list[tuple[str, ...]] = []
    order = {"support": 0, "rafter": 1, "purlin": 2}
    members = sorted(plane["members"], key=lambda m: (order[m["layer"]], m["group"], m["role"], m["id"]))
    for _, run in groupby(members, key):
        items = list(run)
        rests = [r for m in items for r in m["rests"]]
        spans = [max(m["spans_mm"]) for m in items if m["spans_mm"]]
        free = [max(m["free_ends_mm"]) for m in items if m["free_ends_mm"]]
        face = f" {items[0]['group']}" if items[0]["group"].startswith("F") else ""
        first = items[0]
        rows.append((
            id_ranges(m["id"] for m in items), ROLES[first["role"]] + face,
            first["section"] + (f" ×{first['plies']}" if first["plies"] > 1 else ""), str(len(items)),
            _span([m["length_mm"] for m in items]),
            _bearing(rests, first["layer"] == "purlin" or first["role"] == "eave", names) if first["held"] else "ไม่พบจุดรับครบ",
            f"{max(spans) / 1000:.2f}" if spans else "–", f"{max(free) / 1000:.2f}" if free else "–",
        ))
    return rows


def open_rows(roof: Row) -> list[tuple[str, ...]]:
    rows: list[tuple[str, ...]] = []
    for plane in roof["planes"]:
        groups: dict[tuple[str, str, float | None], list[str]] = {}
        for item in plane["open"]:
            groups.setdefault((item["code"], item["on"], item["value_mm"]), []).append(item["id"])
        for (code, on, value), ids in sorted(groups.items(), key=lambda g: (list(OPEN_TEXT).index(g[0][0]), g[0][1])):
            rows.append((plane["label"], id_ranges(ids), on or "–",
                         "–" if value is None else f"{abs(value):.0f} มม.", *OPEN_TEXT[code]))
    short: dict[tuple[str, float], None] = {}
    for tie in roof["ties"]:
        for name, value in zip(tie["columns"], tie["column_short_mm"], strict=True):
            if name and value > 0:
                short[name, value] = None
    if short:
        names = sorted({name for name, _ in short})
        rows.append(("คาน RB", ", ".join(names), "หัวเสา", f"{max(v for _, v in short):.0f} มม.", *OPEN_TEXT["column_short"]))
    for row in roof["openings"]:
        if row["clear_mm"] < 0:
            rows.append(("คาน RB", row["code"], row["beam"], f"{-row['clear_mm']:.0f} มม.", *OPEN_TEXT["opening_in_beam"]))
    if roof["ring"]["loose_columns"]:
        rows.append(("คาน RB", ", ".join(roof["ring"]["loose_columns"]), "หัวเสา", "–", *OPEN_TEXT["untied_column"]))
    return rows


def ring_notes(roof: Row) -> list[str]:
    ring, ties = roof["ring"], roof["ties"]
    if not ties:
        return ["แบบนี้ไม่มีคานรัดหัวเสา จันทันจึงยังไม่มีที่รับในคอนกรีต"]
    if roof["structure"]:
        return structure_notes(roof)
    notes = [
        f"คาน RB ขนาดร่าง {ties[0]['width_m'] * 1000:.0f}×{ties[0]['depth_m'] * 1000:.0f} มม. "
        f"ระดับท้อง {ties[0]['bottom_m']:+.3f} หลัง {ties[0]['top_m']:+.3f} ม. ตรงกับโมเดลสามมิติ "
        + ("ต่อเนื่องครบวง" if ring["closed"] else "ยังไม่ครบวง ต้องแก้ก่อนใช้"),
        f"คอนกรีต {ring['concrete_m3']:.3f} ลบ.ม. แบบหล่อ {ring['formwork_m2']:.2f} ตร.ม. วัดระหว่างหน้าเสา "
        "แยกจากคานพื้น ราคาดูแผ่นงบประมาณทั้งหลัง",
        f"น้ำหนักคาน RB {ring['weight_kn']:.2f} kN ยังไม่อยู่ในแรงลงฐานราก "
        f"เสาที่รับมากสุดเพิ่ม {max(ring['column_weight_kn'].values()):.2f} kN",
        "ยังไม่มีการออกแบบเหล็กเสริม แรงดัด แรงยก หรือการแอ่นของคาน RB วิศวกรต้องออกแบบก่อนใช้",
    ]
    longest = max(ties, key=lambda t: t["length_m"])
    notes.append(f"ช่วงยาวสุด {longest['code']} {longest['length_m']:.2f} ม. ช่วงต่อความลึก "
                 f"{longest['length_m'] / longest['depth_m']:.1f} ต้องตรวจการแอ่นเมื่อรับจันทัน")
    if roof["openings"]:
        low = min(roof["openings"], key=lambda o: o["clear_mm"])
        what = "ชนคาน RB ลึกสุด" if low["clear_mm"] < 0 else "ห่างท้องคาน RB น้อยสุด"
        notes.append(f"หัวช่องเปิด{what} {abs(low['clear_mm']):.0f} มม. ที่ {low['code']} ใต้ {low['beam']}")
    if ring["free_ends"]:
        notes.append(f"คานที่ปลายไม่ถึงเสา: {', '.join(ring['free_ends'])}")
    return notes


def _body(size: Size) -> tuple[float, float, SheetTypography]:
    """Text zone of a sheet without a side panel, slightly inside the drawn frame."""
    orientation = "portrait" if size[1] > size[0] else "landscape"
    typo = SheetTypography.for_page(size)
    plan_w, height, panel_w, _ = adaptive_sheet_viewport_mm("A3", orientation, plan_width_ratio=PLAN_RATIO)
    return (plan_w + panel_w) * mm, (height - 4.0) * mm, typo


def _paged(rows: list[tuple[str, ...]], ratios: tuple[float, ...], title: str, size: Size) -> list[list[tuple[str, ...]]]:
    width, height, typo = _body(size)
    pages, rest = [], rows
    while rest:
        count = fit_go_eng_panel_table_rows(rest, width=width, height=height, col_ratios=ratios, typo=typo, section_title=title)
        if count < 1:
            raise ValueError(f"{title}: one row does not fit on a sheet")
        pages.append(rest[:count])
        rest = rest[count:]
    return pages


def draw_roof_support_sheets(c: pdf_canvas.Canvas, size: Size, audit_tag: str, data: GeneratorInput) -> Row | None:
    """Add the sheets after the existing A7 pages and return what each new page shows."""
    roof = roof_supports(data.spec_json)
    if roof is None:
        return None
    sheets: list[Row] = []

    def chrome(kind: str, titles: tuple[str, str], scale: str, side: bool = False, label: str | None = None) -> Any:
        c.showPage()
        c.setPageSize(size)
        page = c.getPageNumber()
        sheets.append({"kind": kind, "page": page, "roof": label, "scale": scale})
        res = draw_go_eng_hybrid_sheet_chrome(
            c, *size, project_name=data.project_name or data.project_code or "SCAFFOLD PROJECT",
            project_code=data.project_code or "-", drawing_title_th=titles[0], drawing_title_en=titles[1],
            scale_text=scale, sheet_no=f"A7/{page}", sheet_tag="A3P" if size[1] > size[0] else "A3L",
            status_text="PRELIMINARY / REVIEW", short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=PLAN_RATIO, show_side_panel=side,
        )
        loc_ctx = build_house_locator_context(data.spec_json, data.calc_results, data.dxf_composition)
        tie_codes = [str(t["code"]) for t in roof.get("ties", ())[:4]]
        sheets[-1]["locator"] = draw_chrome_house_locator(
            c, size, loc_ctx, sheet_no=f"A7/{page}", floor_number=99, target_codes=tie_codes,
        )
        return res

    def table(kind: str, titles: tuple[str, str], headers: tuple[str, ...], ratios: tuple[float, ...],
              rows: list[tuple[str, ...]], label: str | None = None) -> None:
        for page in _paged(rows, ratios, titles[0], size):
            (x, y, _, height), _, typo = chrome(kind, titles, "NTS", label=label)
            width = _body(size)[0]
            draw_go_eng_panel_table(
                c, x, y + height, width, section_title=titles[0], headers=headers, rows=page, typo=typo,
                col_ratios=ratios, require_complete=True, min_y=y)

    for plane in roof["planes"]:
        for layer, titles in (("rafter", ("ผังจันทันและแนวรับ", "ROOF RAFTERS AND BEARINGS")),
                              ("purlin", ("ผังแปรับแผ่นมุง", "ROOF PURLINS"))):
            if any(m["layer"] == layer for m in plane["members"]):
                missing = _draw_plan(c, size, roof, plane, layer, titles, chrome)
                sheets[-1]["unlabelled"] = missing
        table("members", ("ตารางโครงหลังคาและจุดรับ", "ROOF MEMBER AND BEARING SCHEDULE"),
              MEMBER_HEADERS, MEMBER_RATIOS, member_rows(plane), plane["label"])
    if roof["ties"]:
        missing = _draw_plan(c, size, roof, None, "ties", ("ผังคานรัดหัวเสารับหลังคา", "ROOF RING BEAM PLAN"), chrome)
        sheets[-1]["unlabelled"] = missing
    for titles, headers, ratios, rows in structure_tables(roof["structure"]) if roof["structure"] else ():
        table("structure", titles, headers, ratios, rows)
    zone, panel, typo = chrome("views", ("มุมมองโครงหลังคาสองทิศ", "ROOF FRAME FROM TWO SIDES"), "NTS", True)
    sheets[-1].update(draw_frame_views(c, zone, panel, typo, roof, ROLES, _font()))
    for sections in joint_pages(roof["sections"]):
        zone, _, typo = chrome("joints", ("แบบขยายรอยต่อหลังคาและทางน้ำ", "ROOF JOINT DETAILS"), f"1:{JOINT_SCALE}")
        sheets[-1]["details"] = draw_joint_page(c, zone, _body(size)[0], typo, sections, ROLES, (_font(), _font(True)))
    table("open", ("จุดรับหลังคาที่ต้องแก้หรือรอวิศวกร", "ROOF BEARINGS TO RESOLVE"), OPEN_HEADERS, OPEN_RATIOS, open_rows(roof))
    return {
        "sheets": sheets,
        "ring": roof["ring"], "openings": roof["openings"],
        "ties": [{k: t[k] for k in ("code", "beam_id", "columns", "clear_m", "top_m", "bottom_m", "concrete_m3")}
                 for t in roof["ties"]],
        "planes": [{
            "roof_plane_id": p["plane_id"], "label": p["label"], "members": len(p["members"]),
            "not_held": [m["id"] for m in p["members"] if not m["held"]],
            "open": {code: sum(o["code"] == code for o in p["open"]) for code in OPEN_TEXT
                     if any(o["code"] == code for o in p["open"])},
        } for p in roof["planes"]],
    }


def _draw_plan(c: pdf_canvas.Canvas, size: Size, roof: Row, plane: Row | None, layer: str,
               titles: tuple[str, str], chrome: Any) -> list[str]:
    """Draw one layer to scale. Returns the members whose number found no free place."""
    side = plane is None
    outlines = [p["boundary_mm"] for p in (roof["planes"] if plane is None else [plane])]
    points = [p for ring in outlines for p in ring]
    x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
    y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
    orientation = "portrait" if size[1] > size[0] else "landscape"
    room_w, room_h, panel_w, _ = adaptive_sheet_viewport_mm("A3", orientation, plan_width_ratio=PLAN_RATIO)
    room_w = room_w if side else room_w + panel_w
    room_w, room_h = room_w - 2 * MARGIN_MM, room_h - 2 * MARGIN_MM - 9.0 - (0.0 if side else NOTES_MM)
    need = max((x1 - x0) / room_w, (y1 - y0) / room_h)
    scale = next((s for s in SCALES if need <= s), math.ceil(need))
    zone, panel, typo = chrome("ties" if side else layer, titles, f"1:{scale}", side, plane["label"] if plane else None)
    left, bottom, width, height = zone
    top = draw_go_eng_view_title(c, left, bottom + height, *titles, f"1:{scale}", typo, max_width=width)
    floor = bottom if side else bottom + NOTES_MM * mm
    unit = mm / scale
    ox, oy = left + (width - (x1 - x0) * unit) / 2, floor + (top - floor - (y1 - y0) * unit) / 2

    def at(x: float, y: float) -> tuple[float, float]:
        return ox + (x - x0) * unit, oy + (y - y0) * unit

    occupied: list[Any] = []

    def place(text: str, spots: list[tuple[float, float, float]], color: Color, bold: bool = False) -> bool:
        font, fs = _font(bold), typo.min_label
        wide, tall = c.stringWidth(text, font, fs) / 2 + 1.0, fs * 0.42
        for px, py, turn in spots:
            cos, sin = abs(math.cos(math.radians(turn))), abs(math.sin(math.radians(turn)))
            half_x, half_y = wide * cos + tall * sin, wide * sin + tall * cos
            area = box(px - half_x, py - half_y, px + half_x, py + half_y)
            if any(area.intersects(other) for other in occupied):
                continue
            occupied.append(area)
            c.saveState()
            c.translate(px, py)
            c.rotate(turn)
            c.setFillColorRGB(1, 1, 1)
            c.rect(-wide, -tall, 2 * wide, 2 * tall, fill=1, stroke=0)
            c.setFillColor(color)
            c.setFont(font, fs)
            c.drawCentredString(0, -fs * 0.33, text)
            c.restoreState()
            return True
        return False

    c.saveState()
    for grid in roof["grids"]:
        position, name = float(grid["position_m"]) * 1000, str(grid["axis_label"])
        vertical = str(grid["axis_direction"]).upper() == "X"
        low, high = (x0, x1) if vertical else (y0, y1)
        if not low <= position <= high:
            continue
        reach = 13.5 * mm
        a, b = (((at(position, y0)[0], at(0, y0)[1] - 3 * mm), (at(position, y1)[0], at(0, y1)[1] + reach)) if vertical
                else ((at(x0, 0)[0] - 3 * mm, at(0, position)[1]), (at(x1, 0)[0] + reach, at(0, position)[1])))
        c.setStrokeColorRGB(0.25, 0.48, 0.35)
        c.setLineWidth(0.3)
        c.setDash(3.5 * mm, 2.0 * mm)
        c.line(*a, *b)
        c.setDash()
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(0.6)
        c.circle(*b, 4.2 * mm, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(True), typo.min_label)
        c.drawCentredString(b[0], b[1] - 3.6, name)
        occupied.append(box(b[0] - 4.6 * mm, b[1] - 4.6 * mm, b[0] + 4.6 * mm, b[1] + 4.6 * mm))
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.6)
    c.setDash(5, 2)
    for ring in outlines:
        for p, q in zip(ring, [*ring[1:], ring[0]]):
            c.line(*at(p[0], p[1]), *at(q[0], q[1]))
    c.setDash()
    zone_mm = box(x0 - 300, y0 - 300, x1 + 300, y1 + 300)
    structure = roof["structure"] or {"tie_beams": [], "posts": []}
    columns = [q for q in roof["columns"] if zone_mm.intersects(Point(q["x_mm"], q["y_mm"]))]
    ties = [t for t in roof["ties"] if zone_mm.intersection(LineString([t["start_mm"], t["end_mm"]])).length > 600]
    if layer != "purlin":
        c.saveState()
        path = c.beginPath()
        path.rect(*at(x0 - 300, y0 - 300), (x1 - x0 + 600) * unit, (y1 - y0 + 600) * unit)
        c.clipPath(path, stroke=0, fill=0)
        c.setStrokeColor(CONCRETE_INK if plane else INK_PRIMARY)
        c.setLineWidth(0.8 if plane else 1.1)
        for tie in ties:
            (ax, ay), (bx, by) = tie["start_mm"], tie["end_mm"]
            length = math.dist((ax, ay), (bx, by))
            nx, ny = (ay - by) / length * tie["width_m"] * 500, (bx - ax) / length * tie["width_m"] * 500
            for way in (-1, 1):
                c.line(*at(ax + way * nx, ay + way * ny), *at(bx + way * nx, by + way * ny))
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.4)
        for beam in structure["tie_beams"]:
            c.line(*at(*beam["start_mm"]), *at(*beam["end_mm"]))
        c.restoreState()
    members = plane["members"] if plane else []
    styles = {"support": (ACCENT_NAVY, 1.5), "rafter": (RAFTER_INK, 0.8), "purlin": (PURLIN_INK, 0.8)}
    shown = {"rafter": ("rafter", "support"), "purlin": ("rafter", "support", "purlin")}.get(layer, ())
    for name in shown:
        ink, line = styles[name] if name == layer or layer == "rafter" else (FAINT, 0.8 if name == "support" else 0.5)
        c.setStrokeColor(ink)
        c.setLineWidth(line)
        for member in members:
            if member["layer"] == name:
                c.line(*at(*member["axis_mm"][0][:2]), *at(*member["axis_mm"][1][:2]))
    # REF46: Draw gable crossed X-bracing rods (BR-01..) on rafter framing plan with distinct BR code & anchor dots
    if plane and layer == "rafter":
        from app.services.calculators.roof_structure import bracing_plan_rods

        raw_plane = {"plane_label": plane["label"], "properties": {"solved_geometry": {"roof_family": plane.get("family") or ("gable" if structure.get("bracing") else "")}}}
        br_rods = bracing_plan_rods(raw_plane, {"members": members})
        if br_rods:
            c.saveState()
            c.setStrokeColor(PURLIN_INK)
            c.setFillColor(PURLIN_INK)
            c.setLineWidth(0.95)
            c.setDash(4, 2)
            for rod in br_rods:
                pa, pb = at(*rod["start_mm"]), at(*rod["end_mm"])
                c.line(*pa, *pb)
                c.setDash()
                c.circle(pa[0], pa[1], 1.8, fill=1, stroke=0)
                c.circle(pb[0], pb[1], 1.8, fill=1, stroke=0)
                c.setDash(4, 2)
            c.setDash()
            c.restoreState()
            for rod in br_rods[::2]:
                mx = (rod["start_mm"][0] + rod["end_mm"][0]) / 2.0
                my = (rod["start_mm"][1] + rod["end_mm"][1]) / 2.0
                px_r, py_r = at(mx, my)
                place(rod["code"], [(px_r, py_r + dy, 0) for dy in (0, 8, -8, 15, -15)], PURLIN_INK, True)
    for column in columns:
        px, py = at(column["x_mm"], column["y_mm"])
        w, h = max(column["width_mm"] * unit, 2.4 * mm), max(column["depth_mm"] * unit, 2.4 * mm)
        c.setFillColor(SLATE_HEADER)
        c.rect(px - w / 2, py - h / 2, w, h, fill=1, stroke=0)
        occupied.append(box(px - w / 2, py - h / 2, px + w / 2, py + h / 2))
    if plane and layer == "rafter":
        c.setStrokeColor(RED)
        c.setLineWidth(1.0)
        clash = {item["on"] for item in plane["open"] if item["code"] == "column_in_member"}
        for column in columns:
            if column["code"] in clash:
                c.circle(*at(column["x_mm"], column["y_mm"]), 2.9 * mm, fill=0, stroke=1)
        for post in plane["posts"]:
            px, py = at(post["x_mm"], post["y_mm"])
            if post["beam"]:
                continue
            c.line(px - 5, py - 5, px + 5, py + 5)
            c.line(px - 5, py + 5, px + 5, py - 5)
            place(post["id"], [(px + sx, py + sy, 0) for sy in (12, -12, 22, -22) for sx in (0, 20, -20)], RED, True)

    stands = [p for p in structure["posts"] if layer != "purlin" and zone_mm.contains(Point(p["x_mm"], p["y_mm"]))]
    for post in stands:
        px, py = at(post["x_mm"], post["y_mm"])
        c.setStrokeColor(ACCENT_NAVY if post["design"] else RED)
        c.setFillColorRGB(1, 1, 1)
        c.setLineWidth(1.1)
        c.rect(px - 3, py - 3, 6, 6, fill=1, stroke=1)
        occupied.append(box(px - 4, py - 4, px + 4, py + 4))

    def along(a: tuple[float, float], b: tuple[float, float], offsets: tuple[float, ...]) -> list[tuple[float, float, float]]:
        """Label places beside a line, read from the bottom or the right of the sheet."""
        (ax, ay), (bx, by) = at(*a), at(*b)
        turn = math.degrees(math.atan2(by - ay, bx - ax))
        turn = turn - 180 if turn > 90 else turn + 180 if turn <= -90 else turn
        length = math.dist((ax, ay), (bx, by))
        nx, ny = (ay - by) / length, (bx - ax) / length
        return [(ax + (bx - ax) * f + nx * off, ay + (by - ay) * f + ny * off, turn)
                for off in offsets for f in (0.5, 0.42, 0.58, 0.34, 0.66, 0.25, 0.75, 0.15, 0.85)]

    missing: list[str] = []
    if layer == "rafter":
        for member in (m for m in members if m["layer"] == "support"):
            a, b = (p[:2] for p in member["axis_mm"])
            offsets = (24.0, -24.0, 33.0, -33.0) if member["role"] in {"eave", "canopy_edge_beam", "canopy_ledger"} else (
                0.0, 9.0, -9.0, 18.0, -18.0)
            if not place(member["id"], along(a, b, offsets), ACCENT_NAVY, True):
                missing.append(member["id"])
        # The number of a rafter stands past its low end, so even the shortest one stays readable.
        for member in (m for m in members if m["layer"] == "rafter"):
            high, low = sorted(member["axis_mm"], key=lambda p: -p[2])
            (hx, hy), (lx, ly) = at(*high[:2]), at(*low[:2])
            length = math.dist((hx, hy), (lx, ly))
            ux, uy = (lx - hx) / length, (ly - hy) / length
            turn = 90.0 if abs(uy) > abs(ux) else 0.0
            half = c.stringWidth(_number(member["id"]), _font(), typo.min_label) / 2 + 2.5
            spots = [(lx + ux * (half + gap), ly + uy * (half + gap), turn) for gap in (0.0, 4.0, 9.0)]
            if not place(_number(member["id"]), [*spots, *along(high[:2], low[:2], (0.0, 7.0, -7.0))], RAFTER_INK):
                missing.append(member["id"])
    elif layer == "purlin":
        for member in (m for m in members if m["layer"] == "purlin"):
            a, b = (p[:2] for p in member["axis_mm"])
            if not place(_number(member["id"]), along(a, b, (0.0, 6.0, -6.0)), PURLIN_INK):
                missing.append(member["id"])
    if layer != "purlin":
        for tie in ties:
            seen = zone_mm.intersection(LineString([tie["start_mm"], tie["end_mm"]]))
            start, end = seen.coords
            offsets = (9.0, -9.0, 0.0, 16.0, -16.0)
            if not place(tie["code"], along(start, end, offsets), INK_PRIMARY, plane is None):
                missing.append(tie["code"])
        for beam in structure["tie_beams"]:
            if not place(beam["code"], along(beam["start_mm"], beam["end_mm"], (8.0, -8.0, 16.0, -16.0)), ACCENT_NAVY, True):
                missing.append(beam["code"])
        for post in stands:
            px, py = at(post["x_mm"], post["y_mm"])
            # Two posts close together take their names on opposite sides.
            near = [q["y_mm"] - post["y_mm"] for q in stands if 0 < math.dist(
                (q["x_mm"], q["y_mm"]), (post["x_mm"], post["y_mm"])) * unit < 30]
            sides = (12, 22, 32, -12, -22, -32) if near and max(near) <= 0 else (
                -12, -22, -32, 12, 22, 32) if near else (12, -12, 22, -22, 32, -32)
            if not place(post["code"], [(px + sx, py + sy, 0) for sy in sides for sx in (0, 20, -20)],
                         ACCENT_NAVY, True):
                missing.append(post["code"])
    if plane is None:
        for column in columns:
            px, py = at(column["x_mm"], column["y_mm"])
            place(column["code"], [(px + sx, py + sy, 0) for sy in (13, -13, 24, -24) for sx in (24, -24, 0)], INK_SECONDARY)
    c.restoreState()

    if plane is None:
        x, y, w, h = panel
        rows: list[tuple[str, ...]] = [(t["code"], " ถึง ".join(name or "ไม่มีเสา" for name in t["columns"]), f"{t['clear_m']:.2f}",
                 f"{t['length_m'] / t['depth_m']:.1f}", f"{t['concrete_m3']:.3f}") for t in roof["ties"]]
        headers, ratios = TIE_HEADERS, TIE_RATIOS
        if roof["structure"]:
            rows, headers, ratios = ring_panel_rows(roof["ties"]), RING_PANEL_HEADERS, RING_PANEL_RATIOS
        after = draw_go_eng_panel_table(
            c, x, y + h, w, section_title="คานรัดหัวเสา (RING BEAM)", headers=headers, rows=rows, typo=typo,
            col_ratios=ratios, font_size=typo.min_label, require_complete=True, min_y=y + 4)
        draw_go_eng_panel_notes(c, x, after, w, section_title="หมายเหตุ (NOTES)", notes=ring_notes(roof), typo=typo,
                                font_size=typo.min_label, min_y=y + 4)
        return missing
    if layer == "rafter":
        notes = ["ตัวเลขปลายจันทันคือรหัสท้าย ดูรหัสเต็มและจุดรับในตาราง เส้นคู่สีเทา RB คือคานคอนกรีตรัดหัวเสา",
                 "วงกลมแดงคือหัวเสาที่สูงชนโครงเหล็ก กากบาทแดง RN คือเสาตั้งใต้สันที่ยังไม่มีคานรับ"]
        if roof["structure"]:
            notes[1] = ("สี่เหลี่ยมน้ำเงินคือเสาเหล็กรับหลังคา TB คือคานขื่อเหล็กที่รับเสาตั้งใต้สัน "
                        "ขนาดและแรงอยู่ในตารางออกแบบ")
        elif any(m["role"] == "ridge_side_beam" for m in members):
            notes[1] = "RB-S01 คือคานเหล็กข้างสัน คนละชนิดกับคานคอนกรีต RB ต้องมีเสาตั้งจากหัวเสาขึ้นไปรับ"
        elif not plane["posts"]:
            notes.pop()
    else:
        sets = [g for g in plane["groups"] if g["layer"] == "purlin"]
        notes = ["ตัวเลขบนแปคือรหัสท้าย เส้นสีเทาคือจันทันและแนวรับด้านล่าง ระยะห่างวัดในแปลน",
                 " · ".join(f"{g['group'] if g['group'].startswith('F') else plane['label'] + '-' + g['group']}: "
                            f"{g['count']} ท่อน {g['total_m']:.2f} ม."
                            + (f" ห่าง {g['spacing_mm'][1]:.0f} มม." if g["spacing_mm"] else "")
                            for g in sets)]
    if missing:
        notes.append(f"ไม่มีที่วางเลข ดูตาราง: {id_ranges(missing)}")
    draw_go_eng_panel_notes(c, left, bottom + NOTES_MM * mm, width, section_title="หมายเหตุ (NOTES)", notes=notes,
                            typo=typo, font_size=typo.min_label, min_y=bottom + 2)
    return missing


def c200_quote_rows(roof: Row) -> Iterable[tuple[Any, ...]]:
    """Request whole pieces from the frozen member list, never price a presumed splice."""
    for plane in roof["planes"]:
        for member in plane["members"]:
            if member["section"] != "C200x75x20x2.3":
                continue
            length = member["length_mm"]
            pieces = member["plies"]
            basis = ("ขอราคาชิ้นยาวเต็ม ห้ามสมมติรอยต่อ" if length > 6000
                     else "ขอราคาท่อน 6 ม. และค่าตัด")
            yield (f"ขอราคา {member['id']}", plane["label"], member["section"], pieces, length,
                   round(length * pieces / 1000, 3), basis, "รอใบเสนอราคา")


_C200_SOURCE = "https://www.wongguru.com/content/7325/ราคาเหล็กตัวซี-8-นิ้ว-เหล็กตัวซีราคาถูก-ขนาดเหล็กตัวซี-เหล็กตัวซี-8-นิ้ว-ราคาถูก"
_C200_BAHT = Decimal("1131.97")
_C200_KG = Decimal("36.75")


def append_c200_comparison(detail: Any, quotes: list[tuple[Any, ...]]) -> None:
    """Non-additive material comparison after the final PR4 subtotal, outside E–I and K–L."""
    if not quotes:
        return
    # The listed stick is lighter than the model. Compare by mass, never by a presumed splice.
    section = "C200x75x20x2.3"
    kg_m = Decimal(str(PURLIN_CATALOG[section].weight_kg_m))
    first = detail.max_row + 2

    def note(row: int, value: str) -> None:
        detail.merge_cells(start_row=row, start_column=2, end_row=row, end_column=10)
        cell = detail.cell(row, 2, value)
        cell.font = Font(name="Sarabun", bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        detail.row_dimensions[row].height = 36

    note(first, f"เทียบค่าวัสดุ {section} · PRELIMINARY · รวมน้ำหนักในงบโครงหลังคา (frame) แล้วครั้งเดียว · ห้ามบวกซ้ำ")
    note(first + 1, f"Wongguru 29 ธ.ค. 2569 · {_C200_BAHT:,.2f} บาท/เส้น น้ำหนัก {_C200_KG} กก. "
         f"· เทียบตามน้ำหนักแบบ {kg_m} กก./ม. · ยังไม่ยืนยันเกรด ภาษี ค่าตัด ค่าส่ง และราคาสั่งยาว")
    detail.cell(first + 1, 2).hyperlink = _C200_SOURCE
    for row, quote in enumerate(quotes, first + 2):
        label, plane, profile, pieces, length, _, basis, _ = quote
        if profile != section or pieces <= 0 or length <= 0:
            raise ValueError("Invalid C200 comparison member")
        net_kg = Decimal(str(length)) * pieces * kg_m / 1000
        total = (net_kg * _C200_BAHT / _C200_KG).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        detail.cell(row, 2, f"{label.removeprefix('ขอราคา ')} · {plane} · {length:g} มม./ชิ้น · {basis}")
        detail.cell(row, 3, pieces).number_format = "0"
        detail.cell(row, 4, "ชิ้น")
        detail.cell(row, 10, f"วัสดุสุทธิ {net_kg:,.3f} กก. ≈ {total:,.2f} บาท · รอใบเสนอราคา")
        detail.row_dimensions[row].height = 54
    last_col = "L" if detail.max_column >= 12 and detail.cell(7, 11).value else "J"
    detail.print_area = f"A1:{last_col}{detail.max_row}"


def roof_support_book_sheet(book: Any, data: GeneratorInput) -> None:
    """List the roof members, the ring beam and the open bearings. Nothing here enters a price."""
    roof = roof_supports(data.spec_json)
    if roof is None:
        return
    page = book.create_sheet(SHEET_NAME)
    wrap = Alignment(wrap_text=True, vertical="center")

    def line(values: tuple[Any, ...] = (), *, title: bool = False) -> None:
        page.append(values)
        for cell in page[page.max_row] if values else ():
            cell.alignment, cell.font = wrap, Font(name="Sarabun", bold=title)
            if isinstance(cell.value, float):
                cell.number_format = "0.000"

    line(("โครงหลังคาและคานรัดหัวเสาเบื้องต้น ราคาดูงบทั้งหลัง ห้ามใช้สั่งซื้อหรือก่อสร้าง",), title=True)
    line(("รายการ", "หลังคา", "ชนิด", "หน้าตัด", "ชั้นเหล็ก", "จำนวน", "ความยาวรวมทุกชั้นเหล็ก (ม.)",
          "ห่างในแปลน (มม.)"), title=True)
    for plane in roof["planes"]:
        for group in plane["groups"]:
            gap = group["spacing_mm"]
            line((id_ranges(group["ids"]), plane["label"], ROLES[group["role"]], group["section"], group["plies"],
                  group["count"], float(group["total_m"]), "–" if gap is None else float(gap[1])))
        line(("น้ำหนักเหล็กสุทธิ (กก.)", plane["label"], "", "", "", "", float(plane["steel_kg"])), title=True)
    line()
    line(("คานรัดหัวเสา", "เสาต้น", "เสาปลาย", "ช่วงสุทธิ (ม.)", "ระดับท้อง (ม.)", "ระดับหลัง (ม.)",
          "คอนกรีต (ลบ.ม.)"), title=True)
    for tie in roof["ties"]:
        line((tie["code"], *(name or "ไม่มีเสา" for name in tie["columns"]), float(tie["clear_m"]), float(tie["bottom_m"]),
              float(tie["top_m"]), float(tie["concrete_m3"])))
    for note in ring_notes(roof):
        line((note,))
    line()
    line(OPEN_HEADERS, title=True)
    for row in open_rows(roof):
        line(row)
    quotes = list(c200_quote_rows(roof))
    if quotes:
        from app.services.generators.thai_boq_forms import PR4

        if PR4 in book.sheetnames:
            append_c200_comparison(book[PR4], quotes)
        line()
        line(("ขอราคาเหล็กตัวซีแยกรายชิ้น · ปริมาณจากตารางเดิม ไม่บวกซ้ำ ไม่รวมในยอดงบ",), title=True)
        page.merge_cells(start_row=page.max_row, start_column=1, end_row=page.max_row, end_column=8)
        line(("รายการขอราคา", "หลังคา", "หน้าตัด (มม.)", "จำนวนชิ้น", "ยาวต่อชิ้น (มม.)",
              "ยาวสุทธิรวม (ม.)", "หน่วยที่ขอราคา", "สถานะ"), title=True)
        page.row_dimensions[page.max_row].height = 32
        for quote in quotes:
            line(quote)
            page.row_dimensions[page.max_row].height = 48
        line(("ขอใบเสนอราคาตรงหน้าตัดและความยาว ระบุเกรด น้ำหนักต่อเมตร ภาษี ค่าขนส่ง และวันหมดอายุราคา",))
        page.merge_cells(start_row=page.max_row, start_column=1, end_row=page.max_row, end_column=8)
    pages = [page]
    if roof["structure"]:
        page = book.create_sheet(DESIGN_SHEET)
        pages.append(page)
        line(("ผลคำนวณเบื้องต้น วิศวกรต้องยืนยัน ห้ามใช้สั่งซื้อหรือก่อสร้าง",), title=True)
        for titles, headers, _, rows in structure_tables(roof["structure"]):
            line()
            line((titles[0],), title=True)
            line(headers, title=True)
            for cells in rows:
                line(cells)
    for page in pages:
        for column, width in zip("ABCDEFGH", (34, 22, 20, 24, 28, 30, 26, 20), strict=True):
            page.column_dimensions[column].width = width
