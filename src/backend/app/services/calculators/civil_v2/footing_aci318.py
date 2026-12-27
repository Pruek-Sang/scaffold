"""ACI 318-19 Isolated Footing Design with Fixed 2-Pass Deterministic Convergence.

Covers:
- Service gross & net soil bearing check with biaxial moments (q_max, q_min; flags uplift)
- ACI 318-19 §22.5 one-way beam shear at distance d from column face
- ACI 318-19 §22.6 two-way punching shear at d/2 with true column position
  (interior alpha_s=40, edge alpha_s=30, corner alpha_s=20)
- Two-way flexure (As_req vs As_min = 0.0018 b h), development length ld check,
  and explicit per-pad rebar layout (cut length, bar count, weight kg)
- Records BOTH ``calculated_min_width_m`` and ``selected_width_m`` + ``resize_reason``
- Detects adjacent pad overlap / site setback infringement for auto Combined Footing handoff.
"""

from __future__ import annotations

import math
from typing import Any

from .foundation_levels import surcharge
from .rc_detailing import hook_development_mm, hook_extension_m, tension_development_mm

PHI_FLEXURE = 0.90
PHI_SHEAR = 0.75
PAD_STEP_M = 0.05
DEPTH_STEP_M = 0.05


def _bar_area_mm2(dia_mm: int) -> float:
    return math.pi * (dia_mm ** 2) / 4.0


def _bar_weight_kg_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def check_two_way_punching_shear(
    *,
    vu_kn: float,
    col_c1_mm: float,
    col_c2_mm: float,
    d_mm: float,
    fc_mpa: float,
    column_position: str = "interior",
    phi_shear: float = PHI_SHEAR,
) -> dict[str, Any]:
    """ACI 318-19 §22.6.5.2 two-way punching shear check for interior, edge, and corner columns."""
    pos = str(column_position or "interior").strip().lower()
    if pos == "corner":
        alpha_s = 20.0
        b0_mm = (col_c1_mm + d_mm / 2.0) + (col_c2_mm + d_mm / 2.0)
    elif pos == "edge":
        alpha_s = 30.0
        b0_mm = (col_c1_mm + d_mm) + 2.0 * (col_c2_mm + d_mm / 2.0)
    else:
        pos = "interior"
        alpha_s = 40.0
        b0_mm = 2.0 * ((col_c1_mm + d_mm) + (col_c2_mm + d_mm))

    beta = max(col_c1_mm, col_c2_mm) / max(1.0, min(col_c1_mm, col_c2_mm))
    sqrt_fc = math.sqrt(fc_mpa)

    # ACI 318-19 Table 22.6.5.2 (metric MPa)
    vc1 = 0.33 * sqrt_fc * b0_mm * d_mm / 1000.0
    vc2 = 0.17 * (1.0 + 2.0 / beta) * sqrt_fc * b0_mm * d_mm / 1000.0
    vc3 = 0.083 * (2.0 + alpha_s * d_mm / b0_mm) * sqrt_fc * b0_mm * d_mm / 1000.0
    vc_kn = min(vc1, vc2, vc3)
    phi_vc_kn = phi_shear * vc_kn
    util = vu_kn / phi_vc_kn if phi_vc_kn > 0 else 9.999

    return {
        "standard_ref": "ACI 318-19 §22.6.5.2",
        "column_position": pos,
        "alpha_s": alpha_s,
        "beta": round(beta, 3),
        "b0_mm": round(b0_mm, 1),
        "d_mm": round(d_mm, 1),
        "vu_kn": round(vu_kn, 3),
        "vc_kn": round(vc_kn, 3),
        "phi_vc_kn": round(phi_vc_kn, 3),
        "utilization": round(util, 4),
        "passed": vu_kn <= phi_vc_kn,
    }


