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


def level_dimensions(marks: Sequence[float]) -> list[SectionDimension]:
    return _chain("level_step", marks)
