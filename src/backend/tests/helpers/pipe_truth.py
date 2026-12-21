"""Measure the stored pipe axes of one run without the product's own distance code.

Every axis is sampled every 5 mm. The sampled points of each pair, and of each pipe and each
structural body, are compared directly. The check knows nothing about how a route was designed.
"""
from itertools import combinations, pairwise
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

STEP_M = 0.005
SLEEVED = {"slabs", "ceilings"}


def _samples(points):
    rows, upright = [], []
    for a, b in pairwise(points):
        count = max(2, math.ceil(math.dist(a, b) / STEP_M) + 1)
        rows.append(np.linspace(a, b, count))
        upright += [a[:2] == b[:2]] * count
    return np.vstack(rows), np.array(upright)


def _bodies(scene):
    def rectangle(x, y, width, depth):
        return Polygon([(x + i * width / 2, y + j * depth / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

    for kind in ("beams", "roof_tie_beams"):
        for row in scene[kind]:
            axis = LineString([row["start_m"][:2], row["end_m"][:2]])
            yield kind, row["id"], axis.buffer(row["width_m"] / 2, cap_style="flat"), row["top_z_m"] - row["depth_m"], row["top_z_m"]
    for kind in ("columns", "pedestals"):
        for row in scene[kind]:
            yield (kind, row["id"], rectangle(row["x_m"], row["y_m"], row["width_m"], row["depth_m"]),
                   row["z_bottom_m"], row["z_bottom_m"] + row["height_m"])
    for row in scene["king_posts"]:
        yield ("king_posts", row["id"], rectangle(row["x_m"], row["y_m"], row["width_m"], row["depth_m"]),
               row["z_bottom_m"], row["z_top_m"])
    for row in scene["foundations"]:
        yield ("foundations", row["id"], rectangle(*row["center_m"], row["width_m"], row["length_m"]),
               row["top_z_m"] - row["depth_m"], row["top_z_m"])
    for kind in ("slabs", "ceilings"):
        for row in scene[kind]:
            yield (kind, row["id"], Polygon(row["exterior_m"], row["holes_m"]),
                   row["z_top_m"] - row["thickness_m"], row["z_top_m"])


def _joints(first, second):
    """Points where one pipe ends on a stored vertex of the other."""
    found = []
    for own, other in ((first, second), (second, first)):
        for end in (own[0], own[-1]):
            found += [end for point in other if math.dist(end, point) <= 1e-3]
    return found


def check_pipes(scene):
    """Return counts of everything that was compared and the name of every overlap."""
    pipes = scene["sanitary"]["pipes"]
    missing = [pipe["id"] for pipe in pipes for point in pipe["points"] if point[2] is None]
    assert not missing, f"{len(missing)} measured route points have no height"
    assert not scene["sanitary"]["schematic_ids"] and len({pipe["id"] for pipe in pipes}) == len(pipes) > 1
    axes = {pipe["id"]: _samples(pipe["points"]) for pipe in pipes}
    radius = {pipe["id"]: pipe.get("outer_diameter_mm", pipe["dn_mm"]) / 2000 for pipe in pipes}
    systems = {pipe["id"]: pipe.get("system") for pipe in pipes}
    leg_pairs = 0
    points = {pipe["id"]: pipe["points"] for pipe in pipes}
    overlaps, joints, pairs = [], 0, 0
    for a, b in combinations(axes, 2):
        pairs += 1
        need = radius[a] + radius[b]
        own, other = axes[a][0], axes[b][0]
        leg_pairs += (len(points[a]) - 1) * (len(points[b]) - 1)
        shared = _joints(points[a], points[b]) if (
            systems[a] == systems[b] or {systems[a], systems[b]} <= {"drain", "waste", "soil", "vent"}
        ) else []
        joints += bool(shared)
        for joint in shared:
            # The two bodies meet inside the fitting. Anywhere else they must stay apart.
            own = own[np.linalg.norm(own - joint, axis=1) > need + 0.02]
        closest = min((float(np.sqrt(((other[None] - part[:, None]) ** 2).sum(2)).min())
                       for part in np.array_split(own, len(own) // 400 + 1) if len(part)), default=math.inf)
        if closest < need - 0.0005:
            overlaps.append(f"{a} and {b} are {closest:.4f} m apart and need {need:.4f} m")
    sleeves, bodies = 0, list(_bodies(scene))
    assert len(bodies) > 20
    for name, (own, upright) in axes.items():
        flat = shapely.points(own[:, :2])
        for kind, identity, shape, bottom, top in bodies:
            level = np.maximum(0, np.maximum(bottom - own[:, 2], own[:, 2] - top))
            gap = np.hypot(shapely.distance(shape, flat), level)
            touching = gap < radius[name] - 0.0005
            if kind in SLEEVED:
                sleeves += bool((touching & upright).any())
                touching &= ~upright
            if touching.any():
                overlaps.append(f"{name} and {kind} {identity}: {float(gap[touching].min()):.4f} m")
    return {"pipes": len(pipes), "points": sum(len(p) for p in points.values()), "pairs": pairs, "leg_pairs": leg_pairs,
            "joints": joints, "sleeves": sleeves, "bodies": len(bodies), "overlaps": overlaps,
            "lengths": {name: math.fsum(math.dist(p, q) for p, q in pairwise(axis)) for name, axis in points.items()}}
