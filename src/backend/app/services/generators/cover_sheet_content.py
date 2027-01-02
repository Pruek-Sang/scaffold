"""Contents of A-00: names and sheet counts of the index, the four outside views and the symbols the plans really use."""

from __future__ import annotations

import io
import math
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any
from zipfile import BadZipFile, ZipFile

from app.services.generators.floor_plan_references import draw_elevation_symbol
from app.services.generators.pdf_design_system import ACCENT_NAVY, BORDER_LIGHT, INK_PRIMARY, INK_SECONDARY, SURFACE_ZEBRA
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

DISCIPLINES = {
    "A": "สถาปัตยกรรม", "S": "โครงสร้าง", "E": "ไฟฟ้า", "SN": "สุขาภิบาล", "BIM": "แบบจำลอง 3 มิติ",
    "CAD": "ไฟล์สำหรับ AutoCAD", "QA": "ผลตรวจแบบ",
}
# Every document of a Run. The order is the reading order of the index.
DOCUMENTS: dict[str, tuple[str, str]] = {
    "A-00": ("A", "ปก สารบัญ และมุมมองรอบบ้าน"),
    "OWNER-SUMMARY": ("A", "สรุปสำหรับเจ้าของบ้าน"),
    "X3": ("A", "ผังบริเวณและผังวางอาคาร"),
    "FLR-PLAN-PDF": ("A", "ผังพื้น"),
    "A7": ("A", "ผังและรายละเอียดหลังคา"),
    "A2": ("A", "รูปด้าน"),
    "A6": ("A", "รูปตัด"),
    "A-11": ("A", "ประตู หน้าต่าง บันได ผังกระเบื้อง รูปด้านผนัง ข้อกำหนดทั่วไป"),
    "A-12": ("A", "ภาพตัด 3 มิติ"),
    "A-24": ("A", "เสาเอ็นและทับหลัง"),
    "A3": ("A", "ตารางประตู"),
    "A4": ("A", "ตารางหน้าต่าง"),
    "BOQ-ARCH": ("A", "ปริมาณงานสถาปัตยกรรม"),
    "BOQ-DW": ("A", "ปริมาณงานประตูหน้าต่าง"),
    "C4": ("S", "ผังฐานรากและโครงสร้าง"),
    "C3": ("S", "การรวมน้ำหนักบรรทุก"),
    "STR-CALC": ("S", "รายการคำนวณโครงสร้าง"),
    "REBAR-SCHEDULE": ("S", "ตารางเหล็กเสริม"),
    "BOQ-CONC": ("S", "ปริมาณงานโครงสร้าง"),
    "E3": ("E", "ผังแสงสว่างและฝ้าเพดาน"),
    "E4": ("E", "ผังเต้ารับ"),
    "SLD": ("E", "ผังเส้นเดียวไฟฟ้า"),
    "LOAD-SCHEDULE": ("E", "ตารางโหลดไฟฟ้า"),
    "BOQ-ELEC": ("E", "ปริมาณงานไฟฟ้า"),
    "PIPE-LAYOUT": ("SN", "ผังท่อและแบบขยายห้องน้ำ"),
    "FIXTURE-SCHEDULE": ("SN", "ตารางสุขภัณฑ์"),
    "PUMP-CALC": ("SN", "รายการคำนวณปั๊มน้ำ"),
    "BOQ-SAN": ("SN", "ปริมาณงานสุขาภิบาล"),
    "BIM-MODEL": ("BIM", "แบบจำลอง IFC"),
    "FLR-PLAN-DXF": ("CAD", "แบบ DXF"),
    "X2": ("QA", "รายงานผลตรวจ"),
    "ASSUMPTION-REGISTER": ("QA", "ค่าสมมติและที่มาของราคา"),
}


