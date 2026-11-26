"""Roof-face depth ordering must not change quantity or invent surface geometry."""
from copy import deepcopy

import pytest
from shapely.geometry import box

from app.services.calculators.roof_geometry import solve_declared_mono_roof
from app.services.generators import roof_material_presentation as presentation


def roof(outline, eave, direction=90.):
    return solve_declared_mono_roof(
        footprint_mm=outline, roof_type="mono_pitch", slope_deg=10.,
        eave_elevation_mm=eave, overhang_mm=0., slope_direction_deg=direction)


def visibility(sources):
    assert hasattr(presentation, "roof_plan_material_visibility"), "ROOF_PLAN_HATCH_IGNORES_OCCLUDING_FACES"
    return presentation.roof_plan_material_visibility(sources)


def test_upper_patch_cuts_hole_without_changing_roof_quantities():
    lower = roof([(0.,0.),(8000.,0.),(8000.,6000.),(0.,6000.)],3000.)
    upper = roof([(2000.,2000.),(4000.,2000.),(4000.,4000.),(2000.,4000.)],6000.)
    sources = {"lower": lower, "upper": upper}
    before = deepcopy(sources)
    actual = visibility(sources)
    assert sources == before
    lower_region = actual["lower","F1"]
    assert lower_region.equals(box(0,0,8000,6000).difference(box(2000,2000,4000,4000)))
    assert len(lower_region.interiors) == 1 and lower_region.area == 44e6
    assert actual["upper","F1"].equals(box(2000,2000,4000,4000))
    hatch = presentation.make_roof_covering_hatch(
        lower["faces"][0]["vertices_mm"],"metal_sheet",lower["faces"][0]["fall_direction_xy"],
        model_per_paper_mm=100, visible_region=lower_region)
    lines = list(presentation.roof_covering_segments(hatch))
    assert lines
    from shapely.geometry import LineString
    assert all(LineString([(a.x,a.y),(b.x,b.y)]).intersection(box(2000,2000,4000,4000)).length < 1e-6
               for a,b in lines)


def test_crossing_surfaces_choose_actual_height_not_list_order():
    outline = [(0.,0.),(8000.,0.),(8000.,6000.),(0.,6000.)]
    a,b = roof(outline,3000.,90.),roof(outline,3000.,270.)
    first = visibility({"north":a,"south":b})
    second = visibility({"south":b,"north":a})
    assert first.keys() == second.keys()
    assert all(first[key].equals(second[key]) for key in first)
    assert first["north","F1"].equals(box(0,0,8000,3000))
    assert first["south","F1"].equals(box(0,3000,8000,6000))


def test_coplanar_overlapping_sources_cannot_silently_choose_one():
    solved = roof([(0.,0.),(8000.,0.),(8000.,6000.),(0.,6000.)],3000.)
    with pytest.raises(ValueError,match="coplanar overlapping"):
        visibility({"a": solved,"b": deepcopy(solved)})
