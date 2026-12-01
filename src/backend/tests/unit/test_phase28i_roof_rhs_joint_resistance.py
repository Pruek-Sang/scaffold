"""Published local RHS-joint resistance benchmarks, not roof acceptance."""
import math

import pytest

from app.services.calculators.civil import RHSSection, assess_rhs_joint


def sec(b, h, t, fy=355., wpl_ip=None, wpl_op=None):
    return RHSSection(b, h, t, fy, 2, "EN 10219", wpl_ip, wpl_op)


def check(chord, brace, *, kind="T", angle=90., stress=0., n=0., mip=0., mop=0.,
          vip=0., vop=0., torsion=0.):
    return assess_rhs_joint(chord, brace, kind=kind, angle_deg=angle,
                            gamma_m5=1., chord_compression_stress_mpa=stress,
                            axial_compression_kn=n, moment_ip_knm=mip,
                            moment_op_knm=mop, shear_ip_kn=vip, shear_op_kn=vop,
                            torsion_knm=torsion)


@pytest.mark.parametrize("fy, expected", [(355., 257.3), (420., 290.)])
def test_ssab_handbook_2016_example_3_1(fy, expected):
    # SSAB EN 1993 Handbook 2016 pp173-174; Example 3.1 and its S355 comparison.
    report = check(sec(200, 200, 8, fy), sec(100, 100, 5, fy), kind="Y",
                   angle=45., stress=936e3/5924., n=-590.)
    assert report["axial_resistance_kn"] == pytest.approx(expected, abs=.15)
    assert report["interaction"] > 1.
    assert report["status"] == "covered_modes_shortfall"
    assert not report["capacity_approval"]


def test_ssab_handbook_2016_example_3_3():
    # Published X-joint: matched opposing braces, chord in tension.
    report = check(sec(200, 200, 8, 420.), sec(180, 180, 6, 420.), kind="X",
                   angle=30., stress=-620e3/5924., n=1000.)
    modes = report["axial_modes_kn"]
    assert modes["chord_interpolation"] == pytest.approx(1290., abs=2.)
    assert modes["punching_shear"] == pytest.approx(3017., abs=2.)
    assert modes["brace_effective_width"] == pytest.approx(1198., abs=1.)
    assert report["axial_resistance_kn"] == pytest.approx(1198., abs=1.)
    assert report["status"] == "within_covered_modes"
    assert not report["capacity_approval"]


def test_ssab_handbook_2016_example_3_11():
    # SSAB EN 1993 Handbook 2016 pp194-196, combined compression and bending.
    shape = sec(150, 150, 6, 420., 179900., 179900.)
    report = check(shape, shape, n=150., mip=15.)
    assert report["axial_resistance_kn"] == pytest.approx(381.4, abs=.2)
    assert report["moment_ip_resistance_knm"] == pytest.approx(36.7, abs=.05)
    assert report["moment_ip_modes_knm"]["brace_effective_width"] == pytest.approx(38.6, abs=.05)
    assert report["interaction"] == pytest.approx(.8020, abs=.001)
    assert not report["capacity_approval"]


def test_eta_uses_chord_width_not_brace_width():
    # Structural Design of Steelwork to EN 1993 and EN 1994, 3rd ed.,
    # Example 7.13 contains eta=250/150 even though b0=200.
    # Correct by EN 1993-1-8:2005 p16 and Table 7.14.
    r = check(sec(200, 300, 10), sec(150, 250, 10), mip=85.)
    assert r["eta"] == 1.25
    assert r["moment_ip_resistance_knm"] == pytest.approx(83.425)
    assert r["status"] == "covered_modes_shortfall"


def test_out_of_plane_distortion_and_simultaneous_loads():
    c, b = sec(100, 100, 6), sec(50, 50, 4)
    r = check(c, b)
    # Independent expression for the T-only chord distortion mode.
    distort = 2*355*6*(50*6+math.sqrt(100*100*6*(100+100)))/1e6
    assert r["moment_op_modes_knm"]["chord_distortion"] == pytest.approx(distort)
    r2 = check(c, b, n=.4*r["axial_resistance_kn"],
               mip=.4*r["moment_ip_resistance_knm"], mop=.3*r["moment_op_resistance_knm"])
    assert r2["interaction"] == pytest.approx(1.1)
    assert r2["status"] == "covered_modes_shortfall"


@pytest.mark.parametrize("extra", [{"vip":.001}, {"vop":-.001}, {"torsion":.001}])
def test_never_waive_unmodelled_actions(extra):
    r = check(sec(100, 100, 6), sec(50, 50, 4), **extra)
    assert r["status"] == "unsupported_actions"
    assert r["interaction"] is None
    assert not r["preliminary_source_complete"]


def test_oblique_bending_not_supported():
    r = check(sec(200, 200, 8), sec(100, 100, 5), kind="Y", angle=45., mip=.1)
    assert r["status"] == "unsupported_actions"
    assert r["interaction"] is None


@pytest.mark.parametrize("chord, brace, kwargs", [
    (sec(300, 100, 10), sec(100, 100, 5), {}),
    (sec(100, 100, 2.5), sec(50, 50, 4), {}),
    (sec(200, 200, 8), sec(40, 40, 4), {}),
    (sec(100, 100, 6), sec(110, 100, 6), {}),
    (sec(100, 100, 6), sec(50, 50, 4), {"stress":355.1}),
    (sec(100, 100, 6), sec(50, 50, 4), {"stress":float("nan")}),
    (sec(100, 100, 6), sec(50, 50, 4), {"n":True}),
    (sec(200, 200, 8), sec(180, 100, 6), {"kind":"X", "angle":30.}),
    (sec(150, 150, 6), sec(150, 150, 6), {}),
])
def test_reject_outside_calculation_domain(chord, brace, kwargs):
    with pytest.raises(ValueError, match="RHS_JOINT_RESISTANCE"):
        check(chord, brace, **kwargs)
