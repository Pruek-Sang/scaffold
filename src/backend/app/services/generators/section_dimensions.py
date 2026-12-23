"""Dimension chains of a building section: grid bays, their total and the level steps.

Values come from the frozen Civil V2 grid, floor levels and the geometry that
the section already cuts. Runs without that grid keep their earlier drawing.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

Point = tuple[float, float]

SAME_LEVEL_MM = 1.0
# Two level labels closer than this would print on top of each other.
LEVEL_LABEL_GAP_MM = 500.0
# Spans measured upwards. Every other kind runs along the cut.
UPRIGHT_KINDS = frozenset({"level_step", "vehicle_clear"})
# Wall material at this height closes the way for a vehicle.
_VEHICLE_HEAD_MM = 2000.0
_MIN_EXPOSED_MM = 50.0

Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class SectionDimension:
    """One measured span: stations for a grid span, elevations for a level step (mm)."""

    kind: str
    first_mm: float
    second_mm: float
    text: str

    @property
    def middle_mm(self) -> float:
        return (self.first_mm + self.second_mm) / 2


@dataclass(frozen=True)
class VehicleClearance:
    """Lowest cut member over a parking floor, and the station where it is open below."""

    underside_mm: float
    station_mm: float
    member: str


def vehicle_clearance(
    span: tuple[float, float], floor_level: float, beams: Iterable[tuple[str, Bounds]],
    walls: Iterable[Bounds], slabs: Iterable[Bounds],
) -> VehicleClearance | None:
    """Measure the free height over a parking floor on the cut.

    The limit is a beam, the wall over an open vehicle side or the slab. A beam
    that sits on a closed wall does not count. No value is given when none of
    these is cut above, such as under a light roof.
    """
    walls = list(walls)
    heads = [("OPENING HEAD", wall) for wall in walls if wall[1] >= floor_level + _VEHICLE_HEAD_MM]
    closed = sorted((wall[0], wall[2]) for wall in walls
                    if wall[1] < floor_level + _VEHICLE_HEAD_MM < wall[3])

    def exposed(bounds: Bounds) -> tuple[float, float] | None:
        cursor, right = max(span[0], bounds[0]), min(span[1], bounds[2])
        free: list[tuple[float, float]] = []
        for first, last in closed:
            if last <= cursor or first >= right:
                continue
            free.append((cursor, first))
            cursor = max(cursor, last)
        free.append((cursor, right))
        best = max(free, key=lambda item: item[1] - item[0])
        return best if best[1] - best[0] >= _MIN_EXPOSED_MM - SAME_LEVEL_MM else None

    found = []
    for order, members in enumerate(([*beams, *heads], [("SLAB", bounds) for bounds in slabs])):
        for name, bounds in members:
            if bounds[1] <= floor_level + SAME_LEVEL_MM or (part := exposed(bounds)) is None:
                continue
            # Measure a beam below itself. A slab is measured away from the room name.
            share = 0.5 if order == 0 else 0.25
            found.append((round(bounds[1], 3), order, name, part[0] + share * (part[1] - part[0])))
    if not found:
        return None
    underside, _, name, station = min(found)
    return VehicleClearance(underside, station, name)


def section_dimension_grids(spec: dict[str, Any]) -> list[dict[str, Any]] | None:
    architecture = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    return (architecture.get("ancillary_geometry") or {}).get("structural_grids_v2") or None


def grid_stations(rows: Iterable[dict[str, Any]], start: Point, unit: Point, length: float) -> list[float]:
    """Stations where the finite cut crosses a structural grid line."""
    found: set[float] = set()
    for row in rows:
        axis = row.get("axis_direction")
        if axis not in {"X", "Y"} or not str(row.get("axis_label") or "").strip():
            continue
        index = 0 if axis == "X" else 1
        if abs(unit[index]) <= 1e-8:
            continue
        station = (float(row["position_m"]) * 1000 - start[index]) / unit[index]
        if math.isfinite(station) and -1e-6 <= station <= length + 1e-6:
            found.add(round(max(0.0, min(length, station)), 3))
    return sorted(found)


def _metres(values: Sequence[float]) -> list[str]:
    """Use one precision for a chain so that the printed parts add up to the printed total."""
    exact = all(abs(value / 10 - round(value / 10)) < 0.05 for value in values)
    return [f"{value / 1000:.{2 if exact else 3}f}" for value in values]


def _chain(kind: str, marks: Sequence[float], total: str | None = None) -> list[SectionDimension]:
    spans = list(zip(marks, marks[1:], strict=False))
    if not spans:
        return []
    kinds = [kind] * len(spans)
    if total is not None and len(spans) > 1:
        spans.append((marks[0], marks[-1]))
        kinds.append(total)
    texts = _metres([high - low for low, high in spans])
    return [SectionDimension(name, low, high, text)
            for name, (low, high), text in zip(kinds, spans, texts, strict=True)]


def grid_dimensions(stations: Sequence[float]) -> list[SectionDimension]:
    return _chain("grid_bay", sorted(stations), "grid_total")


def section_levels(
    floor_levels: Iterable[float], wall_head: float | None, roof_cut: float | None,
) -> tuple[list[float], bool]:
    """Return the level marks and whether the wall head is one of them."""
    marks: list[float] = []
    for level in (0.0, *floor_levels, *(() if roof_cut is None else (roof_cut,))):
        if all(abs(level - mark) > SAME_LEVEL_MM for mark in marks):
            marks.append(level)
    shown = wall_head is not None and all(abs(wall_head - mark) >= LEVEL_LABEL_GAP_MM for mark in marks)
    if shown and wall_head is not None:
        marks.append(wall_head)
    return sorted(marks), shown


def vehicle_dimension(floor_level: float, clearance: VehicleClearance) -> SectionDimension:
    (text,) = _metres([clearance.underside_mm - floor_level])
    return SectionDimension("vehicle_clear", floor_level, clearance.underside_mm, text)


def level_dimensions(marks: Sequence[float]) -> list[SectionDimension]:
    return _chain("level_step", marks)
