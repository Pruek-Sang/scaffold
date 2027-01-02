"""Plans with opening numbers and frame sections for A-11, and the lintel schedule of each opening for A-24.

Black lines are values of the Run. Dashed red lines are a draft for review. The sheets move no opening.
"""
from __future__ import annotations

from typing import Any

from reportlab.lib.colors import Color, white
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.opening_detail import BEARING, POST, SILL_DEPTH
from app.services.generators.open_area_sheets import (
    CONCRETE,
    DRAFT,
    PALE,
    PLAN_RATIO,
    WALL,
    DetailView,
    detail_panel,
    detail_sheet,
    fit_scale,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
)

Row = dict[str, Any]
FROM_WALL = {"left": "ซ้าย", "right": "ขวา", "below": "ล่าง", "above": "บน"}
HAND = {"left": "ซ้าย", "right": "ขวา"}
FRAME = Color(0.36, 0.40, 0.46)
SASH = Color(0.66, 0.70, 0.75)
BAY_WALL, BAY_COLUMN = 700, 200  # The most wall and the column drawn on each side of a bay.
GLASS = Color(0.72, 0.86, 0.94)
LINTEL_TEXT = {
    "short_bearing": "ที่ฝากสั้น ให้วิศวกรกำหนด",
    "tie_to_post": "หล่อรวมเสาเอ็น",
    "strength": "ไม่ผ่านกำลัง ให้วิศวกรกำหนด",
    "round": "หล่อกรอบรอบวงกลม",
}


def _names(rows: list[Row]) -> str:
    return ", ".join(r["number"] for r in rows)


def plan_notes(rows: list[Row]) -> list[str]:
    """What a reader must settle before ordering the doors and windows of one floor."""
    notes = ["เลขสามหลักคือเลขประจำบาน ตรงกับ A3 และ A4 · รหัสสองหลักคือชนิดบาน",
             "ตั้งบานและตั้งช่อง: จากกึ่งกลางผนังขวางที่ใกล้สุดถึงขอบช่อง (มม.)",
             "มือบานดูจากด้านที่บานเปิดเข้าหาตัว บานพับอยู่ซ้ายหรือขวา"]
    blocked = [r for r in rows if "leaf_in_way" in r["checks"]]
    if blocked:
        left = min(r["swing"]["past_leaf_mm"] for r in blocked)
        notes.append(f"{_names(blocked)} เปิดขวางทางเดิน เหลือ {left} มม. ขณะบานเปิด ต้องเลือกกลับด้านเปิดหรือใช้บานเลื่อน")
    for row in rows:
        for check in row["checks"]:
            if check.startswith("panel:"):
                _, panel, part = check.split(":")
                place = "ตัวตู้" if part == "cabinet" else "พื้นที่ทำงานหน้าตู้"
                notes.append(f"{row['number']} เปิดทับ{place} {panel}")
            elif check.startswith("door:") and row["number"] < check[5:]:
                notes.append(f"{row['number']} กับ {check[5:]} วงเปิดชนกัน")
    beam = [r for r in rows if "head_in_beam" in r["checks"]]
    if beam:
        notes.append(f"{_names(beam)} หัวช่องชนคานในภาพ 3 มิติ ดูตาราง A-24")
    ended = [r for r in rows if "head_at_beam" in r["checks"]]
    if ended:
        net = min(r["head_mm"] + r["over"]["clear_mm"] for r in ended)
        notes.append(f"{_names(ended)} ทางเข้าบันไดเปิดเต็มผนัง หัวช่องจบที่ท้องคาน สูงสุทธิ {net} มม.")
    low = [r for r in rows if "low_glass" in r["checks"]]
    if low:
        notes.append(f"{_names(low)} กระจกต่ำกว่า 0.80 ม. ต้องระบุกระจกนิรภัย")
    sill = [r for r in rows if "low_sill" in r["checks"]]
    if sill:
        notes.append(f"{_names(sill)} ขอบล่างต่ำกว่า 0.90 ม. บนชั้นบน ต้องตรวจกันตก")
    return notes


