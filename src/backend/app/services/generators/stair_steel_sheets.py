"""C4 sheets for the bars of each stair: section of every flight, landing posts, bent shapes and a see-through view.

Every size, count and cut length comes from the frozen strip design and its bar schedule rows. Nothing is designed
here. The scheduled main bar of one face is cut as two pieces that cross or lap at the fold, so both pieces together
have the scheduled length and are never counted again.
"""
from __future__ import annotations

import math
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.civil_v2.rc_detailing import hook_extension_m, tension_development_mm

Row = dict[str, Any]
Point = tuple[float, float]
SECTION_SCALES = (15, 20, 25, 30, 40, 50, 75)
GLASS = Color(0.80, 0.85, 0.90, alpha=0.35)
FACES = {"bottom": "ล่าง", "top": "บน"}


def _meet(line: tuple[float, float], level: float) -> float:
    """Station where a sloped line z = a + b x reaches a level."""
    return (level - line[0]) / line[1]


def flight_shape(strip: Row, design: Row, rises: bool, cover_m: float, leg_m: float, develop_m: float) -> Row:
    """Outline and bar pieces of one flight in metres. x starts at the riser beam and z is measured from the landing."""
    going, rise, count = float(strip["going_m"]), float(strip["rise_m"]), int(strip["risers"])
    start, fold = float(strip["lead_m"]), float(strip["lead_m"]) + float(strip["flight_m"])
    end = fold + float(strip["landing_m"])
    waist, slab = float(design["waist_mm"]) / 1000, float(design["landing_mm"]) / 1000
    sign = 1 if rises else -1
    slope, stretch = sign * rise / going, math.hypot(going, rise) / going
    # The line through the inner corners of the steps. The waist is measured square to it.
    corner = -rise if rises else 0.0
    inner = (corner - slope * fold, slope)

    def below(depth: float) -> tuple[float, float]:
        return inner[0] - depth * stretch, slope

    steps: list[Point] = []
    for number in range(count):
        x = start + number * going
        # The top riser of a flight that goes down is the edge of the floor slab, not a part of the flight.
        steps += [(x, -sign * (count - number - 1) * rise)] if number == 0 and not rises else [(x, -sign * (count - number) * rise), (x, -sign * (count - number - 1) * rise)]
    soffit = below(waist)
    turn = min(max(_meet(soffit, -slab), start), end)
    outline = [*steps, (end, 0.0), (end, -slab), (turn, -slab), (start, soffit[0] + soffit[1] * start)]
    radius = float(design["bar_diameter_mm"]) / 2000
    lines = {"bottom": below(waist - cover_m - radius), "top": below(cover_m + radius)}
    levels = {"bottom": -slab + cover_m + radius, "top": -cover_m - radius}
    room = levels["top"] - levels["bottom"]
    # Tension at an inside corner pulls a bent bar out of the concrete, so there the bars cross to the other face.
    inside = "bottom" if rises else "top"
    pieces = []
    for face in ("bottom", "top"):
        other = {"bottom": "top", "top": "bottom"}[face] if face == inside else face
        line, down = lines[face], 1 if face == "bottom" else -1
        bend = _meet(line, levels[other])
        # The leg turns down into the riser beam. Between that beam and the first riser the bar lies in the floor slab.
        high = line[0] + line[1] * start
        entry = [(0.0, high - leg_m), (0.0, high), *([(start, high)] if start > 0.001 else [])]
        pieces.append({"part": "A", "face": face, "bend_m": bend, "points": [
            *entry, (bend, levels[other]), (min(bend + develop_m, end - cover_m), levels[other])]})
        line = lines[other]
        bend = _meet(line, levels[face])
        back = bend - develop_m / stretch
        pieces.append({"part": "B", "face": face, "bend_m": bend, "points": [
            (end - cover_m, levels[face] + down * min(leg_m, room)), (end - cover_m, levels[face]), (bend, levels[face]),
            (back, line[0] + line[1] * back)]})
    return {"outline": outline, "pieces": pieces, "start_m": start, "fold_m": fold, "end_m": end, "waist_m": waist, "slab_m": slab,
            "inner": inner, "soffit": soffit, "sign": sign, "rises": rises, "leg_room_m": room, "leg_m": leg_m, "inside": inside,
            "lines": lines, "levels": levels}


