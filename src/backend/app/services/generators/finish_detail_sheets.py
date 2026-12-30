"""Room finish setting-out and developed wall faces, appended to the Run's A-11."""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from reportlab.lib.colors import white
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from shapely.geometry import Polygon

from app.services.calculators.boq_selection import floor_code, floor_selection
from app.services.generators.open_area_sheets import (
    PALE, WATER, DetailView, detail_panel, detail_sheet, fit_scale,
)
from app.services.generators.pdf_design_system import ACCENT_NAVY, SURFACE_TINT_BLUE
from app.services.generators.pdf_fonts import get_pdf_font_name

Row = dict[str, Any]
# Nominal product dimensions in inches, not a site measurement or a joint allowance.
_TILE_IN = {"FLOOR-PORCELAIN-12X24-R10": (12, 24), "FLOOR-PORCELAIN-12X12-R11": (12, 12)}


def _xy(wall: Row, end: str) -> tuple[float, float]:
    return float(wall[f"{end}_x_m"]) * 1000, float(wall[f"{end}_y_m"]) * 1000


def _face(wall: Row, openings: list[Row], numbers: dict[str, str]) -> Row:
    a, b = _xy(wall, "start"), _xy(wall, "end")
    width = math.dist(a, b)
    cuts = []
    for o in openings:
        start = o.get("position_along_wall_m")
        if start is None:
            continue
        x = float(start) * 1000
        y = float(o.get("sill_height_m") or 0) * 1000
        cuts.append({"id": str(o["id"]), "number": numbers.get(str(o["id"])), "x": x, "y": y,
                     "w": float(o["width_m"]) * 1000, "h": float(o["height_m"]) * 1000,
                     "circular": o.get("opening_subtype") == "fixed_circular_infill"})
    return {"id": str(wall["id"]), "a": a, "b": b, "width": width, "height": float(wall["height_m"]) * 1000,
            "order": int(wall.get("segment_order") or 0),
            "thickness": float(wall["thickness_m"]) * 1000, "type": wall.get("wall_type_code"),
            "finish": wall.get("finish_interior"), "cuts": cuts}


def _opposite_faces(walls: dict[str, list[Row]], openings: dict[str, list[Row]]) -> None:
    """A door belongs to one segment, but also cuts the opposite room's collinear wall."""
    for room_id, faces in walls.items():
        for face in faces:
            a, b = face["a"], face["b"]
            for opening in openings[face["id"]]:
                other = str(opening.get("connects_to_room_id") or "")
                if not other or other == room_id:
                    continue
                cut = next((o for o in face["cuts"] if o["id"] == str(opening["id"])), None)
                if not cut or face["width"] <= 0:
                    continue
                # Project both jambs. The opposite wall may be longer or run in reverse.
                for target in walls.get(other, []):
                    start, end, length = target["a"], target["b"], target["width"]
                    if length <= 0:
                        continue
                    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
                    stations = []
                    for d in (cut["x"], cut["x"] + cut["w"]):
                        x = a[0] + (b[0] - a[0]) * d / face["width"] - start[0]
                        y = a[1] + (b[1] - a[1]) * d / face["width"] - start[1]
                        station = x * ux + y * uy
                        if abs(x * uy - y * ux) <= 1 and -1 <= station <= length + 1:
                            stations.append(station)
                    if len(stations) == 2:
                        target["cuts"].append({**cut, "x": min(stations), "opposite": True})
                        break


def finish_register(geometry: Row, spec: Row, numbered: list[Row]) -> list[Row]:
    """Resolve drawing identities from frozen walls and room boundaries, without re-pricing the Run."""
    floors = {str(f["id"]): int(f["floor_number"]) for f in geometry.get("floors") or []}
    rings: dict[str, list[Row]] = defaultdict(list)
    openings: dict[str, list[Row]] = defaultdict(list)
    walls: dict[str, list[Row]] = defaultdict(list)
    numbers = {r["id"]: r["number"] for r in numbered}
    for p in geometry.get("boundaries") or []:
        rings[str(p["room_id"])].append(p)
    for o in geometry.get("openings") or []:
        openings[str(o.get("wall_segment_id"))].append(o)
    for wall in geometry.get("walls") or []:
        if wall.get("height_m") and wall.get("thickness_m"):
            walls[str(wall.get("room_id"))].append(_face(wall, openings[str(wall["id"])], numbers))
    _opposite_faces(walls, openings)
    rooms: list[Row] = []
    for r in geometry.get("rooms") or []:
        key = str(r["id"])
        floor = floors.get(str(r.get("floor_id")))
        ring = sorted(rings[key], key=lambda p: p["vertex_order"])
        if floor is None or len(ring) < 3:
            continue
        outline = [(1000 * float(p["x_m"]), 1000 * float(p["y_m"])) for p in ring]
        poly = Polygon(outline)
        if not poly.is_valid or poly.area <= 0:
            continue
        sku = floor_selection(r, spec)["catalog_code"]
        tile = _TILE_IN.get(sku)
        rooms.append({"id": key, "code": r.get("room_code") or str(len(rooms) + 1), "floor": floor,
                      "use": floor_code(r.get("room_type") or r.get("type")) or "–",
                      "sku": sku, "module": tuple(round(n * 25.4, 1) for n in tile) if tile else None,
                      "outline": outline, "faces": sorted(walls[key], key=lambda f: (f["order"], f["id"]))})
    return sorted(rooms, key=lambda r: (r["floor"], r["code"], r["id"]))


