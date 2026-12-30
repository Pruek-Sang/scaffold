"""Coloured ceiling zones of every floor: board type, level, lamps and two measured areas.

The bill measures boards to the room boundary, which is the wall centreline. The second area stops at
the wall faces. Both are shown so the difference can be reviewed. No quantity is changed here.
"""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.generators.ceiling_finish_model import CeilingFinish, board_areas_m2, exposure_label, finish_surface
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    INK_PRIMARY,
    INK_SECONDARY,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

Row = dict[str, Any]
SCALES = (50, 75, 100, 150, 200)
PLAN_RATIO = 0.50
MIN_VOID_M2 = 0.5
LEGEND_MM = 40.0
TITLES = ("ผังฝ้าแยกวัสดุและระดับ", "CEILING ZONES")
KINDS = {"dry": ("ฝ้าภายในส่วนแห้ง", Color(0.80, 0.88, 0.95)), "humid": ("ฝ้าแผ่นทนชื้น", Color(0.72, 0.90, 0.82)),
         "exterior": ("ฝ้าภายนอกใต้หลังคา", Color(0.97, 0.89, 0.70)), "other": ("ฝ้าอื่น", Color(0.88, 0.84, 0.94)),
         "slab": ("ท้องพื้นเปลือย ไม่มีฝ้า", Color(0.86, 0.86, 0.84)), "sky": ("ระเบียงเปิด ไม่มีฝ้า", Color(0.97, 0.97, 0.95)),
         "void": ("ช่องที่ไม่มีห้องเป็นเจ้าของ", Color(0.98, 0.84, 0.82)),
         "missing": ("ห้องที่ยังไม่มีข้อมูลฝ้า", Color(0.98, 0.76, 0.72)),
         "eave": ("ฝ้าชายคา (สมมติแบน)", Color(0.93, 0.80, 0.62))}
ENVIRONMENTS = {"interior_dry": "dry", "interior_humid": "humid", "exterior_sheltered": "exterior"}
ROOM_HEADERS = ("เลข", "ห้อง", "ฝ้า", "สูง (ม.)", "ระดับ", "BOQ ม²", "ในผนัง ม²", "โคม")
ROOM_RATIOS = (0.08, 0.25, 0.13, 0.11, 0.12, 0.11, 0.13, 0.07)
SUM_HEADERS = ("ฝ้า", "ชนิด", "พื้นที่", "BOQ ม²", "ในผนัง ม²", "โคม")
SUM_RATIOS = (0.14, 0.36, 0.11, 0.14, 0.16, 0.09)


def _read(row: object, key: str) -> Any:
    return row.get(key) if isinstance(row, dict) else getattr(row, key, None)


def _walls(floor: object) -> Any:
    return unary_union([LineString([(w["start_x_mm"], w["start_y_mm"]), (w["end_x_mm"], w["end_y_mm"])])
                       .buffer(float(w["thickness_mm"]) / 2, cap_style="square")
                        for w in _read(floor, "wall_segments") or [] if w.get("thickness_mm")])


def _eaves(roof: object, tags: dict[str, str]) -> list[Row]:
    """Flat area between the roof edge and the building outline, as the bill assumes it."""
    rows = []
    for plane in _read(roof, "planes") or []:
        props = _read(plane, "properties") or {}
        solved, design = props.get("solved_geometry"), props.get("draft_design") or {}
        if not solved:
            continue
        inside = (design.get("footprint") or {}).get("corners_mm") or solved["inputs"].get("footprint_mm")
        if not inside:
            continue
        house = Polygon([p[:2] for p in inside])
        ring = Polygon([p[:2] for p in solved["boundary_mm"]]).difference(house)
        if ring.area < 1e5:
            continue
        soffit = design.get("soffit") or {}
        level = soffit.get("underside_mm")
        if level is None and props.get("edge_trim"):
            level = solved["eave_elevation_mm"] - props["edge_trim"]["fascia_drop_mm"]
        code = soffit.get("code")
        rows.append({"id": f"eave:{_read(plane, 'id')}", "name": f"ชายคา {_read(plane, 'label')}", "kind": "eave",
                     "tag": tags.get(str(code), str(code)) if code else "ยังไม่ระบุ", "shape": ring, "house": house,
                     "height_mm": None, "level_mm": level, "bill_m2": ring.area / 1e6, "clear_m2": None,
                     "drops": [], "lamps": []})
    return rows


