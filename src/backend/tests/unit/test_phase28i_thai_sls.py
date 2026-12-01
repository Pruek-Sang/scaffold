"""Thai roof Table 1: actual supported and cantilever lengths."""
import pytest
from app.services.calculators.civil import thai_2567_roof_deflection_limit_mm
from app.services.calculators.roof_thai_sls import BASIS, V2, validate_request


@pytest.mark.parametrize("ceiling,divisors", [
    ("plastered", (360,360,240)),
    ("unplastered", (240,240,180)),
    ("none", (180,180,120)),
])
def test_table1(ceiling, divisors):
    for effect, d in zip(("live","wind","dead_plus_live"),divisors,strict=True):
        assert thai_2567_roof_deflection_limit_mm(3975.,ceiling,effect)==pytest.approx(3975./d)
        assert thai_2567_roof_deflection_limit_mm(3975.,ceiling,effect,cantilever=True)==pytest.approx(7950./d)


@pytest.mark.parametrize("bad", [0., -1., float("nan"), True])
def test_invalid_span(bad):
    with pytest.raises(ValueError):
        thai_2567_roof_deflection_limit_mm(bad,"plastered","live")


def test_total_and_live_increment_are_independent_load_cases():
    r={"schema":V2,"basis_ref":BASIS,"ceiling":"plastered","total_case":"G","dead_case":"D"}
    dead={"SELF_WEIGHT":1.,"COVERING_DEAD":1.,"EQUIPMENT":1.}
    combinations={"G":{**dead,"ROOF_LIVE":1.},"D":dead}
    validate_request(r,combinations)
    with pytest.raises(ValueError,match="dead-only"):
        validate_request(r,{"G":combinations["G"],"D":{**dead,"EQUIPMENT":0.}})
    with pytest.raises(ValueError,match="dead-only"):
        validate_request(r,{"G":{**combinations["G"],"WIND":1.},"D":dead})
    with pytest.raises(ValueError,match="explicit Thai"):
        validate_request({**r,"ceiling":"unknown"},combinations)
