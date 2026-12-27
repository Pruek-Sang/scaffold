"""Single-Owner Load Combinations per Thai Ministerial Regulation B.E. 2566 Clauses 6–8.

Produces a unified, auditable list of ULS and SLS load combinations consumed
directly by structural calculations (STR-CALC), foundation/member checks, and
C3 Load Combinations PDF — eliminating hardcoded ASCE 7 formulas inside PDF renderers.
"""

from __future__ import annotations

from typing import Any


def build_load_combinations_v2(
    *,
    profile: dict[str, Any],
    wind_pressure_kn_m2: float | None = None,
    wind_source: str = "roof_wind_design",
) -> dict[str, Any]:
    """Generate the canonical Thai Reg. 2566 / EIT 1008-38 load combination table."""
    seismic = profile.get("seismic") or {}
    seismic_status = str(seismic.get("status") or "NEEDS_SITE_DATA")
    has_seismic = seismic_status not in {"NEEDS_SITE_DATA", "PENDING", ""} and seismic.get("sds_g") is not None

    exempt = seismic_status in {"EXEMPT_LOW_RISE_HOUSE", "CATEGORY_A_NOT_REQUIRED"}
    open_text = "NOT REQUIRED, DPT 1301/1302-61" if exempt else "PENDING SITE SEISMIC DATA"
    open_status = seismic_status if exempt else "NEEDS_SITE_DATA"

    has_wind = wind_pressure_kn_m2 is not None and wind_pressure_kn_m2 > 0

    combinations: list[dict[str, Any]] = [
        # ── Serviceability Limit States (SLS) — Soil bearing & deflection ──
        {
            "id": "S1",
            "limit_state": "SLS",
            "method": "Thai Reg. 2566 / EIT Service",
            "formula": "1.0D + 1.0L",
            "factors": {"D": 1.0, "L": 1.0, "Lr": 0.0, "W": 0.0, "E": 0.0},
            "direction": "gravity",
            "active": True,
            "clause_ref": "Service bearing & deflection",
        },
        {
            "id": "S2",
            "limit_state": "SLS",
            "method": "Thai Reg. 2566 / EIT Service",
            "formula": "1.0D + 1.0L + 1.0Lr",
            "factors": {"D": 1.0, "L": 1.0, "Lr": 1.0, "W": 0.0, "E": 0.0},
            "direction": "gravity",
            "active": True,
            "clause_ref": "Service gravity with roof live load",
        },
        {
            "id": "S3",
            "limit_state": "SLS",
            "method": "Thai Reg. 2566 / EIT Service",
            "formula": "1.0D + 0.75L + 0.75W(down)",
            "factors": {"D": 1.0, "L": 0.75, "Lr": 0.0, "W": 0.75, "E": 0.0},
            "direction": "gravity_wind",
            "active": has_wind,
            "clause_ref": "Service bearing with downward wind",
        },
        {
            "id": "S4",
            "limit_state": "SLS",
            "method": "Thai Reg. 2566 / EIT Service",
            "formula": "0.6D + 1.0W(uplift)",
            "factors": {"D": 0.6, "L": 0.0, "Lr": 0.0, "W": -1.0, "E": 0.0},
            "direction": "uplift",
            "active": has_wind,
            "clause_ref": "Ministerial Reg. B.E. 2566 ASD wind uplift / reversal",
        },
        # ── Ultimate Limit States (ULS) — Thai LRFD Clause 7 ───────────────
        {
            "id": "U1",
            "limit_state": "ULS",
            "method": "Thai Reg. 2566 Clause 7(1) / EIT 1008-38",
            "formula": "1.4D + 1.7L",
            "factors": {"D": 1.4, "L": 1.7, "Lr": 0.0, "W": 0.0, "E": 0.0},
            "direction": "gravity",
            "active": True,
            "clause_ref": "Ministerial Reg. B.E. 2566 Clause 7(1)",
        },
        {
            "id": "U2",
            "limit_state": "ULS",
            "method": "Thai Reg. 2566 Clause 7(1) / EIT 1008-38",
            "formula": "1.4D + 1.7L + 0.5Lr",
            "factors": {"D": 1.4, "L": 1.7, "Lr": 0.5, "W": 0.0, "E": 0.0},
            "direction": "gravity",
            "active": True,
            "clause_ref": "Ministerial Reg. B.E. 2566 Clause 7(1) + Roof Live",
        },
        {
            "id": "U3",
            "limit_state": "ULS",
            "method": "Thai Reg. 2566 Clause 7(2) / EIT 1008-38",
            "formula": "1.05D + 1.275L + 1.6W(down)",
            "factors": {"D": 1.05, "L": 1.275, "Lr": 0.0, "W": 1.6, "E": 0.0},
            "direction": "gravity_wind",
            "active": has_wind,
            "clause_ref": "0.75(1.4D + 1.7L) + 1.6W downward",
        },
        {
            "id": "U4",
            "limit_state": "ULS",
            "method": "Thai Reg. 2566 Clause 7(3) / EIT 1008-38",
            "formula": "0.9D + 1.6W(uplift)",
            "factors": {"D": 0.9, "L": 0.0, "Lr": 0.0, "W": -1.6, "E": 0.0},
            "direction": "uplift",
            "active": has_wind,
            "clause_ref": "Wind uplift & tension-to-compression reversal check",
        },
        {
            "id": "U5",
            "limit_state": "ULS",
            "method": "DPT 1301/1302-61 (TIS 1301-2562)",
            "formula": "1.05D + 1.275L + 1.0E" if has_seismic else f"{open_text} (1.05D + 1.275L + 1.0E)",
            "factors": {"D": 1.05, "L": 1.275, "Lr": 0.0, "W": 0.0, "E": 1.0 if has_seismic else 0.0},
            "direction": "lateral_seismic",
            "active": has_seismic,
            "status": "ACTIVE" if has_seismic else open_status,
            "clause_ref": "DPT 1301/1302-61 gravity + seismic",
        },
        {
            "id": "U6",
            "limit_state": "ULS",
            "method": "DPT 1301/1302-61 (TIS 1301-2562)",
            "formula": "0.9D + 1.0E" if has_seismic else f"{open_text} (0.9D + 1.0E)",
            "factors": {"D": 0.9, "L": 0.0, "Lr": 0.0, "W": 0.0, "E": -1.0 if has_seismic else 0.0},
            "direction": "uplift_seismic",
            "active": has_seismic,
            "status": "ACTIVE" if has_seismic else open_status,
            "clause_ref": "DPT 1301/1302-61 minimum gravity + seismic overturning",
        },
    ]

    if has_seismic:
        combinations += [{
            "id": name, "limit_state": "SLS", "method": "DPT 1301/1302-61", "formula": formula,
            "factors": {"D": 1.0, "L": 0.0, "Lr": 0.0, "W": 0.0, "E": 0.7, **factors},
            "direction": "lateral_seismic", "active": True, "status": "ACTIVE",
            "clause_ref": "DPT 1301/1302-61 clause 2.5.2, soil bearing with seismic load",
        } for name, formula, factors in (
            ("E1", "1.0D + 0.7E", {}), ("E2", "1.0D + 0.75L + 0.525E", {"L": 0.75, "E": 0.525}), ("E3", "0.6D + 0.7E", {"D": 0.6}))]

    return {
        "schema": "scaffold.load_combinations_v2/1",
        "method_version": profile["method_version"],
        "standards": [
            "Thai Ministerial Regulation B.E. 2566 (Clauses 6–14)",
            "EIT 1008-38 (Thai RC Building Code)",
            "ACI 318-19 (Concrete Member & Foundation Strength)",
            "DPT 1311-50 (Wind Load Reference)",
            "DPT 1301/1302-61 (Seismic — " + seismic_status + ")",
        ],
        "wind_reference_kn_m2": wind_pressure_kn_m2,
        "wind_source": wind_source,
        "seismic_status": seismic_status,
        "seismic_note": seismic.get("note", ""),
        "combinations": combinations,
    }


