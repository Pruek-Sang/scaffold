"""Independent capacity and analytical endpoint controls, not full assembly approval."""
from copy import deepcopy
from math import asin, atan2, cos, pi, sin, sqrt

import pytest

from app.services.calculators.civil import (
    annular_fillet_weld_check,
    circular_section_elastic_check,
)
from app.services.calculators.roof_bearing_link_mechanics import (
    circular_end_flexibility,
    relative_end_motion,
)
from app.services.calculators.roof_calculated_link_rating import (
    POLICY,
    POLICY_WITH_HEAD,
    end_motion,
    interaction,
    lower_weld_capacities,
    material_strength,
    shaft_capacities,
    upper_weld_capacities,
    validate_policy,
)
from app.services.calculators.roof_link_design import (
    annular_weld_tool_body_bounds,
    flat_shaft_end_gap_bounds,
    select_flat_shaft_cut_length,
)


def test_flat_end_gap_envelope_covers_corner_and_interior_rotation():
    worst_angle = atan2(90, 301)
    bounds = flat_shaft_end_gap_bounds(90, (299, 302), (298, 301), .4)
    assert bounds["interference_governing_tilt_rad"] == pytest.approx(worst_angle)
    assert bounds["minimum_gap_per_end_mm"] == pytest.approx((299 - sqrt(301**2 + 90**2)) / 2)
    assert bounds["maximum_gap_per_end_mm"] == pytest.approx((302 - 298*cos(.4) + 90*sin(.4)) / 2)
    for height in (299, 300, 302):
        for length in (298, 299, 301):
            for angle in (0., .05, worst_angle, .4):
                gaps = [(height - length*cos(angle)) / 2 + side*45*sin(angle) for side in (-1, 1)]
                assert min(gaps) >= bounds["minimum_gap_per_end_mm"] - 1e-12
                assert max(gaps) <= bounds["maximum_gap_per_end_mm"] + 1e-12


def test_nominal_touch_fit_has_no_angular_or_length_reserve():
    nominal = flat_shaft_end_gap_bounds(90, (300, 300), (300, 300), 0.)
    assert nominal["minimum_gap_per_end_mm"] == nominal["maximum_gap_per_end_mm"] == 0.
    tilt = flat_shaft_end_gap_bounds(90, (300, 300), (300, 300), .001)
    assert tilt["minimum_gap_per_end_mm"] < 0 < tilt["maximum_gap_per_end_mm"]
    excess = flat_shaft_end_gap_bounds(90, (300, 300), (300, 300.1), 0.)
    assert excess["minimum_gap_per_end_mm"] == pytest.approx(-.05)
    with pytest.raises(ValueError, match="closed tilt bounds"):
        flat_shaft_end_gap_bounds(90, (300, 299), (300, 300), 0.)


def test_selects_cut_at_both_adverse_tolerances_and_rejects_loose_seat_range():
    options = dict(cut_tolerance_mm=.25, max_tilt_rad=.001,
                   axial_centring_tolerance_mm=.1, root_gap_per_end_mm=(.25, 1.5))
    result = select_flat_shaft_cut_length(90., (299.75, 300.25), **options)
    assert result["status"] == "GEOMETRY_CANDIDATE"
    assert result["selected_nominal_cut_mm"] == pytest.approx(298.250149125)
    assert result["minimum_gap_per_end_mm"] > .25
    assert result["maximum_gap_per_end_mm"] < 1.5
    for key, direction in (("minimum_nominal_cut_mm", -1), ("maximum_nominal_cut_mm", 1)):
        length = result[key]
        at_limit = flat_shaft_end_gap_bounds(90., (299.75, 300.25), (length - .25, length + .25), .001)
        beyond = length + direction * .001
        rejected = flat_shaft_end_gap_bounds(90., (299.75, 300.25), (beyond - .25, beyond + .25), .001)
        if direction < 0:
            assert at_limit["maximum_gap_per_end_mm"] + .1 == pytest.approx(1.5)
            assert rejected["maximum_gap_per_end_mm"] + .1 > 1.5
        else:
            assert at_limit["minimum_gap_per_end_mm"] - .1 == pytest.approx(.25)
            assert rejected["minimum_gap_per_end_mm"] - .1 < .25
    assert select_flat_shaft_cut_length(90., (299., 301.), **options)["status"] == "INFEASIBLE"


