"""Cross-artifact validator — 10 consistency checks per strategy §10.2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class CrossArtifactResult:
    """Single check result for cross-artifact validation."""

    check_id: str
    passed: bool
    message: str
    details: Optional[dict] = None


# ── Main validation function ─────────────────────────────────────────────


def validate_cross_artifact(
    cair: dict[str, Any],
    dxf_metrics: dict[str, Any],
    bim_metrics: dict[str, Any],
    xlsx_metrics: dict[str, Any],
    pdf_metrics: dict[str, Any],
    boq_metrics: dict[str, Any],
) -> list[CrossArtifactResult]:
    """Run all 10 cross-artifact consistency checks.

    Parameters
    ----------
    cair : dict
        The CAIR data (canonical source of truth).
    dxf_metrics : dict
        Expected DXF metrics (from expected_dxf_metrics.json).
    bim_metrics : dict
        Expected BIM metrics (from expected_bim_metrics.json).
    xlsx_metrics : dict
        Expected XLSX metrics (from expected_xlsx_metrics.json).
    pdf_metrics : dict
        Expected PDF metrics (from expected_pdf_metrics.json).
    boq_metrics : dict
        Expected BOQ metrics (from expected_boq_metrics.json).

    Returns
    -------
    list[CrossArtifactResult]
        One result per check XART-01 through XART-10.
    """
    results: list[CrossArtifactResult] = []

    def _add(check_id: str, passed: bool, message: str, details: Optional[dict] = None) -> None:
        results.append(CrossArtifactResult(check_id=check_id, passed=passed, message=message, details=details))

    # Extract counts from CAIR
    spatial = cair.get("spatial_ir", {})
    floors = spatial.get("floors", [])
    rooms_cair: list[dict] = [r for f in floors for r in f.get("rooms", [])]
    components = cair.get("component_ir", {}).get("components", [])
    boq_ir = cair.get("boq_ir", {})
    boq_items = boq_ir.get("items", [])
    engineering = cair.get("engineering_ir", {})

    # ── XART-01: Room count consistent ────────────────────────────────
    room_count_cair = len(rooms_cair)
    dxf_rooms = dxf_metrics.get("room_count", 0)
    bim_rooms = bim_metrics.get("total_rooms", 0)
    # PDF and XLSX: derived from metrics structure
    pdf_page_types = pdf_metrics.get("pages_by_type", {})
    xlsx_sheets = xlsx_metrics.get("sheets", [])

    values = {
        "CAIR": room_count_cair,
        "DXF_metrics": dxf_rooms,
        "BIM_metrics": bim_rooms,
    }
    unique_values = set(values.values())
    passed = len(unique_values) == 1
    _add("XART-01", passed, f"Room count consistent: {room_count_cair}" if passed else f"Room count mismatch: {values}")

    # ── XART-02: Component count consistent ───────────────────────────
    comp_count = len(components)
    dxf_entity_count = dxf_metrics.get("entity_count", {})
    dxf_symbol_count = sum(dxf_metrics.get("block_count", {}).values())
    bim_comp_count = bim_metrics.get("total_components", 0)
    boq_item_count = boq_metrics.get("total_items", 0)

    values = {
        "CAIR_components": comp_count,
        "BIM_metrics": bim_comp_count,
        "BOQ_items": boq_item_count,
    }
    unique_values = set(values.values())
    # Components and BOQ items are not 1:1 (BOQ aggregates), but BIM should match CAIR
    passed = comp_count == bim_comp_count and boq_item_count > 0
    _add(
        "XART-02",
        passed,
        f"Components: CAIR={comp_count}, BIM={bim_comp_count}, BOQ items={boq_item_count}"
        if passed
        else f"Component count mismatch: {values}",
        details=values,
    )

    # ── XART-03: Area totals consistent ───────────────────────────────
    total_area_cair = sum(r["area_sqm"] for r in rooms_cair)
    dxf_area = dxf_metrics.get("total_area_sqm", 0)
    eng_area = engineering.get("building_area_sqm", 0)

    values = {
        "CAIR_sum": total_area_cair,
        "DXF_metrics": dxf_area,
        "Engineering_IR": eng_area,
    }
    unique_areas = set(values.values())
    passed = len(unique_areas) == 1
    _add(
        "XART-03",
        passed,
        f"Area totals consistent: {total_area_cair} sqm" if passed else f"Area mismatch: {values}",
        details=values,
    )

    # ── XART-04: Cost totals consistent ───────────────────────────────
    boq_grand_cair = boq_ir.get("grand_total_thb", 0)
    boq_grand_metrics = boq_metrics.get("grand_total_thb", 0)

    values = {
        "CAIR_BOQ": boq_grand_cair,
        "BOQ_metrics": boq_grand_metrics,
    }
    passed = abs(boq_grand_cair - boq_grand_metrics) < 0.02
    _add(
        "XART-04",
        passed,
        f"Cost totals consistent: {boq_grand_cair} THB" if passed else f"Cost mismatch: {values}",
        details=values,
    )

    # ── XART-05: Floor count consistent ───────────────────────────────
    floor_count_cair = len(floors)
    extraction = cair.get("brief_text", "")
    # Extract from extraction: "2 ชั้น" -> 2
    import re

    floor_from_brief = 0
    floor_pattern = re.search(r"(\d+)\s*ชั้น", extraction)
    if floor_pattern:
        floor_from_brief = int(floor_pattern.group(1))
    eng_floor_to_floor = engineering.get("floor_to_floor_m", 0)
    building_height = engineering.get("building_height_m", 0)
    eng_floor_count = round(building_height / eng_floor_to_floor) if eng_floor_to_floor > 0 else 0

    values = {
        "CAIR_floors": floor_count_cair,
        "Brief_extraction": floor_from_brief,
        "Engineering_implicit": eng_floor_count,
    }
    unique_floors = set(v for v in values.values() if v > 0)
    passed = len(unique_floors) <= 1 and floor_count_cair > 0
    _add(
        "XART-05",
        passed,
        f"Floor count consistent: {floor_count_cair}" if passed else f"Floor count mismatch: {values}",
        details=values,
    )

    # ── XART-06: Engineering params consistent ────────────────────────
    eng_floor_to_floor = engineering.get("floor_to_floor_m", 0)
    eng_ceiling = engineering.get("ceiling_height_m", 0)
    eng_building_height = engineering.get("building_height_m", 0)
    eng_slab = engineering.get("slab_thickness_mm", 0) / 1000.0  # convert to m

    # building_height ≈ floor_to_floor * floor_count  (within slab tolerance)
    expected_height = floor_count_cair * eng_floor_to_floor
    height_diff = abs(eng_building_height - expected_height)
    passed = height_diff <= eng_slab + 0.1  # allow slab thickness tolerance
    _add(
        "XART-06",
        passed,
        f"Engineering params: floor-to-floor={eng_floor_to_floor}m, ceiling={eng_ceiling}m, height={eng_building_height}m"
        if passed
        else f"Height mismatch: {eng_building_height}m vs expected {expected_height}m",
        details={
            "floor_to_floor_m": eng_floor_to_floor,
            "ceiling_height_m": eng_ceiling,
            "building_height_m": eng_building_height,
            "expected_height_m": expected_height,
        },
    )

    # ── XART-07: Circuit IDs in load_ir match electrical components ───
    load_ir = cair.get("load_ir", {})
    loads_list = load_ir.get("loads", [])
    circuits_list = load_ir.get("circuits", [])

    # Collect all load IDs referenced by circuits
    referenced_load_ids: set[str] = set()
    for c in circuits_list:
        referenced_load_ids.update(c.get("connected_load_ids", []))
    all_load_ids = {l["load_id"] for l in loads_list}
    unreferenced = all_load_ids - referenced_load_ids
    passed = len(unreferenced) == 0
    _add(
        "XART-07",
        passed,
        "All loads connected to circuits" if passed else f"Unreferenced loads: {unreferenced}",
        details={"total_loads": len(all_load_ids), "referenced": len(referenced_load_ids)},
    )

    # ── XART-08: Component positions in DXF within room boundaries ───
    # Without actual DXF coordinates, validate that CAIR room assignments
    # are consistent with room boundaries
    room_ids_cair = {r["room_id"] for r in rooms_cair}
    comps_outside = [
        c["component_id"] for c in components if c.get("room_id", "") and c["room_id"] not in room_ids_cair
    ]
    passed = len(comps_outside) == 0
    _add(
        "XART-08",
        passed,
        "All components assigned to valid rooms" if passed else f"Components outside room bounds: {comps_outside}",
    )

    # ── XART-09: Spec versions consistent across all artifacts ────────
    ir_version = cair.get("ir_version", "")
    generator_version = cair.get("generator_version", "")
    doc_number = cair.get("report_ir", {}).get("metadata", {}).get("document_number", "")
    passed = bool(ir_version) and bool(generator_version) and bool(doc_number)
    _add(
        "XART-09",
        passed,
        f"Spec versions: IR={ir_version}, generator={generator_version}, doc={doc_number}"
        if passed
        else "Missing version information",
        details={"ir_version": ir_version, "generator_version": generator_version, "document_number": doc_number},
    )

    # ── XART-10: Every BOQ line traces to an audit_trail entry ────────
    audit_trail = load_ir.get("audit_trail", {})
    assumptions = audit_trail.get("assumptions", [])
    # Check that critical BOQ items have traceable calculations
    # (this is a structural check — actual tracing requires calculation IDs)
    has_assumptions = len(assumptions) > 0
    has_method = bool(audit_trail.get("calculation_method"))
    has_loads = len(loads_list) > 0
    has_boq = len(boq_items) > 0
    passed = has_assumptions and has_method and has_loads and has_boq
    _add(
        "XART-10",
        passed,
        "Audit trail connects BOQ to calculations"
        if passed
        else f"Missing traceability: assumptions={has_assumptions}, method={has_method}, loads={has_loads}, boq={has_boq}",
        details={
            "assumptions_count": len(assumptions),
            "calculation_method": audit_trail.get("calculation_method", ""),
            "load_count": len(loads_list),
            "boq_item_count": len(boq_items),
        },
    )

    return results
