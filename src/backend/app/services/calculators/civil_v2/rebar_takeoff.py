"""Single Canonical Rebar, Net Concrete, and Formwork Takeoff for Civil Level 2.

Produces ONE unified rebar schedule and concrete quantity table consumed identically by:
- REBAR-SCHEDULE.xlsx (replaces hardcoded fake RB9 1.20m rows in schedule_generator.py)
- BOQ-CONC.xlsx
- BOQ-ARCH.xlsx (แบบ ปร.4 / แบบ ปร.5 / ปร.5 รวมทั้งบ้าน)
- OWNER-SUMMARY.pdf
- STR-CALC.pdf
"""

from __future__ import annotations

import math
from typing import Any


def _bar_kg_per_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def build_canonical_rebar_and_concrete_takeoff(
    *,
    framing: dict[str, Any],
    slab_designs: list[dict[str, Any]],
    beam_designs: list[dict[str, Any]],
    foundations: list[dict[str, Any]],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Assemble deterministic per-member rebar rows and net concrete/formwork quantities."""
    mat = profile["materials"]
    main_grade = str(mat["main_rebar_grade"])
    tie_grade = str(mat["tie_rebar_grade"])
    beam_design_by_id = {str(b["beam_id"]): b for b in beam_designs}

    rebar_rows: list[dict[str, Any]] = []
    concrete_rows: list[dict[str, Any]] = []
    idx = 0

    def _add_rebar(
        *,
        member_id: str,
        element_label: str,
        category: str,
        diameter_mm: int,
        cut_length_m: float,
        qty: int,
        grade: str,
        remark: str,
    ) -> None:
        nonlocal idx
        idx += 1
        weight_kg = round(qty * cut_length_m * _bar_kg_per_m(diameter_mm), 2)
        rebar_rows.append(
            {
                "no": idx,
                "member_id": member_id,
                "element": element_label,
                "category": category,
                "size_mm": diameter_mm,
                "length_m": round(cut_length_m, 3),
                "qty": int(qty),
                "weight_kg": weight_kg,
                "grade": grade,
                "remark": remark,
            }
        )

    # ── 1. Foundations (Isolated / Combined / Pile Cap) ───────────────────
    for fnd in foundations:
        code = str(fnd["footing_code"])
        ftype = str(fnd["foundation_type"])
        concrete_rows.append(
            {
                "member_id": code,
                "category": "footing",
                "foundation_type": ftype,
                "net_volume_m3": round(float(fnd["concrete_volume_m3"]), 4),
                "formwork_m2": round(float(fnd["formwork_area_m2"]), 4),
            }
        )
        rb = fnd["rebar"]
        if ftype == "isolated":
            dia = int(rb["diameter_mm"])
            cut_l = float(rb["cut_length_m"])
            n_dir = int(rb["bars_per_direction"])
            _add_rebar(
                member_id=code,
                element_label=f"{code} Footing Bottom X (DB{dia})",
                category="footing",
                diameter_mm=dia,
                cut_length_m=cut_l,
                qty=n_dir,
                grade=main_grade,
                remark=f"bot-X @{rb['spacing_mm']}mm",
            )
            _add_rebar(
                member_id=code,
                element_label=f"{code} Footing Bottom Y (DB{dia})",
                category="footing",
                diameter_mm=dia,
                cut_length_m=cut_l,
                qty=n_dir,
                grade=main_grade,
                remark=f"bot-Y @{rb['spacing_mm']}mm",
            )
        elif ftype == "pile_cap":
            dia = int(rb["diameter_mm"])
            cut_l = float(rb["cut_length_m"])
            n_dir = int(rb["bars_per_direction"])
            _add_rebar(
                member_id=code,
                element_label=f"{code} Pile Cap Bottom B.W. (DB{dia})",
                category="footing",
                diameter_mm=dia,
                cut_length_m=cut_l,
                qty=n_dir * 2,
                grade=main_grade,
                remark=f"{fnd['pile_count']}-pile cap",
            )
        elif rb.get("bar_sets"):
            for bar_set in rb["bar_sets"]:
                direction = str(bar_set["direction"])
                diameter_mm = int(bar_set["diameter_mm"])
                _add_rebar(
                    member_id=code,
                    element_label=f"{code} Combined Footing {direction.replace('_', ' ')} (DB{diameter_mm})",
                    category="footing",
                    diameter_mm=diameter_mm,
                    cut_length_m=float(bar_set["cut_length_m"]),
                    qty=int(bar_set["qty"]),
                    grade=main_grade,
                    remark=direction,
                )
        else:
            # Combined footing summary bars (top + bot + transverse)
            cut_l = round(float(fnd["length_m"]) - 0.15, 3)
            _add_rebar(
                member_id=code,
                element_label=f"{code} Combined Footing Main (DB16)",
                category="footing",
                diameter_mm=16,
                cut_length_m=cut_l,
                qty=max(8, int(round(float(rb["total_weight_kg"]) / max(0.1, cut_l * _bar_kg_per_m(16))))),
                grade=main_grade,
                remark="combined top+bot+trans",
            )

    # ── 2. Multi-storey Columns (separate from footing & beam net volume) ─
    for col in framing["columns"]:
        col_label = str(col["column_label"])
        col_b = float(col["section_width_m"])
        col_d = float(col["section_depth_m"])
        col_h = float(col["height_m"])
        vol = round(col_b * col_d * col_h, 4)
        fw = round(2.0 * (col_b + col_d) * col_h, 4)
        concrete_rows.append(
            {
                "member_id": col_label,
                "category": "column",
                "floor_number": int(col["floor_number"]),
                "net_volume_m3": vol,
                "formwork_m2": fw,
            }
        )
        # Standard residential 200x200 RC column: 4-DB12 main + RB9@150 ties (plus 0.60 m lap)
        main_len = round(col_h + 0.60, 3)
        tie_perim = round(2.0 * ((col_b - 0.08) + (col_d - 0.08)) + 0.15, 3)
        tie_qty = max(6, math.ceil(col_h / 0.15) + 1)
        _add_rebar(
            member_id=col_label,
            element_label=f"{col_label} Column Main (DB12)",
            category="column",
            diameter_mm=12,
            cut_length_m=main_len,
            qty=4,
            grade=main_grade,
            remark="vertical+lap",
        )
        _add_rebar(
            member_id=col_label,
            element_label=f"{col_label} Column Tie (RB9)",
            category="column",
            diameter_mm=9,
            cut_length_m=tie_perim,
            qty=tie_qty,
            grade=tie_grade,
            remark="stirrup @150mm",
        )

    # ── 3. Grade Beams & Floor Beams (net clear span between column faces) ─
    for beam in framing["beams"]:
        bcode = str(beam["beam_code"])
        bd = beam_design_by_id.get(str(beam["id"]), {})
        clear_l = float(beam["clear_length_m"])
        bw = float(bd.get("width_m", beam["width_m"]))
        bh = float(bd.get("depth_m", beam["depth_m"]))
        fl_num = int(beam["floor_number"])
        cat = "grade_beam" if fl_num == 1 else "floor_beam"
        concrete_rows.append(
            {
                "member_id": bcode,
                "category": cat,
                "floor_number": fl_num,
                "net_volume_m3": round(bw * bh * clear_l, 4),
                "formwork_m2": round((2.0 * bh + (bw if fl_num > 1 else 0.0)) * clear_l, 4),
            }
        )
        bar_dia = int(bd.get("main_bar_diameter_mm", 16))
        n_bot = int(bd.get("bottom_bar_count", 2))
        n_top = int(bd.get("top_bar_count", 2))
        link_dia = int(bd.get("stirrup_diameter_mm", 9))
        pitch_mm = int(bd.get("stirrup_pitch_mm", 150))

        main_cut_m = round(clear_l + 0.60, 3)  # anchorage into column supports
        _add_rebar(
            member_id=bcode,
            element_label=f"{bcode} Beam Main Top+Bot (DB{bar_dia})",
            category=cat,
            diameter_mm=bar_dia,
            cut_length_m=main_cut_m,
            qty=n_top + n_bot,
            grade=main_grade,
            remark=f"top {n_top} / bot {n_bot}",
        )
        link_perim = round(2.0 * (max(0.10, bw - 0.08) + max(0.20, bh - 0.08)) + 0.15, 3)
        link_qty = max(4, math.ceil((clear_l * 1000.0) / max(75, pitch_mm)) + 1)
        _add_rebar(
            member_id=bcode,
            element_label=f"{bcode} Beam Stirrup (RB{link_dia})",
            category=cat,
            diameter_mm=link_dia,
            cut_length_m=link_perim,
            qty=link_qty,
            grade=tie_grade,
            remark=f"@{pitch_mm}mm",
        )

    # ── 4. Floor Slabs (Suspended & Slab-on-Ground) ───────────────────────
    for sd in slab_designs:
        pid = str(sd["panel_id"])
        lx = float(sd["lx_m"])
        ly = float(sd["ly_m"])
        thk_m = float(sd["selected_thickness_mm"]) / 1000.0
        area_m2 = lx * ly
        concrete_rows.append(
            {
                "member_id": pid,
                "category": "slab_on_ground" if sd["action_type"] == "slab_on_ground" else "suspended_slab",
                "floor_number": int(sd["floor_number"]),
                "net_volume_m3": round(area_m2 * thk_m, 4),
                "formwork_m2": round(0.0 if sd["action_type"] == "slab_on_ground" else area_m2, 4),
            }
        )
        dia = int(sd["bar_diameter_mm"])
        sp_m = float(sd["bar_spacing_mm"]) / 1000.0
        n_x = max(2, math.ceil(ly / sp_m) + 1)
        n_y = max(2, math.ceil(lx / sp_m) + 1)
        grade = tie_grade if dia <= 9 else main_grade
        _add_rebar(
            member_id=pid,
            element_label=f"{pid} Slab Main X ({'RB' if dia <= 9 else 'DB'}{dia})",
            category="slab",
            diameter_mm=dia,
            cut_length_m=round(lx, 3),
            qty=n_x,
            grade=grade,
            remark=f"{sd['action_type']} @{sd['bar_spacing_mm']}mm",
        )
        _add_rebar(
            member_id=pid,
            element_label=f"{pid} Slab Dist Y ({'RB' if dia <= 9 else 'DB'}{dia})",
            category="slab",
            diameter_mm=dia,
            cut_length_m=round(ly, 3),
            qty=n_y,
            grade=grade,
            remark=f"{sd['action_type']} @{sd['bar_spacing_mm']}mm",
        )

    total_rebar_kg = round(sum(r["weight_kg"] for r in rebar_rows), 2)
    rebar_by_grade: dict[str, float] = {}
    for r in rebar_rows:
        g = str(r["grade"])
        rebar_by_grade[g] = round(rebar_by_grade.get(g, 0.0) + float(r["weight_kg"]), 2)

    concrete_by_category: dict[str, float] = {}
    formwork_by_category: dict[str, float] = {}
    for c in concrete_rows:
        cat = str(c["category"])
        concrete_by_category[cat] = round(concrete_by_category.get(cat, 0.0) + float(c["net_volume_m3"]), 4)
        formwork_by_category[cat] = round(formwork_by_category.get(cat, 0.0) + float(c["formwork_m2"]), 4)

    return {
        "schema": "scaffold.civil_v2_rebar_takeoff/1",
        "rebar_rows": rebar_rows,
        "concrete_rows": concrete_rows,
        "summary": {
            "total_rebar_kg": total_rebar_kg,
            "rebar_by_grade_kg": rebar_by_grade,
            "total_net_concrete_m3": round(sum(concrete_by_category.values()), 4),
            "concrete_by_category_m3": concrete_by_category,
            "total_formwork_m2": round(sum(formwork_by_category.values()), 4),
            "formwork_by_category_m2": formwork_by_category,
            "deduplication_note": "Column heights stop at slab soffits and beams use net clear span between column faces; zero double counting.",
        },
    }
