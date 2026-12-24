"""Solid portions of a compiled wall shared by the 3D view and the roof check."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, NamedTuple


class WallSpan(NamedTuple):
    """Distances along the host axis and elevations relative to the storey, in metres."""

    start: float
    end: float
    bottom: float
    height: float


def openings_by_host(openings: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for opening in openings:
        host = opening.get("host_wall_id")
        if host:
            grouped.setdefault(str(host), []).append(opening)
    return grouped


def solid_wall_spans(length: float, height: float, openings: Iterable[dict[str, Any]]) -> Iterator[WallSpan]:
    """Use the renderer's jamb, sill and lintel tolerances, also for a clipped view."""
    if length < 0.02 or height <= 0:
        return

    def jamb(start: float, end: float, adjacent: dict[str, Any]) -> WallSpan:
        # A short return beside an open terrace continues the curb to the corner.
        h = height
        if (end - start <= 0.30 and str(adjacent.get("opening_type")).lower() == "opening"
                and adjacent.get("opening_subtype") == "terrace_open_side"
                and float(adjacent.get("sill_m", 1.1)) <= 0.35):
            h = min(height, max(0.05, float(adjacent["sill_m"])))
        return WallSpan(start, end, 0.0, h)

    ordered = sorted(openings, key=lambda op: float(op.get("position_along_wall_m", 0.0)))
    if not ordered:
        yield WallSpan(0.0, length, 0.0, height)
        return
    cursor = 0.0
    for op in ordered:
        start = min(length, max(cursor, float(op.get("position_along_wall_m", 0.0))))
        end = min(length, start + float(op["width_m"]))
        if start - cursor > 0.01:
            yield jamb(cursor, start, op)
        if end - start > 0.01:
            sill = float(op.get("sill_m", 0.0))
            head = max(0.0, sill + float(op["height_m"]))
            if min(sill, height) > 0.01:
                yield WallSpan(start, end, 0.0, min(sill, height))
            if height - head > 0.015:
                yield WallSpan(start, end, head, height - head)
        cursor = max(cursor, end)
    if length - cursor > 0.01:
        yield jamb(cursor, length, ordered[-1])
