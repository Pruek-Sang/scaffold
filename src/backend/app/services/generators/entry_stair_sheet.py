"""Entry steps: section, plan and levels, added behind the stair sheets of A-11.

An entry that needs no step gets no page. All sizes come from the parts of the 3D model.
"""
from __future__ import annotations

from typing import Any

from reportlab.lib.colors import white
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.house_locator import (
    HouseLocatorContext,
    LocatorTarget,
    draw_chrome_house_locator,
    draw_house_locator,
)
from app.services.generators.open_area_sheets import (
    CONCRETE,
    PALE,
    PLAN_RATIO,
    WALL,
    DetailView,
    detail_panel,
    detail_sheet,
    fit_scale,
    level_text,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    adaptive_sheet_viewport_mm,
    draw_go_eng_view_title,
)

Row = dict[str, Any]
INSIDE = 700.0  # Part of the house that the section shows behind the door.
OUTSIDE = 500.0
KEY_PLAN = 60 * mm


def _entry_section(view: DetailView, row: Row) -> None:
    """Cut through the door: the house on the left and the ground on the right. Origin is the outer wall face."""
    ground, platform, floor = (1000 * row[key] for key in ("ground_m", "platform_m", "floor_m"))
    depth = 1000 * row["platform_depth_m"]
    end = depth + sum(1000 * s["depth_m"] for s in row["steps"])
    view.pen(INK_PRIMARY, 0.7)
    view.box(-INSIDE, floor - 150, 0, floor, WALL)
    view.box(0, ground, depth, platform, CONCRETE)
    x = depth
    for step in row["steps"]:
        view.box(x, ground, x + 1000 * step["depth_m"], 1000 * step["top_m"], CONCRETE)
        view.text(x + 500 * step["depth_m"], 1000 * step["top_m"], step["code"].rsplit("-", 1)[1], side="centre", shift=(0, 3))
        x += 1000 * step["depth_m"]
    view.pen(INK_PRIMARY, 1.0)
    view.line((end, ground), (end + OUTSIDE, ground))
    view.pen(INK_SECONDARY, 0.35, (5, 2))
    marks = [(floor, "พื้นใน"), (platform, "ชานหน้าประตู"), (ground, "ดิน")]
    for level, name in marks:
        view.line((end + 60, level), (end + OUTSIDE + 80, level))
    view.c.setDash()
    # The door sill can be only 20 mm above the platform, so the two names stand on either side of their lines.
    for (level, name), rise in zip(marks, (3.0, -view.size - 1.5, 3.0)):
        view.text(end + OUTSIDE + 100, level, f"{level_text(level)} {name}", shift=(0, rise))
    x = depth
    view.dimension((0, ground), (depth, ground), -13, f"{depth:.0f}")
    for step in row["steps"]:
        view.dimension((x, ground), (x + 1000 * step["depth_m"], ground), -13, f"{1000 * step['depth_m']:.0f}")
        x += 1000 * step["depth_m"]
    rises = [1000 * value for value in row["rises_m"]]
    label = (f"{len(rises)} × {rises[0]:.0f} = {sum(rises):.0f}" if max(rises) - min(rises) < 0.5
             else " + ".join(f"{value:.0f}" for value in rises))
    view.dimension((-INSIDE, ground), (-INSIDE, platform), -12, label)


def _entry_plan(view: DetailView, row: Row) -> None:
    """The house is at the top and the steps go down the page. Origin is the outer wall face, at the platform's end."""
    width, depth = 1000 * row["width_m"], 1000 * row["platform_depth_m"]
    view.pen(INK_PRIMARY, 0.6)
    view.box(0, 0, width, 150, WALL)
    door = 1000 * (row["door_width_m"] or 0)
    if door:
        middle = 1000 * row["door_offset_m"]
        view.box(middle - door / 2, 0, middle + door / 2, 150, white)
        view.text(middle, 75, f"ประตู {door:.0f}", side="centre", shift=(0, -2.4))
    view.box(0, -depth, width, 0, PALE)
    view.text(width / 2, -depth / 2, f"{row['code']} ชาน {level_text(1000 * row['platform_m'])}", side="centre", shift=(0, -2.4))
    y = -depth
    view.dimension((0, 0), (0, y), -10, f"{depth:.0f}")
    for step in row["steps"]:
        size = 1000 * step["depth_m"]
        view.pen(INK_PRIMARY, 0.6)
        view.box(0, y - size, width, y, white)
        view.text(width / 2, y - size / 2, f"ขั้น {step['code'].rsplit('-', 1)[1]}  {level_text(1000 * step['top_m'])}",
                  side="centre", shift=(0, -2.4))
        view.dimension((0, y), (0, y - size), -10, f"{size:.0f}")
        y -= size
    view.pen(ACCENT_NAVY, 1.0)
    view.line((width * 0.86, y + 60), (width * 0.86, -depth / 2))
    view.line((width * 0.86 - 60, -depth / 2 - 100), (width * 0.86, -depth / 2), (width * 0.86 + 60, -depth / 2 - 100))
    view.text(width * 0.86, y + 60, "ขึ้น", shift=(5, 0))
    view.dimension((0, y), (width, y), -22, f"{width:.0f}")


