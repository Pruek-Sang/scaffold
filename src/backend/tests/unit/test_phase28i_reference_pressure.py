"""Prescribed net pressure cases, never aerodynamic qualification."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_wind_profile import reference_pressure_cases
from app.services.calculators.roof_wind_design import compile_declared_wind_cases
from app.services.calculators.roof_normal_pressure_transfer import _case_pressures
from tests.unit.test_phase28i_link_wind_design import site


def plane():
    return {"properties":{"solved_geometry":{"faces":[
        {"id":"F1","vertices_mm":[[0.,0.,8000.],[2000.,0.,8000.],
            [2000.,1000.,10000.],[0.,1000.,10000.]]},
        {"id":"F2","vertices_mm":[[0.,1000.,10000.],[2000.,1000.,10000.],
            [2000.,2000.,8000.],[0.,2000.,8000.]]},
    ]}}}


def test_all_signed_patterns_have_exact_prescribed_net_pressure():
    roof=plane()
    before=deepcopy(roof)
    cases=reference_pressure_cases(roof,site=site(),ground_elevation_mm=0.,
                                   strength_kn_m2=1.,service_kn_m2=.75)
    template={"schema":"scaffold.roof_normal_pressure_transfer/4",
              "roof_geometry_sha256":"unit-geometry","transfer_basis_ref":"unit",
              "stations_mm_by_member":{"M":[10.,50.]},
              "projected_vertical_kn_m2_by_case":{"ROOF_LIVE":-1.},"cases":{}}
    compiled=compile_declared_wind_cases(template,site_ref="Synthetic unit site",
            coefficient_domain_ref="Prescribed net reference pressure; not design wind",
            site=site(),cases=cases)
    assert len(cases)==8
    for state,mag in (("ULS",1.),("SLS",.75)):
        patterns=[]
        for name,row in compiled["cases"].items():
            if "_"+state+"_" not in name:
                continue
            p=_case_pressures(row,compiled["schema"])
            assert set(p)=={"F1","F2"}
            assert [abs(p[k]) for k in ("F1","F2")]==pytest.approx([mag,mag])
            signs=tuple(1 if p[k]>0 else -1 for k in ("F1","F2"))
            patterns.append(signs)
        assert set(patterns)=={(-1,-1),(-1,1),(1,-1),(1,1)}
    assert roof==before


@pytest.mark.parametrize("strength,service",[(0.,.5),(1.,2.),(float("nan"),.5),(1.,-1.)])
def test_reference_pressure_requires_valid_explicit_magnitudes(strength,service):
    with pytest.raises(ValueError,match="explicit positive reference pressure"):
        reference_pressure_cases(plane(),site=site(),ground_elevation_mm=0.,
                                 strength_kn_m2=strength,service_kn_m2=service)


@pytest.mark.parametrize("defect,match",[("height","reference height"),
    ("triangle","rectangular projected"),("overlap","overlapping actual"),("duplicate","two actual")])
def test_reference_patterns_reject_wrong_actual_geometry(defect,match):
    roof=plane()
    rows=roof["properties"]["solved_geometry"]["faces"]
    if defect=="height":
        rows[0]["vertices_mm"][2][2]=11000.
    elif defect=="triangle":
        rows[0]["vertices_mm"].pop(0)
    elif defect=="overlap":
        rows[1]["vertices_mm"]=deepcopy(rows[0]["vertices_mm"])
    else:
        rows[1]["id"]="F1"
    with pytest.raises(ValueError,match=match):
        reference_pressure_cases(roof,site=site(),ground_elevation_mm=0.,
                                 strength_kn_m2=1.,service_kn_m2=.75)

def test_reference_profile_uses_only_new_wind_and_preserves_gravity(monkeypatch):
    from app.services.calculators import roof_framing_draft, roof_shell_matrix_producer
    from app.services.calculators.roof_wind_profile import (
        prepare_reference_pressure_scenario, validate_compiled_wind_basis,
    )
    from tests.unit.test_phase28i_thai_strength_combinations import source

    old,_,raw,_=source()
    roof=plane()
    roof["id"]="R"
    combos={**raw["load_combinations"],"G":{"SELF_WEIGHT":1.,"COVERING_DEAD":1.,
            "EQUIPMENT":1.,"ROOF_LIVE":1.},"UP":{"SELF_WEIGHT":1.,"UPLIFT":1.}}
    seed={"gravity_analysis":{"multiport_qualification_catalog":[],
        "multiport_joint_stiffness_by_roof":{"R":{"rows":["unit-control"]}},
        "normal_pressure_transfer_by_roof":{"R":old},"combinations":combos}}
    before=deepcopy(seed)
    monkeypatch.setattr(roof_framing_draft,"propose_roof_framing",
                        lambda *_:{"ancillary_geometry":{"roof_planes":[roof]}})

    def bind(snapshot, original, candidate, worker):
        assert original==before
        g=candidate["gravity_analysis"]
        assert "multiport_joint_stiffness_by_roof" not in g
        g["multiport_joint_stiffness_by_roof"]=deepcopy(
            original["gravity_analysis"]["multiport_joint_stiffness_by_roof"])
        return candidate,{"R":[]}

    monkeypatch.setattr(roof_shell_matrix_producer,"prepare_changed_receiver_profile",bind)
    result=prepare_reference_pressure_scenario({},seed,strength_kn_m2=1.,service_kn_m2=.75)
    g=result["gravity_analysis"]
    assert seed==before
    new=g["normal_pressure_transfer_by_roof"]["R"]
    validate_compiled_wind_basis(new)
    assert new["wind_design_basis"]["basis_kind"]=="synthetic_qa"
    assert not set(new["cases"])&set(old["cases"])
    assert len(new["cases"])==8
    assert len(new["wind_design_basis"]["combinations"])==12
    assert all(g["combinations"][k]==combos[k] for k in ("G","UP","THAI7_GRAVITY"))
    assert g["multiport_joint_stiffness_by_roof"]==seed["gravity_analysis"]["multiport_joint_stiffness_by_roof"]
    assert g["multiport_qualification_catalog"]==[]