def test_cut_length_bound_includes_interior_angle_and_no_positive_space():
    options = dict(cut_tolerance_mm=0., max_tilt_rad=.4, axial_centring_tolerance_mm=0.)
    assert select_flat_shaft_cut_length(90., (300., 300.), **options,
                                       root_gap_per_end_mm=(0., 30.))["status"] == "INFEASIBLE"
    result = select_flat_shaft_cut_length(90., (300., 300.), **options, root_gap_per_end_mm=(0., 40.))
    assert result["status"] == "GEOMETRY_CANDIDATE"
    assert result["maximum_nominal_cut_mm"] == pytest.approx(sqrt(300**2 - 90**2))
    upper = result["maximum_nominal_cut_mm"]
    assert upper * cos(asin(.3)) + 90 * sin(asin(.3)) == pytest.approx(300.)
    assert select_flat_shaft_cut_length(90., (1., 2.), cut_tolerance_mm=0.,
                                       max_tilt_rad=0., axial_centring_tolerance_mm=0.,
                                       root_gap_per_end_mm=(.5, 1.))["reason"] == "no_positive_axial_space"
    with pytest.raises(ValueError, match="fit and weld gap bounds"):
        select_flat_shaft_cut_length(90., (299., 301.), cut_tolerance_mm=-.25,
                                     max_tilt_rad=0., axial_centring_tolerance_mm=0.,
                                     root_gap_per_end_mm=(0., 1.5))


def test_tool_envelope_respects_all_clearances_and_short_entry_slab():
    dimensions = dict(
        shaft_radius_mm=45., weld_leg_mm=12., pocket_clear_radius_mm=110.,
        open_slab_height_mm=50., absolute_end_offset_mm=5., relative_radial_uncertainty_mm=.3,
        tool_lead_mm=30., tool_body_length_mm=30., approach_angle_rad=pi / 4,
    )
    candidate = annular_weld_tool_body_bounds(**dimensions)
    assert candidate["limiting_condition"] == "shaft_and_nominal_weld"
    assert candidate["maximum_body_radius_mm"] == pytest.approx(30. / sqrt(2.) - 12.3)
    assert candidate["maximum_radial_spine_mm"] == pytest.approx(50. + 60. / sqrt(2.))
    restricted = annular_weld_tool_body_bounds(**{**dimensions, "open_slab_height_mm": 25.})
    assert restricted["limiting_condition"] == "open_slab"
    assert restricted["maximum_body_radius_mm"] == pytest.approx((25. - 30. / sqrt(2.)) / 2.)
    blocked = annular_weld_tool_body_bounds(**{**dimensions, "pocket_clear_radius_mm": 85.})
    assert blocked["maximum_body_radius_mm"] == 0.
    with pytest.raises(ValueError, match="positive geometry and tool approach"):
        annular_weld_tool_body_bounds(**{**dimensions, "approach_angle_rad": pi / 2})


def declaration():
    return {"schema":"scaffold.roof_vertical_bearing_link/4","diameter_mm":90.,"E_mpa":210000.,"nu":.3,
            "strength_basis":{"fy_mpa":315.,"gamma_m0":1.,"welds":{"lower":{
                "throat_mm":9.,"weaker_part_fu_mpa":470.,"beta_w":.9,"gamma_m2":1.25}}},
            "stability_basis":{"effective_length_mm":600.,"gamma_m1":1.,"basis_ref":"declared local length"}}


def plate():
    return {"declaration":{"plate_thickness_bounds_mm":[19.,21.],
                            "flexible_plate":{"steel_fy_mpa":345.,"gamma_m0":1.}}}


@pytest.mark.parametrize(("size","fy"),[(16.,355.),(16.01,345.),(40.,345.),(63.,335.),(80.,325.),(90.,315.),(100.,315.)])
def test_grade_strength_depends_on_actual_stock_size(size,fy):
    assert material_strength(size)["fy_mpa"]==fy


@pytest.mark.parametrize("size",[2.,100.01,float("nan"),True])
def test_unknown_stock_size_fails(size):
    with pytest.raises(ValueError,match="stock size"):
        material_strength(size)


