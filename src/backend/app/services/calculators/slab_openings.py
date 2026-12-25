"""Sleeve, opening, trimming steel and shear check for services through a reinforced slab.

Plan positions in m, sizes in mm. The slab bars, thickness and loads come from the design of the
same Run. A row is a proposal for the engineer. It never allows drilling, and beams stay closed.
"""
from __future__ import annotations

import math
from collections import defaultdict
from itertools import combinations
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.civil_v2.rc_detailing import tension_development_mm
from app.services.calculators.pipe_design import PVC

Row = dict[str, Any]

GAP = 9.0  # Least gap around the pipe inside its sleeve.
SIDE_COVER = 25.0  # Concrete between a sleeve and the next bar.
GROUP = 3.0  # Openings nearer than three widths, centre to centre, act as one opening.
STRIP_SHARE = 0.25  # Largest part of the bars in half a panel that trimming bars may replace.
CONDUIT_OD = {16: 18.0, 20: 26.0, 25: 34.0}  # Yellow PVC conduit of STD-E03-01.
CONDUIT_GAP = 25.0
BASIS = ("ASSUMED ปลอก PVC ชั้น 5 ตาม มอก. 17-2561 เผื่อรอบท่ออย่างน้อย 9 มม. · เหล็กเสริมแทนเส้นที่ขาดเท่ากันทั้งสองข้าง "
         "ฝังเลยขอบช่องเท่าระยะยึด (ACI 318-19 8.5.4, 25.4.2) · ช่องห่างกันไม่ถึง 3 เท่าของความกว้างคิดเป็นช่องเดียว")


def sleeve(od: float, gap: float = GAP) -> Row | None:
    """Smallest class 5 PVC sleeve that leaves the gap all round."""
    for dn, (outside, walls) in sorted(PVC.items()):
        wall = walls.get("5")
        if wall is not None and outside - 2 * wall >= od + 2 * gap:
            return {"dn": dn, "od_mm": outside, "gap_mm": round((outside - 2 * wall - od) / 2, 1)}
    return None


def conduit_slot(conduits: list[tuple[float, int]], longest_mm: float = 400.0) -> Row | None:
    """Slot for a bundle of conduits behind one panel. It takes a second row before it grows wider than the panel."""
    sizes = [CONDUIT_OD.get(int(dn)) for dn, count in conduits for _ in range(count)]
    known = [size for size in sizes if size is not None]
    if not known or len(known) != len(sizes):
        return None
    pitch = max(known) + CONDUIT_GAP
    rows = next(n for n in range(1, len(known) + 1) if math.ceil(len(known) / n) * pitch + CONDUIT_GAP <= longest_mm or n == len(known))
    per_row = math.ceil(len(known) / rows)
    return {"along_mm": 10.0 * math.ceil((per_row * pitch + CONDUIT_GAP) / 10),
            "across_mm": 10.0 * math.ceil((rows * pitch + CONDUIT_GAP) / 10), "rows": rows, "count": len(known)}


def place_slot(x_m: float, y_m: float, slot: Row, solids: list[Row]) -> Row:
    """Turn the slot along the nearest beam or column and move it off that face. The structure stays."""
    here = Point(x_m, y_m)
    along, across = slot["along_mm"], slot["across_mm"]
    if not solids:
        return {"x_m": x_m, "y_m": y_m, "size_mm": (along, across), "moved_mm": 0.0}
    left, low, right, high = min(solids, key=lambda row: here.distance(row["polygon"]))["polygon"].bounds
    need = (across / 2 + SIDE_COVER) / 1000
    if high - low >= right - left:
        side = -1 if x_m < (left + right) / 2 else 1
        face = left if side < 0 else right
        x = min(x_m, face - need) if side < 0 else max(x_m, face + need)
        return {"x_m": round(x, 4), "y_m": y_m, "size_mm": (across, along), "moved_mm": round(1000 * abs(x - x_m), 1)}
    side = -1 if y_m < (low + high) / 2 else 1
    face = low if side < 0 else high
    y = min(y_m, face - need) if side < 0 else max(y_m, face + need)
    return {"x_m": x_m, "y_m": round(y, 4), "size_mm": (along, across), "moved_mm": round(1000 * abs(y - y_m), 1)}


def _spans(shapes: list[Any], axis: int) -> list[tuple[float, float]]:
    """Merged extents in mm of the openings on one plan axis."""
    merged: list[tuple[float, float]] = []
    for low, high in sorted((1000 * s.bounds[axis], 1000 * s.bounds[axis + 2]) for s in shapes):
        if merged and low <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(high, merged[-1][1])
        else:
            merged.append((low, high))
    return merged


