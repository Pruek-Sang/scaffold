"""Actual one-candidate solid bearing bridge refit and frozen replay."""
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_framing_draft as draft
from app.services.calculators.roof_bearing_hub_refit import (
    clipped_volume_moment,
    convex_volume_moment,
    refit_bearing_hubs,
)
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from app.services.calculators.roof_member_resize import expand_member_variants
from app.services.calculators.roof_support_resize import expand_support_variants
from tests.generators.test_phase28i_member_support_resize import catalog_option
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.generators.test_phase28i_splitting_reinforcement import reinforcement
from tests.generators.test_phase28i_support_stack_coupling import (
    COUPLED_SCHEMA,
    stack_basis,
)


def actual_refit_source(monkeypatch):
    original=draft.propose_roof_framing
    captured=[]
    def record(source,profile):
        if not captured:
            captured.append((deepcopy(source),deepcopy(profile)))
        return original(source,profile)
    with monkeypatch.context() as m:
        m.setattr(draft,"propose_roof_framing",record)
        _,_,ctx=_candidate(20.)
    source,seed=captured[0]
    g=seed["gravity_analysis"]
    g.pop("vertical_contact_ratings_by_column",None)
    for seats in g["assembly_seats_by_roof"].values():
        for seat in seats.values():
            calc=seat["anchor_calculation"]
            calc["flexible_plate"]["mesh_levels"]=[[6,2],[8,3]]
            calc["splitting_reinforcement"]=reinforcement()
    g["coupled_plate_contacts"]={"schema":COUPLED_SCHEMA,"basis_ref":"Actual gross column stack trial",
        "support_stack":stack_basis(min(r["level_z_mm"] for r in ctx["floors"]))}
    option=catalog_option(seed,8.,35.1,44.8,739,2230,1800,251,61.1,100,61.1,95.9,101,291,1590)
    support={"id":"D50","diameter_mm":50.,"upper_throat_mm":9.,"lower_throat_mm":9.,
             "plate_thickness_mm":20.,"stud_grid_mm":66.}
    profile,=expand_member_variants([seed],[option],8)
    profile,=expand_support_variants([profile],[support],8)
    return source,profile


def test_convex_clip_exact_control():
    vertices=np.array([[x,y,z] for x in (-50.,50.) for y in (-50.,50.) for z in (-50.,50.)])
    v,m=convex_volume_moment(vertices)
    assert v==pytest.approx(1e6)
    np.testing.assert_allclose(m,[0.,0.,0.],atol=1e-7)
    from scipy.spatial import ConvexHull

    planes=np.vstack((ConvexHull(vertices).equations,[[0.,0.,1.,0.]]))
    v,m=clipped_volume_moment(planes)
    assert v==pytest.approx(5e5)
    np.testing.assert_allclose(m/v,[0.,0.,-25.],atol=1e-7)


def test_refit_actual_four_heads_recompute_and_reject_changed_mass(monkeypatch):
    source,seed=actual_refit_source(monkeypatch)
    saved=deepcopy(seed)
    profile,geometry=refit_bearing_hubs(seed,220.,longitudinal_axis=0)
    assert seed==saved and len(geometry)==4
    assert all(g["net_hub_volume_mm3"]>g["old_volume_mm3"] for g in geometry)
    assert profile["gravity_analysis"]["combinations"]==seed["gravity_analysis"]["combinations"]
    proposal=draft.propose_roof_framing(source,profile)
    reports=draft.calculate_draft_gravity_reactions(proposal,proposal[draft.KEY])
    report,=reports.values()
    assert len(report["members"])==77 and len(report["fitted_joints"]["nodes"])==42
    assert len(report["solid_bearing_hubs"]["hubs"])==4
    assert report["section_fit_check"]["passes"]
    assert not report["capacity_approval"]
    assert not report["fitted_joints"]["preliminary_source_complete"]
    for row in report["equilibrium"].values():
        assert max(map(abs,row["residual_force_kn"]+row["residual_moment_knm"]))<1e-6
    plane,=proposal["ancillary_geometry"]["roof_planes"]
    plane={**deepcopy(plane),"vertices":[p[:2] for p in plane["properties"]["solved_geometry"]["boundary_mm"]]}
    ctx=draft._full_bearing_composition(proposal)
    plane["properties"]["frame_analysis_report"]=report
    assert validate_roof_frame_analysis(plane,ctx)==report
    broken=deepcopy(plane)
    del broken["properties"]["frame_analysis_report"]
    rows=broken["properties"]["frame_analysis"]["joint_self_weight"]["joints"]
    component=next(r for j in rows if j["node_id"]=="N0023" for r in j["components"]
                   if r["id"]=="N0023:net-miter-hub")
    component["volume_mm3"]*=.95
    with pytest.raises(ValueError,match="mass or centroid differs"):
        validate_roof_frame_analysis(broken,ctx)
    broken=deepcopy(plane)
    del broken["properties"]["frame_analysis_report"]
    next(iter(broken["properties"]["frame_analysis"]["solid_bearing_hubs"]["by_column"].values()))["longitudinal_cut_mm"]=210.
    with pytest.raises(ValueError,match="cut differs"):
        validate_roof_frame_analysis(broken,ctx)
    with pytest.raises(ValueError,match="new port must extend the actual old cut|two opposed"):
        refit_bearing_hubs(seed,220.,longitudinal_axis=1)