def set_out_text(row: Row) -> str:
    place = row["set_out"]
    return f"{FROM_WALL[place['side']]} {place['offset_mm']}" if place else "-"


def _meets(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _dimension_text(view: DetailView, place: Row, away: float) -> tuple[float, float, float, float]:
    """The paper box that `DetailView.dimension` fills with the value."""
    (ax, ay), (bx, by) = view.at(*place["from_mm"]), view.at(*place["to_mm"])
    half = stringWidth(str(place["offset_mm"]), view.font, view.size) / 2 + 1
    x, y = (ax + bx) / 2, (ay + by) / 2
    if abs(ay - by) < 0.01:
        return x - half, y + away + 1.2, x + half, y + away + 1.2 + view.size
    return x + away - 1.2 - view.size, y - half, x + away - 1.2, y + half


def _plan(view: DetailView, rows: list[Row], walls: list[Row], middle: tuple[float, float]) -> None:
    view.c.setLineWidth(0.3)
    for wall in walls:
        ax, ay, bx, by = (1000 * float(wall[k]) for k in ("start_x_m", "start_y_m", "end_x_m", "end_y_m"))
        half = 500 * float(wall["thickness_m"])
        view.box(min(ax, bx) - half, min(ay, by) - half, max(ax, bx) + half, max(ay, by) + half, WALL, stroke=False)
    for row in rows:
        (ax, ay), (bx, by), half = row["a_mm"], row["b_mm"], row["wall_mm"] / 2 + 3
        flat = abs(bx - ax) > abs(by - ay)
        dx, dy = (0, half) if flat else (half, 0)
        view.box(min(ax, bx) - dx, min(ay, by) - dy, max(ax, bx) + dx, max(ay, by) + dy, white, stroke=False)
        view.pen(ACCENT_NAVY if row["type"] == "window" else INK_SECONDARY, 0.6, () if row["type"] == "window" else (2, 1.5))
        if row["type"] != "door":
            view.line(row["a_mm"], row["b_mm"])
    numbers = []
    for row in rows:
        (ax, ay), (bx, by) = row["a_mm"], row["b_mm"]
        cx, cy = (ax + bx) / 2, (ay + by) / 2
        if row["swing"]:
            hinge, normal, width = row["swing"]["hinge_mm"], row["swing"]["normal"], row["width_mm"]
            view.pen(DRAFT if row["checks"] else INK_PRIMARY, 0.5)
            view.line(*row["swing"]["sweep"][1:-1])
            view.pen(DRAFT if row["checks"] else INK_PRIMARY, 1.1)
            view.line(hinge, (hinge[0] + normal[0] * width, hinge[1] + normal[1] * width))
            at = (cx + normal[0] * width * 0.42, cy + normal[1] * width * 0.42)
        else:
            flat = abs(bx - ax) > abs(by - ay)
            sign = (1 if cy >= middle[1] else -1) if flat else (1 if cx >= middle[0] else -1)
            away = 330 * sign if row["type"] == "window" else 0
            at = (cx, cy + away) if flat else (cx + away * 1.5, cy)
        view.text(*at, row["number"], side="centre", shift=(0, -3),
                  colour=DRAFT if row["checks"] else ACCENT_NAVY if row["type"] == "window" else INK_PRIMARY)
        px, py = view.at(*at)
        half = stringWidth(row["number"], view.font, view.size) / 2 + 1
        numbers.append((px - half, py - 3 - view.size * 0.28, px + half, py - 3 + view.size * 0.92))
    for row in rows:
        (ax, ay), (bx, by) = row["a_mm"], row["b_mm"]
        place = row["set_out"]
        if place and place["offset_mm"] and row["swing"]:
            # Stand on the side the leaf does not sweep, with the number clear of the wall.
            flat = abs(bx - ax) > abs(by - ay)
            side = -1 if row["swing"]["normal"][1 if flat else 0] > 0 else 1
            number_room = view.size if (side < 0) == flat else 0.0
            away = row["wall_mm"] / 2 * view.unit + 2.4 * mm + number_room
            # Step outward past the number of a neighbouring opening.
            while any(_meets(_dimension_text(view, place, side * away), number) for number in numbers):
                away += 1.0 * mm
            view.dimension(place["from_mm"], place["to_mm"], side * away, str(place["offset_mm"]), INK_SECONDARY)


def _frame_cut(view: DetailView, row: Row, *, upright: bool) -> None:
    """One cut through wall edge, frame, sash and infill. ``upright`` cuts the bottom edge, otherwise the jamb."""
    face, depth, wall = row["face"], row["section"], row["wall_mm"]
    frame, sash = float(face["frame_face_mm"]), float(face["sash_face_mm"])
    centre = float(depth["center_offset_mm"])

    def bar(start: float, end: float, thick: float, fill: Color) -> None:
        low, high = centre - thick / 2, centre + thick / 2
        view.box(*((low, start, high, end) if upright else (start, low, end, high)), fill)

    def base(start: float, end: float, fill: Color) -> None:
        half = float(wall) / 2
        if upright:
            view.box(-half, start, half, end, fill)
        else:
            view.box(start, -half, end, half, fill)

    view.pen()
    door = row["type"] == "door"
    base(-190, -POST if not (upright and door) else 0, CONCRETE if upright and door else PALE)
    if not (upright and door):
        base(-POST, 0, CONCRETE)
    bar(0, frame, float(depth["frame_depth_mm"]), FRAME)
    bar(frame, frame + sash, float(depth["sash_depth_mm"]), SASH)
    bar(frame + sash, 190, float(depth["infill_depth_mm"]), GLASS if face["glazed"] else PALE)
    view.pen(DRAFT, 0.8, (3, 2))
    edge = float(depth["frame_depth_mm"]) / 2
    if upright and not door:
        view.line((-wall / 2 - 35, -22), (-wall / 2 - 35, -12), (centre - edge, 0))
        view.line((-wall / 2 - 35, -22), (-wall / 2, -22))
        view.text(-wall / 2 - 12, -52, "บัวหยดน้ำ (ร่าง)", side="right", colour=DRAFT)
    elif not upright:
        for side in (-1, 1):
            view.c.circle(*view.at(0, centre + side * edge), 2.2, fill=0, stroke=1)
        view.text(12, centre - edge - 30, "ยาแนวรอบวงกบ (ร่าง)", colour=DRAFT)
    else:
        view.box(centre - edge - 4, -1, centre + edge + 4, frame + 1)
        view.text(centre - edge - 12, frame / 2 - 6, "ตัดกรอบล่างออก (ร่าง)", side="right", colour=DRAFT)
    if upright and not door:
        view.text(-wall / 2, 165, "ด้านนอก", side="right", colour=INK_SECONDARY, shift=(-3, 0))
        view.text(wall / 2, 165, "ด้านใน", colour=INK_SECONDARY, shift=(3, 0))
    if upright:
        view.dimension((centre + edge, 0), (centre + edge, frame), 6 * mm, f"{frame:.0f}")
        view.dimension((centre - edge, 190), (centre + edge, 190), 3 * mm, f"{2 * edge:.0f}")
    else:
        view.dimension((0, centre + edge), (frame, centre + edge), 6 * mm, f"{frame:.0f}")
        view.dimension((-190, -wall / 2), (-190, wall / 2), -4 * mm, f"{wall:.0f}")


def draw_opening_plans(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, rows: list[Row], walls: list[Row],
                       *, project_name: str | None, project_code: str | None, first_page: int) -> list[Row]:
    """One numbered plan for each floor, then one page of frame sections when the Run holds the profiles."""
    pages: list[Row] = []
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
    for floor in sorted({r["floor"] for r in rows}):
        here = [r for r in rows if r["floor"] == floor]
        ids = {r["floor_id"] for r in here}
        lines = [w for w in walls if str(w["floor_id"]) in ids]
        xs = [1000 * float(w[k]) for w in lines for k in ("start_x_m", "end_x_m")]
        ys = [1000 * float(w[k]) for w in lines for k in ("start_y_m", "end_y_m")]
        wide, deep = max(xs) - min(xs), max(ys) - min(ys)
        scale = fit_scale(wide + 1600, deep + 1200, (plan_w - 8) * mm, (plan_h - 20) * mm)
        page = first_page + len(pages)
        area, side, typo = detail_sheet(c, size, audit_tag, page, ("ผังเลขประตู–หน้าต่าง", "DOOR AND WINDOW NUMBERS"),
                                        f"1:{scale}", project_name, project_code)
        x, y, full, height = area
        c.saveState()
        draw_go_eng_view_title(c, x, y + height, f"ชั้น {floor}", "OPENING NUMBERS", f"1:{scale}", typo, max_width=full)
        unit = mm / scale
        origin = (x + (full - wide * unit) / 2, y + (height - 14 * mm - deep * unit) / 2)
        _plan(DetailView(c, typo, origin, (min(xs), min(ys)), scale), here, lines,
              ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2))
        c.restoreState()
        doors = [r for r in here if r["type"] == "door"]
        windows = [r for r in here if r["type"] == "window"]
        gaps = [r for r in here if r["type"] not in {"door", "window"}]
        tables: list[Row] = []
        if doors:
            tables.append({
                "section_title": "ประตู", "headers": ("เลข", "ชนิด", "มือ", "เปิดเข้า", "ช่องเดิน", "ตั้งบาน"),
                "col_ratios": (0.14, 0.12, 0.11, 0.29, 0.16, 0.18),
                "rows": [(r["number"], r["mark"], HAND[r["swing"]["hand"]] if r["swing"] else "-",
                          r["swing"]["into"] if r["swing"] else "-",
                          (r["swing"] or {}).get("clear_mm") or "-", set_out_text(r)) for r in doors]})
        if windows:
            tables.append({
                "section_title": "หน้าต่าง", "headers": ("เลข", "ชนิด", "กว้าง×สูง", "ขอบล่าง", "ห้อง"),
                "col_ratios": (0.16, 0.14, 0.25, 0.15, 0.30),
                "rows": [(r["number"], r["mark"], f"{r['width_mm']}×{r['height_mm']}", r["sill_mm"], r["room"])
                         for r in windows]})
        if gaps:
            tables.append({
                "section_title": "ช่องเปิดไม่มีบาน", "headers": ("เลข", "กว้าง×สูง", "ห้อง", "ตั้งช่อง"),
                "col_ratios": (0.16, 0.27, 0.37, 0.20),
                "rows": [(r["number"], f"{r['width_mm']}×{r['height_mm']}", r["room"], set_out_text(r)) for r in gaps]})
        detail_panel(c, side, typo, tables, plan_notes(here))
        pages.append({"page": page, "kind": "plan", "floor": floor, "scale": scale, "openings": [
            {"id": r["id"], "number": r["number"], "mark": r["mark"], "checks": r["checks"],
             "set_out_mm": r["set_out"]["offset_mm"] if r["set_out"] else None,
             "swing": {k: r["swing"][k] for k in ("hand", "into", "past_leaf_mm", "clear_mm")} if r["swing"] else None}
            for r in here]})
    kinds = []
    for kind in ("window", "door"):
        full_rows = [r for r in rows if r["type"] == kind and r["face"] and r["section"]]
        if full_rows:
            kinds.append(max(full_rows, key=lambda r: (r["width_mm"], r["number"])))
    if kinds:
        page = first_page + len(pages)
        area, side, typo = detail_sheet(c, size, audit_tag, page, ("หน้าตัดวงกบ", "FRAME SECTIONS"), "1:5",
                                        project_name, project_code)
        x, y, full, height = area
        c.saveState()
        for i, row in enumerate(kinds):
            top = y + height - i * height / 2
            thai = "หน้าต่าง" if row["type"] == "window" else "ประตู"
            for j, name in enumerate(("ข้างช่อง", "ขอบล่าง")):
                left = x + j * full / 2
                draw_go_eng_view_title(c, left, top, f"{thai} · {name}", "JAMB" if j == 0 else "BOTTOM", "1:5", typo,
                                       max_width=full * 0.47)
                origin = (left + full / 4, top - 62 * mm)
                _frame_cut(DetailView(c, typo, origin, (0, 0), 5), row, upright=j == 1)
        c.restoreState()
        detail_panel(c, side, typo, [{
            "section_title": "โปรไฟล์จาก Run (มม.)", "headers": ("บาน", "วงกบ", "กรอบบาน", "ลูกฟัก"),
            "col_ratios": (0.28, 0.26, 0.26, 0.20),
            "rows": [("หน้าต่าง" if r["type"] == "window" else "ประตู",
                      f"{r['face']['frame_face_mm']:g}×{r['section']['frame_depth_mm']:g}",
                      f"{r['face']['sash_face_mm']:g}×{r['section']['sash_depth_mm']:g}",
                      f"{r['section']['infill_depth_mm']:g}") for r in kinds]}], [
            "เส้นดำคือขนาดร่างใน Run ยังไม่ใช่โปรไฟล์ของผู้ผลิต",
            "เส้นประแดงคือร่างกันน้ำ ต้องเลือกยาแนว บัว และวิธียึดวงกบ",
            "ประตูใน Run มีกรอบล่างสูงเท่าวงกบ เป็นจุดสะดุด ให้ใช้วงกบสามด้าน ห้องน้ำทำธรณีตามระดับพื้นเปียก",
            f"รูปตัดเขียนเสาเอ็นและทับหลังล่าง {POST} มม. ขนาดจริงรายช่องอยู่ใน A-24"])
        pages.append({"page": page, "kind": "frames", "scale": 5, "openings": [r["id"] for r in kinds]})
    return pages


