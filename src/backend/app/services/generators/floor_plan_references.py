"""Where the reader of the floor plan goes next: elevation, section and detail sheets, and the ceiling of each room."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from reportlab.lib.colors import white
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry

from app.services.generators.architectural_plan_geometry import elevation_facades
from app.services.generators.base import GeneratorInput
from app.services.generators.ceiling_finish_model import ceiling_tags, exposure_label, read_ceiling_finish
from app.services.generators.pdf_design_system import ACCENT_NAVY, INK_PRIMARY
from app.services.generators.section_foundations import _looking

Point = tuple[float, float]
PLAN_SIDE = {"SOUTH": "bottom", "NORTH": "top", "WEST": "left", "EAST": "right"}
EXPOSED = {"EXPOSED SLAB": "ท้องพื้นเปลือย", "OPEN TERRACE": "เปิดโล่ง"}
WET_ROOMS = frozenset({"bathroom", "toilet", "shower"})
INDEX_FONT_PT = 9.0


def room_ceilings(source: GeneratorInput) -> dict[str, str]:
    """Ceiling code and height of every room, written as on E3. Empty when the Run holds no ceiling."""
    composition = source.dxf_composition
    if composition is None:
        return {}
    spec = source.spec_json if isinstance(source.spec_json, dict) else {}
    # E3 checks the whole ceiling register. The plan only repeats what each room holds.
    finishes = {str(room.get("id")): finish for floor in composition.floors for room in floor.rooms
                if (finish := read_ceiling_finish(room, floor.floor_id, spec_id=source.spec_id)) is not None}
    if not finishes:
        return {}
    tags = ceiling_tags(finishes)
    humid = {str(row["room_id"]) for row in spec.get("preliminary_ceiling_parameter_register") or []
             if (row.get("catalog_source") or {}).get("environment") == "interior_humid"}
    result = {}
    for floor in composition.floors:
        for room in floor.rooms:
            key = str(room.get("id"))
            finish = finishes.get(key)
            if finish is None:
                result[key] = EXPOSED.get(exposure_label(room), "ไม่มีข้อมูล")
                continue
            text = f"{tags[finish.material_ref]}{'-M' if key in humid else ''} {finish.height_mm / 1000:.2f}"
            if finish.drops:
                text += f" คาน {min(drop.height_mm for drop in finish.drops) / 1000:.2f}"
            result[key] = text
    return result


def elevation_pages(floors: list[Any]) -> dict[str, int]:
    """Page of A2 for each side of the plan. A plan whose walls cannot make an elevation has no symbol."""
    try:
        facades = elevation_facades(floors)
    except (KeyError, TypeError, ValueError):
        return {}
    return {PLAN_SIDE[facade.direction]: page for page, facade in enumerate(facades, 1)}


def section_view(start: Point, end: Point, view_direction: str) -> Point:
    """Unit direction the reader of the section looks, by the same rule as A6."""
    length = math.dist(start, end)
    return _looking(view_direction) or (-(end[1] - start[1]) / length, (end[0] - start[0]) / length)


def index_entries(sections: Sequence[str], rooms: Sequence[Any], *, stairs: bool, elevations: bool) -> list[str]:
    lines = [f"รูปตัด {name}: A6 แผ่น {page}" for page, name in enumerate(sections, 1)]
    if elevations:
        lines.append("รูปด้าน: A2 แผ่นตามเลข")
    lines.append("ระยะตั้งบาน" + (" บันได" if stairs else "") + ": A-11")
    if any(str(getattr(room, "room_type", "")).lower() in WET_ROOMS for room in rooms):
        lines.append("ขยายห้องน้ำ: PIPE-LAYOUT")
    return lines


def draw_sheet_index(c: pdf_canvas.Canvas, x: float, y: float, width: float, lines: Sequence[str],
                     pages: dict[str, int], fonts: tuple[str, str]) -> bool:
    """Elevation symbol and reading list in the free corner of the panel. Draws nothing when a line would be cut."""
    radius = 11.0 * mm
    symbol = 2 * radius + 3.0 * mm if pages else 0.0
    regular, bold = fonts
    if any(stringWidth(line, regular, INDEX_FONT_PT) > width - symbol for line in lines):
        return False
    c.saveState()
    if pages:
        cx, cy = x + radius, y + radius
        c.setStrokeColor(ACCENT_NAVY)
        c.setFillColor(white)
        c.setLineWidth(0.8)
        c.circle(cx, cy, 5.0 * mm, fill=1, stroke=1)
        for side, page in pages.items():
            # Each arrow stands on the side it names and points at the house, the way that elevation is viewed.
            ox, oy = {"top": (0, 1), "bottom": (0, -1), "left": (-1, 0), "right": (1, 0)}[side]
            tip, base = 5.0 * mm, 10.5 * mm
            path = c.beginPath()
            path.moveTo(cx + ox * tip, cy + oy * tip)
            path.lineTo(cx + ox * base - oy * 4.2 * mm, cy + oy * base + ox * 4.2 * mm)
            path.lineTo(cx + ox * base + oy * 4.2 * mm, cy + oy * base - ox * 4.2 * mm)
            path.close()
            c.setFillColor(ACCENT_NAVY)
            c.drawPath(path, fill=1, stroke=0)
            c.setFillColor(white)
            c.setFont(bold, INDEX_FONT_PT)
            c.drawCentredString(cx + ox * 8.7 * mm, cy + oy * 8.7 * mm - INDEX_FONT_PT * 0.36, str(page))
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, INDEX_FONT_PT)
        c.drawCentredString(cx, cy - INDEX_FONT_PT * 0.36, "A2")
    c.setFillColor(INK_PRIMARY)
    c.setFont(regular, INDEX_FONT_PT)
    top = y + radius + len(lines) * INDEX_FONT_PT * 0.75
    for index, line in enumerate(lines):
        c.drawString(x + symbol, top - (index + 0.75) * INDEX_FONT_PT * 1.5, line)
    c.restoreState()
    return True


def furniture_gaps(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Narrow places held by furniture or a column. Doorways already carry their own size."""
    found: dict[tuple[int, ...], Mapping[str, Any]] = {}
    for row in rows:
        if row.get("gap_mm") and any(name != "ผนัง" for name in row["between"]):
            found.setdefault(tuple(value for point in row["gap_mm"] for value in point), row)
    return list(found.values())