def stair_steel(geometry: Row, bundle: Row) -> list[Row]:
    """One entry per designed stair with the shape, bars and schedule rows of each flight and landing post."""
    frames = (bundle.get("framing") or {}).get("stair_frames") or []
    stock: dict[str, list[Row]] = {}
    for row in (bundle.get("rebar_takeoff") or {}).get("rebar_rows") or ():
        if row["category"] == "stair":
            stock.setdefault(str(row["member_id"]), []).append(row)
    beams = {str(b["id"]): b for b in geometry["ancillary_geometry"].get("beams_v2") or ()}
    result = []
    for frame in frames:
        designs = {str(d["flight_id"]): d for d in frame.get("designs") or ()}
        flights = []
        for number, strip in enumerate(frame["strips"]):
            design = designs.get(str(strip["flight_id"]))
            rows = stock.get(str(design["code"]), []) if design else []
            main = next((r for r in rows if "Stair Main" in r["element"]), None)
            spread = next((r for r in rows if "Stair Distribution" in r["element"]), None)
            near, far = (beams.get(str(strip[key])) for key in ("riser_beam_id", "landing_beam_id"))
            if not design or not main or not spread or not near or not far:
                continue
            material = bundle["profile"]["materials"]
            dia = int(main["size_mm"])
            hook, develop = hook_extension_m(dia), tension_development_mm(dia, material) / 1000
            landing = round(float(strip["landing_m"]) + develop + hook, 3)
            shape = flight_shape(strip, design, number == 0, float(bundle["profile"]["covers_mm"]["slab"]) / 1000,
                                 12 * dia / 1000, develop)
            flights.append({
                "code": str(design["code"]), "strip": strip, "design": design, "main": main, "spread": spread, "shape": shape,
                "each_face": int(main["qty"]) // 2,
                "beams": [{"code": str(b["beam_code"]), "at_m": at, "width_m": float(b["width_m"]), "depth_m": float(b["depth_m"]),
                           "top_m": round(float(b["top_z_m"]) - float(far["top_z_m"]), 4)}
                          for b, at in ((near, 0.0), (far, float(strip["support_m"])))], "cut_m": {"A": round(float(main["length_m"]) - landing, 3), "B": landing},
                "passed": design.get("passed") is True,
            })
        posts = []
        for post in frame["posts"]:
            rows = stock.get(str(post["code"]), [])
            main = next((r for r in rows if "Post Main" in r["element"]), None)
            tie = next((r for r in rows if "Post Tie" in r["element"]), None)
            if main and tie:
                posts.append({**post, "main": main, "tie": tie})
        if flights:
            result.append({"code": str(frame["code"]), "frame": frame, "flights": flights, "posts": posts,
                           "beams": [str(code) for code in frame["beams"] if not str(code).startswith("GB")],
                           "cover_mm": float(bundle["profile"]["covers_mm"]["slab"]),
                           "column_cover_mm": float(bundle["profile"]["covers_mm"]["beam_column"])})
    return result


def stair_steel_sheets(geometry: Row, bundle: Row) -> list[Row]:
    sheets: list[Row] = []
    for stair in stair_steel(geometry, bundle):
        for kind in ("stair_sections", "stair_bends"):
            sheets.append({"id": f"S-13-{len(sheets) + 1:02d}", "kind": kind, "stair": stair})
    return sheets


def stair_steel_metadata(sheet: Row) -> list[Row]:
    """Schedule rows that the sheet names, for comparison with REBAR-SCHEDULE."""
    stair = sheet["stair"]
    rows = [row for f in stair["flights"] for row in (f["main"], f["spread"])]
    rows += [row for p in stair["posts"] for row in (p["main"], p["tie"])]
    return [{"member": str(r["member_id"]), "no": r["no"], "qty": r["qty"], "size_mm": r["size_mm"], "length_m": r["length_m"],
             "weight_kg": r["weight_kg"]} for r in rows]


# ── Drawing ───────────────────────────────────────────────────────────────────


def _outline(c: pdf_canvas.Canvas, points: list[Point], fill: Color) -> None:
    path = c.beginPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.close()
    c.setFillColor(fill)
    c.drawPath(path, fill=1, stroke=1)