def lintel_text(row: Row) -> str:
    """The action for one opening, in words."""
    over, lintel = row["over"], row["lintel"]
    if lintel is None:
        if over and over.get("ends_at_beam"):
            return f"จบใต้คาน สูง {row['head_mm'] + over['clear_mm']}"
        if over and over["clear_mm"] < 0:
            return f"หัวช่องชนคาน {-over['clear_mm']}"
        if over:
            return f"ใช้ท้องคาน อุด {over['clear_mm']}"
        return "เปิดถึงหัวผนัง"
    words = dict(LINTEL_TEXT)
    if dowels := next((tie for tie in lintel["end_ties"] if tie and tie["to"] == "column"), None):
        words["tie_to_column"] = f"เสียบ {dowels['bars']} ลึก {dowels['embed_mm']}"
    return " · ".join(words[code] for code in lintel["checks"]) or "ตามแบบมาตรฐาน"


def _bay(view: DetailView, row: Row) -> None:
    """The real bay around one opening with its beam, lintel and posts."""
    lintel, width, wall = row["lintel"], row["width_mm"], row["lintel"]["post_height_mm"]
    rooms = [min(BAY_WALL, side["room_mm"]) for side in row["sides"]]
    view.pen(INK_SECONDARY, 0.4)
    view.box(-rooms[0], 0, width + rooms[1], wall, PALE)
    for sign, side, edge in ((-1, row["sides"][0], -rooms[0]), (1, row["sides"][1], width + rooms[1])):
        if side["to"] == "column" and side["room_mm"] <= BAY_WALL:
            view.box(edge, 0, edge + sign * BAY_COLUMN, wall, CONCRETE)
    if row["over"]:
        soffit = row["head_mm"] + row["over"]["clear_mm"]
        top = max(wall, soffit + 200)
        view.box(-rooms[0], soffit, width + rooms[1], top, CONCRETE)
        wall = min(wall, soffit)
        view.text(width / 2, top + 140, row["over"]["beam"], side="centre")
    view.pen(ACCENT_NAVY, 0.7)
    head, sill, deep = row["head_mm"], row["sill_mm"], lintel["design"]["section_mm"][1]
    post = lintel["post"]["section_mm"][0] if lintel["post"] else POST
    for edge, sign, side in ((0, -1, row["sides"][0]), (width, 1, row["sides"][1])):
        if lintel["post"] and side["room_mm"] >= post:
            view.box(edge, 0, edge + sign * post, wall, SASH)
    view.box(-lintel["bearing_mm"][0], head, width + lintel["bearing_mm"][1], head + deep, SASH)
    if lintel["sill_beam"]:
        view.box(-lintel["bearing_mm"][0], sill - SILL_DEPTH, width + lintel["bearing_mm"][1], sill, SASH)
    view.pen()
    if row["subtype"] == "fixed_circular_infill":
        view.box(0, sill, width, head, PALE)
        view.c.setFillColor(white)
        view.c.circle(*view.at(width / 2, (sill + head) / 2), width / 2 * view.unit, fill=1, stroke=1)
    else:
        view.box(0, sill, width, head, white)
    view.dimension((0, 0), (width, 0), -5 * mm, f"{width}")
    view.dimension((-lintel["bearing_mm"][0], head + deep), (width + lintel["bearing_mm"][1], head + deep),
                   1.5 * mm, f"{lintel['length_mm']}", DRAFT if lintel["checks"] else ACCENT_NAVY)