def issued_sheets(content: bytes, file_format: str) -> int | None:
    """Pages of a PDF, sheets of a workbook or drawings of a DXF archive. Other files have no sheets."""
    try:
        if file_format == "pdf":
            return len(PdfReader(io.BytesIO(content)).pages)
        if file_format in {"xlsx", "zip"}:
            pattern = r"xl/worksheets/[^/]+\.xml" if file_format == "xlsx" else r".+\.dxf"
            with ZipFile(io.BytesIO(content)) as archive:
                return sum(re.fullmatch(pattern, name, re.IGNORECASE) is not None for name in archive.namelist())
    except (PyPdfError, BadZipFile):
        return None
    return None


INDEX_HEADERS = ("หมวด", "รหัส", "ชื่อแบบ", "แผ่น", "ไฟล์")
IndexRow = tuple[str, str, str, str, str]


def index_rows(files: Iterable[tuple[str, str]], sheets: Mapping[str, int | None]) -> list[IndexRow]:
    """Discipline, code, title, sheets and file. Files of one DXF archive are single drawings in a package."""
    order = {code: at for at, code in enumerate(DOCUMENTS)}
    rows: list[IndexRow] = []
    for code, name in sorted(files, key=lambda file: order.get(file[0], len(order))):
        letter, title = DOCUMENTS.get(code, ("-", "-"))
        count = 1 if name.lower().endswith(".dxf") else sheets.get(code)
        rows.append((letter, code, title, "–" if count is None else str(count), name))
    return rows


def index_layout(files: Iterable[tuple[str, str]]) -> tuple[tuple[int, ...], tuple[float, ...]]:
    """Printed columns and their widths. The long paths of a package carry the code, so its column makes room for them."""
    if any("/" in name for _code, name in files):
        return (0, 2, 3, 4), (0.07, 0.30, 0.07, 0.56)
    return (0, 1, 2, 3, 4), (0.08, 0.24, 0.32, 0.08, 0.28)


WORKBOOK_SHEETS_NOTE = "จำนวนแผ่นของไฟล์ Excel นับรวมชีตที่ซ่อนไว้"


def draw_workbook_note(c: pdf_canvas.Canvas, right: float, baseline: float, names: Iterable[str], font: str,
                       size: float) -> None:
    """Say beside the list title that workbook counts hold hidden sheets, when these rows name a workbook."""
    if any(name.lower().endswith(".xlsx") for name in names):
        c.setFont(font, size)
        c.setFillColor(INK_SECONDARY)
        c.drawRightString(right, baseline, WORKBOOK_SHEETS_NOTE)


def discipline_rows(files: Iterable[tuple[str, str]]) -> list[tuple[str, str, str]]:
    letters = [DOCUMENTS[code][0] for code, _name in files if code in DOCUMENTS]
    return [(letter, name, str(letters.count(letter)) if letter in letters else "ไม่มีในชุดนี้")
            for letter, name in DISCIPLINES.items()]


def missing_note(files: Iterable[tuple[str, str]]) -> str | None:
    """Documents a Run normally has that this set does not carry."""
    present = {code for code, _name in files}
    missing = [code for code in DOCUMENTS if code not in present]
    return f"ไม่มีในชุดนี้ {len(missing)} รายการ: {', '.join(missing)}" if missing else None


def room_area_note(geometry: Mapping[str, Any]) -> str:
    """Total of the room areas of this Run, with the parking and terrace share told apart."""
    areas = [(str(room.get("room_type")), float(room.get("area_sqm") or 0)) for room in geometry.get("rooms") or []]
    if not areas or any(area <= 0 for _kind, area in areas):
        return ""
    outside = sum(area for kind, area in areas if kind in {"parking", "carport", "garage", "terrace", "balcony"})
    note = f"   |   พื้นที่ห้องรวม: {sum(area for _kind, area in areas):.2f} ตร.ม."
    return note + (f" รวมที่จอดรถและระเบียง {outside:.2f}" if outside else "")