def evaluate_member_combinations(
    *,
    combinations_bundle: dict[str, Any],
    dead_kn: float,
    live_kn: float,
    roof_live_kn: float = 0.0,
    wind_down_kn: float = 0.0,
    wind_uplift_kn: float = 0.0,
    seismic_kn: float = 0.0,
    mx_dead_knm: float = 0.0,
    mx_live_knm: float = 0.0,
    mx_wind_knm: float = 0.0,
    my_dead_knm: float = 0.0,
    my_live_knm: float = 0.0,
    my_wind_knm: float = 0.0,
) -> dict[str, Any]:
    """Evaluate all active SLS and ULS combinations while keeping simultaneous (P, Mx, My) paired.

    Sign convention:
      - Positive vertical axial force = downward compression (kN).
      - Negative vertical axial force = net uplift tension (kN) -> flags stress reversal.
    """
    sls_cases: list[dict[str, Any]] = []
    uls_cases: list[dict[str, Any]] = []

    for combo in combinations_bundle["combinations"]:
        if not combo.get("active", True):
            continue
        f = combo["factors"]
        fw = float(f["W"])
        # Keep wind direction aligned with combination intent (downward vs uplift)
        if fw < 0:
            w_vertical = fw * abs(wind_uplift_kn)
        else:
            w_vertical = fw * abs(wind_down_kn)

        p_val = (
            float(f["D"]) * dead_kn
            + float(f["L"]) * live_kn
            + float(f["Lr"]) * roof_live_kn
            + w_vertical
            + float(f["E"]) * seismic_kn
        )
        mx_val = float(f["D"]) * mx_dead_knm + float(f["L"]) * mx_live_knm + abs(fw) * mx_wind_knm
        my_val = float(f["D"]) * my_dead_knm + float(f["L"]) * my_live_knm + abs(fw) * my_wind_knm

        entry = {
            "combo_id": combo["id"],
            "limit_state": combo["limit_state"],
            "formula": combo["formula"],
            "p_kn": p_val,
            "mx_knm": mx_val,
            "my_knm": my_val,
            "is_uplift_reversal": p_val < 0.0,
        }
        if combo["limit_state"] == "SLS":
            sls_cases.append(entry)
        else:
            uls_cases.append(entry)

    governing_sls_compression = max(sls_cases, key=lambda c: c["p_kn"])
    governing_uls_compression = max(uls_cases, key=lambda c: c["p_kn"])
    governing_uls_min = min(uls_cases, key=lambda c: c["p_kn"])

    return {
        "sls_cases": sls_cases,
        "uls_cases": uls_cases,
        "governing_sls": governing_sls_compression,
        "governing_uls": governing_uls_compression,
        "governing_uls_uplift": governing_uls_min,
        "has_uplift_reversal": governing_uls_min["p_kn"] < 0.0,
    }
