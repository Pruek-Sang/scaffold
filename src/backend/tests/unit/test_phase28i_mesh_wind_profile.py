from copy import deepcopy

import numpy as np
import pytest
from scipy.linalg import null_space

from app.services.calculators.roof_mesh_convergence import compare_receiver_matrices
from app.services.calculators.roof_multiport_reanalysis import rigid_ports
from app.services.calculators.roof_wind_profile import replace_wind_combinations


def matrices():
    points = [[-100., 0., 0.], [100., 0., 0.]]
    q = rigid_ports(np.asarray(points))
    z = null_space(q.T)
    k = z@np.diag([1., 2., 4., 8., 16., 32.])@z.T*1000
    gravity = np.linalg.pinv(q.T)@np.array([0., 0., -77., 0., 0., 0.])
    request = {"node_id":"N", "ports":[{"name":n,"face_mm":p} for n,p in zip(("A","B"),points,strict=True)],
               "point_mm":[0.,0.,0.], "centroid_mm":[0.,0.,0.],
               "volume_mm3":1e6, "density_kn_m3":77.}
    row = {"node_id":"N", "port_names":["A","B"], "points_mm":points,
           "K_n_mm":k.tolist(), "gravity_n":gravity.tolist(), "mesh_size_mm":40., "minimum_sicn":.1}
    return request,row,z


def test_mesh_generalized_energy_weak_mode_and_port_reorder():
    req, coarse, z = matrices()
    fine = deepcopy(coarse)
    fine["mesh_size_mm"] = 32.
    fine["K_n_mm"] = (np.array(coarse["K_n_mm"])+.2*1000*np.outer(z[:,0],z[:,0])).tolist()
    r = compare_receiver_matrices(req,coarse,fine,energy_tolerance=.1,gravity_tolerance=.1)
    assert r["max_relative_energy_change"] == pytest.approx(.2)
    assert not r["within_declared_tolerances"]
    order = list(range(6,12))+list(range(6))
    fine["port_names"].reverse()
    fine["points_mm"].reverse()
    fine["K_n_mm"] = np.asarray(fine["K_n_mm"])[np.ix_(order,order)].tolist()
    fine["gravity_n"] = np.asarray(fine["gravity_n"])[order].tolist()
    after = compare_receiver_matrices(req,coarse,fine,energy_tolerance=.21,gravity_tolerance=.1)
    assert after["max_relative_energy_change"] == pytest.approx(.2)
    assert after["within_declared_tolerances"]


def test_mesh_rejects_same_size_and_bad_gravity():
    req,coarse,_ = matrices()
    fine = deepcopy(coarse)
    with pytest.raises(ValueError,match="smaller"):
        compare_receiver_matrices(req,coarse,fine,energy_tolerance=.1,gravity_tolerance=.1)
    fine["mesh_size_mm"] = 32.
    fine["gravity_n"][2] *= 2.
    with pytest.raises(ValueError,match="gravity"):
        compare_receiver_matrices(req,coarse,fine,energy_tolerance=.1,gravity_tolerance=.1)


def load_basis():
    old = {"G":{"SELF_WEIGHT":1.,"DEAD":1.}, "STR":{"SELF_WEIGHT":1.35,"DEAD":1.35},
           "TRIAL":{"SELF_WEIGHT":1.,"W0":1.}}
    states = {"W1":"ULS","W2":"SLS"}
    new = {"U":{"SELF_WEIGHT":1.,"W1":1.}, "S":{"SELF_WEIGHT":1.,"DEAD":1.,"W2":1.}}
    classes = {"U":"ULS","S":"SLS"}
    return old,states,new,classes


def test_replace_only_wind_preserves_gravity_cases():
    old,states,new,classes = load_basis()
    before = deepcopy(old)
    result = replace_wind_combinations(old,{"W0"},states,new,classes)
    assert old==before
    assert result=={"G":old["G"],"STR":old["STR"],**new}


@pytest.mark.parametrize("defect",["cross_state","missing","gravity","zero_weight","unknown"])
def test_bad_wind_classification_or_replacement(defect):
    old,states,new,classes = load_basis()
    if defect=="cross_state":
        classes["U"]="SLS"
    elif defect=="missing":
        new.pop("U");classes.pop("U")
    elif defect=="gravity":
        new["G"]=new.pop("U");classes["G"]=classes.pop("U")
    elif defect=="zero_weight":
        new["U"]["SELF_WEIGHT"]=0.
    elif defect=="unknown":
        new["U"]["W0"]=1.
    with pytest.raises(ValueError,match="ROOF_WIND_PROFILE"):
        replace_wind_combinations(old,{"W0"},states,new,classes)


