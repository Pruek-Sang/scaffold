"""Concrete ring beams, tie beams, posts and seats that carry the drawn roof steel of a new Run to its columns.

The roof drafts size the purlins and rafters. This module takes the point loads of the same drafts and designs what
stood below them without a size: the ring beam on every column line under the roof, a steel tie beam and post under
each ridge node, the posts under a steel ridge beam, the masonry of a gable end and the fixings. Column heads stop at
the ring beam. Everything is rebuilt from the frozen roof and the columns, so no house name or fixed result is stored.
Lengths are millimetres and forces kN unless a name says otherwise.
"""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.calculators.civil_v2.column_design import HEAD_DROP_MM
from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG
from app.services.calculators.civil_v2.rc_detailing import hook_development_mm, hook_extension_m
from app.services.calculators.province_basis import reference_wind_kpa
from app.services.calculators.roof_draft_design import (
    ROOF_ACTION_CASES, STEEL_E_MPA, RoofTransferError, _capacity, basis_site, draft_load_trace, draft_load_transfer, roof_wind,
)

Row = dict[str, Any]
Point2 = tuple[float, float]
SCHEMA = "scaffold.roof_structure/1"
KEY = "roof_structure_v2"
STATUS = "PRELIMINARY_ENGINEER_VERIFY"
FY, FU, BOLT_FU, WELD_FU = 245.0, 400.0, 400.0, 480.0
PACKER = 5.0  # Grout or shim between the concrete and the steel seat.
GABLE_WALL_M, GABLE_WIND = 0.15, 0.60
RING_WIDTHS, RING_DEPTHS = (150, 200), (300, 350, 400, 450, 500, 550, 600)
SLIM_WIDTHS, SLIM_DEPTHS = (150, 200, 250, 300), (200, 250)  # Only for a beam that people walk under.
LINK, LINK_STEPS = 6, (150, 125, 100, 75)
DEFLECTION = 360.0
LAPPED = 450.0
CASES: dict[str, dict[str, float]] = {
    "1.4D+1.7Lr": {"dead_kn": 1.4, "roof_live_kn": 1.7},
    "1.05D+1.275Lr+1.6W": {"dead_kn": 1.05, "roof_live_kn": 1.275, "wind_down_kn": 1.6},
    "0.9D-1.6W": {"light_dead_kn": 0.9, "wind_uplift_kn": -1.6},
}
SERVICE = {"dead_kn": 1.0, "roof_live_kn": 1.0}
# name: depth, flange, web, flange thickness, area mm2, Ix mm4, Sx mm3, ry mm, kg/m. TIS 1227 hot rolled H.
H_SECTIONS: dict[str, tuple[float, ...]] = {
    "H100x50x5x7": (100, 50, 5, 7, 1185, 1.87e6, 37.5e3, 11.2, 9.3),
    "H150x75x5x7": (150, 75, 5, 7, 1785, 6.66e6, 88.8e3, 16.6, 14.0),
    "H175x90x5x8": (175, 90, 5, 8, 2304, 1.21e7, 138e3, 20.6, 18.1),
    "H200x100x5.5x8": (200, 100, 5.5, 8, 2716, 1.84e7, 184e3, 22.2, 21.3),
    "H250x125x6x9": (250, 125, 6, 9, 3766, 4.05e7, 324e3, 27.9, 29.6),
    "H300x150x6.5x9": (300, 150, 6.5, 9, 4678, 7.21e7, 481e3, 32.9, 36.7),
}
TUBES = ((75.0, 3.2), (100.0, 3.2), (100.0, 4.5), (125.0, 4.5))
BASIS = {
    "loads": "Point loads of the drawn rafters, the same as the roof load transfer. Self weight and gable masonry added",
    "factors": "Ministerial Regulation B.E. 2566 clause 7: 1.4D+1.7L, 0.75(1.4D+1.7L)+1.6W and 0.9D+1.6W",
    "concrete": "ACI 318-19 chapters 9, 22 and 25. Simple spans, 0.35 Ig, L/360",
    "steel": "AISC 360-16 E3, F2, G2 and J3, Fy 245 MPa ASSUMED. Light channels by AISI S100",
    "anchors": "ACI 318-19 17.6 and 17.7 for cast-in M12 and M16, cracked concrete",
    "gable_wall": "Masonry 150 mm at 18 kN/m3 ASSUMED until the wall type is chosen. A lighter wall is safe",
    "status": STATUS,
}


def _sum(actions: Row, factors: Row) -> float:
    return math.fsum(float(actions.get(key, 0.0)) * value for key, value in factors.items())


def _effects(length: float, supports: tuple[float, float], loads: list[tuple[float, float]],
             patches: list[tuple[float, float, float, float]] = ()) -> Row:  # type: ignore[assignment]
    """Two supports in mm, point loads in kN and patches (from, to, kN/m, kN/m). Moments in kNm, ``curve`` in N mm3."""
    points = list(loads)
    for start, stop, first, last in patches:
        steps = max(1, math.ceil((stop - start) / 100))
        size = (stop - start) / steps
        points += [(start + size * (i + 0.5), (first + (last - first) * (i + 0.5) / steps) * size / 1000) for i in range(steps)]
    a, b = supports
    total = math.fsum(p for _, p in points)
    right = math.fsum(p * (x - a) for x, p in points) / (b - a)
    left = total - right
    nodes = 160
    step = length / nodes
    moments, shear = [], 0.0
    for i in range(nodes + 1):
        x = i * step
        moments.append((left * max(0.0, x - a) + right * max(0.0, x - b) - math.fsum(p * (x - q) for q, p in points if q < x)) / 1000)
    marks = sorted({a, b, *(x for x, _ in points)})
    peaks = [(left * max(0.0, x - a) + right * max(0.0, x - b) - math.fsum(p * (x - q) for q, p in points if q < x)) / 1000
             for x in marks]
    for x in marks:
        for side in (x - 0.01, x + 0.01):
            shear = max(shear, abs(left * (side > a) + right * (side > b) - math.fsum(p for q, p in points if q < side)))
    slope = rise = 0.0
    curve = [0.0]
    for first, last in pairwise(moments):
        rise += slope * step + (2 * first + last) * 1e6 * step * step / 6
        slope += (first + last) * 1e6 * step / 2
        curve.append(rise)

    def at(x: float) -> float:
        i = min(nodes - 1, int(x / step))
        return curve[i] + (curve[i + 1] - curve[i]) * (x / step - i)

    tilt = (at(b) - at(a)) / (b - a)
    sag = max(abs(curve[i] - at(a) - tilt * (i * step - a)) for i in range(nodes + 1) if a <= i * step <= b)
    return {"up": max(0.0, *moments, *peaks), "down": -min(0.0, *moments, *peaks), "shear": shear, "curve": sag,
            "left": left, "right": right}


