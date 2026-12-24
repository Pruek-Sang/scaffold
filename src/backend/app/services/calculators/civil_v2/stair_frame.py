"""Beams, posts and slabs that carry a solved half-turn stair, and the loads they pass to the main frame.

Room panels never covered the stair, so its weight, its live load and the edges of its opening had no path
to a column. This module reads the frozen stair geometry and adds only the members the grid does not have.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.stair_detail import LANDING_SLAB, WAIST

from .rc_detailing import hook_extension_m, tension_development_mm

Row = dict[str, Any]
MATCH_M = 0.20  # An existing beam this close to an edge already carries it.
POST_M = 0.20
MIN_PANEL_M2 = 0.5
STATUS = "PRELIMINARY_ENGINEER_VERIFY"
LIVE_CLASS = "stair"


def _bounds(points: list[Any]) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = Polygon([(p[0] / 1000, p[1] / 1000) for p in points]).bounds
    return float(x0), float(y0), float(x1), float(y1)


class _Frame:
    """Plan coordinates along the flights (R) and across them (C)."""

    def __init__(self, shaft: Row, stair: Row):
        flights = stair["flights"]
        lines = [[(p[0] / 1000, p[1] / 1000) for p in f["risers"][i]["vertices_mm"][:2]] for f, i in ((flights[0], 0), (flights[-1], -1))]
        (x0, y0), (x1, y1) = lines[0]
        if min(abs(x1 - x0), abs(y1 - y0)) > 1e-3:
            raise ValueError("stair flights are not parallel to the grid")
        self.cross = "X" if abs(x1 - x0) > abs(y1 - y0) else "Y"
        self.run = "Y" if self.cross == "X" else "X"
        r, c = (1, 0) if self.cross == "X" else (0, 1)
        self.first, self.last = lines[0][0][r], lines[1][0][r]
        self.strips = [tuple(sorted((line[0][c], line[1][c]))) for line in lines]
        rect = (float(shaft["x_m"]), float(shaft["y_m"]),
                float(shaft["x_m"]) + float(shaft["width_m"]), float(shaft["y_m"]) + float(shaft["length_m"]))
        self.r = (rect[r], rect[r + 2])
        self.c = (rect[c], rect[c + 2])
        turn = _bounds(next(row for row in stair["landings"] if row["id"] == "LANDING-TURN")["vertices_mm"])
        self.turn = (turn[r], turn[r + 2])
        self.turn_width = turn[c + 2] - turn[c]
        low = abs(self.turn[0] - self.r[0]) < abs(self.turn[1] - self.r[1])
        self.fold, self.far = (self.turn[1], self.r[0]) if low else (self.turn[0], self.r[1])
        # A beam under a riser or a fold sits behind its line. On the line it would stand 100 mm into the lower tread.
        half = POST_M / 2
        self.top_beam = self.last + math.copysign(half, self.last - self.fold)
        self.fold_beam = self.fold + math.copysign(half, self.far - self.fold)
        self.rect = rect

    def point(self, r: float, c: float) -> tuple[float, float]:
        return (c, r) if self.cross == "X" else (r, c)


def _span(beam: Row) -> tuple[float, float, float]:
    along, across = ("x", "y") if beam["axis"] == "X" else ("y", "x")
    lo, hi = sorted((float(beam[f"start_{along}_m"]), float(beam[f"end_{along}_m"])))
    return lo, hi, float(beam[f"start_{across}_m"])


def _covered(beams: list[Row], axis: str, station: float, lo: float, hi: float) -> bool:
    parts = [(a, b) for beam in beams if beam["axis"] == axis for a, b, at in [_span(beam)] if abs(at - station) <= MATCH_M]
    if hi - lo < 0.05:
        return any(a - 0.01 <= lo and hi <= b + 0.01 for a, b in parts)
    done = lo
    for a, b in sorted(parts):
        if a <= done + 0.05:
            done = max(done, b)
    return done >= hi - 0.05


def _hosts(beams: list[Row], axis: str, station: float, lo: float, hi: float) -> tuple[Row, Row] | None:
    """The nearest crossing beams outside both ends of an edge."""
    across = [(beam, at) for beam in beams if beam["axis"] != axis for a, b, at in [_span(beam)]
              if a - 0.01 <= station <= b + 0.01]
    before = [row for row in across if row[1] <= lo + MATCH_M]
    after = [row for row in across if row[1] >= hi - MATCH_M]
    if not before or not after:
        return None
    return max(before, key=lambda row: row[1])[0], min(after, key=lambda row: row[1])[0]


def _openings(geometry: Row, floor_ids: set[str]) -> list[tuple[Any, float, float]]:
    from app.services.calculators.terrace_deck import opening_line

    levels = {str(f["id"]): float(f["level_z_m"]) for f in geometry["floors"]}
    walls = {str(w["id"]): w for w in geometry["walls"] if str(w["floor_id"]) in floor_ids}
    found = []
    for opening in geometry.get("openings") or []:
        wall = walls.get(str(opening["wall_segment_id"]))
        if wall is None:
            continue
        line = opening_line(wall, opening)
        sill = levels[str(wall["floor_id"])] + float(opening.get("sill_height_m") or 0)
        found.append((LineString([(x / 1000, y / 1000) for x, y in line.coords]).buffer(
            float(wall["thickness_m"]) / 2, cap_style="flat"), sill, sill + float(opening["height_m"])))
    return found


def _hits(shape: Any, low: float, high: float, openings: list[tuple[Any, float, float]]) -> bool:
    return any(min(high, head) - max(low, sill) > 0.01 and shape.intersection(area).area > 1e-4
               for area, sill, head in openings)


def plan_stair_frames(
    geometry: Row, beams_by_floor: dict[int, list[Row]], columns: list[Row], make_beam: Callable[..., Row],
    room_shapes: dict[int, list[Any]],
) -> list[Row]:
    """Add the missing beams to each storey and describe the slabs, posts and panels of every stair."""
    floors = {int(f["floor_number"]): f for f in geometry["floors"]}
    result: list[Row] = []
    for index, shaft in enumerate((geometry.get("ancillary_geometry") or {}).get("stair_shafts") or [], start=1):
        stair = (shaft.get("properties") or {}).get("stair_geometry") or {}
        low = int(shaft.get("bottom_floor_number", min(floors)))
        high = int(shaft.get("top_floor_number", low + 1))
        plan: Row = {"shaft_id": str(shaft.get("id") or ""), "shaft_index": index - 1, "code": f"ST{index}", "bottom_floor": low, "top_floor": high,
                     "beams": [], "posts": [], "panels": [], "strips": [], "gaps": [], "status": STATUS}
        result.append(plan)
        if not plan["shaft_id"] or len(stair.get("flights") or []) != 2 or high != low + 1:
            plan["gaps"].append("The stair has no solved half-turn geometry for one storey")
            continue
        if not beams_by_floor.get(low) or not beams_by_floor.get(high):
            plan["gaps"].append("A storey of the stair has no beams")
            continue
        try:
            frame = _Frame(shaft, stair)
        except (KeyError, StopIteration, ValueError) as exc:
            plan["gaps"].append(str(exc))
            continue
        _frame_one(plan, frame, stair, geometry, floors, beams_by_floor, columns, make_beam, room_shapes)
    return result


def _frame_one(
    plan: Row, frame: _Frame, stair: Row, geometry: Row, floors: dict[int, Row], beams_by_floor: dict[int, list[Row]],
    columns: list[Row], make_beam: Callable[..., Row], room_shapes: dict[int, list[Any]],
) -> None:
    low, high = plan["bottom_floor"], plan["top_floor"]
    count = {low: 0, high: 0}

    def add(number: int, axis: str, station: float, lo: float, hi: float, role: str) -> Row | None:
        beams = beams_by_floor[number]
        hosts = _hosts(beams, axis, station, lo, hi)
        if hosts is None:
            plan["gaps"].append(f"{role} on floor {number} has no crossing beam at both ends")
            return None
        count[number] += 1
        beam = make_beam(number, f"S{count[number]}", axis, station, [_span(h)[2] for h in hosts], role,
                         [{"kind": "beam", "beam_id": h["id"]} for h in hosts])
        beams.append(beam)
        plan["beams"].append(beam["beam_code"])
        return beam

    # 1. Edges of the upper opening, then the beam under the top riser.
    edges = [(frame.cross, station, frame.c) for station in frame.r] + [(frame.run, station, frame.r) for station in frame.c]
    missing = [(axis, station, span) for axis, station, span in edges if not _covered(beams_by_floor[high], axis, station, *span)]

    def reach(edge: tuple[str, float, tuple[float, float]]) -> float:
        hosts = _hosts(beams_by_floor[high], edge[0], edge[1], *edge[2])
        return abs(_span(hosts[1])[2] - _span(hosts[0])[2]) if hosts else math.inf

    for axis, station, span in sorted(missing, key=reach):
        add(high, axis, station, *span, "stair opening edge")
    if not _covered(beams_by_floor[high], frame.cross, frame.last, *frame.c):
        add(high, frame.cross, frame.top_beam, *frame.c, "top landing")
    # 2. The first riser rests on a beam of the lower floor.
    if not _covered(beams_by_floor[low], frame.cross, frame.first, *frame.c):
        add(low, frame.cross, frame.first, *frame.c, "first riser")

    # 3. The half landing. The wall side comes first. A window or door there moves the beam to the fold.
    level = max(float(p[2]) for p in next(r for r in stair["landings"] if r["id"] == "LANDING-TURN")["vertices_mm"]) / 1000
    openings = _openings(geometry, {str(floors[low]["id"])})
    base = {str(c["stack_id"]): c for c in columns if int(c["floor_number"]) == low}

    def ends(station: float) -> list[Row]:
        rows: list[Row] = []
        for side in frame.c:
            x, y = frame.point(station, side)
            column = next((c for c in base.values() if math.hypot(c["x_m"] - x, c["y_m"] - y) <= MATCH_M), None)
            rows.append({"x_m": x, "y_m": y, "side": side, "column": column})
        return rows

    def clear(station: float) -> bool:
        first, second = ((e["x_m"], e["y_m"]) for e in ends(station))
        band = LineString([first, second]).buffer(POST_M / 2, cap_style="flat")
        bottom = float(floors[low]["level_z_m"])
        posts = [box(e["x_m"] - POST_M / 2, e["y_m"] - POST_M / 2, e["x_m"] + POST_M / 2, e["y_m"] + POST_M / 2)
                 for e in ends(station) if e["column"] is None]
        return not _hits(band, level - 0.35, level, openings) and not any(_hits(p, bottom, level, openings) for p in posts)

    options = [("wall", frame.far), ("fold", frame.fold_beam)]
    chosen = next((row for row in options if clear(row[1])), None)
    if chosen is None:
        plan["gaps"].append("The landing beam crosses an opening on both lines")
        chosen = options[1]
    plan["landing_line"] = {"at": chosen[0], "station_m": round(chosen[1], 4),
                            "rejected": [name for name, station in options if name != chosen[0] and not clear(station)]}
    supports: list[Row] = []
    kept = len(plan["beams"])
    for end in ends(chosen[1]):
        if end["column"] is not None:
            supports.append({"kind": "column", "stack_id": str(end["column"]["stack_id"])})
            continue
        if not _covered(beams_by_floor[low], frame.run, end["side"], chosen[1], chosen[1]):
            add(low, frame.run, end["side"], min(chosen[1], frame.first), max(chosen[1], frame.first), "landing post")
        host = next((b for b in beams_by_floor[low] if b["axis"] == frame.run
                     and abs(_span(b)[2] - end["side"]) <= MATCH_M and _span(b)[0] - 0.01 <= chosen[1] <= _span(b)[1] + 0.01), None)
        if host is None:
            # A single post holds nothing. Leave the whole landing open instead of drawing half of it.
            plan["gaps"].append("A landing post has no beam below")
            unused = set(plan["beams"][kept:])
            beams_by_floor[low] = [b for b in beams_by_floor[low] if b["beam_code"] not in unused]
            plan.update(beams=plan["beams"][:kept], posts=[])
            return
        code = f"{plan['code']}-P{len(plan['posts']) + 1}"
        plan["posts"].append({"code": code, "x_m": round(end["x_m"], 4), "y_m": round(end["y_m"], 4), "side_m": POST_M,
                              "z_bottom_m": float(host["top_z_m"]), "z_top_m": round(level, 4), "host_beam_id": host["id"],
                              "host_beam_code": host["beam_code"]})
        supports.append({"kind": "post", "code": code, "beam_id": host["id"]})
    landing = make_beam(high, "L1", frame.cross, chosen[1], list(frame.c), "half landing", supports, level)
    beams_by_floor[high].append(landing)
    plan["beams"].append(landing["beam_code"])
    plan["landing_beam_id"] = landing["id"]

    # 4. Flights with their half of the landing. Each strip rests on a riser beam and the landing beam.
    def riser_beam(number: int, station: float) -> Row | None:
        return next((b for b in beams_by_floor[number] if b["axis"] == frame.cross and b.get("role") != "half landing"
                     and abs(_span(b)[2] - station) <= MATCH_M and _span(b)[0] <= frame.strips[0][0] <= _span(b)[1]), None)

    for flight, station, strip, number in zip(stair["flights"], (frame.first, frame.last), frame.strips, (low, high), strict=True):
        beam = riser_beam(number, station)
        if beam is None:
            plan["gaps"].append(f"{flight['id']} has no beam under its riser")
            continue
        plan["strips"].append({
            "flight_id": str(flight["id"]), "width_m": strip[1] - strip[0], "centre_m": (strip[0] + strip[1]) / 2,
            "lead_m": max(0.0, abs(_span(beam)[2] - frame.fold) - abs(station - frame.fold)),
            "flight_m": abs(station - frame.fold), "landing_m": frame.turn[1] - frame.turn[0],
            "landing_width_m": frame.turn_width / 2,
            "support_m": abs(station - chosen[1]) + max(0.0, abs(_span(beam)[2] - frame.fold) - abs(station - frame.fold)),
            "overhang_m": max(0.0, abs(station - frame.far) - abs(station - chosen[1])),
            "treads": len(flight["treads"]), "risers": len(flight["risers"]),
            "going_m": float(stair["net_going_mm"]) / 1000, "rise_m": float(stair["rise_mm"]) / 1000,
            "riser_beam_id": beam["id"], "landing_beam_id": landing["id"],
        })

    # 5. Floor below the stair and the top landing. No room owned them, so they had no slab design.
    under = box(*frame.rect).difference(unary_union(room_shapes.get(low) or []))
    if under.area > MIN_PANEL_M2 and isinstance(under, Polygon):
        plan["panels"].append({"floor_number": low, "room_code": f"{plan['code']}-BASE", "shape": under, "beams": None})
    tops = next((r for r in stair["landings"] if r["id"] == "LANDING-TOP"), None)
    if tops:
        shape = box(*_bounds(tops["vertices_mm"])).difference(unary_union(room_shapes.get(high) or []))
        far = next((b for b in beams_by_floor[high] if b["axis"] == frame.cross and b.get("role") != "half landing" and any(
            abs(_span(b)[2] - edge) <= MATCH_M for edge in frame.r if abs(edge - frame.last) > MATCH_M and edge != frame.far)
            and _span(b)[0] <= frame.strips[1][0] <= _span(b)[1]), None)
        near = riser_beam(high, frame.last)
        if shape.area > MIN_PANEL_M2 and isinstance(shape, Polygon) and near and far:
            plan["panels"].append({"floor_number": high, "room_code": f"{plan['code']}-TOP", "shape": shape,
                                   "beams": [near["id"], far["id"]]})


def design_strips(plan: Row, live_kpa: float, finish_kpa: float, profile: Row) -> list[Row]:
    """One-way flight and landing slab on two beams. Returns reactions, moments and bars for each flight."""
    material, cover = profile["materials"], float(profile["covers_mm"]["slab"])
    gamma, fc, fy = (float(material[k]) for k in ("concrete_unit_weight_kn_m3", "fc_mpa", "fy_main_mpa"))
    stiffness = 4700 * math.sqrt(fc) * 1000
    rows = []
    for strip in plan["strips"]:
        span, overhang = strip["support_m"], strip["overhang_m"]
        slope = math.hypot(strip["going_m"], strip["rise_m"]) / strip["going_m"]
        for waist in range(int(WAIST), 301, 10):
            slab = max(float(LANDING_SLAB), waist)
            flight_dead = gamma * (waist / 1000 * slope + strip["rise_m"] / 2) + finish_kpa
            landing_dead = gamma * slab / 1000 + finish_kpa
            # Stations from the riser beam. The landing may reach past the landing beam.
            steps = 200
            lead = strip["lead_m"]  # The floor slab carries the part between the riser and its beam.
            total = lead + strip["flight_m"] + strip["landing_m"]
            dx = total / steps
            cells = [((i + 0.5) * dx, (0.0, 0.0) if (i + 0.5) * dx < lead else
                      (flight_dead * strip["width_m"], live_kpa * strip["width_m"]) if (i + 0.5) * dx < lead + strip["flight_m"]
                      else (landing_dead * strip["landing_width_m"], live_kpa * strip["landing_width_m"])) for i in range(steps)]
            dead, live = (sum(w[k] for _, w in cells) * dx for k in (0, 1))
            far = [sum(w[k] * x for x, w in cells) * dx / span for k in (0, 1)]
            near = [dead - far[0], live - far[1]]

            def moments(fd: float, fl: float, cases: list[Any] = cells, step: float = dx, reaction: list[float] = near) -> list[tuple[float, float]]:
                start = fd * reaction[0] + fl * reaction[1]
                points, shear, moment = [], start, 0.0
                for x, w in cases:
                    if x - step / 2 <= span < x + step / 2:
                        shear += fd * far[0] + fl * far[1]
                    moment += shear * step - (fd * w[0] + fl * w[1]) * step ** 2 / 2
                    shear -= (fd * w[0] + fl * w[1]) * step
                    points.append((x + step / 2, moment / strip["width_m"]))
                return points

            design = moments(1.4, 1.7)
            sagging = max(m for _, m in design)
            hogging = max(0.0, -min(m for _, m in design))
            shear_u = max(1.4 * near[0] + 1.7 * near[1], 1.4 * far[0] + 1.7 * far[1]) / strip["width_m"]
            depth = waist - cover - 6
            shear_ok = shear_u <= 0.75 * 0.17 * math.sqrt(fc) * depth
            minimum = 0.0018 * 1000 * waist
            bars = None
            for pitch in (300, 275, 250, 225, 200, 175, 150, 125, 100):
                area = math.pi * 144 / 4 * 1000 / pitch
                strength = 0.9 * area * fy * (depth - area * fy / (1.7 * fc * 1000)) / 1e6
                if area >= minimum and strength >= max(sagging, hogging):
                    bars = (pitch, area, strength)
                    break
            # Simple-span check of the peak service moment with the cracked stiffness used for the beams.
            service = max(abs(m) for _, m in moments(1.0, 1.0))
            inertia = 0.35 * (waist / 1000) ** 3 / 12
            deflection = 1000 * 5 * service * span ** 2 / (48 * stiffness * inertia)
            tip = 1000 * max(0.0, -min(m for _, m in moments(1.0, 1.0))) * overhang ** 2 / (2 * stiffness * inertia) if overhang else 0.0
            limit = 1000 * span / 360
            if bars and shear_ok and deflection <= limit and tip <= 1000 * overhang / 180 + 1e-9:
                break
        passed = bool(bars and shear_ok and deflection <= limit)
        pitch, area, strength = bars or (100, 0.0, 0.0)
        develop = tension_development_mm(12, material) / 1000
        across = math.ceil(strip["width_m"] * 1000 / pitch - 1e-9) + 1
        inclined = strip["lead_m"] + strip["flight_m"] * slope
        length = inclined + strip["landing_m"]
        distribution = min(300, 25 * math.floor(math.pi * 36 * 1000 / minimum / 25))
        rows.append({
            "code": f"{plan['code']}-{strip['flight_id']}", "flight_id": strip["flight_id"], "waist_mm": waist,
            "landing_mm": slab, "span_m": round(span, 4), "overhang_m": round(overhang, 4),
            "qd_flight_kpa": round(flight_dead, 3), "qd_landing_kpa": round(landing_dead, 3), "ql_kpa": live_kpa,
            "dead_kn": dead, "live_kn": live, "near_kn": near, "far_kn": far, "mu_knm_m": round(sagging, 3),
            "mu_neg_knm_m": round(hogging, 3), "phi_mn_knm_m": round(strength, 3), "vu_kn_m": round(shear_u, 3),
            "deflection_mm": round(deflection, 2), "deflection_limit_mm": round(limit, 2), "tip_deflection_mm": round(tip, 2),
            "bar_diameter_mm": 12, "bar_spacing_mm": pitch, "as_req_min_mm2_m": round(minimum, 1), "as_prov_mm2_m": round(area, 1),
            "distribution_spacing_mm": distribution, "passed": passed,
            # Bottom and top mats. Bars cross at the fold, so each face gains two development lengths.
            "main": {"qty": 2 * across, "length_m": round(length + 2 * develop + 2 * hook_extension_m(12), 3)},
            "distribution": {"qty": 2 * (math.ceil(length * 1000 / distribution) + 1),
                             "length_m": round(strip["width_m"] - 2 * cover / 1000, 3)},
            "concrete_m3": round(strip["width_m"] * strip["flight_m"] * (waist / 1000 * slope + strip["rise_m"] / 2)
                                 + strip["landing_width_m"] * strip["landing_m"] * slab / 1000, 4),
            "formwork_m2": round(strip["width_m"] * (inclined + strip["risers"] * strip["rise_m"])
                                 + strip["landing_width_m"] * strip["landing_m"], 4),
            "standard_ref": "ACI 318-19 7.3, 7.4, 7.6, 22.5, 24.2", "status": STATUS,
        })
    return rows
