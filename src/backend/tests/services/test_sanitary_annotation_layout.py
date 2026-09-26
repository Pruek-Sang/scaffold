import pytest
from app.services.generators.sanitary_annotation_layout import (
    SanitaryPaperCallout,
    layout_sanitary_paper_callouts,
)


def _callout(
    source_id: str,
    fixture_type: str,
    anchor: tuple[float, float],
) -> SanitaryPaperCallout:
    return SanitaryPaperCallout(
        source_id=source_id,
        display_id=f"L01-{source_id}",
        fixture_type=fixture_type,
        anchor=anchor,
    )


def test_layout_uses_all_four_sides_when_source_positions_allow_it() -> None:
    placements = layout_sanitary_paper_callouts(
        (
            _callout("WC-01", "water_closet", (12.0, 50.0)),
            _callout("LAV-01", "lavatory", (188.0, 50.0)),
            _callout("SHR-01", "shower", (100.0, 98.0)),
            _callout("FD-01", "floor_drain", (100.0, 2.0)),
        ),
        viewport_bounds=(0.0, 0.0, 200.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        bottom_annotation_band_height_mm=32.0,
    )

    assert {placement.side for placement in placements} == {
        "left", "right", "top", "bottom"
    }
    assert {
        placement.callout.display_name for placement in placements
    } == {"Water closet", "Wash basin", "Shower", "Floor drain"}
    assert all(
        placement.leader_points[0] == placement.callout.anchor
        for placement in placements
    )


def test_layout_falls_back_to_ordered_side_rails_without_overlapping_labels() -> None:
    placements = layout_sanitary_paper_callouts(
        tuple(
            _callout(f"LAV-{index:02d}", "lavatory", (30.0, 25.0 + index * 12.0))
            for index in range(4)
        ),
        viewport_bounds=(0.0, 0.0, 120.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=0.0,
        bottom_annotation_band_height_mm=20.0,
    )

    assert {placement.side for placement in placements} == {"left"}
    primary_y = [placement.primary_position[1] for placement in placements]
    assert len(primary_y) == len(set(primary_y))
    # Placements return in source-ID order while the rail itself is laid out
    # top-to-bottom.  The lower source anchors must therefore receive lower,
    # distinct paper-space positions instead of crossing leaders.
    assert primary_y == sorted(primary_y)


def test_layout_reserves_native_plot_width_for_adjacent_top_callouts() -> None:
    placements = layout_sanitary_paper_callouts(
        (
            _callout("LAV-01", "lavatory", (90.0, 98.0)),
            _callout("SHR-01", "shower", (110.0, 98.0)),
        ),
        viewport_bounds=(0.0, 0.0, 200.0, 100.0),
        rail_gutter_mm=7.0,
        vertical_rail_width_mm=46.0,
        top_annotation_band_height_mm=20.0,
        bottom_annotation_band_height_mm=32.0,
    )

    # "Wash basin" and "Shower" looked separate under the old character
    # estimate but overlapped in AutoCAD's native plotted SHX bounds.  One
    # fixture must therefore use a different paper-space rail.
    assert sum(placement.side == "top" for placement in placements) == 1
    assert {placement.side for placement in placements} == {"top", "right"}


def test_layout_refuses_a_label_that_would_bleed_through_every_reserved_rail() -> None:
    with pytest.raises(ValueError, match="no collision-free"):
        layout_sanitary_paper_callouts(
            (
                _callout(
                    "WATER-HEATER-COORDINATION-REFERENCE-01",
                    "water_closet",
                    (10.0, 50.0),
                ),
            ),
            viewport_bounds=(0.0, 0.0, 100.0, 100.0),
            rail_gutter_mm=7.0,
            vertical_rail_width_mm=7.0,
            top_annotation_band_height_mm=0.0,
            bottom_annotation_band_height_mm=20.0,
        )
