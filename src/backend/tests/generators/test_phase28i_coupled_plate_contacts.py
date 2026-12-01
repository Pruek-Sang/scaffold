"""Coupled plate/frame verification on the existing physical Batch B model."""
import hashlib
from copy import deepcopy

import numpy as np
import pytest
from app.services.calculators import roof_fitted_joints as joints
from app.services.calculators.roof_embedded_plate_fem import (
    _Plate,
    coupled_plate_displacements,
)
from app.services.calculators.roof_frame_analysis import validate_roof_frame_analysis
from tests.generators.test_batch_b_source_dims import (
    _auxiliary_failure_summary,
    _generate_zip,
    declared_placement_hash,
    verify_dxf_zip_quality,
)
from tests.generators.test_phase28i_roof_flexible_plate_contact import _candidate
from tests.unit.test_phase28i_roof_embedded_plate_fem import XY, plate_basis


def test_condensed_zero_frame_stiffness_matches_independent_plate():
    p = _Plate(75.,20.,XY,50.,9.,plate_basis(),[6,2])
    top = np.array([3000.,-5000.,8000.,100000.,-200000.,100000.])
    s = np.array([1.,1.,1.,100.,100.,100.])
    q, iterations = coupled_plate_displacements([p],np.zeros((6,6)),top/s,[1.])
    bottom=top.copy()
    bottom[3:]+=np.cross([0.,0.,20.],top[:3])
    expected=p.solve({"force_kn":(bottom[:3]/1000).tolist(),
                      "moment_knm":(bottom[3:]/1e6).tolist()},1.)
    np.testing.assert_allclose(q/s,expected["top_work_conjugate_motion_mm_rad"],atol=1e-7,rtol=1e-6)
    assert 1<=iterations<=40


def test_two_coupled_ports_match_independent_reaction_replay():
    p = _Plate(75.,20.,XY,50.,9.,plate_basis(),[6,2])
    k = np.diag([100.,100.,1000.,200.,200.,300.])
    stiffness=np.block([[k,-k],[-k,k]])
    load=np.array([0.,0.,-35000.,0.,0.,0.,0.,0.,12000.,0.,0.,0.])
    q,_=coupled_plate_displacements([p,p],stiffness,load,[0.,1.])
    s=np.array([1.,1.,1.,100.,100.,100.])
    action=(load-stiffness@q).reshape(2,6)*s
    for i,w in enumerate(action):
        bottom=w.copy()
        bottom[3:]+=np.cross([0.,0.,20.],w[:3])
        r=p.solve({"force_kn":(bottom[:3]/1000).tolist(),
                   "moment_knm":(bottom[3:]/1e6).tolist()},float(i))
        np.testing.assert_allclose(q[6*i:6*i+6]/s,r["top_work_conjugate_motion_mm_rad"],
                                  atol=1e-7,rtol=1e-6)


def test_actual_batch_b_coupled_contact_reanalyses_every_case(monkeypatch):
    from app.services.calculators import roof_framing_draft as draft
    original=draft.propose_roof_framing
    captured=[]
    def record(source,profile):
        captured.append((deepcopy(source),deepcopy(profile)))
        return original(source,profile)
    with monkeypatch.context() as m:
        m.setattr(draft,"propose_roof_framing",record)
        data,plane,ctx=_candidate(20.)
    assert captured
    # Reduce mesh cost while preserving the two-level actual model.
    source,profile=captured[0]
    gravity=profile["gravity_analysis"]
    for seats in gravity["assembly_seats_by_roof"].values():
        for seat in seats.values():
            seat["anchor_calculation"]["flexible_plate"]["mesh_levels"]=[[6,2],[8,3]]
    baseline=draft.propose_roof_framing(source,profile)
    before=draft.calculate_draft_gravity_reactions(baseline,draft.read_roof_framing_basis(baseline))
    gravity["coupled_plate_contacts"]={"schema":"scaffold.roof_coupled_plate_contacts/2",
                                     "basis_ref":"Actual plate numerical coupling; trial springs only"}
    candidate=draft.propose_roof_framing(source,profile)
    after=draft.calculate_draft_gravity_reactions(candidate,draft.read_roof_framing_basis(candidate))
    old,=before.values()
    r,=after.values()
    assert len(r["fitted_joints"]["nodes"])==42
    assert len(r["bearing_links"])==4
    assert not r["fitted_joints"]["preliminary_source_complete"]
    assert not r["coupled_plate_contacts"]["capacity_approval"]
    for case in r["equilibrium"]:
        np.testing.assert_allclose(r["equilibrium"][case]["applied_force_kn"],
                                  old["equilibrium"][case]["applied_force_kn"],atol=1e-8)
        np.testing.assert_allclose(r["equilibrium"][case]["applied_moment_knm"],
                                  old["equilibrium"][case]["applied_moment_knm"],atol=1e-8)
    assert any(abs(link["contact_node"]["displacements"]["G"][2])>1e-8
               for link in r["bearing_links"].values())
    assert any(not np.allclose(r["bearing_links"][bid]["axis_actions"]["G"],
                              old["bearing_links"][bid]["axis_actions"]["G"])
               for bid in r["bearing_links"])
    for bid,link in r["bearing_links"].items():
        assert not any(link["restraints_at_contact"].values())
        assert all(link["reference_restraints_at_contact"].values())
        assert link["coupled_plate_contacts"]==gravity["coupled_plate_contacts"]
        assert r["bearing_contact_demands"][bid]["embedded_contact_application_sha256"] != (
            old["bearing_contact_demands"][bid]["embedded_contact_application_sha256"])
    print("COUPLED_CONTACT",r["coupled_plate_contacts"]["cases"])
    # Preserve actual source rejection and exact frozen replay.
    assert draft.calculate_draft_gravity_reactions(candidate,draft.read_roof_framing_basis(candidate))==after
    assert draft.calculate_draft_gravity_reactions(baseline,draft.read_roof_framing_basis(baseline))==before

    # Actual delivered source must independently reproduce the reanalysed
    # result, including the contact law and the exact support geometry.
    new_plane,=candidate["ancillary_geometry"]["roof_planes"]
    for key in ("structure_layout","structure_bearings","frame_analysis"):
        plane["properties"][key]=deepcopy(new_plane["properties"][key])
    plane["properties"]["frame_analysis_report"]=r
    assert validate_roof_frame_analysis(plane,ctx)==r
    stale=deepcopy(plane)
    stale["properties"]["frame_analysis"]["coupled_plate_contacts"]["basis_ref"]="Changed basis"
    with pytest.raises(ValueError,match="saved analysis differs"):
        validate_roof_frame_analysis(stale,ctx)
    model_hash=declared_placement_hash(data.dxf_composition)
    for device in data.dxf_composition.devices:
        device.source_ref["source_model_hash"]=model_hash
    delivery=verify_dxf_zip_quality(_generate_zip(data))
    assert delivery["local_verdict"]=="FAIL"
    assert "ROOF_STRUCTURE_NEEDS_DATA" in _auxiliary_failure_summary(delivery)["ROOF-PLAN"]["missing_sources"]


