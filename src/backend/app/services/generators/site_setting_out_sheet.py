"""Second sheet of X3: distances from the lot line, column points to set out and the drive."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import math
from typing import Any

from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import Polygon, box

from app.services.calculators.site_setting_out import site_setting_out
from app.services.generators.arch_furniture_layout import CAR_SIZE_M
from app.services.generators.base import DXFSiteBoundaryInput, GeneratorInput
from app.services.generators.drawing_conventions import normalize_orientation, orientation_source, paper_size_pt
from app.services.generators.elevation_material_sheets import ground_level
from app.services.generators.floor_plan_setting_out import entry_outlines
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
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

TITLE_TH, TITLE_EN = "ผังวางอาคารและทางรถ", "BUILDING SETTING-OUT"
SIDE_NAMES = {"front": "หน้า", "rear": "หลัง", "left": "ซ้าย", "right": "ขวา"}
PART_NAMES = {"wall": "ผนัง", "eave": "ชายคา", "entry": "ทางเข้า"}
SERVICE_NAMES = {"water": "น้ำ", "electrical": "ไฟ"}
PLAN_RATIO = 0.68
COMPASS_NAMES = {
    "north": "เหนือ", "northeast": "ตะวันออกเฉียงเหนือ", "east": "ตะวันออก", "southeast": "ตะวันออกเฉียงใต้",
    "south": "ใต้", "southwest": "ตะวันตกเฉียงใต้", "west": "ตะวันตก", "northwest": "ตะวันตกเฉียงเหนือ",
}
SCALES = (50, 75, 100, 150, 200, 250, 500)
TEXT_PT = 10.0
MARGIN_MM = (11.0, 9.0, 22.0, 8.0)  # left, right, bottom, top
RED = HexColor("#B42D1F")
ROOF = HexColor("#7A5A2E")


def _metres(value: float) -> str:
    return f"{value / 1000:.2f}" if round(value) % 10 == 0 else f"{value / 1000:.3f}"


def read_site_setting_out(source: GeneratorInput, scene: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Read the entry steps of the compiled Run, or None when this Run has no frozen geometry."""
    from app.services.generators.floor_plan_pdf_generator import compile_plan_scene

    composition = source.dxf_composition
    geometry = (source.spec_json or {}).get("architecture_geometry")
    if composition is None or composition.site_boundary is None or not isinstance(geometry, dict):
        return None
    scene = scene or compile_plan_scene(source)
    if scene is None:
        return None
    entry = [(kind, Polygon(ring)) for kind, rings in entry_outlines(scene).items() for ring in rings]
    result = site_setting_out(geometry, entry, ground_level(scene), composition.site_boundary)
    if result is not None:
        result["entry"] = entry
    return result


def record_site_setting_out(result: Mapping[str, Any], scale: int, notes: list[str]) -> dict[str, Any]:
    """The part of the result that is plain data, for the document metadata."""
    plain = {key: value for key, value in result.items() if key not in {"walls", "roof", "entry"}}
    return {**plain, "scale": scale, "notes": notes}


def _leaf(section: Any, key: str) -> tuple[Any, str]:
    """A value of the Brief and where it came from. A bare value carries no origin."""
    leaf = section.get(key) if isinstance(section, Mapping) else None
    if isinstance(leaf, Mapping):
        origin = {"user": "ผู้ใช้กรอก", "card": "ผู้ใช้กรอก", "engineer": "วิศวกรระบุ"}.get(str(leaf.get("source")), "ค่าร่าง")
        return leaf.get("value"), origin
    return leaf, "ไม่ระบุที่มา"


def _front_road(site: DXFSiteBoundaryInput | None) -> Mapping[str, Any]:
    return site.road_frontages[0] if site is not None and site.road_frontages else {}