def _map(c: Canvas, area: tuple, rooms: list[Row], typo: Any, highlight: Row | None = None) -> int:
    x, y, w, h = area
    xs, ys = zip(*(p for r in rooms for p in r["outline"]), strict=True)
    wide, deep = max(xs) - min(xs), max(ys) - min(ys)
    scale = fit_scale(wide, deep, w - 10 * mm, h - 10 * mm)
    unit = mm / scale
    origin = x + (w - wide * unit) / 2, y + (h - deep * unit) / 2
    v = DetailView(c, typo, origin, (min(xs), min(ys)), scale)
    for r in rooms:
        points = r["outline"]
        v.pen(ACCENT_NAVY)
        v.shape(points, SURFACE_TINT_BLUE if r == highlight or (not highlight and r["module"]) else PALE)
        if highlight:
            continue
        poly = Polygon(points)
        left, bottom, right, top = poly.bounds
        if r["module"]:
            dx, dy = r["module"]
            c.saveState()
            path = c.beginPath()
            path.moveTo(*v.at(*points[0]))
            for p in points[1:]:
                path.lineTo(*v.at(*p))
            path.close()
            c.clipPath(path, stroke=0)
            v.pen(WATER, 0.32)
            for i in range(1, math.ceil((right - left) / dx)):
                v.line((left + i * dx, bottom), (left + i * dx, top))
            for i in range(1, math.ceil((top - bottom) / dy)):
                v.line((left, bottom + i * dy), (right, bottom + i * dy))
            c.restoreState()
        label = poly.representative_point()
        # Keep the full room code clear of the next polygon in a narrow corridor.
        wide_label = stringWidth(r["code"], v.font, v.size) + 4
        if wide_label > (right - left) * unit and (top - bottom) * unit >= wide_label:
            c.saveState()
            c.translate(*v.at(label.x, label.y))
            c.rotate(90)
            rotated = DetailView(c, typo, (0, 0), (0, 0), scale)
            rotated.text(0, 0, r["code"], side="centre", shift=(0, -v.size * .30))
            c.restoreState()
        else:
            v.text(label.x, label.y, r["code"], side="centre", shift=(0, -v.size * .30))
    if highlight:
        for i, face in enumerate(highlight["faces"], 1):
            a, b = face["a"], face["b"]
            v.pen(WATER, 2)
            v.line(a, b)
            v.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, str(i), side="centre")
            length = face["width"]
            if length > 0:
                ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
                tip = a[0] + 0.82 * (b[0] - a[0]), a[1] + 0.82 * (b[1] - a[1])
                span = min(3 * scale, length * 0.15)
                for sign in (-1, 1):
                    v.line(tip, (tip[0] - span * (ux + sign * uy / 2), tip[1] - span * (uy - sign * ux / 2)))
    return scale


def _elevation(c: Canvas, box: tuple, face: Row, index: int, typo: Any, scale: int) -> None:
    x, y, w, h = box
    width, height = face["width"], face["height"]
    origin = (x + (w - width * mm / scale) / 2, y + (h - height * mm / scale) / 2)
    v = DetailView(c, typo, origin, (0, 0), scale)
    v.pen()
    v.box(0, 0, width, height, PALE)
    for cut in face["cuts"]:
        x0, y0, dx, dy = (cut[k] for k in ("x", "y", "w", "h"))
        if cut["circular"]:
            c.setFillColor(white)
            c.ellipse(*v.at(x0, y0), *v.at(x0 + dx, y0 + dy), fill=1)
        else:
            v.box(x0, y0, x0 + dx, y0 + dy, white)
        if cut["number"]:
            v.text(x0 + dx / 2, y0 + dy / 2, cut["number"], side="centre")
    v.dimension((0, 0), (width, 0), -6 * mm, f"{width:.0f}")
    v.dimension((0, 0), (0, height), -6 * mm, f"{height:.0f}")
    v.text(width / 2, height, f"แนว {index}   ·   หนา {face['thickness']:.0f} มม.", side="centre", shift=(0, 4 * mm))


