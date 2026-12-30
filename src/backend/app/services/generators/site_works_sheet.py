"""Site water and drainage sheet of PIPE-LAYOUT and its unpriced table in BOQ-SAN.

Both read the works frozen in the Run. Neither moves a pipe nor adds a quantity.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from itertools import pairwise
from typing import Any

from openpyxl.styles import Alignment, Font
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import GeneratorInput
from app.services.generators.drawing_conventions import MM_PER_M, select_plan_drawing_scale
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_table,
    humanize_status_label,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.sanitary_site_works import grease_coordination, site_quantities, treatment_coordination
from app.services.site_storm_drainage import storm_lines

TEXT = 10.5
SYSTEMS = {"supply": "น้ำดี", "drain": "น้ำทิ้ง", "vent": "ท่ออากาศ", "storm": "น้ำฝน"}
# The parts sheet lists these. A site plan with every code would be unreadable.
PARTS_SHEET = {"cleanout", "soakaway_pit"}
MISSING = {"water": "น้ำดีนอกบ้าน", "drainage": "ระบายน้ำทิ้งนอกบ้าน"}


def _level(value: float | None) -> str:
    return "–" if value is None else f"{value:+.3f}"


class _Labels:
    """Place codes beside their points without covering an earlier code."""

    def __init__(self, c: pdf_canvas.Canvas, bounds: tuple[float, float, float, float]) -> None:
        self.c, self.bounds = c, bounds
        self.taken: list[tuple[float, float, float, float]] = []

    def hold(self, x: float, y: float, half: float) -> None:
        self.taken.append((x - half, y - half, x + half, y + half))

    def put(self, x: float, y: float, text: str, half: float = 4.0) -> None:
        font = get_pdf_font_name(bold=True)
        wide = self.c.stringWidth(text, font, TEXT)
        for reach in (4, 12, 22, 34, 48, 64, 84, 110, 140, 180):
            gap = half + reach
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (.8, .8), (-.8, .8), (.8, -.8), (-.8, -.8)):
                left = x + dx * gap - (0 if dx > 0 else wide if dx < 0 else wide / 2)
                base = y + dy * gap - (0 if dy > 0 else 9 if dy < 0 else 4)
                area = (left - 1, base - 3, left + wide + 1, base + 10)
                if (area[0] < self.bounds[0] or area[1] < self.bounds[1] or area[2] > self.bounds[2]
                        or area[3] > self.bounds[3] or any(
                            area[0] < q[2] and q[0] < area[2] and area[1] < q[3] and q[1] < area[3] for q in self.taken)):
                    continue
                self.taken.append(area)
                self.c.saveState()
                self.c.setStrokeColor(INK_PRIMARY)
                self.c.setLineWidth(0.4)
                if reach > 4:
                    self.c.line(x + dx * half, y + dy * half, x + dx * (gap - 2), y + dy * (gap - 2))
                self.c.setFillColor(white)
                self.c.rect(left - 1, base - 2, wide + 2, 11, fill=1, stroke=0)
                self.c.setFillColor(INK_PRIMARY)
                self.c.setFont(font, TEXT)
                self.c.drawString(left, base, text)
                self.c.restoreState()
                return
        raise ValueError(f"No readable place for {text}")


def _house_links(works: dict[str, Any], segments: list[Any]) -> list[tuple[Any, str]]:
    """Reuse indoor routes on the site plan without adding them to site quantities."""
    traps = {n["fixture_id"]: n["id"] for n in works["nodes"]
             if n["kind"] == "grease_trap" and n.get("fixture_id")}
    tank = next((n for n in works["nodes"] if n["kind"] == "treatment_tank"), None)
    links = []
    for seg in segments:
        if seg.system_class not in ("drain", "soil") or len(seg.points) < 2:
            continue
        if seg.fixture_id in traps:
            links.append((seg, traps[seg.fixture_id]))
        elif tank and not seg.fixture_id and not seg.is_interfloor_riser:
            gap = math.dist(seg.points[-1], (tank["x_m"], tank["y_m"]))
            if abs(gap - tank["diameter_m"] / 2) <= 0.002:
                links.append((seg, tank["id"]))
    return links


def _draw_links(sheet: Any, c: pdf_canvas.Canvas, links: list[tuple[Any, str]], at: Any, labels: _Labels) -> None:
    c.saveState()
    c.setLineWidth(1.6)
    for seg, endpoint in links:
        colour = sheet._system_color(seg.system_class)
        c.setStrokeColor(colour)
        c.setFillColor(colour)
        legs = [(at(*a), at(*b)) for a, b in pairwise(seg.points)]
        for a, b in legs:
            c.line(*a, *b)
        a, b = max(legs, key=lambda pair: math.dist(*pair))
        if math.dist(a, b) >= 38:
            _arrow(c, a, b)
        tag = f"{seg.display_id or seg.segment_id} DN{seg.diameter_mm} / {endpoint}"
        labels.put((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, tag, 5)
        if not seg.fixture_id and seg.elevations_m:
            for i in (0, -1):
                if seg.elevations_m[i] is not None:
                    px, py = at(*seg.points[i])
                    labels.put(px, py, _level(seg.elevations_m[i]), 6)
    c.restoreState()


def draw_site_works_sheet(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, works: dict[str, Any],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
    segments: list[Any] | None = None,
) -> int:
    """Draw the lot, every water and drain pipe with its flow and the complete level and length tables."""
    # Rain has a sheet of its own. Both systems on one plan would hide the codes.
    works = {**works, **{key: [row for row in works[key] if row["system"] != "storm"] for key in ("nodes", "pipes")}}
    geometry = input_data.spec_json.get("architecture_geometry") or {}
    rows = sorted((geometry.get("ancillary_geometry") or {}).get("site_boundary_vertices") or [],
                  key=lambda row: row["vertex_order"])
    lot = [(float(row["x_m"]), float(row["y_m"])) for row in rows]
    x0, x1 = min(p[0] for p in lot), max(p[0] for p in lot)
    y0, y1 = min(p[1] for p in lot), max(p[1] for p in lot)
    portrait = h > w
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")

    # Keep OUT-01, signed elevations and material names readable even on A3 portrait.
    ratio = 0.54
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(
        "A3", "portrait" if portrait else "landscape", plan_width_ratio=ratio)
    scale = select_plan_drawing_scale(
        (0.0, 0.0, (x1 - x0) * MM_PER_M, (y1 - y0) * MM_PER_M),
        viewport_width_mm=plan_w - 16 / mm, viewport_height_mm=plan_h - 90 / mm)
    (x, y, width, height), (side_x, side_y, side_w, side_h), typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name, project_code=input_data.project_code,
        drawing_title_th="ผังน้ำดีและน้ำทิ้งนอกบ้าน", drawing_title_en="SITE WATER AND DRAINAGE",
        scale_text=f"1:{scale}", sheet_no=f"SN-{sheet_number:02d}", sheet_tag="A3P" if portrait else "A3L",
        status_text=status, short_ref=short_audit_ref(header["audit_tag"]), plan_width_ratio=ratio,
        show_side_panel=True)
    sheet._draw_panel_frame(c, x, y, width, height, "Site plan - water and drainage", scale)
    unit = MM_PER_M * mm / scale
    left = x + (width - (x1 - x0) * unit) / 2
    low = y + 50 + (height - 90 - (y1 - y0) * unit) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (px - x0) * unit, low + (py - y0) * unit

    c.saveState()
    _draw_lot(c, geometry, rows, lot, at)
    labels = _Labels(c, (x + 4, y + 34, x + width - 4, y + height - 28))
    labels.hold(x + width - 22, y + height - 52, 22)
    labels.hold(x + width / 2, low - 10, 34)
    nodes = [node for node in works["nodes"] if node["kind"] != "cleanout"]
    links = _house_links(works, segments or [])
    _draw_links(sheet, c, links, at, labels)
    _draw_nodes(sheet, c, nodes, at, unit, labels)
    _draw_pipes(sheet, c, works, at, labels)
    for node in nodes:
        labels.put(*at(node["x_m"], node["y_m"]), node["id"], _half(node, unit))
    c.restoreState()
    sheet._draw_scale_bar(c, x + 12, y + 20, scale)
    sheet._draw_north_arrow(c, x + width - 22, y + height - 62, 14)

    top = draw_go_eng_panel_table(
        c, side_x, side_y + side_h - 4, side_w, section_title="ระดับแกนท่อที่จุดต่อ",
        headers=("รหัส", "ตำแหน่ง", "เข้า (ม.)", "ออก (ม.)"),
        rows=[(n["id"], "จุดต่อเมนน้ำดี" if n["kind"] == "house_entry" else n["name"],
               _level(n["level_m"]), _level(n.get("level_out_m"))) for n in nodes if n["kind"] not in PARTS_SHEET],
        col_ratios=(40, 122, 38, 40), right_align_cols={2, 3}, font_size=TEXT, typo=typo, min_y=side_y,
        require_complete=True)
    # A wide page has no room for a long row of pits. The parts sheet lists every one of them.
    long = not portrait and sum(p["to"].startswith("SP-") for p in works["pipes"]) > 4
    top = draw_go_eng_panel_table(
        c, side_x, top - 8, side_w, section_title="แนวท่อนอกบ้าน",
        headers=("รหัส", "จาก > ถึง", "DN", "ยาว (ม.)", "ลาด"),
        rows=[(p["id"], f"{p['from']} > {p['to']}", p["diameter_mm"], f"{p['length_m']:.3f}", p["slope"] or "–")
              for p in works["pipes"] if not (long and p["to"].startswith("SP-"))],
        col_ratios=(36, 90, 30, 44, 40), right_align_cols={2, 3}, font_size=TEXT, typo=typo, min_y=side_y,
        require_complete=True)
    top = draw_go_eng_panel_table(
        c, side_x, top - 8, side_w, section_title="รวมแยกระบบ ราคาดูงบทั้งหลัง",
        headers=("ระบบ", "วัสดุ", "DN", "แนว", "ยาว (ม.)"),
        rows=[(SYSTEMS[system], material, dn, count, f"{length:.3f}")
              for system, material, dn, count, length in site_quantities(works)],
        col_ratios=(46, 74, 34, 34, 52), right_align_cols={2, 3, 4}, font_size=TEXT, typo=typo, min_y=side_y,
        require_complete=True)
    # Earlier snapshots only measured cover after the tank. Do not mutate their register.
    for seg, _ in links:
        if not seg.fixture_id and seg.elevations_m and None not in seg.elevations_m:
            radius = seg.diameter_mm / 2000
            if (seg.source_ref.get("route_design") or {}).get("pipe_dimension_profile"):
                from app.services.calculators.pipe_dimensions import pipe_size
                radius = pipe_size(seg.material, seg.diameter_mm).outside_mm / 2000
            cover = -max(seg.elevations_m) - radius
            recorded = works.get("shallowest_drain_cover_m")
            if recorded is not None and cover < recorded:
                works = {**works, "shallowest_drain_cover_m": cover}
    _draw_notes(c, works, side_x, top - 22, side_w, side_y)
    return scale


def _draw_lot(c: pdf_canvas.Canvas, geometry: dict[str, Any], rows: list[dict[str, Any]], lot: list[Any], at: Any) -> None:
    c.setStrokeColor(HexColor("#A0A6AD"))
    c.setLineWidth(1.4)
    ground = min(geometry["floors"], key=lambda floor: floor["floor_number"])["id"]
    for wall in geometry.get("walls") or []:
        if wall["floor_id"] == ground:
            c.line(*at(float(wall["start_x_m"]), float(wall["start_y_m"])),
                   *at(float(wall["end_x_m"]), float(wall["end_y_m"])))
    for index, row in enumerate(rows):
        front = bool((row.get("properties") or {}).get("is_road_frontage"))
        a, b = at(*lot[index]), at(*lot[(index + 1) % len(lot)])
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(2.2 if front else 0.9)
        c.setDash([] if front else [10, 3, 2, 3])
        c.line(*a, *b)
        if front:
            c.setFont(get_pdf_font_name(bold=True), TEXT)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 14, "ด้านติดถนน")
    c.setDash()


def _half(node: dict[str, Any], unit: float) -> float:
    """Half of the drawn symbol, at true size for bodies that have one."""
    return float(node.get("diameter_m") or node.get("side_m") or 0.0) * unit / 2 or 4.0


def _arrow(c: pdf_canvas.Canvas, a: tuple[float, float], b: tuple[float, float]) -> None:
    run = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / run, (b[1] - a[1]) / run
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    path = c.beginPath()
    path.moveTo(mx + 7 * ux, my + 7 * uy)
    path.lineTo(mx - 3 * uy, my + 3 * ux)
    path.lineTo(mx + 3 * uy, my - 3 * ux)
    path.close()
    c.drawPath(path, fill=1, stroke=0)


def _draw_pipes(sheet: Any, c: pdf_canvas.Canvas, works: dict[str, Any], at: Any, labels: _Labels) -> None:
    """Draw every run with its flow. The table names the short runs beside the tank and the pump."""
    named = []
    for pipe in works["pipes"]:
        colour = sheet._system_color(pipe["system"])
        c.setStrokeColor(colour)
        c.setFillColor(colour)
        c.setLineWidth(2.4 if pipe["system"] == "drain" else 1.8)
        drawn = [(at(*a[:2]), at(*b[:2])) for a, b in pairwise(pipe["points"])]
        for a, b in drawn:
            c.line(*a, *b)
        a, b = max(drawn, key=lambda leg: math.dist(*leg))
        if math.dist(a, b) >= 50:
            _arrow(c, a, b)
            middle = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            labels.hold(*middle, 6)
            named.append((*middle, pipe["id"]))
    for x, y, text in named:
        labels.put(x, y, text, 6)


def _draw_nodes(sheet: Any, c: pdf_canvas.Canvas, nodes: list[dict[str, Any]], at: Any, unit: float, labels: _Labels) -> None:
    for node in nodes:
        x, y = at(node["x_m"], node["y_m"])
        half = _half(node, unit)
        labels.hold(x, y, half)
        c.setStrokeColor(sheet._system_color(node["system"]))
        c.setFillColor(white)
        c.setLineWidth(1.4)
        if node.get("side_m") or node["kind"] in {"grease_trap", "water_meter"}:
            c.rect(x - half, y - half, 2 * half, 2 * half, fill=1, stroke=1)
        else:
            c.circle(x, y, half, fill=1, stroke=1)


def draw_site_system_views(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, works: dict[str, Any],
    segments: list[Any], header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> None:
    """Show the house pipes and the site pipes together from two sides, with the same codes."""
    geometry = input_data.spec_json.get("architecture_geometry") or {}
    rows = sorted(geometry["ancillary_geometry"]["site_boundary_vertices"], key=lambda row: row["vertex_order"])
    lot = [(float(row["x_m"]), float(row["y_m"]), 0.0) for row in rows]
    levels = {floor["id"]: float(floor["level_z_m"]) for floor in geometry["floors"]}
    walls = [((float(r["start_x_m"]), float(r["start_y_m"]), levels[r["floor_id"]]),
              (float(r["end_x_m"]), float(r["end_y_m"]), levels[r["floor_id"]])) for r in geometry.get("walls") or []]
    axes = [(s.system_class, [(x, y, z) for (x, y), z in zip(s.points, s.elevations_m, strict=True)]) for s in segments]
    (x, y, width, height), _, _ = sheet._begin_sheet(
        c, w, h, input_data, header, title="WHOLE PIPE SYSTEM VIEWS", sheet_code=f"SN-{sheet_number:02d}",
        is_prelim=is_prelim, show_side_panel=False, scale_text="NTS")
    stacked = height > width
    cell_w, cell_h = (width, (height - 38) / 2) if stacked else ((width - 8) / 2, height - 30)
    for index, turn in enumerate((-35.0, 145.0)):
        cx, cy = (x, y + 30 + (1 - index) * (cell_h + 8)) if stacked else (x + index * (cell_w + 8), y + 30)
        cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))

        def flat(p: Any, cos: float = cos, sin: float = sin) -> tuple[float, float]:
            return p[0] * cos - p[1] * sin, 0.45 * (p[0] * sin + p[1] * cos) + 0.85 * p[2]

        seen = [flat(p) for p in lot] + [flat(p) for _, axis in axes for p in axis] + [
            flat(p) for pipe in works["pipes"] for p in pipe["points"]]
        u0, u1 = min(p[0] for p in seen), max(p[0] for p in seen)
        v0, v1 = min(p[1] for p in seen), max(p[1] for p in seen)
        unit = min((cell_w - 70) / (u1 - u0), (cell_h - 74) / (v1 - v0))
        dx = cx + (cell_w - (u1 - u0) * unit) / 2 - u0 * unit
        dy = cy + (cell_h - 22 - (v1 - v0) * unit) / 2 - v0 * unit

        def at(p: Any, flat: Any = flat, unit: float = unit, dx: float = dx, dy: float = dy) -> tuple[float, float]:
            u, v = flat(p)
            return dx + u * unit, dy + v * unit

        c.saveState()
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.8)
        c.rect(cx, cy, cell_w, cell_h, fill=0, stroke=1)
        c.setFillColor(ACCENT_NAVY)
        c.setFont(get_pdf_font_name(bold=True), 12.0)
        c.drawString(cx + 8, cy + cell_h - 16, f"มุม {index + 1:02d} ระบบท่อในบ้านและนอกบ้าน ไม่เข้ามาตราส่วน")
        for a, b in pairwise([*lot, lot[0]]):
            c.setStrokeColor(HexColor("#6B7280"))
            c.line(*at(a), *at(b))
        c.setStrokeColor(HexColor("#C5CAD1"))
        c.setLineWidth(0.7)
        for a, b in walls:
            c.line(*at(a), *at(b))
        for system, axis in (*axes, *((pipe["system"], pipe["points"]) for pipe in works["pipes"])):
            c.setStrokeColor(sheet._system_color(system))
            c.setLineWidth(1.5)
            for a, b in pairwise(axis):
                c.line(*at(a), *at(b))
        labels = _Labels(c, (cx + 3, cy + 3, cx + cell_w - 3, cy + cell_h - 22))
        points = [(at((n["x_m"], n["y_m"], n["level_m"])), n) for n in works["nodes"]
                  if n["kind"] != "cleanout" and n["system"] != "storm"]
        for (px, py), node in points:
            c.setStrokeColor(sheet._system_color(node["system"]))
            c.setFillColor(white)
            c.circle(px, py, 3.2, fill=1, stroke=1)
            labels.hold(px, py, 3.2)
        for (px, py), node in points:
            labels.put(px, py, node["id"], 3.2)
        c.restoreState()
    cursor = x + 4
    c.setFont(get_pdf_font_name(), TEXT)
    legend = [("supply", "น้ำดี"), ("drain", "น้ำทิ้ง"), ("soil", "น้ำโสโครก"), ("vent", "ท่ออากาศ")]
    if any(pipe["system"] == "storm" for pipe in works["pipes"]):
        legend.append(("storm", "น้ำฝน"))
    for system, name in legend:
        c.setStrokeColor(sheet._system_color(system))
        c.setLineWidth(2.4)
        c.line(cursor, y + 12, cursor + 26, y + 12)
        c.setFillColor(INK_PRIMARY)
        c.drawString(cursor + 31, y + 8, name)
        cursor += 104 if len(legend) < 5 else 84
    grease = grease_coordination(works)
    if grease:
        note = "ดักไขมัน · HOLD · ตรวจรหัสซิงก์"
        if "connections" in grease:
            note = (f"{len(grease['connections'])} ซิงก์ · สมมติต่อจุด "
                    f"{grease['assumed_l_per_sink']:g} L / DU {grease['drainage_unit_lps']:g} L/s "
                    f"= {grease['volume_equivalent_s']:g} s · เทียบปริมาตรเท่านั้น · HOLD")
        if c.stringWidth(note, get_pdf_font_name(), TEXT) <= x + width - cursor - 4:
            c.drawString(cursor, y + 8, note)
        else:
            c.drawString(cursor, y + 8, "ดักไขมัน HOLD · ดู BOQ-SAN")


def draw_site_profiles(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, works: dict[str, Any],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> None:
    """Unfold the tank, pump and entry pipes, and the drains from the treatment tank to the road."""
    (x, y, width, height), _, _ = sheet._begin_sheet(
        c, w, h, input_data, header, title="SITE PIPE PROFILES", sheet_code=f"SN-{sheet_number:02d}",
        is_prelim=is_prelim, show_side_panel=False)
    places = {node["id"]: node for node in works["nodes"]}
    pipes = {pipe["id"]: pipe for pipe in works["pipes"]}
    floor = min(float(f["level_z_m"]) for f in input_data.spec_json["architecture_geometry"]["floors"])
    if "SW-04" in pipes and "ST-01" in places:
        share = height * 0.57
        _water_profile(sheet, c, works, places, pipes, floor, (x, y + height - share + 4, width, share - 4))
        _drain_profile(sheet, c, works, places, (x, y + 34, width, height - share - 38))
        _treatment_lines(c, works, x + 4, y + 22)
    elif "SW-04" in pipes:
        _water_profile(sheet, c, works, places, pipes, floor, (x, y, width, height))
    else:
        _drain_profile(sheet, c, works, places, (x, y + 34, width, height - 34))
        _treatment_lines(c, works, x + 4, y + 22)


def treatment_lines(works: dict[str, Any]) -> tuple[str, str]:
    """Sizing basis and access of the treatment tank. The product still decides its real body."""
    row = works["treatment"]
    needed = "–" if row["needed_l"] is None else f"{float(row['needed_l']):g}"
    body = f"เผื่อที่ตาม {row['body_model']} · " if row.get("body_model") else ""
    check = treatment_coordination(works)
    level = "ระดับหลังถังและฝารอตรวจ"
    if check and "top_m" in check:
        level = (f"หลังถัง {check['top_m']:+.3f} ม. · ฝาร่าง {check['lid_m']:+.3f} ม. "
                 f"({check['lid_above_datum_mm']:+d} มม. จากดินสมมติ)")
    known = "ปากท่อและฐาน" if any(p["id"] == "SV-01" for p in works["pipes"]) else "ปากท่อ ฐานและท่ออากาศ"
    basis = "ตามประกาศ" if row.get("legal_governs") else "คำนวณ"
    return (
        f"ST-01 ผู้ใช้ {row['occupants'] or '–'} คน · {basis} {needed} ลิตร · ในแบบ {row['litres']:g} ลิตร "
        f"· {body}รุ่น {known}รอผู้ผลิต",
        f"{level} · ห่างบ้าน {row['house_gap_m']:.2f} ม. · ห่างเขต {row['boundary_gap_m']:.2f} ม. "
        "· HOLD ตรวจระดับจริง น้ำขัง ทางเปิดฝาและสูบตะกอน",
    )


def _coordination_notes(works: dict[str, Any]) -> list[str]:
    notes = []
    treatment = treatment_coordination(works)
    if treatment and "reason" in treatment:
        notes.append(f"ST-01 HOLD · {treatment['reason']}")
    elif treatment:
        notes.append(f"ST-01 HOLD · ดินสมมติ {treatment['datum_m']:+.3f} ม. "
                     f"· ฝาลบหลังถัง {treatment['lid_above_top_mm']:+d} มม. · ยังไม่ทราบระยะพ้นน้ำท่วม")
        notes.append("ใช้หมุดเดียวกันสำรวจระดับดินสำเร็จ ระดับฝาจริงและน้ำขัง ตรวจทางเข้าซ่อมและสูบตะกอน")
        delta = treatment["volume_delta_l"]
        if delta is not None:
            notes.append(f"ถังในแบบลบปริมาตรที่คำนวณ {delta:+g} ลิตร · "
                         + ("ต่ำกว่าค่าคำนวณ ต้องทวนขนาด" if delta < 0 else "รอยืนยันความจุใช้งานจริง"))
        if treatment["different_body_volume"]:
            notes.append("HOLD · ความจุถังเทียบต่างจากแบบ ใช้เพื่อเผื่อพื้นที่เท่านั้น ห้ามแทนปริมาตรหรือยอดใน BOQ")
    grease = grease_coordination(works)
    if grease and "reason" in grease:
        notes.append(f"ดักไขมัน HOLD · {grease['reason']}")
    elif grease:
        notes.append(f"ดักไขมัน HOLD · {len(grease['connections'])} จุด จุดละ 1 ถัง "
                     f"· สมมติจาก {grease['basis']}")
        for mark, sink in grease["connections"]:
            notes.append(f"{mark} ซิงก์ {sink} · {grease['assumed_l_per_sink']:g} ลิตร "
                         f"÷ DU {grease['drainage_unit_lps']:g} ลิตร/วินาที = {grease['volume_equivalent_s']:g} วินาที")
        if (need := grease["guidance_l"]) is not None:
            total = grease["assumed_l_per_sink"] * len(grease["connections"])
            usual = grease["household_l"]
            notes.append(f"ขนาดใต้ซิงก์ที่ร้านแนะนำสำหรับบ้าน {grease['occupants']:g} คน ไม่น้อยกว่า {usual:g} ลิตร "
                         f"· ในแบบ {total:g} ลิตร {'ครบ' if total >= usual else 'ไม่พอ'}")
            notes.append(f"เกณฑ์กรมควบคุมมลพิษ 2537 ผู้อยู่ {grease['occupants']:g} คน ต้องการถังดักไขมัน {need:g} ลิตร "
                         f"· ในแบบรวม {total:g} ลิตร"
                         + (" ต่ำกว่าเกณฑ์นี้ ถ้าท้องถิ่นบังคับใช้ ต้องเพิ่มถังนอกบ้าน" if total < need else ""))
        notes.append("DU เป็นหน่วยน้ำทิ้งในแบบ เวลาที่เทียบเป็นเพียงปริมาตรหารด้วย DU ห้ามใช้เป็นเวลากักหรือเลือกขนาด")
        notes.append("รอวัดอัตราไหลจริง ปริมาตรใช้งาน พื้นที่ใต้ซิงก์และทางล้างถัง ตรวจรุ่นและรอบล้างกับผู้ผลิต")
    return notes


def _treatment_lines(c: pdf_canvas.Canvas, works: dict[str, Any], x: float, y: float) -> None:
    c.setFillColor(INK_PRIMARY)
    c.setFont(get_pdf_font_name(), TEXT)
    for index, line in enumerate(treatment_lines(works)):
        c.drawString(x, y - 14 * index, line)


def _profile_frame(
    c: pdf_canvas.Canvas, box: tuple[float, float, float, float], title: str,
    span: tuple[float, float, float, float], scales: tuple[tuple[int, int], ...],
) -> tuple[Callable[[float, float], tuple[float, float]], _Labels]:
    """Return the transform of the first pair of horizontal and vertical scales that fits."""
    x, y, width, height = box
    s0, z0, s1, z1 = span
    for across, up in scales:
        kx, ky = MM_PER_M * mm / across, MM_PER_M * mm / up
        if (s1 - s0) * kx <= width - 110 and (z1 - z0) * ky <= height - 66:
            break
    else:
        raise ValueError(f"PIPE-LAYOUT profile does not fit: {title}")
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.8)
    c.rect(x, y, width, height, fill=0, stroke=1)
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(bold=True), 12.0)
    c.drawString(x + 8, y + height - 16, f"{title} · แนวนอน 1:{across} แนวตั้ง 1:{up}")
    left = x + 70 + (width - 110 - (s1 - s0) * kx) / 2
    low = y + 18 + (height - 66 - (z1 - z0) * ky) / 2

    def at(station: float, z: float) -> tuple[float, float]:
        return left + (station - s0) * kx, low + (z - z0) * ky

    return at, _Labels(c, (x + 3, y + 3, x + width - 3, y + height - 24))


def _datum(c: pdf_canvas.Canvas, at: Any, labels: _Labels, s0: float, s1: float, z: float, text: str) -> None:
    a, b = at(s0, z), at(s1, z)
    c.setStrokeColor(HexColor("#8A6D3B"))
    c.setLineWidth(0.9)
    c.setDash(8, 3)
    c.line(*a, *b)
    c.setDash()
    labels.put(a[0], a[1], text, 1.0)


def _unfold(points: list[Any], start: float = 0.0) -> list[tuple[float, float]]:
    path = [(start, points[0][2])]
    for a, b in pairwise(points):
        start += math.dist(a[:2], b[:2])
        path.append((start, b[2]))
    return path


def _on_profile(points: list[Any], profile: list[tuple[float, float]], node: dict[str, Any]) -> tuple[float, float]:
    """Unfolded place of a tee on the pipe that carries it."""
    tee = node["x_m"], node["y_m"], node["level_m"]
    legs = zip(pairwise(points), pairwise(profile), strict=True)
    (a, b), (p, q) = min(legs, key=lambda leg: math.dist(leg[0][0], tee) + math.dist(tee, leg[0][1]) - math.dist(*leg[0]))
    part = math.dist(a, tee) / math.dist(a, b)
    return p[0] + (q[0] - p[0]) * part, p[1] + (q[1] - p[1]) * part


def _water_profile(
    sheet: Any, c: pdf_canvas.Canvas, works: dict[str, Any], places: dict[str, Any], pipes: dict[str, Any],
    floor: float, box: tuple[float, float, float, float],
) -> None:
    tank = places["WT-01"]
    radius = tank["diameter_m"] / 2
    # Station 0 is the tank centre. The incoming pipe stands on its left and the pump on its right.
    inlet = [(-radius - 0.75, pipes["SW-02"]["points"][-3][2]), (-radius - 0.15, pipes["SW-02"]["points"][-3][2]),
             (-radius - 0.15, pipes["SW-02"]["points"][-2][2]), (-radius, pipes["SW-02"]["points"][-1][2])]
    suction = _unfold(pipes["SW-03"]["points"], radius)
    feed = _unfold(pipes["SW-04"]["points"], suction[-1][0])
    top = max(z for _, z in feed)
    span = inlet[0][0], min(-0.6, inlet[0][1] - 0.15), feed[-1][0] + 0.3, max(top, tank["top_m"]) + 0.25
    c.saveState()
    at, labels = _profile_frame(c, box, "คลี่แนวถังน้ำ ปั๊ม และทางเข้าบ้าน", span,
                                ((20, 20), (25, 25), (30, 30), (40, 40), (50, 50), (75, 75), (100, 100)))
    c.setFillColor(white)
    c.setStrokeColor(sheet._system_color("supply"))
    c.setLineWidth(1.4)
    a, b = at(-radius, tank["bottom_m"]), at(radius, tank["top_m"])
    c.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], fill=1, stroke=1)
    c.setLineWidth(2.0)
    for path in (inlet, suction, feed):
        for p, q in pairwise(path):
            c.line(*at(*p), *at(*q))
            labels.hold((at(*p)[0] + at(*q)[0]) / 2, (at(*p)[1] + at(*q)[1]) / 2, 4)
    pump_s = suction[-1][0]
    a, b = at(pump_s - 0.12, floor), at(pump_s + 0.12, places["PU-01"]["level_out_m"])
    c.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], fill=1, stroke=1)
    _datum(c, at, labels, span[0], span[2], 0.0, "ดิน ±0.000")
    if floor:
        _datum(c, at, labels, span[0], span[2], floor, f"พื้นชั้นล่าง {floor:+.3f}")
    rise = max(pairwise(feed), key=lambda leg: abs(leg[1][1] - leg[0][1]))
    marks = [
        (inlet[0], f"SW-02 DN{pipes['SW-02']['diameter_mm']} {inlet[0][1]:+.3f}"),
        ((inlet[1][0], (inlet[1][1] + inlet[2][1]) / 2), "V-02 และลูกลอย"),
        ((0.0, tank["top_m"]), f"WT-01 หลังถัง {tank['top_m']:+.3f}"),
        (((suction[0][0] + suction[1][0]) / 2, suction[0][1]), f"V-03 SW-03 {suction[0][1]:+.3f}"),
        ((pump_s, places["PU-01"]["level_out_m"]), f"PU-01 ปากออก {feed[0][1]:+.3f}"),
        ((rise[0][0], rise[0][1] + (rise[1][1] - rise[0][1]) * 0.25), "V-04 CV-01"),
        ((rise[0][0], rise[0][1] + (rise[1][1] - rise[0][1]) * 0.6), f"SW-04 DN{pipes['SW-04']['diameter_mm']}"),
        (feed[-1], f"IN-01 {feed[-1][1]:+.3f}"),
    ]
    if "SW-05" in pipes:
        tee = _on_profile(pipes["SW-04"]["points"], feed, places["BP-02"])
        # The valve and the check valve of the pump stand before the bypass tee.
        before = [p for p in feed if p[0] <= tee[0] and p != tee and (p[0] < tee[0] or p[1] < tee[1])][-1]
        marks[5] = ((before[0] + tee[0]) / 2, (before[1] + tee[1]) / 2), "V-04 CV-01"
        marks.append((tee, f"BP-02 SW-05 V-05 CV-02 {places['BP-02']['level_m']:+.3f}"))
    for sleeve in works.get("sleeves") or []:
        # A sleeve sits on a level leg. Find its station on the unfolded axis.
        for (a3, b3), (p, q) in zip(pairwise(pipes["SW-04"]["points"]), pairwise(feed), strict=True):
            run = math.dist(a3[:2], b3[:2])
            part = math.dist(a3[:2], (sleeve["x_m"], sleeve["y_m"]))
            rest = math.dist(b3[:2], (sleeve["x_m"], sleeve["y_m"]))
            if run > 1e-6 and abs(part + rest - run) < 1e-3 and abs(a3[2] - sleeve["level_m"]) < 1e-3:
                station = p[0] + part
                low, high = at(station - sleeve["wall_m"] / 2, p[1] - 0.12), at(station + sleeve["wall_m"] / 2, p[1] + 0.12)
                c.setStrokeColor(INK_PRIMARY)
                c.setLineWidth(0.8)
                c.rect(low[0], low[1], high[0] - low[0], high[1] - low[1], fill=0, stroke=1)
                marks.append(((station, p[1] + 0.12), f"{sleeve['id']} ผ่านผนัง {sleeve['level_m']:+.3f}"))
                break
    for point, text in marks:
        labels.put(*at(*point), text, 3.0)
    c.restoreState()


def _drain_profile(
    sheet: Any, c: pdf_canvas.Canvas, works: dict[str, Any], places: dict[str, Any],
    box: tuple[float, float, float, float],
) -> None:
    tank = places["ST-01"]
    drains = [pipe for pipe in works["pipes"] if pipe["system"] == "drain"]
    body = tank["diameter_m"]
    path = [(0.0, drains[0]["points"][0][2])]
    for pipe in drains:
        path += _unfold(pipe["points"], path[-1][0])[1:]
    pits = [n for n in works["nodes"] if n["kind"] == "soakaway_pit"]
    lowest = min(tank["bottom_m"], path[-1][1], *(n["bottom_m"] for n in pits))
    span = (-body - 0.8, lowest - 0.1, path[-1][0] + (pits[0]["diameter_m"] / 2 if pits else 0.0),
            max(0.0, tank["top_m"]) + 0.5)
    c.saveState()
    at, labels = _profile_frame(c, box, "คลี่แนวระบายจากถังบำบัดถึง" + ("บ่อซึม" if pits else "ด้านติดถนน"), span,
                                ((100, 20), (100, 25), (100, 40), (150, 25), (150, 40), (200, 50), (250, 50), (300, 50), (400, 50)))
    c.setFillColor(white)
    c.setStrokeColor(sheet._system_color("drain"))
    c.setLineWidth(1.4)
    a, b = at(-body, tank["bottom_m"]), at(0.0, tank["top_m"])
    c.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], fill=1, stroke=1)
    lid = works["treatment"]["lid_m"]
    a, b = at(-body / 2 - 0.3, tank["top_m"]), at(-body / 2 + 0.3, lid)
    c.rect(a[0], a[1], b[0] - a[0], b[1] - a[1], fill=1, stroke=1)
    vent = at(-body * 0.15, max(0.0, tank["top_m"]) + 0.35)
    c.line(*at(-body * 0.15, tank["top_m"]), *vent)
    for pipe, (station, _) in zip(drains, path[1:], strict=True):
        node = places[pipe["to"]]
        if node.get("side_m"):
            half = node["side_m"] / 2
            low, high = at(station - half, node["level_m"] - 0.1), at(station + half, 0.0)
            c.rect(low[0], low[1], high[0] - low[0], high[1] - low[1], fill=1, stroke=1)
        elif node["kind"] == "soakaway_pit":
            half = node["diameter_m"] / 2
            low, high = at(station - half, node["bottom_m"]), at(station + half, node["top_m"])
            c.setDash(4, 2)
            c.rect(low[0], low[1], high[0] - low[0], high[1] - low[1], fill=1, stroke=1)
            c.setDash()
    c.setLineWidth(2.2)
    c.line(*at(-body - 0.8, tank["level_m"]), *at(-body, tank["level_m"]))
    for p, q in pairwise(path):
        c.line(*at(*p), *at(*q))
        middle = (at(*p)[0] + at(*q)[0]) / 2, (at(*p)[1] + at(*q)[1]) / 2
        labels.hold(*middle, 5)
    _datum(c, at, labels, span[0], span[2], 0.0, "ดิน ±0.000")
    labels.put(*at(-body, tank["level_m"]), f"เข้า {tank['level_m']:+.3f}", 3.0)
    labels.put(*at(-body / 2, tank["bottom_m"]), f"ST-01 ก้น {tank['bottom_m']:+.3f}", 3.0)
    labels.put(*at(*path[0]), f"ออก {path[0][1]:+.3f}", 3.0)
    labels.put(*b, f"ฝา {lid:+.3f}", 3.0)
    end = places.get("VT-01")
    labels.put(*vent, f"SV-01 ปลาย VT-01 {end['level_m']:+.3f}" if end else "ท่ออากาศ รอปลายจริง", 3.0)
    for pipe, (p, q) in zip(drains, pairwise(path), strict=True):
        labels.put(*at(*q), f"{pipe['to']} {q[1]:+.3f}", 4.0)
        labels.put(*at((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), f"{pipe['id']} {pipe['length_m']:.2f} ม.", 5.0)
    c.restoreState()


def _draw_notes(c: pdf_canvas.Canvas, works: dict[str, Any], x: float, y: float, width: float, bottom: float) -> None:
    lines = [f"ระดับอ้างอิงดิน ±0.000 สมมติ · ฝังท่อประปา {works['assumptions']['incoming_axis_below_ground_m']:.2f} ม."]
    if works.get("shallowest_drain_cover_m") is not None:
        lines.append(f"ดินคลุมท่อระบายช่วงตื้นสุด {works['shallowest_drain_cover_m']:.3f} ม. ต้องตรวจ")
    for node in works["nodes"]:
        if node["kind"] == "house_entry":
            lines.append(f"{node['id']} {node['name']}")
    if works.get("valves"):
        lines.append("ฐานถังน้ำและปั๊มสมมติเท่าระดับพื้นชั้นล่าง")
        if "parts" not in works:
            lines.append(" · ".join(works["valves"]))
    if works.get("head_with_site_feed_m") is not None:
        lines.append(f"เฮดรวมท่อจากถังถึงบ้าน {works['head_with_site_feed_m']:.3f} ม. "
                     f"{'ไม่เกิน' if works['meets_design_head'] else 'เกิน'}ค่าออกแบบ {works['design_head_m']:g} ม.")
    lines += [f"ยังไม่ได้ร่าง{MISSING[key]}: {reason}" for key, reason in sorted(works["missing"].items())]
    lines += (["งานที่รอ วาล์ว ช่องล้าง และจุดดักกลิ่น ดูแผ่น SITE PARTS AND CLEANOUTS"] if "parts" in works
              else [f"รอ: {hold}" for hold in works["holds"]])
    font = get_pdf_font_name()
    wrapped = [part for line in lines for part in simpleSplit(line, font, TEXT, width)]
    if y - 15 - 13 * len(wrapped) < bottom:
        raise ValueError("PIPE-LAYOUT site notes do not fit beside the plan")
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(bold=True), 13.0)
    c.drawString(x, y, "ข้อสมมติและงานที่รอ")
    c.setFillColor(INK_PRIMARY)
    c.setFont(font, TEXT)
    for index, line in enumerate(wrapped, 1):
        c.drawString(x, y - 2 - 13 * index, line)


def site_works_sheet(book: Any, works: dict[str, Any]) -> None:
    """List levels and lengths outside the house. Nothing here enters a price."""
    page = book.create_sheet("ระบบนอกบ้านรอตรวจ")
    bold, wrap = Font(name="Sarabun", bold=True), Alignment(wrap_text=True, vertical="center")

    def line(values: tuple[Any, ...], *, title: bool = False) -> None:
        page.append(values)
        for cell in page[page.max_row]:
            cell.alignment = wrap
            if title:
                cell.font = bold
            if isinstance(cell.value, float):
                cell.number_format = "0.000"

    line(("แนวท่อนอกบ้านเบื้องต้น ราคาดูงบทั้งหลัง ห้ามใช้สั่งซื้อหรือก่อสร้าง",), title=True)
    line(("รายการท่อ", "ระบบ", "จาก", "ถึง", "วัสดุ", "DN (มม.)", "ยาวแนวแกน (ม.)", "ความลาด"), title=True)
    for pipe in works["pipes"]:
        line((pipe["id"], SYSTEMS[pipe["system"]], pipe["from"], pipe["to"], pipe["material"] or "รอเลือกวัสดุ",
              pipe["diameter_mm"], float(pipe["length_m"]), pipe["slope"] or "–"))
    line(())
    line(("รวม", "ระบบ", "วัสดุ", "DN (มม.)", "จำนวนแนว", "ยาวแนวแกน (ม.)"), title=True)
    for system, material, dn, count, length in site_quantities(works):
        line(("XYZ", SYSTEMS[system], material, dn, count, length))
    line(())
    line(("จุดต่อ", "ระบบ", "รายการ", "X (ม.)", "Y (ม.)", "ระดับเข้า (ม.)", "ระดับออก (ม.)"), title=True)
    for node in works["nodes"]:
        out = node.get("level_out_m")
        line((node["id"], SYSTEMS[node["system"]], node["name"], float(node["x_m"]), float(node["y_m"]),
              float(node["level_m"]), "–" if out is None else float(out)))
    line(())
    line(("งานที่รอ",), title=True)
    for text in (*(treatment_lines(works) if works.get("treatment") else ()), *_coordination_notes(works),
                 *(works.get("valves") or ()),
                 *(f"ยังไม่ได้ร่าง{MISSING[k]}: {v}" for k, v in sorted(works["missing"].items())),
                 *works["holds"], *storm_lines(works),
                 *(("ราคาท่อและบ่อน้ำฝนนอกบ้านยังไม่รวมในงบ",) if (works.get("storm") or {}).get("lines") else ())):
        line((text,))
        page.merge_cells(start_row=page.max_row, end_row=page.max_row, start_column=1, end_column=8)
        page.row_dimensions[page.max_row].height = 36
    page.merge_cells("A1:H1")
    for column, width in zip("ABCDEFGH", (12, 14, 26, 14, 18, 18, 18, 14), strict=True):
        page.column_dimensions[column].width = width
    page.freeze_panes = "A3"