def test_independent_axial_bending_torsion_and_weld_intercepts():
    d=declaration()
    cap=shaft_capacities(d,300.)
    a=pi*45.**2
    I=pi*45.**4/4.
    p=cap["pure_resistances"]
    assert p["axial_kn"]==pytest.approx(315.*a/1000.)
    assert p["bending_knm"]==pytest.approx(315.*I/45./1e6)
    assert p["torsion_knm"]==pytest.approx(315./sqrt(3.)*2*I/45./1e6)
    assert cap["euler_critical_kn"]==pytest.approx(pi*pi*210000.*I/600.**2/1000.)
    w=lower_weld_capacities(d,plate())
    wlim=w["pure_resistances"]
    r=470./(sqrt(3.)*.9*1.25)*2*pi*45.*9./1000.
    assert wlim["axial_kn"]==pytest.approx(r)
    assert wlim["bending_knm"]==pytest.approx(r*45./2000.)
    assert wlim["torsion_knm"]==pytest.approx(r*45./1000.)
    for scale in (0.,1.,2.,20.):
        action=[25.*scale,-13.*scale,100.*scale,1.5*scale,-2.*scale,.3*scale]
        assert interaction(action,cap)==pytest.approx(circular_section_elastic_check(90.,315.,1.,.3,action)["utilization_upper_bound"])
        assert interaction(action,w)==pytest.approx(annular_fillet_weld_check(90.,9.,470.,.9,1.25,action)["utilization_upper_bound"])
    # Fixed capacities are not increased to match higher demand.
    assert interaction([0.,0.,p["axial_kn"]*1.001,0.,0.,0.],cap)>1.
    assert shaft_capacities(d,300.)==cap


def test_policy_material_and_factor_mutations_fail_closed():
    validate_policy(POLICY)
    with pytest.raises(ValueError,match="explicit reviewed"):
        validate_policy({**POLICY,"fy_mpa":400.})
    d=declaration()
    d["strength_basis"]["fy_mpa"]=355.
    with pytest.raises(ValueError,match="material or factor"):
        shaft_capacities(d,300.)
    d=declaration()
    p=plate()
    p["declaration"]["plate_thickness_bounds_mm"]=[19.,50.]
    with pytest.raises(ValueError,match="thickness/material"):
        lower_weld_capacities(d,p)


def test_end_motion_removes_rigid_transport_and_preserves_equilibrium():
    d=declaration()
    flex=circular_end_flexibility(.3,90.,210000000.,.3)
    l={"length_mm":300.,"axis_point_mm":[100.,200.,300.],"contact_mm":[100.,200.,0.],
       "weight_kn":.15,"end_flexibility":flex}
    upper=[-2.,3.,100.,-.5,.7,.2]
    # BY shaft: force total is weight; moment total about bottom is zero.
    lower=[2.,-3.,-100.15,1.4,-.1,-.2]
    relative=relative_end_motion(flex,[2.,-3.,-100.],[.5,-.7,-.2],-.15)
    bottom=[.01,-.02,.03,.001,.002,.003]
    top=[bottom[0]+.002*.3+relative[0],
         bottom[1]-.001*.3+relative[1],bottom[2]+relative[2],
         *[bottom[i]+relative[i] for i in (3,4,5)]]
    out=end_motion(d,l,top,bottom,upper,lower,1.)
    assert out["within_numerical_bound"]
    assert out["residual_m_rad"]==pytest.approx([0.]*6,abs=1e-12)
    wrong=deepcopy(top);wrong[0]+=.001
    with pytest.raises(ValueError,match="end motion differs"):
        end_motion(d,l,wrong,bottom,upper,lower,1.)
    wrong=deepcopy(lower);wrong[2]+=1.
    with pytest.raises(ValueError,match="equilibrium differs"):
        end_motion(d,l,top,bottom,upper,wrong,1.)


