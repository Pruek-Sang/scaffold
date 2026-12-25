"""Work measured from the frozen model that no budget row prices yet, listed so that it is not read as free."""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Polygon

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


def _lintels(geometry: dict[str, Any]) -> list[tuple[str, float]]:
    """Lintels, sill beams and posts of A-24."""
    from app.services.calculators.opening_detail import opening_details

    # A plan sketch without wall and opening heights has no lintel to measure yet.
    if not geometry.get("floors") or any(row.get("height_m") is None for key in ("walls", "openings")
                                         for row in geometry.get(key) or []):
        return []
    return [(r["id"], r["lintel"]["concrete_m3"]) for r in opening_details(geometry) if r["lintel"]]


def unbilled_work(data: GeneratorInput) -> list[dict[str, Any]]:
    geometry = data.spec_json.get("architecture_geometry")
    if not isinstance(geometry, dict):
        return []
    rows: list[dict[str, Any]] = []
    for ref, name, unit, parts, missing in (
        ("unbilled.gable_wall", "ผนังปิดจั่วเหนือหัวผนัง", "m2", _gable_walls(data, geometry), "ชนิดและความหนาผนัง"),
        ("unbilled.short_column", "คอนกรีตตอม่อเหนือฐานราก", "m3", _short_columns(data, geometry),
         "ขนาด เหล็กเสริม และระดับฐานจากวิศวกร"),
        ("unbilled.lintel", "คอนกรีตทับหลังและเสาเอ็นรอบช่องเปิด", "m3", _lintels(geometry),
         "วิศวกรยืนยันหน้าตัดและเหล็กใน A-24"),
        ("unbilled.guard_bars", "ราวกันตกและราวบันไดสเตนเลสแบบซี่ตั้ง", "m", _guards(geometry, "bars"),
         "ราคาชุดราวพร้อมเสา แผ่นฐาน และสมอ ราคากลางที่มีเป็นราวเดี่ยว"),
        ("unbilled.guard_glass", "ราวกันตกกระจกลามิเนตพร้อมเสาสเตนเลส", "m", _guards(geometry, "glass"),
         "ราคาชุดราวพร้อมกระจก แผ่นฐาน และสมอ"),
        ("unbilled.drive", "ทางรถจากแนวเขตถึงหน้าโรงรถ", "m2", _drives(data, geometry), "ชนิดผิว ความหนา และระดับดินจริง"),
    ):
        quantity = round(math.fsum(value for _identity, value in parts), 3)
        if quantity > 0:
            rows.append(dict(
                ref=ref, name=name, quantity=quantity, unit=unit, amount=None, status="EXCLUDED",
                reason=f"วัดจากแบบ {len(parts)} จุด ยังไม่รวมในงบ รอ{missing}",
                source_ids=sorted(identity for identity, _value in parts)))
    return rows