def _ring_design(clear: float, half: float, points: list[Row], patches: list[Row], material: Row, cover: float,
                 deepest: float, wanted: float | None = None, least: float = 0.0) -> Row:
    """Smallest ring beam. Equal bars above and below carry gravity, uplift and the ends.

    With a wanted depth, over an open room, every passing size counts: the least concrete within that depth, or
    the shallowest beam when none is that shallow.
    """
    fc, fy, fy_link = (float(material[k]) for k in ("fc_mpa", "fy_main_mpa", "fy_tie_mpa"))
    unit = float(material["concrete_unit_weight_kn_m3"])
    last: Row = {}
    widths, depths = (RING_WIDTHS, RING_DEPTHS) if wanted is None else (SLIM_WIDTHS, (*SLIM_DEPTHS, *RING_DEPTHS))
    options = [(b, h, dia, n) for b in widths for h in depths if least <= h <= deepest + 0.5 for dia in (12, 16) for n in (2, 3)]
    passing = []
    for b, h, dia, count in options:
        if b - 2 * (cover + LINK) < count * dia + (count - 1) * max(25, dia):
            continue
        d = h - cover - LINK - dia / 2
        steel = count * math.pi * dia**2 / 4
        if steel < max(0.25 * math.sqrt(fc), 1.4) * b * d / fy:
            continue
        a = steel * fy / (0.85 * fc * b)
        if 0.003 * (d / (a / 0.85) - 1) < 0.004:
            continue
        strong = 0.9 * steel * fy * (d - a / 2) / 1e6
        own = unit * b * h / 1e6
        rows = {}
        for name, factors in {**CASES, "service": SERVICE}.items():
            weight = factors.get("dead_kn", factors.get("light_dead_kn", 0.0))
            loads = [(min(clear, max(0.0, p["at_mm"] - half)), _sum(p["actions_kn"], factors)) for p in points]
            strips = [(0.0, clear, weight * own, weight * own)]
            strips += [(max(0.0, w["from_mm"] - half), min(clear, w["to_mm"] - half), weight * w["kn_m"][0], weight * w["kn_m"][1])
                       for w in patches]
            rows[name] = _effects(clear, (0.0, clear), loads, strips)
        service = rows.pop("service")
        moment = max(max(r["up"], r["down"]) for r in rows.values())
        lift = max(r["down"] for r in rows.values())
        shear = max(r["shear"] for r in rows.values())
        concrete = 0.17 * math.sqrt(fc) * b * d / 1000
        pitch, resist = LINK_STEPS[-1], 0.0
        for pitch in LINK_STEPS:
            if pitch > d / 2:
                continue
            resist = 0.75 * (concrete + 2 * math.pi * LINK**2 / 4 * fy_link * d / pitch / 1000)
            if resist >= shear:
                break
        sag = service["curve"] / (4700 * math.sqrt(fc) * 0.35 * b * h**3 / 12)
        limit = clear / DEFLECTION
        use = max(moment / strong, shear / resist if resist else 9.0, sag / limit)
        last = {"width_mm": b, "depth_mm": h, "bar_mm": dia, "bars_each_face": count, "link_mm": LINK, "link_pitch_mm": pitch,
                "callout": f"บน {count}-DB{dia} ล่าง {count}-DB{dia} RB{LINK}@{pitch}", "cover_mm": cover,
                "moment_kn_m": round(moment, 3), "uplift_moment_kn_m": round(lift, 3), "moment_capacity_kn_m": round(strong, 3),
                "shear_kn": round(shear, 3), "shear_capacity_kn": round(resist, 3), "deflection_mm": round(sag, 2),
                "deflection_limit_mm": round(limit, 2), "self_kn_m": round(own, 4), "ratio": round(use, 3), "passed": use <= 1}
        if use <= 1 and wanted is None:
            return last
        if use <= 1:
            passing.append(last)
    if wanted is None or not passing:
        return last
    slim = [row for row in passing if row["depth_mm"] <= wanted + 0.5]

    def steel_mm2(row: Row) -> float:
        return float(row["bars_each_face"] * row["bar_mm"] ** 2)

    return min(slim, key=lambda r: (r["width_mm"] * r["depth_mm"], r["width_mm"], steel_mm2(r))) if slim else min(
        passing, key=lambda r: (r["depth_mm"], r["width_mm"], steel_mm2(r)))


def _open_rooms(geometry: Row, floor: Row, lines: dict[str, LineString], rule: Row) -> dict[str, Row]:
    """The height wanted under each ring beam that crosses an open room of the last storey away from its walls."""
    walls = unary_union([LineString([(1000 * float(w[f"{e}_x_m"]), 1000 * float(w[f"{e}_y_m"])) for e in ("start", "end")]).buffer(
        500 * float(w.get("thickness_m") or 0.15) + 35) for w in geometry.get("walls") or [] if str(w.get("floor_id")) == str(floor["id"])])
    found: dict[str, Row] = {}
    for room in geometry.get("rooms") or []:
        if str(room.get("floor_id")) != str(floor["id"]) or room.get("room_type") in rule["skip_room_types"]:
            continue
        ring = [(1000 * float(v["x_m"]), 1000 * float(v["y_m"])) for v in sorted(
            (v for v in geometry.get("boundaries") or [] if v["room_id"] == room["id"]), key=lambda v: int(v["vertex_order"]))]
        if len(ring) < 3:
            continue
        target = float(rule["bedroom_target_m" if "bedroom" in str(room.get("room_type")) else "target_m"])
        for code, line in lines.items():
            if line.difference(walls).intersection(Polygon(ring)).length > 300:
                row = found.setdefault(code, {"target_m": target, "room_ids": []})
                row["target_m"] = max(row["target_m"], target)
                row["room_ids"].append(str(room["id"]))
    return found


def _h_design(length: float, points: list[tuple[float, Row]]) -> Row:
    """Hot rolled tie beam, held sideways at its ends and under each post."""
    marks = sorted({0.0, length, *(x for x, _ in points)})
    free = max(b - a for a, b in pairwise(marks))
    last: Row = {}
    for name, (d, bf, tw, tf, _, ix, sx, _, mass) in H_SECTIONS.items():
        own = mass * 9.80665e-3
        rows = {}
        for case, factors in {**CASES, "service": SERVICE}.items():
            weight = factors.get("dead_kn", factors.get("light_dead_kn", 0.0)) * own
            rows[case] = _effects(length, (0.0, length), [(x, _sum(p, factors)) for x, p in points], [(0.0, length, weight, weight)])
        service = rows.pop("service")
        moment, shear = max(max(r["up"], r["down"]) for r in rows.values()), max(r["shear"] for r in rows.values())
        # F2 with the radius of the user note. Cb is taken as one, which is safe for a load at midspan.
        rts = bf / math.sqrt(12 * (1 + (d - 2 * tf) * tw / (6 * bf * tf)))
        critical = math.pi**2 * STEEL_E_MPA / (free / rts) ** 2
        strong = 0.9 * min(FY, critical if critical < 0.7 * FY else FY - 0.3 * FY * 0.7 * FY / critical) * sx / 1e6
        cut = 0.9 * 0.6 * FY * d * tw / 1000
        sag, limit = service["curve"] / (STEEL_E_MPA * ix), length / DEFLECTION
        use = max(moment / strong, shear / cut, sag / limit)
        last = {"section": name, "depth_mm": d, "width_mm": bf, "mass_kg_m": mass, "unbraced_mm": round(free),
                "moment_kn_m": round(moment, 3), "moment_capacity_kn_m": round(strong, 3), "shear_kn": round(shear, 3),
                "shear_capacity_kn": round(cut, 3), "deflection_mm": round(sag, 2), "deflection_limit_mm": round(limit, 2),
                "ratio": round(use, 3), "passed": use <= 1}
        if use <= 1:
            break
    return last


