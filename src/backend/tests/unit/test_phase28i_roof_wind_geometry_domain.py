"""Geometry-only controls for the direct Appendix B.1 gable route."""
import math
from copy import deepcopy

import pytest

from app.services.calculators.roof_wind_design import dpt_gable_internal_pressure_components
from app.services.calculators.roof_wind_geometry_domain import assess_dpt_gable_geometry, upper_roof_pressure_regions


def fixture():
    outlined = [(0., 0.), (8000., 0.), (8000., 6000.), (0., 6000.)]
    walls = [{
        "id": str(index), "is_exterior": True, "thickness_mm": 150.,
        "start_x_mm": a[0], "start_y_mm": a[1], "end_x_mm": b[0], "end_y_mm": b[1],
    } for index, (a, b) in enumerate(zip(outlined, outlined[1:]+outlined[:1], strict=True))]
    roof = {"roof_family": "gable", "eave_elevation_mm": 6000., "ridge_elevation_mm": 7775.,
            "faces": [
                {"id": "F1", "normal": [0., -.5, .8660254038],
                 "vertices_mm": [[-75., -75., 6000.], [8075., -75., 6000.],
                                 [8075., 3000., 7775.], [-75., 3000., 7775.]]},
                {"id": "F2", "normal": [0., .5, .8660254038],
                 "vertices_mm": [[-75., 3000., 7775.], [8075., 3000., 7775.],
                                 [8075., 6075., 6000.], [-75., 6075., 6000.]]},
            ]}
    return {"roof_geometry": roof, "floors": [
        {"floor_id": "L", "level_z_mm": 0., "walls": walls},
        {"floor_id": "U", "level_z_mm": 3000., "walls": deepcopy(walls)},
    ]}


def test_prismatic_wall_outline_and_separate_eave_reference_heights():
    geometry = fixture()
    before = deepcopy(geometry)
    screen = assess_dpt_gable_geometry(geometry, ground_elevation_mm=0.)
    assert screen["status"] == "GEOMETRY_WITHIN_SCREEN"
    assert screen["prismatic_outer_wall_min_width_mm"] == 6150.
    assert screen["eave_height_to_width"] == pytest.approx(6000./6150.)
    assert screen["gable_pressure_reference_height_mm"] == 6887.5
    assert all(face["area_outside_upper_wall_plan_m2"] == 0. for face in screen["faces"])
    assert all(face["pitch_deg"] == pytest.approx(30.) for face in screen["faces"])
    assert screen["load_basis_qualified"] is False and geometry == before


@pytest.mark.parametrize(("kind", "finding"), [
    ("boundary_ratio", "appendix_b1_height_or_aspect_ratio_outside_limit"),
    ("missing_ground", "ground_datum_required"),
    ("disconnected", "single_rectangular_wall_enclosure_not_established_across_storeys"),
    ("stepped", "single_rectangular_wall_enclosure_not_established_across_storeys"),
    ("projection", "roof_surface_beyond_upper_wall_plan_requires_underside_pressure_basis"),
])
def test_unsupported_evidence_does_not_clear_geometry(kind, finding):
    geometry = fixture()
    ground = 0.
    if kind == "boundary_ratio":
        ground = -150.
    elif kind == "missing_ground":
        ground = None
    elif kind == "disconnected":
        geometry["floors"][1]["walls"].pop(0)
    elif kind == "stepped":
        for wall in geometry["floors"][1]["walls"]:
            for key in ("start_x_mm", "end_x_mm"):
                if wall[key] == 8000.:
                    wall[key] = 4000.
    elif kind == "projection":
        for face in geometry["roof_geometry"]["faces"]:
            for vertex in face["vertices_mm"]:
                if vertex[0] == 8075.:
                    vertex[0] = 9075.
    result = assess_dpt_gable_geometry(geometry, ground_elevation_mm=ground)
    assert result["status"] == "GEOMETRY_NOT_ESTABLISHED"
    assert finding in result["findings"]
    if kind == "projection":
        assert sum(face["area_outside_upper_wall_plan_m2"] for face in result["faces"]) == pytest.approx(6.15)


