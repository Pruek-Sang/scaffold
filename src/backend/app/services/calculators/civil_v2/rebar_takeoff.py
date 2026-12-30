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

from .rc_detailing import confined_hook_mm, edge_hook_cover_mm, hook_development_mm, hook_extension_m, tension_lap_mm


# Allowances of Runs frozen before the bar lengths were designed. New rows carry their own lengths.
BEAM_ANCHORAGE_ALLOWANCE_M = 0.60
COLUMN_LAP_ALLOWANCE_M = 0.60


def _bars_across(distance_mm: float, pitch_mm: float) -> int:
    return max(2, math.ceil(distance_mm / pitch_mm - 1e-9) + 1)


def rc_detail_pages(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    """One projection for C4 and CAD. Never modify the historical design or quantities."""
    from .rc_slab_and_beam import rc_section_data

    if not bundle or not (bundle.get("beam_designs") or bundle.get("slab_designs")):
        return []
    covers = bundle["profile"]["covers_mm"]
    register: dict[str, list[dict[str, Any]]] = {}
    for item in bundle["rebar_takeoff"]["rebar_rows"]:
        if item["category"] in {"grade_beam", "floor_beam", "slab"}:
            register.setdefault(item["member_id"], []).append(item)
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()
    for kind, prefix in (("beam", "S-08"), ("slab", "S-16")):
        rows = bundle.get(kind + "_designs", [])
        if len(rows) != bundle["framing"][kind + ("_panel_count" if kind == "slab" else "_count")]:
            raise ValueError(f"Incomplete Civil V2 {kind} inventory")
        cards: list[dict[str, Any]] = []
        for row in rows:
            card = rc_section_data(row, covers)
            code = card["code"]
            if code in seen:
                raise ValueError(f"Duplicate Civil V2 member {code}")
            seen.add(code)
            stock = sorted(register.pop(code, []), key=lambda r: r["no"])
            if card["passed"]:
                detail = card["detail"]
                if len(stock) != 2 + int(kind == "beam" and bool(detail)):
                    raise ValueError(f"Missing or ambiguous rebar sets for {code}")
                first, second = stock[:2]
                beam = kind == "beam"
                expected = ("grade_beam" if card["floor"] == 1 else "floor_beam") if beam else "slab"
                if (any(r["category"] != expected or type(r["qty"]) is not int or r["qty"] <= 0
                        or not math.isfinite(r["length_m"]) or r["length_m"] <= 0 for r in stock)
                        or first["size_mm"] != card["dia"]
                        or second["size_mm"] != (card["link"] if beam else card["dia"])
                        or (beam and second["remark"] != card["links"])):
                    raise ValueError(f"Inconsistent Civil V2 rebar for {code}")
                if beam:
                    if (first["qty"] != card["top"] + card["bot"]
                            or first["remark"] != f"top {card['top']} / bot {card['bot']}"
                            or abs((first["length_m"] - first.get("extension_m", BEAM_ANCHORAGE_ALLOWANCE_M)) * 1000
                                   - card["span"]) > 0.6
                            or second["qty"] != len(card["stations"])):
                        raise ValueError(f"Inconsistent beam schedule for {code}")
                    if detail:
                        extra = stock[2]
                        if (extra["size_mm"] != card["dia"] or extra["qty"] != 2 * detail["top_extra_per_end"]
                                or extra["remark"] != f"both ends {detail['cutoff']}"
                                or abs(extra["length_m"] * 1000 - detail["cut_mm"][0]) > 0.001):
                            raise ValueError(f"Inconsistent beam extras for {code}")
                    card.update(link_count=second["qty"], cut=first["length_m"] * 1000)
                    if first.get("ends"):
                        card["ends"] = first["ends"]
                else:
                    layers = 1 if card["ground"] else 2
                    revised = bundle["rebar_takeoff"].get("slab_layer_basis") == "design_faces/1"
                    for axis, entry in zip(("x", "y"), stock, strict=True):
                        transverse = card["y" if axis == "x" else "x"]
                        # Historical stock counted one set using the metre-based
                        # expression (including its floating-point ceil behaviour).
                        qty = (_bars_across(transverse, card["pitch"]) * layers if revised
                               else max(2, math.ceil((transverse / 1000) / (card["pitch"] / 1000)) + 1))
                        idx = 0 if axis == "x" else 1
                        cut_mm = detail["cut_mm"][idx] if detail else card[axis] + 1000 * entry.get("extension_m", 0.0)
                        bend = f" bend {detail['bend_per_end_mm'][idx]}mm/end" if detail else ""
                        note = f"{card['action']} @{card['pitch']}mm" + (f" x{layers}" if revised else "") + bend
                        if (f" {axis.upper()} (" not in entry["element"]
                                or entry["qty"] != qty
                                or note != entry["remark"]
                                or abs(entry["length_m"] * 1000 - cut_mm) > 0.6):
                            raise ValueError(f"Inconsistent slab schedule for {code}")
                    card.update(nx=first["qty"], ny=second["qty"], sets=layers if revised else 1)
                card["marks"] = [r["no"] for r in stock]
            cards.append(card)
        for i in range(0, len(cards), 3):
            pages.append({"id": f"{prefix}-{i // 3 + 1:02d}", "kind": kind, "cards": cards[i:i + 3]})
    if set(register) - seen:
        raise ValueError("Unexpected Civil V2 rebar set")
    return pages


def bar_kg_per_m(dia_mm: int) -> float:
    return (dia_mm ** 2) / 162.0


def build_canonical_rebar_and_concrete_takeoff(
    *,
    framing: dict[str, Any],
    slab_designs: list[dict[str, Any]],
    beam_designs: list[dict[str, Any]],
    foundations: list[dict[str, Any]],
    profile: dict[str, Any],
    column_designs: list[dict[str, Any]] | None = None,
    panel_areas: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """Assemble deterministic per-member rebar rows and net concrete/formwork quantities."""
    mat = profile["materials"]
    main_grade = str(mat["main_rebar_grade"])
    tie_grade = str(mat["tie_rebar_grade"])
    beam_design_by_id = {str(b["beam_id"]): b for b in beam_designs}
    column_design_by_id = {str(row["column_id"]): row for row in column_designs or []}
    covers = profile["covers_mm"]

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
        **detailing: Any,
    ) -> None:
        nonlocal idx
        idx += 1
        weight_kg = round(qty * cut_length_m * bar_kg_per_m(diameter_mm), 2)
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
                **detailing,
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
        elif ftype == "pile_cap" and rb.get("bar_sets"):
            sets = {(int(row["qty"]), float(row["cut_length_m"])) for row in rb["bar_sets"]}
            both_ways = len(sets) == 1
            for bar_set in rb["bar_sets"][:1] if both_ways else rb["bar_sets"]:
                dia, direction = int(bar_set["diameter_mm"]), "B.W." if both_ways else str(bar_set["direction"])
                _add_rebar(
                    member_id=code,
                    element_label=f"{code} Pile Cap Bottom {direction} (DB{dia})",
                    category="footing",
                    diameter_mm=dia,
                    cut_length_m=float(bar_set["cut_length_m"]),
                    qty=int(bar_set["qty"]) * (2 if both_ways else 1),
                    grade=main_grade,
                    remark=f"{fnd['pile_count']}-pile cap",
                )
        elif ftype == "pile_cap":  # A frozen Run from before the two directions were separate.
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
                qty=max(8, int(round(float(rb["total_weight_kg"]) / max(0.1, cut_l * bar_kg_per_m(16))))),
                grade=main_grade,
                remark="combined top+bot+trans",
            )

    # ── 1b. Pedestals between the pads and the ground slab, with the starter bars of the columns ──
    for fnd in foundations:
        for post in fnd.get("pedestals") or ():
            code, side, rise = str(post["pedestal_code"]), float(post["side_m"]), float(post["height_m"])
            concrete_rows.append({
                "member_id": code, "category": "pedestal", "footing_code": str(fnd["footing_code"]),
                "net_volume_m3": round(side * side * rise, 4), "formwork_m2": round(4 * side * rise, 4),
            })
            dia, tie_dia = int(post["bar_diameter_mm"]), int(post["tie_diameter_mm"])
            _add_rebar(
                member_id=code, element_label=f"{code} Pedestal Starter (DB{dia})", category="pedestal",
                diameter_mm=dia, cut_length_m=float(post["cut_length_m"]), qty=int(post["bar_count"]), grade=main_grade,
                remark=f"starter lap {post['lap_m']:.2f}m, hook in {fnd['footing_code']}", lap_m=post["lap_m"],
                embedment_m=round(post["embedment_mm"] / 1000, 3), shape="L",
            )
            cage = side - 2 * float(covers["beam_column"]) / 1000
            _add_rebar(
                member_id=code, element_label=f"{code} Pedestal Tie (RB{tie_dia})", category="pedestal",
                diameter_mm=tie_dia, cut_length_m=round(4 * cage + 0.15, 3),
                qty=max(3, math.ceil(rise * 1000 / post["tie_spacing_mm"] - 1e-9) + 1) + 2, grade=tie_grade,
                remark=f"stirrup @{post['tie_spacing_mm']}mm",
            )

    # ── 2. Multi-storey Columns (separate from footing & beam net volume) ─
    storeys_by_stack: dict[str, list[dict[str, Any]]] = {}
    for col in framing["columns"]:
        storeys_by_stack.setdefault(str(col["stack_id"]), []).append(col)
    top_cover = float(covers["beam_column"]) / 1000

    def _is_stub(column: dict[str, Any] | None) -> bool:
        return bool(((column or {}).get("properties") or {}).get("terrace_curb_stub"))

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
        design = column_design_by_id.get(str(col["id"]), {})
        bar_dia, bar_count = int(design.get("bar_diameter_mm", 12)), int(design.get("bar_count", 4))
        tie_dia, tie_pitch = int(design.get("tie_diameter_mm", 9)), int(design.get("tie_spacing_mm", 150))
        above = min((c for c in storeys_by_stack[str(col["stack_id"])] if c["floor_number"] > col["floor_number"]),
                    key=lambda c: int(c["floor_number"]), default=None)
        # Bars rise from the splice above each floor. A curb stub hangs its bars one splice below instead.
        splice = tension_lap_mm(bar_dia, mat) / 1000
        lap = splice if _is_stub(col) or (above is not None and not _is_stub(above)) else 0.0
        extension = round(lap - (top_cover if above is None or _is_stub(above) else 0.0), 3)
        tie_perim = round(2.0 * ((col_b - 0.08) + (col_d - 0.08)) + 0.15, 3)
        tie_qty = max(6, math.ceil(col_h * 1000 / tie_pitch - 1e-9) + 1)
        _add_rebar(
            member_id=col_label,
            element_label=f"{col_label} Column Main (DB{bar_dia})",
            category="column",
            diameter_mm=bar_dia,
            cut_length_m=round(col_h + extension, 3),
            qty=bar_count,
            grade=main_grade,
            remark=f"vertical+lap {lap:.2f}m" if lap else "vertical, top cover",
            lap_m=lap,
            extension_m=extension,
        )
        _add_rebar(
            member_id=col_label,
            element_label=f"{col_label} Column Tie (RB{tie_dia})",
            category="column",
            diameter_mm=tie_dia,
            cut_length_m=tie_perim,
            qty=tie_qty,
            grade=tie_grade,
            remark=f"stirrup @{tie_pitch}mm",
        )

    side_by_storey = {(str(c["stack_id"]), int(c["floor_number"])): (float(c["section_width_m"]), float(c["section_depth_m"]))
                      for c in framing["columns"]}
    ground_number = min(int(c["floor_number"]) for c in framing["columns"])

    hook_rule = "edge_hook_rule" in profile["framing_policy"]

    def _beam_ends(beam: dict[str, Any], dia: int, cover_mm: float, per_face: int) -> list[dict[str, Any]]:
        """Bars run half a splice past the centre of an inner support, or hook at the far face of an outer one."""
        ends = []
        number = int(beam["floor_number"])
        for stack in beam["support_stack_ids"]:
            width = side_by_storey[str(stack), max(ground_number, number - 1)][beam["axis"] == "Y"] if stack else float(beam["width_m"])
            inner = stack is not None and any(other is not beam and other["axis"] == beam["axis"] and stack in other["support_stack_ids"]
                        for other in framing["beams"] if int(other["floor_number"]) == number)
            lap = tension_lap_mm(dia, mat) / 1000
            if hook_rule and stack is not None:
                cover_mm = edge_hook_cover_mm(dia, covers, number == ground_number)
            embed = width / 2 + lap / 2 if inner else width - cover_mm / 1000 - 0.009
            end = {"kind": "lap" if inner else "hook", "embedment_m": round(embed, 3),
                   "added_m": round(embed + (0.0 if inner else hook_extension_m(dia)), 3)}
            if hook_rule and not inner:
                # Only a column has ties around the joint. A hook in a crossing beam keeps the longer length.
                rows_behind = math.ceil(per_face / 2) - 1
                end.update(inner_row_mm=round(1000 * embed - rows_behind * (dia + max(25, dia))),
                           required_mm=confined_hook_mm(dia, mat) if stack is not None else hook_development_mm(dia, mat),
                           confined_by_ties=stack is not None)
            ends.append(end)
        return ends

    # ── 2b. Stair flights, landings and landing posts ─────────────────────
    for frame in framing.get("stair_frames") or ():
        for strip in frame["designs"]:
            code = str(strip["code"])
            concrete_rows.append({"member_id": code, "category": "stair", "floor_number": int(frame["bottom_floor"]),
                                  "net_volume_m3": strip["concrete_m3"], "formwork_m2": strip["formwork_m2"]})
            for key, name, pitch in (("main", "Main", strip["bar_spacing_mm"]),
                                     ("distribution", "Distribution", strip["distribution_spacing_mm"])):
                _add_rebar(
                    member_id=code, element_label=f"{code} Stair {name} (DB{strip['bar_diameter_mm']})", category="stair",
                    diameter_mm=int(strip["bar_diameter_mm"]), cut_length_m=float(strip[key]["length_m"]),
                    qty=int(strip[key]["qty"]), grade=main_grade, remark=f"both faces @{pitch}mm",
                )
        landing = next((b for b in framing["beams"] if b["id"] == frame.get("landing_beam_id")), None)
        for post in frame["posts"]:
            side, rise = float(post["side_m"]), post["z_top_m"] - post["z_bottom_m"]
            clear_rise = rise - (float(landing["depth_m"]) if landing else 0.0)
            concrete_rows.append({"member_id": post["code"], "category": "stair", "floor_number": int(frame["bottom_floor"]),
                                  "net_volume_m3": round(side * side * clear_rise, 4), "formwork_m2": round(4 * side * clear_rise, 4)})
            _add_rebar(
                member_id=post["code"], element_label=f"{post['code']} Landing Post Main (DB12)", category="stair", diameter_mm=12,
                cut_length_m=round(rise + 2 * hook_extension_m(12) + 0.30, 3), qty=4, grade=main_grade,
                remark=f"hooked in {post['host_beam_code']}",
            )
            _add_rebar(
                member_id=post["code"], element_label=f"{post['code']} Landing Post Tie (RB9)", category="stair", diameter_mm=9,
                cut_length_m=round(4 * (side - 0.08) + 0.15, 3), qty=max(3, math.ceil(clear_rise / 0.15 - 1e-9) + 1), grade=tie_grade,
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

        beam_cover = float(covers["grade_beam_formed" if fl_num == ground_number else "beam_column"])
        ends = _beam_ends(beam, bar_dia, beam_cover, max(n_bot, n_top))
        extension = round(sum(end["added_m"] for end in ends), 3)
        _add_rebar(
            member_id=bcode,
            element_label=f"{bcode} Beam Main Top+Bot (DB{bar_dia})",
            category=cat,
            diameter_mm=bar_dia,
            cut_length_m=round(clear_l + extension, 3),
            qty=n_top + n_bot,
            grade=main_grade,
            remark=f"top {n_top} / bot {n_bot}",
            extension_m=extension,
            ends=ends,
        )
        sides = 2 * beam_cover / 1000
        link_perim = round(2.0 * (max(0.10, bw - sides) + max(0.20, bh - sides)) + 0.15, 3)
        from .rc_slab_and_beam import link_layout
        stations, link_note = link_layout(bd if bd.get("passed") else {
            "clear_span_m": clear_l, "stirrup_pitch_mm": pitch_mm,
        })
        link_qty = len(stations)
        _add_rebar(
            member_id=bcode,
            element_label=f"{bcode} Beam Stirrup (RB{link_dia})",
            category=cat,
            diameter_mm=link_dia,
            cut_length_m=link_perim,
            qty=link_qty,
            grade=tie_grade,
            remark=link_note,
        )

        if detail := bd.get("detail"):
            _add_rebar(
                member_id=bcode, element_label=f"{bcode} Beam Top Extra (DB{bar_dia})", category=cat,
                diameter_mm=bar_dia, cut_length_m=detail["cut_mm"][0] / 1000,
                qty=2 * detail["top_extra_per_end"], grade=main_grade, remark=f"both ends {detail['cutoff']}",
            )

    # ── 4. Floor Slabs (Suspended & Slab-on-Ground) ───────────────────────
    for sd in slab_designs:
        pid = str(sd["panel_id"])
        lx = float(sd["lx_m"])
        ly = float(sd["ly_m"])
        thk_m = float(sd["selected_thickness_mm"]) / 1000.0
        ground_slab = sd["action_type"] == "slab_on_ground"
        # Openings are not slab. The part inside a floor beam or a column is billed with that member.
        net_m2, shared_m2 = (panel_areas or {}).get(pid, (lx * ly, 0.0))
        area_m2 = net_m2 - shared_m2
        concrete_rows.append(
            {
                "member_id": pid,
                "category": "slab_on_ground" if sd["action_type"] == "slab_on_ground" else "suspended_slab",
                "floor_number": int(sd["floor_number"]),
                "net_volume_m3": round(area_m2 * thk_m, 4),
                "formwork_m2": round(0.0 if ground_slab else area_m2, 4),
                "shared_m3": round(shared_m2 * thk_m, 4),
            }
        )
        dia = int(sd["bar_diameter_mm"])
        faces = 1 if sd["action_type"] == "slab_on_ground" else 2
        pitch = float(sd["bar_spacing_mm"])
        n_x = _bars_across(ly * 1000, pitch) * faces
        n_y = _bars_across(lx * 1000, pitch) * faces
        grade = tie_grade if dia <= 9 else main_grade
        detail = sd.get("detail")
        # Both faces continue half a splice into the next panel, or hook 150 mm inside the outer beam.
        extension = 0.0 if ground_slab else round(
            2 * max(tension_lap_mm(dia, mat) / 2000, 0.15 + hook_extension_m(dia)), 3)
        lengths = [round(lx + extension, 3), round(ly + extension, 3)]
        notes = [f"{sd['action_type']} @{sd['bar_spacing_mm']}mm x{faces}"] * 2
        if detail:
            lengths = [mm / 1000 for mm in detail["cut_mm"]]
            for i, bend in enumerate(detail["bend_per_end_mm"]):
                notes[i] += f" bend {bend}mm/end"
        _add_rebar(
            member_id=pid,
            element_label=f"{pid} Slab Main X ({'RB' if dia <= 9 else 'DB'}{dia})",
            category="slab",
            diameter_mm=dia,
            cut_length_m=lengths[0],
            qty=n_x,
            grade=grade,
            remark=notes[0],
            **({"extension_m": extension} if extension and not detail else {}),
        )
        _add_rebar(
            member_id=pid,
            element_label=f"{pid} Slab Dist Y ({'RB' if dia <= 9 else 'DB'}{dia})",
            category="slab",
            diameter_mm=dia,
            cut_length_m=lengths[1],
            qty=n_y,
            grade=grade,
            remark=notes[1],
            **({"extension_m": extension} if extension and not detail else {}),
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
        "slab_layer_basis": "design_faces/1",
        "bar_length_basis": "aci318-19/1",
        "shared_concrete_deducted": bool(panel_areas),
        "rebar_rows": rebar_rows,
        "concrete_rows": concrete_rows,
        "summary": {
            "total_rebar_kg": total_rebar_kg,
            "rebar_by_grade_kg": rebar_by_grade,
            "total_net_concrete_m3": round(sum(concrete_by_category.values()), 4),
            "concrete_by_category_m3": concrete_by_category,
            "total_formwork_m2": round(sum(formwork_by_category.values()), 4),
            "formwork_by_category_m2": formwork_by_category,
            "deduplication_note": (
                "Beams use the net clear span between column faces. Suspended slabs leave out openings and the "
                "part inside floor beams and columns. Pedestals run from the pad to the ground slab."
            ),
        },
    }
