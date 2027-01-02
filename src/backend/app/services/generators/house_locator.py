"""House Locator Key-Plan (ภาพบ้านย่อในแบบขยาย) for PDF and DXF Enlarged Detail Sheets.

Computes a true-coordinate miniature key plan of the active Run's building footprint,
structural grids, rooms, orientation arrow, and highlighted target element(s) so a reader
holding any single detail sheet (or continuation sheet) immediately sees where the detail
stands in the house.

Invariants:
- Coordinates come strictly from the active Run (`architecture_geometry` / `dxf_composition` /
  `calc_results`), never from reference images or sample projects.
- High-contrast B&W safe: background walls/grids use thin gray strokes (`0.35 pt`), while
  highlighted targets use thick dark strokes (`1.6 pt`), diagonal vector hatching, and
  numbered/coded callout pills so grayscale/photocopy prints remain unambiguous.
- Multi-detail sheets highlight and tag all active items on the shared locator.
- Standard non-positional sheets print explicit `SCOPE OF APPLICATION` (`mode="standard_scope"`).
- Real elements missing coordinates emit `POSITION HOLD` (`mode="missing_coordinates_hold"`)
  and never draw an invented position.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
import math
from typing import Any
from uuid import UUID

from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.pdf_design_system import (
    GO_ENG_SIDEBAR_WIDTH_MM,
    SHEET_BORDER_INSET_MM,
    SheetTypography,
    header_room,
)
from app.services.generators.pdf_fonts import get_pdf_font_name

Point2D = tuple[float, float]
Segment2D = tuple[Point2D, Point2D]


def _part(source: Any, key: str) -> Mapping[str, Any]:
    """The named group of a Run record, or an empty one."""
    value = source.get(key) if isinstance(source, Mapping) else None
    return value if isinstance(value, Mapping) else {}


@dataclass(frozen=True)
class LocatorTarget:
    """One highlighted item, span, room, stair flight, or MEP route on a detail sheet."""

    code: str
    kind: str  # "point" | "segment" | "polygon" | "route"
    floor_number: int | None = None
    points_m: tuple[Point2D, ...] = ()
    view_direction_deg: float | None = None
    cut_label: str | None = None
    origin_dest_label: str | None = None


@dataclass(frozen=True)
class HouseLocatorContext:
    """Normalized building geometry and ID lookup directory for one Run."""

    bounds_m: tuple[float, float, float, float]
    grids_x: tuple[tuple[str, float], ...]
    grids_y: tuple[tuple[str, float], ...]
    rooms_by_floor: dict[int, list[dict[str, Any]]]
    walls_by_floor: dict[int, list[Segment2D]]
    site_outline_m: tuple[Point2D, ...]
    north_deg: float  # Plan angle of north. +Y is north in every sheet of the set.
    targets_by_code: dict[str, list[LocatorTarget]] = field(default_factory=dict)

    @property
    def has_geometry(self) -> bool:
        x0, y0, x1, y1 = self.bounds_m
        return (x1 - x0) > 0.2 and (y1 - y0) > 0.2


def _poly_pts_m(raw_pts: Sequence[Any], unit_m: float = 1.0) -> list[Point2D]:
    """Plan points in metres. A list of numbers has no unit of its own, so the caller names it."""
    pts: list[Point2D] = []
    for p in raw_pts or ():
        if isinstance(p, Mapping):
            if "x_m" in p and "y_m" in p:
                pts.append((float(p["x_m"]), float(p["y_m"])))
            elif "x_mm" in p and "y_mm" in p:
                pts.append((float(p["x_mm"]) / 1000.0, float(p["y_mm"]) / 1000.0))
        elif isinstance(p, (list, tuple)) and len(p) >= 2:
            pts.append((float(p[0]) * unit_m, float(p[1]) * unit_m))
    return pts


def build_house_locator_context(
    spec_json: Mapping[str, Any] | None,
    calc_results: Mapping[str, Any] | None = None,
    dxf_composition: Any | None = None,
) -> HouseLocatorContext:
    """Build a unified coordinate index from the active Run."""
    spec = spec_json or {}
    calc = calc_results or {}
    geom = _part(spec, "architecture_geometry")
    ancillary = _part(geom, "ancillary_geometry")

    floor_num_by_id: dict[str, int] = {}
    for fl in geom.get("floors") or ():
        if isinstance(fl, Mapping) and fl.get("id") is not None:
            floor_num_by_id[str(fl["id"])] = int(fl.get("floor_number") or 1)
    if dxf_composition is not None:
        for fl in getattr(dxf_composition, "floors", ()) or ():
            fid = getattr(fl, "floor_id", None)
            fnum = getattr(fl, "floor_number", None)
            if fid is not None and fnum is not None:
                floor_num_by_id[str(fid)] = int(fnum)

    rooms_by_floor: dict[int, list[dict[str, Any]]] = {}
    walls_by_floor: dict[int, list[Segment2D]] = {}
    targets: dict[str, list[LocatorTarget]] = {}
    all_pts: list[Point2D] = []

    def register(code: str, target: LocatorTarget) -> None:
        key = str(code or "").strip()
        if not key:
            return
        bucket = targets.setdefault(key, [])
        if target not in bucket:
            bucket.append(target)

    # 1. Rooms
    raw_rooms = list(geom.get("rooms") or ())
    if not raw_rooms and dxf_composition is not None:
        for fl in getattr(dxf_composition, "floors", ()) or ():
            for rm in getattr(fl, "rooms", ()) or ():
                if isinstance(rm, Mapping):
                    raw_rooms.append({**rm, "floor_number": getattr(fl, "floor_number", 1)})

    outlines: dict[str, list[Mapping[str, Any]]] = {}
    for vertex in geom.get("boundaries") or ():
        if isinstance(vertex, Mapping):
            outlines.setdefault(str(vertex.get("room_id")), []).append(vertex)

    for rm in raw_rooms:
        if not isinstance(rm, Mapping):
            continue
        fnum = int(rm.get("floor_number") or floor_num_by_id.get(str(rm.get("floor_id") or ""), 1))
        pts = _poly_pts_m(rm.get("boundary_vertices") or rm.get("polygon_m")
                          or sorted(outlines.get(str(rm.get("id")), ()), key=lambda v: int(v["vertex_order"])))
        if not pts and all(k in rm for k in ("x_m", "y_m", "width_m", "length_m")):
            x0, y0 = float(rm["x_m"]), float(rm["y_m"])
            w, length_m = float(rm["width_m"]), float(rm["length_m"])
            pts = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + length_m), (x0, y0 + length_m)]
        if len(pts) >= 3:
            all_pts.extend(pts)
            rid = str(rm.get("id") or "")
            rname = str(rm.get("name") or rm.get("room_type") or rid)
            entry = {"id": rid, "name": rname, "room_type": str(rm.get("room_type") or ""), "points_m": tuple(pts)}
            rooms_by_floor.setdefault(fnum, []).append(entry)
            t = LocatorTarget(code=rname, kind="polygon", floor_number=fnum, points_m=tuple(pts))
            if rid:
                register(rid, t)
            register(rname, t)

    # 2. Walls & Openings
    raw_walls = list(geom.get("walls") or ())
    if not raw_walls and dxf_composition is not None:
        for fl in getattr(dxf_composition, "floors", ()) or ():
            for w in getattr(fl, "wall_segments", ()) or ():
                if isinstance(w, Mapping):
                    raw_walls.append({**w, "floor_number": getattr(fl, "floor_number", 1)})

    wall_lookup: dict[str, tuple[int, Point2D, Point2D]] = {}
    for w in raw_walls:
        if not isinstance(w, Mapping):
            continue
        fnum = int(w.get("floor_number") or floor_num_by_id.get(str(w.get("floor_id") or ""), 1))
        if "start_x_m" in w:
            p0 = (float(w["start_x_m"]), float(w["start_y_m"]))
            p1 = (float(w["end_x_m"]), float(w["end_y_m"]))
        elif "start_x_mm" in w:
            p0 = (float(w["start_x_mm"]) / 1000.0, float(w["start_y_mm"]) / 1000.0)
            p1 = (float(w["end_x_mm"]) / 1000.0, float(w["end_y_mm"]) / 1000.0)
        else:
            continue
        all_pts.extend((p0, p1))
        walls_by_floor.setdefault(fnum, []).append((p0, p1))
        wid = str(w.get("id") or "")
        if wid:
            wall_lookup[wid] = (fnum, p0, p1)
            register(wid, LocatorTarget(code=wid, kind="segment", floor_number=fnum, points_m=(p0, p1)))

    raw_openings = list(geom.get("openings") or ())
    if not raw_openings and dxf_composition is not None:
        for fl in getattr(dxf_composition, "floors", ()) or ():
            for op in getattr(fl, "openings", ()) or ():
                if isinstance(op, Mapping):
                    raw_openings.append({**op, "floor_number": getattr(fl, "floor_number", 1)})

    for op in raw_openings:
        if not isinstance(op, Mapping):
            continue
        wid = str(op.get("wall_segment_id") or "")
        oid = str(op.get("id") or "")
        mark = str(op.get("mark") or op.get("code") or op.get("type_code") or "")
        if wid in wall_lookup:
            fnum, (wx0, wy0), (wx1, wy1) = wall_lookup[wid]
            wlen = math.hypot(wx1 - wx0, wy1 - wy0) or 1.0
            if op.get("position_along_wall_m") is None or op.get("width_m") is None:
                continue
            pos_m, ow_m = float(op["position_along_wall_m"]), float(op["width_m"])
            q0 = (wx0 + (wx1 - wx0) * (pos_m / wlen), wy0 + (wy1 - wy0) * (pos_m / wlen))
            q1 = (wx0 + (wx1 - wx0) * ((pos_m + ow_m) / wlen), wy0 + (wy1 - wy0) * ((pos_m + ow_m) / wlen))
            target = LocatorTarget(code=mark or oid, kind="segment", floor_number=fnum, points_m=(q0, q1))
            if oid:
                register(oid, target)
            if mark:
                register(mark, target)
            if op.get("opening_subtype") == "terrace_open_side":
                register("GR-03", target)

    # 3. Structural Grids, Footings, Columns, Beams & Ring Beams
    grids_x: list[tuple[str, float]] = []
    grids_y: list[tuple[str, float]] = []
    for g in ancillary.get("structural_grids_v2") or ():
        if not isinstance(g, Mapping):
            continue
        lbl = str(g.get("axis_label") or "")
        pos = float(g.get("position_m") or 0.0)
        direction = str(g.get("axis_direction") or "").upper()
        if direction in {"X", "VERTICAL"}:
            grids_x.append((lbl, pos))
        else:
            grids_y.append((lbl, pos))

    for ft in ancillary.get("foundations_v2") or ():
        if isinstance(ft, Mapping) and all(ft.get(k) is not None for k in ("x_m", "y_m", "width_m", "length_m")):
            code = str(ft.get("footing_code") or ft.get("id") or "F")
            cx, cy = float(ft["x_m"]), float(ft["y_m"])
            hw = float(ft["width_m"]) / 2.0
            hl = float(ft["length_m"]) / 2.0
            poly = ((cx - hw, cy - hl), (cx + hw, cy - hl), (cx + hw, cy + hl), (cx - hw, cy + hl))
            all_pts.extend(poly)
            register(code, LocatorTarget(code=code, kind="polygon", floor_number=0, points_m=poly))

    for col in ancillary.get("columns_v2") or ():
        if isinstance(col, Mapping) and "x_m" in col and "y_m" in col:
            code = str(col.get("column_label") or col.get("id") or "C")
            fnum = int(col.get("floor_number") or 1)
            pt = (float(col["x_m"]), float(col["y_m"]))
            all_pts.append(pt)
            t_col = LocatorTarget(code=code, kind="point", floor_number=fnum, points_m=(pt,))
            register(code, t_col)
            if "-F" in code:
                register(code.split("-F", 1)[0], t_col)

    for bm in ancillary.get("beams_v2") or ():
        if isinstance(bm, Mapping) and "start_x_m" in bm:
            code = str(bm.get("beam_code") or bm.get("id") or "B")
            fnum = int(bm.get("floor_number") or 1)
            p0 = (float(bm["start_x_m"]), float(bm["start_y_m"]))
            p1 = (float(bm["end_x_m"]), float(bm["end_y_m"]))
            all_pts.extend((p0, p1))
            register(code, LocatorTarget(code=code, kind="segment", floor_number=fnum, points_m=(p0, p1)))

    roof_v2 = (calc.get("civil") or {}).get("roof_structure_v2") or spec.get("roof_structure_v2") or {}
    if isinstance(roof_v2, Mapping):
        for rb in roof_v2.get("ring_beams") or ():
            if isinstance(rb, Mapping):
                code = str(rb.get("id") or rb.get("code") or "RB")
                unit = 0.001 if rb.get("start_mm") else 1.0
                start = rb.get("start_mm") or rb.get("start_m")
                end = rb.get("end_mm") or rb.get("end_m")
                if isinstance(start, Sequence) and isinstance(end, Sequence) and len(start) >= 2 and len(end) >= 2:
                    p0, p1 = _poly_pts_m((start, end), unit)
                    all_pts.extend((p0, p1))
                    register(code, LocatorTarget(code=code, kind="segment", floor_number=99, points_m=(p0, p1)))

    # 4. Stairs, with the printed code of their order in the Run
    for order, shaft in enumerate(ancillary.get("stair_shafts") or (), 1):
        solved = (shaft.get("properties") or {}).get("stair_geometry") if isinstance(shaft, Mapping) else None
        if not isinstance(solved, Mapping):
            continue
        parts = [*(t for f in solved.get("flights") or () for t in f.get("treads") or ()),
                 *(solved.get("landings") or ())]
        pts = [p for part in parts for p in _poly_pts_m(part.get("vertices_mm") or (), 0.001)]
        fnum = floor_num_by_id.get(str(shaft.get("floor_id") or ""))
        if pts and fnum is not None:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            bbox = ((min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)))
            all_pts.extend(bbox)
            t = LocatorTarget(code=f"ST{order}", kind="polygon", floor_number=fnum, points_m=bbox)
            register(t.code, t)
            register(str(shaft.get("id") or ""), t)

    # 5. MEP (AC units & Site works pipes)
    hvac = _part(calc, "hvac")
    split_layout = _part(hvac, "split_layout")
    for u in split_layout.get("units") or ():
        if isinstance(u, Mapping):
            mark = str(u.get("mark") or u.get("id") or "CU")
            ref_pts = _poly_pts_m((u.get("refrigerant") or {}).get("points") or ())
            if ref_pts:
                all_pts.extend(ref_pts)
                register(
                    mark,
                    LocatorTarget(
                        code=mark,
                        kind="route",
                        floor_number=1,
                        points_m=tuple(ref_pts),
                        origin_dest_label=f"{mark.replace('CU', 'AC', 1)}→{mark}",
                    ),
                )

    sanitary = _part(calc, "sanitary")
    site_works = ((sanitary.get("route_measurements") or {}).get("site_works") or {})
    if isinstance(site_works, Mapping):
        for pipe in site_works.get("pipes") or ():
            if isinstance(pipe, Mapping):
                pid = str(pipe.get("id") or "")
                ppts = _poly_pts_m(pipe.get("points") or pipe.get("points_m") or ())
                if pid and len(ppts) >= 2:
                    all_pts.extend(ppts)
                    register(
                        pid,
                        LocatorTarget(
                            code=pid,
                            kind="route",
                            floor_number=0,
                            points_m=tuple(ppts),
                            origin_dest_label=f"{pipe.get('from', '')}→{pipe.get('to', '')}",
                        ),
                    )

    # Site boundary fallback
    site_pts: list[Point2D] = []
    if dxf_composition is not None and getattr(dxf_composition, "site_boundary", None) is not None:
        site_pts = _poly_pts_m(getattr(dxf_composition.site_boundary, "vertices", ()) or ())

    if all_pts:
        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        bounds = (min(xs), min(ys), max(xs), max(ys))
    elif site_pts:
        xs = [p[0] for p in site_pts]
        ys = [p[1] for p in site_pts]
        bounds = (min(xs), min(ys), max(xs), max(ys))
    else:
        bounds = (0.0, 0.0, 0.0, 0.0)

    return HouseLocatorContext(
        bounds_m=bounds,
        grids_x=tuple(sorted(set(grids_x), key=lambda g: g[1])),
        grids_y=tuple(sorted(set(grids_y), key=lambda g: g[1])),
        rooms_by_floor=rooms_by_floor,
        walls_by_floor=walls_by_floor,
        site_outline_m=tuple(site_pts),
        north_deg=90.0,
        targets_by_code=targets,
    )


def _draw_diagonal_hatch(c: pdf_canvas.Canvas, x0: float, y0: float, x1: float, y1: float, pitch: float = 3.0) -> None:
    """B&W photocopy-safe 45-degree hatch clipped to an axis-aligned rectangle."""
    if x1 <= x0 or y1 <= y0:
        return
    c.saveState()
    clip = c.beginPath()
    clip.rect(x0, y0, x1 - x0, y1 - y0)
    c.clipPath(clip, stroke=0, fill=0)
    c.setLineWidth(0.55)
    span = (x1 - x0) + (y1 - y0)
    offset = -span
    while offset <= span:
        c.line(x0 + offset, y0, x0 + offset + (y1 - y0), y1)
        offset += pitch
    c.restoreState()


def with_printed_codes(context: HouseLocatorContext, codes: Mapping[str, str]) -> HouseLocatorContext:
    """The same places, named with the codes that the sheet prints for these ids."""
    targets = dict(context.targets_by_code)
    for key, code in codes.items():
        if key in targets:
            targets[key] = [replace(t, code=code) for t in targets[key]]
    return replace(context, targets_by_code=targets)


def _printed(code: str) -> bool:
    """An id of the Run is for the receipt, not for a reader."""
    try:
        UUID(code)
    except ValueError:
        return True
    return False


def _bays(context: HouseLocatorContext, targets: Sequence[LocatorTarget]) -> str:
    """The grid lines around the marked items, such as B-C / 1-2."""
    points = [p for t in targets for p in t.points_m]
    parts = []
    for axis, grids in enumerate((context.grids_x, context.grids_y)):
        if not points or len(grids) < 2:
            continue
        low, high = min(p[axis] for p in points), max(p[axis] for p in points)
        first = next((g for g in reversed(grids) if g[1] <= low + 0.2), grids[0])
        last = next((g for g in grids if g[1] >= high - 0.2), grids[-1])
        parts.append(first[0] if first == last else f"{first[0]}-{last[0]}")
    return " / ".join(parts)


def _shown_floor(context: HouseLocatorContext, floor_number: int | None, codes: Sequence[str],
                 explicit: Sequence[LocatorTarget]) -> int | None:
    """The floor to draw. Items that all stand on another floor are shown there, never on this plan."""
    if floor_number is None or floor_number >= 90 or explicit:
        return floor_number
    floors = [t.floor_number for code in codes for t in context.targets_by_code.get(str(code), ())]
    if not floors or any(f in (None, 0, floor_number) for f in floors):
        return floor_number
    return min(f for f in floors if f is not None)


def draw_house_locator(
    c: pdf_canvas.Canvas,
    box_rect: tuple[float, float, float, float],
    context: HouseLocatorContext,
    *,
    sheet_no: str,
    title_th: str = "ตำแหน่งในบ้าน (KEY PLAN)",
    floor_number: int | None = 1,
    target_codes: Sequence[str] = (),
    explicit_targets: Sequence[LocatorTarget] = (),
    standard_scope_note: str | None = None,
) -> dict[str, Any]:
    """Render a corner House Locator card strictly inside `box_rect` and return an audit receipt."""
    floor_number = _shown_floor(context, floor_number, target_codes, explicit_targets)
    bx, by, bw, bh = box_rect
    reg = get_pdf_font_name(bold=False)
    bold = get_pdf_font_name(bold=True)

    c.saveState()
    # Card frame (high-contrast white card + crisp dark border so it never blends with background)
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#1E293B"))
    c.setLineWidth(0.75)
    c.rect(bx, by, bw, bh, fill=1, stroke=1)

    compact_band = bh < 44.0
    floor_lbl = f" · F{floor_number}" if floor_number and floor_number < 90 else (" · ROOF" if floor_number == 99 else "")
    if compact_band:
        # Horizontal split band for top header strips: left = vector mini-plan, right = badge + IDs
        # A detail for the whole house has no position, so its note takes the full card.
        map_w = 0.0 if standard_scope_note else min(bw * 0.44, max(28.0, bh * 1.85))
        # The heading and the north mark share one line. In a narrow card the map gives up the width they need.
        heading = c.stringWidth(f"KEY PLAN{floor_lbl}", bold, 7.0) + c.stringWidth("N", bold, 7.0) + 14.0
        map_w = min(map_w, bw - heading)
        if map_w < 0:
            raise ValueError(f"The key plan heading of sheet {sheet_no} does not fit its card")
        c.setStrokeColor(colors.HexColor("#CBD5E1"))
        c.setLineWidth(0.5)
        c.line(bx + map_w, by, bx + map_w, by + bh)
        txt_x = bx + map_w + 3.0
        txt_w = max(12.0, bw - map_w - 6.0)
        hdr_band_h = min(11.5, bh * 0.42)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.rect(bx + map_w, by + bh - hdr_band_h, bw - map_w, hdr_band_h, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont(bold, 7.0)
        c.drawString(txt_x, by + bh - hdr_band_h + 2.3, f"KEY PLAN{floor_lbl}")
        nx = bx + bw - 6.0
        ny = by + bh - hdr_band_h * 0.5
        c.setStrokeColor(colors.white)
        c.setLineWidth(0.7)
        c.line(nx, ny - 2.6, nx, ny + 2.6)
        c.line(nx, ny + 2.6, nx - 1.4, ny + 0.6)
        c.line(nx, ny + 2.6, nx + 1.4, ny + 0.6)
        c.drawRightString(nx - 2.2, by + bh - hdr_band_h + 2.3, "N")
        inner_x, inner_y, inner_w, inner_h = bx + 2.0, by + 1.8, max(8.0, map_w - 4.0), max(8.0, bh - 3.6)
    else:
        # Vertical card layout for dedicated detail panels
        hdr_h = min(13.0, bh * 0.22)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.rect(bx, by + bh - hdr_h, bw, hdr_h, fill=1, stroke=0)
        c.setFillColor(colors.white)
        hdr_fs = max(7.0, min(8.0, hdr_h * 0.62))
        c.setFont(bold, hdr_fs)
        c.drawString(bx + 3.0, by + bh - hdr_h + 2.6, f"{title_th}{floor_lbl}")

        nx = bx + bw - 8.5
        ny = by + bh - hdr_h * 0.5
        c.setStrokeColor(colors.white)
        c.setLineWidth(0.8)
        c.line(nx, ny - 3.2, nx, ny + 3.2)
        c.line(nx, ny + 3.2, nx - 1.8, ny + 0.8)
        c.line(nx, ny + 3.2, nx + 1.8, ny + 0.8)
        c.setFont(bold, 7.0)
        c.drawRightString(nx - 3.0, by + bh - hdr_h + 2.6, "N")

        txt_x = bx + 3.5
        txt_w = max(12.0, bw - 7.0)
        inner_x = bx + 3.5
        inner_y = by + 11.0
        inner_w = max(10.0, bw - 7.0)
        inner_h = max(10.0, bh - hdr_h - 13.5)

    # Case 1: Standard non-positional detail -> explicit scope disclosure
    if standard_scope_note:
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont(bold, 7.0 if compact_band else 7.2)
        sx0 = txt_x if compact_band else inner_x
        sy0 = (by + 12.0) if compact_band else (inner_y + inner_h - 9.0)
        c.drawString(sx0, sy0, "STANDARD SCOPE" if compact_band else "รายละเอียดมาตรฐาน (STANDARD SCOPE)")
        lines = simpleSplit(standard_scope_note, reg, 7.0, txt_w)
        if len(lines) > 1 and compact_band:
            raise ValueError(f"The note of sheet {sheet_no} does not fit its key plan card")
        c.setFont(reg, 7.0)
        for n, line in enumerate(lines):
            c.drawString(sx0, sy0 - 8.5 - 9.0 * n, line)
        c.restoreState()
        return {
            "sheet_no": sheet_no,
            "floor_number": floor_number,
            "mode": "standard_scope",
            "target_codes": list(target_codes),
            "highlighted_count": 0,
            "missing_codes": [],
            "bw_high_contrast": True,
        }

    resolved: list[LocatorTarget] = list(explicit_targets)
    missing_codes = [str(code) for code in target_codes if not context.targets_by_code.get(str(code))]
    for code in target_codes:
        resolved.extend(t for t in context.targets_by_code.get(str(code), ())
                        if t not in resolved and (floor_number is None or floor_number >= 90
                                                  or t.floor_number in (None, 0, floor_number)))

    # Case 2: Missing coordinates -> internal HOLD, NEVER draw fake location
    if not context.has_geometry or (target_codes and not resolved):
        c.setFillColor(colors.HexColor("#7F1D1D"))
        c.setFont(bold, 7.0 if compact_band else 7.2)
        sx0 = txt_x if compact_band else inner_x
        sy0 = (by + bh * 0.34) if compact_band else (inner_y + inner_h - 9.0)
        c.drawString(sx0, sy0, "POSITION HOLD · ขาดพิกัด")
        c.setFillColor(colors.HexColor("#1E293B"))
        c.setFont(reg, 7.0)
        miss_txt = ", ".join(missing_codes[:4]) or "NO_FOOTPRINT"
        c.drawString(sx0, sy0 - (7.5 if compact_band else 9.5), f"รหัส: {miss_txt}")
        c.restoreState()
        return {
            "sheet_no": sheet_no,
            "floor_number": floor_number,
            "mode": "missing_coordinates_hold",
            "target_codes": list(target_codes),
            "highlighted_count": 0,
            "missing_codes": missing_codes,
            "bw_high_contrast": True,
        }

    # Case 3: True coordinate key-plan projection
    x0, y0, x1, y1 = context.bounds_m
    for t in resolved:
        for px_m, py_m in t.points_m:
            x0, y0 = min(x0, px_m), min(y0, py_m)
            x1, y1 = max(x1, px_m), max(y1, py_m)
    span_x = max(x1 - x0, 1.0)
    span_y = max(y1 - y0, 1.0)
    pad_pt = 1.0 if compact_band else 11.0
    avail_w = max(6.0, inner_w - 2 * pad_pt)
    avail_h = max(6.0, inner_h - 2 * pad_pt)
    scale = min(avail_w / span_x, avail_h / span_y)
    ox = inner_x + (inner_w - span_x * scale) / 2.0
    oy = inner_y + (inner_h - span_y * scale) / 2.0

    def to_pt(xm: float, ym: float) -> Point2D:
        return ox + (xm - x0) * scale, oy + (ym - y0) * scale

    # Draw subtle structural grid lines + edge labels
    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setFillColor(colors.HexColor("#475569"))
    c.setLineWidth(0.3)
    c.setDash(1.5, 1.5)
    c.setFont(reg, 7.0)
    for glbl, gx in context.grids_x:
        px, _ = to_pt(gx, y0)
        if inner_x <= px <= inner_x + inner_w:
            c.line(px, oy - 2.0, px, oy + span_y * scale + 2.0)
            if not compact_band:
                c.drawCentredString(px, oy + span_y * scale + 2.5, glbl[:3])
    for glbl, gy in context.grids_y:
        _, py = to_pt(x0, gy)
        if inner_y <= py <= inner_y + inner_h:
            c.line(ox - 2.0, py, ox + span_x * scale + 2.0, py)
            if not compact_band:
                c.drawRightString(ox - 2.5, py - 2.4, glbl[:3])
    c.setDash()

    # Draw background floor rooms & walls in light gray
    active_f = floor_number if (floor_number and floor_number in context.rooms_by_floor) else (
        min(context.rooms_by_floor) if context.rooms_by_floor else 1
    )
    c.setStrokeColor(colors.HexColor("#94A3B8"))
    c.setFillColor(colors.HexColor("#F8FAFC"))
    c.setLineWidth(0.45)
    for rm in context.rooms_by_floor.get(active_f, ()):
        pts = [to_pt(*p) for p in rm["points_m"]]
        path = c.beginPath()
        path.moveTo(*pts[0])
        for pt in pts[1:]:
            path.lineTo(*pt)
        path.close()
        c.drawPath(path, fill=1, stroke=1)

    c.setStrokeColor(colors.HexColor("#64748B"))
    c.setLineWidth(0.6)
    wall_f = floor_number if (floor_number and floor_number in context.walls_by_floor) else (
        min(context.walls_by_floor) if context.walls_by_floor else 1
    )
    for p0, p1 in context.walls_by_floor.get(wall_f, ()):
        c.line(*to_pt(*p0), *to_pt(*p1))

    # Highlight active targets with bold dark ink + B&W diagonal hatch / markers
    shown_labels: list[str] = []
    c.setStrokeColor(colors.HexColor("#0F172A"))
    c.setFillColor(colors.HexColor("#0F172A"))
    for t in resolved:
        if not t.points_m:
            continue
        pts = [to_pt(*p) for p in t.points_m]
        if t.kind == "polygon" and len(pts) >= 3:
            xs_p = [p[0] for p in pts]
            ys_p = [p[1] for p in pts]
            _draw_diagonal_hatch(c, min(xs_p), min(ys_p), max(xs_p), max(ys_p), pitch=2.6)
            c.setLineWidth(1.5)
            path = c.beginPath()
            path.moveTo(*pts[0])
            for pt in pts[1:]:
                path.lineTo(*pt)
            path.close()
            c.drawPath(path, fill=0, stroke=1)
        elif t.kind in {"segment", "route"} and len(pts) >= 2:
            c.setLineWidth(2.0)
            for a, b in zip(pts, pts[1:]):
                c.line(a[0], a[1], b[0], b[1])
            if t.kind == "route":
                c.circle(pts[0][0], pts[0][1], 1.6, fill=1, stroke=0)
                c.setLineWidth(0.8)
                c.circle(pts[-1][0], pts[-1][1], 1.8, fill=0, stroke=1)
        else:
            px, py = pts[0]
            c.setLineWidth(1.3)
            if not compact_band:
                c.circle(px, py, 3.2, fill=0, stroke=1)
            c.rect(px - 1.4, py - 1.4, 2.8, 2.8, fill=1, stroke=0)
        tag = t.origin_dest_label or t.cut_label or t.code
        if tag and tag not in shown_labels and _printed(tag):
            shown_labels.append(tag)

    # Footer / side legend strip inside locator card (never spills outside box_rect!)
    c.setFillColor(colors.HexColor("#0F172A"))
    size = 7.0
    c.setFont(bold, size)

    def fitted(names: Sequence[str]) -> str:
        """Whole names only, then how many more the plan marks. A cut code could be read as another one."""
        for count in range(len(names), 0, -1):
            rest = len(names) - count
            text = ", ".join(names[:count]) + (f" +{rest}" if rest else "")
            if stringWidth(text, bold, size) <= txt_w:
                return text
        return f"{len(names)} จุด" if len(names) > 1 else ""

    bays = _bays(context, resolved)
    place = f"แกน {bays}" if bays else ""
    names = shown_labels or ([] if resolved else ["ทั้งชั้น"])
    if compact_band:
        # Two lines beside the plan: what is marked, then where it stands.
        c.drawString(txt_x, by + 12.0, fitted(names or [place]))
        if names and place:
            c.drawString(txt_x, by + 3.5, fitted([place]))
    else:
        # The place goes first: it is one item, and the names after it may be counted instead.
        c.drawString(bx + 3.5, by + 3.2, fitted([x for x in (place, *names) if x]))
    c.restoreState()

    return {
        "sheet_no": sheet_no,
        "floor_number": floor_number,
        "mode": "located",
        "target_codes": [t.code for t in resolved],
        "grid_bays": bays,
        "highlighted_count": len(resolved),
        "missing_codes": missing_codes,
        "bw_high_contrast": True,
    }


def draw_chrome_house_locator(
    c: pdf_canvas.Canvas,
    page_size: tuple[float, float],
    context: HouseLocatorContext,
    *,
    sheet_no: str,
    floor_number: int | None = 1,
    target_codes: Sequence[str] = (),
    explicit_targets: Sequence[LocatorTarget] = (),
    standard_scope_note: str | None = None,
) -> dict[str, Any]:
    """Place a collision-free House Locator inside the unused right slot of the sheet's top header strip."""
    page_w, page_h = page_size
    typo = SheetTypography.for_page(page_size)
    k = typo.scale_factor
    inset = SHEET_BORDER_INSET_MM * mm
    header_h = 14.0 * k * mm
    header_y = page_h - inset - header_h
    is_portrait = page_h > page_w
    if is_portrait:
        # Leave right 33% clear for status pill
        right_edge = page_w - inset - (page_w - 2.0 * inset) * 0.33 - 2.0 * mm
        loc_w = 54.0 * k * mm
    else:
        sidebar_w = GO_ENG_SIDEBAR_WIDTH_MM * k * mm
        right_edge = page_w - inset - sidebar_w - 2.0 * k * mm
        loc_w = 84.0 * k * mm
    room = header_room(c)
    if room is not None and right_edge - loc_w < room[0] + 2.0 * mm:
        # A long title takes the usual place. Use the space that is left before the status label or the side bar.
        right_edge = room[1] - 2.0 * mm
        loc_w = min(loc_w, right_edge - room[0] - 2.0 * mm)
        if loc_w < 30.0 * mm:
            raise ValueError(f"The title of sheet {sheet_no} leaves no room for its key plan")
    box_rect = (right_edge - loc_w, header_y + 1.0 * k * mm, loc_w, header_h - 2.0 * k * mm)
    return draw_house_locator(
        c,
        box_rect,
        context,
        sheet_no=sheet_no,
        floor_number=floor_number,
        target_codes=target_codes,
        explicit_targets=explicit_targets,
        standard_scope_note=standard_scope_note,
    )


