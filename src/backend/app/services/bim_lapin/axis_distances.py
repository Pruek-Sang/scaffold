"""Metric WCS axis distances, including end caps, vertical legs and polygon holes."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import TYPE_CHECKING

from shapely.geometry import Point

if TYPE_CHECKING:
    from .pipe_axis_review import _Prism

XYZ = tuple[float, float, float]


def _clip(x: float, lo: float = 0., hi: float = 1.) -> float:
    return min(hi, max(lo, x))


def _at(a: XYZ, b: XYZ, t: float) -> XYZ:
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]))


def _minimum(left: XYZ, right: XYZ) -> float:
    """Parameter of the closest point to the origin on a difference segment."""
    dx, dy, dz = right[0] - left[0], right[1] - left[1], right[2] - left[2]
    denom = dx * dx + dy * dy + dz * dz
    return _clip(-(left[0] * dx + left[1] * dy + left[2] * dz) / denom) if denom else 0.


def _diff(p: XYZ, q: XYZ) -> XYZ:
    return p[0] - q[0], p[1] - q[1], p[2] - q[2]


def segment_distance(a: XYZ, b: XYZ, c: XYZ, d: XYZ) -> tuple[float, XYZ, XYZ]:
    """Minimize against a finite 3-D segment. Projection clamps at either endpoint."""
    v = _diff(d, c)
    denom = sum(x*x for x in v)
    u0, u1 = (sum(x*y for x, y in zip(_diff(p, c), v, strict=True)) / denom if denom else 0.
              for p in (a, b))
    marks = [0., 1.]
    if u0 != u1:
        marks.extend(_clip((s - u0) / (u1 - u0)) for s in (0., 1.))
    best = (math.inf, a, c)
    for left, right in pairwise(sorted(set(marks))):
        p0, p1 = _at(a, b, left), _at(a, b, right)
        q0, q1 = (_at(c, d, _clip(u0 + (u1 - u0) * t)) for t in (left, right))
        t = _minimum(_diff(p0, q0), _diff(p1, q1))
        p, q = _at(p0, p1, t), _at(q0, q1, t)
        best = min(best, (math.dist(p, q), p, q))
    return best


def prism_distance(a: XYZ, b: XYZ, solid: _Prism, contact: XYZ | None) -> tuple[float, XYZ, XYZ]:
    """Exact axis gap for a vertical polygonal prism after the solid contact test.

    A non-intersecting segment attains its minimum at an endpoint over a face
    or at a boundary edge. A parallel segment over a face has the same distance
    at an endpoint or at the edge of that face.
    """
    if contact is not None:
        return 0., contact, contact
    low, high = solid.bottom, solid.top
    best = (math.inf, a, b)
    for p in (a, b):
        if solid.footprint.covers(Point(p[:2])):
            q = (p[0], p[1], _clip(p[2], low, high))
            best = min(best, (math.dist(p, q), p, q))
    for ring in (solid.footprint.exterior, *solid.footprint.interiors):
        for (x, y), (u, v) in pairwise(ring.coords):
            # A closest point in the interior of a vertical side may project
            # perpendicularly off a segment endpoint.
            length2 = (u-x)**2 + (v-y)**2
            if not length2:
                continue
            for p in (a, b):
                t = _clip(((p[0]-x)*(u-x) + (p[1]-y)*(v-y)) / length2)
                q = (x+t*(u-x), y+t*(v-y), _clip(p[2], low, high))
                best = min(best, (math.dist(p, q), p, q))
            for z in (low, high):
                best = min(best, segment_distance(a, b, (x, y, z), (u, v, z)))
            best = min(best, segment_distance(a, b, (x, y, low), (x, y, high)))
    return best