def _post_design(height: float, actions: Row) -> Row:
    """Pin-ended square tube under the largest push and pull."""
    push = max(_sum(actions, f) for f in CASES.values())
    pull = max(0.0, -min(_sum(actions, f) for f in CASES.values()))
    last: Row = {}
    for side, wall in TUBES:
        inner = side - 2 * wall
        area, second = side**2 - inner**2, (side**4 - inner**4) / 12
        slender = height / math.sqrt(second / area)
        elastic = math.pi**2 * STEEL_E_MPA / slender**2
        stress = 0.658 ** (FY / elastic) * FY if FY / elastic <= 2.25 else 0.877 * elastic
        strong = 0.9 * stress * area / 1000
        use = max(push / strong, pull / (0.9 * FY * area / 1000), slender / 200)
        last = {"section": f"SHS{side:.0f}x{side:.0f}x{wall:g}", "side_mm": side, "wall_mm": wall, "mass_kg_m": round(area * 7.85e-3, 3),
                "push_kn": round(push, 3), "pull_kn": round(pull, 3), "capacity_kn": round(strong, 3),
                "slenderness": round(slender, 1), "ratio": round(use, 3), "passed": use <= 1}
        if use <= 1:
            break
    return last


def _channel_check(row: Row, member: Row) -> Row:
    """One rafter, hip, valley or ridge under its own point loads. Each part between two supports is a simple span."""
    item, plies = PURLIN_CATALOG[member["section"]], int(member["plies"])
    marks = sorted(row["supports_mm"])
    cos = float(row["length_mm"]) / float(member["length_mm"])
    parts = [(0.0, float(row["length_mm"]), marks[0], marks[1])] if len(marks) == 2 else [(a, b, a, b) for a, b in pairwise(marks)]
    use = sag = limit = moment = 0.0
    for start, stop, a, b in parts:
        inside = [(min(stop, max(start, x)) - start, p) for x, p in row["loads"]
                  if start - 1e-6 <= x < stop or (x >= stop and stop == float(row["length_mm"]))]
        spots = sorted({0.0, stop - start, *(x for x, _ in inside)})
        brace = max(q - p for p, q in pairwise(spots)) / cos
        gravity, lift, cut = _capacity(member["section"], max(300.0, round(brace, 1)), FY, FU)
        for factors in CASES.values():
            e = _effects(stop - start, (a - start, b - start), [(x, _sum(p, factors)) for x, p in inside])
            bend = max(e["up"], e["down"]) / (plies * min(gravity, lift))
            use, moment = max(use, math.hypot(bend, e["shear"] / (plies * cut))), max(moment, e["up"], e["down"])
        e = _effects(stop - start, (a - start, b - start), [(x, _sum(p, SERVICE)) for x, p in inside])
        move = e["curve"] / (STEEL_E_MPA * plies * item.ix_mm4) / cos**2
        if not limit or move / ((b - a) / cos / 180) > sag / limit:
            sag, limit = move, (b - a) / cos / 180
    ratio = max(use, sag / limit)
    return {"id": member["id"], "role": member["role"], "section": member["section"], "plies": plies,
            "spans_mm": [round((b - a) / cos) for a, b in pairwise(marks)], "moment_kn_m": round(moment, 3),
            "utilization": round(use, 3), "deflection_mm": round(sag, 2), "deflection_limit_mm": round(limit, 2),
            "ratio": round(ratio, 3), "passed": ratio <= 1}


def _anchors(count: int, dia: int, embed: float, edge: float, fc: float) -> tuple[float, float]:
    """Tension and shear of a group of cast-in hooked bolts in kN. ACI 318-19 17.6 and 17.7.

    From 450 mm the bolts lap the four column bars, which then take the place of the concrete cone (17.5.2.1).
    """
    area = 0.78 * math.pi * dia**2 / 4
    steel = 0.75 * count * area * BOLT_FU / 1000
    single = 10 * math.sqrt(fc) * embed**1.5 / 1000
    # The cone of the group is cut by both faces of the beam.
    cone = min(1.0, 2 * edge / (3 * embed)) * min(1.0, 0.7 + 0.3 * edge / (1.5 * embed))
    breakout = 0.70 * single * cone
    pull = 0.70 * count * 0.9 * fc * 4 * dia * dia / 1000
    shear = 0.65 * count * 0.6 * area * BOLT_FU / 1000
    side = 0.70 * 0.6 * (embed / dia) ** 0.2 * math.sqrt(dia) * math.sqrt(fc) * edge**1.5 / 1000
    if embed >= LAPPED:
        breakout = 0.75 * 4 * math.pi * 12**2 / 4 * 390 / 1000
    return min(steel, breakout, pull), min(shear, side * max(1, count / 2))


def _ends(columns: dict[str, Row]) -> list[tuple[str, str]]:
    pairs = []
    for along, across in (("x_mm", "y_mm"), ("y_mm", "x_mm")):
        rows: dict[float, list[Row]] = {}
        for column in columns.values():
            rows.setdefault(round(column[across], 1), []).append(column)
        for row in rows.values():
            order = [str(c["id"]) for c in sorted(row, key=lambda c: c[along])]
            pairs += list(pairwise(order))
    return pairs


def _traces(geometry: Row, frame: Row | None, gravity: Row | None) -> list[tuple[Row, Row, Row]]:
    """Each roof plane with its members and its point loads. ``light_dead_kn`` leaves out the provisional equipment."""
    from app.services.calculators.hip_load_transfer import hip_load_transfer

    planes = geometry["ancillary_geometry"]["roof_planes"]
    light = {**gravity, "permanent_equipment": 0.0} if gravity else None

    def merge(full: Row, less: Row) -> Row:
        for key in ("beam_points", "steel_points", "face_points"):
            for one, two in zip(full.get(key, []), less.get(key, []), strict=True):
                one["actions_kn"] = {**one["actions_kn"], "light_dead_kn": two["actions_kn"]["dead_kn"]}
        for key in ("carriers", "rafters"):
            for name, row in full.get(key, {}).items():
                row["loads"] = [(x, {**p, "light_dead_kn": q["dead_kn"]})
                                for (x, p), (_, q) in zip(row["loads"], less[key][name]["loads"], strict=True)]
        return full

    if frame is not None:
        plane, = planes
        solved = plane["properties"]["solved_geometry"]
        wind = roof_wind(basis_site(frame["basis"]), solved)

        def replay(policy: Row | None, local: bool = False) -> tuple[Row, Row]:
            trace: Row = {}
            return trace, hip_load_transfer(solved, frame["members"], frame["upper_grid_mm"], policy or {}, ridge_on_beams=True,
                                            trace=trace, wind=wind, member_wind=local)

        (full, result), (less, other) = replay(gravity), replay(light)
        if wind:
            # Rafters and their seats see the local wind. Hips, ridges and concrete see the wind of the main members.
            own, own_light = replay(gravity, True)[0], replay(light, True)[0]
            full["rafters"], less["rafters"] = own["rafters"], own_light["rafters"]
            full["seat_points"] = merge({"beam_points": own["beam_points"]}, {"beam_points": own_light["beam_points"]})["beam_points"]
        nodes = [{**n, "actions_kn": {**n["actions_kn"], "light_dead_kn": m["actions_kn"]["dead_kn"]}}
                 for n, m in zip(result["node_posts"], other["node_posts"], strict=True)]
        return [(plane, {"members": frame["members"]}, {**merge(full, less), "nodes": nodes})]
    rows = []
    for plane in planes:
        design = (plane.get("properties") or {}).get("draft_design")
        if design:
            trace = merge(draft_load_trace(plane, gravity), draft_load_trace(plane, light))
            if basis_site(design["basis"]) and plane["properties"]["solved_geometry"]["roof_family"] == "gable":
                own = merge(draft_load_trace(plane, gravity, member_wind=True), draft_load_trace(plane, light, member_wind=True))
                trace["seat_points"] = own["beam_points"]
            moved, spared = draft_load_transfer(plane, gravity), draft_load_transfer(plane, light)
            if moved and spared:
                spare = {r["column_id"]: r["actions_kn"]["dead_kn"] for r in spared["column_reactions"]}
                trace["columns"] = [{**r, "actions_kn": {**r["actions_kn"], "light_dead_kn": spare[r["column_id"]]}}
                                    for r in moved["column_reactions"]]
            rows.append((plane, design, trace))
    return rows