def site_source_rows(spec: Mapping[str, Any], site: DXFSiteBoundaryInput, lot: Sequence[float]) -> list[list[str]]:
    """What is known of the plot, its value and its origin. Survey data is never made up."""
    section = spec.get("site") or {}
    rows = []
    origins = {_leaf(section, key)[1] for key in ("plot_width_m", "plot_depth_m") if _leaf(section, key)[0] is not None}
    if _leaf(section, "lot_dimension_status")[0] == "assumed_from_area":
        origins = {"สมมติจากเนื้อที่"}
    size = f"{_metres(lot[2] - lot[0])} × {_metres(lot[3] - lot[1])} ม."
    rows.append(["แนวเขต", size, " / ".join(sorted(origins)) or "ค่าร่าง"])
    facing, origin = _leaf(section, "front_orientation")
    if facing is None and (stored := orientation_source(spec)):
        # The Brief names no side, so show the side that every other sheet of the Run was drawn with.
        given = isinstance(stored, Mapping) and stored.get("source") in ("user", "card", "engineer")
        if not isinstance(stored, Mapping) or stored.get("value") or stored.get("label"):
            facing = normalize_orientation(stored)
            origin = _leaf({"side": stored}, "side")[1] if given else "ค่าสมมติ"
    rows.append(["ทิศหน้าบ้าน", COMPASS_NAMES.get(str(facing).lower(), str(facing)), origin] if facing is not None
                else ["ทิศหน้าบ้าน", "–", "ยังไม่มีข้อมูล"])
    north, _origin = _leaf(section, "north_direction")
    rows.append(["มุมทิศเหนือ", "–", "ยังไม่มีข้อมูล"] if north is None
                else ["มุมทิศเหนือ", COMPASS_NAMES.get(str(north).lower(), f"{north}°"), "รับค่าแล้ว ยังไม่ใช้หมุนแบบ"])
    road = _front_road(site)
    if road.get("road_width_m"):
        rows.append(["ถนนหน้าแปลง", f"{float(road['road_width_m']):.2f} ม.",
                     "ผู้ใช้กรอก" if road.get("source_status") == "user_provided" else "ค่าสมมติ"])
    else:
        rows.append(["ถนนหน้าแปลง", "–", "ยังไม่มีข้อมูล"])
    rows += [["หมุดเขตและพิกัด", "–", "ยังไม่มีผลรังวัด"], ["ระดับดินจริง", "–", "ยังไม่มีผลรังวัด"],
             ["แผนที่และภาพถ่าย", "–", "ไม่มีไฟล์ วันที่ และระบบพิกัด"]]
    return rows


def _drive_budget_note(source: GeneratorInput, drives: Sequence[Mapping[str, Any]]) -> str:
    """A rate book alone does not establish that this Run budgeted the drawn driveway."""
    spec = source.spec_json or {}
    budget = spec.get("boq_budget") or {}
    review = "ตรวจงบทางรถกับ BOQ-ARCH ของรุ่นนี้"
    if spec.get("engineer_overrides") or (budget and budget.get("run") != str(source.design_run_id)):
        return review
    rows = [row for row in budget.get("items", []) if row.get("ref") == "unbilled.drive"]
    if not rows:
        return review if spec.get("unbilled_price_reference") else "ทางรถยังไม่รวมในงบ"
    # Match the plan extents used by unbilled_work, before rounding the total to 0.001 m².
    areas = []
    for drive in drives:
        x0, x1 = drive["x_mm"]
        y0, y1 = drive["y_mm"]
        areas.append(abs((x1 - x0) * (y1 - y0)) / 1e6)
    area = round(math.fsum(areas), 3)
    row = rows[0]
    if (len(rows) != 1 or row.get("group") != "unbilled" or row.get("status") != "PROVISIONAL"
            or not (row.get("total_price_thb") or 0) > 0
            or row.get("unit") != "m2" or area <= 0 or row.get("quantity") != area):
        return review
    return f"รวมทางรถ {area:g} ตร.ม. ในงบเบื้องต้น"


