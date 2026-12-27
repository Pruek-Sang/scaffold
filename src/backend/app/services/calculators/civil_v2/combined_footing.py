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

from app.services.calculators.civil_v2.foundation_levels import SOIL_UNIT_WEIGHT_KN_M3, surcharge
from app.services.calculators.civil_v2.footing_aci318 import (
    PHI_FLEXURE,
    PHI_SHEAR,
    check_two_way_punching_shear,
)


def _bar_area_mm2(dia_mm: int) -> float:
    return math.pi * (dia_mm ** 2) / 4.0


def _bar_weight_kg_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def _strip_actions(
    length_m: float,
    columns: tuple[tuple[float, float], tuple[float, float]],
    cut_sections: tuple[float, ...],
) -> tuple[float, float, float, float, float]:
    """Integrate the linear net soil reaction in equilibrium with both column loads."""
    total_kn = sum(load for _, load in columns)
    centroid_m = sum(x * load for x, load in columns) / total_kn
    slope = 12.0 * total_kn * (centroid_m - length_m / 2.0) / length_m**3
    left = total_kn / length_m - slope * length_m / 2.0
    right = left + slope * length_m

    def soil_force(x: float) -> float:
        return left * x + slope * x**2 / 2.0

    def shear(x: float) -> float:
        return soil_force(x) - sum(load for station, load in columns if station < x)

    def moment(x: float) -> float:
        return left * x**2 / 2.0 + slope * x**3 / 6.0 - sum(
            load * max(0.0, x - station) for station, load in columns
        )

    stations = [0.0, *(station for station, _ in columns), length_m]
    for (a, b), load in zip(zip(stations, stations[1:]), (0.0, columns[0][1], total_kn)):
        if soil_force(a) < load < soil_force(b):
            lo, hi = a, b
            for _ in range(40):
                midpoint = (lo + hi) / 2.0
                if soil_force(midpoint) < load:
                    lo = midpoint
                else:
                    hi = midpoint
            stations.append((lo + hi) / 2.0)
    moments = [moment(x) for x in stations]
    return left, right, max(abs(shear(x)) for x in cut_sections), -min(moments), max(moments)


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
    cover_height_m: float = 0.0,
    pedestal_m: float = 0.0,
    min_depth_m: float = 0.0,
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
    # Fill over the whole pad, plus the heavier concrete of the two pedestals spread along it.
    fill_kpa = surcharge(1.0, cover_height_m, 0.0, 0, concrete_gamma)[0]
    pedestal_kn = 2 * pedestal_m ** 2 * cover_height_m * (concrete_gamma - SOIL_UNIT_WEIGHT_KN_M3)

    p_tot_service = col1_service_p_kn + col2_service_p_kn
    pu_tot = col1_factored_pu_kn + col2_factored_pu_kn
    if p_tot_service <= 0 or pu_tot <= 0:
        raise ValueError("Combined footing total vertical load must be positive.")

    # Resultant location measured from Column 1 center toward Column 2
    x_bar_from_c1 = (col2_service_p_kn * col_spacing_m) / p_tot_service

    min_left = max(0.5, col1_c_m / 2.0 + 0.35)
    min_right = max(0.5, col2_c_m / 2.0 + 0.35)
    length_m = round(0.05 * math.ceil(2.0 * max(
        min_left + x_bar_from_c1, col_spacing_m - x_bar_from_c1 + min_right,
    ) / 0.05), 3)
    a1_m = round(length_m / 2.0 - x_bar_from_c1, 4)
    if left_overhang_limit_m is not None:
        if left_overhang_limit_m < col1_c_m / 2.0 + 0.05:
            raise ValueError("Combined footing cannot fit the first column within the overhang limit.")
        a1_m = min(a1_m, left_overhang_limit_m)
    a2_m = length_m - a1_m - col_spacing_m
    x1, x2 = a1_m, a1_m + col_spacing_m
    applied = ((x1, col1_factored_pu_kn), (x2, col2_factored_pu_kn))
    svc_left, svc_right, _, _, _ = _strip_actions(
        length_m, ((x1, col1_service_p_kn), (x2, col2_service_p_kn)), (0.0,),
    )

    def flex_steel(mu_knm: float, strip_b_mm: float, d_mm: float, h_mm: float) -> tuple[int, float, float]:
        rn = (mu_knm * 1e6) / (PHI_FLEXURE * strip_b_mm * d_mm**2)
        disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
        rho = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
        as_req = max(rho * strip_b_mm * d_mm, 0.0018 * strip_b_mm * h_mm)
        count = max(4, math.ceil(as_req / _bar_area_mm2(16)))
        as_prov = count * _bar_area_mm2(16)
        a_mm = as_prov * fy_mpa / (0.85 * fc_mpa * strip_b_mm)
        phi_mn = PHI_FLEXURE * as_prov * fy_mpa * (d_mm - a_mm / 2.0) / 1e6
        return count, as_prov / (strip_b_mm * d_mm), phi_mn

    def shear_capacity(strip_b_m: float, d_mm: float, rho: float) -> float:
        # Footing strip without shear reinforcement. Use the actual tension steel ratio.
        return float(PHI_SHEAR * min(0.17, 0.66 * rho ** (1.0 / 3.0)) * math.sqrt(fc_mpa) * strip_b_m * d_mm)

    for h_mm in range(max(350, round(1000 * min_depth_m)), 1101, 50):
        h_m = h_mm / 1000.0
        own_kpa = concrete_gamma * h_m + fill_kpa
        line_kn_m = max(svc_left, svc_right) + pedestal_kn / length_m
        available_kpa = qa_kpa - own_kpa
        min_width_m = max(1.0, max(col1_c_m, col2_c_m) + 0.3)
        width_m = min_width_m
        if available_kpa > 0.0:
            width_m = round(0.05 * math.ceil(max(min_width_m, line_kn_m / available_kpa) / 0.05), 3)
            # Rounding can leave the exact pressure a hair above the limit. One step clears it,
            # and any remaining excess fails the bearing check below.
            if line_kn_m / width_m + own_kpa > qa_kpa:
                width_m = round(width_m + 0.05, 3)
        q_gross_kpa = line_kn_m / width_m + own_kpa
        q_min_kpa = min(svc_left, svc_right) / width_m + own_kpa
        d_mm = h_mm - cover_mm - 24.0
        d_m = d_mm / 1000.0
        sections = tuple(max(0.0, min(length_m, x + sign * (size / 2.0 + d_m)))
                         for x, size in ((x1, col1_c_m), (x2, col2_c_m)) for sign in (-1, 1))
        left, right, vu_max_kn, mu_neg_top_knm, mu_pos_bot_knm = _strip_actions(length_m, applied, sections)
        q_factored_max_kpa = max(left, right) / width_m
        transverse_m = (width_m - min(col1_c_m, col2_c_m)) / 2.0
        mu_trans_knm = q_factored_max_kpa * length_m * transverse_m**2 / 2.0
        n_top, rho_top, phi_mn_top = flex_steel(mu_neg_top_knm, width_m * 1000.0, d_mm, h_mm)
        n_bot, rho_bot, phi_mn_bot = flex_steel(mu_pos_bot_knm, width_m * 1000.0, d_mm, h_mm)
        n_trans, rho_trans, phi_mn_trans = flex_steel(mu_trans_knm, length_m * 1000.0, d_mm, h_mm)
        phi_vc1_kn = shear_capacity(width_m, d_mm, min(rho_top, rho_bot))
        transverse_vu_kn = q_factored_max_kpa * length_m * max(0.0, transverse_m - d_m)
        transverse_phi_vc_kn = shear_capacity(length_m, d_mm, rho_trans)

        def punching(x: float, size: float, load: float, position: str) -> dict[str, Any]:
            radius = (size + d_m) / 2.0
            u, v = max(0.0, x - radius), min(length_m, x + radius)
            transverse_cut_m = min(width_m, size + d_m)
            # Use the smaller perimeter if either the stated location or slab edge reduces it.
            edge_count = int(x < radius or length_m - x < radius) + int(width_m / 2.0 < radius)
            actual_position = ("interior", "edge", "corner")[edge_count]
            order = {"interior": 0, "edge": 1, "corner": 2}
            position = max((position, actual_position), key=lambda value: order.get(value, 0))
            soil_at_midpoint = left + (right - left) * (u + v) / (2.0 * length_m)
            return check_two_way_punching_shear(
                vu_kn=max(0.0, load - max(0.0, soil_at_midpoint) / width_m * (v - u) * transverse_cut_m),
                col_c1_mm=size * 1000.0, col_c2_mm=size * 1000.0, d_mm=d_mm,
                fc_mpa=fc_mpa, column_position=position,
            )

        punch1 = punching(x1, col1_c_m, col1_factored_pu_kn, col1_position)
        punch2 = punching(x2, col2_c_m, col2_factored_pu_kn, col2_position)
        one_way_ok = vu_max_kn <= phi_vc1_kn and transverse_vu_kn <= transverse_phi_vc_kn
        flexure_ok = phi_mn_top >= mu_neg_top_knm and phi_mn_bot >= mu_pos_bot_knm and phi_mn_trans >= mu_trans_knm
        bearing_ok = q_min_kpa >= 0.0 and q_gross_kpa <= qa_kpa and min(left, right) >= 0.0
        punching_ok = punch1["passed"] and punch2["passed"] and col_spacing_m >= (col1_c_m + col2_c_m) / 2.0 + d_m
        if bearing_ok and one_way_ok and punching_ok and flexure_ok:
            break

    long_cut_m = round(length_m - 2.0 * cover_mm / 1000.0, 3)
    trans_cut_m = round(width_m - 2.0 * cover_mm / 1000.0, 3)
    bar_sets = [
        {"direction": direction, "qty": count, "diameter_mm": 16, "cut_length_m": length}
        for direction, count, length in (
            ("long_top", n_top, long_cut_m), ("long_bot", n_bot, long_cut_m), ("transverse", n_trans, trans_cut_m)
        )
    ]
    total_rebar_kg = round(sum(n * length * _bar_weight_kg_m(16) for n, length in (
        (n_top, long_cut_m), (n_bot, long_cut_m), (n_trans, trans_cut_m),
    )), 2)

    return {
        "foundation_type": "combined",
        "standard_ref": "ACI 318-19 Ch.13 / §22.5 / §22.6 (Rigid Method)",
        "footing_code": footing_code,
        "columns": [col1_label, col2_label],
        "column_spacing_m": round(col_spacing_m, 4),
        "width_m": width_m,
        "length_m": length_m,
        "depth_m": h_m,
        "service_p_kn": round(p_tot_service, 3),
        "factored_pu_kn": round(pu_tot, 3),
        "effective_depth_mm": round(d_mm, 1),
        "overhangs_m": {"left_a1": a1_m, "right_a2": round(a2_m, 4)},
        "bearing": {
            "allowable_kpa": qa_kpa,
            "basis": soil["basis"],
            "source_status": soil["source_status"],
            "soil_test_required": soil["soil_test_required"],
            "q_gross_kpa": round(q_gross_kpa, 3),
            "q_max_unrounded_kpa": q_gross_kpa,
            "q_max_kpa": round(q_gross_kpa, 3),
            "q_min_kpa": round(q_min_kpa, 3),
            "utilization": round(q_gross_kpa / qa_kpa, 4),
            "surcharge_kn": round(fill_kpa * width_m * length_m + pedestal_kn, 3),
            "passed": bearing_ok,
        },
        "equilibrium": {
            "service_force_residual_kn": (svc_left + svc_right) * length_m / 2.0 - p_tot_service,
            "factored_force_residual_kn": (left + right) * length_m / 2.0 - pu_tot,
            "factored_moment_residual_knm": (
                (left + 2.0 * right) * length_m**2 / 6.0
                - x1 * col1_factored_pu_kn - x2 * col2_factored_pu_kn
            ),
        },
        "one_way_shear": {
            "vu_kn": round(vu_max_kn, 3),
            "phi_vc_kn": round(phi_vc1_kn, 3),
            "transverse_vu_kn": round(transverse_vu_kn, 3),
            "transverse_phi_vc_kn": round(transverse_phi_vc_kn, 3),
            "utilization": round(max(vu_max_kn / phi_vc1_kn, transverse_vu_kn / transverse_phi_vc_kn), 4),
            "passed": one_way_ok,
        },
        "punching_shear": {"col1": punch1, "col2": punch2, "passed": punching_ok},
        "flexure": {
            "mu_neg_top_knm": round(mu_neg_top_knm, 3),
            "phi_mn_top_knm": round(phi_mn_top, 3),
            "mu_pos_bot_knm": round(mu_pos_bot_knm, 3),
            "phi_mn_bot_knm": round(phi_mn_bot, 3),
            "mu_trans_knm": round(mu_trans_knm, 3),
            "phi_mn_trans_knm": round(phi_mn_trans, 3),
            "passed": flexure_ok,
        },
        "rebar": {
            "grade": mat["main_rebar_grade"],
            "long_top": f"{n_top}-DB16 (L={long_cut_m:.2f}m)",
            "long_bot": f"{n_bot}-DB16 (L={long_cut_m:.2f}m)",
            "transverse": f"{n_trans}-DB16 (L={trans_cut_m:.2f}m)",
            "bar_sets": bar_sets,
            "total_weight_kg": total_rebar_kg,
        },
        "concrete_volume_m3": round(width_m * length_m * h_m, 4),
        "formwork_area_m2": round(2.0 * (width_m + length_m) * h_m, 4),
        "passed": bearing_ok and one_way_ok and punching_ok and flexure_ok,
    }
