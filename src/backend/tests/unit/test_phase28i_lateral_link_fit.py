"""Geometric controls for the declared lateral-fit screen, not assembly approval."""
from copy import deepcopy
from math import sqrt

import pytest

from app.services.calculators.roof_receiver_geometry import declared_lateral_link_fit


def geometry():
    link = {
        "schema": "scaffold.roof_vertical_bearing_link/4",
        "diameter_mm": 90.,
        "lower_weld_position_allowance_mm": 5.,
        "strength_basis": {"welds": {"upper": {"throat_mm": 9.}, "lower": {"throat_mm": 9.}}},
    }
    seat = {
        "schema": "scaffold.roof_fitted_assembly_seat/4",
        "embedded_plate_thickness_mm": 20.,
        "plate_top_corners_mm": [[-75.,-75.,0.],[75.,-75.,0.],[75.,75.,0.],[-75.,75.,0.]],
        "plate_bottom_corners_mm": [[-75.,-75.,-20.],[75.,-75.,-20.],[75.,75.,-20.],[-75.,75.,-20.]],
        "anchor_fit": {"tolerances_mm": {"plate_placement": 2., "plate_dimension": 3.}},
    }
    hub = {
        "point_mm": [0.,0.,300.], "recess_half_width_mm": 110., "recess_half_depth_mm": 110.,
        "outer_planes_local": [[1.,0.,0.,-190.],[-1.,0.,0.,-190.],
                               [0.,1.,0.,-190.],[0.,-1.,0.,-190.],
                               [0.,0.,1.,-200.],[0.,0.,-1.,-200.]],
    }
    return link, seat, hub


def test_combined_adverse_tolerance_and_envelope():
    link, seat, hub = geometry()
    row, verts = declared_lateral_link_fit(link, seat, hub)
    r = 45.+sqrt(2.)*9.+5.
    assert row["status"] == "PASS"
    assert row["upper_margin_mm"] == pytest.approx(110.-r)
    assert row["lower_combined_margin_mm"] == pytest.approx(75.-r-2.-1.5)
    assert row["envelope_half_width_mm"] == pytest.approx(r)
    assert verts.min(axis=0) == pytest.approx([-r,-r,0.])
    assert verts.max(axis=0) == pytest.approx([r,r,300.])
    assert row["capacity_approval"] is False
    assert "offset_strength_and_stiffness" in row["unverified"]


def test_reject_combined_lower_tolerance_even_when_nominal_landing_fits():
    link, seat, hub = geometry()
    # Nominal available radial clearance is 75-62.728=12.272 mm.
    # Independent adverse placement and size tolerances consume it.
    seat["anchor_fit"]["tolerances_mm"]["plate_placement"] = 12.
    with pytest.raises(ValueError, match="lacks upper or lower weld land"):
        declared_lateral_link_fit(link, seat, hub)


def test_reject_upper_pocket_clearance():
    link, seat, hub = geometry()
    hub["recess_half_width_mm"] = 60.
    with pytest.raises(ValueError, match="lacks upper or lower weld land"):
        declared_lateral_link_fit(link, seat, hub)


def test_reject_misaligned_or_nonplanar_datums():
    link, seat, hub = geometry()
    altered = deepcopy(seat)
    altered["plate_top_corners_mm"][0][2] = 1.
    with pytest.raises(ValueError, match="horizontal plate and coaxial"):
        declared_lateral_link_fit(link, altered, hub)
    hub["point_mm"][0] = 1.
    with pytest.raises(ValueError, match="horizontal plate and coaxial"):
        declared_lateral_link_fit(link, seat, hub)


@pytest.mark.parametrize("bad", [-1., float("nan"), True])
def test_reject_invalid_declared_allowance(bad):
    link, seat, hub = geometry()
    link["lower_weld_position_allowance_mm"] = bad
    with pytest.raises(ValueError, match="numeric value"):
        declared_lateral_link_fit(link, seat, hub)
