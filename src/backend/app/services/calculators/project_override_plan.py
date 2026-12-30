"""Project-specific customer price & land override validator and diff calculator.

Enforces:
- Customer overrides apply ONLY to the target project's successor Run (never mutating
  the global price catalog or frozen prior Runs).
- Every price override validates unit compatibility, effective ISO date, and VAT basis
  before computing the before/after budget delta.
- Price-only overrides preserve house geometry (`geometry_unchanged=True`).
- Land/datum overrides (`area_sqw`, `width_m`, `depth_m`, `ground_level_m`, `road_level_m`,
  `soil_bearing_kpa`) flag `requires_layout_recalculation=True` and enumerate every
  calculation and drawing sheet that must be re-issued.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import copy, deepcopy
from dataclasses import is_dataclass, replace
from datetime import date
from decimal import Decimal
import math
from typing import Any

from app.core.money import THAI_BOQ_DEFAULT_VAT_RATE, line_total_thb, sum_thb
from app.services.generators.assumption_register_generator import resolve_complete_review
from app.services.generators.base import GeneratorInput

_UNIT_ALIASES: dict[str, str] = {
    "ea": "each",
    "each": "each",
    "set": "each",
    "ชิ้น": "each",
    "ชุด": "each",
    "จุด": "point",
    "point": "point",
    "pile": "pile",
    "ต้น": "pile",
    "m": "m",
    "ม.": "m",
    "m2": "m2",
    "m²": "m2",
    "sq.m": "m2",
    "ตร.ม.": "m2",
    "m3": "m3",
    "m³": "m3",
    "cu.m": "m3",
    "ลบ.ม.": "m3",
    "kg": "kg",
    "กก.": "kg",
}

VALID_VAT_BASES = frozenset({"VAT_INCLUDED", "VAT_EXCLUDED"})

PRICE_ONLY_AFFECTED_SHEETS: tuple[str, ...] = (
    "OWNER-SUMMARY",
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "ASSUMPTION-REGISTER",
)

LAND_CHANGE_AFFECTED_SHEETS: tuple[str, ...] = (
    "X3",
    "FLR-PLAN-PDF",
    "FLR-PLAN-DXF",
    "A-00",
    "A2",
    "A6",
    "A7",
    "A-11",
    "A-12",
    "C4",
    "STR-CALC",
    "PIPE-LAYOUT",
    "PUMP-CALC",
    "BIM-MODEL",
    *PRICE_ONLY_AFFECTED_SHEETS,
)


def canonical_unit(unit: str) -> str:
    cleaned = str(unit or "").strip().lower()
    return _UNIT_ALIASES.get(cleaned, cleaned)


def units_compatible(expected_unit: str, supplied_unit: str) -> bool:
    a, b = canonical_unit(expected_unit), canonical_unit(supplied_unit)
    if not a or not b:
        return False
    if a == b:
        return True
    # Piles may be quoted per pile or per each when kind is pile.
    if {a, b} == {"pile", "each"}:
        return True
    return False


def validate_price_override_entry(entry: Mapping[str, Any], *, expected_unit: str | None = None) -> dict[str, Any]:
    ref = str(entry.get("ref") or entry.get("code") or "").strip()
    if not ref:
        raise ValueError("PRICE_OVERRIDE_MISSING_REF: must specify item 'ref' or 'code'")
    unit = str(entry.get("unit") or "").strip()
    if not unit:
        raise ValueError(f"PRICE_OVERRIDE_MISSING_UNIT: {ref}")
    if expected_unit is not None and not units_compatible(expected_unit, unit):
        raise ValueError(
            f"PRICE_OVERRIDE_UNIT_MISMATCH: {ref} expects unit '{expected_unit}', got '{unit}'"
        )
    date_str = str(entry.get("effective_date") or "").strip()
    try:
        parsed_date = date.fromisoformat(date_str)
    except ValueError as exc:
        raise ValueError(f"PRICE_OVERRIDE_INVALID_DATE: {ref} requires YYYY-MM-DD, got {date_str!r}") from exc
    vat_basis = str(entry.get("vat_basis") or "").strip().upper()
    if vat_basis not in VALID_VAT_BASES:
        raise ValueError(
            f"PRICE_OVERRIDE_INVALID_VAT: {ref} requires vat_basis in {sorted(VALID_VAT_BASES)}, got {vat_basis!r}"
        )
    if "material_thb" in entry or "labor_thb" in entry:
        mat = float(entry.get("material_thb") or 0.0)
        lab = float(entry.get("labor_thb") or 0.0)
        rate = mat + lab
        if "unit_price_thb" in entry and abs(float(entry["unit_price_thb"]) - rate) > 1e-4:
            raise ValueError(f"PRICE_OVERRIDE_COMPONENT_MISMATCH: {ref} material + labor != unit_price_thb")
    else:
        if "unit_price_thb" not in entry:
            raise ValueError(f"PRICE_OVERRIDE_MISSING_RATE: {ref}")
        rate = float(entry["unit_price_thb"])
        mat, lab = rate, 0.0
    if not (math.isfinite(rate) and rate > 0 and math.isfinite(mat) and mat >= 0 and math.isfinite(lab) and lab >= 0):
        raise ValueError(f"PRICE_OVERRIDE_NON_POSITIVE_RATE: {ref} rate={rate!r}")
    return {
        "ref": ref,
        "unit": canonical_unit(unit),
        "unit_price_thb": round(rate, 4),
        "material_thb": round(mat, 4),
        "labor_thb": round(lab, 4),
        "effective_date": parsed_date.isoformat(),
        "vat_basis": vat_basis,
        "source": str(entry.get("source") or "Customer project-specific price").strip(),
    }


def validate_land_overrides(land: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {
        "area_sqw": (5.0, 10_000.0),
        "width_m": (3.0, 500.0),
        "depth_m": (3.0, 500.0),
        "ground_level_m": (-10.0, 50.0),
        "road_level_m": (-10.0, 50.0),
        "soil_bearing_kpa": (15.0, 1_000.0),
    }
    unknown = sorted(set(land) - set(allowed))
    if unknown:
        raise ValueError(f"LAND_OVERRIDE_UNKNOWN_FIELDS: {', '.join(unknown)}")
    cleaned: dict[str, Any] = {}
    for key, (low, high) in allowed.items():
        if key not in land or land[key] is None:
            continue
        val = float(land[key])
        if not math.isfinite(val) or not (low <= val <= high):
            raise ValueError(f"LAND_OVERRIDE_OUT_OF_RANGE: {key}={val!r} outside [{low}, {high}]")
        cleaned[key] = round(val, 4)
    return cleaned


def preview_project_overrides(
    input_data: GeneratorInput,
    *,
    price_overrides: Sequence[Mapping[str, Any]] = (),
    land_overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Preview project-specific price/land overrides and return delta without mutating the source Run."""
    frozen_spec = deepcopy(input_data.spec_json)
    frozen_boq = deepcopy(input_data.boq_items)
    frozen_calc = deepcopy(input_data.calc_results)

    if is_dataclass(input_data):
        work_input = replace(
            input_data,
            spec_json=deepcopy(input_data.spec_json),
            boq_items=deepcopy(input_data.boq_items),
            calc_results=deepcopy(input_data.calc_results),
        )
    else:
        work_input = copy(input_data)
        work_input.spec_json = deepcopy(input_data.spec_json)
        work_input.boq_items = deepcopy(input_data.boq_items)
        work_input.calc_results = deepcopy(input_data.calc_results)
    baseline_review = resolve_complete_review(work_input)
    baseline_budget = baseline_review.get("boq_budget")
    if not baseline_budget:
        raise ValueError("Run lacks boq_budget; enable comparable_pricing_version=1 before previewing overrides")

    # Index existing rows by ref and code
    by_ref: dict[str, dict[str, Any]] = {row["ref"]: row for row in baseline_budget["items"]}
    by_code: dict[str, list[dict[str, Any]]] = {}
    for row in baseline_budget["items"]:
        by_code.setdefault(str(row.get("code") or ""), []).append(row)
    project_rows: dict[str, dict[str, Any]] = {
        str(row.get("quantity_evidence_id") or ""): row
        for row in work_input.boq_items
        if row.get("quantity_evidence_id")
    }

    validated_prices: list[dict[str, Any]] = []
    line_diffs: list[dict[str, Any]] = []
    vat_rate = float(THAI_BOQ_DEFAULT_VAT_RATE)

    def effective_incl_vat(amount: float, vat_basis: str) -> float:
        return amount if vat_basis == "VAT_INCLUDED" else sum_thb((amount, round(amount * vat_rate, 2)))

    after_budget_total = float(baseline_budget["budget_total_thb"])
    for raw in price_overrides:
        target_key = str(raw.get("ref") or raw.get("code") or "").strip()
        matched_rows: list[dict[str, Any]] = []
        expected_unit: str | None = None
        if target_key in by_ref:
            matched_rows = [by_ref[target_key]]
            expected_unit = str(matched_rows[0]["unit"])
        elif target_key in project_rows:
            prow = project_rows[target_key]
            expected_unit = str(prow.get("unit") or "")
            matched_rows = [prow]
        elif target_key in by_code:
            matched_rows = by_code[target_key]
            expected_unit = str(matched_rows[0]["unit"])
        else:
            raise KeyError(f"PRICE_OVERRIDE_TARGET_NOT_FOUND: {target_key!r}")

        checked = validate_price_override_entry(raw, expected_unit=expected_unit)
        validated_prices.append(checked)

        for mrow in matched_rows:
            qty = float(mrow["quantity"])
            old_amount = float(mrow["total_price_thb"])
            old_vat_basis = str(
                mrow.get("vat_basis")
                or ((mrow.get("price_snapshot") or {}).get("vat_basis"))
                or "VAT_EXCLUDED"
            )
            if old_vat_basis == "ASSUMED_EXCLUDED":
                old_vat_basis = "VAT_EXCLUDED"
            new_amount = line_total_thb(Decimal(str(qty)), Decimal(str(checked["unit_price_thb"])))
            old_incl = effective_incl_vat(old_amount, old_vat_basis)
            new_incl = effective_incl_vat(new_amount, checked["vat_basis"])
            delta_incl = sum_thb((new_incl, -old_incl))
            after_budget_total = sum_thb((after_budget_total, delta_incl))
            line_diffs.append({
                "ref": str(mrow.get("ref") or mrow.get("quantity_evidence_id")),
                "code": str(mrow.get("code") or mrow.get("catalog_code") or checked["ref"]),
                "quantity": qty,
                "unit": checked["unit"],
                "before_total_thb": old_amount,
                "after_total_thb": new_amount,
                "before_incl_vat_thb": old_incl,
                "after_incl_vat_thb": new_incl,
                "delta_incl_vat_thb": delta_incl,
                "vat_basis": checked["vat_basis"],
                "effective_date": checked["effective_date"],
            })

    validated_land = validate_land_overrides(land_overrides or {})
    land_diffs: list[dict[str, Any]] = []
    spec_site = frozen_spec.get("site")
    spec_site = spec_site if isinstance(spec_site, Mapping) else {}
    for key, new_val in validated_land.items():
        old_val = spec_site.get(key, frozen_spec.get("land_area_sqw" if key == "area_sqw" else key))
        if isinstance(old_val, Mapping):
            old_val = old_val.get("value")
        if old_val != new_val:
            land_diffs.append({"field": f"site.{key}", "before": old_val, "after": new_val})

    has_land_change = len(land_diffs) > 0
    before_total = float(baseline_budget["budget_total_thb"])
    assert input_data.spec_json == frozen_spec
    assert input_data.boq_items == frozen_boq
    assert input_data.calc_results == frozen_calc

    return {
        "schema": "scaffold.project_override_preview/1",
        "source_design_run_id": str(input_data.design_run_id),
        "source_run_immutable": True,
        "global_catalog_unchanged": True,
        "geometry_unchanged": not has_land_change,
        "requires_layout_recalculation": has_land_change,
        "requires_new_design_run": bool(line_diffs or land_diffs),
        "before_budget_total_thb": before_total,
        "after_budget_total_thb": after_budget_total,
        "delta_budget_total_thb": sum_thb((after_budget_total, -before_total)),
        "price_diffs": line_diffs,
        "land_diffs": land_diffs,
        "affected_calculations": (
            ["architecture", "civil_v2", "electrical", "sanitary", "boq_budget"]
            if has_land_change
            else (["boq_budget"] if line_diffs else [])
        ),
        "sheets_to_reissue": list(
            LAND_CHANGE_AFFECTED_SHEETS if has_land_change else (PRICE_ONLY_AFFECTED_SHEETS if line_diffs else ())
        ),
    }