def wind_packet():
    from app.services.calculators.roof_wind_design import compile_declared_wind_cases
    from app.services.calculators.roof_wind_profile import WIND_BASIS_SCHEMA

    t = {"schema":"scaffold.roof_normal_pressure_transfer/4","roof_geometry_sha256":"g",
         "transfer_basis_ref":"seed","stations_mm_by_member":{"m":[0.,10.]},
         "projected_vertical_kn_m2_by_case":{"DEAD":-.5},"cases":{}}
    site = {"v50_m_s":25.,"typhoon_factor":1.,"importance":"normal","terrain":"A",
            "building_height_m":10.,"upstream_fetch_m":0.,"topography_pressure_multiplier":1.}
    z = {"face_id":"F","projected_bounds_mm":[0.,0.,10.,10.],"basis_ref":"test",
         "z_external_m":10.,"z_opposite_m":10.,"c_external":-1.,"c_opposite":.2}
    cases = {k:{"limit_state":state,"basis_ref":"test","pressure_zones":{"z":z}}
             for k,state in (("W1","ULS"),("W2","SLS"))}
    _,_,combos,classes = load_basis()
    args = {"site_ref":"synthetic QA","coefficient_domain_ref":"synthetic QA","site":site,"cases":cases}
    source = compile_declared_wind_cases(t,**args)
    source["wind_design_basis"] = {"schema":WIND_BASIS_SCHEMA,"basis_kind":"synthetic_qa",
                                   "ground_elevation_mm":0.,**deepcopy(args),
                                   "combinations":combos,"classifications":classes}
    plane = {"properties":{"solved_geometry":{"faces":[{"vertices_mm":[[0.,0.,10000.]]}]}}}
    raw = {"roof_normal_pressure_transfer":source,"load_combinations":deepcopy(combos)}
    return plane,raw


@pytest.mark.parametrize("defect",[None,"pressure","site","height","combination","kind","classification"])
def test_frozen_wind_numeric_packet_replays_and_rejects_stale_source(defect):
    from app.services.calculators.roof_normal_pressure_transfer import (
        pressure_case_names,
    )
    from app.services.calculators.roof_wind_profile import validate_frame_wind_basis

    plane,raw = wind_packet()
    source=raw["roof_normal_pressure_transfer"]
    packet=source["wind_design_basis"]
    if defect=="pressure":
        source["cases"]["W1"]["pressure_zones"]["z"]["q_external_kn_m2"] *= 2
    elif defect=="site":
        packet["site"]["v50_m_s"] += 1
    elif defect=="height":
        plane["properties"]["solved_geometry"]["faces"][0]["vertices_mm"][0][2] += 1000
    elif defect=="combination":
        raw["load_combinations"]["U"]["W1"] *= 2
    elif defect=="kind":
        packet["basis_kind"]="approved"
    elif defect=="classification":
        packet["classifications"]["U"]="SLS"
    if defect is None:
        assert pressure_case_names(source)=={"W1","W2","DEAD"}
        validate_frame_wind_basis(plane,raw)
    else:
        with pytest.raises(ValueError,match="ROOF_WIND_PROFILE"):
            validate_frame_wind_basis(plane,raw)


def test_synthetic_wind_packet_cannot_enter_issued_qualification():
    from app.services.calculators.roof_multiport_qualification import (
        _validate_load_basis,
    )
    from app.services.calculators.roof_multiport_reanalysis import digest

    _,raw = wind_packet()
    load = {"load_basis_document_sha256":"x","coefficient_domain_document_sha256":"x",
            "site_ref":"test","standard_ref":"test",
            "pressure_source_sha256":digest(raw["roof_normal_pressure_transfer"]),
            "combinations_sha256":digest(raw["load_combinations"]),
            "strength_combinations":["U"],"serviceability_combinations":["S"],
            "wind_strength_combinations":["U"],"wind_serviceability_combinations":["S"]}
    with pytest.raises(ValueError,match="diagnostic wind source"):
        _validate_load_basis(raw,load)


@pytest.mark.parametrize("defect",[None,"missing","basis","case","legacy"])
def test_candidate_contact_uses_actual_model_and_never_falls_back(defect):
    from app.services.calculators.roof_framing_search import (
        _candidate_contact_calculation,
    )

    legacy={"schema":"scaffold.roof_embedded_anchor_contact_calculation/3",
            "basis":{"plate_mm":[150.,150.,20.]},"cases":{"G":{"ratio":1.01}}}
    actual={**deepcopy(legacy),"cases":{"G":{"ratio":.99}}}
    report={"bearing_contact_demands":{"B":{"anchor_contact_calculation":legacy}},
            "bearing_nodes":{"B":{}},"equilibrium":{"G":{}},
            "multiport_reanalysis":{"contact_checks":{"B":actual},"cases":{"G":{}}}}
    if defect=="legacy":
        report.pop("multiport_reanalysis")
        assert _candidate_contact_calculation(report,"B")== (legacy,"legacy_centre_axis")
    elif defect is None:
        assert _candidate_contact_calculation(report,"B")== (actual,"physical_multiport")
    else:
        if defect=="missing":
            report["multiport_reanalysis"]["contact_checks"].clear()
        elif defect=="basis":
            actual["basis"]["plate_mm"][2]=21.
        elif defect=="case":
            actual["cases"].clear()
        with pytest.raises(ValueError,match="physical contact"):
            _candidate_contact_calculation(report,"B")
