"""Rain drainage sheet of PIPE-LAYOUT. It reads the works frozen in the Run and never moves a pipe."""
from __future__ import annotations

from typing import Any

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
from app.services.generators.site_works_sheet import TEXT, _draw_lot, _draw_nodes, _draw_pipes, _half, _Labels, _level
from app.services.site_storm_drainage import SYSTEM, storm_lines


def has_storm_sheet(works: dict[str, Any] | None) -> bool:
    return bool(((works or {}).get("storm") or {}).get("lines"))


def draw_storm_sheet(
    sheet: Any, c: pdf_canvas.Canvas, w: float, h: float, input_data: GeneratorInput, works: dict[str, Any],
    header: dict[str, str], is_prelim: bool, *, sheet_number: int,
) -> int:
    """Plan of the rain lines with the level at every pit and chamber, their basis and the open decisions."""
    geometry = input_data.spec_json.get("architecture_geometry") or {}
    rows = sorted((geometry.get("ancillary_geometry") or {}).get("site_boundary_vertices") or [],
                  key=lambda row: row["vertex_order"])
    lot = [(float(row["x_m"]), float(row["y_m"])) for row in rows]
    x0, x1 = min(p[0] for p in lot), max(p[0] for p in lot)
    y0, y1 = min(p[1] for p in lot), max(p[1] for p in lot)
    portrait = h > w
    status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
    ratio = 0.54
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(
        "A3", "portrait" if portrait else "landscape", plan_width_ratio=ratio)
    scale = select_plan_drawing_scale(
        (0.0, 0.0, (x1 - x0) * MM_PER_M, (y1 - y0) * MM_PER_M),
        viewport_width_mm=plan_w - 16 / mm, viewport_height_mm=plan_h - 90 / mm)
    (x, y, width, height), (side_x, side_y, side_w, side_h), typo = draw_go_eng_hybrid_sheet_chrome(
        c, w, h, project_name=input_data.project_name, project_code=input_data.project_code,
        drawing_title_th="ผังระบายน้ำฝนนอกบ้าน", drawing_title_en="SITE STORM DRAINAGE",
        scale_text=f"1:{scale}", sheet_no=f"SN-{sheet_number:02d}", sheet_tag="A3P" if portrait else "A3L",
        status_text=status, short_ref=short_audit_ref(header["audit_tag"]), plan_width_ratio=ratio,
        show_side_panel=True)
    sheet._draw_panel_frame(c, x, y, width, height, "Site plan - storm drainage", scale)
    unit = MM_PER_M * mm / scale
    left = x + (width - (x1 - x0) * unit) / 2
    low = y + 50 + (height - 90 - (y1 - y0) * unit) / 2

    def at(px: float, py: float) -> tuple[float, float]:
        return left + (px - x0) * unit, low + (py - y0) * unit

    nodes = [node for node in works["nodes"] if node["system"] == SYSTEM]
    pipes = [pipe for pipe in works["pipes"] if pipe["system"] == SYSTEM]
    # A pit of the roof draft has the plan size of the new chambers.
    size = next((node["side_m"] for node in nodes if node.get("side_m")), None)
    drawn = [{**node, "side_m": size} if node["kind"] == "rain_inlet" and size else node for node in nodes]
    c.saveState()
    _draw_lot(c, geometry, rows, lot, at)
    labels = _Labels(c, (x + 4, y + 34, x + width - 4, y + height - 28))
    labels.hold(x + width - 22, y + height - 52, 22)
    labels.hold(x + width / 2, low - 10, 34)
    _draw_nodes(sheet, c, drawn, at, unit, labels)
    _draw_pipes(sheet, c, {**works, "pipes": pipes}, at, labels)
    for node in drawn:
        labels.put(*at(node["x_m"], node["y_m"]), node["id"], _half(node, unit))
    c.restoreState()
    sheet._draw_scale_bar(c, x + 12, y + 20, scale)
    sheet._draw_north_arrow(c, x + width - 22, y + height - 62, 14)

    top = draw_go_eng_panel_table(
        c, side_x, side_y + side_h - 4, side_w, section_title="ระดับแกนท่อ ค่าสมมติจากดิน ±0.000",
        headers=("รหัส", "ตำแหน่ง", "เข้า (ม.)", "ออก (ม.)"),
        rows=[(n["id"], "ปลายท่อ รอตัดสินใจจุดรับ" if n["kind"] == "storm_outfall" else n["name"],
               _level(n["level_m"]), _level(n.get("level_out_m"))) for n in nodes],
        col_ratios=(40, 122, 38, 40), right_align_cols={2, 3}, font_size=TEXT, typo=typo, min_y=side_y,
        require_complete=True)
    top = draw_go_eng_panel_table(
        c, side_x, top - 8, side_w, section_title="แนวท่อน้ำฝน",
        headers=("รหัส", "จาก > ถึง", "DN", "ยาว (ม.)", "ลาด"),
        rows=[(p["id"], f"{p['from']} > {p['to']}", p["diameter_mm"], f"{p['length_m']:.3f}", p["slope"] or "–")
              for p in pipes],
        col_ratios=(36, 90, 30, 44, 40), right_align_cols={2, 3}, font_size=TEXT, typo=typo, min_y=side_y,
        require_complete=True)
    font = get_pdf_font_name()
    lines = [*storm_lines(works), "ราคาท่อและบ่อน้ำฝนนอกบ้านยังไม่รวมในงบ"]
    wrapped = [part for line in lines for part in simpleSplit(line, font, TEXT, side_w)]
    if top - 37 - 13 * len(wrapped) < side_y:
        raise ValueError("PIPE-LAYOUT storm notes do not fit beside the plan")
    c.setFillColor(ACCENT_NAVY)
    c.setFont(get_pdf_font_name(bold=True), 13.0)
    c.drawString(side_x, top - 22, "ผลคำนวณ ข้อสมมติ และจุดที่ยังไม่ได้ตัดสินใจ")
    c.setFillColor(INK_PRIMARY)
    c.setFont(font, TEXT)
    for index, line in enumerate(wrapped, 1):
        c.drawString(side_x, top - 24 - 13 * index, line)
    return scale
