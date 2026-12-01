"""Thai strength action factors; not an aerodynamic or assembly approval."""
from copy import deepcopy

import pytest

from app.services.calculators.roof_wind_design import compile_declared_wind_cases
from app.services.calculators.roof_wind_profile import (
    THAI_STRENGTH_METHOD,
    THAI_WIND_BASIS_SCHEMA,
    thai_strength_rows,
    validate_compiled_wind_basis,
    validate_frame_wind_basis,
)
from tests.unit.test_phase28i_link_wind_design import site


def source():
    t={"schema":"scaffold.roof_normal_pressure_transfer/4",
       "roof_geometry_sha256":"unit-geometry","transfer_basis_ref":"unit",
       "stations_mm_by_member":{"m":[10.,50.]},
       "projected_vertical_kn_m2_by_case":{"COVERING_DEAD":-.5,"EQUIPMENT":-.25,"ROOF_LIVE":-1.,"UPLIFT":1.},
       "cases":{}}
    z={"face_id":"F","projected_bounds_mm":[0.,0.,100.,100.],"basis_ref":"unit coefficient",
       "z_external_m":10.,"z_opposite_m":10.,"c_external":-1.,"c_opposite":.2}
    c={k:{"limit_state":state,"basis_ref":"unit wind","pressure_zones":{"Z":z}}
       for k,state in (("W1","ULS"),("W2","ULS"),("WS","SLS"))}
    args={"site_ref":"unit site","coefficient_domain_ref":"unit coefficient","site":site(),"cases":c}
    t=compile_declared_wind_cases(t,**args)
    p={"schema":THAI_WIND_BASIS_SCHEMA,"basis_kind":"synthetic_qa","ground_elevation_mm":0.,
       **deepcopy(args),"strength_combination_method":deepcopy(THAI_STRENGTH_METHOD)}
    rows=thai_strength_rows(t,p)
    p["combinations"]={**{k:v for k,v in rows.items() if k!="THAI7_GRAVITY"},
                       "SLS_W":{"SELF_WEIGHT":1.,"WS":1.}}
    p["classifications"]={k:("SLS" if k=="SLS_W" else "ULS") for k in p["combinations"]}
    t["wind_design_basis"]=p
    raw={"load_cases":sorted(set(t["projected_vertical_kn_m2_by_case"])|set(c)|{"SELF_WEIGHT"}),
         "roof_normal_pressure_transfer":t,
         "load_combinations":{**deepcopy(p["combinations"]),"THAI7_GRAVITY":rows["THAI7_GRAVITY"]}}
    plane={"properties":{"solved_geometry":{"faces":[{"vertices_mm":[[0.,0.,10000.]]}]}}}
    return t,p,raw,plane


def test_exact_thai_strength_factors_and_signed_wind():
    t,p,raw,plane=source()
    before=deepcopy((t,p,raw,plane))
    expected={"SELF_WEIGHT":1.4,"COVERING_DEAD":1.4,"EQUIPMENT":1.4,"ROOF_LIVE":1.7}
    rows=thai_strength_rows(t,p)
    assert len(rows)==5 and rows["THAI7_GRAVITY"]==expected
    for w in ("W1","W2"):
        assert rows["THAI7_"+w+"_COMBINED"]=={"SELF_WEIGHT":1.05,"COVERING_DEAD":1.05,
            "EQUIPMENT":1.05,"ROOF_LIVE":1.275,w:1.6}
        assert rows["THAI7_"+w+"_STABILIZING"]=={"SELF_WEIGHT":.9,"COVERING_DEAD":.9,"EQUIPMENT":.9,w:1.6}
    validate_compiled_wind_basis(t)
    validate_frame_wind_basis(plane,raw)
    assert (t,p,raw,plane)==before
    assert p["basis_kind"]=="synthetic_qa"


@pytest.mark.parametrize("defect",["omit","factor","misclassify","extra_load","gravity","policy","upward_dead","packet_only"])
def test_rejects_missing_or_altered_strength_cases(defect):
    t,p,raw,plane=source()
    k="THAI7_W1_STABILIZING"
    if defect=="omit":
        del p["combinations"][k];del p["classifications"][k];del raw["load_combinations"][k]
    elif defect=="factor":
        p["combinations"][k]["SELF_WEIGHT"]=1.;raw["load_combinations"][k]["SELF_WEIGHT"]=1.
    elif defect=="misclassify":
        p["classifications"][k]="SLS"
    elif defect=="extra_load":
        raw["load_cases"].append("SNOW")
    elif defect=="gravity":
        raw["load_combinations"]["THAI7_GRAVITY"]["ROOF_LIVE"]=1.5
    elif defect=="policy":
        p["strength_combination_method"]["permanent_actions"].remove("EQUIPMENT")
    elif defect=="upward_dead":
        t["projected_vertical_kn_m2_by_case"]["EQUIPMENT"]=.25
    else:
        raw["load_combinations"][k]["SELF_WEIGHT"]=1.
    with pytest.raises(ValueError,match="ROOF_WIND_PROFILE"):
        validate_frame_wind_basis(plane,raw)