def entry_notes(row: Row) -> list[str]:
    rises = [1000 * value for value in row["rises_m"]]
    return [
        f"ระดับดิน {level_text(1000 * row['ground_m'])} ถึงชาน {level_text(1000 * row['platform_m'])} รวม "
        f"{sum(rises):.0f} มม. แบ่ง {len(rises)} ลูกตั้ง ต่างกันไม่เกิน {max(rises) - min(rises):.0f} มม.",
        f"คอนกรีตชานและขั้นตามรูป {row['concrete_m3']:.2f} ม³ ไม่รวมฐานรอง",
        "แปลนวางหน้าบ้านลงด้านล่างของแผ่น ทิศเหนือดูจากภาพบ้านย่อ",
        f"ที่มาของระดับดิน และเหล็กเสริมของ {row['code']} อยู่ในเอกสาร ASSUMPTION-REGISTER",
    ]


def _with_target(context: HouseLocatorContext, row: Row, floor_number: int) -> HouseLocatorContext:
    points = tuple((float(x), float(y)) for x, y in row["outline_m"])
    target = LocatorTarget(code=row["code"], kind="polygon", floor_number=floor_number, points_m=points)
    context.targets_by_code[row["code"]] = [target]
    return context


def draw_entry_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], audit_tag: str, entries: list[Row], *,
                      project_name: str | None, project_code: str | None, first_page: int,
                      locator_ctx: HouseLocatorContext | None = None,
                      locator_receipts: list[Row] | None = None) -> list[Row]:
    """One sheet per entry that has steps. Returns what each page shows."""
    pages: list[Row] = []
    plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
    for row in entries:
        page = first_page + len(pages)
        run = 1000 * (row["platform_depth_m"] + sum(s["depth_m"] for s in row["steps"]))
        high = 1000 * (max(row["floor_m"], row["platform_m"]) - row["ground_m"]) + 150
        cut = fit_scale(INSIDE + run + OUTSIDE, high, (plan_w - 72) * mm, 62 * mm)
        plan = fit_scale(1000 * row["width_m"], run + 150, (plan_w - 40) * mm, (plan_h - high / cut - 74) * mm)
        area, side, typo = detail_sheet(c, size, audit_tag, page, ("แบบขยายบันไดทางเข้า", "ENTRY STAIR DETAIL"),
                                        f"1:{cut} / 1:{plan}", project_name, project_code)
        x, y, full, height = area
        c.saveState()
        draw_go_eng_view_title(c, x, y + height, "รูปตัดบันไดทางเข้า", "ENTRY SECTION", f"1:{cut}", typo, max_width=full)
        base = y + height - 16 * mm - (high - 150) * mm / cut
        _entry_section(DetailView(c, typo, (x + 16 * mm, base), (-INSIDE, 1000 * row["ground_m"]), cut), row)
        top = base - 20 * mm
        draw_go_eng_view_title(c, x, top, "แปลนบันไดทางเข้า", "ENTRY PLAN", f"1:{plan}", typo, max_width=full)
        _entry_plan(DetailView(c, typo, (x + 16 * mm, top - 12 * mm - 150 * mm / plan), (0, 0), plan), row)
        c.restoreState()
        levels = [("ดิน", row["ground_m"], None),
                  *((s["code"], s["top_m"], s["depth_m"]) for s in reversed(row["steps"])),
                  (f"{row['code']}-PLATFORM", row["platform_m"], row["platform_depth_m"])]
        free = detail_panel(c, side, typo, [{
            "section_title": "ระดับและขนาดขั้น", "headers": ("รหัส", "ระดับ (ม.)", "ลูกตั้ง (มม.)", "ลูกนอน (มม.)"),
            "col_ratios": (0.34, 0.22, 0.22, 0.22),
            "rows": [(name, level_text(1000 * level), "-" if not i else f"{1000 * row['rises_m'][i - 1]:.0f}",
                      "-" if depth is None else f"{1000 * depth:.0f}") for i, (name, level, depth) in enumerate(levels)],
        }], entry_notes(row))
        if locator_ctx is not None:
            place: Any = {"sheet_no": f"A-11/{page}", "floor_number": 1, "target_codes": [row["code"]]}
            context = _with_target(locator_ctx, row, 1)
            receipt = (draw_house_locator(c, (side[0], side[1], side[2], min(free, KEY_PLAN)), context, **place)
                       if free > 30 * mm else draw_chrome_house_locator(c, size, context, **place))
            if locator_receipts is not None:
                locator_receipts.append(receipt)
        pages.append({"page": page, "scale": cut, "plan_scale": plan, **row})
    return pages