def setting_out_notes(result: Mapping[str, Any], *, source: GeneratorInput | None = None) -> list[str]:
    notes = ["P1 คือมุมหน้าซ้ายของแปลงร่าง ใช้เป็น 0,0 ไม่ใช่พิกัดรังวัด ต้องวัดหมุดจริงก่อนวางผัง"]
    parts: dict[str, list[str]] = {}
    for row in result["over_rule"]:
        parts.setdefault(row["part"], []).append(f"{SIDE_NAMES[row['side']]} {_metres(row['clear_mm'])}")
    for part, places in parts.items():
        notes.append(f"ตรวจ: {PART_NAMES[part]}ล้ำแนวร่นร่าง ({', '.join(places)} ม.)")
    for drive in result["drives"]:
        rise = drive["rise_mm"]
        notes.append(f"ทางรถกว้าง {_metres(drive['width_mm'])} ยาว {_metres(drive['length_mm'])} ม. " + (
            f"ยกขึ้น {_metres(rise)} ม. ชัน {drive['slope_percent']:.1f}%" if rise > 0 else "เสมอระดับดินร่าง"))
        if drive["length_mm"] < 1000 * CAR_SIZE_M[1]:
            notes.append(f"ตรวจ: ทางรถสั้นกว่ารถสมมติ {CAR_SIZE_M[1]:.2f} ม. จอดหน้าโรงรถแล้วล้ำแนวเขต")
        if drive["services_in_lane"]:
            names = [name for key, name in SERVICE_NAMES.items() if any(key in item for item in drive["services_in_lane"])]
            notes.append(f"ตรวจ: จุดต่อ{'และ'.join(names) or 'สาธารณูปโภค'}อยู่ในแนวทางรถ")
        if drive["entry_overlap"]:
            notes.append("ตรวจ: ขั้นทางเข้าอยู่ในแนวทางรถ")
    if not result["drives"]:
        notes.append("ไม่มีช่องรถด้านหน้าใน Run นี้")
    elif source is not None:
        notes.append(_drive_budget_note(source, result["drives"]))
    # Keep the two scope notes within the space above the driveway section on deep lots.
    notes.append("ยังไม่มีแบบทางเท้า ไม่รวมพื้นภายนอกอื่น")
    return notes


def _scale(lot: list[float]) -> int:
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "portrait", plan_width_ratio=PLAN_RATIO)
    left, right, bottom, top = MARGIN_MM
    for scale in SCALES:
        if (lot[2] - lot[0]) / scale + left + right <= plan_w and (
                lot[3] - lot[1]) / scale + bottom + top + 24.0 <= plan_h:
            return scale
    raise ValueError("The lot does not fit an A3 sheet at a standard scale")


def _drive_section(
    c: pdf_canvas.Canvas, x: float, y_top: float, width: float, min_y: float, drive: Mapping[str, Any],
    result: Mapping[str, Any], typo: Any,
) -> dict[str, Any] | None:
    """The drive cut along its length, lot line to house. None when the panel has no room for it."""
    regular, bold = get_pdf_font_name(), get_pdf_font_name(bold=True)
    size, head = typo.min_label, typo.section_heading
    line = size * 1.4
    rise, run = drive["rise_mm"], drive["length_mm"]
    road, inside = 400.0, 600.0
    scale = next((value for value in (50, 75, 100, 150) if (road + run + inside) / value * mm <= width - 2 * mm), None)
    if scale is None:
        return None
    drop = abs(rise) / scale * mm
    if y_top - (head * 1.3 + 6 + 2 * line + 2 * mm + drop + 9 * mm + line) < min_y:
        return None

    c.saveState()
    c.setFont(bold, head)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, y_top - head, f"รูปตัดตามแนวทางรถ 1:{scale}")
    rule = y_top - head * 1.3
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(1.0)
    c.line(x, rule, x + width, rule)
    first, second = rule - 6 - size, rule - 6 - size - line
    high = second - 2 * mm
    ground, floor = (high - drop, high) if rise >= 0 else (high, high - drop)
    left = x + 1 * mm
    lot, face, end = (left + value / scale * mm for value in (road, road + run, road + run + inside))
    # The body under the drive is only a fill: no thickness has been designed.
    body = c.beginPath()
    body.moveTo(lot, ground)
    for point in ((face, floor), (end, floor), (end, ground)):
        body.lineTo(*point)
    body.close()
    c.setFillColor(HexColor("#E3E3DE"))
    c.drawPath(body, fill=1, stroke=0)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(1.3)
    c.lines([(left, ground, lot, ground), (lot, ground, face, floor), (face, floor, end, floor)])
    c.setLineWidth(0.5)
    c.setDash(3, 2)
    c.line(lot, ground, end, ground)
    c.setStrokeColor(RED)
    c.line(lot, ground, lot, second - 1.5)
    c.setDash()
    c.setStrokeColor(INK_PRIMARY)
    row = min(ground, floor) - 5 * mm
    c.line(lot, row, face, row)
    for stop in (lot, face):
        c.line(stop, min(ground, floor) - 1 * mm, stop, row - 3)
        c.line(stop - 2.2, row - 2.2, stop + 2.2, row + 2.2)
    text = _metres(run)
    half = c.stringWidth(text, regular, size) / 2 + 1.5
    c.setFillColor(white)
    c.rect((lot + face) / 2 - half, row - size * 0.42, 2 * half, size * 1.05, fill=1, stroke=0)
    c.setFillColor(INK_PRIMARY)
    c.setFont(regular, size)
    c.drawCentredString((lot + face) / 2, row - size * 0.3, text)
    c.drawString(x, first, f"{'ยกขึ้น' if rise >= 0 else 'ลดลง'} {_metres(abs(rise))} ม. ชัน {abs(drive['slope_percent']):.1f}%")
    c.drawRightString(end, second, f"พื้น {result['floor_level_mm'] / 1000:+.3f}")
    c.drawString(x, row - 4 * mm - size, f"ดินร่าง {result['ground_level_mm'] / 1000:+.3f} ม. ไม่ใช่ระดับรังวัด")
    c.setFillColor(RED)
    c.drawString(x, second, "แนวเขต")
    c.restoreState()
    return {"opening_id": drive["opening_id"], "scale": scale, "run_mm": run, "rise_mm": rise}