def _surface(plane: Row, spot: Point2) -> float | None:
    """Roof level in mm at one plan point."""
    best = None
    for face in plane["properties"]["solved_geometry"]["faces"]:
        points = [[float(v) for v in p] for p in face["vertices_mm"]]
        if Polygon([p[:2] for p in points]).buffer(1.0).covers(Point(spot)):
            fall = face["fall_direction_xy"]
            slope = math.tan(math.radians(float(plane["properties"]["solved_geometry"]["inputs"]["slope_deg"])))
            x, y, z = points[0]
            level = z - ((spot[0] - x) * float(fall[0]) + (spot[1] - y) * float(fall[1])) * slope
            best = level if best is None else min(best, level)
    return best


def _gable_patch(plane: Row, start: Point2, end: Point2, head: float) -> Row | None:
    """Masonry between the wall head and the roof along a beam under a gable end, or None away from it."""
    solved = plane["properties"]["solved_geometry"]
    if solved["roof_family"] != "gable":
        return None
    corners = [p[:2] for p in solved["inputs"].get("footprint_mm") or []]
    ridge, = solved["ridges"]
    line = LineString([start, end])
    along = [(b[0] - a[0], b[1] - a[1]) for a, b in ((ridge[0], ridge[1]), (start, end))]
    if abs(along[0][0] * along[1][0] + along[0][1] * along[1][1]) > 1 or not any(
            LineString([a, b]).distance(line) < 100 and LineString([a, b]).buffer(100).covers(line)
            for a, b in zip(corners, corners[1:] + corners[:1])):
        return None
    peak = line.project(Point(ridge[0][:2])) if line.distance(Point(LineString([ridge[0][:2], ridge[1][:2]]).intersection(
        line.buffer(1)).centroid)) < 2 else None
    marks = [0.0, *([peak] if peak and 1 < peak < line.length - 1 else []), line.length]
    heights = []
    for mark in marks:
        spot = line.interpolate(mark)
        level = _surface(plane, (spot.x, spot.y))
        heights.append(max(0.0, (level or head) - head))
    return {"marks_mm": [round(m, 1) for m in marks], "heights_mm": [round(h, 1) for h in heights]}


def _head(column: Row) -> Polygon:
    return box(column["x_mm"] - column["width_mm"] / 2, column["y_mm"] - column["depth_mm"] / 2,
               column["x_mm"] + column["width_mm"] / 2, column["y_mm"] + column["depth_mm"] / 2)