def _spread_points(shape: Row, face: str, count: int) -> list[Point]:
    """Even stations of the crossing bars of one face along the flight and the landing."""
    inset = 0.012 if face == "bottom" else -0.012
    line, level = shape["lines"][face], shape["levels"][face]
    bend = _meet(line, level)
    x0, x1 = shape["start_m"] + 0.05, shape["end_m"] - 0.05
    slope = math.hypot(1.0, line[1])
    first = (bend - x0) * slope
    whole = first + x1 - bend
    found = []
    for n in range(count):
        at = whole * n / max(1, count - 1)
        x = x0 + at / slope if at <= first else bend + at - first
        found.append((x, (line[0] + line[1] * x if at <= first else level) + inset))
    return found


def _tag(c: pdf_canvas.Canvas, at: Point, to: Point, text: str, font: str, size: float, ink: Color) -> None:
    c.setStrokeColor(ink)
    c.setLineWidth(0.4)
    wide = c.stringWidth(text, font, size)
    c.line(*at, *to)
    c.setFillColorRGB(1, 1, 1)
    c.rect(to[0] - 1, to[1] - size * 0.35, wide + 2, size * 1.25, fill=1, stroke=0)
    c.setFillColor(ink)
    c.setFont(font, size)
    c.drawString(to[0], to[1], text)


