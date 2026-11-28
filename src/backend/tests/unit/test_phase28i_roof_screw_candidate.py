"""Concrete screw family checks; nominal comparison, never an issued rating."""
import math

import numpy as np
import pytest

from app.services.calculators.roof_embedded_anchor_contact import (
    cone_group,
    splitting_group,
    assess_screw_candidate,
)


def product():
    # ETA-08/0307, 23 Aug 2018, B1/B2/B3/C1/C4, HUS-HR 8/80.
    return {
        "reference": "ETA-08/0307:2018 B1-B3 C1 C4; HUS-HR 8 hnom80 L95",
        "source_sha256": "9f76b7455b672532493e2e6334b0241c7b76d61a7688b4c730be162d8814b0a3",
        "diameter_mm": 8., "nominal_embedment_mm": 80., "hef_mm": 64.,
        "minimum_thickness_mm": 120., "minimum_edge_mm": 50.,
        "minimum_spacing_mm": 50., "maximum_fixture_mm": 15.,
        "maximum_hole_mm": 12., "cone_factor": 7.7,
        "splitting_radius_mm": 96., "installation_factor": 1.2,
        "steel_tension_rk_kn": 34., "steel_shear_rk_kn": 26.,
        "pullout_rk_kn": 12., "pryout_factor": 2.,
        "tension_reference_kn": 4.8, "tension_displacement_mm": .7,
    }


def test_split_group_single_and_four_anchor_projection():
    hef, radius, hmin = 64., 96., 120.
    nrk0 = min(12., 7.7 * math.sqrt(25.) * hef**1.5 / 1000.)
    gamma = 1.8
    single = splitting_group(
        np.array([[0., 0.]]), np.array([1.]), [1000., 1000., 120.],
        hef, radius, hmin, nrk0, gamma_mc=gamma,
    )
    assert single["projected_area_mm2"] == 192.**2
    assert single["design_kn"] == pytest.approx(nrk0 * (.5+hef/200.) / gamma)
    xy = np.array([[-35., -35.], [-35., 35.], [35., -35.], [35., 35.]])
    group = splitting_group(xy, np.ones(4), [200., 200., 2685.],
                            hef, radius, hmin, nrk0, gamma_mc=gamma)
    ph = min(2., (2685./hmin)**(2/3), max(1., ((hef+1.5*65.)/hmin)**(2/3)))
    expected = nrk0 * 40000./192.**2 * (.7+.3*65./radius) * (.5+hef/200.) * ph / gamma
    assert group["design_kn"] == pytest.approx(expected)
    assert group["psi_h_sp"] == pytest.approx(ph)
    unequal = splitting_group(xy, np.array([1., 1., 1., 5.]), [200., 200., 2685.],
                              hef, radius, hmin, nrk0, gamma_mc=gamma)
    assert unequal["design_kn"] == pytest.approx(expected / (1.+17.5/radius)**2)
    # Larger c_cr,sp than c_cr,N really reduces the projected area ratio.
    wide = splitting_group(xy, np.ones(4), [200., 200., 2685.],
                           hef, 1.8*hef, hmin, nrk0, gamma_mc=gamma)
    assert wide["design_kn"] < group["design_kn"]


def test_cone_default_unchanged_and_catalog_factor_explicit():
    xy = np.array([[0., 0.]])
    t = np.array([1.])
    a = cone_group(xy, t, [1000., 1000., 2700.], 100.)
    b = cone_group(xy, t, [1000., 1000., 2700.], 100., cone_factor=7.7, gamma_mc=1.8)
    assert a["design_kn"] == pytest.approx(8.9*5.*100.**1.5/1500.)
    assert b["design_kn"] == pytest.approx(7.7*5.*100.**1.5/1800.)


def test_screw_compatibility_and_no_silent_approval():
    cases = {
        "compression": {"force_kn": [0., 0., -45.], "moment_knm": [0., 0., 0.]},
        "tension": {"force_kn": [0., 0., 4.], "moment_knm": [0., 0., 0.]},
        "combined": {"force_kn": [2., 1., 7.], "moment_knm": [.04, -.1, .01]},
    }
    report = assess_screw_candidate(
        product(), column_mm=[200., 200., 2700.], plate_mm=[150., 150., 14.5],
        grid_mm=70., fck_mpa=25., concrete_e_mpa=31000., deformation_depth_mm=64.,
        demands_at_top=cases, coordinate_tolerance_mm=2., thickness_tolerance_mm=.5,
    )
    assert report["status"] == "incomplete"
    assert not report["capacity_approval"]
    assert not report["preliminary_source_complete"]
    assert report["cases"]["compression"]["anchor_tensions_kn"] == pytest.approx([0.]*4)
    assert report["cases"]["tension"]["anchor_tensions_kn"] == pytest.approx([1.]*4)
    assert report["cases"]["combined"]["concrete_tension_ratio"] > 0.
    assert report["cases"]["combined"]["concrete_shear_ratio"] > 0.
    assert max(abs(v) for v in report["cases"]["combined"]["equilibrium_residual_scaled"]) < 1e-6
    assert report["geometry"]["minimum_axis_edge_mm"] == 63.
    assert report["geometry"]["minimum_axis_spacing_mm"] == 66.


@pytest.mark.parametrize("change", [
    {"grid_mm": 45.}, {"grid_mm": 120.}, {"deformation_depth_mm": 0.},
    {"plate_mm": [150., 150., 20.]}, {"column_mm": [200., 200., 100.]},
    {"coordinate_tolerance_mm": -1.},
])
def test_candidate_rejects_invalid_domain(change):
    args = dict(column_mm=[200., 200., 2700.], plate_mm=[150., 150., 14.5], grid_mm=70.,
                fck_mpa=25., concrete_e_mpa=31000., deformation_depth_mm=64.,
                coordinate_tolerance_mm=2., thickness_tolerance_mm=.5,
                demands_at_top={"G": {"force_kn": [0., 0., -1.], "moment_knm": [0., 0., 0.]}})
    args.update(change)
    with pytest.raises(ValueError, match="ROOF_ANCHOR_CALCULATION"):
        assess_screw_candidate(product(), **args)
