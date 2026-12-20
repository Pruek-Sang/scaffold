"""Compare every measured pipe axis with every other pipe and with every modelled body.

This review reads the stored XYZ axes only. It does not trust the design step that made them.
A joint is a place where one pipe ends on a stored vertex of another. A vertical pipe through a
slab, a ceiling or the roof is a penetration that needs a sleeve. Every other overlap of two
nominal bodies is a clash.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import combinations, pairwise
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box

from .axis_distances import XYZ, prism_distance, segment_distance
from .pipe_axis_review import _intersection, _Prism, _structural_prisms

VERSION = "scaffold.pipe_route_review/1"
SLEEVED = frozenset({"slabs", "ceilings"})
JOINT_M = 1e-3
FITTING_M = 0.011  # Length beyond the two nominal radii that belongs to the fitting of a joint.
LIMITS = ["outside_diameters_and_fittings", "sleeves_and_fire_stopping", "hangers_and_supports",
          "cable_and_conduit_routes", "site_levels_and_septic_tank_invert", "engineer_approval"]


@dataclass(frozen=True)
class _Profile(_Prism):
    origin: XYZ
    direction: tuple[float, float]
    local: _Prism


@dataclass(frozen=True)
class _RainPipe(_Prism):
    start: XYZ
    end: XYZ
    radius: float


def _roof_body(part: dict[str, Any]) -> _Prism:
    """Keep a broad-phase footprint plus the original profile or nominal rainwater axis."""
    kind, identity = part["kind"], part["id"]
    x, y, z = part["origin_m"]
    if kind == "rain_pipe":
        r, length = part["radius_m"], part["length_m"]
        dx, dy, dz = part["direction"]
        u, v, w = x + length * dx, y + length * dy, z + length * dz
        if r <= 0 or length <= 0 or not math.isclose(math.hypot(dx, dy, dz), 1, abs_tol=1e-6):
            raise ValueError("Invalid rain pipe dimensions")
        bounds = box(min(u, x) - r, min(v, y) - r, max(u, x) + r, max(v, y) + r)
        return _RainPipe(kind, identity, bounds, min(z, w) - r, max(z, w) + r, (x, y, z), (u, v, w), r)
    ux, uy = part["direction_xy"]
    if not math.isclose(math.hypot(ux, uy), 1, abs_tol=1e-6):
        raise ValueError("Invalid roof member direction")
    width = part["width_m"]
    local = _Prism(kind, identity, Polygon(part["profile_sz_m"]), 0.0, width)
    lo, bottom, hi, top = local.footprint.bounds
    footprint = Polygon([(x + s * ux + t * uy, y + s * uy - t * ux)
                         for s, t in ((lo, 0), (lo, width), (hi, width), (hi, 0))])
    return _Profile(kind, identity, footprint, z + bottom, z + top, (x, y, z), (ux, uy), local)


def body_distance(a: XYZ, b: XYZ, body: _Prism) -> tuple[float, XYZ, XYZ]:
    """Return the gap and both WCS witnesses. Rain pipe ends include the nominal fitting radius."""
    if isinstance(body, _RainPipe):
        gap, p, q = segment_distance(a, b, body.start, body.end)
        if gap <= body.radius:
            return 0.0, p, p
        ratio = body.radius / gap
        return gap - body.radius, p, (q[0] + (p[0] - q[0]) * ratio, q[1] + (p[1] - q[1]) * ratio,
                                       q[2] + (p[2] - q[2]) * ratio)
    if not isinstance(body, _Profile):
        return prism_distance(a, b, body, _intersection(a, b, body))
    ox, oy, oz = body.origin
    ux, uy = body.direction

    def local(point: XYZ) -> XYZ:
        dx, dy = point[0] - ox, point[1] - oy
        return dx * ux + dy * uy, point[2] - oz, dx * uy - dy * ux

    def world(point: XYZ) -> XYZ:
        s, z, t = point
        return ox + s * ux + t * uy, oy + s * uy - t * ux, oz + z

    start, end = local(a), local(b)
    gap, p, q = prism_distance(start, end, body.local, _intersection(start, end, body.local))
    return gap, world(p), world(q)


def route_solids(scene: dict[str, Any], panel: dict[str, Any] | None) -> list[_Prism]:
    """Every modelled body a pipe must avoid, with the panel and the open part of doors and windows."""
    solids = _structural_prisms(scene)
    solids.extend(_roof_body(part) for part in scene.get("roof_details") or [])
    for row in scene.get("king_posts") or []:
        dx, dy = row["width_m"] / 2, row["depth_m"] / 2
        solids.append(_Prism("king_posts", row["id"], Polygon([
            (row["x_m"] + sx * dx, row["y_m"] + sy * dy) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]), row["z_bottom_m"], row["z_top_m"]))
    walls = {row["id"]: row["thickness_m"] for row in scene.get("walls") or []}
    for row in scene.get("openings") or []:
        angle, half = math.radians(row["angle_deg"]), row["width_m"] / 2
        dx, dy = math.cos(angle) * half, math.sin(angle) * half
        x, y = row["center_m"]
        shape = LineString([(x - dx, y - dy), (x + dx, y + dy)]).buffer(
            walls[row["host_wall_id"]] / 2, cap_style="flat")
        solids.append(_Prism("openings", row["id"], shape, row["z_bottom_m"], row["z_bottom_m"] + row["height_m"]))
    review = (panel or {}).get("placement_review") or {}
    if panel and review.get("cabinet_xy_m"):
        solids.append(_Prism("cabinet", panel["panel_id"], Polygon(review["cabinet_xy_m"]),
                             review["bottom_z_m"], review["top_z_m"]))
        if review.get("working_xy_m"):
            floor = next(s["elevation_m"] for s in scene["storeys"] if s["id"] == review["floor_id"])
            solids.append(_Prism("panel_work_area", panel["panel_id"], Polygon(review["working_xy_m"]),
                                 floor, review["top_z_m"]))
    if len({(s.category, s.identity) for s in solids}) != len(solids):
        raise ValueError("Duplicate coordination solid")
    return solids


def cut_at_joint(points: list[XYZ], joint: XYZ, margin: float) -> list[XYZ]:
    """Cut a path, which ends at its joint, where it enters the body of the joined pipe."""
    result = [points[0]]
    for a, b in pairwise(points):
        if math.dist(b, joint) >= margin:
            result.append(b)
            continue
        if math.dist(a, joint) > margin:
            low, high = 0.0, 1.0
            for _ in range(40):
                mid = (low + high) / 2
                at = tuple(p + (q - p) * mid for p, q in zip(a, b, strict=True))
                low, high = (mid, high) if math.dist(at, joint) >= margin else (low, mid)
            result.append((a[0] + (b[0] - a[0]) * low, a[1] + (b[1] - a[1]) * low, a[2] + (b[2] - a[2]) * low))
        break
    return result


def _shared_joints(first: list[XYZ], second: list[XYZ]) -> list[XYZ]:
    """Only a terminal on an explicit vertex can define a common fitting."""
    joints: list[XYZ] = []
    for own, other in ((first, second), (second, first)):
        for point in (own[0], own[-1]):
            if (any(math.dist(point, p) <= JOINT_M for p in other)
                    and not any(math.dist(point, p) <= JOINT_M for p in joints)):
                joints.append(point)
    return joints


def _leg_clash(
    a: XYZ, b: XYZ, c: XYZ, d: XYZ, shared: list[XYZ], need: float,
) -> tuple[float, XYZ, XYZ] | None:
    """Test the whole leg pair first. Exempt only the two arms of an actual fitting."""
    gap, p, q = segment_distance(a, b, c, d)
    if gap >= need - 1e-6:
        return None
    for joint in shared:
        if min(math.dist(joint, a), math.dist(joint, b)) > JOINT_M:
            continue
        if min(math.dist(joint, c), math.dist(joint, d)) > JOINT_M:
            continue
        # Two arms leaving the junction along the same ray are duplicate pipe, even for a short stub.
        left, right = (b, a) if math.dist(joint, a) <= JOINT_M else (a, b)
        far, near = (d, c) if math.dist(joint, c) <= JOINT_M else (c, d)
        u = [x - y for x, y in zip(left, right, strict=True)]
        v = [x - y for x, y in zip(far, near, strict=True)]
        if math.fsum(x * y for x, y in zip(u, v, strict=True)) >= (
            1 - 1e-9
        ) * math.dist(left, right) * math.dist(far, near):
            return gap, p, q
        if math.dist(far, near) > math.dist(left, right):
            left, right, far, near = far, near, left, right
        trimmed = cut_at_joint([left, right], joint, need + FITTING_M)
        if len(trimmed) < 2:
            return None
        gap, p, q = segment_distance(trimmed[0], trimmed[1], far, near)
        if gap >= need - 1e-6:
            return None
        if left == c or left == d:
            p, q = q, p
        break
    return gap, p, q


def _outside_mm(pipe: dict[str, Any]) -> float:
    value = pipe.get("outer_diameter_mm", pipe["dn_mm"])
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid pipe outside diameter for {pipe['id']}")
    return float(value)


def _leg_at(points: list[XYZ], place: XYZ) -> int:
    gaps = [segment_distance(place, place, a, b)[0] for a, b in pairwise(points)]
    return gaps.index(min(gaps))


def _roof_crossings(pipe: dict[str, Any], planes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Vertical legs that pass through a roof face."""
    found = []
    for leg, (a, b) in enumerate(pairwise(pipe["points"])):
        if a[:2] != b[:2]:
            continue
        for plane in planes:
            nx, ny, nz = plane.get("normal") or (0, 0, 0)
            if abs(nz) < 1e-9 or not Polygon(plane["polygon_m"]).covers(Point(a[:2])):
                continue
            x, y, z = plane["vertices_wcs_m"][0]
            level = z - (nx * (a[0] - x) + ny * (a[1] - y)) / nz
            # A stored vertex can lie exactly in the face. Require opposite sides,
            # so a vent ending at the face or turning back does not count.
            legs = [leg]
            if b[2] == level and leg + 2 < len(pipe["points"]):
                after = pipe["points"][leg + 2]
                if after[:2] != b[:2] or (a[2] - level) * (after[2] - level) >= 0:
                    continue
                legs.append(leg + 1)
            elif not min(a[2], b[2]) < level < max(a[2], b[2]):
                continue
            found.append({"pipe_id": pipe["id"], "leg": leg, "legs": legs, "category": "roof_planes",
                          "element_id": plane["id"], "xyz_m": [a[0], a[1], level]})
    return found