def ceiling_zones(composition: object, finishes: dict[str, CeilingFinish], tags: dict[str, str],
                  register: list[Row], lamps: list[Row]) -> list[Row]:
    """Zones per floor. Every room, unowned opening and eave is in exactly one zone."""
    environments = {str(r["room_id"]): r["catalog_source"].get("environment") for r in register}
    floors = sorted(_read(composition, "floors"), key=lambda f: int(_read(f, "floor_number")))
    top = int(_read(floors[-1], "floor_number"))
    result = []
    for floor in floors:
        number, base = int(_read(floor, "floor_number")), float(_read(floor, "level_z_mm") or 0.0)
        walls = _walls(floor)
        zones: list[Row] = []
        rooms = sorted(_read(floor, "rooms"), key=lambda r: (str(r["name"]), str(r["id"])))
        shapes = [Polygon([p[:2] for p in room["boundary_vertices"]]) for room in rooms]
        for room, shape in zip(rooms, shapes, strict=True):
            identity = str(room["id"])
            finish = finishes.get(identity)
            row: Row = {"id": identity, "name": str(room["name"]), "drops": [], "lamps": [], "height_mm": None,
                        "level_mm": None, "bill_m2": None, "shape": shape, "clear_m2": shape.difference(walls).area / 1e6}
            if finish:
                points = [(float(p[0]), float(p[1])) for p in room["boundary_vertices"]]
                kind = ENVIRONMENTS.get(str(environments.get(identity)), "other")
                surface = finish_surface(finish, points)
                row.update(kind=kind, tag=tags[finish.material_ref] + ("-M" if kind == "humid" else ""), shape=surface,
                           height_mm=finish.height_mm, level_mm=base + finish.height_mm,
                           bill_m2=board_areas_m2(finish, points)["total_m2"], clear_m2=surface.difference(walls).area / 1e6,
                           drops=[{"beam": d.beam_code, "height_mm": d.height_mm, "outline_mm": d.outline_mm}
                                  for d in finish.drops])
            else:
                label = exposure_label(room)
                row.update(kind={"EXPOSED SLAB": "slab", "OPEN TERRACE": "sky"}.get(label, "missing"), tag="-")
            zones.append(row)
        eaves = _eaves(_read(composition, "roof"), tags) if number == top else []
        porch = [Point(lamp["x_mm"], lamp["y_mm"]) for lamp in lamps
                 if lamp["floor_number"] == number and lamp.get("mounting") == "wall"]
        # Space that no room owns: the stair well inside the walls, or a recess under the main roof.
        filled = unary_union([*shapes, walls])
        whole = unary_union([Polygon(g.exterior) for g in getattr(filled, "geoms", [filled]) if g.geom_type == "Polygon"])
        rest = unary_union([whole, *(e["house"] for e in eaves)]).difference(filled)
        for gap in sorted(getattr(rest, "geoms", [rest]), key=lambda g: g.bounds):
            if gap.area >= MIN_VOID_M2 * 1e6:
                name = "ช่องบันได" if number != top else "เหนือช่องบันได" if whole.covers(gap) else "ใต้หลังคานอกผนัง"
                zones.append({"id": f"void:{number}:{len(zones)}", "kind": "void", "tag": "-", "shape": gap, "drops": [],
                              "name": name, "lamps": [],
                              "height_mm": None, "level_mm": None, "bill_m2": None, "clear_m2": gap.area / 1e6})
                roof = next((e for e in eaves if e["house"].covers(gap)), None)
                if roof and any(gap.distance(spot) < 1 for spot in porch):
                    # The eave board runs on to the front door. Its area is billed with that board.
                    zones[-1].update(name="ทางเข้าใต้หลังคา", kind="eave", tag=roof["tag"], level_mm=roof["level_mm"],
                                     bill_m2=gap.area / 1e6)
        for lamp in lamps:
            if lamp["floor_number"] != number:
                continue
            spot = Point(lamp["x_mm"], lamp["y_mm"])
            home = min(zones, key=lambda z: z["shape"].distance(spot))
            home["lamps"].append(lamp)
        zones += eaves
        for index, zone in enumerate(zones, start=1):
            zone["number"] = index
        result.append({"floor_number": number, "level_mm": base, "walls": walls, "zones": zones})
    return result


