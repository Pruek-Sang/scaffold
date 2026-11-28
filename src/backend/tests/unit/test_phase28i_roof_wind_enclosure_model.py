"""Closed upper-cavity geometry controls with a separately recorded study assumption."""

import math
from copy import deepcopy

import pytest

from app.services.calculators.roof_wind_enclosure_model import closed_stepped_exterior, closed_upper_cavity
from tests.unit.test_phase28i_roof_wind_geometry_domain import extended_roof_fixture


def fixture():
    geometry = extended_roof_fixture()
    for index, row in enumerate(geometry["floors"][-1]["openings"]):
        row.update(id=f"W{index}", position_along_wall_mm=1000., sill_height_mm=1050.)
    return geometry


def test_closed_shell_preserves_original_roof_panels_and_window_host_geometry():
    model = closed_upper_cavity(fixture())
    assert model["volume_m3"] == pytest.approx(4.85 * 5.85 * (3. + 1.6125 / math.sqrt(3.)))
    assert sorted({row["source_id"] for row in model["panels"] if row["surface"] == "source_roof"}) == ["F1", "F2"]
    assert sum(row["surface"] == "assumed_wall_to_roof_infill" for row in model["panels"]) == 6
    assert sum(row["area_m2"] for row in model["possible_openings"]) == pytest.approx(2.16)
    first = model["possible_openings"][0]
    assert first["study_state"] == "assumed_closed"
    assert first["vertices_mm"] == [(1000., 75., 4050.), (1600., 75., 4050.),
                                    (1600., 75., 4950.), (1000., 75., 4950.)]
    assert model["possible_openings"][2]["vertices_mm"] == [
        (4000., 5925., 4050.), (3400., 5925., 4050.), (3400., 5925., 4950.), (4000., 5925., 4950.),
    ]
    assert not model["load_basis_qualified"] and not model["exterior_flow_domain_complete"]


@pytest.mark.parametrize(("problem", "message"), [
    ("wall_intersects_roof", "source wall conflicts"), ("window_outside_host", "outside the interior host"),
])
def test_enclosure_model_rejects_inconsistent_assumptions(problem, message):
    geometry = fixture()
    if problem == "wall_intersects_roof":
        geometry["floors"][-1]["walls"][0]["height_mm"] += 300.
    else:
        geometry["floors"][-1]["openings"][0]["position_along_wall_mm"] += 4800.
    with pytest.raises(ValueError, match=message):
        closed_upper_cavity(geometry)


def stepped_fixture():
    geometry = fixture()
    lower, upper = geometry["floors"]
    lower["openings"] = []
    upper["slab_thickness_mm"] = 150.0
    lower["footprint"] = [(0., 0.), (8500., 0.), (8500., 4000.),
                          (5000., 4000.), (5000., 5000.), (0., 5000.)]
    lower["walls"] = []
    for prefix, rectangle in (
        ("A", [(0., 0.), (4000., 0.), (4000., 5000.), (0., 5000.)]),
        ("B", [(5000., 0.), (8500., 0.), (8500., 4000.), (5000., 4000.)]),
    ):
        for index, (start, end) in enumerate(zip(rectangle, rectangle[1:] + rectangle[:1], strict=True)):
            lower["walls"].append({"id": f"{prefix}{index}", "is_exterior": True, "thickness_mm": 150.0,
                                   "height_mm": 2850.0, "start_x_mm": start[0], "start_y_mm": start[1],
                                   "end_x_mm": end[0], "end_y_mm": end[1]})
    return geometry


def test_stepped_exterior_preserves_disconnected_lower_rings_and_roof_overhang():
    geometry = stepped_fixture()
    before = deepcopy(geometry)
    model = closed_stepped_exterior(geometry)
    assert model["lower_wall_ring_count"] == 2
    assert model["source_lower_footprint_without_wall_ring_m2"] == pytest.approx(5.)
    assert model["lower_to_upper_interface_m2"] == pytest.approx(21.995)
    assert model["assumed_exposed_lower_cap_m2"] == pytest.approx(14.525)
    assert model["assumed_projecting_upper_soffit_m2"] == pytest.approx(9.6775)
    assert model["envelope_volume_m3"] == pytest.approx(36.52*3. + 5.15*6.15*(3. + 1.5375/math.sqrt(3.)))
    assert model["roof_overhang"]["projected_area_m2"] == pytest.approx(21.525)
    assert model["closed_opening_study_ids"] == ["W0", "W1", "W2", "W3"]
    assert model["exterior_flow_domain_complete"] is False and model["load_basis_qualified"] is False
    assert geometry == before


@pytest.mark.parametrize(("defect", "message"), [
    ("open_ring", "independent exterior wall rings"),
    ("short_wall", "wall tops must meet"),
    ("disconnected_pod", "positive interface"),
])
def test_stepped_exterior_rejects_source_seam_conflicts(defect, message):
    geometry = stepped_fixture()
    lower = geometry["floors"][0]
    if defect == "open_ring":
        lower["walls"].pop()
    elif defect == "short_wall":
        lower["walls"][0]["height_mm"] -= 25.
    else:
        for wall in lower["walls"][4:]:
            wall["start_x_mm"] += 200.
            wall["end_x_mm"] += 200.
    with pytest.raises(ValueError, match=message):
        closed_stepped_exterior(geometry)
