"""A7 sheet of the roof area reserved for solar panels."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.solar_reserve import VERSION, WALKWAY_M, reserve_plan
from app.services.generators.base import GeneratorInput
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.sanitary_route_model import SanitaryRouteModelError, build_sanitary_route_model

SCALES = (50, 75, 100, 125, 150, 200, 250)
PLAN_RATIO = 0.56
MARGIN_MM = 14.0
PANEL_FILL = Color(0.80, 0.87, 0.95)
FAINT = Color(0.55, 0.58, 0.62)
HEADERS = ("ผืน", "หันไปทาง", "ความชัน", "แผง", "วางได้", "มุมใกล้จุด 0 (X, Y ม.)")
RATIOS = (0.11, 0.25, 0.13, 0.10, 0.12, 0.29)


def _roofs(spec: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """House roofs only. A separate carport canopy carries no panels in the calculation either."""
    planes = ((spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}).get("roof_planes") or []
    return [(str(plane["id"]), solved) for plane in planes
            if (solved := (plane.get("properties") or {}).get("solved_geometry"))
            and not (plane.get("open_sided_canopy") or plane["properties"].get("open_sided_canopy"))]


def _vents(data: GeneratorInput) -> list[tuple[float, float]]:
    try:
        nodes = build_sanitary_route_model(data).nodes
    except SanitaryRouteModelError:
        return []
    return [(node.x_m, node.y_m) for node in nodes if node.node_type == "vent_to_roof"]


def solar_reserve(data: GeneratorInput) -> dict[str, Any] | None:
    """Return the panel plan of a Run that froze this drawing, else nothing."""
    solar = data.calc_results.get("solar") or {}
    if data.spec_json.get("solar_reserve_version") != VERSION or not solar.get("panel_count"):
        return None
    roofs = _roofs(data.spec_json)
    if not roofs:
        return None
    vents = _vents(data)
    return {**reserve_plan(roofs, solar, vents), "vents_xy_m": [list(vent) for vent in vents]}


def reserve_notes(plan: dict[str, Any], solar: dict[str, Any]) -> list[str]:
    long, short = plan["module_size_m"]
    notes = [
        "แผงติดตั้งในโครงการนี้ รายการและราคาอยู่ใน BOQ-ELEC" if plan["installed"] else
        "จองพื้นที่ไว้เท่านั้น ยังไม่ติดตั้ง ไม่มีแผง อินเวอร์เตอร์ และราคาใน BOQ",
        f"แผง {plan['panel_watt']:g} W ขนาดทั่วไป {long:.3f} × {short:.3f} ม. รวม {plan['module_area_m2']:.2f} ตร.ม. "
        "ยืนยันขนาดกับรุ่นที่เลือก",
        f"เว้นทางเดินซ่อม {WALKWAY_M:.2f} ม. จากขอบ สัน และตะเข้ และระหว่างทุก 2 แถว "
        "เป็นค่าร่าง ต้องตรวจกับมาตรฐานฉบับเต็ม",
        "ระยะตามแนวลาดเอียงย่อลงในผัง ความกว้างแผงในรูปจึงสั้นกว่าขนาดจริง",
    ]
    if plan["status"] != "FITS":
        notes.append(f"วางได้ {plan['placed']} จาก {plan['panel_count']} แผง "
                     "ต้องลดจำนวน เลือกแผงกำลังสูงขึ้น หรือหาพื้นที่เพิ่ม")
    if plan["split_strings"]:
        counts = " + ".join(str(value) for value in solar.get("string_panel_counts") or [])
        notes.append(f"สตริงที่คำนวณ ({counts} แผง) ต้องอยู่หลายผืนหลังคา ให้วิศวกรไฟฟ้าจัดสตริงและ MPPT ใหม่")
    if any(zone["azimuth_deg"] < 45 or zone["azimuth_deg"] >= 315 for zone in plan["zones"]):
        notes.append("มีแผงบนผืนที่หันไปทางเหนือ ผลิตไฟได้น้อยกว่าผืนอื่น พลังงานที่คำนวณยังไม่หักผลนี้")
    notes += ["ยังไม่ได้ตรวจเงาบัง", "ให้วิศวกรโครงสร้างตรวจน้ำหนักแผง แรงลม และจุดยึดก่อนติดตั้ง"]
    return notes


def draw_solar_reserve(
    c: pdf_canvas.Canvas, page_size: tuple[float, float], audit_tag: str, data: GeneratorInput,
) -> dict[str, Any] | None:
    """Add the reserve sheet and return its record for the document contract."""
    plan = solar_reserve(data)
    if plan is None:
        return None
    roofs = _roofs(data.spec_json)
    corners = [point for _, solved in roofs for point in solved["boundary_mm"]]
    x0, x1 = min(p[0] for p in corners), max(p[0] for p in corners)
    y0, y1 = min(p[1] for p in corners), max(p[1] for p in corners)
    orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
    wide, high, _, _ = adaptive_sheet_viewport_mm("A3", orientation, plan_width_ratio=PLAN_RATIO)
    scale = next((value for value in SCALES if (x1 - x0) / value <= wide - 2 * MARGIN_MM
                  and (y1 - y0) / value <= high - 2 * MARGIN_MM - 12), None)
    if scale is None:
        raise ValueError("NEEDS_ENGINEER_INPUT: solar reserve plan exceeds supported A3 scales")
    c.showPage()
    installed = plan["installed"]
    area, panel, typo = draw_go_eng_hybrid_sheet_chrome(
        c, *page_size, project_name=data.project_name, project_code=data.project_code,
        drawing_title_th="ผังวางแผงโซลาร์เบื้องต้น" if installed else "ผังพื้นที่จองแผงโซลาร์",
        drawing_title_en="SOLAR PANEL LAYOUT" if installed else "SOLAR PANEL RESERVE",
        scale_text=f"1:{scale}", sheet_no=f"A7/{c.getPageNumber()}",
        sheet_tag="A3P" if orientation == "portrait" else "A3L", short_ref=short_audit_ref(audit_tag),
        status_text="PRELIMINARY / REVIEW", plan_width_ratio=PLAN_RATIO,
    )
    left, bottom, width, height = area
    mid_x, mid_y = left + width / 2, bottom + height / 2 + 6 * mm

    def paper(x_mm: float, y_mm: float) -> tuple[float, float]:
        return mid_x + (x_mm - (x0 + x1) / 2) / scale * mm, mid_y + (y_mm - (y0 + y1) / 2) / scale * mm

    def ring(points: Sequence[Sequence[float]], fill: int) -> None:
        path = c.beginPath()
        path.moveTo(*paper(*points[0][:2]))
        for point in points[1:]:
            path.lineTo(*paper(*point[:2]))
        path.close()
        c.drawPath(path, stroke=1, fill=fill)

    regular, bold = get_pdf_font_name(bold=False), get_pdf_font_name(bold=True)
    c.saveState()
    c.setStrokeColor(FAINT)
    c.setLineWidth(0.18 * mm)
    for _, solved in roofs:
        for face in solved["faces"]:
            ring(face["vertices_mm"], 0)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.35 * mm)
    for _, solved in roofs:
        ring(solved["boundary_mm"], 0)
    c.setStrokeColor(ACCENT_NAVY)
    c.setFillColor(PANEL_FILL)
    c.setLineWidth(0.22 * mm)
    if not installed:
        c.setDash(4, 2)
    for zone in plan["zones"]:
        for shape in zone["panels_xy_m"]:
            ring([(x * 1000, y * 1000) for x, y in shape], 1)
    c.setDash()
    c.setFillColor(Color(1, 1, 1))
    c.setStrokeColor(INK_PRIMARY)
    for x, y in plan["vents_xy_m"]:
        c.circle(*paper(x * 1000, y * 1000), 1.1 * mm, stroke=1, fill=1)
    # Each group is named on its own ground, over its middle panel.
    for zone in plan["zones"]:
        shape = zone["panels_xy_m"][len(zone["panels_xy_m"]) // 2]
        x, y = paper(sum(p[0] for p in shape) * 250, sum(p[1] for p in shape) * 250)
        label = f"{zone['face_id']} · {zone['panel_count']} แผง"
        size = typo.min_label
        span = c.stringWidth(label, bold, size) + 4
        c.setFillColor(Color(1, 1, 1))
        c.rect(x - span / 2, y - size * 0.6, span, size * 1.4, stroke=0, fill=1)
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, size)
        c.drawCentredString(x, y - size * 0.28, label)
    c.setFillColor(INK_PRIMARY)
    c.setStrokeColor(INK_PRIMARY)
    c.setFont(regular, typo.min_label)
    west, south = paper(x0, y0)
    east, north = paper(x1, y1)
    c.setLineWidth(0.15 * mm)
    low, side = south - 7 * mm, west - 7 * mm
    c.line(west, low, east, low)
    c.line(side, south, side, north)
    for x in (west, east):
        c.line(x, low - mm, x, low + mm)
    for y in (south, north):
        c.line(side - mm, y, side + mm, y)
    c.drawCentredString((west + east) / 2, low - 4 * mm, f"{(x1 - x0) / 1000:.2f} m")
    c.saveState()
    c.translate(side - 1.6 * mm, (south + north) / 2)
    c.rotate(90)
    c.drawCentredString(0, 0, f"{(y1 - y0) / 1000:.2f} m")
    c.restoreState()
    # North is +Y in every drawing of the house.
    nx, ny = left + width - 8 * mm, bottom + height - 17 * mm
    c.setLineWidth(0.3 * mm)
    c.line(nx, ny, nx, ny + 9 * mm)
    c.line(nx, ny + 9 * mm, nx - 1.6 * mm, ny + 6 * mm)
    c.line(nx, ny + 9 * mm, nx + 1.6 * mm, ny + 6 * mm)
    c.setFont(bold, typo.min_label)
    c.drawCentredString(nx, ny + 10.5 * mm, "N")
    c.setFont(regular, typo.min_label)
    c.drawString(left, bottom + 2 * mm, "วงกลมคือท่ออากาศ เว้นรอบ 0.50 ม."
                 if plan["vents_xy_m"] else "ยังไม่มีจุดท่ออากาศบนหลังคาให้เว้น")
    c.restoreState()

    x, y, w, h = panel
    rows = [(zone["face_id"], zone["faces_th"], f"{zone['slope_deg']:g}°", str(zone["panel_count"]),
             str(zone["room_for"]), "{:.2f}, {:.2f}".format(*min(
                 (tuple(p) for shape in zone["panels_xy_m"] for p in shape), key=lambda p: (p[0] + p[1], p))))
            for zone in plan["zones"]]
    after = draw_go_eng_panel_table(
        c, x, y + h, w, section_title=f"แผงโซลาร์ {plan['placed']} จาก {plan['panel_count']} แผง",
        headers=HEADERS, rows=rows, typo=typo, col_ratios=RATIOS, font_size=typo.min_label,
        require_complete=True, min_y=y)
    spill: list[str] = []
    draw_go_eng_panel_notes(c, x, after, w, section_title="หมายเหตุ (NOTES)",
                            notes=reserve_notes(plan, data.calc_results["solar"]), typo=typo,
                            font_size=typo.min_label, min_y=y, spill=spill)
    if spill:
        raise ValueError("A7 solar reserve notes exceed one sheet")
    return {**plan, "page": c.getPageNumber(), "scale": scale}
