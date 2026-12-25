"""ACI 318-19 / EIT 1- to 4-Pile Cap Preliminary Design (Auto-Triggered for Soft Soil qa < 50 kPa).

Covers:
- Automatic pile count selection (1, 2, 3, or 4 piles) for service P, Mx, My vs safe pile load Q_pile
- Elastic pile reaction distribution R_i = P/n +/- Mx*y_i/sum(y^2) +/- My*x_i/sum(x^2)
- Pile uplift check (R_min >= 0)
- One-way beam shear & two-way punching shear around column & corner pile (ACI 318-19 §22.5/22.6)
- Flexural reinforcement As_req / As_min and concrete/rebar takeoff.
"""

from __future__ import annotations

import math
from typing import Any

from .foundation_levels import surcharge

from app.services.calculators.civil_v2.footing_aci318 import (
    PHI_FLEXURE,
    PHI_SHEAR,
    check_two_way_punching_shear,
)


def _bar_area_mm2(dia_mm: int) -> float:
    return math.pi * (dia_mm ** 2) / 4.0


def _bar_weight_kg_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def _flexure(mu_knm: float, width_m: float, depth_m: float, d_mm: float, dia: int,
             fc_mpa: float, fy_mpa: float) -> dict[str, Any]:
    """Bars of one direction, over the cap width they are spread across. Minimum steel 0.0018bh."""
    b_mm = width_m * 1000.0
    rn = (mu_knm * 1e6) / (PHI_FLEXURE * b_mm * (d_mm ** 2)) if mu_knm > 0 else 0.0
    disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
    rho_req = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
    as_req = max(rho_req * b_mm * d_mm, 0.0018 * b_mm * depth_m * 1000.0)
    bars = max(4, math.ceil(as_req / _bar_area_mm2(dia)))
    as_prov = bars * _bar_area_mm2(dia)
    a_mm = as_prov * fy_mpa / (0.85 * fc_mpa * b_mm)
    phi_mn = PHI_FLEXURE * as_prov * fy_mpa * (d_mm - a_mm / 2.0) / 1e6
    return {
        "mu_knm": round(mu_knm, 3), "phi_mn_knm": round(phi_mn, 3), "as_req_mm2": round(as_req, 1),
        "as_prov_mm2": round(as_prov, 1), "width_m": width_m, "bars": bars, "passed": phi_mn >= mu_knm,
    }


def _pile_layout(n_piles: int, spacing_m: float) -> list[tuple[float, float]]:
    s = spacing_m
    if n_piles == 1:
        return [(0.0, 0.0)]
    if n_piles == 2:
        return [(-s / 2.0, 0.0), (s / 2.0, 0.0)]
    if n_piles == 3:
        # Equilateral triangle centered at column (0, 0)
        h_tri = s * math.sqrt(3.0) / 2.0
        return [(-s / 2.0, -h_tri / 3.0), (s / 2.0, -h_tri / 3.0), (0.0, 2.0 * h_tri / 3.0)]
    if n_piles == 4:
        return [(-s / 2.0, -s / 2.0), (s / 2.0, -s / 2.0), (-s / 2.0, s / 2.0), (s / 2.0, s / 2.0)]
    raise ValueError("Pile cap module supports 1 to 4 piles.")


