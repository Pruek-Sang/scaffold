"""Shared preliminary stair guard solids for the scene preview and IFC.

The flight solver owns the seated post axes. Section sizes follow the existing
draft IFC family. All coordinates are in metres in the project frame.
"""
from __future__ import annotations

from itertools import pairwise
import math
from typing import Any

END_POST_M = .045
BALUSTER_M = .020
HANDRAIL_WIDTH_M = .045


def guard_members(rail: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build vertical posts and sloping, vertically cut bars at their actual ends."""
    points = rail.get("points_m") or []
    height = rail.get("height_m", .90)
    if (type(height) not in (int, float) or not math.isfinite(height) or height <= 0
            or len(points) < 2 or any(len(p) != 3 or not all(
                type(v) in (int, float) and math.isfinite(v) for v in p) for p in points)):
        raise ValueError(f"Invalid stair rail dimensions or axis: {rail.get('id')}")
    posts: list[dict[str, Any]] = []
    bars: list[dict[str, Any]] = []
    for i, (x, y, z) in enumerate(points):
        size = END_POST_M if i in (0, len(points) - 1) else BALUSTER_M
        posts.append({"origin_m": (x, y, z - height), "width_m": size, "height_m": height})
    for a, b in pairwise(points):
        dx, dy, dz = (q - p for p, q in zip(a, b, strict=True))
        run = math.hypot(dx, dy)
        if run < .0001:
            raise ValueError(f"Invalid stair rail span: {rail.get('id')}")
        ux, uy = dx / run, dy / run
        # The two faces meet at the same station even on a sloped flight.
        for width, depth, offset in ((HANDRAIL_WIDTH_M, .050, -.025), (.024, .024, -height / 2)):
            bars.append({
                "origin_m": (a[0] - uy * width / 2, a[1] + ux * width / 2, a[2] + offset),
                "run_dir_xy": (ux, uy), "width_m": width,
                "profile_sz_m": [[0., 0.], [run, dz], [run, dz + depth], [0., depth]],
            })
        # Long legacy segments have no intervening nosings. Preserve their
        # interpolated infill. Solved flights already provide a post on each step.
        for j in range(1, int(rail.get("bars_between") or 0) + 1):
            # Each extra bar stands on the lower of the two treads it is between.
            f, foot = j / (int(rail["bars_between"]) + 1), min(a[2], b[2]) - height
            posts.append({"origin_m": (a[0] + dx * f, a[1] + dy * f, foot),
                          "width_m": BALUSTER_M, "height_m": a[2] + dz * f - foot})
        if not rail.get("seated"):
            divisions = max(1, int(round(math.hypot(run, dz) / .25)))
            for j in range(1, divisions):
                f = j / divisions
                posts.append({"origin_m": (a[0] + dx * f, a[1] + dy * f, a[2] + dz * f - height),
                              "width_m": BALUSTER_M, "height_m": height})
    return posts, bars
