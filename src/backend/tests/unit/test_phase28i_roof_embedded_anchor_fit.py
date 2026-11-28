"""Independent conservative geometry controls; no concrete capacity claims."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_embedded_anchor_fit import (
    assess_embedded_anchor_fit,
    propose_narrow_anchor_layout,
)


from tests.helpers.roof_embedded_anchor_fit import proposed_anchor_geometry as declaration


def assess(decl, plate=(150.,150.,25.), column=(200.,200.,2700.)):
    return assess_embedded_anchor_fit(decl, column_mm=column, plate_mm=plate)


def test_actual_tolerance_minima_and_nominal_custom_candidate():
    original = declaration()
    result = assess(original)
    assert result["status"] == "within_declared_geometry_bounds"
    assert result["minimum_axis_edge_mm"] == pytest.approx(57.)
    assert result["minimum_axis_spacing_mm"] == pytest.approx(50.)
    assert result["minimum_head_cover_mm"] == pytest.approx(46.5)
    assert result["minimum_longitudinal_bar_clearance_mm"] > 2.
    assert result["minimum_tie_clearance_mm"] > 2.
    assert result["minimum_cage_cover_mm"] == pytest.approx(26.)
    assert result["studs"][0]["xy_mm"] == [-33.,-33.]
    assert len(result["studs"]) == 4
    assert not result["capacity_approval"] and original == declaration()
    assert assess(original) == result


def test_original_90_grid_fails_full_tolerance_not_just_nominal():
    strong = declaration(90.,40.,16.)
    strong["total_depth_mm"] = 285.
    result = assess(strong)
    assert result["minimum_axis_edge_mm"] == pytest.approx(45.)
    assert "axis_edge" in result["failed_checks"]
    assert "longitudinal_bar_clearance" in result["failed_checks"]
    assert result["status"] == "geometry_shortfall"


def test_standard_60_grid_has_head_clearance_but_axis_spacing_shortfall():
    result = assess(declaration(60.), (100.,100.,8.))
    assert result["minimum_axis_spacing_mm"] == pytest.approx(44.)
    assert result["minimum_axis_edge_mm"] == pytest.approx(60.)
    assert result["status"] == "geometry_shortfall"
    assert "axis_spacing" in result["failed_checks"]


def test_search_is_bounded_independent_of_roof_demands():
    seed = declaration()
    result = propose_narrow_anchor_layout(seed, column_mm=(200.,200.,2700.),
                                         plate_mm=(150.,150.,25.), grid_candidates_mm=[60.,64.,66.,68.,70.,90.])
    assert result["status"] == "candidate_geometry_found"
    assert result["selected"]["stud_grid_mm"] == [66.,66.]
    assert result["evaluated_count"] == 6
    assert result["checks"][0]["status"] == "geometry_shortfall"
    assert not result["capacity_approval"]
    assert seed == declaration()
    rejected = propose_narrow_anchor_layout(seed, column_mm=(200.,200.,2700.),
                                            plate_mm=(150.,150.,25.), grid_candidates_mm=[60.,64.])
    assert rejected["status"] == "no_compatible_geometry"
    assert rejected["selected"] is None


@pytest.mark.parametrize("defect",["missing_cage","bool_diameter","bad_head","bad_depth","bad_mandrel","bad_tolerance"])
def test_invalid_geometry_fails_closed(defect):
    s = deepcopy(declaration())
    if defect=="missing_cage":
        s.pop("cage")
    elif defect=="bool_diameter":
        s["stud_diameter_mm"]=True
    elif defect=="bad_head":
        s["head_diameter_mm"]=5.
    elif defect=="bad_depth":
        s["total_depth_mm"]=1.
    elif defect=="bad_mandrel":
        s["cage"]["tie_mandrel_diameter_mm"]=0.
    elif defect=="bad_tolerance":
        s["tolerances_mm"]["stud_location"]=-1.
    with pytest.raises(ValueError, match="ROOF_EMBEDDED_ANCHOR"):
        assess(s)

def test_larger_physical_head_envelope_and_compaction_gap_are_not_assumed_clear():
    large = declaration(head=25.)
    assert "longitudinal_bar_clearance" in assess(large)["failed_checks"]
    proposed = declaration()
    proposed["minimum_metal_clearance_mm"] = 20.
    assert "longitudinal_bar_clearance" in assess(proposed)["failed_checks"]
    assert assess(proposed)["status"] == "geometry_shortfall"