def view_angles(scene: Mapping[str, Any], site: Any) -> list[tuple[str, float]]:
    """Camera bearings of the four corners, the corner of the parking first when it stands on the road side."""
    front = -90.0
    vertices = list(getattr(site, "vertices", None) or [])
    edges = list(getattr(site, "road_frontage_edges", None) or [])
    if len(vertices) > 2 and edges:
        (ax, ay), (bx, by) = vertices[edges[0][0]], vertices[edges[0][1]]
        cx, cy = (sum(point[axis] for point in vertices) / len(vertices) for axis in (0, 1))
        nx, ny = by - ay, ax - bx
        if nx * ((ax + bx) / 2 - cx) + ny * ((ay + by) / 2 - cy) < 0:
            nx, ny = -nx, -ny
        front = math.degrees(math.atan2(ny, nx))
    corners = [("หน้าซ้าย", front - 48), ("หน้าขวา", front + 48), ("หลังขวา", front + 132), ("หลังซ้าย", front - 132)]
    points: dict[bool, list[Sequence[float]]] = {True: [], False: []}
    for space in scene.get("spaces") or []:
        points[str(space.get("room_type")) == "parking"].extend(space.get("polygon_m") or [])
    if points[True] and points[False]:
        # The right hand of a person who stands on the road and looks at the house.
        right = -math.sin(math.radians(front)), math.cos(math.radians(front))
        parking, rest = (sum(p[0] * right[0] + p[1] * right[1] for p in group) / len(group)
                         for group in (points[True], points[False]))
        if parking > rest:
            corners = [corners[1], corners[2], corners[3], corners[0]]
    return corners


