"""Lapin pinned reference benchmark and explicit limits of the section port."""
import math

import pytest
from app.services.calculators.civil import (
    lapin_rc_biaxial_screen,
    lapin_rc_moment_resistance,
)


def test_lapin_design_check_tests_strain_compatibility():
    # Source: DesignCheckTests.Strain_compatibility_gives_a_columns_moment_of_resistance.
    args = (300.,300.,50.,800.,25.,500.,1.,1.5,1.15)
    expected = 600.*.09 + .0008*(500e3/1.15)*.1
    assert expected == pytest.approx(88.7826086957)
    assert lapin_rc_moment_resistance(600.,*args) == pytest.approx(expected,abs=1e-7)
    assert lapin_rc_moment_resistance(2000.,*args) is None
    assert lapin_rc_moment_resistance(-400.,*args) is None


def test_biaxial_reference_exponent_and_simultaneous_actions():
    args = (300.,300.,50.,800.,25.,500.,1.,1.5,1.15)
    nrd = (300.*300.*25./1.5+800.*500./1.15)/1000.
    n = .4*nrd
    cap = lapin_rc_moment_resistance(n,*args)
    assert cap is not None and cap>0
    result=lapin_rc_biaxial_screen(n,.6*cap,-.6*cap,*args)
    assert result["reference_exponent"]==pytest.approx(1.25)
    assert result["utilization"]==pytest.approx((2*.6**1.25)**.8)
    assert not result["within_reference_section_screen"]
    assert not result["capacity_approval"]
    result=lapin_rc_biaxial_screen(-400.,0.,0.,*args)
    assert result["utilization"] is None and not result["within_reference_section_screen"]


@pytest.mark.parametrize("index,value", [(0,float("nan")),(1,0.),(3,150.),(4,4000.),(5,55.),(6,True),(7,.5),(8,0.),(9,1.)])
def test_section_reference_domain(index,value):
    args=[600.,300.,300.,50.,800.,25.,500.,1.,1.5,1.15]
    args[index]=value
    with pytest.raises(ValueError,match="CIVIL_RESISTANCE"):
        lapin_rc_moment_resistance(*args)


def test_symmetric_reference_steel_area_uses_actual_mm():
    area=4*math.pi*20.**2/4
    result=lapin_rc_biaxial_screen(100.,10.,15.,575.,575.,51.428932188,area,25.,400.,.85,1.5,1.15)
    assert result["within_reference_section_screen"]