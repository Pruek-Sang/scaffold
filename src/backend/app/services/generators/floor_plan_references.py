"""Where the reader of the floor plan goes next: elevation, section and detail sheets, and the ceiling of each room."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from reportlab.lib.colors import white
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry

from app.services.generators.arch_furniture_layout import CAR_SIZE_M, build_room_furniture_layout
from app.services.generators.architectural_plan_geometry import elevation_facades
from app.services.generators.base import GeneratorInput
from app.services.generators.ceiling_finish_model import ceiling_tags, exposure_label, read_ceiling_finish
from app.services.generators.pdf_design_system import ACCENT_NAVY, INK_PRIMARY
from app.services.generators.section_foundations import _looking

Point = tuple[float, float]
PLAN_SIDE = {"SOUTH": "bottom", "NORTH": "top", "WEST": "left", "EAST": "right"}
EXPOSED = {"EXPOSED SLAB": "ท้องพื้นเปลือย", "OPEN TERRACE": "เปิดโล่ง"}
WET_ROOMS = frozenset({"bathroom", "toilet", "shower"})
INDEX_FONT_PT = 10.0
SYMBOL_MM, HUB_MM, HALF_BASE_MM = 11.5, 5.0, 4.6  # Reach, hub and half arrow width of the elevation symbol.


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
    # Match draw_section_views even when a room swap changes the input order.
    ordered_sections = sorted(sections, key=lambda name: str(name or ""))
    lines = [f"รูปตัด {name}: A6 แผ่น {page}" for page, name in enumerate(ordered_sections, 1)]
    if elevations:
        lines.append("รูปด้าน: A2 แผ่นตามเลข")
    lines.append("ระยะตั้งบาน" + (" บันได" if stairs else "") + ": A-11")
    if any(str(getattr(room, "room_type", "")).lower() in WET_ROOMS for room in rooms):
        lines.append("ขยายห้องน้ำ: PIPE-LAYOUT")
    return lines


def draw_elevation_symbol(c: pdf_canvas.Canvas, cx: float, cy: float, pages: dict[str, int], bold: str) -> None:
    """The A2 page of each side around one hub, with every arrow pointing at the house."""
    radius, hub, half_base = SYMBOL_MM * mm, HUB_MM * mm, HALF_BASE_MM * mm
    c.setStrokeColor(ACCENT_NAVY)
    c.setFillColor(white)
    c.setLineWidth(0.8)
    c.circle(cx, cy, hub, fill=1, stroke=1)
    for side, page in pages.items():
        # Each arrow stands on the side it names and points at the house, the way that elevation is viewed.
        ox, oy = {"top": (0, 1), "bottom": (0, -1), "left": (-1, 0), "right": (1, 0)}[side]
        tip, base = hub, radius
        path = c.beginPath()
        path.moveTo(cx + ox * tip, cy + oy * tip)
        path.lineTo(cx + ox * base - oy * half_base, cy + oy * base + ox * half_base)
        path.lineTo(cx + ox * base + oy * half_base, cy + oy * base - ox * half_base)
        path.close()
        c.setFillColor(ACCENT_NAVY)
        c.drawPath(path, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont(bold, INDEX_FONT_PT)
        c.drawCentredString(cx + ox * 9.4 * mm, cy + oy * 9.4 * mm - INDEX_FONT_PT * 0.36, str(page))
    c.setFillColor(ACCENT_NAVY)
    c.setFont(bold, INDEX_FONT_PT)
    c.drawCentredString(cx, cy - INDEX_FONT_PT * 0.36, "A2")


def draw_sheet_index(c: pdf_canvas.Canvas, x: float, y: float, width: float, lines: Sequence[str],
                     pages: dict[str, int], fonts: tuple[str, str]) -> bool:
    """Elevation symbol and reading list in the free corner of the panel. Draws nothing when a line would be cut."""
    # The caller reserves 36 mm for north. Stay between 4 and 34 mm above the panel base.
    height = 30.0 * mm
    leading = 1.4 * INDEX_FONT_PT
    radius, hub, half_base = SYMBOL_MM * mm, HUB_MM * mm, HALF_BASE_MM * mm
    gap = 1.5 * mm
    symbol = 2 * radius + gap if pages else 0.0
    regular, bold = fonts
    if not lines or width <= symbol or len(lines) * leading > height:
        return False

    # The horizontal arrows occupy only the middle of the symbol. A wide outer
    # row can start beside the vertical arrow, clear of its base and the hub.
    rows = lines
    offsets = [symbol] * len(lines)
    for i, line in enumerate(lines):
        extent = stringWidth(line, regular, INDEX_FONT_PT)
        if extent <= width - symbol:
            continue
        centre = abs(i - (len(lines) - 1) / 2) * leading
        corner = radius + half_base + gap
        if pages and centre - leading / 2 >= hub + gap and extent <= width - corner:
            offsets[i] = corner
            continue
        # For longer labels, wrap in the straight column. Recentring changes
        # which rows are clear of the arrows, so discard the previous offsets.
        available = width - symbol
        rows = [part for label in lines for part in simpleSplit(label, regular, INDEX_FONT_PT, available)]
        if len(rows) * leading > height or any(
            stringWidth(part, regular, INDEX_FONT_PT) > available for part in rows
        ):
            return False
        offsets = [symbol] * len(rows)
        break

    c.saveState()
    if pages:
        draw_elevation_symbol(c, x + radius, y + height / 2, pages, bold)
    c.setFillColor(INK_PRIMARY)
    c.setFont(regular, INDEX_FONT_PT)
    top = y + (height + len(rows) * leading) / 2
    for index, row in enumerate(rows):
        c.drawString(x + offsets[index], top - (index + 0.75) * leading, row)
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


def furniture_sizes(pieces: Sequence[Mapping[str, Any]]) -> str | None:
    """The assumed sizes of the furniture drawn on this floor, for the reading key."""
    names = {"Bed": "เตียง", "Sofa": "โซฟา", "Armchair": "เก้าอี้เดี่ยว", "Dining Table": "โต๊ะอาหาร"}
    texts = []
    for drawn, name in names.items():
        sizes = {tuple(sorted((piece["width_m"], piece["depth_m"]))) for piece in pieces if piece["name"] == drawn}
        texts += [f"{name} {' และ '.join(f'{a:.2f}×{b:.2f}' for a, b in sorted(sizes))}"] if sizes else []
    return f"เครื่องเรือนขนาดสมมติ (ม.): {' '.join(texts)}" if texts else None


def furniture_problems(
    rooms: Sequence[Any], pieces: Sequence[Mapping[str, Any]], columns: Sequence[tuple[str, BaseGeometry]] = (),
) -> list[str]:
    """Rooms that ordinary furniture does not fit once the doors and the way through stay clear."""
    needed = {"bed": ("bed", 0.0, "เตียง 0.90 ม."), "living": ("sofa", 1.5, "โซฟา 1.50 ม."),
              "dining": ("dining_table", 0.0, "โต๊ะอาหาร 0.80 ม.")}
    problems = []
    for room in rooms:
        for role, (category, least, text) in needed.items():
            if role not in str(room.room_type).lower():
                continue
            sizes = [max(piece["width_m"], piece["depth_m"]) for piece in pieces
                     if piece["category"] == category and str(piece["room_id"]) == str(room.room_id)]
            if not sizes or max(sizes) < least:
                problems.append(f"ตรวจ: {room.name} วาง{text} ไม่ได้โดยไม่ขวางทาง")
    for label, shape in columns:
        hit = [str(piece["name"]) for piece in pieces if box(*(1000 * value for value in (
            piece["x_m"], piece["y_m"], piece["x_m"] + piece["width_m"], piece["y_m"] + piece["depth_m"],
        ))).intersection(shape).area > 100]
        if hit:
            problems.append(f"ตรวจ: {hit[0]} ในแบบ 3 มิติซ้อนเสา {label}")
    return problems


def car_space(
    rooms: Sequence[Any], walls: Sequence[Mapping[str, Any]], columns: Sequence[tuple[str, BaseGeometry]],
) -> str | None:
    """Free width beside the assumed cars of a carport, to a wall or column and between two cars."""
    solids = [LineString([(float(wall[f"{end}_x_mm"]), float(wall[f"{end}_y_mm"])) for end in ("start", "end")])
              .buffer(float(wall.get("thickness_mm") or 0) / 2, cap_style="flat") for wall in walls]
    solids += [shape for _label, shape in columns]
    for room in rooms:
        cars = [box(*(1000 * value for value in (
                    piece.x_m, piece.y_m, piece.x_m + piece.width_m, piece.y_m + piece.depth_m)))
                for piece in build_room_furniture_layout(
                    room_id=str(room.room_id), room_type=str(room.room_type), x_m=float(room.x), y_m=float(room.y),
                    width_m=float(room.width), depth_m=float(room.length)) if piece.category == "car_outline"]
        if not cars:
            continue
        beside = min((car.distance(shape) for car in cars for shape in solids), default=None)
        text = f"รถสมมติ {CAR_SIZE_M[0]:.2f}×{CAR_SIZE_M[1]:.2f} ม."
        if beside is not None:
            text += f" ห่างผนังหรือเสา {beside / 1000:.2f} ม."
        if len(cars) > 1:
            text += f" ระหว่างรถ {cars[0].distance(cars[1]) / 1000:.2f} ม."
        return text
    return None


def draw_furniture_gaps(
    c: Any, gaps: Sequence[Mapping[str, Any]], paper: Callable[[tuple[float, float]], tuple[float, float]],
    font: str, taken: Sequence[BaseGeometry],
) -> list[Polygon]:
    """Mark each gap with a line from body to body and its clear width beside it."""
    labels: list[Polygon] = []
    for row in gaps:
        (x0, y0), (x1, y1) = (paper((float(x), float(y))) for x, y in row["gap_mm"])
        text, size = f"เดิน {row['clear_mm'] / 1000:.2f}", 10.0
        half = c.stringWidth(text, font, size) / 2 + 1.0
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        places = [box(cx + dx - half, cy + dy - 3.5, cx + dx + half, cy + dy + 7.5)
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
        c.rect(left, bottom, 2 * half, 11.0, fill=1, stroke=0)
        c.setFillColorRGB(0.72, 0.18, 0.12)
        c.setFont(font, size)
        c.drawString(left + 1.0, bottom + 2.8, text)
        c.restoreState()
        labels.append(spot)
    return labels