def test_upper_weld_uses_actual_thick_stock_and_landing():
    d=declaration()
    d["lower_weld_position_allowance_mm"]=5.
    d["strength_basis"]["welds"]["upper"]={**d["strength_basis"]["welds"]["lower"],"weaker_part_fu_mpa":450.}
    hub={"point_mm":[0.,0.,0.],"recess_half_width_mm":110.,"recess_half_depth_mm":110.,
         "outer_vertices_mm":[[x,y,z] for x in (-190.,190.) for y in (-300.,300.) for z in (-100.,200.)],
         "outer_planes_local":[[1.,0.,0.,-190.],[-1.,0.,0.,-190.],
                               [0.,1.,0.,-300.],[0.,-1.,0.,-300.],
                               [0.,0.,1.,-200.],[0.,0.,-1.,-100.]]}
    source={"longitudinal_axis":0,"longitudinal_cut_mm":190.}
    validate_policy(POLICY_WITH_HEAD)
    cap=upper_weld_capacities(d,hub,source,[0.,0.,0.],POLICY_WITH_HEAD)
    assert cap["actual_width_mm"]==380.
    assert cap["pure_resistances"]["axial_kn"]==pytest.approx(450./(sqrt(3.)*.9*1.25)*2*pi*45.*9./1000.)
    assert cap["parent_materials"][1]["fy_mpa"]==265.
    assert cap["landing"]["margin_mm"]==pytest.approx(110.-45.-sqrt(2.)*9.-5.)
    for defect in ("stock","fu","landing","policy"):
        bad_d,bad_h,bad_s,bad_p=deepcopy((d,hub,source,POLICY_WITH_HEAD))
        if defect=="stock":
            bad_h["outer_vertices_mm"][0][0]=-250.
        elif defect=="fu":
            bad_d["strength_basis"]["welds"]["upper"]["weaker_part_fu_mpa"]=470.
        elif defect=="landing":
            bad_h["recess_half_width_mm"]=50.
        else:
            bad_p["solid_head_stock"]["fy_mpa"]=355.
        with pytest.raises(ValueError):
            upper_weld_capacities(bad_d,bad_h,bad_s,[0.,0.,0.],bad_p)

@pytest.mark.parametrize("thickness",[19.,20.,21.])
def test_plate_wrench_transport_preserves_top_action(thickness):
    from app.services.calculators.roof_calculated_link_rating import plate_bottom_wrench

    top=[3.,-5.,8.,.25,-.5,.1]
    out=plate_bottom_wrench(top,thickness)
    assert out["force_kn"]==top[:3]
    assert out["moment_knm"]==pytest.approx([
        top[3]-thickness/1000.*top[1],
        top[4]+thickness/1000.*top[0],top[5]])
    assert plate_bottom_wrench([0.,0.,8.,0.,0.,0.],thickness)["moment_knm"]==[0.,0.,0.]


@pytest.mark.parametrize("top,t",[([0.]*5,20.),([0.]*6,0.),
                                   ([0.]*6,float("nan")),([float("inf")]*6,20.)])
def test_plate_wrench_transport_rejects_incomplete_data(top,t):
    from app.services.calculators.roof_calculated_link_rating import plate_bottom_wrench

    with pytest.raises(ValueError,match="finite top wrench"):
        plate_bottom_wrench(top,t)


def test_review_rejects_stale_physical_frame():
    from app.services.calculators.roof_calculated_link_rating import review_lower_receiver_plates

    with pytest.raises(ValueError,match="current source-bound"):
        review_lower_receiver_plates({},{"source_sha256":"stale","multiport_qualification":{}}, {})

def test_lateral_offset_bound_against_explicit_wrench_transport():
    import numpy as np
    from app.services.calculators.roof_calculated_link_rating import lateral_offset_interaction_bound

    cap=shaft_capacities(declaration(),300.)
    w=[-12.,23.,100.,1.2,-.8,.4]
    assert lateral_offset_interaction_bound(w,cap,0.)==pytest.approx(interaction(w,cap))
    for e in (5.,7.):
        bound=lateral_offset_interaction_bound(w,cap,e)
        assert bound>=interaction(w,cap)
        for theta in np.linspace(0.,2*pi,73):
            delta=e/1000.*np.array([np.cos(theta),np.sin(theta),0.])
            moment=np.asarray(w[3:])-np.cross(delta,w[:3])
            shifted=[*w[:3],*moment.tolist()]
            assert interaction(shifted,cap)<=bound+1e-12
    for e in (-1.,float("nan"),True,51.):
        with pytest.raises(ValueError,match="finite bounded lateral offset"):
            lateral_offset_interaction_bound(w,cap,e)