def extended_roof_fixture():
    geometry = fixture()
    roof = geometry["roof_geometry"]
    roof["ridge_elevation_mm"] = 6000. + 3075. / math.sqrt(3.)
    for face in roof["faces"]:
        face["normal"][2] = math.sqrt(3.) / 2.
        for vertex in face["vertices_mm"]:
            if vertex[0] == 8075.:
                vertex[0] = 8575.
            if vertex[1] == 3000.:
                vertex[2] = roof["ridge_elevation_mm"]
    upper = geometry["floors"][1]
    for wall in upper["walls"]:
        wall["height_mm"] = 3000.
        for key in ("start_x_mm", "end_x_mm"):
            if wall[key] == 8000.:
                wall[key] = 5000.
    upper["openings"] = [{"host": wall["id"], "width_mm": 600., "height_mm": 900.} for wall in upper["walls"]]
    return geometry


def test_underside_split_measures_inner_wall_band_outside_and_gable_gaps():
    geometry = extended_roof_fixture()
    before = deepcopy(geometry)
    result = upper_roof_pressure_regions(geometry)
    totals = {code: sum(zone["projected_area_m2"] for zone in result["regions"] if zone["underside_region"] == code)
              for code in ("inside_upper_wall", "above_wall_band", "outside_upper_wall")}
    assert totals == pytest.approx({"inside_upper_wall": 28.3725, "above_wall_band": 3.3, "outside_upper_wall": 21.525})
    assert len({zone["zone_id"] for zone in result["regions"]}) == 16
    assert result["modeled_exterior_opening_area_m2"] == pytest.approx(2.16)
    # Four 75 mm slopes above the wall line, plus two triangular gables.
    assert sum(row["vertical_gap_area_m2"] for row in result["wall_top_to_roof_gaps"]) == pytest.approx(
        (22.*.075 + 2.*.5*6.*3.) / math.sqrt(3.),
    )
    assert not result["aerodynamic_closure_established"] and geometry == before


def test_internal_pressure_components_use_only_inner_projection_and_both_signs():
    geometry = extended_roof_fixture()
    site = {"v50_m_s": 25., "typhoon_factor": 1., "importance": "normal", "terrain": "A",
            "topography_pressure_multiplier": 1., "upstream_fetch_m": 0.,
            "building_height_m": geometry["roof_geometry"]["ridge_elevation_mm"]/1000}
    result = dpt_gable_internal_pressure_components(geometry, site, ground_elevation_mm=0.)
    cases = result["conditional_cases"]
    assert len(cases) == 4 and len(result["interior_zone_ids"]) == 2
    for state, iw in (("ULS", 1.), ("SLS", .75)):
        expected_q = .390625 * max(.9, (result["reference_height_m"]/10)**.2) * iw
        for scenario, coefficients in (("closed_storm_capable_openings_case_2", (-.45, .3)),
                                       ("large_opening_case_3", (-.7, .7))):
            for label, cpi in zip(("negative", "positive"), coefficients, strict=True):
                row = cases[f"{state}_{scenario}"]["signs"][label]
                pressure = expected_q * 2. * cpi
                assert row["outward_pressure_kn_m2"] == pytest.approx(pressure)
                vertical = 28.3725 * pressure
                assert row["resultant_about_model_origin_kn_knm"] == pytest.approx([
                    0., 0., vertical, 3.*vertical, -2.5*vertical, 0.,
                ], abs=1e-9)
    assert result["external_pressures"] is None and not result["load_basis_qualified"]


def test_underside_partition_rejects_a_normal_that_disagrees_with_the_roof_plane():
    geometry = extended_roof_fixture()
    geometry["roof_geometry"]["faces"][0]["vertices_mm"][0][2] -= 10.
    with pytest.raises(ValueError, match="normal differs"):
        upper_roof_pressure_regions(geometry)
