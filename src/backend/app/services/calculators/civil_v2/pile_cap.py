"""ACI 318-19 / EIT 1- to 9-Pile Cap Preliminary Design (Auto-Triggered for Soft Soil qa < 50 kPa).

Covers:
- Automatic pile count selection (the fewest of 1 to 9 piles) for service P, Mx, My vs safe pile load Q_pile
- Elastic pile reaction distribution R_i = P/n +/- Mx*y_i/sum(y^2) +/- My*x_i/sum(x^2)
- Pile uplift check (R_min >= 0)
- One-way beam shear & two-way punching shear around column & corner pile (ACI 318-19 §22.5/22.6)
- Flexural reinforcement As_req / As_min and concrete/rebar takeoff.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

from .foundation_levels import surcharge
from .pile_type import pile_type

from app.services.calculators.civil_v2.footing_aci318 import (
    PHI_FLEXURE,
    PHI_SHEAR,
    check_two_way_punching_shear,
)


MAX_PILES = 9
MAX_DEPTH_MM = 1200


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
    # From here one pile may stand under the column. No two piles stand closer than the spacing.
    if n_piles == 5:
        half = s / math.sqrt(2.0)
        return [(-half, -half), (half, -half), (0.0, 0.0), (-half, half), (half, half)]
    if n_piles == 6:
        return [(x * s, y * s / 2.0) for y in (-1, 1) for x in (-1, 0, 1)]
    if n_piles in (7, 8):
        row = s * math.sqrt(3.0) / 2.0
        outer, middle = ((-0.5, 0.5), (-1.0, 0.0, 1.0)) if n_piles == 7 else ((-1.0, 0.0, 1.0), (-0.5, 0.5))
        return [(x * s, y * row) for y, xs in ((-1, outer), (0, middle), (1, outer)) for x in xs]
    if n_piles == 9:
        return [(x * s, y * s) for y in (-1, 0, 1) for x in (-1, 0, 1)]
    raise ValueError(f"Pile cap module supports 1 to {MAX_PILES} piles.")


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
    min_depth_m: float = 0.0,
) -> dict[str, Any]:
    """Design an isolated 1- to 9-pile RC cap per ACI 318-19 / EIT."""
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

    # The fewest piles that carry the load. A cap that needs more depth for shear also weighs more, so each
    # count is loaded with its own final depth before its piles are checked.
    counts: Iterable[int] = range(1, MAX_PILES + 1)
    if forced_pile_count is not None and forced_pile_count in counts:
        counts = [forced_pile_count]
    pile_embed_mm = 100.0
    for selected_n in counts:
        coords = _pile_layout(selected_n, pile_spacing_m)
        xs = [p[0] for p in coords]
        ys = [p[1] for p in coords]
        cap_w_m = round(0.05 * math.ceil(round((max(xs) - min(xs) + 2.0 * edge_dist_m) / 0.05, 6)), 3)
        cap_l_m = round(0.05 * math.ceil(round((max(ys) - min(ys) + 2.0 * edge_dist_m) / 0.05, 6)), 3)
        cap_w_m = max(cap_w_m, round(col_c1_m + 0.5, 3))
        cap_l_m = max(cap_l_m, round(col_c2_m + 0.5, 3))
        sum_x2 = sum(px ** 2 for px in xs)
        sum_y2 = sum(py ** 2 for py in ys)
        # The piles also carry the fill and the pedestal over the cap.
        above_kn = sum(surcharge(cap_w_m * cap_l_m, cover_height_m, pedestal_m, 1, concrete_gamma))

        def reactions(p_kn: float, mx_knm: float, my_knm: float) -> list[float]:
            return [
                p_kn / selected_n
                + (mx_knm * py / sum_y2 if sum_y2 > 1e-9 else 0.0)
                + (my_knm * px / sum_x2 if sum_x2 > 1e-9 else 0.0)
                for px, py in coords
            ]

        for depth_mm in range(max(500 if selected_n == 1 else (600 if selected_n <= 3 else 700), round(1000 * min_depth_m)),
                              MAX_DEPTH_MM + 1, 50):
            cap_h_m = depth_mm / 1000.0
            d_mm = depth_mm - pile_embed_mm - cover_mm - 16.0
            cap_self_kn = cap_w_m * cap_l_m * cap_h_m * concrete_gamma + above_kn
            service_reactions = reactions(service_p_kn + cap_self_kn, service_mx_knm, service_my_knm)
            factored_reactions = reactions(factored_pu_kn + 1.4 * cap_self_kn, factored_mux_knm, factored_muy_knm)
            r_max_fact = max(factored_reactions)

            # One-way beam shear on each side: piles whose centre is outside (column face + d)
            sides = []
            for axis, column_m, across_m in ((0, col_c1_m, cap_l_m), (1, col_c2_m, cap_w_m)):
                critical = column_m / 2.0 + d_mm / 1000.0
                demand = max(sum(rf for p, rf in zip(coords, factored_reactions, strict=True) if sign * p[axis] > critical)
                             for sign in (1, -1))
                sides.append((demand, PHI_SHEAR * 0.17 * math.sqrt(fc_mpa) * (across_m * 1000.0) * d_mm / 1000.0))
            vu1_kn, phi_vc1_kn = max(sides, key=lambda side: side[0] / side[1])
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
        if max(service_reactions) <= q_pile + 1e-6 and min(service_reactions) >= 0.0:
            break

    r_max_serv = max(service_reactions)
    r_min_serv = min(service_reactions)

    # Flexure at the column face. Bars along one side are spread over the other side, so each
    # direction has its own moment, width, minimum steel and cut length.
    mu_x, mu_y = (
        max(sum(rf * max(0.0, sign * p[axis] - column_m / 2.0) for p, rf in zip(coords, factored_reactions, strict=True))
            for sign in (1, -1))
        for axis, column_m in ((0, col_c1_m), (1, col_c2_m))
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
        "standard_ref": "ACI 318-19 / EIT (1- to 9-Pile Cap)",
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
            "callout": f"{bar_text}{selected_n}x {pile_type(d_pile_mm)} piles)",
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
