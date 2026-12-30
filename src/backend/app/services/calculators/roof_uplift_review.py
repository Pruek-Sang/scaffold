"""Compare the uplift of the canopy edge beam in A7 with the uplift its seat was checked for (REF34).

The beam check spreads the largest rafter reaction along the whole beam. The seat takes the load traced through the
drawn members to the columns. Both are frozen results. This module reports the two values and never picks one, because
the load case and the connection need the decision of an engineer. Forces are kN.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG

STRUCTURE_KEY = "roof_structure_v2"
CASE = "0.9D-1.6Wu"
SEATS = {"canopy_edge_beam": "S8"}  # Role of the beam and the seat code of roof_structure._seats.
SAME_KN = 0.01  # The coarser of the two printed roundings, not an engineering tolerance.


def line_beam_reaction_kn(check: Mapping[str, Any], case: str = CASE) -> float:
    """Reaction at each end of a simple span under its line load and own weight. Negative is uplift. A7 prints it."""
    own = check["plies"] * PURLIN_CATALOG[check["section"]].weight_kg_m * 9.80665e-3
    return float((check["line_load_kn_m"][case] + 0.9 * own) * check["length_mm"] / 2000)


def canopy_uplift_rows(ancillary: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One row for each beam role with a seat. ``agrees`` is None when one of the values is missing."""
    structure = ancillary.get(STRUCTURE_KEY) or {}
    found: dict[str, tuple[float, str]] = {}
    for plane in ancillary.get("roof_planes") or ():
        design = (plane.get("properties") or {}).get("draft_design") or {}
        for check in design.get("checks") or ():
            role = str(check.get("role"))
            if role in SEATS and CASE in (check.get("line_load_kn_m") or {}):
                pull = max(0.0, -line_beam_reaction_kn(check))
                if role not in found or pull > found[role][0]:
                    found[role] = pull, str(plane.get("plane_label") or "")
    seats = {str(seat["code"]): seat for seat in structure.get("seats") or ()}
    rows = []
    for role, (pull, plane_label) in sorted(found.items()):
        seat = seats.get(SEATS[role]) or {}
        value: Any = seat.get("pull_kn")
        known = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        rows.append({"role": role, "plane_label": plane_label, "case": CASE, "beam_pull_kn": round(pull, 3),
                     "seat_code": SEATS[role], "seat_pull_kn": round(float(value), 3) if known else None,
                     "agrees": abs(pull - float(value)) <= SAME_KN if known else None})
    return rows


def uplift_review_items(ancillary: Mapping[str, Any]) -> list[list[str]]:
    """Open items in the columns of the pending table: subject, state and the sheets to change."""
    items = []
    for row in canopy_uplift_rows(ancillary):
        if row["agrees"]:
            continue
        seat = f"{row['seat_pull_kn']:.3f} kN" if row["seat_pull_kn"] is not None else "ไม่มีค่า"
        verdict = "ค่าต่างกัน" if row["agrees"] is False else "เทียบไม่ได้"
        items.append(["แรงยกจุดต่อคานริมโรงรถ",
                      f"{row['plane_label']} คานใน A7 {row['beam_pull_kn']:.3f} kN ต่อปลาย · จุดต่อ {row['seat_code']} {seat} "
                      f"· {verdict} รอวิศวกรเลือกกรณีแรงและจุดต่อ".strip(), "A7, STR-CALC"])
    return items


__all__ = ["canopy_uplift_rows", "line_beam_reaction_kn", "uplift_review_items"]