def review_routes(scene: dict[str, Any], panel: dict[str, Any] | None) -> dict[str, Any]:
    """Test all pairs. Each clash names both bodies, the legs, the place and the missing distance."""
    pipes = scene["sanitary"]["pipes"]
    if len({pipe["id"] for pipe in pipes}) != len(pipes):
        raise ValueError("Duplicate pipe identity")
    if any(len(pipe["points"]) < 2 or not math.isfinite(pipe["dn_mm"]) or pipe["dn_mm"] <= 0
           or any(len(point) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in point)
                  for point in pipe["points"]) for pipe in pipes):
        raise ValueError("A route review requires complete XYZ axes")
    solids = route_solids(scene, panel)
    clashes: list[dict[str, Any]] = []
    joints: list[dict[str, Any]] = []
    sleeves: list[dict[str, Any]] = []
    last_sleeve: dict[tuple[str, str, str], dict[str, Any]] = {}
    tested_pairs = tested_solids = tested_legs = 0
    leg_counts = [len(pipe["points"]) - 1 for pipe in pipes]
    sizes = {pipe["id"]: _outside_mm(pipe) for pipe in pipes}
    for first, second in combinations(pipes, 2):
        need = (sizes[first["id"]] + sizes[second["id"]]) / 2000
        systems = {first.get("system"), second.get("system")}
        if len(systems) == 1 or systems <= {"drain", "waste", "soil", "vent"}:
            shared = _shared_joints(first["points"], second["points"])
        else:
            shared = []
        joints += [{"id": f"joint:{first['id']}:{second['id']}:{index}",
                    "diameters_mm": [sizes[first["id"]], sizes[second["id"]]],
                    "pipe_ids": [first["id"], second["id"]], "xyz_m": list(place),
                    "reason": "compatible endpoint on stored vertex",
                    "legs": [_leg_at(pipe["points"], place) for pipe in (first, second)]} for index, place in enumerate(shared)]
        tested_pairs += 1
        for i, (a, b) in enumerate(pairwise(first["points"])):
            for j, (c, d) in enumerate(pairwise(second["points"])):
                tested_legs += 1
                clash = _leg_clash(a, b, c, d, shared, need)
                if clash is not None:
                    gap, p, q = clash
                    clashes.append({
                        "kind": "pipe", "pipe_id": first["id"], "leg": i,
                        "other_pipe_id": second["id"], "other_leg": j,
                        "xyz_m": list(p), "other_xyz_m": list(q), "axis_gap_m": gap, "required_gap_m": need})
    for pipe in pipes:
        radius = sizes[pipe["id"]] / 2000
        for leg, (a, b) in enumerate(pairwise(pipe["points"])):
            upright = a[:2] == b[:2]
            path = Point(a[:2]) if upright else LineString([a[:2], b[:2]])
            for body in solids:
                tested_solids += 1
                if path.distance(body.footprint) >= radius:
                    continue
                gap, p, q = body_distance(a, b, body)
                if gap >= radius - 1e-6:
                    continue
                row = {"pipe_id": pipe["id"], "leg": leg, "category": body.category, "element_id": body.identity,
                       "xyz_m": list(p)}
                if upright and body.category in SLEEVED:
                    # An OD can touch the same floor on both sides of a stored
                    # vertex. Keep both leg witnesses on one continuous crossing.
                    key = (pipe["id"], body.category, body.identity)
                    prior = last_sleeve.get(key)
                    if prior and prior["legs"][-1] + 1 == leg and prior["xyz_m"][:2] == list(a[:2]):
                        prior["legs"].append(leg)
                    else:
                        crossing = {**row, "legs": [leg]}
                        last_sleeve[key] = crossing
                        sleeves.append(crossing)
                else:
                    clashes.append({"kind": "body", **row, "other_xyz_m": list(q), "axis_gap_m": gap,
                                    "required_gap_m": radius})
        sleeves += _roof_crossings(pipe, scene.get("roof_planes") or [])
    for sleeve in sleeves:
        sleeve["id"] = f"sleeve:{sleeve['pipe_id']}:{sleeve['leg']}:{sleeve['category']}:{sleeve['element_id']}"
        sleeve["diameters_mm"] = [sizes[sleeve["pipe_id"]]]
    return {
        "schema": VERSION, "run_id": scene["lineage"]["design_run_id"],
        "source_model_hash": scene["sanitary"]["model_hash"],
        "scope": "PRELIMINARY / NOT FOR CONSTRUCTION",
        "pipe_pairs": {"expected": len(pipes) * (len(pipes) - 1) // 2, "tested": tested_pairs},
        "leg_pairs": {"expected": (sum(leg_counts) ** 2 - sum(n * n for n in leg_counts)) // 2,
                      "tested": tested_legs},
        "diameter_basis": {p["id"]: "outside" if "outer_diameter_mm" in p else "nominal" for p in pipes},
        "leg_solid_tests": {"expected": sum(len(p["points"]) - 1 for p in pipes) * len(solids),
                            "tested": tested_solids},
        "joints": joints, "penetrations": sleeves, "clashes": clashes, "limits": LIMITS,
    }