def bay_scale(rows: list[Row]) -> int:
    """1:50, or the next scale at which the widest bay with its walls and columns stays in its half of the sheet."""
    width, height, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
    widest = max((r["width_mm"] for r in rows), default=0) + 2 * (BAY_WALL + BAY_COLUMN)
    return max(50, fit_scale(widest, 0, 0.47 * width * mm, height * mm))


def draw_lintel_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, rows: list[Row], *,
                       project_name: str | None, project_code: str | None, first_page: int,
                       roof_designed: bool = False) -> list[Row]:
    """One lintel and post schedule for each floor of A-24, with the bays that need a decision drawn above it."""
    pages: list[Row] = []
    for floor in sorted({r["floor"] for r in rows}):
        here = [r for r in rows if r["floor"] == floor]
        made = [r for r in here if r["lintel"]]
        page = first_page + len(pages)
        shown = sorted(made, key=lambda r: (-len(r["lintel"]["checks"]), -r["width_mm"], r["number"]))[:2]
        scale = bay_scale(shown)
        area, side, typo = detail_sheet(c, size, audit_tag, page, ("ทับหลังและเสาเอ็นรายช่อง", "LINTELS BY OPENING"), f"1:{scale}",
                                        project_name, project_code, code="A-24")
        x, y, full, height = area
        c.saveState()
        for i, row in enumerate(shown):
            left = x + i * full / 2
            name = f"ช่อง {row['number']} · {row['mark'] or 'ช่องเปิด'}"
            draw_go_eng_view_title(c, left, y + height, name, "BAY", f"1:{scale}", typo, max_width=full * 0.47)
            origin = (left + full / 4 - row["width_mm"] / 2 * mm / scale, y + height - 82 * mm)
            _bay(DetailView(c, typo, origin, (0, 0), scale), row)
        c.restoreState()
        draw_go_eng_panel_table(
            c, x, y + height - 92 * mm, full, section_title=f"ชั้น {floor} · ระยะเป็นมิลลิเมตร", typo=typo,
            font_size=typo.min_label,
            headers=("เลข", "ชนิด", "กว้าง", "หัวช่อง", "คานบน", "เหลือซ้าย", "เหลือขวา", "ทับหลัง", "เสาเอ็น", "ต้องทำ"),
            col_ratios=(0.065, 0.06, 0.065, 0.075, 0.075, 0.09, 0.09, 0.08, 0.075, 0.325),
            rows=[(r["number"], r["mark"] or "-", r["width_mm"], r["head_mm"], r["over"]["beam"] if r["over"] else "-",
                   r["sides"][0]["room_mm"], r["sides"][1]["room_mm"], f"{r['lintel']['design']['code']} {r['lintel']['length_mm']}" if r["lintel"] else "-",
                   f"{r['lintel']['post']['code']} × {r['lintel']['posts']}" if r["lintel"] and r["lintel"]["post"] else "-",
                   lintel_text(r)) for r in here],
            require_complete=True, min_y=y)
        totals = {
            "lintel_m": round(sum(r["lintel"]["length_mm"] for r in made) / 1000, 2),
            "sill_m": round(sum(r["lintel"]["length_mm"] for r in made if r["lintel"]["sill_beam"]) / 1000, 2),
            "posts": sum(r["lintel"]["posts"] for r in made),
            "concrete_m3": round(sum(r["lintel"]["concrete_m3"] for r in made), 3),
            "steel_kg": round(sum(r["lintel"]["steel_kg"] for r in made), 1)}
        if not made:
            detail_panel(c, side, typo, [{
                "section_title": "ทับหลังแยกจากคาน", "headers": ("รายการ", "จำนวน"),
                "col_ratios": (0.62, 0.38), "rows": [("ทับหลัง", "0"), ("เสาเอ็น", "0")],
            }], ["ชั้นนี้ไม่มีทับหลังแยกจากคาน ตรวจหัวช่องและคานบนตามเลขช่องในตาราง"])
            pages.append({"page": page, "floor": floor, "totals": totals, "openings": [
                {key: r[key] for key in ("id", "number", "over", "sides", "lintel")} for r in here]})
            continue
        wind_kpa = made[0]["lintel"]["wind_kpa"]
        kinds: dict[str, tuple[Row, list[Row]]] = {}
        for r in made:
            for part in (r["lintel"]["design"], r["lintel"]["post"]):
                if part:
                    kinds.setdefault(part["code"], (part, []))[1].append(part)
        detail_panel(c, side, typo, [{
            "section_title": "หน้าตัด (L ทับหลัง P เสาเอ็น)", "headers": ("รหัส", "มม.", "เหล็ก", "ใช้กำลัง"),
            "col_ratios": (0.15, 0.25, 0.38, 0.22),
            "rows": [(code, "×".join(str(v) for v in part["section_mm"]), f"{part['bars']} {part['links']}" if part["bars"] else "รอวิศวกร",
                      f"{max(p['ratio'] for p in parts) * 100:.0f}%" if part["bars"] else "-")
                     for code, (part, parts) in sorted(kinds.items())]}, {
            "section_title": "รวมตามแบบร่าง", "headers": ("รายการ", "จำนวน"), "col_ratios": (0.62, 0.38),
            "rows": [("ทับหลังบน", f"{totals['lintel_m']:.2f} ม."), (f"ทับหลังล่างสูง {SILL_DEPTH}", f"{totals['sill_m']:.2f} ม."),
                     ("เสาเอ็น", f"{totals['posts']} ต้น"), ("คอนกรีต", f"{totals['concrete_m3']:.3f} ม³"),
                     ("เหล็กเสริม", f"{totals['steel_kg']:.1f} กก.")]}], [
            "เหล็กทับหลังที่บอกคือเหล็กล่าง เหล็กบน 2-RB9 ทุกตัว · คอนกรีต 180 ksc",
            f"คิดน้ำหนักผนังเหนือช่องเต็มความสูง และลมนอกบ้าน {wind_kpa:.2f} ในบ้าน 0.25 kN/m² ให้วิศวกรยืนยัน",
            "ราคาของปริมาณนี้ดูแผ่นงบประมาณทั้งหลัง และยังไม่หักปริมาตรผนัง",
            f"ที่ฝากทับหลังข้างละ {BEARING} มม. ถ้าน้อยกว่าให้หล่อรวมเสาเอ็น งอเหล็ก 90° ลงเสาเอ็น",
            "ชิดเสา: เสียบเหล็กด้วยเคมี ทาบ 40 เท่า ระยะฝัง 15 เท่าเป็นค่าสมมติ รอวิศวกรยืนยันทั้งสองแบบ",
            ("ขนาดและเหล็กคาน RB อยู่ในตาราง A7" if roof_designed
             else "คาน RB เป็นคานร่างในภาพ 3 มิติ ยังไม่ได้ออกแบบ"),
            "เหลือซ้ายและขวาอ่านตามแปลน ผนังแนวตั้งอ่านล่างและบน",
            "ช่องที่อยู่ชิดกันนับเสาเอ็นแยกทุกช่อง"])
        pages.append({"page": page, "floor": floor, "totals": totals, "openings": [
            {"id": r["id"], "number": r["number"], "over": r["over"], "sides": r["sides"], "lintel": r["lintel"]}
            for r in here]})
    return pages
