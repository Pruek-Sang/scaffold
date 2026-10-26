"""Bounded joint placement of measured power-label ink, without source access."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence


Bounds = tuple[float, float, float, float]


@dataclass(frozen=True)
class PowerLabelCandidate:
    position: tuple[float, float]
    right_aligned: bool
    bounds: Bounds


@dataclass(frozen=True)
class PowerLabelRequest:
    source_id: str
    anchor: tuple[float, float]
    candidates: tuple[PowerLabelCandidate, ...]


class PowerLabelLayoutOverflow(ValueError):
    """Valid ink cannot be placed within the bounded inline layout."""


def ink_conflicts(left: Bounds, right: Bounds, clearance: float) -> bool:
    return not (
        left[2] < right[0] - clearance or left[0] > right[2] + clearance
        or left[3] < right[1] - clearance or left[1] > right[3] + clearance
    )


def place_power_labels(
    requests: Sequence[PowerLabelRequest],
    fixed_ink: Sequence[Bounds],
    *,
    clearance: float = 100.0,
    max_search_steps: int = 50_000,
) -> dict[str, PowerLabelCandidate]:
    """Return a complete plan or fail; never accept a least-conflicting overlap."""
    if not math.isfinite(clearance) or clearance < 0 or max_search_steps < 1:
        raise ValueError("Invalid power-label clearance or search budget")
    if len({row.source_id for row in requests}) != len(requests):
        raise ValueError("Duplicate power-label source device ID")
    for row in requests:
        if not row.source_id or not all(math.isfinite(value) for value in row.anchor):
            raise ValueError("Invalid power-label source device or anchor")
        if any(not all(math.isfinite(value) for value in candidate.position)
               for candidate in row.candidates):
            raise ValueError("Invalid power-label text position")
    for bound in [*fixed_ink, *(candidate.bounds for row in requests for candidate in row.candidates)]:
        if (not all(math.isfinite(value) for value in bound)
                or bound[0] >= bound[2] or bound[1] >= bound[3]):
            raise ValueError("Invalid measured power-label ink bounds")
    ordered = sorted(requests, key=lambda row: (row.anchor[1], row.anchor[0], row.source_id))
    choices = [tuple(candidate for candidate in row.candidates
                     if not any(ink_conflicts(candidate.bounds, box, clearance) for box in fixed_ink))
               for row in ordered]
    empty = [row.source_id for row, candidates in zip(ordered, choices) if not candidates]
    if empty:
        raise PowerLabelLayoutOverflow(f"Power annotation has no clear candidate: devices={empty}; use a detail/continuation")

    # Forward checking resolves dense neighbours jointly instead of committing a
    # greedy position that leaves later source devices unreadable.
    conflicts: dict[tuple[int, int, int], int] = {}
    for left, candidates in enumerate(choices):
        for index, candidate in enumerate(candidates):
            for right in range(len(choices)):
                if left != right:
                    conflicts[left, index, right] = sum(
                        1 << other for other, value in enumerate(choices[right])
                        if ink_conflicts(candidate.bounds, value.bounds, clearance)
                    )
    attempted = 0
    planned: dict[int, int] = {}

    def search(domains: dict[int, int]) -> bool:
        nonlocal attempted
        if not domains:
            return True
        current = min(domains, key=lambda key: (domains[key].bit_count(), key))
        options = [index for index in range(len(choices[current]))
                   if domains[current] & (1 << index)]
        options.sort(key=lambda index: (
            sum((mask & conflicts[current, index, key]).bit_count()
                for key, mask in domains.items() if key != current),
            index,
        ))
        for index in options:
            attempted += 1
            if attempted > max_search_steps:
                raise PowerLabelLayoutOverflow(
                    f"Power annotation search budget exceeded: device={ordered[current].source_id}, "
                    f"steps={max_search_steps}; use a detail/continuation"
                )
            remaining = {key: mask & ~conflicts[current, index, key]
                         for key, mask in domains.items() if key != current}
            if any(not mask for mask in remaining.values()):
                continue
            planned[current] = index
            if search(remaining):
                return True
            del planned[current]
        return False

    if not search({index: (1 << len(values)) - 1 for index, values in enumerate(choices)}):
        raise PowerLabelLayoutOverflow(
            f"Power annotations cannot all fit: devices={[row.source_id for row in ordered]}, "
            f"steps={attempted}; use a detail/continuation"
        )
    return {row.source_id: choices[index][planned[index]] for index, row in enumerate(ordered)}


def plan_power_labels_with_rails(
    requests: Sequence[PowerLabelRequest], fixed_ink: Sequence[Bounds], *,
    clearance: float = 100.0, max_search_steps: int = 5_000,
) -> tuple[dict[str, PowerLabelCandidate], frozenset[str]]:
    """Keep feasible inline labels; transfer constrained sources to paper rails.

    All transferred sources must still be drawn and independently checked by
    the caller. Deferred is not omitted, and does not waive rail capacity.
    """
    try:
        return place_power_labels(requests, fixed_ink, clearance=clearance,
                                  max_search_steps=max_search_steps), frozenset()
    except PowerLabelLayoutOverflow:
        pass
    feasible = [PowerLabelRequest(row.source_id, row.anchor, tuple(
        candidate for candidate in row.candidates
        if not any(ink_conflicts(candidate.bounds, box, clearance) for box in fixed_ink)
    )) for row in requests]
    deferred = {row.source_id for row in feasible if not row.candidates}
    remaining = [row for row in feasible if row.candidates]
    while remaining:
        try:
            return place_power_labels(remaining, (), clearance=clearance,
                                      max_search_steps=max_search_steps), frozenset(deferred)
        except PowerLabelLayoutOverflow:
            # Most constrained physical source first; UUID order is not a
            # layout decision. Retry the remaining labels jointly each time.
            selected = min(remaining, key=lambda row: (len(row.candidates), row.anchor[1], row.anchor[0], row.source_id))
            deferred.add(selected.source_id)
            remaining.remove(selected)
    return {}, frozenset(deferred)
