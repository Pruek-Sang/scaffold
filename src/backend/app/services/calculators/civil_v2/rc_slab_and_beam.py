"""RC Slab (Suspended 1W/2W + Slab-on-Ground) & RC Beam Design per ACI 318-19 / EIT 1008-38.

Isolated inside ``app.services.calculators.civil_v2``.
All inputs and outputs are strictly SI (m, mm, kN, kNm, MPa).
"""

from __future__ import annotations

import math
from typing import Any

PHI_FLEXURE = 0.90
PHI_SHEAR = 0.75
BETA1_C240 = 0.85


def _rebar_area_mm2(diameter_mm: int) -> float:
    return math.pi * (diameter_mm ** 2) / 4.0


def _rebar_unit_weight_kg_m(diameter_mm: int) -> float:
    return (diameter_mm ** 2) / 162.0


def _min_slab_steel_ratio(fy_mpa: float) -> float:
    # ACI 318-19 Table 24.4.3.2: 0.0018 for deformed bars (fy <= 420 MPa), 0.0020 for plain SR24
    return 0.0018 if fy_mpa >= 390.0 else 0.0020


def design_rc_slab_panel(
    panel: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Design a single slab panel (slab_on_ground ACI 360R or suspended one-way/two-way ACI 318-19)."""
    mat = profile["materials"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    cover_mm = float(profile["covers_mm"]["slab"])

    action_type = str(panel["action_type"])
    lx_m = max(0.5, float(panel["lx_m"]))
    ly_m = max(lx_m, float(panel["ly_m"]))
    h_mm = max(100.0, float(panel["thickness_m"]) * 1000.0)
    area_m2 = max(0.5, lx_m * ly_m)

    # Service & ULS uniform pressures (kN/m² = kPa) using Thai Reg. 2566 1.4D + 1.7L
    qd_kpa = float(panel["dead_kn"]) / area_m2
    ql_kpa = float(panel["live_kn"]) / area_m2
    qu_kpa = 1.4 * qd_kpa + 1.7 * ql_kpa

    if action_type == "slab_on_ground":
        # ACI 360R preliminary residential parking/utility slab-on-ground screen:
        # Min thickness 150 mm for passenger car parking (2.942 kN/m²), temperature/shrinkage mesh
        min_h_mm = 150.0 if ql_kpa >= 2.5 else 100.0
        selected_h_mm = max(h_mm, min_h_mm)
        bar_dia = 9  # RB9 or 6mm welded wire mesh -> use DB10/RB9 standard residential mesh
        as_min_mm2_m = _min_slab_steel_ratio(fy_mpa) * 1000.0 * selected_h_mm
        bar_area = _rebar_area_mm2(bar_dia)
        spacing_mm = min(200, int(25 * math.floor((bar_area * 1000.0 / as_min_mm2_m) / 25.0)))
        spacing_mm = max(100, spacing_mm)
        return {
            "panel_id": panel["panel_id"],
            "room_code": panel["room_code"],
            "floor_number": panel["floor_number"],
            "action_type": "slab_on_ground",
            "standard_ref": "ACI 360R / Thai Reg. 2566 (Slab-on-Ground)",
            "lx_m": lx_m,
            "ly_m": ly_m,
            "min_thickness_mm": min_h_mm,
            "selected_thickness_mm": selected_h_mm,
            "qd_kpa": round(qd_kpa, 3),
            "ql_kpa": round(ql_kpa, 3),
            "qu_kpa": round(qu_kpa, 3),
            "mu_pos_knm_m": 0.0,
            "mu_neg_knm_m": 0.0,
            "as_req_mm2_m": round(as_min_mm2_m, 1),
            "as_min_mm2_m": round(as_min_mm2_m, 1),
            "rebar_callout": f"RB{bar_dia}@{spacing_mm}mm B.W. (mid-depth mesh)",
            "bar_diameter_mm": bar_dia,
            "bar_spacing_mm": spacing_mm,
            "passed": selected_h_mm >= min_h_mm,
            "note": "Transfers gravity load directly to compacted subgrade; excluded from column footings.",
        }

    # Suspended One-Way or Two-Way RC Slab per ACI 318-19
    if action_type == "one_way":
        # ACI 318-19 Table 7.3.1.1 (one end continuous conservative: L/24)
        min_h_mm = max(100.0, round(lx_m * 1000.0 / 24.0, 1))
        mu_pos = qu_kpa * (lx_m ** 2) / 11.0  # ACI 318 coefficient continuous/one-end
        mu_neg = qu_kpa * (lx_m ** 2) / 10.0
    else:
        # Two-way slab (ACI 318-19 §8.3 / EIT Method 3 conservative edge-supported)
        perimeter_mm = 2.0 * (lx_m + ly_m) * 1000.0
        min_h_mm = max(100.0, round(perimeter_mm / 180.0, 1))
        ratio = lx_m / ly_m
        # Conservative moment coefficient bounded to [0.036, 0.065]
        alpha_pos = 0.036 + 0.025 * (1.0 - ratio)
        alpha_neg = 0.048 + 0.030 * (1.0 - ratio)
        mu_pos = alpha_pos * qu_kpa * (lx_m ** 2)
        mu_neg = alpha_neg * qu_kpa * (lx_m ** 2)

    selected_h_mm = max(h_mm, 10.0 * math.ceil(min_h_mm / 10.0))
    bar_dia = 12  # DB12 SD40
    d_mm = selected_h_mm - cover_mm - bar_dia / 2.0
    as_min_mm2_m = _min_slab_steel_ratio(fy_mpa) * 1000.0 * selected_h_mm

    mu_gov = max(mu_pos, mu_neg)
    rn = (mu_gov * 1e6) / (PHI_FLEXURE * 1000.0 * (d_mm ** 2))
    disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
    rho_req = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
    as_req_mm2_m = max(rho_req * 1000.0 * d_mm, as_min_mm2_m)

    bar_area = _rebar_area_mm2(bar_dia)
    max_spacing = min(300, int(3 * selected_h_mm))
    raw_spacing = bar_area * 1000.0 / as_req_mm2_m
    spacing_mm = max(100, min(max_spacing, int(25 * math.floor(raw_spacing / 25.0))))
    as_prov_mm2_m = bar_area * 1000.0 / spacing_mm

    a_mm = (as_prov_mm2_m * fy_mpa) / (0.85 * fc_mpa * 1000.0)
    phi_mn_knm_m = PHI_FLEXURE * as_prov_mm2_m * fy_mpa * (d_mm - a_mm / 2.0) / 1e6

    return {
        "panel_id": panel["panel_id"],
        "room_code": panel["room_code"],
        "floor_number": panel["floor_number"],
        "action_type": action_type,
        "standard_ref": "ACI 318-19 / EIT 1008-38 (Suspended RC Slab)",
        "lx_m": lx_m,
        "ly_m": ly_m,
        "min_thickness_mm": min_h_mm,
        "selected_thickness_mm": selected_h_mm,
        "effective_depth_mm": round(d_mm, 1),
        "qd_kpa": round(qd_kpa, 3),
        "ql_kpa": round(ql_kpa, 3),
        "qu_kpa": round(qu_kpa, 3),
        "mu_pos_knm_m": round(mu_pos, 3),
        "mu_neg_knm_m": round(mu_neg, 3),
        "phi_mn_knm_m": round(phi_mn_knm_m, 3),
        "utilization": round(mu_gov / phi_mn_knm_m, 3) if phi_mn_knm_m > 0 else 9.999,
        "as_req_mm2_m": round(as_req_mm2_m, 1),
        "as_min_mm2_m": round(as_min_mm2_m, 1),
        "as_prov_mm2_m": round(as_prov_mm2_m, 1),
        "rebar_callout": f"DB{bar_dia}@{spacing_mm}mm (top/bot)",
        "bar_diameter_mm": bar_dia,
        "bar_spacing_mm": spacing_mm,
        "passed": phi_mn_knm_m >= mu_gov and selected_h_mm >= min_h_mm,
    }


def design_rc_beam(
    beam: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Design a rectangular RC floor beam or grade beam per ACI 318-19 / Thai Reg. 2566."""
    mat = profile["materials"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    fy_tie_mpa = float(mat["fy_tie_mpa"])
    ec_mpa = 4700.0 * math.sqrt(fc_mpa)
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])

    fl_num = int(beam["floor_number"])
    cover_mm = float(profile["covers_mm"]["grade_beam_formed"] if fl_num == 1 else profile["covers_mm"]["beam_column"])
    link_dia = 9  # RB9 SR24 standard Thai residential stirrup

    span_m = max(0.5, float(beam["clear_length_m"]))
    width_m = float(beam["width_m"])
    width_mm = width_m * 1000.0

    # Non-self-weight line loads (kN/m) so self-weight updates cleanly if depth changes
    w_slab_wall_d = (float(beam["tributary_slab_dead_kn"]) + float(beam["wall_dead_kn"])) / span_m
    w_live = float(beam["tributary_slab_live_kn"]) / span_m

    min_h_mm = max(350, int(50 * math.ceil((span_m * 1000.0 / 14.0) / 50.0)))
    chosen: dict[str, Any] | None = None

    for h_mm in range(min_h_mm, 1201, 50):
        h_m = h_mm / 1000.0
        w_self = width_m * h_m * concrete_gamma
        w_d = w_slab_wall_d + w_self
        w_service = w_d + w_live
        # Thai Reg. 2566 Clause 7(1): 1.4D + 1.7L
        w_u = 1.4 * w_d + 1.7 * w_live

        # Simply supported conservative envelope for preliminary residential beam
        mu_knm = w_u * (span_m ** 2) / 8.0
        vu_kn = w_u * span_m / 2.0

        # Immediate gravity deflection using cracked Ie = 0.35 Ig (ACI 318-19 Table 6.6.3.1.1)
        ig_m4 = width_m * (h_m ** 3) / 12.0
        ie_m4 = 0.35 * ig_m4
        e_kpa = ec_mpa * 1000.0
        defl_mm = (5.0 * w_service * (span_m ** 4) / (384.0 * e_kpa * ie_m4)) * 1000.0
        defl_limit_mm = (span_m * 1000.0) / 360.0
        if defl_mm > defl_limit_mm:
            continue

        for bar_dia in (12, 16, 20, 25):
            clear_bar = max(25.0, float(bar_dia))
            if width_mm - 2.0 * (cover_mm + link_dia) < 2.0 * bar_dia + clear_bar:
                continue
            for n_bars in (2, 3, 4, 6):
                layers = 1 if n_bars <= 2 else (2 if n_bars <= 4 else 3)
                d_mm = h_mm - cover_mm - link_dia - bar_dia / 2.0 - (layers - 1) * (bar_dia + clear_bar) / 2.0
                if d_mm <= 0.65 * h_mm:
                    continue
                as_prov = n_bars * _rebar_area_mm2(bar_dia)
                as_min = max(0.25 * math.sqrt(fc_mpa), 1.4) * width_mm * d_mm / fy_mpa
                if as_prov < as_min:
                    continue
                a_mm = as_prov * fy_mpa / (0.85 * fc_mpa * width_mm)
                c_mm = a_mm / BETA1_C240
                if c_mm <= 0 or 0.003 * (d_mm / c_mm - 1.0) < 0.004:
                    continue
                phi_mn = PHI_FLEXURE * as_prov * fy_mpa * (d_mm - a_mm / 2.0) / 1e6
                if phi_mn < mu_knm:
                    continue

                # Shear check: ACI 318-19 §22.5 (phi * (Vc + Vs))
                vc_kn = 0.17 * math.sqrt(fc_mpa) * width_mm * d_mm / 1000.0
                av_mm2 = 2.0 * _rebar_area_mm2(link_dia)
                for pitch_mm in (200, 175, 150, 125, 100, 75):
                    if pitch_mm > min(200.0, d_mm / 2.0):
                        continue
                    vs_kn = av_mm2 * fy_tie_mpa * d_mm / pitch_mm / 1000.0
                    vs_max_kn = 0.66 * math.sqrt(fc_mpa) * width_mm * d_mm / 1000.0
                    phi_vn = PHI_SHEAR * (vc_kn + min(vs_kn, vs_max_kn))
                    if phi_vn >= vu_kn and vs_kn <= vs_max_kn:
                        top_bars = max(2, n_bars // 2)
                        chosen = {
                            "beam_id": beam["id"],
                            "beam_code": beam["beam_code"],
                            "floor_number": fl_num,
                            "clear_span_m": round(span_m, 4),
                            "width_m": width_m,
                            "depth_m": h_m,
                            "effective_depth_mm": round(d_mm, 1),
                            "service_dead_kn_m": round(w_d, 3),
                            "service_live_kn_m": round(w_live, 3),
                            "factored_wu_kn_m": round(w_u, 3),
                            "mu_knm": round(mu_knm, 3),
                            "phi_mn_knm": round(phi_mn, 3),
                            "flexure_utilization": round(mu_knm / phi_mn, 3),
                            "vu_kn": round(vu_kn, 3),
                            "phi_vn_kn": round(phi_vn, 3),
                            "shear_utilization": round(vu_kn / phi_vn, 3),
                            "deflection_mm": round(defl_mm, 2),
                            "deflection_limit_mm": round(defl_limit_mm, 2),
                            "bottom_bar_count": n_bars,
                            "top_bar_count": top_bars,
                            "main_bar_diameter_mm": bar_dia,
                            "stirrup_diameter_mm": link_dia,
                            "stirrup_pitch_mm": pitch_mm,
                            "rebar_callout": f"Top {top_bars}-DB{bar_dia} / Bot {n_bars}-DB{bar_dia} / RB{link_dia}@{pitch_mm}",
                            "passed": True,
                        }
                        break
                if chosen is not None:
                    break
            if chosen is not None:
                break
        if chosen is not None:
            break

    if chosen is None:
        return {
            "beam_id": beam["id"],
            "beam_code": beam["beam_code"],
            "floor_number": fl_num,
            "clear_span_m": round(span_m, 4),
            "width_m": width_m,
            "depth_m": float(beam["depth_m"]),
            "passed": False,
            "status": "NEEDS_ENGINEER_REVIEW",
            "note": "No feasible section within 1200 mm depth for current width/span.",
        }
    return chosen
