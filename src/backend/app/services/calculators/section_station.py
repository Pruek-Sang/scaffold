"""Choose a building-section station that does not run inside a parallel wall.

A cut that follows the length of a wall fills the whole bay with solid wall and
hides the rooms, floors and openings the section is meant to show.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

RULE = "clear_of_parallel_walls/1"
FACE_CLEARANCE_M = 0.2
_TOLERANCE_M = 1e-6


@dataclass(frozen=True)
class CrossWall:
    """A wall parallel to the cut: its position across the cut and its thickness, in metres."""

    station_m: float
    thickness_m: float


@dataclass(frozen=True)
class OpenArea:
    """A parking, terrace or balcony: its range across the cut and its length along it."""

    low_m: float
    high_m: float
    length_m: float


def clear_section_station(
    preferred_m: float, limits_m: tuple[float, float], walls: Iterable[CrossWall],
    open_areas: Iterable[OpenArea] = (),
) -> float:
    """Keep the preferred station when it is clear, otherwise use the better nearest clear side.

    The better side crosses less open area, then lies closer. The preferred
    station stays unchanged when neither side has a clear place inside the limits.
    """
    low, high = limits_m
    if not all(math.isfinite(value) for value in (preferred_m, low, high)) or low >= high:
        raise ValueError("section station needs finite building limits")
    bands = sorted(
        (wall.station_m - reach, wall.station_m + reach)
        for wall in walls for reach in (wall.thickness_m / 2 + FACE_CLEARANCE_M,)
    )
    merged: list[tuple[float, float]] = []
    for first, last in bands:
        if merged and first <= merged[-1][1] + _TOLERANCE_M:
            merged[-1] = merged[-1][0], max(merged[-1][1], last)
        else:
            merged.append((first, last))
    blocked = next((band for band in merged
                    if band[0] + _TOLERANCE_M < preferred_m < band[1] - _TOLERANCE_M), None)
    if blocked is None:
        return preferred_m
    sides = [side for side in blocked if low < side < high]
    if not sides:
        return preferred_m
    areas = list(open_areas)

    def rank(side: float) -> tuple[float, float, float]:
        crossed = sum(area.length_m for area in areas if area.low_m < side < area.high_m)
        return round(crossed, 4), round(abs(side - preferred_m), 6), side

    return min(sides, key=rank)