def _bars(spans: list[tuple[float, float]], pitch: float, dia: float) -> int:
    """Bars of one layer that the openings cut. A sleeve that fits between two bars cuts none."""
    return sum(0 if b - a + 2 * SIDE_COVER <= pitch - dia else math.ceil((b - a + 2 * SIDE_COVER) / pitch) for a, b in spans)


def design_slab_openings(holes: list[Row], slabs: list[Row], beams: list[Row], columns: list[Row], material: Row) -> list[Row]:
    """Design every opening of the slabs.

    ``holes``: code, floor, x_m, y_m and either od_mm or the size_mm of a slot. ``slabs``: floor, polygon, thickness, bar
    size and pitch, factored load and short span. ``beams`` and ``columns`` carry their footprints.
    """
    done: list[Row] = []
    for hole in holes:
        size: float
        gap: float
        shape: Any
        if hole.get("size_mm"):
            dx, dy = hole["size_mm"]
            size = max(dx, dy)
            shape = box(hole["x_m"] - dx / 2000, hole["y_m"] - dy / 2000, hole["x_m"] + dx / 2000, hole["y_m"] + dy / 2000)
            text = f"{dx:g}x{dy:g}"
            gap = CONDUIT_GAP
        else:
            tube = sleeve(hole["od_mm"]) if hole.get("od_mm") else None
            if tube is None:
                done.append({**hole, "status": "NEEDS_DATA", "note": "รอ OD ของท่อ"})
                continue
            size, gap = tube["od_mm"], tube["gap_mm"]
            shape = Point(hole["x_m"], hole["y_m"]).buffer(size / 2000)
            text = f"ปลอก DN{tube['dn']} OD{size:g}"
        panel = next((s for s in slabs if s["floor"] == hole["floor"] and s["polygon"].buffer(0.12).covers(
            Point(hole["x_m"], hole["y_m"]))), None)
        solid = [b for b in [*beams, *columns] if b["floor"] == hole["floor"]]
        edge, near = min(((shape.distance(b["polygon"]) * 1000 if shape.intersection(b["polygon"]).area < 1e-5 else
                           -1000 * math.sqrt(shape.intersection(b["polygon"]).area), b["code"]) for b in solid),
                         default=(math.inf, None))
        done.append({**hole, "shape": shape, "size_mm": size, "opening": text, "gap_mm": gap, "panel": panel,
                     "edge_mm": round(edge, 1) if near else None, "near": near})
    ready = [row for row in done if "shape" in row]
    parent = {id(row): row for row in ready}

    def root(row: Row) -> Row:
        while parent[id(row)] is not row:
            row = parent[id(row)]
        return row

    for a, b in combinations(ready, 2):
        apart = 1000 * math.dist((a["x_m"], a["y_m"]), (b["x_m"], b["y_m"]))
        if a["floor"] == b["floor"] and a["panel"] is b["panel"] and apart < GROUP * max(a["size_mm"], b["size_mm"]):
            parent[id(root(b))] = root(a)
    groups: dict[int, list[Row]] = defaultdict(list)
    for row in ready:
        groups[id(root(row))].append(row)
    for number, rows in enumerate(groups.values(), 1):
        _design_group(f"G{number:02d}", rows, material)
    return done