def draw_stair_sections(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    from app.services.generators import structural_steel_sheets as base

    stair = sheet["stair"]
    spans = [f["shape"]["end_m"] + 0.55 for f in stair["flights"]]
    talls = [max(z for _, z in f["shape"]["outline"]) - min(z for _, z in f["shape"]["outline"]) + 0.75 for f in stair["flights"]]
    # Two cards across an A3 sheet leave about 165 mm by 125 mm for each section.
    scale = next((s for s in SECTION_SCALES if max(spans) * 1000 / s <= 165 and max(talls) * 1000 / s <= 125), SECTION_SCALES[-1])
    zone, _, typo = chrome((f"รูปตัดเหล็กบันได {stair['code']}", f"STAIR {stair['code']} REINFORCEMENT SECTIONS"), f"1:{scale}", False)
    x, y, w, h = zone
    size, unit, font = typo.min_label, 1000 * mm / scale, base._font()
    foot = 48 * mm
    c.saveState()
    for flight, card in zip(stair["flights"], base._cards((x, y + foot, w, h - foot), 2, max(1, math.ceil(len(stair["flights"]) / 2)))):
        base._frame(c, card)
        cx, cy, cw, ch = card
        shape, strip, design = flight["shape"], flight["strip"], flight["design"]
        low = base._lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
            f"{flight['code']} กว้าง {1000 * strip['width_m']:.0f} ท้องบันไดหนา {design['waist_mm']:g} ชานพักหนา {design['landing_mm']:g} มม.",
            f"{strip['risers']} ลูกตั้ง × {1000 * strip['rise_m']:.1f} มม. ลูกนอน {1000 * strip['going_m']:.0f} มม. ระยะหุ้ม {stair['cover_mm']:g} มม."
            + ("" if flight["passed"] else " ผลคำนวณยังไม่ผ่าน")], size)
        lowest = min(z for _, z in shape["outline"])
        left = cx + (cw - shape["end_m"] * unit) / 2
        ground = cy + max(16 * mm, (low - cy - (max(z for _, z in shape["outline"]) - lowest) * unit) / 2)

        def at(px: float, pz: float, left: float = left, ground: float = ground, lowest: float = lowest) -> Point:
            return left + px * unit, ground + (pz - lowest) * unit

        c.setStrokeColor(base.INK_PRIMARY)
        c.setLineWidth(0.5)
        for beam in flight["beams"]:
            a = at(beam["at_m"] - beam["width_m"] / 2, beam["top_m"])
            b = at(beam["at_m"] + beam["width_m"] / 2, beam["top_m"] - beam["depth_m"])
            c.setDash(3, 2)
            c.rect(a[0], b[1], b[0] - a[0], a[1] - b[1], fill=0, stroke=1)
            c.setDash()
            c.setFillColor(base.INK_SECONDARY)
            c.setFont(font, size)
            c.drawCentredString((a[0] + b[0]) / 2, b[1] - size * 1.1, beam["code"])
        c.setLineWidth(0.9)
        _outline(c, [at(*p) for p in shape["outline"]], base.CONCRETE)
        for piece in shape["pieces"]:
            base._bar(c, [at(*p) for p in piece["points"]], line=1.1)
        c.setFillColor(base.LINK)
        for face in ("bottom", "top"):
            for point in _spread_points(shape, face, int(flight["spread"]["qty"]) // 2):
                c.circle(*at(*point), 0.55 * mm, fill=1, stroke=0)
        base._measure(c, (at(shape["start_m"], 0)[0], cy + 9 * mm), (at(shape["fold_m"], 0)[0], cy + 9 * mm),
                      f"{shape['fold_m'] - shape['start_m']:.2f}", size)
        base._measure(c, (at(shape["fold_m"], 0)[0], cy + 9 * mm), (at(shape["end_m"], 0)[0], cy + 9 * mm),
                      f"{shape['end_m'] - shape['fold_m']:.2f}", size)
        main, spread = flight["main"], flight["spread"]
        middle = shape["start_m"] + 0.45 * (shape["fold_m"] - shape["start_m"])
        bottom, top = shape["lines"]["bottom"], shape["lines"]["top"]
        # Labels keep to the empty corner on the open side of the slope.
        inner = shape["sign"] > 0
        text_x = cx + 4 * mm if inner else at(shape["fold_m"], 0)[0] - 6 * mm
        text_y = at(0.0, max(z for _, z in shape["outline"]))[1] - size
        _tag(c, at(middle, top[0] + top[1] * middle), (text_x, text_y),
             f"บน DB{main['size_mm']}@{design['bar_spacing_mm']} ({main['no']})", font, size, base.STEEL)
        crossing = _spread_points(shape, "top", int(spread["qty"]) // 2)[3]
        _tag(c, at(*crossing), (text_x, text_y - 2.0 * size),
             f"ขวาง DB{spread['size_mm']}@{design['distribution_spacing_mm']} ({spread['no']})", font, size, base.LINK)
        under = at(middle, bottom[0] + bottom[1] * middle)
        _tag(c, under, (under[0] + (8 * mm if inner else -42 * mm), at(0.0, lowest)[1] + 6 * mm),
             f"ล่าง DB{main['size_mm']}@{design['bar_spacing_mm']} ({main['no']})", font, size, base.STEEL)
    room = [f for f in stair["flights"] if f["shape"]["leg_room_m"] < f["shape"]["leg_m"]]
    cards = base._cards((x, y, w, foot), 2, 1)
    _posts(c, stair, cards[0], size)
    base._frame(c, cards[1])
    cx, cy, cw, ch = cards[1]
    notes = ["หมายเหตุ", "เลขในวงเล็บคือเลขแถวใน REBAR-SCHEDULE เส้นแดงคือเหล็กหลัก จุดเขียวคือเหล็กขวาง กรอบประคือคานรับ",
             "ที่มุมใน เหล็กดึงไขว้ไปผิวตรงข้าม ห้ามดัดเหล็กเส้นเดียวตามมุม ดูชิ้น A และ B ในแผ่นถัดไป"]
    if room:
        gap = min(f["shape"]["leg_room_m"] for f in room)
        notes.append(f"ขางอปลายชานพัก {1000 * room[0]['shape']['leg_m']:.0f} มม. ยาวกว่าช่องว่างแนวตั้ง {1000 * gap:.0f} มม. ให้เอียงขาในระนาบพื้น "
                     "วิศวกรต้องยืนยัน")
    base._lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [*notes, base.REVIEW], size)
    c.restoreState()


def _posts(c: pdf_canvas.Canvas, stair: Row, card: tuple[float, float, float, float], size: float) -> None:
    from app.services.generators import structural_steel_sheets as base

    base._frame(c, card)
    cx, cy, cw, ch = card
    if not stair["posts"]:
        base._lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, ["เสารับชานพัก", "คานชานพักลงเสาของอาคาร ไม่มีเสาเพิ่ม"], size)
        return
    post = stair["posts"][0]
    side = 32 * mm
    left, low = cx + 5 * mm, cy + (ch - side) / 2
    c.setStrokeColor(base.INK_PRIMARY)
    c.setFillColor(base.CONCRETE)
    c.setLineWidth(0.9)
    c.rect(left, low, side, side, fill=1, stroke=1)
    inset = side * stair["column_cover_mm"] / (1000 * post["side_m"])
    c.setStrokeColor(base.LINK)
    c.rect(left + inset, low + inset, side - 2 * inset, side - 2 * inset, fill=0, stroke=1)
    c.setFillColor(base.STEEL)
    for dx in (inset + 1.6 * mm, side - inset - 1.6 * mm):
        for dy in (inset + 1.6 * mm, side - inset - 1.6 * mm):
            c.circle(left + dx, low + dy, 1.2 * mm, fill=1, stroke=0)
    texts = [f"เสารับชานพัก {1000 * post['side_m']:.0f}×{1000 * post['side_m']:.0f} มม. ระยะหุ้ม {stair['column_cover_mm']:g} มม."]
    for row in stair["posts"]:
        main, tie = row["main"], row["tie"]
        texts.append(f"{row['code']} บนคาน {row['host_beam_code']} ระดับ {row['z_bottom_m']:+.2f} ถึง {row['z_top_m']:+.2f} "
                     f"เหล็กยืน {main['qty']}-DB{main['size_mm']} ({main['no']}) ปลอก RB{tie['size_mm']} {tie['qty']} วง ({tie['no']})")
    base._lines(c, left + side + 5 * mm, cy + ch - size - 6, cw - side - 14 * mm, texts, size)