def design_isolated_footing_aci318(
    *,
    footing_code: str,
    column_label: str,
    grid_ref: str,
    x_m: float,
    y_m: float,
    col_c1_m: float,
    col_c2_m: float,
    column_position: str,
    service_p_kn: float,
    service_mx_knm: float,
    service_my_knm: float,
    factored_pu_kn: float,
    factored_mux_knm: float,
    factored_muy_knm: float,
    governing_sls_id: str,
    governing_uls_id: str,
    profile: dict[str, Any],
    min_width_m: float = 1.0,
    min_depth_m: float = 0.0,
    cover_height_m: float = 0.0,
    pedestal_m: float = 0.0,
) -> dict[str, Any]:
    """Size and check a single isolated square RC footing using Fixed 2-Pass Convergence."""
    mat = profile["materials"]
    soil = profile["soil"]
    fc_mpa = float(mat["fc_mpa"])
    fy_mpa = float(mat["fy_main_mpa"])
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])
    cover_mm = float(profile["covers_mm"]["footing_earth"])
    qa_kpa = float(soil["allowable_bearing_kpa"])

    def above(area_m2: float) -> float:
        # The allowable pressure is gross at the founding level, so the fill and pedestal over the pad count.
        return sum(surcharge(area_m2, cover_height_m, pedestal_m, 1, concrete_gamma))

    c1_mm = col_c1_m * 1000.0
    c2_mm = col_c2_m * 1000.0

    # ── Pass 1: Minimum unrounded width from gross service load + initial 0.35 m pad weight ──
    h_init_m = 0.35
    q_net_init = qa_kpa - concrete_gamma * h_init_m
    if q_net_init <= 1.0:
        raise ValueError(f"{footing_code}: allowable bearing {qa_kpa} kPa too low after pad self-weight.")

    req_area_pass1 = max(0.25, service_p_kn / q_net_init)
    calc_min_width_m = round(math.sqrt(req_area_pass1), 3)

    # ── Pass 2 (Fixed Deterministic Convergence): Step width & depth until bearing + 1W + 2W pass ──
    selected_b_m = round(
        max(
            min_width_m,
            PAD_STEP_M * math.ceil(max(calc_min_width_m, col_c1_m + 0.4, col_c2_m + 0.4) / PAD_STEP_M),
        ),
        3,
    )
    selected_h_m = h_init_m
    bar_dia = 12  # Default DB12 SD40; steps up to DB16 if required

    resize_reasons: list[str] = []
    if selected_b_m > calc_min_width_m + 1e-6:
        resize_reasons.append(f"rounded_to_{int(PAD_STEP_M * 1000)}mm_module_and_min_size")

    # Bounded width check for service bearing including biaxial eccentricity (max 60 steps = +3.0 m)
    q_max_kpa = 0.0
    q_min_kpa = 0.0
    partial_contact = False
    for _ in range(60):
        area = selected_b_m * selected_b_m
        pad_self_kn = area * selected_h_m * concrete_gamma
        p_gross = service_p_kn + pad_self_kn + above(area)
        s_sec = (selected_b_m ** 3) / 6.0
        q_avg = p_gross / area
        q_ecc = (abs(service_mx_knm) + abs(service_my_knm)) / s_sec
        q_max_kpa = q_avg + q_ecc
        q_min_kpa = q_avg - q_ecc
        partial_contact = q_min_kpa < 0.0
        if q_max_kpa <= qa_kpa and not partial_contact:
            break
        selected_b_m = round(selected_b_m + PAD_STEP_M, 3)
        if "service_bearing_with_pad_weight_and_moment" not in resize_reasons:
            resize_reasons.append("service_bearing_with_pad_weight_and_moment")

    # Bounded thickness check for ACI 318-19 One-Way Shear (§22.5) and Two-Way Punching (§22.6)
    qu_net_kpa = factored_pu_kn / (selected_b_m * selected_b_m)
    one_way_check: dict[str, Any] = {}
    punching_check: dict[str, Any] = {}
    d_mm = 0.0

    for h_step in range(max(300, round(1000 * min_depth_m)), 1001, int(DEPTH_STEP_M * 1000)):
        selected_h_m = h_step / 1000.0
        d_mm = h_step - cover_mm - bar_dia  # conservative average d of two orthogonal layers

        # Re-verify bearing with updated pad thickness (Pass 2 self-weight sync)
        for _ in range(20):
            area = selected_b_m * selected_b_m
            pad_self_kn = area * selected_h_m * concrete_gamma
            p_gross = service_p_kn + pad_self_kn + above(area)
            s_sec = (selected_b_m ** 3) / 6.0
            q_max_kpa = p_gross / area + (abs(service_mx_knm) + abs(service_my_knm)) / s_sec
            q_min_kpa = p_gross / area - (abs(service_mx_knm) + abs(service_my_knm)) / s_sec
            partial_contact = q_min_kpa < 0.0
            if q_max_kpa <= qa_kpa and not partial_contact:
                break
            selected_b_m = round(selected_b_m + PAD_STEP_M, 3)
            qu_net_kpa = factored_pu_kn / (selected_b_m * selected_b_m)
            if "depth_self_weight_bearing_rebalance" not in resize_reasons:
                resize_reasons.append("depth_self_weight_bearing_rebalance")

        # 1. One-way beam shear at distance d from column face
        cantilever_m = max(0.0, (selected_b_m - min(col_c1_m, col_c2_m)) / 2.0 - d_mm / 1000.0)
        vu1_kn = qu_net_kpa * selected_b_m * cantilever_m
        vc1_kn = 0.17 * math.sqrt(fc_mpa) * (selected_b_m * 1000.0) * d_mm / 1000.0
        phi_vc1_kn = PHI_SHEAR * vc1_kn
        one_way_ok = vu1_kn <= phi_vc1_kn

        # 2. Two-way punching shear at d/2 around column
        # Net punching load = Pu - qu_net * A_punch_inside
        if column_position == "corner":
            a_in_m2 = (col_c1_m + d_mm / 2000.0) * (col_c2_m + d_mm / 2000.0)
        elif column_position == "edge":
            a_in_m2 = (col_c1_m + d_mm / 1000.0) * (col_c2_m + d_mm / 2000.0)
        else:
            a_in_m2 = (col_c1_m + d_mm / 1000.0) * (col_c2_m + d_mm / 1000.0)
        vu2_kn = max(0.0, factored_pu_kn - qu_net_kpa * min(a_in_m2, selected_b_m * selected_b_m))

        punching_check = check_two_way_punching_shear(
            vu_kn=vu2_kn,
            col_c1_mm=c1_mm,
            col_c2_mm=c2_mm,
            d_mm=d_mm,
            fc_mpa=fc_mpa,
            column_position=column_position,
        )
        one_way_check = {
            "standard_ref": "ACI 318-19 §22.5",
            "vu_kn": round(vu1_kn, 3),
            "phi_vc_kn": round(phi_vc1_kn, 3),
            "utilization": round(vu1_kn / phi_vc1_kn, 4) if phi_vc1_kn > 0 else 9.999,
            "passed": one_way_ok,
        }
        if one_way_ok and punching_check["passed"]:
            break
        if "shear_or_punching_depth_increase" not in resize_reasons:
            resize_reasons.append("shear_or_punching_depth_increase")

    # ── Flexural reinforcement at column face (both orthogonal directions) ──
    cant_flex_m = max(0.05, (selected_b_m - min(col_c1_m, col_c2_m)) / 2.0)
    mu_knm = qu_net_kpa * selected_b_m * (cant_flex_m ** 2) / 2.0
    b_mm = selected_b_m * 1000.0
    h_mm = selected_h_m * 1000.0
    rn = (mu_knm * 1e6) / (PHI_FLEXURE * b_mm * (d_mm ** 2))
    disc = max(0.0, 1.0 - (2.0 * rn) / (0.85 * fc_mpa))
    rho_req = (0.85 * fc_mpa / fy_mpa) * (1.0 - math.sqrt(disc))
    as_req_mm2 = rho_req * b_mm * d_mm
    as_min_mm2 = 0.0018 * b_mm * h_mm
    as_design_mm2 = max(as_req_mm2, as_min_mm2)

    # Pick DB12 or DB16 so spacing stays within [100 mm, 250 mm]
    chosen_dia = 12
    chosen_count = 6
    chosen_spacing_mm = 200
    for cand_dia in (12, 16, 20):
        area_one = _bar_area_mm2(cand_dia)
        n_req = max(4, math.ceil(as_design_mm2 / area_one))
        usable_mm = b_mm - 2.0 * cover_mm
        sp = usable_mm / max(1, n_req - 1)
        if sp >= 100.0:
            chosen_dia = cand_dia
            chosen_count = n_req
            chosen_spacing_mm = min(250, int(10 * math.floor(sp / 10.0)))
            if chosen_spacing_mm > 0:
                chosen_count = max(n_req, int(math.floor(usable_mm / chosen_spacing_mm)) + 1)
            break

    as_prov_mm2 = chosen_count * _bar_area_mm2(chosen_dia)
    a_mm = as_prov_mm2 * fy_mpa / (0.85 * fc_mpa * b_mm)
    phi_mn_knm = PHI_FLEXURE * as_prov_mm2 * fy_mpa * (d_mm - a_mm / 2.0) / 1e6

    # ACI 318-19 §25.4.2.3 straight development, or a §25.4.3 end hook where the pad is too short.
    ld_req_mm = float(tension_development_mm(chosen_dia, mat))
    ld_avail_mm = cant_flex_m * 1000.0 - cover_mm
    hook_required = ld_avail_mm < ld_req_mm
    hook_mm = hook_development_mm(chosen_dia, mat)
    anchored = not hook_required or ld_avail_mm >= hook_mm
    cut_length_m = round(
        selected_b_m - 2.0 * (cover_mm / 1000.0) + (2 * hook_extension_m(chosen_dia) if hook_required else 0.0), 3)
    weight_per_dir_kg = round(chosen_count * cut_length_m * _bar_weight_kg_m(chosen_dia), 2)

    return {
        "foundation_type": "isolated",
        "footing_code": footing_code,
        "column_label": column_label,
        "grid_ref": grid_ref,
        "column_position": column_position,
        "center_x_m": round(x_m, 4),
        "center_y_m": round(y_m, 4),
        "x_m": round(x_m - selected_b_m / 2.0, 4),
        "y_m": round(y_m - selected_b_m / 2.0, 4),
        "calculated_min_width_m": calc_min_width_m,
        "width_m": selected_b_m,
        "length_m": selected_b_m,
        "depth_m": selected_h_m,
        "effective_depth_mm": round(d_mm, 1),
        "resize_reasons": resize_reasons,
        "governing_sls_id": governing_sls_id,
        "governing_uls_id": governing_uls_id,
        "service_p_kn": round(service_p_kn, 3),
        "factored_pu_kn": round(factored_pu_kn, 3),
        "bearing": {
            "allowable_kpa": qa_kpa,
            "basis": soil["basis"],
            "source_status": soil["source_status"],
            "soil_test_required": soil["soil_test_required"],
            "q_max_unrounded_kpa": q_max_kpa,
            "q_max_kpa": round(q_max_kpa, 3),
            "q_min_kpa": round(q_min_kpa, 3),
            "utilization": round(q_max_kpa / qa_kpa, 4),
            "partial_contact": partial_contact,
            "surcharge_kn": round(above(selected_b_m ** 2), 3),
            "passed": q_max_kpa <= qa_kpa and not partial_contact,
        },
        "one_way_shear": one_way_check,
        "punching_shear": punching_check,
        "flexure": {
            "mu_knm": round(mu_knm, 3),
            "phi_mn_knm": round(phi_mn_knm, 3),
            "utilization": round(mu_knm / phi_mn_knm, 4) if phi_mn_knm > 0 else 9.999,
            "as_req_mm2": round(as_req_mm2, 1),
            "as_min_mm2": round(as_min_mm2, 1),
            "as_prov_mm2": round(as_prov_mm2, 1),
            "ld_req_mm": round(ld_req_mm, 1),
            "ld_avail_mm": round(ld_avail_mm, 1),
            "hook_required": hook_required,
            "hook_development_mm": hook_mm,
            "anchored": anchored,
            "passed": phi_mn_knm >= mu_knm and anchored,
        },
        "rebar": {
            "grade": mat["main_rebar_grade"],
            "diameter_mm": chosen_dia,
            "spacing_mm": chosen_spacing_mm,
            "bars_per_direction": chosen_count,
            "total_bars_both_ways": chosen_count * 2,
            "cut_length_m": cut_length_m,
            "weight_kg": round(weight_per_dir_kg * 2.0, 2),
            "callout": f"DB{chosen_dia}@{chosen_spacing_mm}mm B.W. ({chosen_count}x2, L={cut_length_m:.2f}m)",
        },
        "concrete_volume_m3": round(selected_b_m * selected_b_m * selected_h_m, 4),
        "formwork_area_m2": round(4.0 * selected_b_m * selected_h_m, 4),
        "passed": (
            q_max_kpa <= qa_kpa
            and not partial_contact
            and one_way_check["passed"]
            and punching_check["passed"]
            and phi_mn_knm >= mu_knm
            and anchored
        ),
    }


