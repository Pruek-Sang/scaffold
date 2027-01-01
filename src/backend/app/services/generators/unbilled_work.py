"""Work measured from the frozen model that no bill row carries, listed so that it is not read as free.

A Run with a frozen rate book prices it in the preliminary budget. Earlier Runs keep it outside.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Polygon

from app.services.calculators.pipe_dimensions import SIZES
from app.services.generators.base import GeneratorInput

VERSION = 1


def _gable_walls(data: GeneratorInput, geometry: dict[str, Any]) -> list[tuple[str, float]]:
    from app.services.generators.floor_plan_pdf_generator import compile_plan_scene

    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    families = {((p.get("properties") or {}).get("solved_geometry") or {}).get("roof_family") for p in planes}
    if not families & {"gable", "mono_pitch"}:
        return []
    scene = compile_plan_scene(data) or {}
    return [(str(w["id"]), Polygon(w["profile_sz_m"]).area) for w in scene.get("gable_walls") or []]


def _short_columns(data: GeneratorInput, geometry: dict[str, Any]) -> list[tuple[str, float]]:
    from app.services.calculators.civil_v2.framing_register import column_lines, has_framing

    bundle = (data.calc_results.get("civil") or {}).get("civil_v2") or {}
    if not has_framing(geometry, bundle):
        return []
    return [(str(line["segments"][0]["column_id"]), line["pedestal_volume_m3"])
            for line in column_lines(geometry, bundle) if line["pedestal_volume_m3"] > 0 and not line.get("pedestal")]


def _piles(data: GeneratorInput) -> list[tuple[str, float]]:
    rows = ((data.calc_results.get("civil") or {}).get("civil_v2") or {}).get("foundations") or []
    return [(str(row["footing_code"]), float(row["pile_count"])) for row in rows if row.get("pile_count")]


def _pile_safe_loads(data: GeneratorInput) -> list[float]:
    rows = ((data.calc_results.get("civil") or {}).get("civil_v2") or {}).get("foundations") or []
    loads = {round(float(row["pile_safe_load_kn"]), 1) for row in rows
             if row.get("pile_count") and row.get("pile_safe_load_kn") is not None}
    return sorted(loads)


def _paid_quantities(data: GeneratorInput, kind: str) -> dict[str, int]:
    """Only positive project prices cover measured work. Never count the source register twice."""
    source = {r.get("quantity_evidence_id"): r for r in (data.calc_results.get("boq") or {}).get("items") or []
              if isinstance(r, dict) and r.get("quantity_evidence_id")}
    paid: dict[str, int] = {}
    for row in getattr(data, "boq_items", None) or []:
        ref = row.get("quantity_evidence_id")
        if not ref:
            continue
        fields = source.get(ref, {})
        unit = str(row.get("unit") or "").strip().lower()
        types = {str(row.get(key) or fields.get(key) or "").lower() for key in ("kind", "section")}
        code = str(row.get("catalog_code") or fields.get("catalog_code") or "").upper()
        if kind == "pile":
            match = unit == "pile" or (unit == "each" and (
                "pile" in types or code.startswith(("CIV-PILE", "STR-PILE", "PILE-"))))
        elif kind == "site_storm":
            match = unit == "m" and (
                "site_storm" in types or "storm_drain" in types or code.startswith(("SAN-STORM", "STORM-PVC", "RD-")))
            if match:
                qty, rate, amount = (float(row.get(key) or 0) for key in ("quantity", "unit_price_thb", "total_price_thb"))
                if all(math.isfinite(v) and v > 0 for v in (qty, rate, amount)):
                    if ref in paid:
                        raise ValueError(f"Duplicate paid {kind} identity {ref}")
                    paid[ref] = qty  # type: ignore[assignment]
                continue
        elif kind == "site_storm_chamber":
            match = unit == "each" and (
                "storm_chamber" in types or "site_storm_chamber" in types or code.startswith("RC-"))
        elif kind == "rain_inlet":
            match = unit == "each" and ("rain_inlet" in types or code.startswith("RI-"))
        else:
            match = unit == "each" and ("junction_box" in types or code == "JBOX-4X4")
        if not match:
            continue
        qty, rate, amount = (float(row.get(key) or 0) for key in ("quantity", "unit_price_thb", "total_price_thb"))
        if not qty.is_integer() or not all(math.isfinite(v) and v > 0 for v in (qty, rate, amount)):
            continue
        if ref in paid:
            raise ValueError(f"Duplicate paid {kind} identity {ref}")
        paid[ref] = int(qty)
    return paid


def _assumed_piles(data: GeneratorInput, safe_load_kn: float) -> bool:
    """The rate is for the pile that the draft assumes. A pile named in the brief has no rate here."""
    rows = ((data.calc_results.get("civil") or {}).get("civil_v2") or {}).get("foundations") or []
    return all(math.isclose(float(row.get("pile_safe_load_kn") or 0), safe_load_kn, abs_tol=.05)
               for row in rows if row.get("pile_count"))


def _roof_flashing(data: GeneratorInput, geometry: dict[str, Any]) -> dict[str, list[tuple[str, float]]]:
    """Ridge/hip caps and valley gutters measured from frozen roof geometry (REF30 #13)."""
    result: dict[str, list[tuple[str, float]]] = {"ridge_cap": [], "valley_gutter": []}
    billed_kinds = {
        str(r.get("kind") or "").strip().lower()
        for r in (*(getattr(data, "boq_items", None) or []), *((data.calc_results.get("boq") or {}).get("items") or []))
        if isinstance(r, dict)
    }
    hip_frame = data.spec_json.get("hip_roof_framing")
    if isinstance(hip_frame, dict) and hip_frame.get("members"):
        for member in hip_frame["members"]:
            role = member.get("role")
            length_m = float(member.get("length_mm") or 0) / 1000.0
            if length_m <= 0:
                continue
            if role in ("ridge", "hip") and "ridge_cap" not in billed_kinds:
                result["ridge_cap"].append((str(member["id"]), length_m))
            elif role == "valley" and "valley_gutter" not in billed_kinds:
                result["valley_gutter"].append((str(member["id"]), length_m))
        return result
    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    for plane in planes:
        solved = (plane.get("properties") or {}).get("solved_geometry") or {}
        plane_id = str(plane.get("id") or plane.get("plane_label") or "roof")
        if "ridge_cap" not in billed_kinds:
            for key in ("ridges", "hips"):
                for idx, seg in enumerate(solved.get(key) or [], 1):
                    if isinstance(seg, (list, tuple)) and len(seg) == 2:
                        length_m = math.dist(seg[0], seg[1]) / 1000.0
                        if length_m > 0:
                            result["ridge_cap"].append((f"{plane_id}:{key}:{idx}", length_m))
        if "valley_gutter" not in billed_kinds:
            for idx, seg in enumerate(solved.get("valleys") or [], 1):
                if isinstance(seg, (list, tuple)) and len(seg) == 2:
                    length_m = math.dist(seg[0], seg[1]) / 1000.0
                    if length_m > 0:
                        result["valley_gutter"].append((f"{plane_id}:valleys:{idx}", length_m))
    return result


def _junction_boxes(data: GeneratorInput) -> list[tuple[str, float]]:
    """Use the exact box marks drawn on E4, independently of luminaire count."""
    from app.services.electrical_route_review import box_ids, routed_circuits

    ids = {mark for circuit in routed_circuits(data.calc_results.get("electrical"))
           for mark in box_ids(circuit).values()}
    return [(mark, 1.0) for mark in sorted(ids)]


def _site_pipes(data: GeneratorInput) -> dict[str, list[dict[str, Any]]]:
    """Drains, pump line and incoming water outside the house, with the inspection chambers."""
    from app.services.sanitary_site_works import drafted_site_works

    register = (data.calc_results.get("sanitary") or {}).get("route_measurements") or {}
    works = drafted_site_works(register) or {"pipes": [], "nodes": []}
    return {
        "site_drain": [p for p in works["pipes"] if p["system"] == "drain"],
        "site_storm": [p for p in works["pipes"] if p.get("system") == "storm"],
        "site_supply": [p for p in works["pipes"] if p["system"] == "supply" and p["material"]],
        # The class of the pipe before the tank is still open.
        "site_incoming": [p for p in works["pipes"] if p["system"] == "supply" and not p["material"]],
        "site_chamber": [n for n in works["nodes"] if n["kind"] == "inspection_chamber"],
        "site_storm_chamber": [n for n in works["nodes"] if n.get("kind") == "storm_chamber"],
    }


def _rain_inlets(geometry: dict[str, Any]) -> list[tuple[str, float]]:
    """The ground pit below each downpipe, once for each pit of the roof draft.

    The roof owns these pits. The RI marks of the site rain lines name the same pits, and a lot without
    a clear line still has them.
    """
    planes = (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []
    pits = {str(point["id"]) for plane in planes
            for point in (((plane.get("properties") or {}).get("drainage_hydraulics") or {}).get("conveyance") or {}).get(
                "receiver_points") or []}
    return [(pit, 1.0) for pit in sorted(pits)]


def _drives(data: GeneratorInput, geometry: dict[str, Any]) -> list[tuple[str, float]]:
    from app.services.calculators.site_setting_out import site_setting_out

    site = data.dxf_composition.site_boundary if data.dxf_composition else None
    # The plan area needs neither the entry steps nor the ground level.
    result = site_setting_out(geometry, [], 0.0, site) if site is not None else None
    return [(d["opening_id"], abs((d["x_mm"][1] - d["x_mm"][0]) * (d["y_mm"][1] - d["y_mm"][0])) / 1e6)
            for d in (result or {}).get("drives", [])]


def _guards(geometry: dict[str, Any], infill: str) -> list[tuple[str, float]]:
    """Guard lengths of the model. The bill has no rate for this post, plate and infill as one set."""
    return [(str(g["id"]), float(g["length_m"])) for g in (geometry.get("ancillary_geometry") or {}).get("guards_v2") or []
            if g["infill"]["kind"] == infill]


def _lintels(geometry: dict[str, Any], field: str) -> list[tuple[str, float]]:
    """Lintels, sill beams and posts of A-24."""
    from app.services.calculators.opening_detail import opening_details

    # A plan sketch without wall and opening heights has no lintel to measure yet.
    if not geometry.get("floors") or any(row.get("height_m") is None for key in ("walls", "openings")
                                         for row in geometry.get(key) or []):
        return []
    return [(r["id"], r["lintel"][field]) for r in opening_details(geometry) if r["lintel"]]


def _roof_structure(data: GeneratorInput, geometry: dict[str, Any]) -> dict[str, list[tuple[str, float]]]:
    """Ring beams, gable frames and the added steel of A7. The purlins and rafters keep their own rows."""
    from app.services.calculators.civil_v2.rebar_takeoff import bar_kg_per_m
    from app.services.calculators.roof_structure import KEY, ring_bars

    structure = (geometry.get("ancillary_geometry") or {}).get(KEY)
    profile = ((data.calc_results.get("civil") or {}).get("civil_v2") or {}).get("profile")
    result: dict[str, list[tuple[str, float]]] = {"concrete": [], "forms": [], "bars": [], "steel": []}
    if not structure or not profile:
        return result
    for ring in structure["ring_beams"]:
        design, key = ring["design"], str(ring["beam_id"] or ring["code"])
        width, depth, clear = (float(v) / 1000 for v in (design["width_mm"], design["depth_mm"], ring["clear_mm"]))
        bars = ring_bars(ring, profile["materials"])
        result["concrete"].append((key, width * depth * clear))
        result["forms"].append((key, (width + 2 * depth) * clear))
        result["bars"].append((key, bars["main_m"] * bars["main_count"] * bar_kg_per_m(design["bar_mm"])
                               + bars["link_m"] * bars["link_count"] * bar_kg_per_m(design["link_mm"])))
    for gable in structure["gables"]:
        key = f"gable:{gable['ring']}"
        result["concrete"].append((key, float(gable["concrete_m3"])))
        result["bars"].append((key, float(gable["steel_kg"])))
    if structure["steel_kg"]:
        result["steel"].append((KEY, float(structure["steel_kg"])))
    return result


def _entry_parts(data: GeneratorInput, geometry: dict[str, Any]) -> dict[str, list[tuple[str, float]]]:
    """Entry slab, steps, posts and roof slab in m3, and the timber look boards in m2, as the 3D model draws them."""
    from app.services.generators.floor_plan_pdf_generator import compile_plan_scene

    found: dict[str, list[tuple[str, float]]] = {"porch": [], "cladding": []}
    if not any(o.get("opening_subtype") == "entry_single_swing" for o in geometry.get("openings") or []):
        return found
    for part in (compile_plan_scene(data) or {}).get("entry_porch") or []:
        width, depth, height = (float(part[key]) for key in ("width_m", "depth_m", "height_m"))
        if part["style_key"] == "door_leaf":
            found["cladding"].append((str(part["id"]), max(width, depth) * height))
        elif part["style_key"] in {"concrete", "stair", "wall_ext", "col_plastered"}:
            found["porch"].append((str(part["id"]), width * depth * height))
    return found


def _terrace_seal(geometry: dict[str, Any]) -> list[tuple[str, float]]:
    """Open decks with the turn-up at their curbs, as the terrace sheet measures them."""
    from app.services.calculators.terrace_deck import EDGE, terrace_decks

    if not any(o.get("opening_subtype") == EDGE for o in geometry.get("openings") or []):
        return []
    return [(str(deck["room_id"]), float(deck["draft"]["waterproof_m2"] if deck["draft"] else deck["clear_m2"]))
            for deck in terrace_decks(geometry)]


# Rows that joined the list on 25 and 26 December 2026, before measured work had a rate book.
_ADDED_WITHOUT_RATES = frozenset({"unbilled.lintel", "unbilled.pile"})


def _absent_when_issued(data: GeneratorInput) -> frozenset[str]:
    """Rows the saved budget of this Run was issued without.

    They were never in its total. Adding one on replay would refuse every workbook of the Run.
    """
    issued = (data.spec_json.get("boq_budget") or {}).get("scope_resolution")
    if not issued or data.spec_json.get("unbilled_price_reference"):
        return frozenset()
    return _ADDED_WITHOUT_RATES - {row["ref"] for row in issued}


def unbilled_work(data: GeneratorInput) -> list[dict[str, Any]]:
    geometry = data.spec_json.get("architecture_geometry")
    if not isinstance(geometry, dict):
        return []
    rows: list[dict[str, Any]] = []
    book: dict[str, Any] = data.spec_json.get("unbilled_price_reference") or {}
    roof = _roof_structure(data, geometry)
    site = _site_pipes(data) if book else {}
    # A Run that froze the first rate book keeps the list it was issued with.
    current = "unbilled.porch" in book.get("regional", {})
    auto_comparable = bool(book.get("auto_comparable"))
    entry = _entry_parts(data, geometry) if current else {"porch": [], "cladding": []}
    flashing = _roof_flashing(data, geometry) if auto_comparable else {"ridge_cap": [], "valley_gutter": []}
    jboxes = _junction_boxes(data) if auto_comparable else []
    billed = {
        kind: _paid_quantities(data, kind)
        for kind in ("pile", "junction_box", "site_storm", "site_storm_chamber", "rain_inlet")
    } if auto_comparable else {}
    pile_loads = _pile_safe_loads(data) if auto_comparable else []
    lengths = {key: [(str(p["id"]), float(p.get("length_m", 1))) for p in found] for key, found in site.items()}
    # Editions 1-2 exclude non-default sizes/loads; edition 3 (auto_comparable) prices every payable item automatically.
    unmatched: set[str] = set()
    if book and not auto_comparable:
        # These editions have no rate for a rain drain, so its measured length stays listed and waits for one.
        unmatched = {"unbilled.site_storm", "unbilled.site_storm_chamber"} | {
            ref for ref, (material, dn, _code) in book["site_pipes"].items()
            if any((p["material"], p["diameter_mm"]) != (material, dn) for p in site[ref.removeprefix("unbilled.")])}
        if not _assumed_piles(data, book["pile"]["safe_load_kn"]):
            unmatched.add("unbilled.pile")
    if auto_comparable:
        # A comparable rate still needs the same material, and the same plan size for a chamber.
        known = {material for material, _dn in SIZES}
        unmatched = {f"unbilled.{key}" for key in ("site_drain", "site_storm", "site_supply")
                     if any(p["material"] not in known for p in site[key])}
        # The checked sources sell covered inspection boxes. None names an open 300 x 300 mm inlet with a grate.
        unmatched.add("unbilled.rain_inlet")
        side = book["rates"]["unbilled.site_storm_chamber"]["side_m"]
        if any(n.get("side_m") != side for n in site["site_storm_chamber"]):
            unmatched.add("unbilled.site_storm_chamber")
    absent = _absent_when_issued(data)
    for ref, name, unit, parts, missing in (
        ("unbilled.gable_wall", "ผนังปิดจั่วเหนือหัวผนัง", "m2", _gable_walls(data, geometry), "ชนิดและความหนาผนัง"),
        ("unbilled.short_column", "คอนกรีตตอม่อเหนือฐานราก", "m3", _short_columns(data, geometry),
         "ขนาด เหล็กเสริม และระดับฐานจากวิศวกร"),
        ("unbilled.pile", "เสาเข็ม", "pile", _piles(data),
         "ความยาวและกำลังเสาเข็มจากผลสำรวจดิน"),
        ("unbilled.lintel", "คอนกรีตทับหลังและเสาเอ็นรอบช่องเปิด", "m3", _lintels(geometry, "concrete_m3"),
         "วิศวกรยืนยันหน้าตัดและเหล็กใน A-24"),
        ("unbilled.lintel_bars", "เหล็กเสริมทับหลังและเสาเอ็นรอบช่องเปิด", "kg",
         _lintels(geometry, "steel_kg") if book else [], "วิศวกรยืนยันเหล็กเสริมใน A-24"),
        ("unbilled.ring_concrete", "คอนกรีตคานรัดหัวเสา RB และโครงผนังจั่ว", "m3", roof["concrete"],
         "วิศวกรยืนยันหน้าตัดและเหล็กใน A7"),
        ("unbilled.ring_forms", "แบบหล่อคานรัดหัวเสา RB", "m2", roof["forms"], "วิศวกรยืนยันหน้าตัดใน A7"),
        ("unbilled.ring_bars", "เหล็กเสริมคานรัดหัวเสา RB และโครงผนังจั่ว", "kg", roof["bars"],
         "วิศวกรยืนยันเหล็กเสริมใน A7"),
        ("unbilled.roof_steel", "คานขื่อ เสาตั้ง แผ่นเหล็ก และค้ำยันรับหลังคา", "kg", roof["steel"],
         "วิศวกรยืนยันหน้าตัดและจุดต่อใน A7"),
        ("unbilled.roof_ridge_cap", "ครอบสันและครอบตะเข้สันหลังคา", "m", flashing["ridge_cap"],
         "รุ่นครอบหลังคาและรายละเอียดติดตั้ง"),
        ("unbilled.roof_valley_gutter", "รางตะเข้หลังคา", "m", flashing["valley_gutter"],
         "รุ่นรางตะเข้และรายละเอียดติดตั้ง"),
        ("unbilled.junction_box", "บ็อกซ์พักสายและต่อแยกสายไฟฟ้า", "each", jboxes,
         "ชนิดบ็อกซ์และตำแหน่งติดตั้งจริง"),
        ("unbilled.guard_bars", "ราวกันตกและราวบันไดสเตนเลสแบบซี่ตั้ง", "m", _guards(geometry, "bars"),
         "ราคาชุดราวพร้อมเสา แผ่นฐาน และสมอ ราคากลางที่มีเป็นราวเดี่ยว"),
        ("unbilled.guard_glass", "ราวกันตกกระจกลามิเนตพร้อมเสาสเตนเลส", "m", _guards(geometry, "glass"),
         "ราคาชุดราวพร้อมกระจก แผ่นฐาน และสมอ"),
        ("unbilled.drive", "ทางรถจากแนวเขตถึงหน้าโรงรถ", "m2", _drives(data, geometry), "ชนิดผิว ความหนา และระดับดินจริง"),
        ("unbilled.site_drain", "ท่อระบายน้ำทิ้งนอกบ้าน", "m", lengths.get("site_drain", []), "จุดรับน้ำสาธารณะและระดับดินจริง"),
        ("unbilled.site_storm", "ท่อระบายน้ำฝนนอกบ้าน PVC DN100", "m",
         lengths.get("site_storm", []), "จุดรับน้ำฝนสาธารณะและระดับดินจริง"),
        ("unbilled.site_supply", "ท่อน้ำดีจากถังและปั๊มถึงบ้าน", "m", lengths.get("site_supply", []), "รุ่นถังและปั๊ม"),
        ("unbilled.site_incoming", "ท่อประปาจากจุดต่อถึงถังน้ำ", "m", lengths.get("site_incoming", []),
         "วัสดุและชั้นท่อ"),
        ("unbilled.site_chamber", "บ่อตรวจท่อระบายน้ำ", "each", lengths.get("site_chamber", []), "ระดับฝาบ่อจากการสำรวจ"),
        ("unbilled.site_storm_chamber", "บ่อพักท่อระบายน้ำฝนนอกบ้าน", "each",
         lengths.get("site_storm_chamber", []), "ระดับฝาบ่อและจุดปล่อยน้ำฝน"),
        ("unbilled.rain_inlet", "บ่อรับน้ำฝนใต้ท่อลง", "each", _rain_inlets(geometry) if auto_comparable else [],
         "ราคาบ่อรับน้ำ 30x30 ซม. พร้อมตะแกรง และความลึกจริง"),
        ("unbilled.porch", "คอนกรีตฐาน ขั้น เสา และหลังคาทางเข้า", "m3", entry["porch"], "วิศวกรออกแบบหน้าตัดและเหล็ก"),
        ("unbilled.cladding", "ไม้เทียมตกแต่งผนังทางเข้า", "m2", entry["cladding"], "เลือกวัสดุและโครงคร่าว"),
        ("unbilled.terrace_seal", "กันซึมพื้นระเบียงเปิดโล่งพร้อมพับขอบ", "m2", _terrace_seal(geometry) if current else [],
         "เลือกระบบกันซึม"),
    ):
        quantity = round(math.fsum(value for _identity, value in parts), 3)
        if quantity > 0 and ref not in absent:
            payments = billed.get(ref.removeprefix("unbilled."), {})
            paid = sum(payments.values())
            if paid >= quantity:
                rows.append(dict(
                    ref=ref, name=name, quantity=quantity, unit=unit, amount=None,
                    status="INCLUDED",
                    reason=f"รวมในรายการโครงการแล้ว ({', '.join(sorted(payments))}) ไม่นับซ้ำ",
                    source_ids=sorted(identity for identity, _value in parts)))
                continue
            if paid:
                quantity -= paid
            priced = bool(book) and ref not in unmatched
            extra_note = ""
            if ref == "unbilled.pile" and auto_comparable and pile_loads and not _assumed_piles(data, book["pile"]["safe_load_kn"]):
                loads_text = ", ".join(f"{val:g}" for val in pile_loads)
                extra_note = f" (กำลังแบบ {loads_text} kN/ต้น เทียบราคาสมมติ {book['pile']['safe_load_kn']:g} kN/ต้น)"
            rows.append(dict(
                ref=ref, name=name, quantity=quantity, unit=unit, amount=None,
                status="UNPRICED" if priced else "EXCLUDED",
                reason=(f"วัดจากแบบ {len(parts)} จุด " + ("ตั้งราคากลางในงบแล้ว" if priced else "ยังไม่รวมในงบ")
                        + extra_note + (f" หักที่มีราคาแล้ว {paid} ตามทะเบียนโครงการ" if paid else "")
                        + ("" if auto_comparable and priced else f" รอ{missing}")),
                **({"project_billed_count": paid} if paid else {}),
                source_ids=sorted(identity for identity, _value in parts)))
    return rows
