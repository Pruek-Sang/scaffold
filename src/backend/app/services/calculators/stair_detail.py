"""Levels, open edges, guard spacing and window heights of a solved stair, read from the frozen Run.

Nothing here moves a step, wall or window. Draft guard heights are proposals for review, not a code check.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from itertools import pairwise
from typing import Any

from shapely import affinity
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from app.services.calculators.terrace_deck import opening_line, wall_line

Row = dict[str, Any]
GUARD_DRAFT = 1100.0  # Draft height of a guard at an open edge, the same as the terrace guard top.
GAP_DRAFT = 100.0  # Draft largest clear gap in a guard.
WAIST, LANDING_SLAB = 140.0, 150.0  # Starting thicknesses of the 3D model. Civil V2 records the calculated ones.
WALL_GAP = 120.0  # A landing edge this close to a wall face is closed by that wall.
MIN_EDGE = 150.0


def _axes(stair: Row) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float]]:
    """Origin and the two plan axes: along the first flight, and from the first flight to the second."""
    flights = stair["flights"]
    first, last = (Polygon([p[:2] for p in flights[0]["treads"][i]["vertices_mm"]]).centroid for i in (0, -1))
    run = math.dist((first.x, first.y), (last.x, last.y))
    along = ((last.x - first.x) / run, (last.y - first.y) / run)
    other = Polygon([p[:2] for p in flights[-1]["treads"][-1]["vertices_mm"]]).centroid
    across = (-along[1], along[0])
    if (other.x - first.x) * across[0] + (other.y - first.y) * across[1] < 0:
        across = (along[1], -along[0])
    corners = [p[:2] for landing in stair["landings"] for p in landing["vertices_mm"]]
    s0 = min(p[0] * along[0] + p[1] * along[1] for p in corners)
    w0 = min(p[0] * across[0] + p[1] * across[1] for p in corners)
    return (s0, w0), along, across


def local_shape(row: Row, shape: Any) -> Any:
    """Move a plan shape to the stair axes: x along the first flight, y toward the second."""
    (s0, w0), (ax, ay), (bx, by) = row["axes"]
    return affinity.affine_transform(shape, [ax, ay, bx, by, -s0, -w0])


def _walls(geometry: Row, floors: dict[str, Row]) -> list[Row]:
    rows = []
    for wall in geometry["walls"]:
        floor = floors[str(wall["floor_id"])]
        base = 1000 * float(floor["level_z_m"])
        line, thick = wall_line(wall), 1000 * float(wall["thickness_m"])
        rows.append({"id": str(wall["id"]), "source": wall, "line": line, "thick": thick, "base": base,
                     "top": base + 1000 * float(wall["height_m"]),
                     "band": line.buffer(thick / 2, cap_style="flat")})
    return rows


def _segments(shape: Any) -> list[LineString]:
    parts = getattr(shape, "geoms", [shape])
    return [part for part in parts if isinstance(part, LineString) and part.length > 0]


def _open_edges(ring: Polygon, level: float, stair: Row, walls: list[Row]) -> list[LineString]:
    """Parts of a landing or void edge with neither a wall nor a step beside them."""
    here = [w for w in walls if w["base"] <= level + 1 and w["top"] >= level + GUARD_DRAFT]
    bands = unary_union([w["band"] for w in here])
    near = unary_union([w["line"].buffer(w["thick"] / 2 + WALL_GAP, cap_style="flat") for w in here])
    steps = unary_union([LineString([p[:2] for p in riser["vertices_mm"][:2]]).buffer(1.0) for flight in stair["flights"]
                         for riser in flight["risers"] if any(abs(p[2] - level) < 1 for p in riser["vertices_mm"])])
    found = []
    for first, second in pairwise(ring.exterior.coords):
        for part in _segments(LineString([first, second]).difference(unary_union([bands, steps]))):
            if part.length > MIN_EDGE and not near.buffer(1.0).covers(part):
                found.append(part)
    return found


def _level(value: float) -> float:
    return round(value, 1)


def _line(shape: LineString) -> list[list[float]]:
    return [[round(x, 1), round(y, 1)] for x, y in shape.coords]


def stair_details(geometry: Row, clearance: Mapping[str, Any] | None = None) -> list[Row]:
    """One row per solved stair. A single-storey house returns an empty list."""
    shafts = (geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []
    if not shafts:
        return []
    # Loaded here because this package and the generators import each other.
    from app.services.bim_lapin.stair_guard import BALUSTER_M

    walls = _walls(geometry, {str(f["id"]): f for f in geometry["floors"]})
    guards = {str(g["source_id"]): g for g in geometry["ancillary_geometry"].get("guards_v2") or []}
    structures = {str(s["shaft_id"]): s for s in geometry["ancillary_geometry"].get("stair_structures_v2") or []}
    rows = []
    for shaft in shafts:
        stair = (shaft.get("properties") or {}).get("stair_geometry") or {}
        if len(stair.get("flights") or []) != 2:
            continue
        known = clearance if clearance and str(clearance.get("shaft_id")) == str(shaft["id"]) else {}
        heads = {r["surface_id"]: r["clear_mm"] for r in known.get("surfaces", [])}
        bottom, top = float(stair["bottom_level_mm"]), float(stair["top_level_mm"])
        landings = {row["id"]: row for row in stair["landings"]}
        treads = {t["riser_index"]: t for flight in stair["flights"] for t in flight["treads"]}
        ends = {stair["flights"][0]["riser_count"]: "LANDING-TURN", stair["riser_count"]: "LANDING-TOP"}
        steps = []
        for flight in stair["flights"]:
            for riser in flight["risers"]:
                number = riser["index"]
                surface = ends.get(number) or treads[number]["id"]
                steps.append({"number": number, "flight": flight["id"], "surface_id": surface,
                              "level_mm": max(p[2] for p in riser["vertices_mm"]), "headroom_mm": heads.get(surface)})
        ring = Polygon([p[:2] for p in stair["upper_void_vertices_mm"]])
        turn = Polygon([p[:2] for p in landings["LANDING-TURN"]["vertices_mm"]])
        turn_level = float(landings["LANDING-TURN"]["level_mm"])
        edges = [{"at": name, "level_mm": level, "drop_mm": level - bottom, "length_mm": _level(part.length),
                  "line_mm": _line(part)}
                 for name, shape, level in (("LANDING-TOP", ring, top), ("LANDING-TURN", turn, turn_level))
                 for part in _open_edges(shape, level, stair, walls)]
        for part, edge in enumerate(edges, 1):
            if guard := guards.get(f"{shaft['id']}:{edge['at']}:{part}"):
                edge["guard"] = guard
        windows, passages = [], []
        by_wall = {w["id"]: w for w in walls}
        for opening in geometry["openings"]:
            wall = by_wall.get(str(opening["wall_segment_id"]))
            if wall is None:
                continue
            line = opening_line(wall["source"], opening)
            sill = wall["base"] + 1000 * float(opening.get("sill_height_m") or 0)
            head = sill + 1000 * float(opening["height_m"])
            access = (opening.get("properties") or {}).get("stair_access") or {}
            if str(access.get("stair_shaft_id")) == str(shaft["id"]):
                others = unary_union([w["band"] for w in walls if w["base"] == wall["base"] and w["id"] != wall["id"]
                                      and not w["band"].buffer(1.0).covers(line)])
                clear = max((part.length for part in _segments(line.difference(others))), default=0.0)
                passages.append({"opening_id": str(opening["id"]), "level_mm": wall["base"],
                                 "width_mm": _level(line.length), "clear_mm": _level(clear), "line_mm": _line(line)})
            elif sill > wall["base"] and line.distance(turn) <= wall["thick"] / 2 + WALL_GAP:
                beside = turn.buffer(wall["thick"] / 2 + WALL_GAP + 1, join_style="mitre").intersection(line)
                if beside.length > MIN_EDGE and head > turn_level:
                    windows.append({"opening_id": str(opening["id"]), "sill_mm": sill, "head_mm": head,
                                    "above_landing_mm": _level(sill - turn_level), "width_mm": _level(line.length),
                                    "slab_crosses": sill < turn_level and head > turn_level - LANDING_SLAB,
                                    "line_mm": _line(line),
                                    **({"guard": guards[str(opening["id"])]} if str(opening["id"]) in guards else {})})
        # The calculated thickness of this Run, or the one of the 3D model when the Run has none.
        design = structures.get(str(shaft["id"]), {})
        waist, slab = float(design.get("waist_mm") or WAIST), float(design.get("landing_mm") or LANDING_SLAB)
        profile = stair["profile"]
        going, rise = float(stair["net_going_mm"]), float(stair["rise_mm"])
        rail_guard = guards.get(str(shaft["id"]))
        rails = [f[k] for f in stair["flights"] for k in ("outer_rail_centreline_mm", "inner_rail_centreline_mm") if f.get(k)]
        width = sum(math.dist(*f["risers"][0]["vertices_mm"][:2]) for f in stair["flights"]) / 2
        slope = math.hypot(going, rise)
        count = len(treads)
        row = {
            "shaft_id": str(shaft["id"]), "label": str(shaft.get("shaft_label") or "STAIR"),
            "geometry_sha256": stair["geometry_sha256"], "axes": _axes(stair), "stair": stair,
            "bottom_mm": bottom, "top_mm": top, "turn_mm": turn_level, "rise_mm": rise, "going_mm": going,
            "steps": steps, "edges": edges, "windows": windows, "passages": passages,
            "headroom": {"measured_mm": known.get("measured_mm"), "minimum_mm": known.get("minimum_mm"),
                         "status": known.get("status", "NEEDS_DATA"), "lowest": known.get("lowest")},
            "rail": {"height_mm": float(profile["rail_centreline_height_mm"]), "count": len(rails),
                     "gap_mm": rail_guard["infill"]["clear_gap_mm"] if rail_guard else _level(going - 1000 * BALUSTER_M),
                     **({"guard": rail_guard} if rail_guard else {}),
                     "length_m": round(sum(math.dist(a, b) for rail in rails for a, b in pairwise(rail)) / 1000, 2)},
            "clear_width_mm": float(profile["clear_width_mm"]), "under_landing_mm": turn_level - slab - bottom,
            "design": design, "waist_mm": waist, "landing_mm": slab,
            "quantity": {"tread_m2": round(count * going * width / 1e6, 2),
                         "riser_m2": round(len(steps) * rise * width / 1e6, 2), "landing_m2": round(turn.area / 1e6, 2),
                         "concrete_m3": round((width * count * (slope * waist + going * rise / 2)
                                               + turn.area * slab) / 1e9, 2)},
        }
        row["walls"] = [w for w in walls if w["band"].distance(ring) <= WALL_GAP]
        row["open"] = _open(row)
        rows.append(row)
    return rows


def _open(row: Row) -> list[Row]:
    found: list[Row] = [{"code": "edge_guard", "value": e["length_mm"] / 1000, "unit": "m"} for e in row["edges"]
                        if "guard" not in e]
    found += [{"code": "window_guard", "value": w["above_landing_mm"], "unit": "mm"} for w in row["windows"]
              if w["above_landing_mm"] < GUARD_DRAFT and "guard" not in w]
    designed = sum("guard" in part for part in (*row["edges"], *row["windows"], row["rail"]))
    if designed:
        found.append({"code": "guard_review", "value": designed, "unit": "place"})
    if row["rail"]["gap_mm"] > GAP_DRAFT:
        found.append({"code": "rail_gap", "value": row["rail"]["gap_mm"], "unit": "mm"})
    found += [{"code": "narrow_access", "value": p["clear_mm"], "unit": "mm"} for p in row["passages"]
              if p["clear_mm"] < row["clear_width_mm"] - 0.5]
    if row["headroom"]["measured_mm"] is None:
        found.append({"code": "headroom", "value": None, "unit": "mm"})
    if not row["design"].get("passed"):
        found.append({"code": "structure", "value": row["quantity"]["concrete_m3"], "unit": "m3"})
    found.append({"code": "guard_price" if designed else "not_in_bill", "value": row["rail"]["length_m"], "unit": "m"})
    return found
