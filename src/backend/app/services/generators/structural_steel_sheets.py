"""C4 sheets for setting out, bar details and bar plans, drawn from the frozen Civil V2 record.

Nothing is designed here. A value that the Run does not hold is named as missing, so an older Run keeps its own
bars. Every sheet stays preliminary until an engineer signs it.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import box

from app.services.calculators.civil_v2.framing_register import column_lines
from app.services.calculators.civil_v2.pile_type import pile_outline, pile_type
from app.services.calculators.civil_v2.rc_detailing import (
    confined_hook_mm, detailing_schedule, hook_development_mm, hook_extension_m, hook_tie_pitch_mm, short_hooks, tension_lap_mm,
)
from app.services.calculators.civil_v2.rebar_takeoff import bar_kg_per_m
from app.services.calculators.roof_structure import KEY as ROOF_KEY, ring_bars
from app.services.generators.base import GeneratorInput
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    ARCH_FOOTING_FILL,
    BORDER_SUBTLE,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.stair_steel_sheets import (
    draw_stair_bends, draw_stair_sections, stair_steel_metadata, stair_steel_sheets,
)

Row = dict[str, Any]
Point = tuple[float, float]
PLAN_RATIO = 0.58
SCALES = (50, 75, 100, 150, 200, 250)
TABLE_ROWS = 26
PILES_ACROSS = 3
SPANS_ACROSS = 7
LINES_DOWN = 3
STEEL = Color(0.67, 0.19, 0.065)
LINK = Color(0.02, 0.39, 0.45)
CONCRETE = Color(0.96, 0.97, 0.98)
BEAM_INK = Color(0.22, 0.30, 0.45)
WAYS = {"X": "ล่าง ขนานแกน X", "Y": "ล่าง ขนานแกน Y", "long_top": "บน ตามยาว", "long_bot": "ล่าง ตามยาว",
        "transverse": "ล่าง ตามขวาง"}
KINDS = {"isolated": "ฐานแผ่", "combined": "ฐานร่วม", "pile_cap": "ฐานบนเข็ม"}
REVIEW = "แบบเบื้องต้น ห้ามใช้ก่อสร้าง วิศวกรต้องตรวจและยืนยันก่อน"


def _font(bold: bool = False) -> str:
    return str(get_pdf_font_name(bold=bold))


def _chunks(rows: Sequence[Any], size: int) -> list[Sequence[Any]]:
    return [rows[i:i + size] for i in range(0, len(rows), size)]


# ── What the frozen Run holds ─────────────────────────────────────────────────


def footing_rows(geometry: Row, bundle: Row) -> list[Row]:
    """Centre, distance from the nearest axes and pile centres of every footing, in metres."""
    tops = {line["footing"]: line["footing_top_m"] for line in column_lines(geometry, bundle)}
    axes = _axes(geometry)
    result = []
    for row in geometry["ancillary_geometry"]["foundations_v2"]:
        width, length = float(row["width_m"]), float(row["length_m"])
        x, y = float(row["x_m"]) + width / 2, float(row["y_m"]) + length / 2
        near = {}
        for name, value in (("X", x), ("Y", y)):
            if axes[name]:
                label, position = min(axes[name], key=lambda axis: abs(axis[1] - value))
                near[name] = (label, round(value - position, 4))
        code = str(row["footing_code"])
        result.append({
            "code": code, "kind": str(row["foundation_type"]), "x_m": x, "y_m": y, "width_m": width, "length_m": length,
            "depth_m": float(row["depth_m"]), "top_m": tops.get(code), "near": near, "source": row,
            "piles": [{"code": f"{code}-{i}", "x_m": x + float(px), "y_m": y + float(py)}
                      for i, (px, py) in enumerate(row.get("pile_coordinates_local_m") or (), start=1)],
            "pile_mm": float(row["pile_diameter_mm"]) if row.get("pile_diameter_mm") else None,
        })
    return result


def _axes(geometry: Row) -> dict[str, list[tuple[str, float]]]:
    found: dict[str, list[tuple[str, float]]] = {"X": [], "Y": []}
    for grid in geometry["ancillary_geometry"].get("structural_grids_v2") or ():
        found[str(grid["axis_direction"]).upper()].append((str(grid["axis_label"]), float(grid["position_m"])))
    return {key: sorted(rows, key=lambda row: row[1]) for key, rows in found.items()}


def footing_bars(row: Row, cover_mm: float) -> list[Row]:
    """Bar sets of one footing. The end allowance is what the scheduled cut has beyond the straight part."""
    rebar = row.get("rebar") or {}
    sets = list(rebar.get("bar_sets") or ())
    if not sets and rebar.get("bars_per_direction") and rebar.get("cut_length_m"):
        sets = [{"direction": way, "qty": rebar["bars_per_direction"], "diameter_mm": rebar["diameter_mm"],
                 "cut_length_m": rebar["cut_length_m"]} for way in ("X", "Y")]
    width, length = float(row["width_m"]), float(row["length_m"])
    along = {"X": width, "Y": length, "long_top": max(width, length), "long_bot": max(width, length),
             "transverse": min(width, length)}
    result = []
    for item in sets:
        way = str(item["direction"])
        straight = along[way] - 2 * cover_mm / 1000
        result.append({"way": way, "count": int(item["qty"]), "dia": int(item["diameter_mm"]),
                       "cut_m": float(item["cut_length_m"]),
                       "end_mm": max(0, round(500 * (float(item["cut_length_m"]) - straight)))})
    return result


def footing_groups(rows: list[Row], cover_mm: float) -> list[Row]:
    groups: dict[tuple[Any, ...], Row] = {}
    for item in rows:
        bars = footing_bars(item["source"], cover_mm)
        local = tuple((round(p["x_m"] - item["x_m"], 4), round(p["y_m"] - item["y_m"], 4)) for p in item["piles"])
        key = (item["kind"], item["width_m"], item["length_m"], item["depth_m"], item["pile_mm"], local,
               tuple((b["way"], b["count"], b["dia"], b["cut_m"]) for b in bars))
        groups.setdefault(key, {**item, "codes": [], "bars": bars, "local": local})["codes"].append(item["code"])
    return list(groups.values())


def column_sections(lines: list[Row]) -> list[Row]:
    """Distinct sections of the columns and pedestals with every member that uses them."""
    groups: dict[tuple[Any, ...], Row] = {}
    for line in lines:
        for segment in line["segments"]:
            main, tie = segment["main"], segment["tie"]
            pitch = str(tie["remark"]).split("@", 1)[1].removesuffix("mm") if "@" in str(tie["remark"]) else "?"
            key = ("เสา", segment["width_mm"], segment["depth_mm"], main["qty"], main["size_mm"], tie["size_mm"], pitch)
            groups.setdefault(key, {"codes": []})["codes"].append(segment["code"])
        post = line["pedestal"]
        if post and line["pedestal_height_m"] > 0:
            side = 1000 * float(post["side_m"])
            key = ("ตอม่อ", side, side, post["bar_count"], post["bar_diameter_mm"], post["tie_diameter_mm"],
                   str(post["tie_spacing_mm"]))
            groups.setdefault(key, {"codes": []})["codes"].append(str(post["pedestal_code"]))
    names = ("kind", "width_mm", "depth_mm", "count", "dia", "link", "pitch")
    return [{**dict(zip(names, key, strict=True)), **row} for key, row in groups.items()]


def _between_beam_faces(beam: Row, members: dict[str, Row]) -> float | None:
    """Measure a secondary span between its two named, perpendicular bearing beams."""
    supports = beam.get("supports") or ()
    if len(supports) != 2 or any(s.get("kind") != "beam" for s in supports):
        return None
    along, across = ("x", "y") if beam["axis"] == "X" else ("y", "x")
    ends = [float(beam[f"{end}_{along}_m"]) for end in ("start", "end")]
    widths = []
    for end, point, support in zip(("start", "end"), ends, supports, strict=True):
        other = members.get(str(support.get("beam_id")))
        if not other or other["axis"] == beam["axis"] or other["floor_number"] != beam["floor_number"]:
            return None
        station = float(beam[f"{end}_{across}_m"])
        extent = sorted(float(other[f"{side}_{across}_m"]) for side in ("start", "end"))
        if not extent[0] - 0.0005 <= station <= extent[1] + 0.0005:
            return None
        if any(abs(float(other[f"{side}_{along}_m"]) - point) > 0.0005 for side in ("start", "end")):
            return None
        width = float(other.get("width_m") or 0)
        if not math.isfinite(width) or width <= 0:
            return None
        widths.append(width)
    clear = abs(ends[1] - ends[0]) - sum(widths) / 2
    return round(clear, 6) if clear > 0 else None


def beam_lines(geometry: Row, bundle: Row) -> list[Row]:
    """Beams that follow each other on one axis, with the bars and end shapes of the bar schedule."""
    ancillary = geometry["ancillary_geometry"]
    stock: dict[str, list[Row]] = {}
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        stock.setdefault(str(row["member_id"]), []).append(row)
    designs = {str(b["beam_id"]): b for b in bundle["beam_designs"]}
    grid_of = {str(c["stack_id"]): str((c.get("properties") or {}).get("grid_ref") or c["column_label"])
               for c in ancillary["columns_v2"]}
    members = {str(b["id"]): b for b in ancillary["beams_v2"]}
    codes = {key: str(b["beam_code"]) for key, b in members.items()}
    axes = _axes(geometry)
    groups: dict[tuple[int, str, float, float], list[Row]] = {}
    for beam in ancillary["beams_v2"]:
        axis = str(beam["axis"])
        across, along = ("y", "x") if axis == "X" else ("x", "y")
        key = (int(beam["floor_number"]), axis, round(float(beam[f"start_{across}_m"]), 3), round(float(beam["top_z_m"]), 3))
        lo, hi = sorted((float(beam[f"start_{along}_m"]), float(beam[f"end_{along}_m"])))
        flipped = float(beam[f"start_{along}_m"]) > float(beam[f"end_{along}_m"])
        code, design = str(beam["beam_code"]), designs.get(str(beam["id"])) or {}
        bars = stock.get(code, [])
        main = next(r for r in bars if "Beam Main" in r["element"])
        ends = list(main.get("ends") or ())
        names = []
        supports = beam.get("supports") or [{"kind": "column", "stack_id": s} for s in beam["support_stack_ids"]]
        for support in supports:
            names.append(grid_of.get(str(support["stack_id"]), "เสา") if support["kind"] == "column" else
                         f"คาน {codes.get(str(support.get('beam_id')), '')}".strip() if support["kind"] == "beam" else
                         str(support["code"]))
        if flipped:
            names, ends = names[::-1], ends[::-1]
        # Frozen BBS lengths remain a design record. Show the measured clear
        # span separately when the supporting section grew after layout.
        recorded = float(beam["clear_length_m"])
        measured = _between_beam_faces(beam, members)
        differs = measured is not None and abs(measured - recorded) > 0.0005
        groups.setdefault(key, []).append({
            "code": code, "lo": lo, "hi": hi, "supports": names, "ends": ends, "main": main,
            "link": next(r for r in bars if "Beam Stirrup" in r["element"]),
            "extra": next((r for r in bars if "Top Extra" in r["element"]), None),
            "width_mm": 1000 * float(beam["width_m"]), "depth_mm": 1000 * float(beam["depth_m"]),
            "clear_m": measured if differs else recorded, "top": design.get("top_bar_count"),
            **({"recorded_clear_m": recorded} if differs else {}),
            "bottom": design.get("bottom_bar_count"), "detail": design.get("detail") or {},
            "zones": design.get("stirrup_zones_mm") or [design.get("stirrup_pitch_mm")] * 3,
            "passed": design.get("passed") is True,
        })
    lines = []
    for (floor, axis, station, _), spans in sorted(groups.items()):
        runs: list[list[Row]] = []
        for span in sorted(spans, key=lambda s: s["lo"]):
            if runs and abs(runs[-1][-1]["hi"] - span["lo"]) < 0.011:
                runs[-1].append(span)
            else:
                runs.append([span])
        name = next((label for label, value in axes["Y" if axis == "X" else "X"] if abs(value - station) < 0.011), None)
        lines += [{"floor": floor, "axis": axis, "station_m": station, "grid": name, "spans": run} for run in runs]
    return lines


def slab_bars(floor: Row, bundle: Row) -> list[Row]:
    """Both bar sets of every slab panel of one storey."""
    stock: dict[str, list[Row]] = {}
    for row in bundle["rebar_takeoff"]["rebar_rows"]:
        if row["category"] == "slab":
            stock.setdefault(str(row["member_id"]), []).append(row)
    result = []
    for number, panel in enumerate(floor["panels"], start=1):
        bars = stock[panel["code"]]
        # The takeoff calls the short span X. The plan needs the direction in which each set lies.
        first = next(r for r in bars if "Slab Main X" in r["element"])
        second = next(r for r in bars if "Slab Dist Y" in r["element"])
        if panel["shape"] is not None:
            a, b, d, e = panel["shape"].bounds
            short, long = float(panel["design"]["lx_m"]), float(panel["design"]["ly_m"])
            if abs(d - a - long) + abs(e - b - short) < abs(d - a - short) + abs(e - b - long):
                first, second = second, first
        result.append({**panel, "number": number, "ground": panel["action"] == "slab_on_ground",
                       "x": first, "y": second})
    return result


def ring_rows(geometry: Row, bundle: Row) -> list[Row]:
    """Bars of the concrete ring beams, with the same lengths that the budget already bills as one row."""
    structure = (geometry.get("ancillary_geometry") or {}).get(ROOF_KEY)
    if not structure:
        return []
    material = bundle["profile"]["materials"]
    result = []
    for ring in structure["ring_beams"]:
        design, bars = ring["design"], ring_bars(ring, material)
        main = bars["main_m"] * bars["main_count"] * bar_kg_per_m(design["bar_mm"])
        link = bars["link_m"] * bars["link_count"] * bar_kg_per_m(design["link_mm"])
        result.append({"code": str(ring["code"]), "ring": ring, "design": design, **bars,
                       "main_kg": main, "link_kg": link, "kg": main + link})
    return result


def gable_steel_kg(geometry: Row) -> float:
    structure = (geometry.get("ancillary_geometry") or {}).get(ROOF_KEY) or {}
    return math.fsum(float(g["steel_kg"]) for g in structure.get("gables") or ())


def steel_sheets(geometry: Row, bundle: Row, floors: list[Row], lines: list[Row]) -> list[Row]:
    """Sheets that follow the framing plans and the column schedule."""
    cover = float(bundle["profile"]["covers_mm"]["footing_earth"])
    footings, axes = footing_rows(geometry, bundle), _axes(geometry)
    hook_rule = "edge_hook_rule" in bundle["profile"]["framing_policy"]
    piles = [(pile, item) for item in footings for pile in item["piles"]]
    grids = geometry["ancillary_geometry"].get("structural_grids_v2") or []
    columns = floors[0]["columns"]
    sheets: list[Row] = [{"id": "S-05-01", "kind": "setting_out", "footings": footings, "axes": axes, "grids": grids,
                          "columns": columns}]
    tables = [{"kind": "footing_table", "rows": part} for part in _chunks(footings, TABLE_ROWS)]
    tables += [{"kind": "pile_table", "rows": part} for part in _chunks(piles, PILES_ACROSS * TABLE_ROWS)]
    sheets += [{**row, "id": f"S-05-T{n}"} for n, row in enumerate(tables, start=1)]
    for n, part in enumerate(_chunks(footing_groups(footings, cover), 4), start=1):
        sheets.append({"id": f"S-06-{n:02d}", "kind": "footing_details", "groups": part, "cover": cover})
    spans = beam_lines(geometry, bundle)
    parts: list[Row] = []
    for line in spans:
        for part in _chunks(line["spans"], SPANS_ACROSS):
            parts.append({**line, "spans": part})
    for n, group in enumerate(_chunks(parts, LINES_DOWN), start=1):
        sheets.append({"id": f"S-09-{n:02d}", "kind": "beam_lines", "lines": group})
    every = [(line, span) for line in spans for span in line["spans"]]
    for n, chunk in enumerate(_chunks(every, TABLE_ROWS), start=1):
        sheets.append({"id": f"S-09-T{n}", "kind": "beam_table", "rows": chunk, "short": short_hooks(bundle),
                       "confined": hook_rule})
    for floor in floors:
        if floor["panels"]:
            sheets.append({"id": f"S-10-F{floor['number']}", "kind": "slab_bars", "floor": floor,
                           "panels": slab_bars(floor, bundle)})
    sheets += stair_steel_sheets(geometry, bundle)
    sections = column_sections(lines)
    for n, section in enumerate(_chunks(sections, 8), start=1):
        sheets.append({"id": f"S-15-{n:02d}", "kind": "column_sections", "sections": section,
                       "cover": float(bundle["profile"]["covers_mm"]["beam_column"])})
    material = bundle["profile"]["materials"]
    sizes = {int(r["size_mm"]) for r in bundle["rebar_takeoff"]["rebar_rows"] if str(r["grade"]) == str(material["main_rebar_grade"])}
    ends = [(span, end) for _, span in every for end in span["ends"]]
    sheets.append({"id": "S-17-01", "kind": "bends", "rows": detailing_schedule(material, sizes), "material": material})
    sheets.append({"id": "S-17-02", "kind": "joints", "lines": lines,
                   "outer": next(((s, e) for s, e in ends if e["kind"] == "hook"), None),
                   "inner": next(((s, e) for s, e in ends if e["kind"] == "lap"), None),
                   "slab": next((p for s in sheets if s["kind"] == "slab_bars" for p in s["panels"] if not p["ground"]), None),
                   "material": material})
    if rings := ring_rows(geometry, bundle):
        sheets.append({"id": "S-18-01", "kind": "ring_plan", "rings": rings, "axes": axes, "grids": grids, "columns": columns})
        for n, chunk in enumerate(_chunks(_ring_sections(rings), 8), start=2):
            sheets.append({"id": f"S-18-{n:02d}", "kind": "ring_sections", "sections": chunk,
                           "cover": float(rings[0]["design"]["cover_mm"])})
        for n, chunk in enumerate(_chunks(rings, TABLE_ROWS), start=1):
            sheets.append({"id": f"S-18-T{n}", "kind": "ring_table", "rows": chunk, "every": rings, "confined": hook_rule,
                           "gable_kg": gable_steel_kg(geometry), "material": material})
    return sheets


def _ring_sections(rings: list[Row]) -> list[Row]:
    groups: dict[tuple[Any, ...], Row] = {}
    for row in rings:
        d = row["design"]
        key = ("คานรับหลังคา", d["width_mm"], d["depth_mm"], d["bars_each_face"], d["bar_mm"], d["link_mm"], str(d["link_pitch_mm"]))
        groups.setdefault(key, {"codes": []})["codes"].append(row["code"])
    names = ("kind", "width_mm", "depth_mm", "each_face", "dia", "link", "pitch")
    return [{**dict(zip(names, key, strict=True)), "count": 2 * key[3], **row} for key, row in groups.items()]


def steel_metadata(sheets: list[Row]) -> Row:
    """What the sheets state, so that a reader can compare it with the frozen record."""
    result: Row = {}
    for sheet in sheets:
        if sheet["kind"] == "setting_out":
            result["footings"] = [{"code": f["code"], "x_m": round(f["x_m"], 4), "y_m": round(f["y_m"], 4),
                                   "piles": [[p["code"], round(p["x_m"], 4), round(p["y_m"], 4)] for p in f["piles"]]}
                                  for f in sheet["footings"]]
        elif sheet["kind"] == "ring_table":
            result["ring_steel_kg"] = round(math.fsum(r["kg"] for r in sheet["every"]), 2)
        elif sheet["kind"] == "stair_bends":
            result.setdefault("stair_bars", []).extend(stair_steel_metadata(sheet))
        elif sheet["kind"] == "beam_table":
            result.setdefault("beam_lines", []).extend(span["code"] for _, span in sheet["rows"])
    return result


# ── Drawing ───────────────────────────────────────────────────────────────────


class _Plan:
    """A plan at a printed scale with room for the axis bubbles and the dimension chains."""

    LEFT, LOW, FAR = 21 * mm, 21 * mm, 12 * mm

    def __init__(self, c: pdf_canvas.Canvas, points: list[Point], chrome: Any, titles: tuple[str, str]) -> None:
        self.c = c
        self.x0, self.x1 = min(p[0] for p in points) - 0.15, max(p[0] for p in points) + 0.15
        self.y0, self.y1 = min(p[1] for p in points) - 0.15, max(p[1] for p in points) + 0.15
        room_w, room_h, _, _ = adaptive_sheet_viewport_mm("A3", "landscape", plan_width_ratio=PLAN_RATIO)
        room_w, room_h = room_w - 34.0, room_h - 45.0
        need = max((self.x1 - self.x0) * 1000 / room_w, (self.y1 - self.y0) * 1000 / room_h)
        self.scale = next((s for s in SCALES if need <= s), math.ceil(need))
        (left, bottom, width, height), self.panel, self.typo = chrome(titles, f"1:{self.scale}", True)
        top = draw_go_eng_view_title(c, left, bottom + height, *titles, f"1:{self.scale}", self.typo, max_width=width)
        self.unit = 1000 * mm / self.scale
        free_w = width - self.LEFT - self.FAR - (self.x1 - self.x0) * self.unit
        free_h = top - bottom - self.LOW - self.FAR - (self.y1 - self.y0) * self.unit
        self.ox, self.oy = left + self.LEFT + max(0.0, free_w / 2), bottom + self.LOW + max(0.0, free_h / 2)
        self.occupied: list[Any] = []
        self.missing: list[str] = []

    def at(self, x: float, y: float) -> Point:
        return self.ox + (x - self.x0) * self.unit, self.oy + (y - self.y0) * self.unit

    def block(self, x0: float, y0: float, x1: float, y1: float) -> None:
        self.occupied.append(box(x0, y0, x1, y1))

    def place(self, text: str, spots: Iterable[tuple[float, float, int]], color: Color = INK_PRIMARY, bold: bool = False) -> bool:
        c, font, size = self.c, _font(bold), self.typo.min_label
        wide, tall = c.stringWidth(text, font, size) / 2 + 1.2, size * 0.58
        for px, py, turn in spots:
            half_x, half_y = (tall, wide) if turn else (wide, tall)
            area = box(px - half_x, py - half_y, px + half_x, py + half_y)
            if any(area.intersects(other) for other in self.occupied):
                continue
            self.occupied.append(area)
            c.saveState()
            c.translate(px, py)
            c.rotate(turn)
            c.setFillColorRGB(1, 1, 1)
            c.rect(-wide, -size * 0.45, 2 * wide, size * 0.95, fill=1, stroke=0)
            c.setFillColor(color)
            c.setFont(font, size)
            c.drawCentredString(0, -size * 0.32, text)
            c.restoreState()
            return True
        self.missing.append(text)
        return False

    def axes(self, grids: list[Row]) -> None:
        c = self.c
        for grid in grids:
            position, vertical = float(grid["position_m"]), str(grid["axis_direction"]).upper() == "X"
            a, b = ((self.at(position, self.y0), self.at(position, self.y1)) if vertical
                    else (self.at(self.x0, position), self.at(self.x1, position)))
            bx, by = (b[0], b[1] + 6 * mm) if vertical else (b[0] + 6 * mm, b[1])
            c.setStrokeColorRGB(0.25, 0.48, 0.35)
            c.setLineWidth(0.35)
            c.setDash(3.5 * mm, 2.0 * mm)
            c.line(*a, *b)
            c.setDash()
            c.setStrokeColor(ACCENT_NAVY)
            c.setFillColorRGB(1, 1, 1)
            c.setLineWidth(0.6)
            c.circle(bx, by, 4.5 * mm, fill=1, stroke=1)
            c.setFillColor(INK_PRIMARY)
            c.setFont(_font(True), self.typo.min_label)
            c.drawCentredString(bx, by - 3.6, str(grid["axis_label"]))
            self.block(bx - 4.6 * mm, by - 4.6 * mm, bx + 4.6 * mm, by + 4.6 * mm)

    def chain(self, values: list[float], axis: str, lane_mm: float) -> None:
        """Dimensions between neighbouring stations, below the plan for X and left of it for Y."""
        values = sorted({round(v, 4) for v in values})
        if len(values) < 2:
            return
        c = self.c
        low = (self.at(0, self.y0)[1] if axis == "X" else self.at(self.x0, 0)[0]) - lane_mm * mm
        spots = [self.at(v, 0)[0] if axis == "X" else self.at(0, v)[1] for v in values]
        c.setStrokeColor(INK_SECONDARY)
        c.setLineWidth(0.4)

        def stroke(a: float, b: float, u: float, v: float) -> None:
            c.line(*((a, b, u, v) if axis == "X" else (b, a, v, u)))

        stroke(spots[0], low, spots[-1], low)
        for spot in spots:
            stroke(spot, low - 1.2 * mm, spot, low + 2.2 * mm)
            stroke(spot - 0.9 * mm, low - 0.9 * mm, spot + 0.9 * mm, low + 0.9 * mm)
        for a, b, p, q in zip(values, values[1:], spots, spots[1:]):
            middle, turn = (p + q) / 2, 0 if axis == "X" else 90
            tries: list[Point] = [(middle, low + d) for d in (2.4 * mm, -2.4 * mm)] + [(middle, low - 5.6 * mm)]
            self.place(f"{b - a:.3f}", [(*(t if axis == "X" else (t[1], t[0])), turn) for t in tries])

    def rect(self, x: float, y: float, w: float, h: float, *, fill: Color | None = None, stroke: bool = True) -> None:
        px, py = self.at(x, y)
        if fill is not None:
            self.c.setFillColor(fill)
        self.c.rect(px, py, w * self.unit, h * self.unit, fill=int(fill is not None), stroke=int(stroke))


def draw_steel_sheet(c: pdf_canvas.Canvas, data: GeneratorInput, sheet: Row, chrome: Any) -> None:
    """``chrome(titles, scale, side_panel)`` opens the page and returns its zones."""
    {
        "setting_out": _setting_out, "footing_table": _footing_table, "pile_table": _pile_table,
        "footing_details": _footing_details, "beam_lines": _beam_lines, "beam_table": _beam_table,
        "slab_bars": _slab_bars, "column_sections": _sections, "bends": _bends, "joints": _joints,
        "ring_plan": _ring_plan, "ring_sections": _sections, "ring_table": _ring_table,
        "stair_sections": draw_stair_sections, "stair_bends": draw_stair_bends,
    }[sheet["kind"]](c, sheet, chrome)


def _notes(c: pdf_canvas.Canvas, zone: tuple[float, ...], top: float, typo: SheetTypography, notes: list[str]) -> None:
    x, y, w, _ = zone
    draw_go_eng_panel_notes(c, x, top, w, section_title="หมายเหตุ (NOTES)", notes=notes, typo=typo,
                            font_size=typo.min_label, min_y=y + 2)


def _table(c: pdf_canvas.Canvas, zone: tuple[float, ...], typo: SheetTypography, title: str, headers: list[str],
           rows: list[list[str]], ratios: list[float]) -> float:
    x, y, w, h = zone
    return float(draw_go_eng_panel_table(
        c, x, y + h, w, section_title=title, headers=headers, rows=rows, typo=typo, col_ratios=ratios,
        font_size=typo.min_label, require_complete=True, min_y=y + 4))


def _near(item: Row, axis: str) -> str:
    label, off = item["near"].get(axis, ("-", 0.0))
    return f"{label} {off:+.3f}" if abs(off) > 0.0005 else f"{label} ตรงแนว"


def _setting_out(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    footings, axes = sheet["footings"], sheet["axes"]
    points = [(f["x_m"] + s * f["width_m"] / 2, f["y_m"] + s * f["length_m"] / 2) for f in footings for s in (-1, 1)]
    points += [(col["x_m"], col["y_m"]) for col in sheet["columns"]]
    c_plan = _Plan(c, points, chrome, ("ผังระยะฐานรากและเข็ม", "FOUNDATION SETTING OUT"))
    c.saveState()
    c_plan.axes(sheet["grids"])
    for item in footings:
        x, y = item["x_m"] - item["width_m"] / 2, item["y_m"] - item["length_m"] / 2
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.8)
        c_plan.rect(x, y, item["width_m"], item["length_m"])
        px, py = c_plan.at(item["x_m"], item["y_m"])
        c.setStrokeColor(STEEL)
        c.setLineWidth(0.6)
        c.line(px - 2 * mm, py, px + 2 * mm, py)
        c.line(px, py - 2 * mm, px, py + 2 * mm)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(0.7)
        for pile in item["piles"]:
            side = item["pile_mm"] / 1000
            c_plan.rect(pile["x_m"] - side / 2, pile["y_m"] - side / 2, side, side)
    for column in sheet["columns"]:
        c.setFillColor(SLATE_HEADER)
        c_plan.rect(column["x_m"] - column["width_m"] / 2, column["y_m"] - column["depth_m"] / 2,
                    column["width_m"], column["depth_m"], fill=SLATE_HEADER, stroke=False)
    for item in footings:
        x0, y0 = c_plan.at(item["x_m"] - item["width_m"] / 2, item["y_m"] - item["length_m"] / 2)
        x1, y1 = c_plan.at(item["x_m"] + item["width_m"] / 2, item["y_m"] + item["length_m"] / 2)
        c_plan.block(x0, y0, x1, y1)
    for axis, lane in (("X", 6.0), ("Y", 6.0)):
        stations = [value for _, value in axes[axis]]
        c_plan.chain(stations, axis, lane)
        if len(stations) > 2:
            c_plan.chain([stations[0], stations[-1]], axis, lane + 10.0)
    for item in footings:
        x0, y0 = c_plan.at(item["x_m"] - item["width_m"] / 2, item["y_m"] - item["length_m"] / 2)
        x1, y1 = c_plan.at(item["x_m"] + item["width_m"] / 2, item["y_m"] + item["length_m"] / 2)
        text = item["code"] + (f" เข็ม {len(item['piles'])} ต้น" if item["piles"] else "")
        half = c.stringWidth(text, _font(True), c_plan.typo.min_label) / 2 + 3
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        spots = [(px, py, 0) for py in (y1 + 8, y0 - 8, y1 + 20, y0 - 20) for px in (cx, x1 + half, x0 - half)]
        spots += [(x1 + half, cy, 0), (x0 - half, cy, 0)]
        if not c_plan.place(text, spots, ACCENT_NAVY, True):
            c_plan.place(item["code"], [(cx, cy + d, 0) for d in (14, -14)], ACCENT_NAVY, True)
    c.restoreState()

    px, py, pw, ph = c_plan.panel
    rows = []
    for axis, label in (("X", "ตั้ง"), ("Y", "นอน")):
        stations = axes[axis]
        for index, (name, value) in enumerate(stations):
            step = f"{value - stations[index - 1][1]:.3f}" if index else "จุดเริ่ม"
            rows.append([name, label, f"{value - stations[0][1]:.3f}", step])
    after = _table(c, (px, py, pw, ph), c_plan.typo, "แนวกริดสำหรับวางผัง (AXES)",
                   ["กริด", "แนว", "จากแนวแรก (ม.)", "จากแนวก่อน (ม.)"], rows, [0.18, 0.18, 0.32, 0.32])
    notes = [
        "กากบาทคือศูนย์ฐาน พิกัด ระยะเยื้องจากกริด และศูนย์เข็มทุกต้นอยู่ในตาราง S-05-T",
        "ระยะเป็นเมตร วัดจากศูนย์เสาของแบบนี้ ต้องสำรวจหมุดและแนวเขตจริงก่อนวางผัง",
    ]
    sizes = sorted({item["pile_mm"] for item in footings if item["piles"]})
    if sizes:
        notes.insert(1, f"เข็ม {', '.join(pile_outline(size) for size in sizes)} กรอบสี่เหลี่ยมในผังคือขอบนอกของเข็ม "
                        "ชนิด ความยาว และกำลังเข็มรอวิศวกรยืนยัน")
    if c_plan.missing:
        notes.append("ข้อความที่ไม่มีที่ว่างในผัง ดูค่าในตาราง: " + ", ".join(c_plan.missing))
    notes.append(REVIEW)
    _notes(c, (px, py, pw, ph), after, c_plan.typo, notes)


def _footing_table(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("ตารางวางผังฐานราก", "FOOTING COORDINATES"), "NTS", False)
    rows = [[f["code"], KINDS.get(f["kind"], f["kind"]), f"{f['x_m']:.3f}", f"{f['y_m']:.3f}", _near(f, "X"), _near(f, "Y"),
             f"{f['width_m']:.2f}×{f['length_m']:.2f}×{f['depth_m']:.2f}", "-" if f["top_m"] is None else f"{f['top_m']:+.3f}",
             f"{len(f['piles'])} ต้น {pile_type(f['pile_mm'])}" if f["piles"] else "-"] for f in sheet["rows"]]
    after = _table(c, zone, typo, "ศูนย์ฐานเทียบกริด (FOOTING CENTRES)",
                   ["ฐาน", "ชนิด", "X (ม.)", "Y (ม.)", "กริดตั้ง (ม.)", "กริดนอน (ม.)", "กว้าง×ยาว×หนา (ม.)", "หลังฐาน (ม.)", "เข็ม"],
                   rows, [.08, .10, .10, .10, .12, .12, .18, .10, .10])
    _notes(c, zone, after, typo, ["X และ Y เป็นพิกัดเดียวกับโมเดลสามมิติและ IFC ระยะ + อยู่ขวาหรือเหนือกริดในผัง",
                                  "ระดับหลังฐานเป็นค่าร่าง รอผลสำรวจดิน " + REVIEW])


def _pile_table(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("ตารางศูนย์เสาเข็ม", "PILE COORDINATES"), "NTS", False)
    cells = [[pile["code"], pile_type(item["pile_mm"]), f"{pile['x_m']:.3f}", f"{pile['y_m']:.3f}"] for pile, item in sheet["rows"]]
    height = math.ceil(len(cells) / PILES_ACROSS)
    rows = [[value for block in range(PILES_ACROSS)
             for value in (cells[block * height + n] if block * height + n < len(cells) else [""] * 4)] for n in range(height)]
    after = _table(c, zone, typo, "ศูนย์เข็มรายต้น (PILE CENTRES)", ["เข็ม", "ชนิด", "X (ม.)", "Y (ม.)"] * PILES_ACROSS,
                   rows, [.30, .20, .25, .25] * PILES_ACROSS)
    _notes(c, zone, after, typo, ["เลขท้ายรหัสเข็มตรงกับเลขในแบบขยายฐานแผ่น S-06",
                                  "ชนิดเข็มเป็นค่าตั้งต้นของแบบร่าง ความยาวและกำลังรอผลสำรวจดิน " + REVIEW])


def _lines(c: pdf_canvas.Canvas, x: float, y: float, width: float, texts: Iterable[str], size: float, *, bold_first: bool = True) -> float:
    """Wrapped lines from the top down. Returns the baseline after the last line."""
    c.setFillColor(INK_PRIMARY)
    for index, text in enumerate(texts):
        font = _font(bold_first and index == 0)
        c.setFont(font, size)
        for line in simpleSplit(text, font, size, width):
            c.drawString(x, y, line)
            y -= size * 1.32
    return y


def _measure(c: pdf_canvas.Canvas, a: Point, b: Point, text: str, size: float) -> None:
    """One dimension line with its text on the outer side, horizontal or vertical."""
    c.setStrokeColor(INK_SECONDARY)
    c.setLineWidth(0.4)
    c.line(*a, *b)
    flat = abs(a[1] - b[1]) < 0.01
    for x, y in (a, b):
        c.line(*((x, y - 3, x, y + 3) if flat else (x - 3, y, x + 3, y)))
    c.setFillColor(INK_PRIMARY)
    c.setFont(_font(), size)
    if flat:
        c.drawCentredString((a[0] + b[0]) / 2, a[1] - size * 1.05, text)
    else:
        c.saveState()
        c.translate(a[0] - 4, (a[1] + b[1]) / 2)
        c.rotate(90)
        c.drawCentredString(0, 0, text)
        c.restoreState()


def _bar(c: pdf_canvas.Canvas, points: list[Point], color: Color = STEEL, line: float = 1.2) -> None:
    c.setStrokeColor(color)
    c.setLineWidth(line)
    path = c.beginPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    c.drawPath(path)


def _cards(zone: tuple[float, ...], across: int, down: int) -> list[tuple[float, float, float, float]]:
    x, y, w, h = zone
    return [(x + col * w / across + 1.5 * mm, y + h - (row + 1) * h / down + 1.5 * mm, w / across - 3 * mm, h / down - 3 * mm)
            for row in range(down) for col in range(across)]


def _frame(c: pdf_canvas.Canvas, card: tuple[float, float, float, float]) -> None:
    c.setStrokeColor(BORDER_SUBTLE)
    c.setLineWidth(0.6)
    c.rect(*card, fill=0, stroke=1)


def _footing_details(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("แบบขยายเหล็กฐานราก", "FOOTING REINFORCEMENT"), "NTS", False)
    x, y, w, h = zone
    size, cover = typo.min_label, sheet["cover"]
    c.saveState()
    for group, card in zip(sheet["groups"], _cards((x, y + 9 * mm, w, h - 9 * mm), 2, 2)):
        _frame(c, card)
        cx, cy, cw, ch = card
        bars = {b["way"]: b for b in group["bars"]}
        texts = [f"{KINDS.get(group['kind'], group['kind'])} {', '.join(group['codes'])}",
                 f"ขนาด {group['width_m']:.2f}×{group['length_m']:.2f} หนา {group['depth_m']:.2f} ม. ระยะหุ้มผิวติดดิน {cover:g} มม."]
        for bar in group["bars"]:
            texts.append(f"{WAYS[bar['way']]} {bar['count']}-DB{bar['dia']} ตัด {bar['cut_m']:.3f} ม."
                         + (f" เผื่องอปลายละ {bar['end_mm']} มม." if bar["end_mm"] >= 20 else " ปลายตรง"))
        if not group["bars"]:
            texts.append("เหล็กเสริม: Run นี้ไม่มีข้อมูลรายเส้น รอวิศวกร")
        if group["piles"]:
            texts.append(f"เข็ม {len(group['piles'])} ต้น {pile_outline(group['pile_mm'])} "
                         + (f"ระยะศูนย์ {float(group['source']['pile_spacing_m']):.2f} ม. " if len(group["piles"]) > 1 else "")
                         + "หัวเข็มฝังในฐาน 100 มม.")
        low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, texts, size)
        base, room = cy + 11 * mm, low - (cy + 11 * mm) - 2 * mm
        unit = min((cw * 0.40 - 12 * mm) / group["width_m"], room / group["length_m"])
        wide, tall = group["width_m"] * unit, group["length_m"] * unit
        left = cx + 12 * mm
        c.setStrokeColor(INK_PRIMARY)
        c.setLineWidth(0.9)
        c.setFillColor(ARCH_FOOTING_FILL)
        c.rect(left, base, wide, tall, fill=1, stroke=1)
        inset = min(cover / 1000 * unit, 0.12 * wide)
        flat = group["width_m"] >= group["length_m"]
        for way, bar in bars.items():
            horizontal = way == "X" or (way in ("long_bot", "long_top") and flat) or (way == "transverse" and not flat)
            if way == "long_top":
                continue
            across = (tall if horizontal else wide) - 2 * inset
            for n in range(bar["count"]):
                at = inset + across * (n / (bar["count"] - 1) if bar["count"] > 1 else 0.5)
                _bar(c, [(left + inset, base + at), (left + wide - inset, base + at)] if horizontal
                     else [(left + at, base + inset), (left + at, base + tall - inset)], line=0.55)
        for number, (px, py) in enumerate(group["local"], start=1):
            side = max(group["pile_mm"] / 1000 * unit, 4.4 * mm)
            mx, my = left + wide / 2 + px * unit, base + tall / 2 + py * unit
            c.setStrokeColor(ACCENT_NAVY)
            c.setFillColorRGB(1, 1, 1)
            c.setLineWidth(0.8)
            c.rect(mx - side / 2, my - side / 2, side, side, fill=1, stroke=1)
            c.setFillColor(ACCENT_NAVY)
            c.setFont(_font(True), size)
            c.drawCentredString(mx, my - size * 0.32, str(number))
        _measure(c, (left, base - 3 * mm), (left + wide, base - 3 * mm), f"{group['width_m']:.2f}", size)
        _measure(c, (left - 3 * mm, base), (left - 3 * mm, base + tall), f"{group['length_m']:.2f}", size)
        _footing_section(c, group, (cx + cw * 0.50, base, cw * 0.46, room), cover, size)
    c.restoreState()
    _lines(c, x, y + 1.5 * mm, w, [f"ซ้ายคือผังเหล็กล่าง ขวาคือรูปตัด เลขเข็มคือเลขท้ายรหัสในตาราง S-05-T · {REVIEW}"], size, bold_first=False)


def _footing_section(c: pdf_canvas.Canvas, group: Row, area: tuple[float, float, float, float], cover: float, size: float) -> None:
    x, y, w, h = area
    side = max(group["width_m"], group["length_m"])
    stub = 0.45
    unit = min((w - 14 * mm) / side, (h - 2 * mm) / (group["depth_m"] + 2 * stub))
    wide, deep = side * unit, group["depth_m"] * unit
    left, low = x + 12 * mm, y + stub * unit
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.9)
    along_x = group["width_m"] >= group["length_m"]
    embed = 0.10 if group["piles"] else 0.0
    if group["piles"]:
        c.setFillColorRGB(0.92, 0.93, 0.95)
        half = group["pile_mm"] / 2000
        for at in sorted({round(p[0] if along_x else p[1], 3) for p in group["local"]}):
            c.rect(left + (side / 2 + at - half) * unit, low - stub * unit, 2 * half * unit, (stub + embed) * unit, fill=1, stroke=1)
    c.setFillColor(CONCRETE)
    c.rect(left, low, wide, deep, fill=0 if group["piles"] else 1, stroke=1)
    post = next(iter(group["source"].get("pedestals") or ()), None)
    stem = float(post["side_m"]) if post else 0.25
    if group["kind"] != "combined":
        c.setFillColor(CONCRETE)
        c.rect(left + (side - stem) / 2 * unit, low + deep, stem * unit, stub * unit, fill=1, stroke=1)
    gap = cover / 1000 * unit
    for bar in group["bars"]:
        main = bar["way"] == ("X" if along_x else "Y") or bar["way"] in ("long_bot", "long_top")
        if not main:
            continue
        top = bar["way"] == "long_top"
        level = low + deep - gap if top else low + embed * unit + gap
        leg = min(bar["end_mm"] / 1000 * unit, deep - embed * unit - 2 * gap) * (-1 if top else 1)
        shape = [(left + gap, level), (left + wide - gap, level)]
        if bar["end_mm"] >= 20:
            shape = [(left + gap, level + leg), *shape, (left + wide - gap, level + leg)]
        _bar(c, shape)
    cross = next((b for b in group["bars"] if b["way"] in (("Y" if along_x else "X"), "transverse")), None)
    if cross:
        c.setFillColor(STEEL)
        for n in range(cross["count"]):
            at = left + gap + (wide - 2 * gap) * (n / (cross["count"] - 1) if cross["count"] > 1 else 0.5)
            c.circle(at, low + embed * unit + gap + 2.2, 1.2, fill=1, stroke=0)
    if post and group["kind"] != "combined":
        middle = left + wide / 2
        for way in (-1, 1):
            at = middle + way * (stem / 2 - 0.05) * unit
            foot = low + embed * unit + gap + 4.2
            _bar(c, [(at, low + deep + stub * unit), (at, foot), (at + way * 0.15 * unit, foot)])
    _measure(c, (left - 3 * mm, low), (left - 3 * mm, low + deep), f"{group['depth_m']:.2f}", size)


def _sections(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    ring = sheet["kind"] == "ring_sections"
    titles = ("รูปตัดคานรับหลังคา RB", "ROOF RING BEAM SECTIONS") if ring else ("รูปตัดเสาและตอม่อ", "COLUMN SECTIONS")
    zone, _, typo = chrome(titles, "NTS", False)
    x, y, w, h = zone
    size, cover = typo.min_label, sheet["cover"]
    c.saveState()
    for row, card in zip(sheet["sections"], _cards((x, y + 9 * mm, w, h - 9 * mm), 4, 2)):
        _frame(c, card)
        cx, cy, cw, ch = card
        steel = (f"บน {row['each_face']}-DB{row['dia']} ล่าง {row['each_face']}-DB{row['dia']}" if ring
                 else f"เหล็กยืน {row['count']}-DB{row['dia']}")
        low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
            f"{row['kind']} {row['width_mm']:g}×{row['depth_mm']:g} มม.", steel, f"ปลอก RB{row['link']}@{row['pitch']} มม.",
            f"ระยะหุ้ม {cover:g} มม. ใช้กับ", ", ".join(row["codes"])], size)
        base, room = cy + 10 * mm, low - cy - 13 * mm
        unit = min((cw - 34 * mm) / row["width_mm"], room / row["depth_mm"], 0.15 * mm)
        if unit <= 0:
            raise ValueError(f"C4 section card needs more drawing space: {row['codes'][0]}")
        wide, tall = row["width_mm"] * unit, row["depth_mm"] * unit
        left = cx + (cw - wide) / 2 + 3 * mm
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(CONCRETE)
        c.setLineWidth(1.0)
        c.rect(left, base, wide, tall, fill=1, stroke=1)
        inset = cover * unit
        c.setStrokeColor(LINK)
        c.setLineWidth(1.0)
        c.roundRect(left + inset, base + inset, wide - 2 * inset, tall - 2 * inset, 1.5 * mm, fill=0, stroke=1)
        # One hook of the closed link, turned into the core.
        corner = (left + inset + 1, base + tall - inset - 1)
        c.line(*corner, corner[0] + 3 * mm, corner[1] - 3 * mm)
        edge = (cover + row["link"] + row["dia"] / 2) * unit
        c.setFillColor(STEEL)
        for px, py in _bar_spots(row, ring):
            c.circle(left + edge + px * (wide - 2 * edge), base + edge + py * (tall - 2 * edge), max(1.6, row["dia"] / 2 * unit), fill=1, stroke=0)
        _measure(c, (left, base - 3 * mm), (left + wide, base - 3 * mm), f"{row['width_mm']:g}", size)
        _measure(c, (left - 3 * mm, base), (left - 3 * mm, base + tall), f"{row['depth_mm']:g}", size)
    c.restoreState()
    tail = ("เหล็กบนและล่างฝังในหัวเสาทั้งสองปลาย ความยาวดูตาราง S-18-T" if ring
            else "ระดับและความยาวเหล็กทุกช่วงอยู่ในแผ่น S-14")
    _lines(c, x, y + 1.5 * mm, w, [f"ขอปลอกและตำแหน่งขอสลับมุมให้วิศวกรยืนยัน {tail} · {REVIEW}"], size, bold_first=False)


def _bar_spots(row: Row, ring: bool) -> list[Point]:
    """Bar centres as shares of the core. Columns of the design hold corner bars, more bars go on the long faces."""
    if ring:
        n = row["each_face"]
        return [(k / (n - 1) if n > 1 else 0.5, level) for level in (0.0, 1.0) for k in range(n)]
    pairs = max(2, math.ceil(row["count"] / 2))
    spots = [(side, k / (pairs - 1)) for k in range(pairs) for side in (0.0, 1.0)][:row["count"]]
    return spots if row["depth_mm"] >= row["width_mm"] else [(b, a) for a, b in spots]


def _beam_lines(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("แนวคานต่อเนื่องและเหล็กแต่ละช่วง", "CONTINUOUS BEAM LINES"), "NTS", False)
    x, y, w, h = zone
    size = typo.min_label
    row_h = (h - 9 * mm) / LINES_DOWN
    c.saveState()
    for index, line in enumerate(sheet["lines"]):
        top = y + h - index * row_h
        name = f"กริด {line['grid']}" if line["grid"] else f"แนว {'Y' if line['axis'] == 'X' else 'X'} {line['station_m']:.3f} ม."
        c.setFillColor(ACCENT_NAVY)
        c.setFont(_font(True), typo.body)
        c.drawString(x, top - typo.body - 2, f"ชั้น {line['floor']} {name}")
        spans = line["spans"]
        margin, least = 14 * mm, 38 * mm
        room = w - 2 * margin
        length = math.fsum(s["hi"] - s["lo"] for s in spans)
        spare = room - least * len(spans)
        widths = [least + spare * (s["hi"] - s["lo"]) / length for s in spans]
        if len(spans) <= 2:
            widths = [min(value, 0.42 * room) for value in widths]
        high, low = top - 19 * mm, top - 33 * mm
        left = x + margin
        starts = [left + math.fsum(widths[:n]) for n in range(len(spans) + 1)]
        c.setFillColor(CONCRETE)
        c.setStrokeColor(BEAM_INK)
        c.setLineWidth(0.9)
        c.rect(starts[0] - 3 * mm, low, starts[-1] - starts[0] + 6 * mm, high - low, fill=1, stroke=1)
        labels = [spans[0]["supports"][0], *(a["supports"][1] for a in spans)]
        for at, label in zip(starts, labels, strict=True):
            c.setStrokeColor(INK_PRIMARY)
            c.setLineWidth(0.6)
            for way in (-2.4, 2.4):
                c.line(at + way * mm, low - 3 * mm, at + way * mm, high + 2 * mm)
            c.setFillColor(INK_PRIMARY)
            c.setFont(_font(True), size)
            c.drawCentredString(at, high + 3.5 * mm, label)
        for span, start, wide in zip(spans, starts, widths, strict=False):
            _beam_span(c, span, start, wide, low, high, size)
    c.restoreState()
    _lines(c, x, y + 1.5 * mm, w, ["ความกว้างช่วงไม่ตามมาตราส่วน ปลายงอคือฝังในจุดรับริม ปลายเลยแนวเสาคือทาบกับช่วงถัดไป "
                                   f"ค่าทุกปลายอยู่ในตาราง S-09-T · {REVIEW}"], size, bold_first=False)


def _beam_span(c: pdf_canvas.Canvas, span: Row, start: float, wide: float, low: float, high: float, size: float) -> None:
    ends = span["ends"] or [None, None]
    for level, turn in ((high - 2.2 * mm, -1), (low + 2.2 * mm, 1)):
        # Laps of neighbouring spans lie side by side, so the drawing keeps them apart.
        points: list[Point] = []
        for end, at, way in ((ends[0], start, -1), (ends[1], start + wide, 1)):
            if end is None:
                tip = [(at - way * 2.4 * mm, level)]
            elif end["kind"] == "hook":
                tip = [(at + way * 1.6 * mm, level), (at + way * 1.6 * mm, level + turn * 5 * mm)]
            else:
                tip = [(at + way * 5.5 * mm, level + way * 0.5 * mm), (at - way * 5.5 * mm, level + way * 0.5 * mm)][::-1]
            points += tip[::-1] if way < 0 else tip
        _bar(c, points)
    if span["extra"]:
        fraction = 1 / int(str(span["detail"]["cutoff"])[-1])
        for a, b in ((start, start + wide * fraction), (start + wide - wide * fraction, start + wide)):
            _bar(c, [(a, high - 4.2 * mm), (b, high - 4.2 * mm)])
    zones = [int(z) for z in span["zones"] if z]
    if len(zones) == 3:
        for n, pitch in enumerate(zones):
            a = start + wide * (0, 0.25, 0.75)[n]
            part = wide * (0.25, 0.5, 0.25)[n]
            bar_span = span["recorded_clear_m"] if "recorded_clear_m" in span else span["clear_m"]
            count = max(2, round(1000 * bar_span * (0.25, 0.5, 0.25)[n] / pitch))
            for k in range(count):
                at = a + part * (k + 0.5) / count
                if start + 2.6 * mm < at < start + wide - 2.6 * mm:
                    _bar(c, [(at, low + 1.2 * mm), (at, high - 1.2 * mm)], LINK, 0.35)
    spacing = f"@{zones[0]}" if len(set(zones)) == 1 else "@" + "/".join(str(z) for z in zones)
    link, main = span["link"], span["main"]
    texts = [f"{span['code']} {span['width_mm']:g}×{span['depth_mm']:g}", f"สุทธิ {span['clear_m']:.3f} ม."]
    if span["top"] is None or span["bottom"] is None:
        texts.append("เหล็กรอวิศวกร")
    else:
        texts += [f"บน {span['top']} ล่าง {span['bottom']}-DB{main['size_mm']}", f"RB{link['size_mm']}{spacing}"]
    if span["extra"]:
        texts.append(f"เสริมบน {span['detail']['top_extra_per_end']} ทุกปลาย {span['detail']['cutoff']}")
    if "recorded_clear_m" in span:
        texts.append(f"HOLD ช่วงเดิม {span['recorded_clear_m']:.3f} ม.")
    else:
        texts.append(f"ตัด {main['length_m']:.3f} ม.")
    if not span["passed"]:
        texts.append("ยังไม่ผ่าน ห้ามใช้")
    _lines(c, start + 3.4 * mm, low - 4 * mm - size * 0.4, wide - 6 * mm, texts, size)


def _end(end: Row | None) -> str:
    if end is None:
        return "รอวิศวกร"
    shape = "งอฉาก ฝัง" if end["kind"] == "hook" else "ตรง เลยศูนย์"
    return f"{shape} {end['embedment_m']:.3f}"


def _beam_table(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("ตารางเหล็กคานและรูปดัด", "BEAM BAR SHAPES"), "NTS", False)
    rows = []
    for line, span in sheet["rows"]:
        ends, extra = span["ends"] or [None, None], span["extra"]
        main, link = span["main"], span["link"]
        mark = "*" if "recorded_clear_m" in span else ""
        rows.append([span["code"], line["grid"] or f"{line['station_m']:.3f}", " ถึง ".join(span["supports"]), f"{span['clear_m']:.3f}{mark}",
                     f"{main['qty']}-DB{main['size_mm']}", _end(ends[0]), _end(ends[1]), f"{main['length_m']:.3f}",
                     f"{extra['qty']}-DB{extra['size_mm']} {extra['length_m']:.3f}" if extra else "-",
                     f"{link['qty']}-RB{link['size_mm']} {link['length_m']:.3f}", f"{main['no']} / {link['no']}"])
    after = _table(c, zone, typo, "เหล็กคานตามช่วง (BEAM BARS)",
                   ["คาน", "แนว", "จุดรับ", "สุทธิ (ม.)", "เหล็กยาว", "ปลายต้น (ม.)", "ปลายท้าย (ม.)", "ตัด (ม.)", "เสริมบน (ม.)", "ปลอก (ม.)", "BBS"],
                   rows, [.07, .06, .16, .065, .075, .13, .13, .065, .10, .10, .075])
    short = {row["code"]: row for row in sheet["short"]}
    here = {row["size_mm"]: row["required_mm"] for _, span in sheet["rows"] if (row := short.get(span["code"]))}
    warning = ["ปลายงอฉากที่ฝังสั้นกว่า " + " ".join(f"DB{dia} {need} มม." for dia, need in sorted(here.items()))
               + " ยังไม่พอตาม ACI 318-19 หมวด 25 วิศวกรต้องแก้จุดรับหรือเหล็กก่อนใช้"] if here else []
    if sheet["confined"]:
        warning.append("ระยะงอที่เสาริมคิดโดยมีปลอกเสาผ่านจุดต่อ ห่างไม่เกิน 8 เท่าของเหล็กคาน ห้ามเว้นปลอกในจุดต่อ "
                       "เหล็กแถวในงออยู่หลังแถวนอก วิศวกรต้องยืนยัน")
    if any("recorded_clear_m" in span for _, span in sheet["rows"]):
        warning.append("* HOLD ช่วงสุทธิวัดถึงผิวคานรับ ต่างจากช่วงเดิมใน S-08 และ BBS ห้ามตัดเหล็กจนกว่าวิศวกรจะทวน")
    _notes(c, zone, after, typo, [
        *warning, "เหล็กบนและล่างใช้ความยาวตัดเดียวกันตามรายการเหล็ก ปลายงอฉากรวมขามาตรฐานตามแผ่น S-17-01",
        "ปลายเลยศูนย์จุดรับคือครึ่งหนึ่งของระยะทาบ ให้ทาบกับเหล็กช่วงถัดไป วิศวกรต้องยืนยันตำแหน่งทาบ " + REVIEW])


def _slab_bars(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    floor, panels = sheet["floor"], sheet["panels"]
    points = [p for b in floor["beams"] for p in (b["start_m"], b["end_m"])]
    for panel in panels:
        if panel["shape"] is not None:
            points += [panel["shape"].bounds[:2], panel["shape"].bounds[2:]]
    plan = _Plan(c, points, chrome, (f"ผังเหล็กพื้น ชั้น {floor['number']}", f"FLOOR {floor['number']} SLAB REINFORCEMENT"))
    c.saveState()
    plan.axes(floor["grids"])
    c.setLineWidth(0.5)
    for beam in floor["beams"]:
        (ax, ay), (bx, by) = beam["start_m"], beam["end_m"]
        half = beam["width_mm"] / 2000
        c.setStrokeColor(BEAM_INK)
        for way in (-half, half):
            a, b = (((ax, ay + way), (bx, by + way)) if abs(ay - by) < abs(ax - bx) else ((ax + way, ay), (bx + way, by)))
            c.line(*plan.at(*a), *plan.at(*b))
    for void in floor["voids"]:
        a, b, d, e = void["shape"].bounds
        c.setStrokeColor(INK_PRIMARY)
        c.line(*plan.at(a, b), *plan.at(d, e))
        c.line(*plan.at(a, e), *plan.at(d, b))
    for panel in panels:
        if panel["shape"] is None:
            continue
        a, b, d, e = panel["shape"].bounds
        inset = 0.06
        hook = 0.0 if panel["ground"] else 1.8 * mm
        cx, cy = (a + d) / 2, b + (e - b) * 0.36
        x0, y0 = plan.at(a + inset, cy)
        x1, _ = plan.at(d - inset, cy)
        vx = a + (d - a) * 0.30
        px, py0 = plan.at(vx, b + inset)
        _, py1 = plan.at(vx, e - inset)
        _bar(c, [(x0, y0 + hook), (x0, y0), (x1, y0), (x1, y0 + hook)], line=0.8)
        _bar(c, [(px + hook, py0), (px, py0), (px, py1), (px + hook, py1)], line=0.8)
        middle = plan.at(cx, (b + e) / 2)
        plan.place(f"#{panel['number']}", [(middle[0] + dx, middle[1] + dy, 0) for dy in (9, 0, 20, -9, -20) for dx in (8, 0, 18, -12)],
                   ACCENT_NAVY, True)
        text = f"{'RB' if panel['x']['size_mm'] <= 9 else 'DB'}{panel['x']['size_mm']}@{int(panel['design']['bar_spacing_mm'])}"
        wide = c.stringWidth(text, _font(), plan.typo.min_label) + 4
        # A small panel keeps only its number. Its bars stay in the table.
        if wide < x1 - x0:
            plan.place(text, [(plan.at(cx, 0)[0] + dx, y0 + dy, 0) for dy in (-7, 7, -16) for dx in (0, 10, -10, 22)])
        if wide < py1 - py0:
            plan.place(text, [(px + dx, (py0 + py1) / 2 + dy, 90) for dx in (-7, 7, -16) for dy in (12, 0, 26, -14)])
    c.restoreState()
    zone = plan.panel
    rows = [[f"#{p['number']}", p["code"], "1" if p["ground"] else "2", f"{p['x']['qty']} / {p['x']['length_m']:.3f}",
             f"{p['y']['qty']} / {p['y']['length_m']:.3f}"] for p in panels]
    after = _table(c, zone, plan.typo, f"เหล็กพื้นชั้น {floor['number']} (SLAB BARS)",
                   ["#", "แผง", "ชั้นเหล็ก", "นอน เส้น/ตัด (ม.)", "ตั้ง เส้น/ตัด (ม.)"], rows, [.09, .27, .14, .25, .25])
    notes = ["นอนและตั้งคือทิศที่เหล็กวางในผังนี้ เส้นแดงแทนเหล็กหนึ่งเส้นของแต่ละทิศ ระยะเรียงเขียนข้างเส้น แผงเล็กดูค่าในแผ่น S-07 และตารางนี้",
             "ชั้นเหล็ก 2 คือวางบนและล่างเท่ากัน 1 คือตะแกรงกลางความหนาของพื้นวางบนดิน",
             "ปลายเหล็กที่คานริมและคานในดูแผ่น S-17-02 เหล็กเสริมมุมช่องเปิดยังไม่มีในแบบ รอวิศวกร", REVIEW]
    _notes(c, zone, after, plan.typo, notes)


def _bends(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("มาตรฐานงอเหล็ก ระยะฝัง และระยะทาบ", "STANDARD BENDS AND LAPS"), "NTS", False)
    x, y, w, h = zone
    size = typo.min_label
    rows = [[f"DB{r['diameter_mm']}", str(r["bend_inside_mm"]), str(r["hook_leg_mm"]), str(r["hook_mm"]), str(r["tension_mm"]),
             str(r["tension_top_mm"]), str(r["lap_mm"]), str(r["lap_top_mm"]), str(r["compression_mm"])] for r in sheet["rows"]]
    after = _table(c, zone, typo, "ระยะของเหล็กแต่ละขนาดในรอบนี้ (มม.)",
                   ["เหล็ก", "วงงอด้านใน", "ขางอ 90°", "ฝังแบบงอ", "ฝังตรงล่าง", "ฝังตรงบน", "ทาบล่าง", "ทาบบน", "ฝังรับแรงอัด"],
                   rows, [.10, .12, .11, .11, .11, .11, .11, .11, .12])
    big = sheet["rows"][-1] if sheet["rows"] else None
    cards = _cards((x, y + 24 * mm, w, after - y - 26 * mm), 3, 1)
    c.saveState()
    for card in cards:
        _frame(c, card)
    if big:
        cx, cy, cw, ch = cards[0]
        low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
            "งอฉาก 90° เหล็กหลัก", f"ตัวอย่าง DB{big['diameter_mm']} วงงอด้านใน {big['bend_inside_mm']} มม.",
            f"ขาหลังงอ 12 เท่า = {big['hook_leg_mm']} มม.", f"ความยาวเผื่อหนึ่งปลาย {1000 * hook_extension_m(big['diameter_mm']):.0f} มม."], size)
        r, up = 6 * mm, min(34 * mm, low - cy - 20 * mm)
        foot = cy + max(14 * mm, (low - cy - up) / 2)
        a, b = (cx + 12 * mm, foot), (cx + cw - 18 * mm, foot)
        c.setStrokeColor(STEEL)
        c.setLineWidth(2.2)
        c.line(a[0], a[1], b[0] - r, b[1])
        c.arc(b[0] - 2 * r, b[1], b[0], b[1] + 2 * r, 270, 90)
        c.line(b[0], b[1] + r, b[0], b[1] + r + up)
        _measure(c, (a[0], a[1] - 4 * mm), (b[0], a[1] - 4 * mm), "ส่วนตรงที่ฝัง", size)
        _measure(c, (b[0] + 8 * mm, b[1] + r), (b[0] + 8 * mm, b[1] + r + up), "12 db", size)
    cx, cy, cw, ch = cards[1]
    low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
        "เหล็กปลอกปิด", "ความยาวตัด = เส้นรอบแกนใน + 150 มม. สำหรับขอทั้งสองปลาย ตามรายการเหล็ก",
        "มุมงอของขอปลายให้วิศวกรกำหนด เขตแผ่นดินไหวต้องงอเข้าแกน 135°"], size)
    side = min(cw * 0.38, low - cy - 14 * mm)
    left, base = cx + (cw - side * 0.7) / 2, cy + max(8 * mm, (low - cy - side) / 2)
    c.setStrokeColor(LINK)
    c.setLineWidth(2.0)
    c.roundRect(left, base, side * 0.7, side, 2.5 * mm, fill=0, stroke=1)
    c.line(left + 1.2 * mm, base + side - 0.8 * mm, left + 8 * mm, base + side - 7.6 * mm)
    c.line(left + 0.8 * mm, base + side - 3.4 * mm, left + 5.4 * mm, base + side - 8.0 * mm)
    cx, cy, cw, ch = cards[2]
    texts = ["ทาบเหล็ก", "ทาบแบบ class B ทุกเส้นในตำแหน่งเดียวกัน"]
    if big:
        texts.append(f"ตัวอย่าง DB{big['diameter_mm']} ล่าง {big['lap_mm']} มม. บน {big['lap_top_mm']} มม.")
    low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, texts, size)
    middle = cy + (low - cy) / 2
    p, q = cx + cw * 0.32, cx + cw * 0.68
    _bar(c, [(cx + 8 * mm, middle + 1.4 * mm), (q, middle + 1.4 * mm)], line=2.0)
    _bar(c, [(p, middle - 1.4 * mm), (cx + cw - 8 * mm, middle - 1.4 * mm)], line=2.0)
    _measure(c, (p, middle - 7 * mm), (q, middle - 7 * mm), "ระยะทาบ", size)
    c.restoreState()
    material = sheet["material"]
    _notes(c, (x, y, w, 22 * mm), y + 22 * mm, typo, [
        f"คำนวณตาม ACI 318-19 หมวด 25 จากคอนกรีต {float(material['fc_mpa']):.1f} MPa และเหล็ก {material['main_rebar_grade']} "
        "ของรอบนี้ ต้องเทียบมาตรฐานฉบับเต็มก่อนใช้ " + REVIEW])


def _joints(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("รอยต่อคาน เสา และปลายเหล็กพื้น", "BEAM COLUMN JOINTS AND SLAB ENDS"), "NTS", False)
    x, y, w, h = zone
    size = typo.min_label
    cards = _cards((x, y + 9 * mm, w, h - 9 * mm), 2, 2)
    c.saveState()
    for card, inner in zip(cards[:2], (False, True), strict=True):
        _frame(c, card)
        found = sheet["inner" if inner else "outer"]
        cx, cy, cw, ch = card
        title = "รอยต่อที่เสาใน เหล็กคานทาบผ่านเสา" if inner else "รอยต่อที่เสาริม เหล็กคานงอฉากในเสา"
        if found is None:
            _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [title, "Run นี้ไม่มีรูปปลายเหล็กแบบนี้ รอวิศวกรกำหนด"], size)
            continue
        span, end = found
        rule = (f"เลยศูนย์เสา {end['embedment_m']:.3f} ม. จากแต่ละด้าน" if inner
                else f"ฝังจากหน้าเสา {end['embedment_m']:.3f} ม. แล้วงอฉาก 12 เท่าของเหล็ก ระยะที่คำนวณ "
                f"{end.get('required_mm', hook_development_mm(span['main']['size_mm'], sheet['material'])) / 1000:.3f} ม.")
        low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
            title, f"ตัวอย่าง {span['code']} บน {span['top']} ล่าง {span['bottom']}-DB{span['main']['size_mm']}", rule,
            "ปลอกเสาในรอยต่อคงระยะเดิมตลอดความลึกคาน วิศวกรต้องตรวจแรงเฉือนในรอยต่อ",
            *([f"ปลอกในจุดต่อห่างไม่เกิน {hook_tie_pitch_mm(span['main']['size_mm'])} มม. ระยะงอนี้จึงใช้ได้"]
              if end.get("confined_by_ties") else [])], size)
        _joint(c, (cx + 8 * mm, cy + 4 * mm, cw - 16 * mm, low - cy - 5 * mm), inner)
    panel, material = sheet["slab"], sheet["material"]
    for card, inner in zip(cards[2:], (False, True), strict=True):
        _frame(c, card)
        cx, cy, cw, ch = card
        title = "ปลายเหล็กพื้นที่คานใน" if inner else "ปลายเหล็กพื้นที่คานริม"
        if panel is None:
            _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [title, "บ้านนี้ไม่มีพื้นที่ถ่ายแรงลงคาน"], size)
            continue
        dia = int(panel["design"]["bar_diameter_mm"])
        if panel["design"].get("detail"):
            rule = f"งอปลายละ {' และ '.join(str(v) for v in panel['design']['detail']['bend_per_end_mm'])} มม. ตามรายละเอียดของแผง"
        elif "extension_m" not in panel["x"]:
            rule = "Run นี้ยังไม่กำหนดระยะปลายเหล็ก รอวิศวกร"
        elif inner:
            rule = f"DB{dia} เลยขอบแผงเข้าแผงถัดไปอย่างน้อย {tension_lap_mm(dia, material) / 2:g} มม. แล้วทาบกัน"
        else:
            rule = f"DB{dia} เข้าในคาน 150 มม. แล้วงอฉาก ความยาวเผื่องอ {1000 * hook_extension_m(dia):.0f} มม."
        low = _lines(c, cx + 3 * mm, cy + ch - size - 4, cw - 6 * mm, [
            title, f"ตัวอย่าง {panel['code']} หนา {float(panel['design']['selected_thickness_mm']):g} มม. เหล็กบนและล่าง", rule], size)
        _slab_end(c, (cx + 8 * mm, cy + 4 * mm, cw - 16 * mm, low - cy - 5 * mm), inner)
    c.restoreState()
    _lines(c, x, y + 1.5 * mm, w, [f"รูปแสดงการวางเหล็ก ไม่ตามมาตราส่วน ค่าทุกคานอยู่ในตาราง S-09-T · {REVIEW}"], size, bold_first=False)


def _joint(c: pdf_canvas.Canvas, area: tuple[float, float, float, float], inner: bool) -> None:
    x, y, w, h = area
    wide, deep = min(22 * mm, w * 0.2), h * 0.42
    mid = x + (w / 2 if inner else w * 0.3)
    low = y + (h - deep) / 2
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.9)
    c.setFillColor(CONCRETE)
    c.rect(mid - wide / 2, y, wide, h, fill=1, stroke=1)
    for way in ((-1, 1) if inner else (1,)):
        face = mid + way * wide / 2
        far = x if way < 0 else x + w
        c.rect(min(face, far), low, abs(far - face), deep, fill=1, stroke=1)
    for side in (-1, 1):
        _bar(c, [(mid + side * (wide / 2 - 2.5 * mm), y), (mid + side * (wide / 2 - 2.5 * mm), y + h)])
    ties = 9
    for n in range(ties):
        at = y + h * (n + 0.5) / ties
        _bar(c, [(mid - wide / 2 + 1.8 * mm, at), (mid + wide / 2 - 1.8 * mm, at)], LINK, 0.8)
    for level, turn in ((low + deep - 3 * mm, -1), (low + 3 * mm, 1)):
        if inner:
            _bar(c, [(x, level + 0.8 * mm), (mid + wide * 0.9, level + 0.8 * mm)], line=1.5)
            _bar(c, [(mid - wide * 0.9, level - 0.8 * mm), (x + w, level - 0.8 * mm)], line=1.5)
        else:
            back = mid - wide / 2 + 4 * mm
            _bar(c, [(x + w, level), (back, level), (back, level + turn * deep * 0.38)], line=1.5)


def _slab_end(c: pdf_canvas.Canvas, area: tuple[float, float, float, float], inner: bool) -> None:
    x, y, w, h = area
    thick, wide = h * 0.34, min(26 * mm, w * 0.24)
    top = y + h
    mid = x + (w / 2 if inner else w * 0.25)
    c.setStrokeColor(INK_PRIMARY)
    c.setLineWidth(0.9)
    c.setFillColor(CONCRETE)
    c.rect(mid - wide / 2, y, wide, h, fill=1, stroke=1)
    left = x if inner else mid - wide / 2
    c.rect(left, top - thick, x + w - left, thick, fill=1, stroke=1)
    for level, turn in ((top - 2.6 * mm, -1), (top - thick + 2.6 * mm, 1)):
        if inner:
            _bar(c, [(x, level + 0.7 * mm), (mid + wide, level + 0.7 * mm)], line=1.3)
            _bar(c, [(mid - wide, level - 0.7 * mm), (x + w, level - 0.7 * mm)], line=1.3)
        else:
            back = mid - wide / 2 + (4 if turn < 0 else 7) * mm
            _bar(c, [(x + w, level), (back, level), (back, level + turn * thick * 0.6)], line=1.3)


def _ring_plan(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    rings = sheet["rings"]
    points = [(p[0] / 1000, p[1] / 1000) for r in rings for p in (r["ring"]["start_mm"], r["ring"]["end_mm"])]
    plan = _Plan(c, [*points, *((col["x_m"], col["y_m"]) for col in sheet["columns"])], chrome,
                 ("ผังคานรับหลังคา RB", "ROOF RING BEAM PLAN"))
    c.saveState()
    plan.axes(sheet["grids"])
    c.setStrokeColor(BEAM_INK)
    c.setLineWidth(1.0)
    for row in rings:
        (ax, ay), (bx, by) = ((p[0] / 1000, p[1] / 1000) for p in (row["ring"]["start_mm"], row["ring"]["end_mm"]))
        length = math.dist((ax, ay), (bx, by))
        half = float(row["design"]["width_mm"]) / 2000
        nx, ny = (ay - by) / length * half, (bx - ax) / length * half
        for way in (-1, 1):
            c.line(*plan.at(ax + way * nx, ay + way * ny), *plan.at(bx + way * nx, by + way * ny))
    named = {name for row in rings for name in row["ring"]["columns"]}
    for column in sheet["columns"]:
        c.setFillColor(SLATE_HEADER)
        px, py = plan.at(column["x_m"], column["y_m"])
        c.rect(px - 1.3 * mm, py - 1.3 * mm, 2.6 * mm, 2.6 * mm, fill=1, stroke=0)
        plan.block(px - 1.3 * mm, py - 1.3 * mm, px + 1.3 * mm, py + 1.3 * mm)
    for axis in ("X", "Y"):
        plan.chain([value for _, value in sheet["axes"][axis]], axis, 6.0)
    for row in rings:
        (ax, ay), (bx, by) = ((p[0] / 1000, p[1] / 1000) for p in (row["ring"]["start_mm"], row["ring"]["end_mm"]))
        turn = 90 if abs(bx - ax) < abs(by - ay) else 0
        plan.place(row["code"], [(*plan.at(ax + (bx - ax) * f, ay + (by - ay) * f), turn)
                                 for f in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)], INK_PRIMARY, True)
    c.restoreState()
    zone = plan.panel
    rows = [[r["code"], f"{r['design']['width_mm']}×{r['design']['depth_mm']}",
             f"{r['design']['bars_each_face']}+{r['design']['bars_each_face']}-DB{r['design']['bar_mm']}",
             f"RB{r['design']['link_mm']}@{r['design']['link_pitch_mm']}",
             "ผ่าน" if r["design"]["passed"] else "ไม่ผ่าน"] for r in rings]
    after = _table(c, zone, plan.typo, "คานรับหลังคา (RING BEAMS)", ["รหัส", "ขนาด (มม.)", "บน+ล่าง", "ปลอก", "ผลร่าง"],
                   rows, [.16, .23, .24, .20, .17])
    notes = [f"รหัสและค่าชุดเดียวกับ A7 หัวเสาที่รับ {len(named)} จุด รูปตัดดู S-18-02 ความยาวเหล็กดู S-18-T"]
    if plan.missing:
        notes.append("รหัสที่ไม่มีที่ว่างในผัง: " + ", ".join(plan.missing))
    _notes(c, zone, after, plan.typo, [*notes, REVIEW])


def _ring_table(c: pdf_canvas.Canvas, sheet: Row, chrome: Any) -> None:
    zone, _, typo = chrome(("รายการเหล็กคานรับหลังคา RB", "ROOF RING BEAM BARS"), "NTS", False)
    rows = []
    for r in sheet["rows"]:
        d, ring = r["design"], r["ring"]
        rows.append([r["code"], " ถึง ".join(str(n) for n in ring["columns"]), f"{ring['clear_mm'] / 1000:.3f}",
                     f"{r['main_count']}-DB{d['bar_mm']}", str(r["embed_mm"]), f"{r['main_m']:.3f}",
                     f"{r['link_count']}-RB{d['link_mm']}@{d['link_pitch_mm']}", f"{r['link_m']:.3f}", f"{r['kg']:.2f}"])
    after = _table(c, zone, typo, "ความยาวตัดและจำนวน (BAR LIST)",
                   ["คาน", "เสาหัวท้าย", "สุทธิ (ม.)", "เหล็กบน+ล่าง", "ฝัง (มม.)", "ตัด (ม.)", "ปลอก", "ปลอกยาว (ม.)", "กก."],
                   rows, [.07, .23, .09, .11, .08, .09, .15, .10, .08])
    total, gable = math.fsum(r["kg"] for r in sheet["every"]), sheet["gable_kg"]
    length = confined_hook_mm if sheet["confined"] else hook_development_mm
    needs = {int(r["design"]["bar_mm"]): length(r["design"]["bar_mm"], sheet["material"]) for r in sheet["every"]}
    tight = [r for r in sheet["every"] if r["embed_mm"] < needs[int(r["design"]["bar_mm"])]]
    need = {int(r["design"]["bar_mm"]): needs[int(r["design"]["bar_mm"])] for r in tight}
    _notes(c, zone, after, typo, [
        f"เหล็กคาน RB รวม {total:.2f} กก." + (f" โครงผนังจั่ว {gable:.2f} กก." if gable else "")
        + " อยู่ในแถว unbilled.ring_bars ของงบประมาณแล้ว ห้ามบวกซ้ำกับยอด REBAR-SCHEDULE",
        *([f"ปลายงอฉาก {len(tight)} คานฝังสั้นกว่าระยะที่คำนวณ " + " ".join(f"DB{d} {n} มม." for d, n in sorted(need.items()))
           + " วิศวกรต้องแก้จุดรับหรือเหล็กก่อนใช้"] if tight else []),
        "ความยาวตัดรวมระยะฝังในหัวเสาและงอฉากทั้งสองปลายแล้ว " + REVIEW])


__all__ = [
    "beam_lines", "column_sections", "draw_steel_sheet", "footing_bars", "footing_rows", "gable_steel_kg", "ring_rows",
    "steel_metadata", "steel_sheets",
]