def draw_stair_bends(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    from app.services.generators import structural_steel_sheets as base

    stair = sheet["stair"]
    zone, _, typo = chrome((f"รูปดัดและภาพโปร่งเหล็กบันได {stair['code']}", f"STAIR {stair['code']} BAR SHAPES AND CAGE"), "NTS", False)
    x, y, w, h = zone
    size, font = typo.min_label, base._font()
    rows = []
    for flight in stair["flights"]:
        main, spread = flight["main"], flight["spread"]
        rows.append([flight["code"], f"หลัก DB{main['size_mm']}", str(main["no"]), f"{main['qty']} (ล่าง {flight['each_face']} บน {flight['each_face']})",
                     f"A {flight['cut_m']['A']:.3f} + B {flight['cut_m']['B']:.3f}", f"{main['length_m']:.3f}", f"{main['weight_kg']:.2f}"])
        rows.append([flight["code"], f"ขวาง DB{spread['size_mm']}", str(spread["no"]), str(spread["qty"]), "เส้นตรง",
                     f"{spread['length_m']:.3f}", f"{spread['weight_kg']:.2f}"])
    for post in stair["posts"]:
        for row, name, shape in ((post["main"], f"ยืน DB{post['main']['size_mm']}", "งอฉากสองปลาย"),
                                 (post["tie"], f"ปลอก RB{post['tie']['size_mm']}", "วงสี่เหลี่ยม")):
            rows.append([post["code"], name, str(row["no"]), str(row["qty"]), shape, f"{row['length_m']:.3f}", f"{row['weight_kg']:.2f}"])
    after = base._table(c, zone, typo, "ตารางดัดเหล็กบันได (STAIR BENDING SCHEDULE)",
                        ["ชิ้นงาน", "เหล็ก", "แถว BBS", "จำนวน", "รูปและชิ้น (ม.)", "ตัดรวม (ม.)", "น้ำหนัก (กก.)"],
                        rows, [.16, .13, .09, .17, .22, .12, .11])
    total = math.fsum(float(r["weight_kg"]) for r in stair_steel_metadata(sheet))
    foot = 13 * mm
    cards = base._cards((x, y + foot, w, after - y - foot - 2 * mm), max(1, len(stair["flights"])), 1)
    c.saveState()
    for flight, card in zip(stair["flights"], cards):
        base._frame(c, card)
        _shapes(c, flight, (card[0], card[1], card[2] * 0.42, card[3]), size, font)
        _cage(c, flight, (card[0] + card[2] * 0.42, card[1], card[2] * 0.58, card[3]), size)
    c.restoreState()
    base._lines(c, x, y + foot - size, w, [
        f"น้ำหนักรวม {total:.2f} กก. ตรงกับ REBAR-SCHEDULE ชิ้น A และ B รวมกันคือเหล็กหนึ่งแถว ไม่ใช่เหล็กเพิ่ม "
        f"ความยาวหลังจุดตัดของแต่ละชิ้นคือระยะฝัง {1000 * _develop(stair):.0f} มม. {base.REVIEW}"], size, bold_first=False)


def _develop(stair: Row) -> float:
    flight = stair["flights"][0]
    return float(flight["cut_m"]["B"]) - float(flight["strip"]["landing_m"]) - hook_extension_m(int(flight["main"]["size_mm"]))


def _shapes(c: pdf_canvas.Canvas, flight: Row, area: tuple[float, float, float, float], size: float, font: str) -> None:
    """Each bent piece on its own row, at one common scale."""
    from app.services.generators import structural_steel_sheets as base

    x, y, w, h = area
    low = base._lines(c, x + 3 * mm, y + h - size - 4, w - 5 * mm, [f"รูปดัด {flight['code']}"], size)
    pieces = flight["shape"]["pieces"]
    band = (low - y - 2 * mm) / len(pieces)
    spans = [(max(p[0] for p in piece["points"]) - min(p[0] for p in piece["points"]),
              max(p[1] for p in piece["points"]) - min(p[1] for p in piece["points"])) for piece in pieces]
    unit = min(min((w - 10 * mm) / wide, (band - 2.2 * size) / tall) for wide, tall in spans)
    for number, (piece, (wide, tall)) in enumerate(zip(pieces, spans)):
        base_y = low - (number + 1) * band
        left, floor = min(p[0] for p in piece["points"]), min(p[1] for p in piece["points"])
        shift = (w - wide * unit) / 2
        base._bar(c, [(x + shift + (px - left) * unit, base_y + 1.5 * size + (pz - floor) * unit) for px, pz in piece["points"]], line=1.2)
        c.setFillColor(base.INK_PRIMARY)
        c.setFont(font, size)
        c.drawCentredString(x + w / 2, base_y + 0.2 * size,
                            f"{piece['part']} {FACES[piece['face']]} {flight['each_face']} เส้น ตัด {flight['cut_m'][piece['part']]:.3f} ม.")


def _cage(c: pdf_canvas.Canvas, flight: Row, area: tuple[float, float, float, float], size: float) -> None:
    """The same bars seen through the concrete, in one oblique view."""
    from app.services.generators import structural_steel_sheets as base

    x, y, w, h = area
    low = base._lines(c, x + 3 * mm, y + h - size - 4, w - 5 * mm, ["ภาพโปร่ง เหล็กทุกเส้นในช่วงนี้"], size)
    shape, width = flight["shape"], float(flight["strip"]["width_m"])

    def flat(px: float, across: float, pz: float) -> Point:
        # The view turns against the slope, otherwise the flight would be seen edge on.
        return px - shape["sign"] * 0.42 * across, pz + 0.30 * across

    outline = shape["outline"]
    points = [flat(px, across, pz) for px, pz in outline for across in (0.0, width)]
    points += [flat(px, across, pz) for piece in shape["pieces"] for px, pz in piece["points"] for across in (0.0, width)]
    x0, x1 = min(p[0] for p in points), max(p[0] for p in points)
    y0, y1 = min(p[1] for p in points), max(p[1] for p in points)
    unit = min((w - 8 * mm) / (x1 - x0), (low - y - 4 * mm) / (y1 - y0))
    left, floor = x + (w - (x1 - x0) * unit) / 2, y + (low - y - (y1 - y0) * unit) / 2

    def at(px: float, across: float, pz: float) -> Point:
        a, b = flat(px, across, pz)
        return left + (a - x0) * unit, floor + (b - y0) * unit

    c.setStrokeColor(base.INK_SECONDARY)
    c.setLineWidth(0.35)
    _outline(c, [at(px, width, pz) for px, pz in outline], GLASS)
    cover = (width - float(flight["spread"]["length_m"])) / 2
    for face in ("bottom", "top"):
        for px, pz in _spread_points(shape, face, int(flight["spread"]["qty"]) // 2):
            base._bar(c, [at(px, cover, pz), at(px, width - cover, pz)], base.LINK, line=0.5)
    for piece in shape["pieces"]:
        for n in range(flight["each_face"]):
            across = cover + (width - 2 * cover) * (n / (flight["each_face"] - 1) if flight["each_face"] > 1 else 0.5)
            base._bar(c, [at(px, across, pz) for px, pz in piece["points"]], line=0.8)
    c.setStrokeColor(base.INK_SECONDARY)
    c.setLineWidth(0.35)
    for px, pz in outline:
        c.line(*at(px, 0.0, pz), *at(px, width, pz))
    _outline(c, [at(px, 0.0, pz) for px, pz in outline], Color(0.80, 0.85, 0.90, alpha=0.15))
