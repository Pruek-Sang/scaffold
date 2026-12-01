"""Pure paper-space placement for readable sanitary fixture callouts.

This module only arranges already source-linked callouts after their anchors
have been projected into paper space.  It never reads a Brief, database, or
calculation result, so presentation cannot change engineering truth.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from .orthogonal_annotation_route import (
    AnnotationRouteRequest,
    AnnotationSearchBudget,
    Bounds,
    Point,
    Route,
    orthogonal_landing_route_hints,
)

AnnotationSide = Literal["left", "right", "top", "bottom"]
SANITARY_LEADER_LANDING_MM = 4.0


def sanitary_leader_request(
    source_id: str, anchor: Point, landing: Point, *, side: AnnotationSide,
    bounds: Bounds, obstacles: Sequence[Bounds], search_budget: AnnotationSearchBudget | None = None,
) -> AnnotationRouteRequest:
    """Reserve a real plan-side tail so dense names need not share one L trunk."""
    directions = {"left": (1., 0.), "right": (-1., 0.), "top": (0., -1.), "bottom": (0., 1.)}
    if side not in directions:
        raise ValueError("Invalid sanitary annotation side")
    dx, dy = directions[side]
    start = (landing[0] + dx*SANITARY_LEADER_LANDING_MM, landing[1] + dy*SANITARY_LEADER_LANDING_MM)
    hints = orthogonal_landing_route_hints(anchor, start, landing, bounds=bounds, obstacles=obstacles,
                                          search_budget=search_budget, source_id=source_id)
    return AnnotationRouteRequest(source_id, (anchor,), landing, tuple(obstacles),
                                  landing_start=start, preferred_routes=hints)


_FIXTURE_DISPLAY_NAMES = {
    "water_closet": "Water closet",
    "toilet": "Water closet",
    "wc": "Water closet",
    "lavatory": "Wash basin",
    "wash_basin": "Wash basin",
    "sink": "Wash basin",
    "shower": "Shower",
    "floor_drain": "Floor drain",
    "kitchen_sink": "Kitchen sink",
}


def fixture_display_name(fixture_type: str) -> str:
    """Return the controlled human label for a source fixture type."""

    normalized = fixture_type.strip().casefold().replace("-", "_")
    return _FIXTURE_DISPLAY_NAMES.get(
        normalized,
        normalized.replace("_", " ").title() or "Sanitary fixture",
    )


@dataclass(frozen=True)
class SanitaryPaperCallout:
    """A source-owned fixture that needs a visible paper-space reference."""

    source_id: str
    display_id: str
    fixture_type: str
    anchor: tuple[float, float]
    display_name_override: str | None = None

    @property
    def display_name(self) -> str:
        return self.display_name_override or fixture_display_name(self.fixture_type)


@dataclass(frozen=True)
class SanitaryPaperCalloutPlacement:
    """Deterministic rendered positions for one two-line fixture callout."""

    callout: SanitaryPaperCallout
    side: AnnotationSide
    primary_position: tuple[float, float]
    secondary_position: tuple[float, float]
    leader_points: tuple[tuple[float, float], ...]
    text_alignment: Literal["left", "right", "center"]


class AnnotationRailCapacityExceeded(ValueError):
    """A valid set of labels cannot fit the currently permitted rails."""


@dataclass(frozen=True)
class AnnotationRailReflowPlan:
    placements: tuple[SanitaryPaperCalloutPlacement, ...]
    side_travel_costs_mm: Mapping[str, Mapping[AnnotationSide, float]]


def _clear_axis_intervals(
    low: float, high: float, blocked: Sequence[tuple[float, float]],
) -> list[tuple[float, float]]:
    """Subtract closed fixed-ink intervals without rasterizing paper space."""
    result = []
    cursor = low
    for start, end in sorted(blocked):
        if end < cursor:
            continue
        if start > high:
            break
        if start > cursor:
            result.append((cursor, min(high, math.nextafter(start, -math.inf))))
        cursor = max(cursor, math.nextafter(end, math.inf))
        if cursor > high:
            return result
    if cursor <= high:
        result.append((cursor, high))
    return result


def _ordered_axis_positions(
    preferred: Sequence[float], domains: Sequence[Sequence[tuple[float, float]]],
    gaps: Sequence[float],
) -> list[float] | None:
    """Keep source order and nearest legal positions with finite interval domains."""
    if not preferred:
        return []
    ceilings = [0.] * len(preferred)
    limit = math.inf
    for index in range(len(preferred)-1, -1, -1):
        candidates = [min(high, limit) for low, high in domains[index] if low <= limit]
        if not candidates:
            return None
        ceilings[index] = max(candidates)
        if index:
            limit = ceilings[index]-gaps[index-1]
    positions: list[float] = []
    for index, target in enumerate(preferred):
        floor = positions[-1]+gaps[index-1] if index else -math.inf
        candidates = [min(max(target, low, floor), high, ceilings[index])
                      for low, high in domains[index]
                      if max(low, floor) <= min(high, ceilings[index])]
        if not candidates:
            return None
        positions.append(min(candidates, key=lambda value: (abs(value-target), value)))
    return positions


def reflow_conflicted_paper_callouts(
    placements: Sequence[SanitaryPaperCalloutPlacement],
    side_travel_costs_mm: Mapping[str, Mapping[AnnotationSide, float]],
    conflict_ids: Sequence[str], *,
    relayout: Callable[[Mapping[str, Mapping[AnnotationSide, float]]], tuple[SanitaryPaperCalloutPlacement, ...]],
) -> AnnotationRailReflowPlan | None:
    """Exclude one failed rail using real joint conflicts, then repack all ink."""
    owners = {row.callout.source_id: row for row in placements}
    if len(owners) != len(placements) or set(owners) != set(side_travel_costs_mm):
        raise ValueError("Rail feedback requires unique source-bound placements and costs")
    if any(identity not in owners for identity in conflict_ids):
        raise ValueError("Rail feedback references an unknown annotation source")
    for identity in dict.fromkeys(conflict_ids):
        costs = {key: dict(values) for key, values in side_travel_costs_mm.items()}
        costs[identity][owners[identity].side] = math.inf
        if not any(math.isfinite(value) for value in costs[identity].values()):
            continue
        try:
            proposed = relayout(costs)
        except AnnotationRailCapacityExceeded:
            continue
        updated = {row.callout.source_id: row for row in proposed}
        if (len(updated) != len(proposed) or set(updated) != set(owners)
                or any(updated[key].callout != row.callout for key, row in owners.items())):
            raise ValueError("Rail feedback changed or omitted a source annotation")
        if updated[identity].side == owners[identity].side:
            raise ValueError("Rail feedback retained the excluded annotation side")
        return AnnotationRailReflowPlan(proposed, costs)
    return None


def layout_sanitary_paper_callouts(
    callouts: Sequence[SanitaryPaperCallout],
    *,
    viewport_bounds: tuple[float, float, float, float],
    rail_gutter_mm: float,
    vertical_rail_width_mm: float,
    top_annotation_band_height_mm: float,
    bottom_annotation_band_height_mm: float,
    label_height_mm: float = 3.0,
    label_step_mm: float | None = None,
    follow_anchor_y: bool = False,
    measured_label_widths_mm: Mapping[str, float] | None = None,
    measured_label_vertical_bounds_mm: Mapping[str, tuple[float, float]] | None = None,
    allow_horizontal_reflow: bool = False,
    horizontal_label_gap_mm: float = 2.0,
    prioritize_nearest_boundary: bool = False,
    side_travel_costs_mm: Mapping[str, Mapping[AnnotationSide, float]] | None = None,
    staircase_step_mm: float = 0.0,
    vertical_bank_bounds_mm: tuple[float, float] | None = None,
    fixed_text_bounds_mm: Sequence[tuple[float, float, float, float]] = (),
    bottom_text_offset_mm: float = 0.0,
) -> tuple[SanitaryPaperCalloutPlacement, ...]:
    """Place labels in reserved paper bands, optionally near the source body.

    Legacy horizontal placement stays directly above/below its anchor. Opt-in
    measured reflow preserves source order while reserving the owner's gap for
    label and landing ink. If every legal rail is full the caller must create
    a source-backed enlarged detail rather than hiding a fixture.
    """

    if not callouts:
        return ()
    if (isinstance(bottom_text_offset_mm, bool) or not isinstance(bottom_text_offset_mm, (int, float))
            or not math.isfinite(bottom_text_offset_mm) or bottom_text_offset_mm < 0):
        raise ValueError("bottom text offset must be finite nonnegative paper mm")
    if any(not isinstance(box, (tuple, list)) or len(box) != 4
           or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                  for value in box)
           or not box[0] < box[2] or not box[1] < box[3] for box in fixed_text_bounds_mm):
        raise ValueError("fixed text bounds must be finite positive paper rectangles")
    if fixed_text_bounds_mm and (measured_label_widths_mm is None or measured_label_vertical_bounds_mm is None):
        raise ValueError("fixed text bounds require measured label widths and vertical bounds")
    if (isinstance(staircase_step_mm, bool) or not isinstance(staircase_step_mm, (int, float))
            or not math.isfinite(staircase_step_mm) or staircase_step_mm < 0
            or 0 < staircase_step_mm < 0.5):
        raise ValueError("staircase step must be zero or at least 0.5 finite paper mm")
    if staircase_step_mm and measured_label_widths_mm is None:
        raise ValueError("staircase placement requires measured label widths")
    left, bottom, right, top = viewport_bounds
    if not (left < right and bottom < top):
        raise ValueError("viewport bounds must have positive width and height")
    if vertical_bank_bounds_mm is not None:
        if (not isinstance(vertical_bank_bounds_mm, (tuple, list)) or len(vertical_bank_bounds_mm) != 2
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                       for v in vertical_bank_bounds_mm)
                or not left <= vertical_bank_bounds_mm[0] < vertical_bank_bounds_mm[1] <= right
                or measured_label_widths_mm is None):
            raise ValueError("local vertical banks require measured text and finite source bounds inside the viewport")
    bank_left, bank_right = vertical_bank_bounds_mm or (left, right)
    vertical_step = label_height_mm if vertical_bank_bounds_mm is not None else staircase_step_mm

    def side_width(side: AnnotationSide) -> float:
        return vertical_rail_width_mm + (bank_left-left if side == "left" else right-bank_right)

    def bank_rows(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> list[int] | None:
        if vertical_bank_bounds_mm is None or not items:
            return list(range(len(items)))
        assert measured_label_widths_mm is not None
        widths = [measured_label_widths_mm[row.source_id] for row in items]
        usable_width = side_width(side) - rail_gutter_mm
        count = len(widths)
        capacity = math.floor((usable_width - max(widths) + 1e-8) / vertical_step) + 1
        if capacity >= min(count, 2):
            groups = math.ceil(count / capacity)
            size, extra = divmod(count, groups)
            if groups == 1 or size >= 2:
                return [rung for group in range(groups) for rung in range(size + (group < extra))]

        # A narrower label can occupy a later rung that the widest label
        # cannot. Keep anchor order and require at least two labels per group.
        group_counts = [count + 1] * count + [0]
        next_cut: dict[int, int] = {}
        for start in range(count - 2, -1, -1):
            for end in range(start + 1, count + 1):
                rung = end - start - 1
                if widths[end - 1] + rung * vertical_step > usable_width:
                    break
                groups = 1 + group_counts[end]
                if rung >= 1 and groups <= group_counts[start]:
                    group_counts[start] = groups
                    next_cut[start] = end
        if 0 not in next_cut:
            return None

        rows: list[int] = []
        start = 0
        while start < count:
            end = next_cut[start]
            rows.extend(range(end - start))
            start = end
        return rows

    def bank_breaks(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> set[int]:
        rows = bank_rows(items, side)
        if rows is None:
            return set()
        return {i for i in range(1, len(rows)) if rows[i] == 0}
    if min(
        rail_gutter_mm,
        vertical_rail_width_mm,
        top_annotation_band_height_mm,
        bottom_annotation_band_height_mm,
    ) < 0.0:
        raise ValueError("annotation dimensions must not be negative")
    if label_height_mm < 2.5:
        raise ValueError("paper-space callout text must be at least 2.5 mm")
    if measured_label_vertical_bounds_mm is not None:
        if (not isinstance(measured_label_vertical_bounds_mm, Mapping)
                or set(measured_label_vertical_bounds_mm) != {row.source_id for row in callouts}
                or any(not isinstance(pair, (tuple, list)) or len(pair) != 2
                       or any(isinstance(value, bool) or not isinstance(value, (int, float))
                              or not math.isfinite(value) for value in pair)
                       or not pair[0] <= 0 < pair[1] or pair[1]-pair[0] < 2.5
                       for pair in measured_label_vertical_bounds_mm.values())):
            raise ValueError("measured vertical bounds must bind every source to a finite readable baseline envelope")
    if measured_label_widths_mm is not None and (
        set(measured_label_widths_mm) != {row.source_id for row in callouts}
        or any(not math.isfinite(width) or width <= 0 for width in measured_label_widths_mm.values())
    ):
        raise ValueError("measured label widths must cover every source with positive finite paper widths")
    if allow_horizontal_reflow and measured_label_widths_mm is None:
        raise ValueError("horizontal reflow requires measured label widths")
    if side_travel_costs_mm is not None:
        required_sides = {"left", "right", "top", "bottom"}
        if (set(side_travel_costs_mm) != {row.source_id for row in callouts}
                or any(set(costs) != required_sides or any(isinstance(cost, bool)
                           or not isinstance(cost, (int, float)) or math.isnan(cost) or cost < 0
                           for cost in costs.values())
                       or not any(math.isfinite(cost) for cost in costs.values())
                       for costs in side_travel_costs_mm.values())):
            raise ValueError("travel costs must bind every source and side with a usable nonnegative path cost")
    if not math.isfinite(horizontal_label_gap_mm) or horizontal_label_gap_mm < 2.0:
        raise ValueError("horizontal label gap must be finite and at least 2 mm")

    # A primary plotted callout is 3 mm and its source reference is 2.5 mm.
    # Keep a measured inter-line gap so that the two lines remain one label
    # block without falling below the minimum plotted text height.
    secondary_label_height_mm = 2.5
    # SHX glyph bounds extend beyond their nominal height. Reserve enough
    # pitch for 2 mm measured clearance between adjacent source blocks.
    label_step = label_height_mm + secondary_label_height_mm + 4.0
    if label_step_mm is not None:
        if label_step_mm < label_step:
            raise ValueError("explicit callout pitch cannot reduce the readable reservation")
        label_step = label_step_mm
    vertical_capacity = int(
        max(0.0, (top - bottom - 2.0 * rail_gutter_mm)) // label_step
    )
    if vertical_capacity < 1 and measured_label_vertical_bounds_mm is None:
        raise ValueError("paper-space callout rails have no usable vertical capacity")

    top_available = top_annotation_band_height_mm >= label_step
    # The lower band contains three legend rows.  A bottom fixture label is
    # legal only above those rows with a real plotted clearance; otherwise the
    # callout must use a side or the top band instead of crossing the key.
    bottom_available = bottom_annotation_band_height_mm >= 32.0
    top_intervals: list[tuple[float, float]] = []
    bottom_intervals: list[tuple[float, float]] = []
    horizontal_positions: dict[str, float] = {}
    grouped: dict[AnnotationSide, list[SanitaryPaperCallout]] = {
        "left": [],
        "right": [],
        "top": [],
        "bottom": [],
    }

    def vertical_order_key(callout: SanitaryPaperCallout, side: AnnotationSide) -> tuple[float, float, str]:
        x = -callout.anchor[0] if prioritize_nearest_boundary and side == "left" else callout.anchor[0]
        return (-callout.anchor[1], x, callout.source_id)

    def measured_vertical_positions(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> dict[str, float] | None:
        assert measured_label_vertical_bounds_mm is not None
        ordered_items = sorted(items, key=lambda row: vertical_order_key(row, side))
        if not ordered_items:
            return {}
        envelopes = [measured_label_vertical_bounds_mm[row.source_id] for row in ordered_items]
        # Compare the next label's top with this label's bottom, not nominal
        # font heights; mixed one/two-line labels have different baselines.
        breaks = bank_breaks(ordered_items, side)
        gaps = [max(lower[1]-upper[0]+2.0, label_step_mm or 0.)+(label_height_mm if i+1 in breaks else 0.)
                for i, (upper, lower) in enumerate(zip(envelopes, envelopes[1:]))]
        bottom_baseline = bottom+rail_gutter_mm-envelopes[-1][0]
        top_baseline = top-rail_gutter_mm-envelopes[0][1]
        required_start = bottom_baseline+sum(gaps)
        if required_start > top_baseline:
            return None
        cursor_y = min(top_baseline, max(ordered_items[0].anchor[1], required_start))
        positions = {}
        remaining = sum(gaps)
        for index, row in enumerate(ordered_items):
            if follow_anchor_y:
                cursor_y = min(cursor_y, max(row.anchor[1], bottom_baseline+remaining))
            positions[row.source_id] = cursor_y
            if index < len(gaps):
                cursor_y -= gaps[index]
                remaining -= gaps[index]
        if not fixed_text_bounds_mm:
            return positions
        assert measured_label_widths_mm is not None
        rungs = bank_rows(ordered_items, side)
        assert rungs is not None
        domains = []
        for row, envelope, rung in zip(ordered_items, envelopes, rungs, strict=True):
            x = (bank_left-rail_gutter_mm-rung*vertical_step if side == "left"
                 else bank_right+rail_gutter_mm+rung*vertical_step)
            width = measured_label_widths_mm[row.source_id]
            x0, x1 = (x-width, x) if side == "left" else (x, x+width)
            blocked = [(box[1]-envelope[1]-1., box[3]-envelope[0]+1.)
                       for box in fixed_text_bounds_mm if x0 <= box[2]+1. and x1 >= box[0]-1.]
            allowed = _clear_axis_intervals(bottom+rail_gutter_mm-envelope[0],
                                            top-rail_gutter_mm-envelope[1], blocked)
            domains.append([(-high, -low) for low, high in reversed(allowed)])
        projected = _ordered_axis_positions([-positions[row.source_id] for row in ordered_items], domains, gaps)
        return None if projected is None else {
            row.source_id: -value for row, value in zip(ordered_items, projected, strict=True)}

    def vertical_group_fits(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> bool:
        ordered_items = sorted(items, key=lambda item: vertical_order_key(item, side))
        rows = bank_rows(ordered_items, side)
        if rows is None:
            return False
        if vertical_step:
            assert measured_label_widths_mm is not None
            if any(
                measured_label_widths_mm[row.source_id] + rail_gutter_mm + rung * vertical_step
                > side_width(side)
                for rung, row in zip(rows, ordered_items, strict=True)
            ):
                return False
        if measured_label_vertical_bounds_mm is not None:
            return measured_vertical_positions(items, side) is not None
        return (len(items) <= vertical_capacity and (len(items)-1)*label_step
                + len(bank_breaks(ordered_items, side))*label_height_mm <= top-bottom-2*rail_gutter_mm)

    def label_half_width(callout: SanitaryPaperCallout) -> float:
        if measured_label_widths_mm is not None:
            return measured_label_widths_mm[callout.source_id] / 2
        # Reserve each plotted line independently.  The old shared 0.34 factor
        # underestimated AutoCAD's SHX bounds for names such as "Wash basin",
        # so adjacent top/bottom callouts could pass placement but overlap in
        # the native plot.  This intentionally conservative reservation keeps
        # source labels readable; the rendered drafting gate still measures
        # the actual DXF text extents independently.
        primary_half_width = len(callout.display_name) * label_height_mm * 0.50
        secondary_half_width = len(callout.display_id) * secondary_label_height_mm * 0.50
        return max(label_height_mm * 2.0, primary_half_width, secondary_half_width) + 1.0

    def horizontal_order_key(row: SanitaryPaperCallout, side: AnnotationSide) -> tuple[float, float, str]:
        # A right rail rotates into the top rail. Preserve its equal-axis
        # depth order without changing strict X order or legacy sanitary ink.
        depth = row.anchor[1] if prioritize_nearest_boundary and side == "top" else -row.anchor[1]
        return (row.anchor[0], depth, row.source_id)

    def reflow_horizontal(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> dict[str, float] | None:
        # Project preferred centres forward/backward into one ordered band.
        # Only text moves; source anchors and all model coordinates are fixed.
        items = sorted(items, key=lambda row: horizontal_order_key(row, side))
        if not horizontal_staircase_fits(len(items), side):
            return None
        low, high, gap = left + rail_gutter_mm, right - rail_gutter_mm, horizontal_label_gap_mm
        capacity = horizontal_staircase_capacity(side)
        gaps = [gap + (label_height_mm if staircase_step_mm and (i + 1) % capacity == 0 else 0.)
                for i in range(max(0, len(items) - 1))]
        halves = [label_half_width(row) for row in items]
        if sum(2 * half for half in halves) + sum(gaps) > high - low:
            return None
        positions: list[float] = []
        cursor = low
        for index, (row, half) in enumerate(zip(items, halves, strict=True)):
            center = max(row.anchor[0], cursor + half)
            positions.append(center)
            cursor = center + half + (gaps[index] if index < len(gaps) else 0.)
        cursor = high
        for index in range(len(items) - 1, -1, -1):
            positions[index] = min(positions[index], cursor - halves[index])
            cursor = positions[index] - halves[index] - (gaps[index-1] if index else 0.)
        if fixed_text_bounds_mm:
            assert measured_label_vertical_bounds_mm is not None
            domains = []
            for index, (row, half) in enumerate(zip(items, halves, strict=True)):
                y = (top+rail_gutter_mm+label_height_mm+.5 if side == "top" else
                     bottom-bottom_annotation_band_height_mm+21.+bottom_text_offset_mm)
                y += (index % capacity)*staircase_step_mm
                lower, upper = measured_label_vertical_bounds_mm[row.source_id]
                blocked = [(box[0]-half-1., box[2]+half+1.) for box in fixed_text_bounds_mm
                           if y+lower <= box[3]+1. and y+upper >= box[1]-1.]
                domains.append(_clear_axis_intervals(low+half, high-half, blocked))
            solved_positions = _ordered_axis_positions(positions, domains,
                [a+b+gap for a, b, gap in zip(halves, halves[1:], gaps)])
            if solved_positions is None:
                return None
            positions = solved_positions
        for index in range(len(items) - 2, -1, -1):
            required = halves[index] + halves[index + 1] + gaps[index]
            if positions[index + 1] - positions[index] >= required:
                continue
            candidate = math.nextafter(positions[index + 1] - required, -math.inf)
            while positions[index + 1] - candidate < required:
                candidate = math.nextafter(candidate, -math.inf)
            if candidate - halves[index] < low:
                return None
            if fixed_text_bounds_mm and not any(start <= candidate <= end for start, end in domains[index]):
                return None
            positions[index] = candidate
        return {row.source_id: center for row, center in zip(items, positions, strict=True)}

    def horizontal_staircase_capacity(side: AnnotationSide) -> int:
        if not staircase_step_mm:
            return max(1, len(callouts))
        available = (top_annotation_band_height_mm if side == "top"
                     else bottom_annotation_band_height_mm - 21.0 - bottom_text_offset_mm)
        # Bottom secondary text already sits above the reserved legend; only
        # the primary's upper edge approaches the viewport when staggered.
        upper = (max(pair[1] for pair in measured_label_vertical_bounds_mm.values())
                 if measured_label_vertical_bounds_mm else label_height_mm)
        height = label_height_mm + 0.5 + upper if side == "top" else upper
        slack = available - height - rail_gutter_mm
        return max(0, math.floor((slack + 1e-8) / staircase_step_mm) + 1)

    def horizontal_staircase_fits(count: int, side: AnnotationSide) -> bool:
        capacity = horizontal_staircase_capacity(side)
        # A one-level bank cannot disguise aligned names as grouped stairs.
        return capacity >= min(count, 2) and (allow_horizontal_reflow or count <= capacity)

    def horizontal_slot_is_free(
        callout: SanitaryPaperCallout,
        intervals: Sequence[tuple[float, float]],
    ) -> bool:
        half_width = label_half_width(callout)
        start = callout.anchor[0] - half_width
        end = callout.anchor[0] + half_width
        if start < left + rail_gutter_mm or end > right - rail_gutter_mm:
            return False
        return all(end < other_start or start > other_end for other_start, other_end in intervals)

    def vertical_slot_is_legal(callout: SanitaryPaperCallout, side: AnnotationSide | None = None) -> bool:
        # A side rail must be able to contain the measured text block.  Without
        # this check an unusually long source-backed name would bleed through
        # the viewport despite the rail being reserved on paper.
        width = label_half_width(callout) * (2 if measured_label_widths_mm is not None else 1)
        return width + rail_gutter_mm <= (side_width(side) if side else max(side_width("left"), side_width("right")))

    def admission_key(callout: SanitaryPaperCallout) -> tuple[float, float, float, str]:
        x, y = callout.anchor
        distances: list[float] = []
        if vertical_slot_is_legal(callout):
            distances.extend((x - left, right - x))
        if top_available:
            distances.append(top - y)
        if bottom_available:
            distances.append(y - bottom)
        if side_travel_costs_mm is not None:
            costs = side_travel_costs_mm[callout.source_id]
            vertical_sides: tuple[AnnotationSide, ...] = ("left", "right")
            horizontal_availability: tuple[tuple[AnnotationSide, bool], ...] = (("top", top_available), ("bottom", bottom_available))
            distances = [costs[side] for side in vertical_sides if vertical_slot_is_legal(callout, side)]
            distances.extend(costs[side] for side, available in horizontal_availability
                             if available)
        return (min(distances, default=math.inf), x, -y, callout.source_id)

    # Near-boundary targets should not be sent across the entire plan merely
    # because a farther, lower-X target claimed their rail first. Reflow still
    # preserves geometric anchor order, independent of this admission order.
    ordered = sorted(callouts, key=admission_key) if prioritize_nearest_boundary else sorted(
        callouts, key=lambda item: (item.anchor[0], -item.anchor[1], item.source_id))
    def admit(callout: SanitaryPaperCallout, *, only_side: AnnotationSide | None = None) -> bool:
        x, y = callout.anchor
        distances: list[tuple[float, AnnotationSide]] = [
            (x - left, "left"),
            (right - x, "right"),
            (top - y, "top"),
            (y - bottom, "bottom"),
        ]
        if side_travel_costs_mm is not None:
            distances = [(side_travel_costs_mm[callout.source_id][side], side) for _, side in distances]
        tie = {"left": x-left, "right": right-x, "top": top-y, "bottom": y-bottom}
        for _distance, side in sorted(distances, key=lambda item: (item[0], tie[item[1]] if vertical_bank_bounds_mm is not None else 0., item[1])):
            if only_side is not None and side != only_side:
                continue
            if not math.isfinite(_distance):
                continue
            if allow_horizontal_reflow and side in {"top", "bottom"}:
                if not (top_available if side == "top" else bottom_available):
                    continue
                positions = reflow_horizontal([*grouped[side], callout], side)
                if positions is not None:
                    horizontal_positions.update(positions)
                    grouped[side].append(callout)
                    return True
                continue
            if (side == "top" and top_available and horizontal_staircase_fits(len(grouped[side])+1, side)
                    and horizontal_slot_is_free(callout, top_intervals)):
                half_width = label_half_width(callout)
                top_intervals.append((x - half_width, x + half_width))
                grouped[side].append(callout)
                return True
            if (side == "bottom" and bottom_available and horizontal_staircase_fits(len(grouped[side])+1, side)
                    and horizontal_slot_is_free(callout, bottom_intervals)):
                half_width = label_half_width(callout)
                bottom_intervals.append((x - half_width, x + half_width))
                grouped[side].append(callout)
                return True
            if (
                side in {"left", "right"}
                and vertical_slot_is_legal(callout, side)
                and vertical_group_fits([*grouped[side], callout], side)
            ):
                grouped[side].append(callout)
                return True
        return False

    failed = next((row for row in ordered if not admit(row)), None)
    if failed is not None and prioritize_nearest_boundary and allow_horizontal_reflow:
        # Flexible near-edge labels can fill both horizontal bands before a
        # long name that cannot fit either side arrives. Repack once with
        # constrained names first; leave every already-feasible layout alone.
        horizontal_width = right - left - 2.0 * rail_gutter_mm

        def available_side_count(row: SanitaryPaperCallout) -> int:
            horizontal_fits = 2.0 * label_half_width(row) <= horizontal_width
            legal: dict[AnnotationSide, bool] = {"left": vertical_slot_is_legal(row, "left"), "right": vertical_slot_is_legal(row, "right"),
                     "top": top_available and horizontal_fits, "bottom": bottom_available and horizontal_fits}
            return sum(fits and (side_travel_costs_mm is None
                                 or math.isfinite(side_travel_costs_mm[row.source_id][side]))
                       for side, fits in legal.items())

        grouped = {side: [] for side in grouped}
        top_intervals.clear()
        bottom_intervals.clear()
        horizontal_positions.clear()
        constrained_order = sorted(ordered, key=lambda row: (available_side_count(row), admission_key(row)))
        failed = next((row for row in constrained_order if not admit(row)), None)
        if failed is not None:
            # Greedy admission can consume another label's only usable band.
            # Reconsider one initial side with the original measured costs and
            # all ink guards. At most four seeds per source; no route search.
            for seed in constrained_order:
                costs: Mapping[AnnotationSide, float] = (side_travel_costs_mm[seed.source_id] if side_travel_costs_mm is not None else
                         {"left": seed.anchor[0]-left, "right": right-seed.anchor[0],
                          "top": top-seed.anchor[1], "bottom": seed.anchor[1]-bottom})
                for side in sorted(costs, key=lambda name: (costs[name], name)):
                    if not math.isfinite(costs[side]):
                        continue
                    grouped = {name: [] for name in grouped}
                    top_intervals.clear()
                    bottom_intervals.clear()
                    horizontal_positions.clear()
                    if not admit(seed, only_side=side):
                        continue
                    failed = next((row for row in constrained_order
                                   if row.source_id != seed.source_id and not admit(row)), None)
                    if failed is None:
                        break
                if failed is None:
                    break
    if failed is not None:
        raise AnnotationRailCapacityExceeded(f"{failed.source_id} has no collision-free paper-space callout rail")

    def vertical_positions(items: Sequence[SanitaryPaperCallout], side: AnnotationSide) -> dict[str, float]:
        if measured_label_vertical_bounds_mm is not None:
            measured_positions = measured_vertical_positions(items, side)
            if measured_positions is None:
                raise ValueError("measured vertical labels need a readable continuation")
            return measured_positions
        items = sorted(
            items,
            key=lambda item: vertical_order_key(item, side),
        )
        if not items:
            return {}
        breaks = bank_breaks(items, side)
        gaps = [label_step+(label_height_mm if i+1 in breaks else 0.) for i in range(len(items)-1)]
        remaining = sum(gaps)
        required_start = bottom + rail_gutter_mm + remaining
        cursor_y = min(top - rail_gutter_mm, max(items[0].anchor[1], required_start))
        positions = {}
        for index, callout in enumerate(items):
            if follow_anchor_y:
                lower_limit = bottom + rail_gutter_mm + remaining
                cursor_y = min(cursor_y, max(callout.anchor[1], lower_limit))
            positions[callout.source_id] = cursor_y
            if index < len(gaps):
                cursor_y -= gaps[index]
                remaining -= gaps[index]
        return positions

    if prioritize_nearest_boundary and allow_horizontal_reflow:
        def travel_score(groups: Mapping[AnnotationSide, Sequence[SanitaryPaperCallout]]) -> tuple[float, float]:
            boundary_distance, score = 0.0, 0.0
            for side, items in groups.items():
                if side in {"left", "right"}:
                    if not vertical_group_fits(items, side) or any(not vertical_slot_is_legal(row, side) for row in items):
                        return (math.inf, math.inf)
                    positions = vertical_positions(items, side)
                    x = bank_left - rail_gutter_mm if side == "left" else bank_right + rail_gutter_mm
                    for row in items:
                        boundary_distance += (side_travel_costs_mm[row.source_id][side]
                                              if side_travel_costs_mm is not None
                                              else row.anchor[0] - left if side == "left" else right - row.anchor[0])
                        travel = abs(row.anchor[0] - x) + abs(row.anchor[1] - positions[row.source_id])
                        score += travel * travel
                else:
                    if items and not (top_available if side == "top" else bottom_available):
                        return (math.inf, math.inf)
                    horizontal_values = reflow_horizontal(items, side)
                    if horizontal_values is None:
                        return (math.inf, math.inf)
                    y = (top + rail_gutter_mm + label_height_mm + .5 if side == "top"
                         else bottom - bottom_annotation_band_height_mm + 21.)
                    for row in items:
                        boundary_distance += (side_travel_costs_mm[row.source_id][side]
                                              if side_travel_costs_mm is not None
                                              else top - row.anchor[1] if side == "top" else row.anchor[1] - bottom)
                        travel = abs(row.anchor[0] - horizontal_values[row.source_id]) + abs(row.anchor[1] - y)
                        score += travel * travel
            # A nearer clear boundary remains the primary requirement. Packing
            # displacement only breaks ties; it is not a routing feasibility
            # proof or permission to send a top/bottom target across the plan.
            return (boundary_distance, score)

        # Admission alone can send a left-edge target to the opposite rail.
        # Rebalance whole measured bands, including displaced neighbours;
        # this is placement only, never proof that joint leader routing fits.
        score = travel_score(grouped)
        identities = sorted(callouts, key=lambda row: (row.anchor[0], -row.anchor[1],
                                                       row.display_name, row.display_id, row.source_id))
        sides: tuple[AnnotationSide, ...] = ("left", "right", "top", "bottom")
        for _ in range(4 * len(callouts)):
            owners = {row.source_id: side for side, items in grouped.items() for row in items}
            best, best_score = None, score
            for index, row in enumerate(identities):
                own_side = owners[row.source_id]
                for side in sides:
                    if side == own_side:
                        continue
                    candidate = {key: list(items) for key, items in grouped.items()}
                    candidate[own_side].remove(row)
                    candidate[side].append(row)
                    value = travel_score(candidate)
                    if (round(value[0], 6), round(value[1], 6)) < (round(best_score[0], 6), round(best_score[1], 6)):
                        best, best_score = candidate, value
                for other in identities[index + 1:]:
                    other_side = owners[other.source_id]
                    if other_side == own_side:
                        continue
                    candidate = {key: list(items) for key, items in grouped.items()}
                    candidate[own_side].remove(row)
                    candidate[other_side].remove(other)
                    candidate[own_side].append(other)
                    candidate[other_side].append(row)
                    value = travel_score(candidate)
                    if (round(value[0], 6), round(value[1], 6)) < (round(best_score[0], 6), round(best_score[1], 6)):
                        best, best_score = candidate, value
            if best is None:
                break
            grouped, score = best, best_score
        horizontal_sides: tuple[AnnotationSide, ...] = ("top", "bottom")
        horizontal_positions = {identity: x for side in horizontal_sides
                                for identity, x in (reflow_horizontal(grouped[side], side) or {}).items()}

    placements: list[SanitaryPaperCalloutPlacement] = []

    # Reserve the full stagger before emitting any text or routing geometry.
    if staircase_step_mm or vertical_step:
        for side, items in grouped.items():
            if side in {"left", "right"}:
                if not vertical_group_fits(items, side):
                    raise AnnotationRailCapacityExceeded(f"{side} staircase exceeds measured text rail")
            elif items:
                if not horizontal_staircase_fits(len(items), side):
                    raise AnnotationRailCapacityExceeded(f"{side} staircase exceeds annotation band")

    def append_vertical(side: Literal["left", "right"]) -> None:
        items = sorted(grouped[side], key=lambda item: vertical_order_key(item, side))
        positions = vertical_positions(items, side)
        label_x = bank_left - rail_gutter_mm if side == "left" else bank_right + rail_gutter_mm
        terminal_x = label_x + (1.5 if side == "left" else -1.5)
        alignment: Literal["left", "right", "center"] = (
            "right" if side == "left" else "left"
        )
        rungs = bank_rows(items, side)
        assert rungs is not None
        for index, callout in enumerate(items):
            label_y = positions[callout.source_id]
            offset = rungs[index] * vertical_step * (-1.0 if side == "left" else 1.0)
            row_label_x, row_terminal_x = label_x + offset, terminal_x + offset
            placements.append(
                SanitaryPaperCalloutPlacement(
                    callout=callout,
                    side=side,
                    primary_position=(row_label_x, label_y),
                    secondary_position=(row_label_x, label_y - label_height_mm - 0.5),
                    leader_points=(
                        callout.anchor,
                        (row_terminal_x, callout.anchor[1]),
                        (row_terminal_x, label_y),
                    ),
                    text_alignment=alignment,
                )
            )

    append_vertical("left")
    append_vertical("right")

    horizontal_rows: tuple[tuple[AnnotationSide, float, float], ...] = (
        ("top", top + rail_gutter_mm + label_height_mm + 0.5, top + rail_gutter_mm),
        # The bottom label block starts above the 15 mm fixture/pipe/route key
    # and leaves a 2.5 mm plotted clearance.  The 32 mm admission rule
        # above guarantees its name line also remains clear of the viewport.
        (
            "bottom",
            bottom - bottom_annotation_band_height_mm + 21.0,
            bottom - bottom_annotation_band_height_mm + 18.0,
        ),
    )
    for side, y, secondary_y in horizontal_rows:
        for index, callout in enumerate(sorted(grouped[side], key=lambda item: horizontal_order_key(item, side))):
            terminal_y = top + rail_gutter_mm if side == "top" else bottom - rail_gutter_mm
            # Bottom labels step toward the viewport, away from the legend.
            offset = (index % horizontal_staircase_capacity(side)) * staircase_step_mm
            terminal_y += offset if side == "top" else -offset
            label_x = horizontal_positions.get(callout.source_id, callout.anchor[0])
            leader: Route = (callout.anchor, (callout.anchor[0], terminal_y))
            if label_x != callout.anchor[0]:
                leader = (*leader, (label_x, terminal_y))
            placements.append(
                SanitaryPaperCalloutPlacement(
                    callout=callout,
                    side=side,
                    primary_position=(label_x, y + offset + (bottom_text_offset_mm if side == "bottom" else 0.)),
                    secondary_position=(label_x, secondary_y + offset + (bottom_text_offset_mm if side == "bottom" else 0.)),
                    leader_points=leader,
                    text_alignment="center",
                )
            )

    return tuple(sorted(placements, key=lambda item: item.callout.source_id))


__all__ = [
    "AnnotationRailCapacityExceeded",
    "AnnotationRailReflowPlan",
    "AnnotationSide",
    "SanitaryPaperCallout",
    "SanitaryPaperCalloutPlacement",
    "fixture_display_name",
    "layout_sanitary_paper_callouts",
    "reflow_conflicted_paper_callouts",
]