def emit_dxf_house_locator(
    msp: Any,
    box_mm: tuple[float, float, float, float],
    context: HouseLocatorContext,
    *,
    sheet_no: str,
    floor_number: int | None = 1,
    target_codes: Sequence[str] = (),
    layer: str = "A-ANNO-LOCATOR",
) -> int:
    """Emit a vector House Locator key-plan into a DXF modelspace/layout box (in mm)."""
    bx, by, bw, bh = box_mm
    if not context.has_geometry or bw <= 0 or bh <= 0:
        return 0
    doc = getattr(msp, "doc", None)
    if doc is not None and layer not in doc.layers:
        doc.layers.add(layer, color=7)

    count = 0
    # Outer frame
    msp.add_lwpolyline(
        [(bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh), (bx, by)],
        dxfattribs={"layer": layer, "lineweight": 25},
    )
    count += 1

    x0, y0, x1, y1 = context.bounds_m
    span_x = max(x1 - x0, 1.0)
    span_y = max(y1 - y0, 1.0)
    pad = min(bw, bh) * 0.12
    scale = min((bw - 2 * pad) / span_x, (bh - 2 * pad) / span_y)
    ox = bx + (bw - span_x * scale) / 2.0
    oy = by + (bh - span_y * scale) / 2.0

    def to_dxf(xm: float, ym: float) -> Point2D:
        return ox + (xm - x0) * scale, oy + (ym - y0) * scale

    wall_f = floor_number if (floor_number and floor_number in context.walls_by_floor) else (
        min(context.walls_by_floor) if context.walls_by_floor else 1
    )
    for p0, p1 in context.walls_by_floor.get(wall_f, ()):
        msp.add_line(to_dxf(*p0), to_dxf(*p1), dxfattribs={"layer": layer, "lineweight": 13, "color": 8})
        count += 1

    for code in target_codes:
        for t in context.targets_by_code.get(str(code), ()):
            if not t.points_m:
                continue
            pts = [to_dxf(*p) for p in t.points_m]
            if t.kind == "polygon" and len(pts) >= 3:
                msp.add_lwpolyline([*pts, pts[0]], dxfattribs={"layer": layer, "lineweight": 50, "color": 7})
                count += 1
            elif len(pts) >= 2:
                for a, b in zip(pts, pts[1:]):
                    msp.add_line(a, b, dxfattribs={"layer": layer, "lineweight": 50, "color": 7})
                    count += 1
            else:
                msp.add_circle(pts[0], max(1.5, min(bw, bh) * 0.03), dxfattribs={"layer": layer, "lineweight": 50})
                count += 1
    return count