def design_pile_cap_aci318(
    *,
    cap_code: str,
    column_label: str,
    grid_ref: str,
    x_m: float,
    y_m: float,
    col_c1_m: float,
    col_c2_m: float,
    service_p_kn: float,
    service_mx_knm: float,
    service_my_knm: float,
    factored_pu_kn: float,
    factored_mux_knm: float,
    factored_muy_knm: float,
    profile: dict[str, Any],
    pile_safe_load_kn: float | None = None,
    pile_diameter_mm: float | None = None,
    forced_pile_count: int | None = None,
    cover_height_m: float = 0.0,
    pedestal_m: float = 0.0,
) -> dict[str, Any]:
    """Design an isolated 1- to 4-pile RC cap per ACI 318-19 / EIT."""
    mat = profile["materials"]
    soil = profile["soil"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])
    cover_mm = float(profile["covers_mm"]["footing_earth"])

    q_pile = float(pile_safe_load_kn or soil["default_pile_safe_load_kn"])
    d_pile_mm = float(pile_diameter_mm or soil["default_pile_diameter_mm"])
    d_pile_m = d_pile_mm / 1000.0
    pile_spacing_m = round(max(0.75, 3.0 * d_pile_m), 3)  # Standard 3D pile spacing
    edge_dist_m = round(max(0.30, 1.5 * d_pile_m), 3)

    # Select minimum pile count in {1, 2, 3, 4} satisfying R_max <= q_pile
    candidate_counts = [forced_pile_count] if forced_pile_count in (1, 2, 3, 4) else [1, 2, 3, 4]
    selected_n = candidate_counts[-1]
    coords: list[tuple[float, float]] = []
    cap_w_m = 0.8
    cap_l_m = 0.8
    cap_h_m = 0.60
    service_reactions: list[float] = []
    factored_reactions: list[float] = []

    for n in candidate_counts:
        pts = _pile_layout(n, pile_spacing_m)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        w_m = round(0.05 * math.ceil((max(xs) - min(xs) + 2.0 * edge_dist_m) / 0.05), 3)
        l_m = round(0.05 * math.ceil((max(ys) - min(ys) + 2.0 * edge_dist_m) / 0.05), 3)
        w_m = max(w_m, round(col_c1_m + 0.5, 3))
        l_m = max(l_m, round(col_c2_m + 0.5, 3))
        h_est = 0.50 if n == 1 else (0.60 if n <= 3 else 0.70)
        cap_self_kn = w_m * l_m * h_est * concrete_gamma
        # The piles also carry the fill and the pedestal over the cap.
        cap_self_kn += sum(surcharge(w_m * l_m, cover_height_m, pedestal_m, 1, concrete_gamma))
        p_gross = service_p_kn + cap_self_kn

        sum_x2 = sum(px ** 2 for px in xs)
        sum_y2 = sum(py ** 2 for py in ys)
        r_serv = [
            p_gross / n
            + (service_mx_knm * py / sum_y2 if sum_y2 > 1e-9 else 0.0)
            + (service_my_knm * px / sum_x2 if sum_x2 > 1e-9 else 0.0)
            for px, py in pts
        ]
        r_fact = [
            (factored_pu_kn + 1.4 * cap_self_kn) / n
            + (factored_mux_knm * py / sum_y2 if sum_y2 > 1e-9 else 0.0)
            + (factored_muy_knm * px / sum_x2 if sum_x2 > 1e-9 else 0.0)
            for px, py in pts
        ]
        selected_n = n
        coords = pts
        cap_w_m, cap_l_m, cap_h_m = w_m, l_m, h_est
        service_reactions = r_serv
        factored_reactions = r_fact
        if max(r_serv) <= q_pile + 1e-6 and min(r_serv) >= 0.0:
            break

    r_max_serv = max(service_reactions)
    r_min_serv = min(service_reactions)
    r_max_fact = max(factored_reactions)

    # Check depth for one-way shear & two-way punching around column + corner pile
    pile_embed_mm = 100.0
    d_mm = 0.0
    one_way_ok = False
    punch_col: dict[str, Any] = {}
    punch_pile: dict[str, Any] = {}
    vu1_kn = 0.0
    phi_vc1_kn = 0.0

    for h_step in range(int(cap_h_m * 1000), 1201, 50):
        cap_h_m = h_step / 1000.0
        d_mm = h_step - pile_embed_mm - cover_mm - 16.0
        if d_mm <= 150.0:
            continue

        # One-way beam shear: piles whose center is outside (col_face + d)
        crit_x = col_c1_m / 2.0 + d_mm / 1000.0
        vu1_kn = sum(rf for (px, _), rf in zip(coords, factored_reactions, strict=True) if px > crit_x)
        phi_vc1_kn = PHI_SHEAR * 0.17 * math.sqrt(fc_mpa) * (cap_l_m * 1000.0) * d_mm / 1000.0
        one_way_ok = vu1_kn <= phi_vc1_kn

        # Two-way punching around column (only piles outside d/2 perimeter contribute)
        vu_col_punch = sum(
            rf for (px, py), rf in zip(coords, factored_reactions, strict=True)
            if abs(px) > (col_c1_m / 2.0 + d_mm / 2000.0) or abs(py) > (col_c2_m / 2.0 + d_mm / 2000.0)
        )
        punch_col = check_two_way_punching_shear(
            vu_kn=vu_col_punch, col_c1_mm=col_c1_m * 1000.0, col_c2_mm=col_c2_m * 1000.0,
            d_mm=d_mm, fc_mpa=fc_mpa, column_position="interior",
        )
        # Corner pile punching check
        punch_pile = check_two_way_punching_shear(
            vu_kn=r_max_fact if selected_n > 1 else 0.0,
            col_c1_mm=d_pile_mm, col_c2_mm=d_pile_mm,
            d_mm=d_mm, fc_mpa=fc_mpa, column_position="corner",
        )
        if one_way_ok and punch_col["passed"] and punch_pile["passed"]:
            break

    # Flexure at the column face. Bars along one side are spread over the other side, so each
    # direction has its own moment, width, minimum steel and cut length.
    mu_x = sum(
        rf * max(0.0, px - col_c1_m / 2.0)
        for (px, _), rf in zip(coords, factored_reactions, strict=True)
        if px > col_c1_m / 2.0
    )
    mu_y = sum(
        rf * max(0.0, py - col_c2_m / 2.0)
        for (_, py), rf in zip(coords, factored_reactions, strict=True)
        if py > col_c2_m / 2.0
    )
    dia = 16
    flexure_x = _flexure(mu_x, cap_l_m, cap_h_m, d_mm, dia, fc_mpa, fy_mpa)
    flexure_y = _flexure(mu_y, cap_w_m, cap_h_m, d_mm, dia, fc_mpa, fy_mpa)
    governing = max((flexure_x, flexure_y), key=lambda row: float(row["mu_knm"]) / float(row["phi_mn_knm"]))
    bar_sets: list[dict[str, Any]] = [
        {"direction": direction, "qty": int(row["bars"]), "diameter_mm": dia,
         "cut_length_m": round(side_m - 2.0 * cover_mm / 1000.0 + 0.30, 3)}
        for direction, row, side_m in (("X", flexure_x, cap_w_m), ("Y", flexure_y, cap_l_m))
    ]
    rebar_weight_kg = round(sum(row["qty"] * row["cut_length_m"] for row in bar_sets) * _bar_weight_kg_m(dia), 2)
    bars_x, bars_y = bar_sets
    if bars_x["qty"] == bars_y["qty"] and bars_x["cut_length_m"] == bars_y["cut_length_m"]:
        bar_text = f"{bars_x['qty']}-DB{dia} B.W. (L={bars_x['cut_length_m']:.2f}m, "
    else:
        bar_text = ", ".join(f"{row['direction']} {row['qty']}-DB{dia} L={row['cut_length_m']:.2f}m" for row in bar_sets) + " ("

    return {
        "foundation_type": "pile_cap",
        "standard_ref": "ACI 318-19 / EIT (1- to 4-Pile Cap)",
        "footing_code": cap_code,
        "column_label": column_label,
        "grid_ref": grid_ref,
        "center_x_m": round(x_m, 4),
        "center_y_m": round(y_m, 4),
        "x_m": round(x_m - cap_w_m / 2.0, 4),
        "y_m": round(y_m - cap_l_m / 2.0, 4),
        "width_m": cap_w_m,
        "length_m": cap_l_m,
        "depth_m": cap_h_m,
        "effective_depth_mm": round(d_mm, 1),
        "service_p_kn": round(service_p_kn, 3),
        "factored_pu_kn": round(factored_pu_kn, 3),
        "pile_count": selected_n,
        "pile_diameter_mm": d_pile_mm,
        "pile_spacing_m": pile_spacing_m,
        "pile_safe_load_kn": q_pile,
        "pile_coordinates_local_m": [[round(px, 4), round(py, 4)] for px, py in coords],
        "pile_reactions_service_kn": [round(r, 3) for r in service_reactions],
        "pile_reactions_factored_kn": [round(r, 3) for r in factored_reactions],
        "pile_utilization": round(r_max_serv / q_pile, 4),
        "pile_uplift_detected": r_min_serv < 0.0,
        "one_way_shear": {
            "vu_kn": round(vu1_kn, 3),
            "phi_vc_kn": round(phi_vc1_kn, 3),
            "passed": one_way_ok,
        },
        "punching_shear": {"column": punch_col, "corner_pile": punch_pile},
        "flexure": {**governing, "directions": {"X": flexure_x, "Y": flexure_y}},
        "rebar": {
            "grade": mat["main_rebar_grade"],
            "diameter_mm": dia,
            "bar_sets": bar_sets,
            "weight_kg": rebar_weight_kg,
            "callout": f"{bar_text}{selected_n}x Ø{int(d_pile_mm)}mm piles)",
        },
        "concrete_volume_m3": round(cap_w_m * cap_l_m * cap_h_m, 4),
        "formwork_area_m2": round(2.0 * (cap_w_m + cap_l_m) * cap_h_m, 4),
        "source_status": "NEEDS_SOIL_BORING_LOG",
        "passed": (
            r_max_serv <= q_pile + 1e-6
            and r_min_serv >= 0.0
            and one_way_ok
            and punch_col["passed"]
            and punch_pile["passed"]
            and flexure_x["passed"]
            and flexure_y["passed"]
        ),
    }
