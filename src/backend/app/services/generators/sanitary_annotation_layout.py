"""Pure paper-space placement for readable sanitary fixture callouts.

This module only arranges already source-linked callouts after their anchors
have been projected into paper space.  It never reads a Brief, database, or
calculation result, so presentation cannot change engineering truth.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

AnnotationSide = Literal["left", "right", "top", "bottom"]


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


def layout_sanitary_paper_callouts(
    callouts: Sequence[SanitaryPaperCallout],
    *,
    viewport_bounds: tuple[float, float, float, float],
    rail_gutter_mm: float,
    vertical_rail_width_mm: float,
    top_annotation_band_height_mm: float,
    bottom_annotation_band_height_mm: float,
    label_height_mm: float = 3.0,
) -> tuple[SanitaryPaperCalloutPlacement, ...]:
    """Place source labels outside a viewport without routing through its plan.

    Top and bottom placement is used only when the complete two-line label can
    sit directly above or below its anchor.  This produces a vertical leader
    and avoids a horizontal rail crossing another fixture.  Dense labels fall
    back to ordered side rails; if every legal rail is full the caller must
    create a source-backed enlarged detail rather than hiding a fixture.
    """

    if not callouts:
        return ()
    left, bottom, right, top = viewport_bounds
    if not (left < right and bottom < top):
        raise ValueError("viewport bounds must have positive width and height")
    if min(
        rail_gutter_mm,
        vertical_rail_width_mm,
        top_annotation_band_height_mm,
        bottom_annotation_band_height_mm,
    ) < 0.0:
        raise ValueError("annotation dimensions must not be negative")
    if label_height_mm < 2.5:
        raise ValueError("paper-space callout text must be at least 2.5 mm")

    # A primary plotted callout is 3 mm and its source reference is 2.5 mm.
    # Keep a measured inter-line gap so that the two lines remain one label
    # block without falling below the minimum plotted text height.
    secondary_label_height_mm = 2.5
    # SHX glyph bounds extend beyond their nominal height. Reserve enough
    # pitch for 2 mm measured clearance between adjacent source blocks.
    label_step = label_height_mm + secondary_label_height_mm + 4.0
    vertical_capacity = int(
        max(0.0, (top - bottom - 2.0 * rail_gutter_mm)) // label_step
    )
    if vertical_capacity < 1:
        raise ValueError("paper-space callout rails have no usable vertical capacity")

    top_available = top_annotation_band_height_mm >= label_step
    # The lower band contains three legend rows.  A bottom fixture label is
    # legal only above those rows with a real plotted clearance; otherwise the
    # callout must use a side or the top band instead of crossing the key.
    bottom_available = bottom_annotation_band_height_mm >= 32.0
    top_intervals: list[tuple[float, float]] = []
    bottom_intervals: list[tuple[float, float]] = []
    grouped: dict[AnnotationSide, list[SanitaryPaperCallout]] = {
        "left": [],
        "right": [],
        "top": [],
        "bottom": [],
    }

    def label_half_width(callout: SanitaryPaperCallout) -> float:
        # Reserve each plotted line independently.  The old shared 0.34 factor
        # underestimated AutoCAD's SHX bounds for names such as "Wash basin",
        # so adjacent top/bottom callouts could pass placement but overlap in
        # the native plot.  This intentionally conservative reservation keeps
        # source labels readable; the rendered drafting gate still measures
        # the actual DXF text extents independently.
        primary_half_width = len(callout.display_name) * label_height_mm * 0.50
        secondary_half_width = len(callout.display_id) * secondary_label_height_mm * 0.50
        return max(label_height_mm * 2.0, primary_half_width, secondary_half_width) + 1.0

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

    def vertical_slot_is_legal(callout: SanitaryPaperCallout) -> bool:
        # A side rail must be able to contain the measured text block.  Without
        # this check an unusually long source-backed name would bleed through
        # the viewport despite the rail being reserved on paper.
        return label_half_width(callout) + rail_gutter_mm <= vertical_rail_width_mm

    for callout in sorted(callouts, key=lambda item: (item.anchor[0], -item.anchor[1], item.source_id)):
        x, y = callout.anchor
        distances: list[tuple[float, AnnotationSide]] = [
            (x - left, "left"),
            (right - x, "right"),
            (top - y, "top"),
            (y - bottom, "bottom"),
        ]
        for _distance, side in sorted(distances, key=lambda item: (item[0], item[1])):
            if side == "top" and top_available and horizontal_slot_is_free(callout, top_intervals):
                half_width = label_half_width(callout)
                top_intervals.append((x - half_width, x + half_width))
                grouped[side].append(callout)
                break
            if side == "bottom" and bottom_available and horizontal_slot_is_free(callout, bottom_intervals):
                half_width = label_half_width(callout)
                bottom_intervals.append((x - half_width, x + half_width))
                grouped[side].append(callout)
                break
            if (
                side in {"left", "right"}
                and vertical_slot_is_legal(callout)
                and len(grouped[side]) < vertical_capacity
            ):
                grouped[side].append(callout)
                break
        else:
            raise ValueError(
                f"{callout.source_id} has no collision-free paper-space callout rail"
            )

    placements: list[SanitaryPaperCalloutPlacement] = []

    def append_vertical(side: Literal["left", "right"]) -> None:
        items = sorted(
            grouped[side],
            key=lambda item: (-item.anchor[1], item.anchor[0], item.source_id),
        )
        if not items:
            return
        required_start = bottom + rail_gutter_mm + label_step * (len(items) - 1)
        cursor_y = min(top - rail_gutter_mm, max(items[0].anchor[1], required_start))
        label_x = left - rail_gutter_mm if side == "left" else right + rail_gutter_mm
        terminal_x = label_x + (1.5 if side == "left" else -1.5)
        alignment: Literal["left", "right", "center"] = (
            "right" if side == "left" else "left"
        )
        for callout in items:
            label_y = cursor_y
            cursor_y -= label_step
            placements.append(
                SanitaryPaperCalloutPlacement(
                    callout=callout,
                    side=side,
                    primary_position=(label_x, label_y),
                    secondary_position=(label_x, label_y - label_height_mm - 0.5),
                    leader_points=(
                        callout.anchor,
                        (terminal_x, callout.anchor[1]),
                        (terminal_x, label_y),
                    ),
                    text_alignment=alignment,
                )
            )

    append_vertical("left")
    append_vertical("right")

    for side, y, secondary_y in (
        ("top", top + rail_gutter_mm + label_height_mm + 0.5, top + rail_gutter_mm),
        # The bottom label block starts above the 15 mm fixture/pipe/route key
    # and leaves a 2.5 mm plotted clearance.  The 32 mm admission rule
        # above guarantees its name line also remains clear of the viewport.
        (
            "bottom",
            bottom - bottom_annotation_band_height_mm + 21.0,
            bottom - bottom_annotation_band_height_mm + 18.0,
        ),
    ):
        for callout in sorted(grouped[side], key=lambda item: (item.anchor[0], item.anchor[1], item.source_id)):
            terminal_y = top + rail_gutter_mm if side == "top" else bottom - rail_gutter_mm
            placements.append(
                SanitaryPaperCalloutPlacement(
                    callout=callout,
                    side=side,
                    primary_position=(callout.anchor[0], y),
                    secondary_position=(callout.anchor[0], secondary_y),
                    leader_points=(callout.anchor, (callout.anchor[0], terminal_y)),
                    text_alignment="center",
                )
            )

    return tuple(sorted(placements, key=lambda item: item.callout.source_id))


__all__ = [
    "AnnotationSide",
    "SanitaryPaperCallout",
    "SanitaryPaperCalloutPlacement",
    "fixture_display_name",
    "layout_sanitary_paper_callouts",
]