def _design_group(name: str, rows: list[Row], material: Row) -> None:
    panel = rows[0]["panel"]
    shapes = [row["shape"] for row in rows]
    x0, y0, x1, y1 = (1000 * v for v in unary_union(shapes).bounds)
    common = {"group": name, "group_mm": (round(x1 - x0), round(y1 - y0))}
    if panel is None:
        for row in rows:
            row.update(common, status="NEEDS_DATA", note="ไม่พบแผ่นพื้นที่ออกแบบใน Run")
        return
    dia, pitch = float(panel["bar_mm"]), float(panel["pitch_mm"])
    develop = tension_development_mm(dia, material)
    # Bars along X are cut by the height of the group, and bars along Y by its width.
    lost = {"x": _spans(shapes, 1), "y": _spans(shapes, 0)}
    cut = {axis: _bars(spans, pitch, dia) for axis, spans in lost.items()}
    trims = []
    for axis, size in (("x", x1 - x0), ("y", y1 - y0)):
        if cut[axis]:
            each = math.ceil(cut[axis] / 2)
            trims.append({"axis": axis, "count": 2 * each * 2, "each_side": each, "length_mm": round(size + 2 * develop)})
    kilos = sum(t["count"] * t["length_mm"] for t in trims) / 1000 * dia**2 * 0.006165
    left, low, right, high = (1000 * v for v in panel["polygon"].bounds)
    wide = {axis: sum(b - a for a, b in spans) for axis, spans in lost.items()}
    share = max(2 * wide["x"] / (high - low) if cut["x"] else 0.0, 2 * wide["y"] / (right - left) if cut["y"] else 0.0)
    # One-way shear beside the support with the opening taken out of a one metre strip. ACI 318-19 22.5.5.1.
    depth = float(panel["effective_mm"])
    steel = math.pi * dia**2 / 4 / pitch / depth
    size_effect = min(1.0, math.sqrt(2 / (1 + 0.004 * depth)))
    unit = 0.75 * 0.66 * size_effect * steel ** (1 / 3) * math.sqrt(float(material["fc_mpa"])) * depth  # kN/m
    force = float(panel["qu_kpa"]) * float(panel["short_m"]) / 2
    # The bars and the concrete beside the openings within d of a support carry the reaction of a strip that is
    # one metre wider than the openings, because the slab spreads the load to both sides of them.
    close = [row["shape"] for row in rows if row["edge_mm"] is not None and row["edge_mm"] < depth]
    taken = max((sum(b - a for a, b in _spans(close, axis)) for axis in (0, 1)), default=0.0)
    shear = force * (1000 + taken) / 1000 / unit
    bar = f"DB{dia:g}"
    text = " · ".join(f"แนว {t['axis'].upper()} {t['each_side']}-{bar} ต่อข้าง บนและล่าง ยาว {t['length_mm'] / 1000:.2f} ม."
                      for t in trims) or "ช่องอยู่ระหว่างเหล็กได้ ขยับเหล็กไม่เกินครึ่งช่วง"
    for row in rows:
        notes = []
        if row["edge_mm"] is not None and row["edge_mm"] < 0:
            notes.append(f"ปลอกชน {row['near']}")
        if share > STRIP_SHARE:
            notes.append("ช่องกว้างเกิน 1/4 ของแถบ ต้องวิเคราะห์พื้นใหม่")
        if shear > 1:
            notes.append("แรงเฉือนข้างคานไม่ผ่าน")
        row.update(common, cut=cut, trims=trims, trim_text=text, trim_kg=round(kilos / len(rows), 3), share=round(share, 3),
                   shear_ratio=round(shear, 3), bars=f"{bar}@{pitch:g}", panel_code=panel["code"],
                   status="FAILED" if notes else "PRELIMINARY_CALCULATED", note=" / ".join(notes))


def slabs_of(civil: Row, geometry: Row) -> list[Row]:
    """Slab panels of the Run with their outline and designed bars."""
    from app.services.calculators.civil_v2.framing_load_path import panel_polygon

    levels = {str(f["id"]): int(f["floor_number"]) for f in geometry["floors"]}
    rooms = {(str(r.get("room_code") or r.get("name")), levels[str(r["floor_id"])]): str(r["id"]) for r in geometry["rooms"]}
    rows = []
    for panel in civil.get("slab_designs") or []:
        if panel.get("bar_spacing_mm") is None or panel.get("effective_depth_mm") is None:  # A slab on ground.
            continue
        floor = int(panel["floor_number"])
        shape = panel_polygon({**panel, "room_id": rooms.get((str(panel["room_code"]), floor), "")}, geometry["boundaries"])
        if shape is None:
            continue
        span = panel.get("design_span") or {}
        rows.append({"code": panel["panel_id"], "floor": floor, "polygon": shape, "bar_mm": panel["bar_diameter_mm"],
                     "pitch_mm": panel["bar_spacing_mm"], "effective_mm": panel["effective_depth_mm"],
                     "thickness_mm": panel["selected_thickness_mm"], "qu_kpa": panel["qu_kpa"],
                     "short_m": span.get("short_m") or panel["lx_m"]})
    return rows


def frame_footprints(geometry: Row) -> tuple[list[Row], list[Row]]:
    """Plan outlines of the beams and columns that a floor opening must keep clear of."""
    extra = geometry.get("ancillary_geometry") or {}
    beams = [{"code": b["beam_code"], "floor": int(b["floor_number"]), "polygon": LineString(
        [(b["start_x_m"], b["start_y_m"]), (b["end_x_m"], b["end_y_m"])]).buffer(b["width_m"] / 2, cap_style="flat")}
        for b in extra.get("beams_v2") or []]
    levels = {int(f["floor_number"]): float(f["level_z_m"]) for f in geometry["floors"]}
    columns = []
    for c in extra.get("columns_v2") or []:
        half = c["section_width_m"] / 2, c["section_depth_m"] / 2
        shape: Polygon = box(c["x_m"] - half[0], c["y_m"] - half[1], c["x_m"] + half[0], c["y_m"] + half[1])
        low, high = float(c["z_bottom_m"]), float(c["z_bottom_m"]) + float(c["height_m"])
        columns += [{"code": c["column_label"], "floor": number, "polygon": shape} for number, level in levels.items()
                    if low - 0.3 <= level <= high + 0.3]
    return beams, columns
