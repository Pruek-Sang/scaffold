"""Edge, door step and rain path of an open deck over a room, read from one frozen Run.

The Run holds the curb, the opening sizes and the levels. It holds no guard product, no floor outlet and no
step at the door. Those parts are returned as a labelled draft, so a sheet can show what is still missing.
Nothing here changes the slab, the bill or the pipe routes. Lengths are millimetres.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

Row = dict[str, Any]
EDGE = "terrace_open_side"
GUARD_ABOVE_CURB = 900.0  # The A-12 view draws the glass guard to this height over the curb.
POST_SPACING = 1600.0
STEP_AT_DOOR = 50.0
FALL = 1 / 100
BUILD_UP = 40.0
OUTLET_DN = 100.0
OUTLET_BODY = 114.0
OUTLET_CLEAR = 50.0
OUTLET_FROM_FACE = 150.0
RAIN_MM_H = 150.0


def wall_line(wall: Row) -> LineString:
    return LineString([(1000 * float(wall[f"{end}_x_m"]), 1000 * float(wall[f"{end}_y_m"])) for end in ("start", "end")])


def opening_line(wall: Row, opening: Row) -> LineString:
    line, first = wall_line(wall), 1000 * float(opening["position_along_wall_m"])
    return LineString([line.interpolate(first), line.interpolate(first + 1000 * float(opening["width_m"]))])


def room_rings(geometry: Row) -> dict[str, Polygon]:
    points: dict[str, list[tuple[int, float, float]]] = {}
    for vertex in geometry.get("boundaries") or []:
        points.setdefault(str(vertex["room_id"]), []).append(
            (int(vertex["vertex_order"]), 1000 * float(vertex["x_m"]), 1000 * float(vertex["y_m"])))
    return {key: Polygon([(x, y) for _, x, y in sorted(rows)]) for key, rows in points.items() if len(rows) > 2}


def open_to_sky(geometry: Row) -> list[Row]:
    """Outdoor rooms with no storey and no whole roof above: the room below the sky, and the part no eave covers."""
    from app.services.calculators.opening_detail import OPEN_ROOMS

    levels = {str(f["id"]): 1000 * float(f["level_z_m"]) for f in geometry.get("floors") or []}
    rooms = [r for r in geometry.get("rooms") or [] if str(r.get("room_type") or "").lower() in OPEN_ROOMS]
    if not rooms:
        return []
    rings = room_rings(geometry)
    storey = {str(r["id"]): levels[str(r["floor_id"])] for r in geometry["rooms"] if str(r.get("floor_id")) in levels}
    found = []
    for room in rooms:
        key = str(room["id"])
        if key not in rings or key not in storey:
            continue
        level = storey[key]
        faces = [face["vertices_mm"] for plane in (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
                 for face in ((plane.get("properties") or {}).get("solved_geometry") or {}).get("faces") or []]
        roof = unary_union([Polygon([p[:2] for p in face]) for face in faces if max(p[2] for p in face) > level])
        below_sky = rings[key].difference(unary_union([rings[k] for k, z in storey.items() if z > level and k in rings]))
        bare = below_sky.difference(roof)
        if bare.area > 0.01 * rings[key].area:
            found.append({"room_id": key, "floor_id": str(room["floor_id"]), "level_mm": level, "room": below_sky, "bare": bare})
    return found


def guard_bays(length_mm: float) -> int:
    return max(1, round(length_mm / POST_SPACING))


def _roof(geometry: Row) -> tuple[Any, float, str]:
    shapes, rain, basis = [], RAIN_MM_H, "Draft assumption 150 mm/h"
    for plane in (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []:
        props = plane.get("properties") or {}
        if props.get("solved_geometry"):
            shapes.append(Polygon([p[:2] for p in props["solved_geometry"]["boundary_mm"]]))
        hydraulics = props.get("drainage_hydraulics") or {}
        if hydraulics.get("rainfall_intensity_mm_h"):
            rain, basis = float(hydraulics["rainfall_intensity_mm_h"]), str(hydraulics.get("basis_ref") or basis)
    return unary_union(shapes), rain, basis


def _outlets(clear: Polygon, away: tuple[float, float], blocks: Any) -> list[tuple[float, float]]:
    """Two outlets at the ends of the low line, moved along it until the pipe clears the concrete below."""
    x0, y0, x1, y1 = clear.bounds
    if abs(away[0]) > abs(away[1]):
        level = x1 - OUTLET_FROM_FACE if away[0] > 0 else x0 + OUTLET_FROM_FACE
        ends = [((level, y0), (0.0, 1.0)), ((level, y1), (0.0, -1.0))]
    else:
        level = y1 - OUTLET_FROM_FACE if away[1] > 0 else y0 + OUTLET_FROM_FACE
        ends = [((x0, level), (1.0, 0.0)), ((x1, level), (-1.0, 0.0))]
    found = []
    for (x, y), (ux, uy) in ends:
        for step in range(int(OUTLET_FROM_FACE), 1500, 25):
            spot = Point(x + step * ux, y + step * uy)
            if clear.covers(spot) and spot.distance(blocks) >= OUTLET_BODY / 2 + OUTLET_CLEAR:
                found.append((round(spot.x, 1), round(spot.y, 1)))
                break
    return found


def terrace_decks(geometry: Row, drained_rooms: frozenset[str] = frozenset()) -> list[Row]:
    """One row per open deck that has a curb edge. `drained_rooms` are the rooms with a floor drain in the Run."""
    floors = {str(f["id"]): f for f in geometry.get("floors") or []}
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    rings, ancillary = room_rings(geometry), geometry.get("ancillary_geometry") or {}
    openings = [o for o in geometry.get("openings") or [] if o.get("position_along_wall_m") is not None]
    roof, rain, basis = _roof(geometry)
    guards = {str(g["source_id"]): g for g in ancillary.get("guards_v2") or []}
    decks = []
    for room in geometry.get("rooms") or []:
        key = str(room["id"])
        edges = [o for o in openings if o.get("opening_subtype") == EDGE and str(o.get("room_id")) == key]
        floor, ring = floors.get(str(room.get("floor_id"))), rings.get(key)
        if not edges or floor is None or ring is None:
            continue
        level = 1000 * float(floor["level_z_m"])
        slab = 1000 * float(floor.get("slab_thickness_m") or 0)
        beams = [{"code": str(b["beam_code"]), "axis": _axis(b), "width_mm": 1000 * float(b["width_m"]),
                  "depth_mm": 1000 * float(b["depth_m"]), "top_mm": 1000 * float(b["top_z_m"])}
                 for b in ancillary.get("beams_v2") or [] if int(b["floor_number"]) == int(floor["floor_number"])]
        columns = [Point(1000 * float(c["x_m"]), 1000 * float(c["y_m"])).buffer(
            500 * max(float(c["section_width_m"]), float(c["section_depth_m"])), cap_style="square")
            for c in ancillary.get("columns_v2") or [] if int(c["floor_number"]) == int(floor["floor_number"])]
        around = [w for w in walls.values() if str(w.get("floor_id")) == str(floor["id"])
                  and wall_line(w).intersection(ring.boundary.buffer(1)).length > 100]
        clear = ring.difference(unary_union([
            wall_line(w).buffer(500 * float(w.get("thickness_m") or 0), cap_style="square") for w in around]))
        clear = max(getattr(clear, "geoms", [clear]), key=lambda g: g.area).simplify(0.5)
        sides = []
        for opening in edges:
            wall = walls[str(opening["wall_segment_id"])]
            line = opening_line(wall, opening)
            mid = line.interpolate(0.5, normalized=True)
            beam = next((b for b in beams if b["axis"].distance(mid) <= b["width_mm"] / 2 + 1), None)
            curb = 1000 * float(opening.get("sill_height_m") or 0)
            guard = guards.get(str(opening["id"]))
            bays = guard["post"]["bays"] if guard else guard_bays(line.length)
            sides.append({
                "opening_id": str(opening["id"]), "wall_id": str(wall["id"]), "line_mm": [list(p) for p in line.coords],
                "wall_mm": 1000 * float(wall.get("thickness_m") or 0), "curb_mm": round(curb, 1),
                "opening_mm": round(line.length, 1), "bays": bays, "post_spacing_mm": round(line.length / bays, 1),
                "guard_top_mm": round(curb + GUARD_ABOVE_CURB, 1),
                **({"guard": guard} if guard else {}),
                "beam": beam and {k: beam[k] for k in ("code", "width_mm", "depth_mm", "top_mm")}})
        doors = []
        for opening in openings:
            if opening.get("opening_type") != "door" or key not in {
                    str(opening.get("room_id")), str(opening.get("connects_to_room_id"))}:
                continue
            wall = walls[str(opening["wall_segment_id"])]
            line = opening_line(wall, opening)
            sill = 1000 * float(opening.get("sill_height_m") or 0)
            doors.append({"opening_id": str(opening["id"]), "line_mm": [list(p) for p in line.coords],
                          "width_mm": round(line.length, 1), "wall_mm": 1000 * float(wall.get("thickness_m") or 0),
                          "sill_mm": round(sill, 1)})
        open_sky = ring.difference(roof).area / 1e6 if not roof.is_empty else ring.area / 1e6
        deck: Row = {
            "room_id": key, "name": str(room["name"]), "floor_number": int(floor["floor_number"]), "level_mm": level,
            "slab_mm": slab, "ring_mm": [list(p[:2]) for p in ring.exterior.coords[:-1]],
            "clear_mm": [list(p[:2]) for p in clear.exterior.coords[:-1]], "area_m2": round(ring.area / 1e6, 3),
            "clear_m2": round(clear.area / 1e6, 3), "open_to_sky_m2": round(open_sky, 3), "rain_mm_h": rain,
            "rain_ref": basis, "flow_lpm": round(open_sky * rain / 60, 1), "edges": sides, "doors": doors,
            "guard_m": round(sum(s["opening_mm"] for s in sides) / 1000, 3),
            "curb_m": round(sum(s["opening_mm"] for s in sides) / 1000, 3),
        }
        deck["draft"] = _draft(deck, clear, [b["axis"].buffer(b["width_mm"] / 2, cap_style="square") for b in beams] + columns)
        lower = {str(r["id"]): str(r["name"]) for r in geometry["rooms"]
                 if int(floors[str(r["floor_id"])]["floor_number"]) == int(floor["floor_number"]) - 1}
        deck["below"] = sorted({lower[k] for k, shape in rings.items() if k in lower and deck["draft"]
                                and any(shape.covers(Point(p)) for p in deck["draft"]["outlets_mm"])})
        deck["open"] = _open(deck, key in drained_rooms)
        decks.append(deck)
    return sorted(decks, key=lambda d: (d["floor_number"], d["room_id"]))


def _axis(beam: Row) -> LineString:
    return LineString([(1000 * float(beam[f"{end}_x_m"]), 1000 * float(beam[f"{end}_y_m"])) for end in ("start", "end")])


def _draft(deck: Row, clear: Polygon, concrete: list[Any]) -> Row | None:
    """Fall away from the door wall to two outlets by the far curb. An assumption for review, not a design."""
    if not deck["doors"]:
        return None
    x0, y0, x1, y1 = clear.bounds
    line = LineString(deck["doors"][0]["line_mm"])
    middle = line.interpolate(0.5, normalized=True)
    (ax, ay), (bx, by) = line.coords
    normal = (-(by - ay) / line.length, (bx - ax) / line.length)
    centre = clear.centroid
    if (centre.x - middle.x) * normal[0] + (centre.y - middle.y) * normal[1] < 0:
        normal = (-normal[0], -normal[1])
    outlets = _outlets(clear, normal, unary_union(concrete) if concrete else Polygon())
    if not outlets:
        return None
    face = deck["doors"][0]["wall_mm"] / 2
    run = min((x - middle.x) * normal[0] + (y - middle.y) * normal[1] for x, y in outlets) - face
    fall = run * FALL
    return {
        "fall_direction_xy": [round(n, 6) + 0.0 for n in normal], "outlets_mm": [list(p) for p in outlets],
        "outlet_dn_mm": OUTLET_DN, "fall_run_mm": round(run, 1), "fall_mm": round(fall, 1), "step_mm": STEP_AT_DOOR,
        "finish_at_door_mm": round(deck["level_mm"] - STEP_AT_DOOR, 1),
        "finish_at_outlet_mm": round(deck["level_mm"] - STEP_AT_DOOR - fall, 1),
        # The lowest slab top that still leaves room for the finish at the outlet.
        "slab_drop_mm": round(STEP_AT_DOOR + fall + BUILD_UP, 1),
        "overflow_mm": round(deck["level_mm"] - STEP_AT_DOOR, 1),
        "waterproof_m2": round((clear.area + clear.length * min(e["curb_mm"] for e in deck["edges"])) / 1e6, 3),
    }


def _open(deck: Row, drained: bool) -> list[Row]:
    """What the Run does not answer yet, worst first."""
    rows: list[Row] = [] if drained else [{"code": "no_outlet", "value": deck["flow_lpm"], "unit": "L/min"}]
    curb = min(e["curb_mm"] for e in deck["edges"])
    for door in deck["doors"]:
        if door["sill_mm"] < curb:
            rows.append({"code": "water_over_sill", "id": door["opening_id"], "value": round(curb - door["sill_mm"], 1),
                         "unit": "mm"})
        if door["sill_mm"] < STEP_AT_DOOR:
            rows.append({"code": "no_step", "id": door["opening_id"], "value": door["sill_mm"], "unit": "mm"})
    designed = all("guard" in e for e in deck["edges"])
    rows.append({"code": "guard_review" if designed else "guard_not_designed", "value": deck["guard_m"], "unit": "m"})
    if deck["draft"]:
        rows.append({"code": "slab_drop", "value": deck["draft"]["slab_drop_mm"], "unit": "mm"})
    rows.append({"code": "not_in_bill", "value": deck["draft"]["waterproof_m2"] if deck["draft"] else deck["clear_m2"],
                 "unit": "m2"})
    return rows


def ponding_minutes(depth_mm: float, deck: Row) -> float:
    """Time for the stated rain to fill the deck to a depth when no water leaves."""
    if deck["flow_lpm"] <= 0:
        return math.inf
    return round(depth_mm * float(deck["clear_m2"]) / float(deck["flow_lpm"]), 1)