def detect_overlapping_isolated_pads(
    pads: list[dict[str, Any]],
    *,
    site_bounds: tuple[float, float, float, float] | None = None,
) -> list[dict[str, Any]]:
    """Detect adjacent overlapping isolated footings or property-line setback infringements."""
    conflicts: list[dict[str, Any]] = []
    for i in range(len(pads)):
        a = pads[i]
        ax1, ay1 = a["x_m"], a["y_m"]
        ax2, ay2 = ax1 + a["width_m"], ay1 + a["length_m"]
        if site_bounds is not None:
            sx1, sy1, sx2, sy2 = site_bounds
            if ax1 < sx1 - 1e-4 or ay1 < sy1 - 1e-4 or ax2 > sx2 + 1e-4 or ay2 > sy2 + 1e-4:
                conflicts.append(
                    {
                        "type": "SETBACK_OR_BOUNDARY_EXCEEDED",
                        "footing_codes": [a["footing_code"]],
                        "detail": f"{a['footing_code']} extends outside site bounds.",
                    }
                )
        for j in range(i + 1, len(pads)):
            b = pads[j]
            bx1, by1 = b["x_m"], b["y_m"]
            bx2, by2 = bx1 + b["width_m"], by1 + b["length_m"]
            if min(ax2, bx2) > max(ax1, bx1) + 1e-4 and min(ay2, by2) > max(ay1, by1) + 1e-4:
                conflicts.append(
                    {
                        "type": "PAD_OVERLAP",
                        "footing_codes": [a["footing_code"], b["footing_code"]],
                        "detail": f"{a['footing_code']} overlaps {b['footing_code']}; combined footing triggered.",
                    }
                )
    return conflicts