def walk_note(rows: Sequence[Mapping[str, Any]]) -> str | None:
    """One line on the narrowest way through the furnished floor."""
    if not rows:
        return None
    if blocked := [str(row["room"]) for row in rows if row["clear_mm"] <= 0]:
        return f"ตรวจ: วางเครื่องเรือนแล้วเข้าไม่ถึง {', '.join(blocked)}"
    least = min(rows, key=lambda row: row["clear_mm"])
    place = " ".join(name for name in least["between"] if name != "ผนัง")
    return (f"เดินได้หลังวางเครื่องเรือน แคบสุด {least['clear_mm'] / 1000:.2f} ม. "
            + (f"ข้าง{place}" if place else "ที่ช่องผนังหรือประตู"))


def draw_furniture_gaps(
    c: Any, gaps: Sequence[Mapping[str, Any]], paper: Callable[[tuple[float, float]], tuple[float, float]],
    font: str, taken: Sequence[BaseGeometry],
) -> list[Polygon]:
    """Mark each gap with a line from body to body and its clear width beside it."""
    labels: list[Polygon] = []
    for row in gaps:
        (x0, y0), (x1, y1) = (paper((float(x), float(y))) for x, y in row["gap_mm"])
        text, size = f"เดิน {row['clear_mm'] / 1000:.2f}", 9.0
        half = c.stringWidth(text, font, size) / 2 + 1.0
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        places = [box(cx + dx - half, cy + dy - 3.5, cx + dx + half, cy + dy + 6.5)
                  for reach in (8, 14, 20, 28) for dx, dy in ((0, reach), (0, -reach - 3), (half + reach, 0), (-half - reach, 0))]
        spot = next((area for area in places if not any(area.intersects(other) for other in (*taken, *labels))), places[0])
        left, bottom, _right, _top = spot.bounds
        c.saveState()
        c.setStrokeColorRGB(0.72, 0.18, 0.12)
        c.setFillColorRGB(0.72, 0.18, 0.12)
        c.setLineWidth(0.8)
        c.line(x0, y0, x1, y1)
        for x, y in ((x0, y0), (x1, y1)):
            c.circle(x, y, 1.3, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.rect(left, bottom, 2 * half, 10.0, fill=1, stroke=0)
        c.setFillColorRGB(0.72, 0.18, 0.12)
        c.setFont(font, size)
        c.drawString(left + 1.0, bottom + 2.8, text)
        c.restoreState()
        labels.append(spot)
    return labels