def zone_totals(floors: list[Row]) -> list[Row]:
    """Areas per board type over the whole house. Rooms without a board keep their own rows."""
    rows: dict[tuple[str, str], Row] = {}
    for floor in floors:
        for zone in floor["zones"]:
            row = rows.setdefault((zone["kind"], zone["tag"]), {
                "kind": zone["kind"], "tag": zone["tag"], "zones": 0, "bill_m2": 0.0, "clear_m2": 0.0, "lamps": 0})
            row["zones"] += 1
            row["lamps"] += len(zone["lamps"])
            row["bill_m2"] += zone["bill_m2"] or 0.0
            row["clear_m2"] += zone["clear_m2"] or 0.0
    order = list(KINDS)
    return sorted(rows.values(), key=lambda r: (order.index(r["kind"]), r["tag"]))


def _area(value: float | None) -> str:
    return "-" if not value else f"{value:.2f}"


def _room_rows(floor: Row) -> list[tuple[str, ...]]:
    rows: list[tuple[str, ...]] = []
    for zone in floor["zones"]:
        height = "-" if zone["height_mm"] is None else f"{zone['height_mm'] / 1000:.2f}"
        if zone["drops"]:
            height += f" ใต้คาน {min(d['height_mm'] for d in zone['drops']) / 1000:.2f}"
        rows.append((str(zone["number"]), zone["name"], zone["tag"], height,
                     "-" if zone["level_mm"] is None else f"{zone['level_mm'] / 1000:+.2f}",
                     _area(zone["bill_m2"]), _area(zone["clear_m2"]), str(len(zone["lamps"]))))
    return rows