def plan_roof_structure(geometry: Row, frame: Row | None, gravity: Row | None, profile: Row) -> Row | None:
    """Design the structure under the roof of one Run. A roof without a drafted frame returns None."""
    from app.services.calculators.roof_support_register import _Bar, _cross, layer_of, top_columns

    traces = _traces(geometry, frame, gravity)
    if not traces:
        return None
    # The site frozen with the roof design, so a later drawing of the same Run finds the same wall wind.
    bases = [frame["basis"]] if frame is not None else [design["basis"] for _, design, _ in traces]
    wind = reference_wind_kpa(next((site for site in map(basis_site, bases) if site), None), GABLE_WIND)
    material, cover = profile["materials"], float(profile["covers_mm"]["beam_column"])
    fc = float(material["fc_mpa"])
    columns = {c["id"]: c for c in top_columns(geometry)}
    top_floor = max(geometry["floors"], key=lambda f: int(f["floor_number"]))
    base = 1000 * float(top_floor["level_z_m"])
    main = [row for row in traces if any(layer_of(m["role"]) == "rafter" and "canopy" not in m["role"] for m in row[1]["members"])]
    cover_area = [Polygon([p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]) for plane, _, _ in main]
    bars = [(plane, _Bar(m, float(PURLIN_CATALOG[m["section"]].depth_mm), "")) for plane, design, _ in traces
            for m in design["members"]]
    main_ids = {id(plane) for plane, _, _ in main}

    # One ring beam between each two neighbouring columns under the main roof, with or without a floor beam below it.
    storey = [b for b in geometry["ancillary_geometry"].get("beams_v2") or [] if int(b["floor_number"]) == int(top_floor["floor_number"])]
    below = {frozenset(str(v) for v in b.get("storey_column_ids") or []): (i, b) for i, b in enumerate(storey, 1)}
    rings: list[Row] = []
    extra = len(storey)
    for pair in _ends(columns):
        one, two = (columns[key] for key in pair)
        start, end = (one["x_mm"], one["y_mm"]), (two["x_mm"], two["y_mm"])
        middle = Point((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        if not any(area.buffer(60).contains(middle) for area in cover_area):
            continue
        found = below.get(frozenset(pair))
        if found is None:
            extra += 1
        number, beam = found or (extra, {})
        side = "width_mm" if abs(end[0] - start[0]) > abs(end[1] - start[1]) else "depth_mm"
        rings.append({"code": f"RB-{number:02d}", "beam_id": str(beam["id"]) if beam else None,
                      "floor_beam": str(beam["beam_code"]) if beam else None, "column_ids": list(pair),
                      "columns": [one["code"], two["code"]], "start_mm": start, "end_mm": end,
                      "length_mm": math.dist(start, end), "half_mm": (one[side] + two[side]) / 4, "points": [], "walls": [],
                      # The bars hook inside the narrower column, not inside the mean of two different ones.
                      **({"least_side_mm": min(one[side], two[side])} if one[side] != two[side] else {})})
    rings.sort(key=lambda r: r["code"])
    if not rings:
        return None
    lines = {r["code"]: LineString([r["start_mm"], r["end_mm"]]) for r in rings}

    # The rafters set the level of the beam, so they rest on it without a stub.
    levels = []
    for plane, bar in bars:
        if id(plane) not in main_ids or layer_of(bar.role) != "rafter":
            continue
        for line in lines.values():
            spot = _cross(bar.line, line)
            if spot is not None:
                levels.append(min(bar.under(p) for p in bar.around(spot, RING_WIDTHS[0] / 2)))
    eave = min(float(plane["properties"]["solved_geometry"]["eave_elevation_mm"]) for plane, _, _ in main)
    # A hip or valley also lies over the corners of a column head, a little lower than over its middle.
    for plane, bar in bars:
        if id(plane) not in main_ids or bar.role not in {"hip", "valley"}:
            continue
        for column in columns.values():
            half = PURLIN_CATALOG[bar.row["section"]].flange_mm * int(bar.row["plies"]) / 2
            over = bar.line.buffer(half, cap_style="flat").intersection(_head(column))
            if over.area > 1:
                levels.append(min(bar.under((x, y)) for x, y in over.exterior.coords))
    # Only the seats beside the eave count. A rafter high above an inner beam reaches the ridge, not that beam.
    seats = [z for z in levels if z <= eave + 300]
    ring_top = math.floor(min(seats) - PACKER) if seats else eave
    for ring in rings:
        ring["top_mm"] = float(ring_top)

    def headroom(shape: Any, own: set[str]) -> float:
        """Lowest steel or roof face above one plan shape."""
        cuts = [(bar, bar.line.intersection(shape)) for _, bar in bars if bar.id not in own]
        found = [min(bar.under((x, y)) for x, y in cut.coords) for bar, cut in cuts if cut.geom_type == "LineString" and not cut.is_empty]
        spots = [(x, y) for x, y in shape.exterior.coords]
        found += [z - 5 for plane, _, _ in traces for z in (_surface(plane, p) for p in spots) if z is not None]
        return min(found, default=math.inf)

    # A canopy frames into the faces of columns and beams, so the concrete has to reach the top of that steel.
    tops = {key: float(ring_top) for ring in rings for key in ring["column_ids"]}
    faces: list[Row] = []
    for plane, bar in bars:
        if "canopy" not in bar.role or layer_of(bar.role) == "purlin":
            continue
        for key, column in columns.items():
            head = _head(column)
            for spot in bar.ends:
                if head.distance(Point(spot)) <= 5 and not head.contains(Point(spot)):
                    limit = headroom(head, {bar.id})
                    tops[key] = max(tops.get(key, 0.0), math.floor(min(bar.over(spot), limit - PACKER)))
                    faces.append({"member": bar.id, "role": bar.role, "column": key, "under_mm": bar.under(spot), "over_mm": bar.over(spot)})
        if "ledger" in bar.role:
            for ring in rings:
                line = lines[ring["code"]]
                if line.distance(bar.line) <= RING_WIDTHS[0] / 2 + 30 and line.length > bar.line.length:
                    limit = headroom(line.buffer(RING_WIDTHS[0] / 2, cap_style="flat"), {bar.id})
                    ring["top_mm"] = max(ring["top_mm"], math.floor(min(bar.over(bar.ends[0]), limit - PACKER)))
                    ring["ledger"] = bar.id

    # A column that grew for a hook can reach under the next rafter. Its head stops below that steel, inside the ring beam.
    for plane, bar in bars:
        if id(plane) not in main_ids or layer_of(bar.role) != "rafter":
            continue
        half = PURLIN_CATALOG[bar.row["section"]].flange_mm * int(bar.row["plies"]) / 2
        for key in tops:
            over = bar.line.buffer(half, cap_style="flat").intersection(_head(columns[key]))
            if over.area > 1:
                under = min(bar.under((x, y)) for x, y in over.exterior.coords)
                if 1 < tops[key] - under <= HEAD_DROP_MM:
                    tops[key] = float(math.floor(under - PACKER))

    # Loads on the ring beams.
    def onto(spot: Point2, source: str, actions: Row, only: str | None = None) -> str | None:
        near = [r for r in rings if (only is None or r["code"] == only) and lines[r["code"]].distance(Point(spot)) <= 80]
        if not near:
            return None
        ring = min(near, key=lambda r: (lines[r["code"]].distance(Point(spot)), r["code"]))
        ring["points"].append({"source": source, "at_mm": round(float(lines[ring["code"]].project(Point(spot))), 1),
                               "actions_kn": {k: round(float(v), 6) for k, v in actions.items()}})
        return str(ring["code"])

    gaps: list[str] = []
    seat_rows: list[Row] = []
    for _, _, trace in traces:
        for point in [*trace.get("beam_points", []), *trace.get("face_points", [])]:
            code = onto(point["at_mm"], point["source"], point["actions_kn"])
            if code is None:
                gaps.append(f"{point['source']} has no ring beam under it")
        seat_rows += trace["seat_points"] if "seat_points" in trace else trace.get("beam_points", [])
    heads = {str(w["id"]): base + 1000 * float(w["height_m"]) for w in geometry.get("walls") or []
             if str(w.get("floor_id")) == str(top_floor["id"]) and w.get("height_m") is not None}
    head = max(heads.values(), default=float(ring_top))
    gables = []
    for ring in rings:
        for plane, _, _ in main:
            # The beam carries the masonry from its own top. The wall below the wall head is billed already.
            patch = _gable_patch(plane, ring["start_mm"], ring["end_mm"], min(head, ring["top_mm"]))
            if patch and max(patch["heights_mm"]) > 600:
                weight = GABLE_WALL_M * float(material["masonry_unit_weight_kn_m3"])
                for (a, b), (h, k) in zip(pairwise(patch["marks_mm"]), pairwise(patch["heights_mm"])):
                    ring["walls"].append({"from_mm": a, "to_mm": b, "kn_m": [round(weight * h / 1000, 4), round(weight * k / 1000, 4)]})
                gables.append({"ring": ring["code"], "base_mm": min(head, ring["top_mm"]), "wall_head_mm": head, **patch})

    # Ridge nodes: a post on the ring beam below it, or on a steel tie beam across the shorter clear way.
    posts: list[Row] = []
    ties: list[Row] = []
    for plane, design, trace in traces:
        held = {bar.id: bar for owner, bar in bars if owner is plane}
        for node in trace.get("nodes", []):
            spot = (float(node["x_mm"]), float(node["y_mm"]))
            under = min(held[key].under(spot) for key in node["source_member_ids"])
            post = {"code": node["id"], "x_mm": spot[0], "y_mm": spot[1], "top_mm": round(under - PACKER, 1),
                    "members": node["source_member_ids"], "actions_kn": node["actions_kn"], "kind": "ridge"}
            code = onto(spot, node["id"], node["actions_kn"])
            if code is None:
                ways = []
                for across in (0, 1):
                    hits = []
                    for ring in rings:
                        a, b = ring["start_mm"], ring["end_mm"]
                        if abs(a[across] - b[across]) < 1 and min(a[1 - across], b[1 - across]) < spot[1 - across] < max(a[1 - across], b[1 - across]):
                            hits.append((a[across], ring["code"]))
                    left = max((h for h in hits if h[0] < spot[across]), default=None)
                    right = min((h for h in hits if h[0] > spot[across]), default=None)
                    if left and right:
                        ways.append((right[0] - left[0], across, left, right))
                if not ways:
                    gaps.append(f"{node['id']} has no pair of ring beams for a tie beam")
                    posts.append({**post, "on": None, "bottom_mm": float(ring_top), "design": None})
                    continue
                span, across, left, right = min(ways)
                design_row = _h_design(span, [(spot[across] - left[0], node["actions_kn"])])
                ends: list[Point2] = [(v, spot[1]) if across == 0 else (spot[0], v) for v in (left[0], right[0])]
                tie = {"code": f"TB-{len(ties) + 1:02d}", "post": node["id"], "start_mm": ends[0], "end_mm": ends[1], "length_mm": span,
                       "rings": [left[1], right[1]], "top_mm": float(ring_top), "design": design_row}
                share = (spot[across] - left[0]) / span
                own = design_row["mass_kg_m"] * span * 9.80665e-6 / 2
                for (at, name), part in ((left, 1 - share), (right, share)):
                    actions = {k: v * part for k, v in node["actions_kn"].items()}
                    for key in ("dead_kn", "light_dead_kn"):
                        actions[key] += own
                    onto(ends[0] if name == left[1] else ends[1], tie["code"], actions, only=name)
                ties.append(tie)
                code = tie["code"]
            bottom = float(ring_top) if code.startswith("TB") else next(r["top_mm"] for r in rings if r["code"] == code)
            posts.append({**post, "on": code, "bottom_mm": bottom, "design": _post_design(post["top_mm"] - bottom, node["actions_kn"])})
        # The steel beam beside a gable ridge stands on posts over the inner columns.
        for stand in design.get("posts") or []:
            foot = next((c for c in columns.values() if math.dist((c["x_mm"], c["y_mm"]), (stand["x_mm"], stand["y_mm"])) <= 1), None)
            beam = next(m for m in design["members"] if m["role"] == "ridge_side_beam")
            pressed = next((r for r in trace.get("columns", []) if r["column_id"] == stand["column_id"]), None)
            if foot is None or pressed is None:
                gaps.append(f"{beam['id']} has a post without a column")
                continue
            bottom, top = tops.get(foot["id"], float(ring_top)), float(stand["top_mm"]) - PACKER
            posts.append({"code": f"SP-{len(posts) + 1:02d}", "x_mm": foot["x_mm"], "y_mm": foot["y_mm"], "top_mm": round(top, 1),
                          "members": [beam["id"]], "actions_kn": pressed["actions_kn"], "kind": "column", "on": foot["code"],
                          "column_id": foot["id"], "bottom_mm": bottom, "design": _post_design(top - bottom, pressed["actions_kn"])})

    # Beam sizes, limited by the openings below them.
    openings = _heads(geometry, top_floor, lines)
    rule = (profile.get("framing_policy") or {}).get("beam_headroom")
    rooms = _open_rooms(geometry, top_floor, lines, rule) if rule else {}
    dead: dict[str, float] = {key: 0.0 for key in columns}
    for ring in rings:
        clear = ring["length_mm"] - 2 * ring["half_mm"]
        room = ring["top_mm"] - max([base + 2000.0, *(h for code, h in openings if code == ring["code"])])
        over = rooms.get(ring["code"])
        wanted = ring["top_mm"] - base - 1000 * (float(rule["lining_m"]) + over["target_m"]) if over and rule else None
        # The side plate of a tie beam is 200 mm high and needs concrete above and below it.
        framed = any(ring["code"] in tie["rings"] for tie in ties)
        design_row = _ring_design(clear, ring["half_mm"], ring["points"], ring["walls"], material, cover, room, wanted,
                                  SLIM_DEPTHS[1] if framed else 0.0)
        if over and rule:
            clear_m = (ring["top_mm"] - base - design_row.get("depth_mm", RING_DEPTHS[0])) / 1000 - float(rule["lining_m"])
            ring["headroom"] = {**over, "clear_m": round(clear_m, 4), "target_met": clear_m >= over["target_m"] - 1e-9,
                                "target_status": rule["status"]}
        ring.update(clear_mm=round(clear, 1), room_mm=round(room, 1), design=design_row,
                    bottom_mm=ring["top_mm"] - (design_row.get("depth_mm") or RING_DEPTHS[0]))
        weights = [(ring["length_mm"] / 2, design_row.get("self_kn_m", 0.0) * clear / 1000)]
        weights += [((w["from_mm"] + w["to_mm"]) / 2 if w["kn_m"][0] == w["kn_m"][1] else
                     w["from_mm"] + (w["to_mm"] - w["from_mm"]) * (w["kn_m"][0] + 2 * w["kn_m"][1]) / (3 * sum(w["kn_m"])),
                     sum(w["kn_m"]) / 2 * (w["to_mm"] - w["from_mm"]) / 1000) for w in ring["walls"]]
        for tie in ties:
            if ring["code"] in tie["rings"]:
                at = next(p["at_mm"] for p in ring["points"] if p["source"] == tie["code"])
                weights.append((at, tie["design"]["mass_kg_m"] * tie["length_mm"] * 9.80665e-6 / 2))
        for at, value in weights:
            share = at / ring["length_mm"]
            dead[ring["column_ids"][0]] += value * (1 - share)
            dead[ring["column_ids"][1]] += value * share
        ring["dead_kn"] = round(math.fsum(v for _, v in weights), 6)
    members = {m["id"]: m for _, design, _ in traces for m in design["members"]}
    checks = [_channel_check(row, members[key]) for _, _, trace in traces for kind in ("carriers", "rafters")
              for key, row in sorted(trace.get(kind, {}).items())]
    result: Row = {
        "schema": SCHEMA, "status": STATUS, "basis": BASIS, "ring_beams": rings, "tie_beams": ties, "posts": posts,
        "gables": [{**g, **_gable_frame(g, wind)} for g in gables], "member_checks": checks,
        "column_tops_m": {key: round(value / 1000, 4) for key, value in sorted(tops.items())},
        "column_dead_kn": {key: round(value, 9) for key, value in sorted(dead.items()) if value},
        "gaps": gaps,
    }
    if wind > GABLE_WIND:
        result["wall_wind_kpa"] = wind
    result["bracing"] = [_bracing(plane, design, result["gables"], wind) for plane, design, _ in main
                         if plane["properties"]["solved_geometry"]["roof_family"] == "gable" and gables]
    result["seats"] = _seats(result, seat_rows, faces, traces, fc)
    result["steel_kg"] = round(math.fsum(t["design"]["mass_kg_m"] * t["length_mm"] / 1000 for t in ties)
                               + math.fsum(p["design"]["mass_kg_m"] * (p["top_mm"] - p["bottom_mm"]) / 1000 for p in posts if p["design"])
                               + math.fsum(s["count"] * s["plate_kg"] for s in result["seats"])
                               + math.fsum(b["steel_kg"] for b in result["bracing"]), 2)
    result["passed"] = not gaps and all(row["design"] and row["design"].get("passed") for row in [*rings, *ties, *posts]) and all(
        row["passed"] for row in [*checks, *result["seats"], *result["gables"], *result["bracing"]])
    return result


def _heads(geometry: Row, floor: Row, lines: dict[str, LineString]) -> list[tuple[str, float]]:
    """Head level of each opening of the last storey and the beam over it."""
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    rows = []
    for opening in geometry.get("openings") or []:
        wall = walls.get(str(opening.get("wall_segment_id")))
        if (wall is None or str(opening.get("floor_id") or wall.get("floor_id")) != str(floor["id"])
                or opening.get("position_along_wall_m") is None or opening.get("height_m") is None):
            continue
        line = LineString([(1000 * float(wall[f"{e}_x_m"]), 1000 * float(wall[f"{e}_y_m"])) for e in ("start", "end")])
        first = 1000 * float(opening["position_along_wall_m"])
        gap = LineString([line.interpolate(first), line.interpolate(first + 1000 * float(opening["width_m"]))])
        half = (RING_WIDTHS[0] + 1000 * float(wall.get("thickness_m") or 0)) / 2
        level = 1000 * (float(floor["level_z_m"]) + float(opening.get("sill_height_m") or 0) + float(opening["height_m"]))
        rows += [(code, level) for code, beam in lines.items()
                 if gap.length and max(beam.distance(Point(p)) for p in _within(gap, beam)) < half
                 and beam.buffer(half, cap_style="flat").intersection(gap).length > min(half, gap.length / 2)]
    return rows


def _within(gap: LineString, beam: LineString) -> list[Point2]:
    """Two points of the opening that show whether it runs along the beam or away from it."""
    ends = [Point(p) for p in gap.coords]
    marks = sorted(beam.project(p) for p in ends)
    return [(p.x, p.y) for p in ends] if marks[1] - marks[0] < 1 else [
        (p.x, p.y) for p in (gap.interpolate(gap.project(beam.interpolate(m))) for m in marks)]


def _gable_frame(gable: Row, wind_kpa: float) -> Row:
    """Stiffener posts and the raked beam that hold the masonry of one gable part against wind."""
    from app.services.calculators.lintel_design import design_post

    marks, heights = gable["marks_mm"], gable["heights_mm"]
    length, high = marks[-1] - marks[0], max(heights)
    bays = max(1, math.ceil(length / 2500))
    space = length / bays
    post = design_post(width_mm=space, beside_mm=space, height_mm=max(high, 600.0), wall_mm=1000 * GABLE_WALL_M, exterior=True,
                       wind_kpa=wind_kpa)
    rake = math.fsum(math.hypot(b - a, k - h) for (a, b), (h, k) in zip(pairwise(marks), pairwise(heights)))
    area = math.fsum((b - a) * (h + k) / 2 for (a, b), (h, k) in zip(pairwise(marks), pairwise(heights))) / 1e6
    mean = area * 1e6 / length
    beam, side = (GABLE_WALL_M, 0.20), (post["section_mm"][0] / 1000, GABLE_WALL_M)
    return {"area_m2": round(area, 3), "post_count": bays + 1, "post_spacing_mm": round(space), "post": post,
            "raked_beam_mm": [round(1000 * v) for v in beam], "raked_beam_bars": "4-DB12 RB6@200", "raked_beam_m": round(rake / 1000, 3),
            "concrete_m3": round(rake / 1000 * beam[0] * beam[1] + (bays + 1) * side[0] * side[1] * mean / 1000, 4),
            "steel_kg": round(4 * rake / 1000 * 0.888 + rake / 200 * 0.6 * 0.222 + (bays + 1) * (4 * (mean / 1000 + 0.6) * 0.888
                              + mean / 150 * 0.4 * 0.222), 2),
            "top_fixing": "M12 one bolt through a cleat at every purlin", "passed": bool(post["passed"])}


def bracing_plan_rods(plane: Row, design: Row) -> list[Row]:
    """Compute exact 2D plan start/end coordinates (mm) for gable X-bracing rods (BR-01..), distinct from RB concrete ring beams (REF46)."""
    solved = (plane.get("properties") or {}).get("solved_geometry") or {}
    if solved.get("roof_family") != "gable":
        return []
    rafters = [m for m in (design.get("members") or ()) if m.get("role") == "rafter" and len(m.get("axis_mm") or ()) >= 2]
    if len(rafters) < 4:
        return []
    # Determine ridge propagation axis (the coordinate that changes across rafters)
    xs = sorted({round(float(m["axis_mm"][0][0]), 1) for m in rafters})
    along_idx = 0 if len(xs) >= 3 else 1
    across_idx = 1 - along_idx

    # Group rafters by slope face (each gable has two slopes meeting at ridge)
    slopes: dict[int, list[tuple[float, tuple[float, float], tuple[float, float]]]] = {0: [], 1: []}
    mid_across = (
        min(float(p[across_idx]) for m in rafters for p in m["axis_mm"])
        + max(float(p[across_idx]) for m in rafters for p in m["axis_mm"])
    ) / 2.0
    for m in rafters:
        a, b = m["axis_mm"][0], m["axis_mm"][1]
        # High end is higher Z (or nearer mid_across if Z missing)
        a_z = float(a[2]) if len(a) > 2 else -abs(float(a[across_idx]) - mid_across)
        b_z = float(b[2]) if len(b) > 2 else -abs(float(b[across_idx]) - mid_across)
        high, low = (a, b) if a_z >= b_z else (b, a)
        slope_key = 0 if float(low[across_idx]) <= mid_across else 1
        station = round(float(high[along_idx]), 1)
        slopes[slope_key].append((station, (float(high[0]), float(high[1])), (float(low[0]), float(low[1]))))

    rods: list[Row] = []
    idx = 1
    plane_lbl = str(plane.get("plane_label") or "R1")
    for slope_key in (0, 1):
        ordered = sorted(slopes[slope_key], key=lambda item: item[0])
        if len(ordered) < 2:
            continue
        slope_len = max(float(m.get("length_mm") or 1000.0) for m in rafters)
        # First end bay spanning >= slope_len / 3
        k_first = next((i for i in range(1, len(ordered)) if ordered[i][0] - ordered[0][0] >= slope_len / 3.0), len(ordered) - 1)
        # Last end bay spanning >= slope_len / 3 from far gable end
        k_last = next(
            (i for i in range(len(ordered) - 2, -1, -1) if ordered[-1][0] - ordered[i][0] >= slope_len / 3.0),
            0,
        )
        bays = [(0, k_first, "ต้นผืน")]
        if k_last > 0 and (k_last, len(ordered) - 1) != (0, k_first):
            bays.append((k_last, len(ordered) - 1, "ท้ายผืน"))
        for i0, i1, end_tag in bays:
            _, h0, l0 = ordered[i0]
            _, h1, l1 = ordered[i1]
            for start_pt, end_pt, diag_tag in ((h0, l1, "สัน→เชิงชาย"), (l0, h1, "เชิงชาย→สัน")):
                code = f"BR-{idx:02d}"
                rods.append({
                    "code": code,
                    "plane": plane_lbl,
                    "bay_end": end_tag,
                    "direction": diag_tag,
                    "spec": "เหล็กกลมค้ำยัน Ø12 (SR24) พร้อมเกลียวเร่ง",
                    "start_mm": [round(start_pt[0], 1), round(start_pt[1], 1)],
                    "end_mm": [round(end_pt[0], 1), round(end_pt[1], 1)],
                })
                idx += 1
    return rods


def _bracing(plane: Row, design: Row, gables: list[Row], wind_kpa: float) -> Row:
    """Crossed rods in the first bays of each slope take the wind on the gable ends to the ring beams."""
    rafters = [m for m in design["members"] if m["role"] == "rafter"]
    stations = sorted({round(float(m["axis_mm"][0][0]), 1) for m in rafters}) or [0.0]
    if len(stations) < 3:
        stations = sorted({round(float(m["axis_mm"][0][1]), 1) for m in rafters})
    slope = max(float(m["length_mm"]) for m in rafters)
    bay = next((s - stations[0] for s in stations if s - stations[0] >= slope / 3), stations[-1] - stations[0])
    rod = math.hypot(bay, slope)
    ends = 2
    area = math.fsum(g["area_m2"] for g in gables) / ends
    # Half of the wind on one gable reaches the roof. Two slopes share it and only the tension rods work.
    force = 1.6 * wind_kpa * area / 2 / 2 * rod / bay
    strong = min(0.9 * 235 * math.pi * 12**2 / 4, 0.75 * 0.75 * 385 * math.pi * 12**2 / 4) / 1000
    rods = bracing_plan_rods(plane, design)
    count = len(rods) or (2 * 2 * ends)
    code_range = f"{rods[0]['code']}–{rods[-1]['code']}" if rods else f"BR-01–BR-{count:02d}"
    return {"plane": str(plane.get("plane_label") or "R"), "code_range": code_range,
            "rod": "เหล็กกลมค้ำยัน Ø12 (SR24) พร้อมเกลียวเร่ง", "count": count,
            "bay_mm": round(bay), "length_mm": round(rod), "tension_kn": round(force, 3), "capacity_kn": round(strong, 3),
            "steel_kg": round(count * rod / 1000 * 0.888, 2), "ratio": round(force / strong, 3), "passed": force <= strong,
            "rods": rods}


def _seats(structure: Row, rafters: list[Row], faces: list[Row], traces: list[tuple[Row, Row, Row]], fc: float) -> list[Row]:
    """Plates, bolts and welds at each kind of support for its largest push and pull."""
    # Each kind of seat starts at its smallest bolts. Bolts that are too weak take the next size, and no depth means a through bolt.
    ring = structure["ring_beams"][0]["design"]
    half = float(ring.get("width_mm") or RING_WIDTHS[0]) / 2
    rows: list[Row] = []

    def add(code: str, name: str, loads: list[Row], count: int, plate: tuple[int, int, int], bolts: tuple[int, int], embed: float,
            weld_mm: float, weld_leg: float, *, side: bool = False, through: bool = False,
            larger: tuple[tuple[tuple[int, int], float], ...] = ()) -> None:
        if not loads or not count:
            return
        push = max(max(_sum(p, f) for f in CASES.values()) for p in loads)
        pull = max(0.0, max(-min(_sum(p, f) for f in CASES.values()) for p in loads))
        number, dia = bolts
        shear = 0.75 * 0.6 * 0.75 * BOLT_FU * 0.78 * math.pi * dia**2 / 4 * number / 1000
        tension = 0.75 * 0.75 * BOLT_FU * math.pi * dia**2 / 4 * number / 1000
        if not through:
            tension, cast = _anchors(number, dia, embed, half, fc)
            shear = min(shear, cast)
        weld = 0.75 * 0.6 * WELD_FU * 0.707 * weld_leg * weld_mm / 1000
        bearing = 0.65 * 0.85 * fc * plate[0] * plate[1] / 1000
        demand = {"push_kn": round(push, 3), "pull_kn": round(pull, 3)}
        if side:
            # The load hangs on the face of the concrete, half a plate away from the bolts.
            lever = 60.0
            pair = max(push, pull) * lever / (0.6 * plate[1])
            ratio = max(max(push, pull) / shear + pair / tension, max(push, pull) / weld)
        else:
            ratio = max(push / bearing, pull / tension, pull / weld)
        rows.append({"code": code, "name": name, "count": count, "plate_mm": list(plate), "bolts": f"{number}-M{dia}",
                     "embed_mm": None if through else embed, "through": through, "weld": f"{weld_leg:g} mm x {weld_mm:.0f} mm", **demand,
                     "tension_capacity_kn": round(tension, 2), "shear_capacity_kn": round(shear, 2), "weld_capacity_kn": round(weld, 2),
                     "bearing_capacity_kn": round(bearing, 2), "plate_kg": round(math.prod(plate) * 7.85e-6, 3),
                     "ratio": round(ratio, 3), "passed": ratio <= 1})
        if ratio > 1 and larger:
            rows.pop()
            add(code, name, loads, count, plate, larger[0][0], larger[0][1], weld_mm, weld_leg, side=side,
                through=not larger[0][1], larger=larger[1:])

    wide = int(2 * half)
    # A plate wider than the thickest rafter leaves room for the bolts beside it.
    across = max((int(m["plies"]) * int(PURLIN_CATALOG[m["section"]].flange_mm) for _, design, _ in traces for m in design["members"]
                  if m["role"] == "rafter"), default=100)
    add("S1", "จันทันบนคาน RB", [p["actions_kn"] for p in rafters], len(rafters),
        (100 if across <= 100 else across + 100, min(wide, 150), 6), (2, 12), 120, 200, 3, larger=(((4, 12), 150), ((4, 16), 150), ((4, 16), 200)))
    carriers = [row for _, _, trace in traces for row in trace.get("carriers", {}).values() if "column_actions_kn" in row]
    add("S2", "ตะเข้บนหัวเสา", [{**row["column_actions_kn"], "light_dead_kn": 0.8 * row["column_actions_kn"]["dead_kn"]} for row in carriers],
        len(carriers), (150, 150, 9), (4, 12), 150, 300, 4)
    nodes = [p for p in structure["posts"] if p["kind"] == "ridge" and p["design"]]
    add("S3", "โคนเสาตั้งใต้สัน", [p["actions_kn"] for p in nodes], len(nodes), (150, 150, 9), (4, 12), 120, 300, 4)
    add("S4", "หัวเสาตั้งใต้สัน", [p["actions_kn"] for p in nodes], len(nodes), (150, 150, 6), (4, 12), 0, 300, 4, through=True)
    tied = [p["actions_kn"] for r in structure["ring_beams"] for p in r["points"] if p["source"].startswith("TB-")]
    add("S5", "ปลายคานขื่อ เข้าข้างคาน RB", tied, len(tied), (150, 200, 9), (4, 16), 0, 300, 5, side=True, through=True)
    stands = [p for p in structure["posts"] if p["kind"] == "column" and p["design"]]
    add("S6", "โคนและหัวเสาเหล็ก บนหัวเสาคอนกรีต", [p["actions_kn"] for p in stands], 2 * len(stands), (200, 200, 9), (4, 12), LAPPED, 300, 4)
    for role, code, name in (("canopy_side_rafter", "S7", "จันทันริมโรงรถ เข้าหน้าเสา"), ("canopy_edge_beam", "S8", "คานริมโรงรถ เข้าหน้าเสา")):
        held = [f for f in faces if f["role"] == role]
        loads = [r["actions_kn"] for _, _, trace in traces for r in trace.get("columns", [])
                 if any(f["member"] in r["source_carrier_ids"] for f in held)]
        add(code, name, loads, len(held), (100, 150, 9), (4, 12), 120, 250, 4, side=True,
            larger=(((4, 16), 120), ((4, 16), 150), ((4, 16), 0)))
    ledger = [p for r in structure["ring_beams"] for p in r["points"] if p["source"] == r.get("ledger")]
    add("S9", "คานเกาะโรงรถ เข้าข้างคาน RB", [p["actions_kn"] for p in ledger], len(ledger), (100, 100, 6), (2, 12), 0, 200, 3,
        side=True, through=True)
    return rows


def ring_bars(ring: Row, material: Row) -> Row:
    """Cut length and count of the bars and links of one ring beam, hooked in the columns at both ends."""
    design = ring["design"]
    dia, cover = int(design["bar_mm"]), float(design["cover_mm"])
    embed = min(ring.get("least_side_mm", 2 * ring["half_mm"]) - cover, float(hook_development_mm(dia, material)))
    main = ring["clear_mm"] / 1000 + 2 * (embed / 1000 + hook_extension_m(dia))
    around = 2 * (design["width_mm"] + design["depth_mm"] - 4 * cover) / 1000 + 0.15
    return {"main_m": round(main, 3), "main_count": 2 * int(design["bars_each_face"]), "link_m": round(around, 3),
            "link_count": math.ceil(ring["clear_mm"] / design["link_pitch_mm"] - 1e-9) + 1, "embed_mm": round(embed)}


def structure_supports(structure: Row) -> list[Row]:
    """Extra dead load of the ring beams, tie beams and gable masonry at each column."""
    return [{"roof_plane_id": KEY, "column_id": key, "source_carrier_ids": ["ring_beam_dead"],
             "actions_kn": {case: value if case == "dead_kn" else 0.0 for case in ROOF_ACTION_CASES}}
            for key, value in structure["column_dead_kn"].items()]


__all__ = ["BASIS", "KEY", "RoofTransferError", "bracing_plan_rods", "plan_roof_structure", "ring_bars", "structure_supports"]
