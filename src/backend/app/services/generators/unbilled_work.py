"""Work measured from the frozen model that no bill row carries, listed so that it is not read as free.

A Run with a frozen rate book prices it in the preliminary budget. Earlier Runs keep it outside.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Polygon

from app.services.generators.base import GeneratorInput
from app.services.generators.estimate_scope import replays_early_budget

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


def _assumed_piles(data: GeneratorInput, safe_load_kn: float) -> bool:
    """The rate is for the pile that the draft assumes. A pile named in the brief has no rate here."""
    rows = ((data.calc_results.get("civil") or {}).get("civil_v2") or {}).get("foundations") or []
    return all(math.isclose(float(row.get("pile_safe_load_kn") or 0), safe_load_kn, abs_tol=.05)
               for row in rows if row.get("pile_count"))


def _site_pipes(data: GeneratorInput) -> dict[str, list[dict[str, Any]]]:
    """Drains, pump line and incoming water outside the house, with the inspection chambers."""
    from app.services.sanitary_site_works import drafted_site_works

    register = (data.calc_results.get("sanitary") or {}).get("route_measurements") or {}
    works = drafted_site_works(register) or {"pipes": [], "nodes": []}
    return {
        "site_drain": [p for p in works["pipes"] if p["system"] == "drain"],
        "site_supply": [p for p in works["pipes"] if p["system"] == "supply" and p["material"]],
        # The class of the pipe before the tank is still open.
        "site_incoming": [p for p in works["pipes"] if p["system"] == "supply" and not p["material"]],
        "site_chamber": [n for n in works["nodes"] if n["kind"] == "inspection_chamber"],
    }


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


def _later_exclusions(data: GeneratorInput) -> set[str]:
    """Two changes to the measured exclusions shipped under the same version 1.

    Use the frozen model markers, never the saved list of amounts or exclusions.
    Rebuilding the entire list independently keeps verify_budget strict.
    """
    spec = data.spec_json
    if spec.get("unbilled_work_version") != 1 or not replays_early_budget(data):
        return set()
    later = set()
    # Site lanes and the lintel takeoff first shipped together in 852a7aeb.
    if spec.get("pipe_dimension_profile") == "scaffold.pipe_dimensions_th/1" and "site_drain_lane_version" not in spec:
        later.add("unbilled.lintel")
    # The pile takeoff and 9-pile model were introduced together in 9d05dd74.
    civil = (data.calc_results.get("civil") or {}).get("civil_v2") or {}
    caps = [row for row in civil.get("foundations") or [] if row.get("pile_count")]
    if caps and all(row.get("standard_ref") == "ACI 318-19 / EIT (1- to 4-Pile Cap)" for row in caps):
        later.add("unbilled.pile")
    return later


def unbilled_work(data: GeneratorInput) -> list[dict[str, Any]]:
    geometry = data.spec_json.get("architecture_geometry")
    if not isinstance(geometry, dict):
        return []
    rows: list[dict[str, Any]] = []
    book: dict[str, Any] = data.spec_json.get("unbilled_price_reference") or {}
    later = _later_exclusions(data)
    roof = _roof_structure(data, geometry)
    site = _site_pipes(data) if book else {}
    # A Run that froze the first rate book keeps the list it was issued with.
    current = "unbilled.porch" in book.get("regional", {})
    entry = _entry_parts(data, geometry) if current else {"porch": [], "cladding": []}
    lengths = {key: [(str(p["id"]), float(p.get("length_m", 1))) for p in found] for key, found in site.items()}
    # A rate covers one size and material. Another one stays outside the budget.
    unmatched = {f"unbilled.{key}" for key, found in site.items() if key != "site_chamber" and any(
        [p["material"], p["diameter_mm"]] != book["site_pipes"][f"unbilled.{key}"][:2] for p in found)}
    if book and not _assumed_piles(data, book["pile"]["safe_load_kn"]):
        unmatched.add("unbilled.pile")
    for ref, name, unit, parts, missing in (
        ("unbilled.gable_wall", "ผนังปิดจั่วเหนือหัวผนัง", "m2", _gable_walls(data, geometry), "ชนิดและความหนาผนัง"),
        ("unbilled.short_column", "คอนกรีตตอม่อเหนือฐานราก", "m3", _short_columns(data, geometry),
         "ขนาด เหล็กเสริม และระดับฐานจากวิศวกร"),
        ("unbilled.pile", "เสาเข็ม", "pile", [] if "unbilled.pile" in later else _piles(data),
         "ความยาวและกำลังเสาเข็มจากผลสำรวจดิน"),
        ("unbilled.lintel", "คอนกรีตทับหลังและเสาเอ็นรอบช่องเปิด", "m3",
         [] if "unbilled.lintel" in later else _lintels(geometry, "concrete_m3"),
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
        ("unbilled.guard_bars", "ราวกันตกและราวบันไดสเตนเลสแบบซี่ตั้ง", "m", _guards(geometry, "bars"),
         "ราคาชุดราวพร้อมเสา แผ่นฐาน และสมอ ราคากลางที่มีเป็นราวเดี่ยว"),
        ("unbilled.guard_glass", "ราวกันตกกระจกลามิเนตพร้อมเสาสเตนเลส", "m", _guards(geometry, "glass"),
         "ราคาชุดราวพร้อมกระจก แผ่นฐาน และสมอ"),
        ("unbilled.drive", "ทางรถจากแนวเขตถึงหน้าโรงรถ", "m2", _drives(data, geometry), "ชนิดผิว ความหนา และระดับดินจริง"),
        ("unbilled.site_drain", "ท่อระบายน้ำทิ้งนอกบ้าน", "m", lengths.get("site_drain", []), "จุดรับน้ำสาธารณะและระดับดินจริง"),
        ("unbilled.site_supply", "ท่อน้ำดีจากถังและปั๊มถึงบ้าน", "m", lengths.get("site_supply", []), "รุ่นถังและปั๊ม"),
        ("unbilled.site_incoming", "ท่อประปาจากจุดต่อถึงถังน้ำ", "m", lengths.get("site_incoming", []),
         "วัสดุและชั้นท่อ"),
        ("unbilled.site_chamber", "บ่อตรวจท่อระบายน้ำ", "each", lengths.get("site_chamber", []), "ระดับฝาบ่อจากการสำรวจ"),
        ("unbilled.porch", "คอนกรีตฐาน ขั้น เสา และหลังคาทางเข้า", "m3", entry["porch"], "วิศวกรออกแบบหน้าตัดและเหล็ก"),
        ("unbilled.cladding", "ไม้เทียมตกแต่งผนังทางเข้า", "m2", entry["cladding"], "เลือกวัสดุและโครงคร่าว"),
        ("unbilled.terrace_seal", "กันซึมพื้นระเบียงเปิดโล่งพร้อมพับขอบ", "m2", _terrace_seal(geometry) if current else [],
         "เลือกระบบกันซึม"),
    ):
        quantity = round(math.fsum(value for _identity, value in parts), 3)
        if quantity > 0:
            priced = bool(book) and ref not in unmatched
            rows.append(dict(
                ref=ref, name=name, quantity=quantity, unit=unit, amount=None,
                status="UNPRICED" if priced else "EXCLUDED",
                reason=f"วัดจากแบบ {len(parts)} จุด " + ("ตั้งราคากลางในงบแล้ว" if priced else "ยังไม่รวมในงบ") + f" รอ{missing}",
                source_ids=sorted(identity for identity, _value in parts)))
    return rows