def zone_notes(floors: list[Row], floor: Row, *, split_priced: bool = False) -> list[str]:
    boards = [z for f in floors for z in f["zones"] if z["height_mm"] is not None]
    bill, clear = sum(z["bill_m2"] for z in boards), sum(z["clear_m2"] for z in boards)
    notes = ["CF คือรหัสวัสดุในทะเบียน E3 และ BOQ ตัวท้าย -M คือห้องที่ระบุแผ่นทนชื้น"]
    if clear > 0:
        notes.append(f"BOQ วัดถึงกึ่งกลางผนังและรวมแผ่นข้างแถบใต้คาน ทั้งบ้าน {bill:.2f} ม² พื้นที่ในผนังจริง {clear:.2f} ม² "
                     f"ต่างกัน {bill - clear:.2f} ม² ต้องเลือกวิธีวัดก่อนสั่งของ")
    wet = {z["tag"].removesuffix("-M") for z in boards if z["kind"] == "humid"}
    if wet & {z["tag"] for z in boards if z["kind"] == "dry"}:
        if split_priced:
            notes.append("แยกรหัสและอัตราฝ้าส่วนแห้ง (CF1) กับฝ้าทนชื้น (CF1-M) ตรงกันระหว่างผัง ทะเบียน E3 และงบประมาณแล้ว")
        else:
            notes.append("แผ่นธรรมดากับแผ่นทนชื้นใช้รหัสราคาเดียวกัน ต้องแยกรหัสและราคาก่อนจัดซื้อ")
    eaves = [z["shape"] for z in floor["zones"] if z["kind"] == "eave"]
    outside = sum(lamp.get("mounting") == "wall" for z in floor["zones"] for lamp in z["lamps"])
    if outside:
        notes.append(f"นับโคมผนังภายนอกที่ทางเข้า {outside} ดวงรวมไว้ในช่องที่ใกล้ที่สุด โคมนี้ยึดผนัง ไม่ได้ยึดฝ้า")
    for zone in floor["zones"]:
        if zone["kind"] == "void" and eaves:
            notes.append(f"{zone['name']} {zone['clear_m2']:.2f} ม² อยู่ใต้หลังคา แต่ยังไม่มีฝ้าในข้อมูลและ BOQ "
                         "ต้องกำหนดฝ้าหรือยืนยันว่าเปิด")
        under = sum(any(e.covers(Point(lamp["x_mm"], lamp["y_mm"])) for e in eaves) for lamp in zone["lamps"])
        if zone["kind"] == "sky" and under:
            notes.append(f"โคม {under} ดวงของ {zone['name']} อยู่ใต้ชายคา ต้องยึดกับฝ้าชายคาที่ยังไม่มีข้อมูลวัสดุ")
    if any(z["kind"] == "eave" for z in floor["zones"]):
        notes.append("ฝ้าชายคาคิดเต็มวงรอบอาคารแบบแบน ต้องตรวจส่วนที่เป็นปั้นลมหรือปล่อยเปิด")
    if any(z["kind"] == "missing" for z in floor["zones"]):
        notes.append("มีห้องที่ยังไม่มีข้อมูลฝ้า ห้ามใช้แผ่นนี้สั่งวัสดุ")
    return notes


def draw_ceiling_zone_sheets(c: pdf_canvas.Canvas, size: tuple[float, float], sheet_size: str, audit_tag: str,
                             floors: list[Row], *, project_name: str | None, project_code: str | None,
                             split_priced: bool = False) -> list[Row]:
    """One sheet per floor. Raises ValueError when the schedules need a larger sheet."""
    orientation = "portrait" if size[1] > size[0] else "landscape"
    totals = zone_totals(floors)
    pages = []
    for floor in floors:
        plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm(sheet_size, orientation, plan_width_ratio=PLAN_RATIO)
        k = SheetTypography.for_page(size).scale_factor
        x0, y0, x1, y1 = unary_union([floor["walls"], *(z["shape"] for z in floor["zones"])]).bounds
        need = max((x1 - x0) / (plan_w - 6), (y1 - y0) / (plan_h - (LEGEND_MM + 12) * k))
        scale = next((s for s in SCALES if need <= s), math.ceil(need))
        c.showPage()
        page = c.getPageNumber()
        zone, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, *size, project_name=project_name or project_code or "SCAFFOLD PROJECT", project_code=project_code or "-",
            drawing_title_th=TITLES[0], drawing_title_en=TITLES[1], scale_text=f"1:{scale}", sheet_no=f"E3/{page}",
            sheet_tag=f"{sheet_size}{'P' if orientation == 'portrait' else 'L'}", status_text="PRELIMINARY / REVIEW",
            short_ref=short_audit_ref(audit_tag), plan_width_ratio=PLAN_RATIO, show_side_panel=True)
        missing = _draw_floor(c, zone, typo, floor, (x0, y0, x1, y1), scale, totals)
        x, y, width, height = panel
        top = draw_go_eng_panel_table(c, x, y + height, width, section_title=f"ฝ้ารายห้อง ชั้น {floor['floor_number']}",
                                      headers=ROOM_HEADERS, rows=_room_rows(floor), typo=typo, col_ratios=ROOM_RATIOS,
                                      font_size=typo.min_label, require_complete=True, min_y=y)
        top = draw_go_eng_panel_table(
            c, x, top, width, section_title="รวมทั้งบ้าน", headers=SUM_HEADERS, typo=typo, col_ratios=SUM_RATIOS,
            rows=[(t["tag"], KINDS[t["kind"]][0], str(t["zones"]), _area(t["bill_m2"]), _area(t["clear_m2"]), str(t["lamps"]))
                  for t in totals], font_size=typo.min_label, require_complete=True, min_y=y)
        notes = zone_notes(floors, floor, split_priced=split_priced)
        lines = sum(math.ceil(stringWidth(n, get_pdf_font_name(), typo.min_label) / (0.88 * width)) for n in notes)
        if top - typo.section_heading * 1.4 - (lines + 1) * typo.min_label * 1.5 - 4 * len(notes) < y:
            raise ValueError("Ceiling zone notes do not fit their sheet")
        draw_go_eng_panel_notes(c, x, top, width, section_title="ข้อสังเกต", notes=notes, typo=typo, min_y=y)
        pages.append({"page": page, "floor_number": floor["floor_number"], "scale": scale, "unlabelled": missing,
                      "zones": [{"number": z["number"], "id": z["id"], "kind": z["kind"], "tag": z["tag"],
                                 "height_mm": z["height_mm"], "level_mm": z["level_mm"],
                                 "bill_m2": z["bill_m2"] and round(z["bill_m2"], 4),
                                 "clear_m2": z["clear_m2"] and round(z["clear_m2"], 4),
                                 "lamp_ids": sorted(lamp["id"] for lamp in z["lamps"])} for z in floor["zones"]]})
    return pages