def test_nonphysical_condensed_contact_laws_rejected():
    p=_Plate(75.,20.,XY,50.,9.,plate_basis(),[6,2])
    with pytest.raises(ValueError,match="negative condensed"):
        coupled_plate_displacements([p],-np.eye(6),np.zeros(6),[1.])
    k=np.eye(6)
    k[0,1]=1.
    with pytest.raises(ValueError,match="not symmetric"):
        coupled_plate_displacements([p],k,np.zeros(6),[1.])
    with pytest.raises(ValueError,match="invalid condensed"):
        coupled_plate_displacements([p],np.eye(6),np.zeros(6),[-1.])


@pytest.mark.parametrize("legacy", [False, True])
def test_coupled_rating_requires_actual_translation_limits(tmp_path, monkeypatch, legacy):
    payload=b"Isolated method control, not a real engineering rating"
    digest=hashlib.sha256(payload).hexdigest()
    archive=tmp_path/"documents"
    archive.mkdir()
    (archive/digest).write_bytes(payload)
    monkeypatch.setattr(joints,"RATING_SCHEDULES",tmp_path)
    def signed(keys,value):
        return {sign:dict.fromkeys(keys,value) for sign in ("positive","negative")}
    axes=("fx_kn","fy_kn","fz_kn","mx_knm","my_knm","mz_knm")
    # A fixed reference datum is not a physical fixed support for coupling.
    link={"restraints_at_contact":dict.fromkeys(("DX","DY","DZ","RX","RY","RZ"),True),
          "axis_actions":{"UP":[0.,0.,-2.,0.,0.,0.]},
          "contact_node":{"displacements":{"UP":[0.,0.,0.,0.,0.,0.]}}}
    if not legacy:
        link["coupled_plate_contacts"]={"schema":"scaffold.roof_coupled_plate_contacts/2","basis_ref":"Method only"}
        link["reference_restraints_at_contact"]=link["restraints_at_contact"].copy()
        link["restraints_at_contact"]=dict.fromkeys(link["restraints_at_contact"],False)
    contact={"combinations":{"UP":{"force_kn":[0.,0.,2.],"moment_knm":[0.,0.,0.]}}}
    rating={"schema":"scaffold.roof_bearing_link_envelope/1","application_sha256":"a"*64,
            "detail_ref":"Method","rating_ref":"Method","revision":"1","source_document_sha256":digest,
            "assembly_materials_ref":"Method","restraint_and_offset_model_ref":"Method",
            "interfaces":{k:signed(axes,20.) for k in ("axis_on_roof","contact_on_support")},
            "contact_rotations":signed(("rx_rad","ry_rad","rz_rad"),.01)}
    def check():
        return joints._bearing_link_utilizations("a"*64,link,contact,rating,{"UP"},set(),coupled=True)
    with pytest.raises(ValueError,match="translation"):
        check()
    rating["schema"]="scaffold.roof_bearing_link_envelope/2"
    rating["contact_translations"]=signed(("dx_m","dy_m","dz_m"),.01)
    assert check()==pytest.approx({"UP":.2})
    link["contact_node"]["displacements"]["UP"][2]=-.009
    assert check()==pytest.approx({"UP":1.1})
