"""A-12 sheets with the coloured 3D cut of each building section.

The model package reads drawing helpers from this package, so it is imported
when a sheet is drawn and not when the generators are registered.
"""
from __future__ import annotations

import io
import math
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_PRIMARY,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    humanize_direction,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen.canvas import Canvas

if TYPE_CHECKING:
    from app.services.bim_lapin.section_cut_mesh import SectionCut

SECTIONS_PER_SHEET = 2
_IMAGE_PX = 1500
_CODE_LABELS = (("footing", "ฐานราก"), ("pedestal", "ตอม่อ"), ("beam", "คาน"))
_UNKNOWN_WALL = "wall_unspecified"
_WALL_TYPES = {
    "wall_brick_150_nonbearing": "ผนังก่ออิฐไม่รับน้ำหนัก", "wall_brick_100": "ผนังก่ออิฐ",
    "stairwell_exterior_enclosure": "ผนังปิดโถงบันได",
}
_ROOF_MATERIALS = {"metal_sheet": "เมทัลชีท", "metal_sheet_solar_ready": "เมทัลชีท"}

Rect = tuple[float, float, float, float]


def model_section_cuts(ancillary: Mapping[str, Any], scene: Mapping[str, Any]) -> list[SectionCut]:
    """Use the frozen section lines of a Civil V2 run. Earlier runs keep their sheet set."""
    from app.services.bim_lapin.section_cut_mesh import section_cuts

    if not ancillary.get("structural_grids_v2"):
        return []
    return section_cuts(ancillary.get("section_lines") or [], scene["grids"],
                        [storey["elevation_m"] for storey in scene["storeys"]])


def pipe_crossings(scene: Mapping[str, Any], cut: SectionCut) -> list[str]:
    """Name each pipe that passes through the cut, with its size and centre level there."""
    (x0, y0), (ax, ay), (vx, vy) = cut.start, cut.along, cut.view
    rows = [pipe for pipe in (scene.get("sanitary") or {}).get("pipes", [])
            if pipe["basis"] == "source_xyz_centerline"]
    crossings = []
    for pipe in [*rows, *(scene.get("site_routes") or [])]:
        points = [((x - x0) * ax + (y - y0) * ay, (x - x0) * vx + (y - y0) * vy, z) for x, y, z in pipe["points"]]
        for (s0, d0, z0), (s1, d1, z1) in zip(points, points[1:], strict=False):
            # A pipe that ends on the plane counts once. A pipe that runs in the plane is not cut.
            if (d0 < 0) == (d1 < 0):
                continue
            ratio = d0 / (d0 - d1)
            station, level = s0 + ratio * (s1 - s0), z0 + ratio * (z1 - z0)
            if -1e-6 <= station <= cut.length + 1e-6:
                crossings.append((round(station, 4), f"{pipe['id']} DN{pipe['dn_mm']:g} {level:+.3f}"))
    return [text for _, text in sorted(crossings)]


def cut_specifications(
    scene: Mapping[str, Any], roof_rows: Sequence[Mapping[str, Any]], reports: Sequence[Mapping[str, Any]],
) -> dict[str, str]:
    """State the known type of each cut material. A missing type is named as missing."""
    cut = {key: {identity for report in reports for identity in report["elements"].get(key, ())}
           for key in ("wall", "gable_wall", "slab", "roof")}
    notes: dict[str, list[str]] = {}
    slabs = sorted({round(float(row["thickness_m"]) * 1000) for row in scene["slabs"] if str(row["id"]) in cut["slab"]})
    if slabs:
        notes["cut_concrete"] = [f"พื้นหนา {'/'.join(map(str, slabs))} มม."]
    walls = [row for row in scene["walls"] if str(row["id"]) in cut["wall"]]
    types = sorted({f"{_WALL_TYPES.get(row['wall_type_code'], row['wall_type_code'])} "
                    f"หนา {round(float(row['thickness_m']) * 1000)} มม." for row in walls
                    if row["wall_type_code"] != _UNKNOWN_WALL})
    untyped = any(row["wall_type_code"] == _UNKNOWN_WALL for row in walls) or bool(cut["gable_wall"])
    if walls or untyped:
        notes["cut_masonry"] = [*types, *(["บางส่วนยังไม่ระบุชนิดผนัง" if types else "ยังไม่ระบุชนิดผนัง"] if untyped else [])]
    planes = {identity.partition(":")[0] for identity in cut["roof"]}
    roofs = sorted({f"{row.get('plane_label') or 'หลังคา'} "
                    f"{_ROOF_MATERIALS.get(str(row.get('material')), row.get('material') or 'ยังไม่ระบุวัสดุ')} "
                    f"{float(row['slope_deg']):g}\N{DEGREE SIGN}"
                    for row in roof_rows if str(row.get("id")) in planes})
    if roofs:
        notes["cut_roof"] = roofs
    boards = sorted({code for report in reports for code in report["codes"].get("ceiling", ())})
    if boards:
        notes["cut_board"] = boards
    return {key: ", ".join(rows) for key, rows in notes.items()}