def _draw_floor(c: pdf_canvas.Canvas, zone_box: tuple[float, float, float, float], typo: SheetTypography, floor: Row,
                bounds: tuple[float, float, float, float], scale: int, totals: list[Row]) -> list[int]:
    left, bottom, width, height = zone_box
    k = typo.scale_factor
    x0, y0, x1, y1 = bounds
    level = floor["floor_number"]
    top = draw_go_eng_view_title(c, left, bottom + height, f"ชั้น {level}", f"CEILING FLOOR {level}",
                                 f"1:{scale}", typo, max_width=width)
    unit, base = mm / scale, bottom + LEGEND_MM * k * mm
    ox = left + (width - (x1 - x0) * unit) / 2
    oy = base + (top - base - (y1 - y0) * unit) / 2

    def at(x: float, y: float) -> tuple[float, float]:
        return ox + (x - x0) * unit, oy + (y - y0) * unit

    def trace(shape: Any) -> Any:
        path = c.beginPath()
        for part in getattr(shape, "geoms", [shape]):
            if part.geom_type != "Polygon":
                continue
            for ring in (part.exterior, *part.interiors):
                first, *rest = ring.coords[:-1]
                path.moveTo(*at(*first[:2]))
                for point in rest:
                    path.lineTo(*at(*point[:2]))
                path.close()
        return path

    c.saveState()
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.4)
    for zone in floor["zones"]:
        c.setFillColor(KINDS[zone["kind"]][1])
        c.drawPath(trace(zone["shape"]), fill=1, stroke=1, fillMode=0)
    c.setFillColor(Color(0.30, 0.33, 0.38))
    c.drawPath(trace(floor["walls"]), fill=1, stroke=0, fillMode=0)
    c.setDash(3, 2)
    c.setLineWidth(0.7)
    c.setStrokeColor(ACCENT_NAVY)
    for zone in floor["zones"]:
        for drop in zone["drops"]:
            c.drawPath(trace(Polygon(drop["outline_mm"])), fill=0, stroke=1)
    c.setDash()
    taken = []
    for zone in floor["zones"]:
        for lamp in zone["lamps"]:
            x, y = at(lamp["x_mm"], lamp["y_mm"])
            c.setFillColorRGB(1, 1, 1)
            c.circle(x, y, 2.6 * k, fill=1, stroke=1)
            c.line(x - 2.6 * k, y, x + 2.6 * k, y)
            c.line(x, y - 2.6 * k, x, y + 2.6 * k)
            taken.append(Point(x, y).buffer(3.2 * k))
    bold, size = get_pdf_font_name(bold=True), typo.min_label
    missing = []
    for zone in floor["zones"]:
        lines = [str(zone["number"])] if zone["height_mm"] is None else [
            f"{zone['number']}  {zone['tag']}", f"+{zone['height_mm'] / 1000:.2f}"]
        inner = zone["shape"].difference(floor["walls"])
        sx0, sy0, sx1, sy1 = inner.bounds
        anchor = inner.representative_point()
        spots = [(sx0 + (sx1 - sx0) * i / 16, sy0 + (sy1 - sy0) * j / 16) for i in range(1, 16) for j in range(1, 16)]
        spots.sort(key=lambda p: math.dist(p, (anchor.x, anchor.y)))
        found = None
        # A small room keeps only its number. The table beside the plan carries the rest.
        for lines, spot in [(text, s) for text in (lines, lines[:1], [str(zone["number"])])
                            for s in [(anchor.x, anchor.y), *spots]]:
            half_w = max(stringWidth(t, bold, size) for t in lines) / 2 + 3
            half_h = len(lines) * size * 0.62 + 1.5
            x, y = at(*spot)
            card = box(x - half_w, y - half_h, x + half_w, y + half_h)
            real = box(spot[0] - half_w / unit, spot[1] - half_h / unit, spot[0] + half_w / unit, spot[1] + half_h / unit)
            if inner.covers(real) and not any(card.intersects(t) for t in taken):
                found = (x, y, card, half_w, half_h)
                break
        if found is None:
            missing.append(zone["number"])
            continue
        x, y, card, half_w, half_h = found
        taken.append(card)
        c.setFillColorRGB(1, 1, 1)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.6)
        c.roundRect(x - half_w, y - half_h, 2 * half_w, 2 * half_h, 2.5, fill=1, stroke=1)
        c.setFillColor(ACCENT_NAVY)
        c.setFont(bold, size)
        for index, text in enumerate(lines):
            c.drawCentredString(x, y + half_h - 1.5 - size * (0.92 + 1.22 * index), text)

    font = get_pdf_font_name()
    shown = [(kind, tag) for kind, tag in dict.fromkeys((t["kind"], t["tag"]) for t in totals)
             if any((z["kind"], z["tag"]) == (kind, tag) for z in floor["zones"])]
    y = bottom + (LEGEND_MM - 5) * k * mm
    c.setFont(font, size)
    entries = [(KINDS[kind][1], f"{KINDS[kind][0]}{'' if tag == '-' else ' ' + tag}") for kind, tag in shown]
    for index, (colour, text) in enumerate(entries):
        x, row_y = left + (index % 2) * width / 2, y - (index // 2) * size * 1.6
        c.setFillColor(colour)
        c.setStrokeColor(INK_SECONDARY)
        c.setLineWidth(0.4)
        c.rect(x, row_y - size * 0.2, 5 * k * mm, size, fill=1, stroke=1)
        c.setFillColor(INK_PRIMARY)
        c.drawString(x + 7 * k * mm, row_y, text)
    row_y = y - math.ceil(len(entries) / 2) * size * 1.6
    text = "วงกลมกากบาท = โคม   ตัวเลขในกรอบ = เลขห้อง รหัสฝ้า ความสูงจากพื้น"
    if any(z["drops"] for z in floor["zones"]):
        text += "   เส้นประ = แถบต่ำใต้คาน"
    if stringWidth(text, font, size) > width:
        c.drawString(left, row_y, text.split("   ")[0] + "   " + text.split("   ")[1])
        c.drawString(left, row_y - size * 1.5, "   ".join(text.split("   ")[2:]))
        row_y -= size * 1.5
    else:
        c.drawString(left, row_y, text)
    if missing:
        c.drawString(left, row_y - size * 1.5, f"ไม่มีที่วางป้ายของห้องเลข: {', '.join(map(str, missing))}")
    c.restoreState()
    return missing
