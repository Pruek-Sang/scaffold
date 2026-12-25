"""Guards at every open edge of a Run: line, posts, rail, infill and the bars that hold them in concrete.

The frozen geometry says where a person can fall. This module places a guard there and checks it. The Thai
regulation of B.E. 2566 gives no guard load, so the loads come from ASCE 7 and stay for the engineer to confirm.
Lengths are millimetres unless a name says otherwise. Moments are kN m.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.stair_detail import GAP_DRAFT, GUARD_DRAFT, stair_details
from app.services.calculators.terrace_deck import GUARD_ABOVE_CURB, guard_bays, terrace_decks

from .rc_detailing import hook_development_mm

Row = dict[str, Any]
STATUS = "PRELIMINARY_ENGINEER_VERIFY"
POINT_KN, LINE_KN_M, INFILL_KN, INFILL_SIDE = 0.89, 0.73, 0.22, 305.0
FY_MPA, ALLOWABLE, E_MPA, STEEL_KG_M3 = 205.0, 0.60, 193_000.0, 8000.0
GLASS_MPA, GLASS_KG_M3, GLASS_PLY = 30.0, 2500.0, 6.0
MOVE_LIMIT = 25.0
EDGE_INSET = 80.0  # Post centre to the free edge of the slab, so the whole plate stands on concrete.
WALL_INSET = 30.0  # Rail centre to the inner wall face in front of a window.
PLATE, BAR_PAIR, BAR_DIA, COVER = 150.0, 100.0, 12, 40.0
LIVE_FACTOR, WIND_FACTOR, PHI_STEEL = 1.7, 1.6, 0.90
BAR_SIDE, BAR_WALL = 20.0, 2.0
RAIL_SIDE = 45.0  # End post and handrail width of the model.
SECTIONS = ((40.0, 3.0), (50.0, 3.0), (50.0, 4.0), (60.0, 3.0), (60.0, 4.0), (75.0, 4.0))
BASIS = {
    "point_load": "ASCE 7-16 4.5.1, 0.89 kN at the top in any direction. ENGINEER_VERIFY",
    "line_load": "ASCE 7-16 4.5.1, 0.73 kN/m. One and two family dwellings are exempt. Kept as the safer case",
    "infill_load": "ASCE 7-16 4.5.1, 0.22 kN on 305 x 305 mm. ENGINEER_VERIFY",
    "combinations": "Ministerial Reg. B.E. 2566 clauses 6(1), 6(2), 7(1) and 7(2)",
    "steel": "SUS304, Fy 205 MPa, 0.60 Fy. ASSUMED until a product is chosen",
    "glass": "Laminated TIS 1222, two tempered 6 mm plies without composite action, 30 MPa. ASSUMED",
    "movement": "25 mm at the top, BS 6180. ENGINEER_VERIFY",
    "height": "STD-A03-04, 900 to 1100 mm. 1100 used at a floor or landing edge",
}


def _tube(side: float, wall: float) -> tuple[float, float, float]:
    """Section modulus in mm3, second moment in mm4 and mass in kg/m of a square tube."""
    inner = side - 2 * wall
    second = (side**4 - inner**4) / 12
    return second / (side / 2), second, (side**2 - inner**2) * STEEL_KG_M3 / 1e6


def _worst(live: float, wind: float, live_factor: float = 1.0, wind_factor: float = 1.0) -> float:
    if live_factor == wind_factor == 1.0:
        return max(live, 0.75 * (live + wind), wind)
    return max(live_factor * live, 0.75 * live_factor * live + wind_factor * wind, wind_factor * wind)


def _post(length: float, bays: int, arm: float, base: float, glass: bool, wind: float, side: float, wall: float) -> Row:
    """One size and bay count. ``base`` is the solid height under the glass, ``arm`` the whole lever to the anchor."""
    space = length / bays / 1000
    modulus, second, mass = _tube(side, wall)
    push = max(POINT_KN, LINE_KN_M * space)
    pane = (arm - base) / 1000
    gust = wind * pane * space if glass else 0.0
    live, blow = push * arm / 1000, gust * (base / 1000 + pane / 2)
    moment = _worst(live, blow)
    rail = max(POINT_KN * space / 4, LINE_KN_M * space**2 / 8)
    move = push * 1000 * arm**3 / (3 * E_MPA * second) + POINT_KN * 1000 * (space * 1000)**3 / (48 * E_MPA * second)
    stress = max(moment, rail) * 1e6 / modulus
    return {"section": f"SHS {side:.0f}x{side:.0f}x{wall:g}", "side_mm": side, "wall_mm": wall, "bays": bays,
            "spacing_mm": round(space * 1000, 1), "moment_kn_m": round(moment, 3), "rail_moment_kn_m": round(rail, 3),
            "stress_mpa": round(stress, 1), "allowable_mpa": ALLOWABLE * FY_MPA, "movement_mm": round(move, 1),
            "ultimate_moment_kn_m": round(_worst(live, blow, LIVE_FACTOR, WIND_FACTOR), 3),
            "ultimate_shear_kn": round(_worst(push, gust, LIVE_FACTOR, WIND_FACTOR), 3), "mass_kg_m": round(mass, 3),
            "steel_kg": round(mass * ((bays + 1) * arm + 2 * length) / 1000, 2),
            "passed": stress <= ALLOWABLE * FY_MPA and move <= MOVE_LIMIT}


def _choose(length: float, arm: float, base: float, glass: bool, wind: float) -> Row:
    first = guard_bays(length)
    trials = [_post(length, bays, arm, base, glass, wind, *size) for bays in range(first, first + 3) for size in SECTIONS]
    fit = [t for t in trials if t["passed"]]
    return min(fit, key=lambda t: t["steel_kg"]) if fit else min(trials, key=lambda t: t["stress_mpa"])


def _anchor(post: Row, host: Row | None, materials: Row) -> Row:
    """Bars cast into the member under the plate take the pull, so the concrete cone at the free edge is not relied on."""
    area = math.pi * BAR_DIA**2 / 4
    pull = post["ultimate_moment_kn_m"] * 1000 / BAR_PAIR
    can = 2 * PHI_STEEL * area * float(materials.get("main_rebar_fy_mpa") or 390.0) / 1000
    shear = 0.6 * PHI_STEEL * 4 * area * float(materials.get("main_rebar_fy_mpa") or 390.0) / 1000
    need = hook_development_mm(BAR_DIA, materials)
    room = float(host["depth_mm"]) - COVER if host else 0.0
    return {"plate_mm": PLATE, "bars": f"4-DB{BAR_DIA}", "bar_gauge_mm": BAR_PAIR, "pull_kn": round(pull, 2),
            "pull_capacity_kn": round(can, 2), "shear_kn": post["ultimate_shear_kn"], "shear_capacity_kn": round(shear, 2),
            "embedment_needed_mm": need, "embedment_room_mm": round(room, 1), "host": host and host["code"],
            "passed": bool(host) and pull <= can and post["ultimate_shear_kn"] <= shear and need <= room}


def _bars(run: float, height: float) -> Row:
    """Upright bars with a clear gap no larger than the draft limit."""
    count = max(0, math.ceil((run - GAP_DRAFT) / (GAP_DRAFT + BAR_SIDE) - 1e-9))
    modulus, _, mass = _tube(BAR_SIDE, BAR_WALL)
    stress = INFILL_KN * height / 4 * 1000 / modulus
    return {"kind": "bars", "count": count, "clear_gap_mm": round((run - count * BAR_SIDE) / (count + 1), 1),
            "stress_mpa": round(stress, 1), "steel_kg": round(count * height * mass / 1000, 2),
            "passed": stress <= ALLOWABLE * FY_MPA}


def _glass(run: float, height: float, wind: float) -> Row:
    """A pane held by the shoe and the top rail. Both plies share the load without composite action."""
    line = 2 * 1000 * GLASS_PLY**2 / 6
    stress = max(wind * (height / 1000)**2 / 8 * 1e6 / line,
                 INFILL_KN * height / 1000 / 4 * 1e6 / (line * INFILL_SIDE / 1000))
    return {"kind": "glass", "glass": f"{GLASS_PLY:.0f}+{GLASS_PLY:.0f} mm", "stress_mpa": round(stress, 1),
            "allowable_mpa": GLASS_MPA, "area_m2": round(run * height / 1e6, 3),
            "glass_kg": round(run * height * 2 * GLASS_PLY * GLASS_KG_M3 / 1e9, 1), "passed": stress <= GLASS_MPA}


def _host(beams: list[Row], at: Point, level: float) -> Row | None:
    near = [b for b in beams if abs(b["top_mm"] - level) < 1 and b["line"].distance(at) <= b["width_mm"] / 2 + PLATE / 2]
    return min(near, key=lambda b: b["line"].distance(at)) if near else None


def _inside(line: LineString, inward: Any, distance: float) -> LineString:
    """The same line moved toward ``inward``."""
    one, two = line.parallel_offset(distance, "left"), line.parallel_offset(distance, "right")
    moved = min((one, two), key=lambda shape: shape.centroid.distance(inward))
    return moved if Point(moved.coords[0]).distance(Point(line.coords[0])) < line.length / 2 + distance else moved.reverse()


def _points(line: LineString, level: float) -> list[list[float]]:
    return [[round(x / 1000, 4), round(y / 1000, 4), round(level / 1000, 4)] for x, y in (line.coords[0], line.coords[-1])]


def plan_guards(geometry: Row, wind_kn_m2: float, materials: Row) -> list[Row]:
    """One row per guarded edge. Edges come from the frozen stair and terrace, never from a house name."""
    ancillary = geometry.get("ancillary_geometry") or {}
    if not all(geometry.get(key) for key in ("floors", "walls")) or "openings" not in geometry:
        return []
    floors = sorted(geometry["floors"], key=lambda f: float(f["level_z_m"]))
    beams = [{"code": str(b["beam_code"]), "width_mm": 1000 * float(b["width_m"]), "depth_mm": 1000 * float(b["depth_m"]),
              "top_mm": 1000 * float(b["top_z_m"]), "line": LineString(
                  [(1000 * float(b[f"{e}_x_m"]), 1000 * float(b[f"{e}_y_m"])) for e in ("start", "end")])}
             for b in ancillary.get("beams_v2") or []]
    rows: list[Row] = []

    def add(kind: str, source: str, line: LineString, level: float, *, solid: float = 0.0, glass: bool = False,
            jambs: bool = False) -> None:
        height = solid + GUARD_ABOVE_CURB if solid else GUARD_DRAFT
        length = line.length
        storey = max((f for f in floors if 1000 * float(f["level_z_m"]) <= level + 1),
                     key=lambda f: float(f["level_z_m"]), default=floors[0])
        inner = height - solid
        if jambs:
            # End posts bolt to both faces of the wall opening. The rail spans between them.
            post = _post(length, 1, inner, 0.0, False, 0.0, 50.0, 3.0)
            rail = post["rail_moment_kn_m"] * 1e6 / _tube(50.0, 3.0)[0]
            move = POINT_KN * 1000 * length**3 / (48 * E_MPA * _tube(50.0, 3.0)[1])
            post.update(stress_mpa=round(rail, 1), moment_kn_m=0.0, ultimate_moment_kn_m=0.0, movement_mm=round(move, 1),
                        passed=rail <= ALLOWABLE * FY_MPA and move <= MOVE_LIMIT)
            anchors = [{"host": "window jamb", "reaction_kn": round(LIVE_FACTOR * max(POINT_KN, LINE_KN_M * length / 2000), 2),
                        "bars": "4-M10 per side", "passed": None}]
        else:
            post = _choose(length, height, solid, glass, wind_kn_m2)
            spots = [line.interpolate(n / post["bays"], normalized=True) for n in range(post["bays"] + 1)]
            anchors = [_anchor(post, _host(beams, spot, level), materials) for spot in spots]
        infill = _glass(length, inner, wind_kn_m2) if glass else _bars(
            length / post["bays"] - post["side_mm"], inner)
        kilos = post["steel_kg"] + (0.0 if glass else infill["steel_kg"] * post["bays"])
        gaps = [f"post {n + 1}: no beam deep enough for the anchor bars" for n, a in enumerate(anchors) if a["passed"] is False]
        gaps += ["window jamb needs a concrete stiffener for the end bolts"] if jambs else []
        number = 1 + sum(row["kind"] != "stair_rail" for row in rows)
        rows.append({
            "id": f"guard:{source}", "code": f"GR-{number:02d}", "kind": kind, "source_id": source,
            "floor_id": str(storey["id"]), "floor_number": int(storey["floor_number"]),
            "line_m": _points(line, level + solid), "base_z_m": round((level + solid) / 1000, 4),
            "height_m": round(inner / 1000, 4), "top_above_floor_mm": round(height, 1), "length_m": round(length / 1000, 3),
            "post": post, "infill": infill, "anchors": anchors, "steel_kg": round(kilos, 2), "gaps": gaps,
            "status": STATUS, "passed": post["passed"] and infill["passed"] and all(a["passed"] is not False for a in anchors)})

    for index, stair in enumerate(stair_details(geometry), 1):
        rail = _stair_rail(stair, floors, index, materials)
        if rail:
            rows.append(rail)
        landings = {row["id"]: Polygon([p[:2] for p in row["vertices_mm"]]) for row in stair["stair"]["landings"]}
        for part, edge in enumerate(stair["edges"], 1):
            line = LineString(edge["line_mm"])
            moved = _inside(line, landings[edge["at"]], EDGE_INSET)
            ends = [moved.interpolate(d) for d in (PLATE / 2, moved.length - PLATE / 2)] if moved.length > 3 * PLATE else moved.coords
            add("landing_edge", f"{stair['shaft_id']}:{edge['at']}:{part}", LineString(ends), edge["level_mm"])
        for window in stair["windows"]:
            if window["above_landing_mm"] < GUARD_DRAFT:
                line = LineString(window["line_mm"])
                wall = next(w for w in stair["walls"] if w["base"] <= window["sill_mm"] < w["top"]
                            and w["line"].distance(line) < 1)
                add("low_window", window["opening_id"], _inside(line, landings["LANDING-TURN"], wall["thick"] / 2 + WALL_INSET),
                    stair["turn_mm"], jambs=True)
    for deck in terrace_decks(geometry):
        if deck["level_mm"] <= 1000 * float(floors[0]["level_z_m"]) + 1:
            continue
        for side in deck["edges"]:
            add("terrace", side["opening_id"], LineString(side["line_mm"]), deck["level_mm"], solid=side["curb_mm"], glass=True)
    return rows


def _stair_rail(stair: Row, floors: list[Row], number: int, materials: Row) -> Row | None:
    """End posts, handrail and bar gap of the two flights. The end post alone takes the point load."""
    height, going = stair["rail"]["height_mm"], stair["going_mm"]
    rails = [rail for flight in stair["stair"]["flights"]
             for rail in (flight.get("outer_rail_centreline_mm"), flight.get("inner_rail_centreline_mm")) if rail]
    if not rails or not (stair["stair"].get("profile") or {}).get("guard_post_setback_mm"):
        return None
    span = max(math.dist(rail[0], rail[-1]) for rail in rails) / 1000
    push = max(POINT_KN, LINE_KN_M * span / 2)
    moment = max(push * height / 1000, POINT_KN * span / 4, LINE_KN_M * span**2 / 8)
    trials = []
    for wall in (3.0, 4.0, 5.0):
        modulus, second, mass = _tube(RAIL_SIDE, wall)
        trials.append({"section": f"SHS {RAIL_SIDE:.0f}x{RAIL_SIDE:.0f}x{wall:g}", "side_mm": RAIL_SIDE, "wall_mm": wall,
                       "stress_mpa": round(moment * 1e6 / modulus, 1), "allowable_mpa": ALLOWABLE * FY_MPA, "mass_kg_m": round(mass, 3),
                       "movement_mm": round(push * 1000 * height**3 / (3 * E_MPA * second), 1)})
    post = next((t for t in trials if t["stress_mpa"] <= t["allowable_mpa"] and t["movement_mm"] <= MOVE_LIMIT), trials[-1])
    post.update(moment_kn_m=round(moment, 3), ultimate_moment_kn_m=round(LIVE_FACTOR * push * height / 1000, 3),
                ultimate_shear_kn=round(LIVE_FACTOR * push, 3), spacing_mm=round(span * 1000, 1),
                passed=post["stress_mpa"] <= post["allowable_mpa"] and post["movement_mm"] <= MOVE_LIMIT)
    between = max(0, math.ceil((going - BAR_SIDE - GAP_DRAFT) / (GAP_DRAFT + BAR_SIDE) - 1e-9))
    infill = {**_bars(0.0, height), "between": between, "clear_gap_mm": round(going / (between + 1) - BAR_SIDE, 1)}
    infill["count"] = sum(len(rail) - 2 + between * (len(rail) - 1) for rail in rails)
    infill["steel_kg"] = round(infill["count"] * height * _tube(BAR_SIDE, BAR_WALL)[2] / 1000, 2)
    # The plate stands on the side of the flight. Its bars run back into the full flight width.
    host = {"code": "stair flight side", "depth_mm": stair["clear_width_mm"]}
    anchor = _anchor(post, host, materials)
    length = float(stair["rail"]["length_m"])
    storey = min(floors, key=lambda f: abs(1000 * float(f["level_z_m"]) - stair["bottom_mm"]))
    return {"id": f"guard:{stair['shaft_id']}:rail", "code": f"SR-{number:02d}", "kind": "stair_rail",
            "source_id": stair["shaft_id"], "floor_id": str(storey["id"]), "floor_number": int(storey["floor_number"]),
            "height_m": round(height / 1000, 4), "top_above_floor_mm": height, "length_m": length, "post": post,
            "infill": infill, "anchors": [anchor], "status": STATUS,
            "steel_kg": round(post["mass_kg_m"] * (length + 2 * len(rails) * height / 1000) + infill["steel_kg"], 2),
            "gaps": ["post stands 25 mm from the tread edge, so its plate goes on the side of the flight"],
            "passed": post["passed"] and infill["passed"] and anchor["passed"]}


def guard_parts(row: Row) -> list[Row]:
    """Posts, rails and infill of one edge guard as upright boxes, in metres, for the scene, IFC and sheets."""
    (ax, ay, z), (bx, by, _) = row["line_m"]
    length = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / length, (by - ay) / length
    side, height = row["post"]["side_mm"] / 1000, float(row["height_m"])
    parts: list[Row] = []

    def box(start: float, end: float, low: float, high: float, width: float, style: str) -> None:
        parts.append({"origin_m": (ax + ux * start - uy * width / 2, ay + uy * start + ux * width / 2, z + low),
                      "run_dir_xy": (ux, uy), "width_m": width, "style": style,
                      "profile_sz_m": [[0.0, 0.0], [end - start, 0.0], [end - start, high - low], [0.0, high - low]]})

    bays = int(row["post"]["bays"])
    for bay in range(bays + 1):
        centre = length * bay / bays
        box(centre - side / 2, centre + side / 2, 0.0, height - side, side, "frame")
    box(-side / 2, length + side / 2, height - side, height, side, "frame")
    for bay in range(bays):
        start, end = length * bay / bays + side / 2, length * (bay + 1) / bays - side / 2
        foot = side if row["infill"]["kind"] == "glass" else BAR_SIDE / 1000
        lift = 0.0 if row["infill"]["kind"] == "glass" else 0.05
        box(start, end, lift, lift + foot, side if lift == 0.0 else BAR_SIDE / 1000, "frame")
        if row["infill"]["kind"] == "glass":
            box(start, end, foot, height - side, 2 * GLASS_PLY / 1000, "glass")
            continue
        count, bar = int(row["infill"]["count"]), BAR_SIDE / 1000
        gap = (end - start - count * bar) / (count + 1)
        for n in range(count):
            left = start + gap + n * (gap + bar)
            box(left, left + bar, lift + foot, height - side, bar, "frame")
    return parts
