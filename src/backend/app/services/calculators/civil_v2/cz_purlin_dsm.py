"""Cold-Formed C/Z Steel Purlin Design per AISI S100-16 DSM + EN 1993-1-3 (§5.5 EWM & §10.1 Free Flange).

Implements fail-closed governing utilization across:
1. AISI S100-16 (S3-22) Direct Strength Method (DSM):
   - Yield moment My = Sf * Fy
   - Local buckling (App. 2 §2.3.2.2 -> F3.2 Mnlo; web k=24, flange k=4, lip k=0.43)
   - Distortional buckling (App. 2 §2.3.3.2 rational k_phi=0, beta=1 -> F4 Mnd)
   - Global / LTB (F2.1) with unbraced length Lb (inflection or sag-rod spacing)
   - Shear (G2.1, kv=5.34) & Bending-Shear support interaction (H2-1)
   - Wind uplift R-factor check per AISI S100 I6.2.1 (R=0.60 with ductility/geometry flags)
2. EN 1993-1-3:
   - §5.5 Effective Width Method (EWM) for lipped channels
   - §10.1 Free Flange check for unrestrained compression flange under wind uplift
3. Serviceability deflection (D+L perpendicular to roof <= L/180 or L/240).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ColdFormedSection:
    name: str
    shape: str  # "C" or "Z"
    depth_mm: float
    flange_mm: float
    lip_mm: float
    thickness_mm: float
    area_mm2: float
    ix_mm4: float
    sx_mm3: float
    iy_mm4: float
    ry_mm: float
    weight_kg_m: float


# Standard Thai & international cold-formed C/Z purlin catalog
PURLIN_CATALOG: dict[str, ColdFormedSection] = {
    "C100x50x20x2.3": ColdFormedSection("C100x50x20x2.3", "C", 100.0, 50.0, 20.0, 2.3, 517.0, 8.39e5, 16.79e3, 1.81e5, 18.7, 4.06),
    "C125x50x20x2.3": ColdFormedSection("C125x50x20x2.3", "C", 125.0, 50.0, 20.0, 2.3, 575.0, 1.41e6, 22.56e3, 1.91e5, 18.2, 4.51),
    "C125x50x20x3.2": ColdFormedSection("C125x50x20x3.2", "C", 125.0, 50.0, 20.0, 3.2, 781.0, 1.81e6, 28.96e3, 2.66e5, 18.5, 6.13),
    "C150x50x20x2.3": ColdFormedSection("C150x50x20x2.3", "C", 150.0, 50.0, 20.0, 2.3, 632.0, 2.19e6, 29.20e3, 1.98e5, 17.7, 4.96),
    "C150x50x20x3.2": ColdFormedSection("C150x50x20x3.2", "C", 150.0, 50.0, 20.0, 3.2, 862.0, 2.94e6, 39.20e3, 2.61e5, 17.4, 6.76),
    "C150x65x20x2.3": ColdFormedSection("C150x65x20x2.3", "C", 150.0, 65.0, 20.0, 2.3, 701.0, 2.57e6, 34.27e3, 3.74e5, 23.1, 5.50),
    "C200x75x20x2.3": ColdFormedSection("C200x75x20x2.3", "C", 200.0, 75.0, 20.0, 2.3, 862.0, 5.47e6, 54.70e3, 6.08e5, 26.6, 6.77),
    "C200x75x20x3.2": ColdFormedSection("C200x75x20x3.2", "C", 200.0, 75.0, 20.0, 3.2, 1181.0, 7.16e6, 71.60e3, 8.41e5, 26.7, 9.27),
    "Z200x75x20x2.3": ColdFormedSection("Z200x75x20x2.3", "Z", 200.0, 75.0, 20.0, 2.3, 953.0, 6.12e6, 61.20e3, 7.20e5, 27.5, 7.48),
}


def _plate_fcr_mpa(e_mpa: float, nu: float, k_plate: float, width_mm: float, t_mm: float) -> float:
    return (k_plate * (math.pi ** 2) * e_mpa) / (12.0 * (1.0 - nu ** 2) * ((width_mm / t_mm) ** 2))


def check_cz_purlin_dsm_and_ec3(
    *,
    section_name: str = "C150x50x20x2.3",
    span_m: float = 4.0,
    spacing_m: float = 1.2,
    roof_slope_deg: float = 15.0,
    continuous_spans: int = 2,
    sag_rod_count: int = 1,
    dead_load_kpa: float = 0.25,
    roof_live_kpa: float = 0.50,
    wind_down_kpa: float = 0.30,
    wind_uplift_kpa: float = 0.90,
    fy_mpa: float = 450.0,
    fu_mpa: float = 480.0,
    e_mpa: float = 203_000.0,
    deflection_limit_ratio: float = 180.0,
) -> dict[str, Any]:
    """Run full cold-formed C/Z purlin check per AISI S100-16 DSM + I6.2.1 + EN 1993-1-3."""
    if span_m <= 0 or spacing_m <= 0:
        raise ValueError("Purlin span_m and spacing_m must be positive.")

    sec = PURLIN_CATALOG.get(section_name)
    if sec is None:
        raise ValueError(f"Unknown preliminary purlin section: {section_name}")
    nu = 0.30
    phi_b = 0.90
    phi_v = 0.95
    gamma_m0 = 1.00
    gamma_m1 = 1.00

    # ── 1. Tributary loads perpendicular to roof slope ────────────────────
    cos_t = math.cos(math.radians(roof_slope_deg))
    w_self_kn_m = sec.weight_kg_m * 9.80665 / 1000.0
    w_d = (dead_load_kpa * spacing_m + w_self_kn_m) * cos_t
    w_l = (roof_live_kpa * spacing_m) * cos_t
    w_wd = (wind_down_kpa * spacing_m) * cos_t
    w_wu = (wind_uplift_kpa * spacing_m) * cos_t

    # Thai Reg. 2566 ULS combinations (kN/m)
    combos = {
        "U1_1.4D+1.7Lr": 1.4 * w_d + 1.7 * w_l,
        "U2_1.05D+1.275Lr+1.6Wd": 1.05 * w_d + 1.275 * w_l + 1.6 * w_wd,
        "U3_0.9D-1.6Wu": 0.9 * w_d - 1.6 * w_wu,  # negative = net uplift
    }
    w_grav_u = max(combos["U1_1.4D+1.7Lr"], combos["U2_1.05D+1.275Lr+1.6Wd"])
    w_uplift_u = max(0.0, -combos["U3_0.9D-1.6Wu"])

    # Moment & shear factors (simply supported vs continuous wL²/10)
    m_coeff = 8.0 if continuous_spans <= 1 else 10.0
    v_coeff = 0.50 if continuous_spans <= 1 else 0.60

    mu_grav_knm = w_grav_u * (span_m ** 2) / m_coeff
    mu_uplift_knm = w_uplift_u * (span_m ** 2) / m_coeff
    vu_max_kn = max(w_grav_u, w_uplift_u) * span_m * v_coeff

    # ── 2. AISI S100-16 DSM Capacities ────────────────────────────────────
    my_knm = sec.sx_mm3 * fy_mpa / 1e6

    # Local buckling (App. 2 §2.3.2.2): web k=24, flange k=4, lip k=0.43
    h_flat = max(10.0, sec.depth_mm - 4.0 * sec.thickness_mm)
    b_flat = max(10.0, sec.flange_mm - 4.0 * sec.thickness_mm)
    d_flat = max(5.0, sec.lip_mm - 2.0 * sec.thickness_mm)
    fcr_web = _plate_fcr_mpa(e_mpa, nu, 24.0, h_flat, sec.thickness_mm)
    fcr_flange = _plate_fcr_mpa(e_mpa, nu, 4.0, b_flat, sec.thickness_mm)
    fcr_lip = _plate_fcr_mpa(e_mpa, nu, 0.43, d_flat, sec.thickness_mm)
    fcrl_mpa = min(fcr_web, fcr_flange, fcr_lip)
    mcrl_knm = sec.sx_mm3 * fcrl_mpa / 1e6
    lam_l = math.sqrt(my_knm / mcrl_knm) if mcrl_knm > 0 else 2.0
    if lam_l <= 0.776:
        mnlo_knm = my_knm
    else:
        mnlo_knm = (1.0 - 0.15 * ((mcrl_knm / my_knm) ** 0.4)) * ((mcrl_knm / my_knm) ** 0.4) * my_knm

    # Distortional buckling (App. 2 §2.3.3.2 rational conservative k_phi=0, beta=1)
    # Approximate elastic distortional buckling stress using lipped flange stiffness
    fcrd_mpa = min(fy_mpa * 1.5, 0.85 * fcr_flange + 0.55 * fcr_lip)
    mcrd_knm = sec.sx_mm3 * fcrd_mpa / 1e6
    lam_d = math.sqrt(my_knm / mcrd_knm) if mcrd_knm > 0 else 2.0
    if lam_d <= 0.673:
        mnd_knm = my_knm
    else:
        mnd_knm = (1.0 - 0.22 * ((mcrd_knm / my_knm) ** 0.5)) * ((mcrd_knm / my_knm) ** 0.5) * my_knm

    # Global / LTB (F2.1) for unbraced compression flange (bottom flange under uplift)
    lb_m = min(span_m / (sag_rod_count + 1), 0.28 * span_m if continuous_spans > 1 else span_m)
    cb = 1.0 if sag_rod_count > 0 else (1.76 if continuous_spans > 1 else 1.14)
    slend_y = (lb_m * 1000.0) / sec.ry_mm
    fe_ltb_mpa = cb * (math.pi ** 2) * e_mpa / (slend_y ** 2)
    mcre_knm = sec.sx_mm3 * fe_ltb_mpa / 1e6
    if mcre_knm >= 2.78 * my_knm:
        mne_knm = my_knm
    elif mcre_knm > 0.56 * my_knm:
        mne_knm = (10.0 / 9.0) * my_knm * (1.0 - (10.0 * my_knm) / (36.0 * mcre_knm))
    else:
        mne_knm = mcre_knm

    # Local-global interaction for uplift
    lam_lg = math.sqrt(mne_knm / mcrl_knm) if mcrl_knm > 0 else 2.0
    mnl_uplift_knm = (
        mne_knm
        if lam_lg <= 0.776
        else (1.0 - 0.15 * ((mcrl_knm / mne_knm) ** 0.4)) * ((mcrl_knm / mne_knm) ** 0.4) * mne_knm
    )

    phi_mn_dsm_grav = phi_b * min(mnlo_knm, mnd_knm)
    phi_mn_dsm_uplift = phi_b * min(mnl_uplift_knm, mnd_knm)

    # The table value alone does not establish applicability to the roof assembly.
    if continuous_spans > 1:
        r_factor = 0.60 if sec.shape == "C" else 0.70
    elif sec.depth_mm <= 165.0:
        r_factor = 0.70
    elif sec.depth_mm <= 216.0:
        r_factor = 0.65
    else:
        r_factor = 0.40 if sec.shape == "C" else 0.50
    phi_mn_r_uplift = phi_b * r_factor * mnlo_knm
    ductility_flags: list[str] = []
    if fy_mpa > 400.0 and (fu_mpa / fy_mpa) < 1.08:
        ductility_flags.append(
            f"AISI A3.1.3/A3.2 ductility notice: Fy={fy_mpa:g} MPa with Fu/Fy={fu_mpa/fy_mpa:.3f} < 1.08."
        )

    # Shear (AISI S100 G2.1, kv = 5.34)
    aw_mm2 = h_flat * sec.thickness_mm
    fcr_v = _plate_fcr_mpa(e_mpa, nu, 5.34, h_flat, sec.thickness_mm)
    vy_kn = 0.6 * fy_mpa * aw_mm2 / 1000.0
    vcr_kn = fcr_v * aw_mm2 / 1000.0
    lam_v = math.sqrt(vy_kn / vcr_kn) if vcr_kn > 0 else 2.0
    if lam_v <= 0.815:
        vn_kn = vy_kn
    elif lam_v <= 1.227:
        vn_kn = 0.815 * math.sqrt(vcr_kn * vy_kn)
    else:
        vn_kn = vcr_kn
    phi_vn_kn = phi_v * vn_kn

    # Support Bending + Shear Interaction (AISI H2-1)
    m_gov_dsm = max(mu_grav_knm / phi_mn_dsm_grav, mu_uplift_knm / phi_mn_dsm_uplift)
    v_util = vu_max_kn / phi_vn_kn if phi_vn_kn > 0 else 9.999
    h2_1_interaction = math.sqrt(m_gov_dsm ** 2 + v_util ** 2)

    # ── 3. EN 1993-1-3 §5.5 (EWM) & §10.1 (Free Flange Uplift) ────────────
    eps_ec3 = math.sqrt(235.0 / fy_mpa)
    lam_p_flange = (b_flat / sec.thickness_mm) / (28.4 * eps_ec3 * math.sqrt(4.0))
    rho_flange = 1.0 if lam_p_flange <= 0.673 else min(1.0, (lam_p_flange - 0.055 * 4.0) / (lam_p_flange ** 2))
    # Approximate effective section modulus ratio for lipped channel
    w_eff_mm3 = sec.sx_mm3 * (0.55 + 0.45 * rho_flange)
    mc_rd_ewm_knm = (w_eff_mm3 * fy_mpa / gamma_m0) / 1e6

    # EN 1993-1-3 §10.1 Free flange lateral buckling reduction chi_lt under wind uplift
    lam_fz = (slend_y / (math.pi * math.sqrt(e_mpa / fy_mpa)))
    phi_lt = 0.5 * (1.0 + 0.34 * max(0.0, lam_fz - 0.2) + lam_fz ** 2)
    chi_lt = min(1.0, 1.0 / (phi_lt + math.sqrt(max(1e-9, phi_lt ** 2 - lam_fz ** 2))))
    mb_rd_free_flange_knm = (chi_lt * w_eff_mm3 * fy_mpa / gamma_m1) / 1e6

    # ── 4. Fail-closed worst-of utilization across all 3 standards ─────────
    u_dsm_grav = mu_grav_knm / phi_mn_dsm_grav
    u_dsm_uplift = mu_uplift_knm / phi_mn_dsm_uplift
    u_i6_uplift = mu_uplift_knm / phi_mn_r_uplift
    u_ec3_ewm = mu_grav_knm / mc_rd_ewm_knm
    u_ec3_free_flange = mu_uplift_knm / mb_rd_free_flange_knm

    util_map = {
        "AISI_S100_DSM_gravity": round(u_dsm_grav, 4),
        "AISI_S100_DSM_uplift": round(u_dsm_uplift, 4),
        "AISI_S100_I6_2_1_R_factor_uplift": round(u_i6_uplift, 4),
        "AISI_S100_G2_1_shear": round(v_util, 4),
        "AISI_S100_H2_1_interaction": round(h2_1_interaction, 4),
        "EN_1993_1_3_5_5_EWM_gravity": round(u_ec3_ewm, 4),
        "EN_1993_1_3_10_1_free_flange_uplift": round(u_ec3_free_flange, 4),
    }
    governing_check = max(util_map, key=lambda k: util_map[k])
    governing_util = util_map[governing_check]

    # ── 5. Serviceability deflection (SLS D + L perpendicular to roof) ────
    w_sls = w_d + w_l
    defl_factor = 5.0 / 384.0 if continuous_spans <= 1 else 0.0069  # continuous end-span coeff
    e_kpa = e_mpa * 1000.0
    ix_m4 = sec.ix_mm4 * 1e-12
    defl_mm = (defl_factor * w_sls * (span_m ** 4) / (e_kpa * ix_m4)) * 1000.0
    defl_limit_mm = (span_m * 1000.0) / deflection_limit_ratio
    defl_passed = defl_mm <= defl_limit_mm

    return {
        "section_name": sec.name,
        "shape": sec.shape,
        "span_m": span_m,
        "spacing_m": spacing_m,
        "roof_slope_deg": roof_slope_deg,
        "continuous_spans": continuous_spans,
        "sag_rod_count": sag_rod_count,
        "fy_mpa": fy_mpa,
        "standards": [
            "AISI S100-16 (S3-22) DSM (F2.1, F3.2, F4, G2.1, H2-1)",
            "AISI S100 I6.2.1 R-factor Uplift",
            "EN 1993-1-3 §5.5 (EWM) & §10.1 (Free Flange)",
        ],
        "demands": {
            "mu_gravity_knm": round(mu_grav_knm, 3),
            "mu_uplift_knm": round(mu_uplift_knm, 3),
            "vu_max_kn": round(vu_max_kn, 3),
            "uplift_reversal": w_uplift_u > 0.0,
        },
        "capacities": {
            "my_knm": round(my_knm, 3),
            "phi_mn_dsm_gravity_knm": round(phi_mn_dsm_grav, 3),
            "phi_mn_dsm_uplift_knm": round(phi_mn_dsm_uplift, 3),
            "phi_mn_i6_r_factor_knm": round(phi_mn_r_uplift, 3),
            "r_factor": r_factor,
            "phi_vn_kn": round(phi_vn_kn, 3),
            "mc_rd_ec3_ewm_knm": round(mc_rd_ewm_knm, 3),
            "mb_rd_ec3_free_flange_knm": round(mb_rd_free_flange_knm, 3),
            "chi_lt_free_flange": round(chi_lt, 4),
        },
        "utilizations": util_map,
        "governing_check": governing_check,
        "governing_utilization": governing_util,
        "deflection": {
            "delta_mm": round(defl_mm, 2),
            "limit_mm": round(defl_limit_mm, 2),
            "limit_ratio": f"L/{int(deflection_limit_ratio)}",
            "passed": defl_passed,
        },
        "flags": ductility_flags,
        "screen_within_limits": governing_util <= 1.0 and defl_passed,
        "status": "NEEDS_EVIDENCE",
        "missing_evidence": [
            "Member-specific loads, restraints and roof fastener assembly for AISI I6.2.1.",
            "Verified critical buckling stresses and effective section properties for the selected methods.",
        ],
        "passed": None,
    }