def draw_finish_sheets(c: Canvas, size: tuple, audit: str, rooms: list[Row], *, first_page: int,
                       project_name: str | None, project_code: str | None) -> list[Row]:
    pages: list[Row] = []

    def sheet(row: Row, th: str, en: str) -> Any:
        page = first_page + len(pages)
        pages.append({"page": page, **row})
        return detail_sheet(c, size, audit, page, (th, en), "SEE VIEW", project_name, project_code)

    for floor in sorted({r["floor"] for r in rooms}):
        group = [r for r in rooms if r["floor"] == floor]
        for start in range(0, len(group), 12):
            part = group[start:start + 12]
            area, side, typo = sheet({"kind": "finish_plan", "floor": floor, "rooms": [
                {k: r[k] for k in ("id", "code", "use", "sku", "module")} for r in part]},
                f"ผังวัสดุและแนวปูกระเบื้อง ชั้น {floor}", "FLOOR FINISH / TILE SETTING OUT")
            scale = _map(c, area, group, typo)
            pages[-1]["scale"] = scale
            detail_panel(c, side, typo, [{
                "section_title": f"ชั้น {floor}   1:{scale}   ·   BOQ-ARCH",
                "headers": ("ห้อง", "พื้น", "รหัสวัสดุ"),
                "col_ratios": (0.24, 0.13, 0.63),
                "rows": [(r["code"], r["use"], r["sku"] if not r["sku"].startswith("REQUIREMENT-")
                          else "ไม่มีรหัสวัสดุในรุ่นนี้") for r in part],
            }], ["เส้นตารางเริ่มจากมุมล่างซ้ายของกรอบห้อง ขนาดตามชื่อสินค้า ยังไม่หักรอยต่อ",
                 *[f"{sku} · {a * 25.4:g} × {b * 25.4:g} มม." for sku, (a, b) in _TILE_IN.items()
                   if any(r["sku"] == sku for r in part)],
                 "พื้นที่ไม่มีเส้นตารางใช้รหัสวัสดุในตารางเท่านั้น ห้ามถอดจำนวนแผ่นจากรูป",
                 "ตรวจขนาดสินค้า รอยต่อ ระดับพื้น และตำแหน่งระบายน้ำก่อนจัดแนวจริง",
                 "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD"])
        for r in group:
            for start in range(0, len(r["faces"]), 4):
                faces = r["faces"][start:start + 4]
                area, side, typo = sheet({"kind": "wall_faces", "floor": floor, "room_id": r["id"],
                                         "faces": faces}, f"รูปด้านและแบบขยายผนัง ชั้น {floor} · {r['code']}",
                                         "WALL ELEVATIONS / ROOM KEY PLAN")
                x, y, w, h = area
                scale = fit_scale(max(f["width"] for f in faces), max(f["height"] for f in faces),
                                  w / 2 - 22 * mm, h / 2 - 24 * mm)
                pages[-1]["scale"] = scale
                for i, face in enumerate(faces):
                    _elevation(c, (x + i % 2 * w / 2, y + (1 - i // 2) * h / 2, w / 2, h / 2),
                               face, start + i + 1, typo, scale)
                sx, sy, sw, sh = side
                key_h = sh * 0.38
                _map(c, (sx, sy + sh - key_h, sw, key_h), group, typo, r)
                c.setFont(get_pdf_font_name(), typo.min_label)
                c.setFillColor(ACCENT_NAVY)
                c.drawCentredString(sx + sw / 2, sy + sh - key_h - 4 * mm, "ตำแหน่งห้องในชั้น · ไม่ใช้วัดระยะ")
                detail_panel(c, (sx, sy, sw, sh - key_h - 8 * mm), typo, [{
                    "section_title": f"รูปด้าน 1:{scale} · หน่วย มม.",
                    "headers": ("แนว", "ชนิดผนัง", "ผิวใน"),
                    "col_ratios": (0.15, 0.58, 0.27),
                    "rows": [(str(start + i + 1), f["type"] or "–", f["finish"] or "–") for i, f in enumerate(faces)],
                }], ["อ่านรูปจากซ้ายไปขวาตามลูกศรในผังย่อ ช่องเปิดใช้เลขจากผัง A-11",
                     "ตรวจความหนารวมผิวกับวงกบและทับหลัง A-24 ก่อนสั่งผลิต เครื่องหมาย – หมายถึงไม่มีค่าในรุ่นนี้",
                     "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD"])
    return pages
