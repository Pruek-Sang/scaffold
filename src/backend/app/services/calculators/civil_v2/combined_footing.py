"""ACI 318-19 Rigid Combined Footing Design (Auto-Triggered on Pad Overlap / Setback).

Designs a rectangular rigid combined footing supporting two columns (C1, C2):
- Resultant centroid alignment for uniform service soil bearing pressure
- Longitudinal negative (top between columns) and positive (cantilever bottom) flexure
- One-way beam shear at distance d from column faces
- Two-way punching shear at both columns (ACI 318-19 §22.6)
- Transverse bending strips under each column
- Deterministic per-element rebar schedule (top + bottom longitudinal + transverse).
"""

from __future__ import annotations

import math
from typing import Any

from app.services.calculators.civil_v2.footing_aci318 import (
    PHI_FLEXURE,
    PHI_SHEAR,
    check_two_way_punching_shear,
)


def _bar_area_mm2(dia_mm: int) -> float:
    return math.pi * (dia_mm ** 2) / 4.0


def _bar_weight_kg_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def design_combined_footing_aci318(
    *,
    footing_code: str,
    col1_label: str,
    col2_label: str,
    col_spacing_m: float,
    col1_service_p_kn: float,
    col2_service_p_kn: float,
    col1_factored_pu_kn: float,
    col2_factored_pu_kn: float,
    col1_c_m: float = 0.20,
    col2_c_m: float = 0.20,
    col1_position: str = "edge",
    col2_position: str = "interior",
    left_overhang_limit_m: float | None = None,
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Design a two-column rectangular rigid combined footing per ACI 318-19."""
    if col_spacing_m <= 0:
        raise ValueError("Column spacing for combined footing must be positive.")
    mat = profile["materials"]
    soil = profile["soil"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])
    cover_mm = float(profile["covers_mm"]["footing_earth"])
    qa_kpa = float(soil["allowable_bearing_kpa"])

    p_tot_service = col1_service_p_kn + col2_service_p_kn
    pu_tot = col1_factored_pu_kn + col2_factored_pu_kn
    if p_tot_service <= 0 or pu_tot <= 0:
        raise ValueError("Combined footing total vertical load must be positive.")

    # Resultant location measured from Column 1 center toward Column 2
    x_bar_from_c1 = (col2_service_p_kn * col_spacing_m) / p_tot_service

    # Left overhang a1 from Column 1 center: bounded by property line if provided
    a1_m = left_overhang_limit_m if left_overhang_limit_m is not None else max(0.5, col1_c_m / 2.0 + 0.35)
    a1_m = max(col1_c_m / 2.0 + 0.05, a1_m)
    # Match footing geometric center to resultant for uniform soil pressure
    length_m = round(0.05 * math.ceil((2.0 * (a1_m + x_bar_from_c1)) / 0.05), 3)
    length_m = max(length_m, round(col_spacing_m + col1_c_m + col2_c_m + 0.4, 3))
    a2_m = max(col2_c_m / 2.0 + 0.05, round(length_m - a1_m - col_spacing_m, 3))

    # Fixed 2-pass width sizing for uniform gross service pressure <= qa
    h_m = 0.45
    q_net_est = max(10.0, qa_kpa - concrete_gamma * h_m)
    width_m = max(1.0, round(0.05 * math.ceil((p_tot_service / (length_m * q_net_est)) / 0.05), 3))

    # Step depth for one-way shear & two-way punching at both columns
    qu_line_kn_m = pu_tot / length_m
    qu_net_kpa = pu_tot / (length_m * width_m)
    d_mm = 0.0
    one_way_ok = False
    punch1: dict[str, Any] = {}
    punch2: dict[str, Any] = {}
    vu_max_kn = 0.0
    phi_vc1_kn = 0.0

    for h_step in range(350, 1101, 50):
        h_m = h_step / 1000.0
        # Ensure gross service bearing holds with actual pad self-weight
        while (p_tot_service + width_m * length_m * h_m * concrete_gamma) / (width_m * length_m) > qa_kpa + 1e-6:
            width_m = round(width_m + 0.05, 3)
            qu_net_kpa = pu_tot / (length_m * width_m)

        d_mm = h_step - cover_mm - 16.0
        # Peak one-way shear just inside interior face of heavier column minus d
        v_c1_right = abs(qu_line_kn_m * (a1_m + col1_c_m / 2.0 + d_mm / 1000.0) - col1_factored_pu_kn)
        v_c2_left = abs(qu_line_kn_m * (a2_m + col2_c_m / 2.0 + d_mm / 1000.0) - col2_factored_pu_kn)
        vu_max_kn = max(v_c1_right, v_c2_left)
        phi_vc1_kn = PHI_SHEAR * 0.17 * math.sqrt(fc_mpa) * (width_m * 1000.0) * d_mm / 1000.0
        one_way_ok = vu_max_kn <= phi_vc1_kn

        # Two-way punching at Column 1 & Column 2
        vu_p1 = max(0.0, col1_factored_pu_kn - qu_net_kpa * (col1_c_m + d_mm / 1000.0) ** 2)
        vu_p2 = max(0.0, col2_factored_pu_kn - qu_net_kpa * (col2_c_m + d_mm / 1000.0) ** 2)
        punch1 = check_two_way_punching_shear(
            vu_kn=vu_p1, col_c1_mm=col1_c_m * 1000.0, col_c2_mm=col1_c_m * 1000.0,
            d_mm=d_mm, fc_mpa=fc_mpa, column_position=col1_position,
        )
        punch2 = check_two_way_punching_shear(
            vu_kn=vu_p2, col_c1_mm=col2_c_m * 1000.0, col_c2_mm=col2_c_m * 1000.0,
            d_mm=d_mm, fc_mpa=fc_mpa, column_position=col2_position,
        )
        if one_way_ok and punch1["passed"] and punch2["passed"]:
            break

    # Longitudinal bending moments (rigid beam strip under uniform upward qu_line_kn_m)
    # Zero shear point between columns from left edge: x0 = Pu1 / qu_line
    x0_m = col1_factored_pu_kn / qu_line_kn_m
    if a1_m < x0_m < a1_m + col_spacing_m:
        mu_neg_top_knm = abs(col1_factored_pu_kn * (x0_m - a1_m) - 0.5 * qu_line_kn_m * (x0_m ** 2))
    else:
        mu_neg_top_knm = 0.0
    mu_pos_bot_knm = max(
        0.5 * qu_line_kn_m * (a1_m ** 2),
        0.5 * qu_line_kn_m * (a2_m ** 2),
    )

    # Longitudinal steel (top & bottom)
    b_mm = width_m * 1000.0
    h_mm = h_m * 1000.0
    as_min_long = 0.0018 * b_mm * h_mm

    def _flex_steel(mu_knm: float, strip_b_mm: float, min_as: float) -> tuple[float, int, int, float]:
        rn = (mu_knm * 1e6) / (PHI_FLEXURE * strip_b_mm * (d_mm ** 2)) if mu_knm > 0 else 0.0
        disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
        rho = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
        as_req = max(rho * strip_b_mm * d_mm, min_as)
        dia = 16
        count = max(4, math.ceil(as_req / _bar_area_mm2(dia)))
        as_prov = count * _bar_area_mm2(dia)
        a_mm = as_prov * fy_mpa / (0.85 * fc_mpa * strip_b_mm)
        phi_mn = PHI_FLEXURE * as_prov * fy_mpa * (d_mm - a_mm / 2.0) / 1e6
        return as_req, dia, count, phi_mn

    as_top_req, dia_top, n_top, phi_mn_top = _flex_steel(mu_neg_top_knm, b_mm, as_min_long)
    as_bot_req, dia_bot, n_bot, phi_mn_bot = _flex_steel(mu_pos_bot_knm, b_mm, as_min_long)

    # Transverse bending (cantilever width beyond column face)
    trans_cant_m = max(0.05, (width_m - max(col1_c_m, col2_c_m)) / 2.0)
    mu_trans_knm = (max(col1_factored_pu_kn, col2_factored_pu_kn) / width_m) * (trans_cant_m ** 2) / 2.0
    as_min_trans = 0.0018 * (length_m * 1000.0) * h_mm
    as_trans_req, dia_trans, n_trans, phi_mn_trans = _flex_steel(mu_trans_knm, length_m * 1000.0, as_min_trans)

    q_gross_kpa = (p_tot_service + width_m * length_m * h_m * concrete_gamma) / (width_m * length_m)
    long_cut_m = round(length_m - 2.0 * cover_mm / 1000.0, 3)
    trans_cut_m = round(width_m - 2.0 * cover_mm / 1000.0, 3)
    total_rebar_kg = round(
        (n_top + n_bot) * long_cut_m * _bar_weight_kg_m(dia_top)
        + n_trans * trans_cut_m * _bar_weight_kg_m(dia_trans),
        2,
    )

    return {
        "foundation_type": "combined",
        "standard_ref": "ACI 318-19 Ch.13 / §22.5 / §22.6 (Rigid Method)",
        "footing_code": footing_code,
        "columns": [col1_label, col2_label],
        "column_spacing_m": round(col_spacing_m, 4),
        "width_m": width_m,
        "length_m": length_m,
        "depth_m": h_m,
        "effective_depth_mm": round(d_mm, 1),
        "overhangs_m": {"left_a1": round(a1_m, 3), "right_a2": round(a2_m, 3)},
        "bearing": {
            "allowable_kpa": qa_kpa,
            "q_gross_kpa": round(q_gross_kpa, 3),
            "utilization": round(q_gross_kpa / qa_kpa, 4),
            "passed": q_gross_kpa <= qa_kpa + 1e-6,
        },
        "one_way_shear": {
            "vu_kn": round(vu_max_kn, 3),
            "phi_vc_kn": round(phi_vc1_kn, 3),
            "utilization": round(vu_max_kn / phi_vc1_kn, 4) if phi_vc1_kn > 0 else 9.999,
            "passed": one_way_ok,
        },
        "punching_shear": {"col1": punch1, "col2": punch2},
        "flexure": {
            "mu_neg_top_knm": round(mu_neg_top_knm, 3),
            "phi_mn_top_knm": round(phi_mn_top, 3),
            "mu_pos_bot_knm": round(mu_pos_bot_knm, 3),
            "phi_mn_bot_knm": round(phi_mn_bot, 3),
            "mu_trans_knm": round(mu_trans_knm, 3),
            "phi_mn_trans_knm": round(phi_mn_trans, 3),
            "passed": phi_mn_top >= mu_neg_top_knm and phi_mn_bot >= mu_pos_bot_knm and phi_mn_trans >= mu_trans_knm,
        },
        "rebar": {
            "grade": mat["main_rebar_grade"],
            "long_top": f"{n_top}-DB{dia_top} (L={long_cut_m:.2f}m)",
            "long_bot": f"{n_bot}-DB{dia_bot} (L={long_cut_m:.2f}m)",
            "transverse": f"{n_trans}-DB{dia_trans} (L={trans_cut_m:.2f}m)",
            "total_weight_kg": total_rebar_kg,
        },
        "concrete_volume_m3": round(width_m * length_m * h_m, 4),
        "formwork_area_m2": round(2.0 * (width_m + length_m) * h_m, 4),
        "passed": (
            q_gross_kpa <= qa_kpa + 1e-6
            and one_way_ok
            and punch1["passed"]
            and punch2["passed"]
            and phi_mn_top >= mu_neg_top_knm
            and phi_mn_bot >= mu_pos_bot_knm
        ),
    }