def _legend(
    c: Canvas, x: float, top: float, width: float, materials: Sequence[str], notes: Mapping[str, str], typo: Any,
) -> float:
    from app.services.bim_lapin.section_cut_mesh import CUT_MATERIALS

    regular, bold = get_pdf_font_name(), get_pdf_font_name(bold=True)
    size, swatch = typo.min_label, 5.0 * mm
    leading = size * 1.3
    c.saveState()
    c.setFont(bold, typo.section_heading)
    c.setFillColor(ACCENT_NAVY)
    c.drawString(x, top - typo.section_heading, "สีของผิวที่ถูกตัด (CUT MATERIALS)")
    cursor = top - typo.section_heading * 1.9
    for material in CUT_MATERIALS:
        if material.key not in materials:
            continue
        note = notes.get(material.key)
        lines = simpleSplit(material.label + (f": {note}" if note and ":" not in material.label
                                              else f" ({note})" if note else ""),
                            regular, size, width - swatch - 2.5 * mm)
        c.setFillColor(Color(*material.rgb))
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.5)
        c.rect(x, cursor - swatch, swatch, swatch, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.setFont(regular, size)
        for index, line in enumerate(lines):
            c.drawString(x + swatch + 2.5 * mm, cursor - size - index * leading, line)
        cursor -= max(swatch + 1.5 * mm, len(lines) * leading + 1.2 * mm)
    c.restoreState()
    return float(cursor - 2 * mm)


def draw_section_cut_sheets(
    c: Canvas, scene: dict[str, Any], cuts: Sequence[SectionCut], roof_rows: Sequence[Mapping[str, Any]],
    *, first_number: int, open_sheet: Callable[[int, str, str], tuple[Rect, Rect, Any]],
) -> list[dict[str, Any]]:
    """Draw the cuts from the top down, two to a sheet, and return what each one shows."""
    from app.services.bim_lapin.preview_renderer import render_scene_preview_png

    shown = []
    for offset in range(0, len(cuts), SECTIONS_PER_SHEET):
        group = cuts[offset:offset + SECTIONS_PER_SHEET]
        number = first_number + offset // SECTIONS_PER_SHEET
        (x, y, w, h), (sx, sy, sw, sh), typo = open_sheet(
            number, "ภาพตัดสามมิติคู่รูปตัดอาคาร", "3D BUILDING SECTIONS")
        gap = 3 * mm
        cell = (h - gap * (len(group) - 1)) / len(group)
        reports = []
        for index, cut in enumerate(group):
            report: dict[str, Any] = {}
            picture_w, picture_h = w - 4 * mm, cell - 13 * mm
            png = render_scene_preview_png(
                scene, mode="technical_hidden_line", width=_IMAGE_PX, height=math.ceil(_IMAGE_PX * picture_h / picture_w),
                elevation_deg=8.0, show_site=False, supersample=2, section=cut, section_report=report,
            )
            bottom = y + h - cell * (index + 1) - gap * index
            order = offset + index + 1
            c.saveState()
            c.setStrokeColor(BORDER_SUBTLE)
            c.rect(x, bottom, w, cell)
            c.setFillColor(ACCENT_NAVY)
            c.setFont(get_pdf_font_name(bold=True), 12)
            direction = humanize_direction(cut.direction) if cut.direction else ""
            c.drawString(x + 4 * mm, bottom + cell - 7 * mm,
                         f"รูปตัด {cut.section_id}  ·  ตัดที่ {cut.place}  ·  {direction}  ·  คู่กับ A6 แผ่นที่ {order}")
            c.drawImage(ImageReader(io.BytesIO(png)), x + 2 * mm, bottom + 2 * mm, width=picture_w,
                        height=picture_h, preserveAspectRatio=True, anchor="c")
            c.restoreState()
            pipes = pipe_crossings(scene, cut)
            reports.append({**report, "pipes": pipes})
            shown.append({"section_id": cut.section_id, "sheet": f"A-12/{number}", "place": cut.place,
                          "view_direction": cut.direction, "materials": report["materials"], "codes": report["codes"],
                          "pipes": pipes})
        materials = {key for report in reports for key in report["materials"]}
        cursor = _legend(c, sx, sy + sh, sw, sorted(materials), cut_specifications(scene, roof_rows, reports), typo)
        rows = [(cut.section_id, label, ", ".join(report["codes"].get(kind) or ["ไม่ถูกตัด"]))
                for cut, report in zip(group, reports, strict=True) for kind, label in _CODE_LABELS]
        rows += [(cut.section_id, "ท่อ", ", ".join(report["pipes"]) or "ไม่ถูกตัด")
                 for cut, report in zip(group, reports, strict=True)]
        cursor = draw_go_eng_panel_table(
            c, sx, cursor, sw, section_title="ชิ้นส่วนที่ถูกตัด (CUT MEMBERS)", headers=("รูปตัด", "ชิ้นส่วน", "รหัส"),
            rows=rows, col_ratios=(.19, .25, .56), typo=typo, min_y=sy + 2 * mm, require_complete=True,
        )
        draw_go_eng_panel_notes(
            c, sx, cursor - 2 * mm, sw, section_title="การอ่านภาพ", typo=typo, min_y=sy + 2 * mm,
            notes=["ใช้แนวตัดและทิศมองเดียวกับ A6 ระยะและระดับให้ยึดตาม A6",
                   "เสาเข็มที่ยังไม่มีความยาวแสดงเพียงช่วงบน",
                   "ท่อแสดงรหัส ขนาด และระดับแกนท่อที่แนวตัด (ม.)",
                   "แบบเบื้องต้น ห้ามใช้ก่อสร้าง รอวิศวกรตรวจสอบ"],
        )
    return shown