def view_bounds(
    scene: Mapping[str, Any], bearings: Sequence[float], elevation: float,
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """One frame that holds the whole ground pad and the roof from every bearing."""
    pad = scene.get("site_pad") or {}
    base = float(pad.get("z_top_m") or 0) - float(pad.get("thickness_m") or 0)
    ground = [(float(x), float(y)) for x, y, *_ in pad.get("polygon_m") or []]
    roof = [point for plane in scene.get("roof_planes") or [] for point in plane.get("vertices_wcs_m") or []]
    if not ground or not roof:
        return None
    xs, ys = ([float(point[axis]) for point in [*ground, *roof]] for axis in (0, 1))
    low, high = (min(xs), min(ys)), (max(xs), max(ys))
    slope = math.tan(math.radians(elevation))
    top = base
    for bearing in bearings:
        # Points further from the camera stand higher in the picture.
        ux, uy = -math.cos(math.radians(bearing)), -math.sin(math.radians(bearing))
        far = max(x * ux + y * uy for x in (low[0], high[0]) for y in (low[1], high[1]))
        top = max(top, *(float(z) - (far - x * ux - y * uy) * slope for x, y, z in roof))
    top = max(top, base + 0.1)
    if high[0] <= low[0] or high[1] <= low[1]:
        return None
    return (*low, base), (*high, top)


SYMBOLS: tuple[tuple[str, str, str], ...] = (
    ("grid", "แนวเสา", "ตัวอักษรแกน X · ตัวเลขแกน Y"),
    ("column", "เสาโครงสร้าง", "สี่เหลี่ยมทึบในผังพื้น"),
    ("wall", "ผิวผนังสองด้าน", "ความหนาตามแบบ วัดระยะถึงกึ่งกลางผนัง"),
    ("open", "ขอบพื้นที่เปิดโล่ง", "ไม่มีผนังกั้น"),
    ("door", "ประตูและทิศเปิดบาน", "D01 คือชนิด ดูตาราง A3 และ A-11"),
    ("window", "หน้าต่าง", "W01 คือชนิด ดูตาราง A4 และ A-11"),
    ("section", "แนวตัด", "ลูกศรชี้ทิศที่มอง ดูรูปตัดใน A6"),
    ("elevation", "ทิศรูปด้าน", "เลขคือแผ่นใน A2 ลูกศรชี้เข้าหาบ้าน"),
    ("level", "ระดับในรูปตัด", "หน่วยเมตร FFL คือระดับพื้น"),
    ("ceiling", "ชนิดฝ้าและความสูง", "เมตรจากพื้นห้อง ใต้คานต่ำสุดเขียนต่อท้าย"),
    ("setting", "มุมแปลงและจุดวางผัง", "P คือมุมแปลงร่าง S คือเสา ดู X3"),
)


def _tag(c: pdf_canvas.Canvas, x: float, y: float, text: str, font: str) -> None:
    """The mark of an opening as the floor plan prints it."""
    size = 10.0
    half_w, half_h = stringWidth(text, font, size) / 2 + 2.2, 6.6
    c.setStrokeColor(ACCENT_NAVY)
    c.setLineWidth(0.45)
    c.setFillColor(colors.white)
    c.roundRect(x - half_w, y - half_h, 2 * half_w, 2 * half_h, 1.8, fill=1, stroke=1)
    c.setFont(font, size)
    c.setFillColor(INK_PRIMARY)
    c.drawCentredString(x, y - size * 0.35, text)


def _symbol(c: pdf_canvas.Canvas, kind: str, x: float, y: float, fonts: tuple[str, str]) -> None:
    """Draw one symbol around (x, y) with the strokes of the sheet that uses it."""
    regular, bold = fonts
    left, right = x - 11 * mm, x + 11 * mm
    if kind == "grid":
        c.setStrokeColorRGB(0.45, 0.52, 0.62)
        c.setLineWidth(0.30)
        c.setDash([4.0, 2.0, 1.0, 2.0])
        c.line(left + 6 * mm, y, right, y)
        c.setDash()
        c.setFillColor(colors.white)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.7)
        c.circle(left + 3 * mm, y, 3 * mm, fill=1, stroke=1)
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, 7.2)
        c.drawCentredString(left + 3 * mm, y - 2.3, "A")
    elif kind == "column":
        c.setFillColor(INK_PRIMARY)
        c.rect(x - 1.7 * mm, y - 1.7 * mm, 3.4 * mm, 3.4 * mm, fill=1, stroke=0)
    elif kind == "wall":
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.9)
        for side in (-1, 1):
            c.line(left, y + side * 1.0 * mm, right, y + side * 1.0 * mm)
    elif kind == "open":
        c.setStrokeColorRGB(0.42, 0.47, 0.53)
        c.setLineWidth(0.6)
        c.setDash(3.0, 2.0)
        c.line(left, y, right, y)
    elif kind == "door":
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        hinge, leaf, base = left + 1 * mm, 9 * mm, y - 4.5 * mm
        c.line(hinge, base, hinge + leaf, base)
        c.line(hinge, base, hinge, base + leaf)
        c.arc(hinge - leaf, base - leaf, hinge + leaf, base + leaf, startAng=0, extent=90)
        _tag(c, x + 6 * mm, y, "D01", bold)
    elif kind == "window":
        c.setStrokeColorRGB(0.0, 0.42, 0.58)
        c.setLineWidth(0.6)
        for offset in (-0.7, 0.0, 0.7):
            c.line(left, y + (offset - 4) * mm, right, y + (offset - 4) * mm)
        _tag(c, x, y + 2 * mm, "W01", bold)
    elif kind == "section":
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.65)
        c.setDash([6.0, 2.5, 1.5, 2.5])
        c.line(left + 3 * mm, y, right, y)
        c.setDash()
        radius, centre = 2.6 * mm, left + 3 * mm
        c.setFillColor(ACCENT_NAVY)
        path = c.beginPath()
        path.moveTo(centre - radius, y)
        path.lineTo(centre + radius, y)
        path.lineTo(centre, y + 1.7 * radius)
        path.close()
        c.drawPath(path, fill=1, stroke=0)
        c.circle(centre, y, radius, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(bold, 10.5)
        c.drawCentredString(centre, y - 3.1, "A")
    elif kind == "elevation":
        c.translate(x, y)
        c.scale(0.8, 0.8)
        draw_elevation_symbol(c, 0, 0, {"bottom": 1, "top": 2, "left": 3, "right": 4}, bold)
    elif kind == "level":
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(INK_PRIMARY)
        c.setLineWidth(0.4)
        c.line(left, y - 3 * mm, right, y - 3 * mm)
        path = c.beginPath()
        path.moveTo(right - 6 * mm, y - 0.6 * mm)
        path.lineTo(right - 2 * mm, y - 0.6 * mm)
        path.lineTo(right - 4 * mm, y - 3 * mm)
        path.close()
        c.drawPath(path, fill=1, stroke=0)
        c.setFont(regular, 9.0)
        c.drawString(left, y - 0.6 * mm, "+3.20m")
    elif kind == "ceiling":
        c.setFillColor(INK_PRIMARY)
        c.setFont(regular, 10.5)
        c.drawCentredString(x, y - 3.5, "CF1 2.60")
    else:
        red = colors.Color(0.72, 0.11, 0.11)
        c.setFillColor(red)
        c.setStrokeColor(red)
        c.setFont(bold, 9.0)
        c.circle(left + 3 * mm, y, 1.5 * mm, fill=1, stroke=0)
        c.drawString(left + 5.5 * mm, y - 3, "P1")
        c.setLineWidth(0.7)
        c.circle(x + 3 * mm, y, 1.3 * mm, fill=0, stroke=1)
        c.line(x + 0.6 * mm, y, x + 5.4 * mm, y)
        c.line(x + 3 * mm, y - 2.4 * mm, x + 3 * mm, y + 2.4 * mm)
        c.drawString(x + 6 * mm, y - 3, "S1")


def draw_symbols(c: pdf_canvas.Canvas, x: float, top: float, width: float, height: float, fonts: tuple[str, str],
                 size: float) -> None:
    """The symbols of the plan, section, elevation and setting-out sheets, each drawn the way those sheets draw it."""
    regular, bold = fonts
    row = min(20.0 * mm, height / len(SYMBOLS))
    for index, (kind, title, meaning) in enumerate(SYMBOLS):
        foot = top - (index + 1) * row
        c.saveState()
        if index % 2:
            c.setFillColor(SURFACE_ZEBRA)
            c.rect(x, foot, width, row, fill=1, stroke=0)
        c.setStrokeColor(BORDER_LIGHT)
        c.setLineWidth(0.4)
        c.line(x, foot, x + width, foot)
        c.saveState()
        _symbol(c, kind, x + 13 * mm, foot + row / 2, fonts)
        c.restoreState()
        c.setFont(bold, size)
        c.setFillColor(INK_PRIMARY)
        c.drawString(x + 27 * mm, foot + row / 2 + 1.2 * mm, title)
        c.setFont(regular, size)
        c.setFillColor(INK_SECONDARY)
        c.drawString(x + 27 * mm, foot + row / 2 - 4.2 * mm, meaning)
        c.restoreState()


def draw_views(c: pdf_canvas.Canvas, box: tuple[float, float, float, float], views: Sequence[tuple[str, Any]],
               font: str, size: float) -> None:
    """Four pictures in two rows, each with its number and the corner it is seen from."""
    x, y, width, height = box
    gap, foot = 4 * mm, 8 * mm
    cell_w, cell_h = (width - gap) / 2, (height - gap) / 2
    for index, (name, image) in enumerate(views):
        left, base = x + index % 2 * (cell_w + gap), y + (1 - index // 2) * (cell_h + gap)
        wide, high = image.getSize()
        scale = min(cell_w / wide, (cell_h - foot) / high)
        c.drawImage(image, left + (cell_w - wide * scale) / 2, base + foot + (cell_h - foot - high * scale) / 2,
                    width=wide * scale, height=high * scale)
        c.setFillColor(INK_PRIMARY)
        c.setFont(font, size)
        c.drawString(left, base + 2.4 * mm, f"{index + 1}  มองจากมุม{name}")


def paginate(rows: Sequence[Sequence[str]], fit: Callable[[Sequence[Sequence[str]]], int]) -> list[Sequence[Sequence[str]]]:
    pages = []
    while rows:
        count = fit(rows)
        if count == 0:
            raise ValueError("A-01 index row cannot fit within the printable area")
        pages.append(rows[:count])
        rows = rows[count:]
    return pages