def draw_site_setting_out(
    c: pdf_canvas.Canvas, source: GeneratorInput, result: Mapping[str, Any], audit_tag: str, *, preliminary: bool,
) -> dict[str, Any]:
    page = paper_size_pt("A3", "portrait")
    c.setPageSize(page)
    lot = result["lot_mm"]
    scale = _scale(lot)
    status, _, _ = humanize_status_label("preliminary" if preliminary else "needs_data")
    (left, bottom, width, height), (rx, ry, rw, rh), typo = draw_go_eng_hybrid_sheet_chrome(
        c, *page, project_name=source.project_name or source.project_code or "SCAFFOLD PROJECT",
        project_code=source.project_code or "-", drawing_title_th=TITLE_TH, drawing_title_en=TITLE_EN,
        scale_text=f"1:{scale}", sheet_no="X-01 (2/2)", sheet_tag="A3P", status_text=status,
        short_ref=short_audit_ref(audit_tag), plan_width_ratio=PLAN_RATIO, show_side_panel=True,
    )
    top = draw_go_eng_view_title(c, left, bottom + height, TITLE_TH, TITLE_EN, f"1:{scale}", typo, max_width=width - 2 * mm)
    per_mm = mm / scale
    lot_w, lot_h = (lot[2] - lot[0]) * per_mm, (lot[3] - lot[1]) * per_mm
    ox = left + MARGIN_MM[0] * mm + max(0.0, (width - lot_w - (MARGIN_MM[0] + MARGIN_MM[1]) * mm) / 2)
    oy = top - MARGIN_MM[3] * mm - lot_h - 4 * mm

    def paper(x: float, y: float) -> tuple[float, float]:
        return ox + (x - lot[0]) * per_mm, oy + (y - lot[1]) * per_mm

    regular, bold = get_pdf_font_name(), get_pdf_font_name(bold=True)

    def outline(shape: Any, *, fill: Color | None = None, stroke: Color = INK_PRIMARY, line: float = 0.6,
                dash: tuple[float, float] | None = None) -> None:
        c.saveState()
        c.setStrokeColor(stroke)
        c.setLineWidth(line)
        if dash:
            c.setDash(*dash)
        if fill is not None:
            c.setFillColor(fill)
        for part in getattr(shape, "geoms", [shape]):
            path = c.beginPath()
            for ring in (part.exterior, *part.interiors):
                points = [paper(x, y) for x, y in ring.coords[:-1]]
                path.moveTo(*points[0])
                for point in points[1:]:
                    path.lineTo(*point)
                path.close()
            c.drawPath(path, fill=int(fill is not None), stroke=1, fillMode=0)
        c.restoreState()

    def label(text: str, x: float, y: float, *, angle: int = 0, font: str = regular, color: Color = INK_PRIMARY,
              size: float = TEXT_PT) -> None:
        """Centre a line of text on a white patch."""
        half = c.stringWidth(text, font, size) / 2 + 1.5
        c.saveState()
        c.translate(x, y)
        c.rotate(angle)
        c.setFillColor(white)
        c.rect(-half, -size * 0.42, 2 * half, size * 1.05, fill=1, stroke=0)
        c.setFillColor(color)
        c.setFont(font, size)
        c.drawCentredString(0, -size * 0.18, text)
        c.restoreState()

    def measure(a: tuple[float, float], b: tuple[float, float], text: str, *, color: Color = INK_PRIMARY) -> None:
        """A dimension between two paper points on one axis, with its number beside a short span."""
        c.saveState()
        c.setStrokeColor(color)
        c.setLineWidth(0.5)
        c.line(*a, *b)
        upright = abs(a[0] - b[0]) < 0.01
        for x, y in (a, b):
            c.line(x - 2.2, y - 2.2, x + 2.2, y + 2.2)
        c.restoreState()
        label(text, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, angle=90 if upright else 0, color=color)

    outline(box(*lot), fill=HexColor("#F7F8F6"), line=1.4)
    # The drive is hatched light so that the ink of the house stays on top.
    for drive in result["drives"]:
        (x0, x1), (y0, y1) = drive["x_mm"], drive["y_mm"]
        outline(box(x0, y0, x1, y1), fill=HexColor("#E3E3DE"), stroke=HexColor("#8A8A82"), line=0.4)
    outline(result["walls"], fill=HexColor("#3C4654"), line=0.3)
    if not result["roof"].is_empty:
        outline(result["roof"], stroke=ROOF, line=0.8, dash=(5, 2.5))
    for kind, shape in result["entry"]:
        if kind == "above":
            outline(shape, stroke=ROOF, line=0.6, dash=(3, 2))
        else:
            outline(shape, fill=HexColor("#D5DAE0") if kind == "floor" else HexColor("#3C4654"), line=0.4)
    rules = result["rule_mm"]
    if len(rules) == 4:
        outline(box(lot[0] + rules["left"], lot[1] + rules["front"], lot[2] - rules["right"], lot[3] - rules["rear"]),
                stroke=HexColor("#7C8794"), line=0.5, dash=(2, 2))

    clear = result["clear_mm"]
    wall = {"left": lot[0] + clear["wall"]["left"], "right": lot[2] - clear["wall"]["right"],
            "front": lot[1] + clear["wall"]["front"], "rear": lot[3] - clear["wall"]["rear"]}
    # One chain across the lot behind the house and one along it on the free side.
    row = paper(0, lot[3])[1] - 7 * mm
    stops = [lot[0], wall["left"], wall["right"], lot[2]]
    for a, b in zip(stops, stops[1:]):
        measure((paper(a, 0)[0], row), (paper(b, 0)[0], row), _metres(b - a))
    column = paper(lot[2], 0)[0] - 7 * mm
    stops = [lot[1], wall["front"], wall["rear"], lot[3]]
    for a, b in zip(stops, stops[1:]):
        measure((column, paper(0, a)[1]), (column, paper(0, b)[1]), _metres(b - a))
    c.saveState()
    c.setStrokeColor(HexColor("#9AA3AD"))
    c.setLineWidth(0.3)
    for x in (wall["left"], wall["right"]):
        c.line(paper(x, 0)[0], paper(0, wall["rear"])[1], paper(x, 0)[0], row - 3)
    for y in (wall["front"], wall["rear"]):
        c.line(paper(wall["right"], 0)[0], paper(0, y)[1], column - 3, paper(0, y)[1])
    c.restoreState()
    label(f"{_metres(lot[2] - lot[0])} ม.", ox + lot_w / 2, oy + lot_h + 4 * mm, font=bold)
    label(f"{_metres(lot[3] - lot[1])} ม.", ox - 5 * mm, oy + lot_h / 2, angle=90, font=bold)

    for drive in result["drives"]:
        x0, y0 = paper(drive["x_mm"][0], drive["y_mm"][0])
        x1, y1 = paper(drive["x_mm"][1], drive["y_mm"][1])
        middle = (x0 + x1) / 2
        label("ทางรถ", middle, (y0 + y1) / 2 + 6, font=bold)
        label(f"{_metres(drive['width_mm'])} × {_metres(drive['length_mm'])} ม.", middle, (y0 + y1) / 2 - 6)
        c.saveState()
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColor(ACCENT_NAVY)
        c.setLineWidth(1.0)
        c.line(x0 + 12, y0 + 5, x0 + 12, y1 - 8)
        head = c.beginPath()
        head.moveTo(x0 + 12, y1 - 2)
        head.lineTo(x0 + 8, y1 - 10)
        head.lineTo(x0 + 16, y1 - 10)
        head.close()
        c.drawPath(head, fill=1, stroke=0)
        c.restoreState()

    # Road and services stand on the front line.
    c.saveState()
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(2.2)
    c.line(ox, oy, ox + lot_w, oy)
    c.restoreState()
    composition = source.dxf_composition
    site = composition.site_boundary if composition is not None else None
    road = _front_road(site)
    wide = road.get("road_width_m")
    assumed = " (ค่าสมมติ)" if road.get("source_status") == "derived_preliminary" else ""
    label("ถนนหน้าแปลง " + (f"กว้าง {float(wide):.2f} ม.{assumed}" if wide else "รอความกว้าง"),
          ox + lot_w / 2, oy - 15 * mm, font=bold)
    services = site.utility_connections if site is not None else []
    blocked = {item for drive in result["drives"] for item in drive["services_in_lane"]}
    for item in services or []:
        name = next((text for key, text in SERVICE_NAMES.items() if key in str(item.get("feature_type"))), None)
        if name is None or item.get("x_mm") is None:
            continue
        x, y = paper(float(item["x_mm"]), float(item["y_mm"]))
        color = RED if str(item["feature_id"]) in blocked else ACCENT_NAVY
        c.saveState()
        c.setStrokeColor(color)
        c.setFillColor(white)
        c.setLineWidth(1.1)
        c.circle(x, y, 2.2 * mm, fill=1, stroke=1)
        c.restoreState()
        label(f"จุดต่อ{name} X {_metres(float(item['x_mm']) - lot[0])}", x, y - 6 * mm, color=color)

    corners = [("P1", lot[0], lot[1]), ("P2", lot[2], lot[1]), ("P3", lot[2], lot[3]), ("P4", lot[0], lot[3])]
    for name, x, y in corners:
        px, py = paper(x, y)
        c.setFillColor(RED)
        c.circle(px, py, 1.5 * mm, fill=1, stroke=0)
        label(name, px + (-5 if x == lot[0] else 5) * mm, py + (-3.5 if y == lot[1] else 3.5) * mm, font=bold, color=RED)
    centre = result["walls"].centroid
    for point in result["points"]:
        x, y = point["x_mm"] + lot[0], point["y_mm"] + lot[1]
        px, py = paper(x, y)
        c.saveState()
        c.setStrokeColor(RED)
        c.setLineWidth(0.9)
        c.line(px - 7, py, px + 7, py)
        c.line(px, py - 7, px, py + 7)
        c.circle(px, py, 3.6, fill=0, stroke=1)
        c.restoreState()
        label(point["point"], px + (6 * mm if x < centre.x else -6 * mm), py + (5 * mm if y < centre.y else -5 * mm),
              font=bold, color=RED)

    # Scale bar of five metres
    bar = 1000 * per_mm
    c.saveState()
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.6)
    for index in range(5):
        c.setFillColor(INK_PRIMARY if index % 2 == 0 else white)
        c.rect(left + 4 * mm + index * bar, bottom + 8 * mm, bar, 2.2 * mm, fill=1, stroke=1)
    c.setFillColor(INK_PRIMARY)
    c.setFont(regular, TEXT_PT)
    for index in range(6):
        c.drawCentredString(left + 4 * mm + index * bar, bottom + 4 * mm, f"{index} ม." if index == 5 else str(index))
    c.restoreState()

    # Origin of the plot data, on the free paper below the road.
    sources = site_source_rows(source.spec_json or {}, site, lot) if site is not None else []
    table_top, table_foot = oy - 20 * mm, bottom + 13 * mm
    # A deep plot leaves no band, so the origins stand in the notes instead.
    beside = table_top - table_foot >= 56 * mm
    if sources and beside:
        draw_go_eng_panel_table(
            c, left + 2 * mm, table_top, min(118 * mm, width * 0.72), section_title="ที่มาของข้อมูลแปลง",
            headers=["ข้อมูล", "ค่า", "ที่มา"], rows=sources, typo=typo, col_ratios=[.29, .27, .44],
            font_size=typo.min_label, min_y=table_foot, require_complete=True)

    # Side panel
    y = ry + rh
    rows = []
    for side, name in SIDE_NAMES.items():
        cells = [_metres(clear[part][side]) if side in clear.get(part, {}) else "–" for part in PART_NAMES]
        rows.append([name, _metres(rules[side]) if side in rules else "–", *cells])
    y = draw_go_eng_panel_table(
        c, rx, y, rw, section_title="ระยะจากแนวเขต (ม.)", headers=["ด้าน", "ร่นร่าง", *PART_NAMES.values()], rows=rows,
        typo=typo, col_ratios=[.18, .21, .20, .20, .21], right_align_cols={1, 2, 3, 4}, font_size=typo.min_label,
        min_y=ry, require_complete=True)
    y = draw_go_eng_panel_table(
        c, rx, y, rw, section_title="จุดวางผัง (ม. จาก P1)", headers=["จุด", "เสา", "X", "Y"],
        rows=[[row["point"], row["column"], *(_metres(row[key]) for key in ("x_mm", "y_mm"))] for row in result["points"]],
        typo=typo, col_ratios=[.18, .26, .28, .28], right_align_cols={2, 3}, font_size=typo.min_label,
        min_y=ry, require_complete=True)
    y = draw_go_eng_panel_table(
        c, rx, y, rw, section_title="ระยะตรวจฉากระหว่างจุด (ม.)", headers=["จาก", "ถึง", "ระยะ"],
        rows=[[*pair.split("-"), f"{value / 1000:.3f}"] for pair, value in result["checks_mm"].items()],
        typo=typo, col_ratios=[.3, .3, .4], right_align_cols={2}, font_size=typo.min_label, min_y=ry, require_complete=True)
    y = draw_go_eng_panel_table(
        c, rx, y, rw, section_title="ระดับและมุมร่าง", headers=["รายการ", "ค่า"],
        rows=[["พื้นชั้นล่าง", f"{result['floor_level_mm'] / 1000:+.3f} ม."],
              ["ดินร่างจากแบบ 3 มิติ", f"{result['ground_level_mm'] / 1000:+.3f} ม."],
              ["แนว S1-S2 เทียบหน้าแปลง", "–" if result["turn_deg"] is None else f"{result['turn_deg']:.2f}°"]],
        typo=typo, col_ratios=[.68, .32], right_align_cols={1}, font_size=typo.min_label, min_y=ry, require_complete=True)
    notes = setting_out_notes(result, source=source)
    if sources and not beside:
        notes += [f"{name}: {value} {origin}" for name, value, origin in sources]
    y = draw_go_eng_panel_notes(
        c, rx, y, rw, section_title="ข้อตรวจและหมายเหตุ",
        notes=[*notes, "เส้นประน้ำตาล: ชายคาและหลังคาทางเข้า · เส้นประเทา: แนวร่นร่าง"],
        typo=typo, font_size=typo.min_label, min_y=ry + 4)
    steepest = max(result["drives"], key=lambda drive: abs(drive["rise_mm"]), default=None)
    section = None if steepest is None else _drive_section(c, rx, y - 2 * mm, rw, ry + 2, steepest, result, typo)
    return {**record_site_setting_out(result, scale, notes), "sources": sources, "drive_section": section}
