"""Auditable BOQ price traceability, unit conversion, and spec-matching guards (#140 / CP5 P1-P7).

Discipline: BOQ & Cost Engineering.
Strictly enforces:
  - Explicit 16-digit MOC codes preserved as strings (retaining leading zeros).
  - Never auto-promotes unverified rows or mutates live/historical price snapshots.
  - Rejects spec mismatches (e.g., 2.5 mm2 THW vs 25 mm2 THW, PN10 vs PN20, 20 mm vs 25 mm).
  - Separates material-only rates from labor, waste, VAT, and Factor F; prevents double-counting.
  - Preserves unpriced rows as `None` (never coerces missing prices to 0).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal

ALLOWED_PRICE_STATUSES = frozenset({"PROVISIONAL", "VERIFIED"})
ALLOWED_VAT_BASES = frozenset({"excl_vat", "incl_vat", "vat_exempt"})


@dataclass(frozen=True)
class SourceRateRecord:
    """Immutable source rate read from an approved or reviewed catalog/MOC snapshot."""

    source_code: str
    description: str
    purchase_unit: str
    purchase_unit_price_thb: Decimal
    status: str
    vat_basis: str | None
    includes_labor: bool
    supplier: str
    captured_date: str
    region: str
    spec_attributes: dict[str, Any]


@dataclass(frozen=True)
class ConversionRule:
    """Explicit auditable conversion from purchase unit to takeoff/installed unit."""

    from_unit: str
    to_unit: str
    units_per_purchase: Decimal
    basis: Literal["linear_pro_rata", "whole_purchase_unit"] = "linear_pro_rata"
    formula_ref: str = "unit_conversion/1"


class PriceGovernanceError(ValueError):
    """Raised when a price record violates P2-P5 provenance, spec, or unit rules."""


def validate_source_rate(record: SourceRateRecord) -> None:
    """Validate provenance status, positive finite rate, and explicit VAT basis (P4)."""
    if not record.source_code or not record.source_code.strip():
        raise PriceGovernanceError("NO_PRICE_SOURCE: missing source_code")
    if record.purchase_unit_price_thb <= Decimal("0"):
        raise PriceGovernanceError(
            f"NO_PRICE_SOURCE: {record.source_code} requires positive purchase price"
        )
    status_up = record.status.strip().upper()
    if status_up not in ALLOWED_PRICE_STATUSES:
        raise PriceGovernanceError(
            f"UNVERIFIED_PRICE_SOURCE: {record.source_code} status={record.status!r} is not eligible"
        )
    if not record.vat_basis or record.vat_basis.strip().lower() not in ALLOWED_VAT_BASES:
        raise PriceGovernanceError(
            f"MISSING_VAT_BASIS: {record.source_code} requires explicit vat_basis in {sorted(ALLOWED_VAT_BASES)}"
        )
    for field_name, val in (
        ("supplier", record.supplier),
        ("captured_date", record.captured_date),
        ("region", record.region),
    ):
        if not val or not val.strip():
            raise PriceGovernanceError(f"NO_PRICE_SOURCE: {record.source_code} missing {field_name}")


def assert_spec_compatible(
    required_spec: dict[str, Any],
    candidate: SourceRateRecord,
    *,
    catalog_code: str,
) -> None:
    """Reject SKU/MOC spec mismatches instead of matching on trailing numeric substrings (P3)."""
    for key, req_val in required_spec.items():
        cand_val = candidate.spec_attributes.get(key)
        if cand_val is None:
            raise PriceGovernanceError(
                f"SPEC_ATTRIBUTE_MISSING: {catalog_code} requires {key}={req_val!r}, "
                f"absent on source {candidate.source_code}"
            )
        if isinstance(req_val, (int, float, Decimal)) and isinstance(cand_val, (int, float, Decimal)):
            if Decimal(str(req_val)) != Decimal(str(cand_val)):
                raise PriceGovernanceError(
                    f"SPEC_MISMATCH: {catalog_code} requires {key}={req_val}, "
                    f"source {candidate.source_code} has {key}={cand_val}"
                )
        elif str(req_val).strip().lower() != str(cand_val).strip().lower():
            raise PriceGovernanceError(
                f"SPEC_MISMATCH: {catalog_code} requires {key}={req_val!r}, "
                f"source {candidate.source_code} has {key}={cand_val!r}"
            )


def price_quantity_line(
    *,
    catalog_code: str,
    quantity_evidence_id: str,
    installed_quantity: Decimal,
    installed_unit: str,
    required_spec: dict[str, Any],
    candidate: SourceRateRecord | None,
    conversion: ConversionRule | None = None,
    apply_extra_labor_thb: Decimal = Decimal("0"),
    apply_factor_f: Decimal | None = None,
) -> dict[str, Any]:
    """Compute an auditable line trace with explicit provenance and anti-double-counting (P3-P4).

    When `candidate is None`, preserves `unit_price_thb = None` and `extended_thb = None`
    (never coerces missing rates to zero).
    """
    if installed_quantity < Decimal("0"):
        raise PriceGovernanceError(f"INVALID_QUANTITY: negative quantity for {catalog_code}")

    if candidate is None:
        return {
            "catalog_code": catalog_code,
            "quantity_evidence_id": quantity_evidence_id,
            "installed_quantity": str(installed_quantity),
            "installed_unit": installed_unit,
            "status": "UNPRICED",
            "unit_price_thb": None,
            "extended_thb": None,
            "reason": "NO_APPROVED_PRICE_SOURCE",
        }

    validate_source_rate(candidate)
    assert_spec_compatible(required_spec, candidate, catalog_code=catalog_code)

    if candidate.includes_labor and apply_extra_labor_thb > Decimal("0"):
        raise PriceGovernanceError(
            f"LABOR_DOUBLE_COUNT: {catalog_code} source {candidate.source_code} already includes labor"
        )
    if candidate.includes_labor and apply_factor_f is not None:
        raise PriceGovernanceError(
            f"FACTOR_F_ON_TURNKEY: {catalog_code} source {candidate.source_code} is an installed/turnkey rate"
        )

    if conversion is None:
        if candidate.purchase_unit.strip().lower() != installed_unit.strip().lower():
            raise PriceGovernanceError(
                f"UNIT_MISMATCH: {catalog_code} installed in {installed_unit!r} "
                f"but source {candidate.source_code} priced in {candidate.purchase_unit!r}"
            )
        unit_rate = candidate.purchase_unit_price_thb
        exact_extended = installed_quantity * unit_rate
        purchase_qty = installed_quantity
        conv_basis = "direct_1_to_1"
    else:
        if (
            conversion.from_unit.strip().lower() != candidate.purchase_unit.strip().lower()
            or conversion.to_unit.strip().lower() != installed_unit.strip().lower()
        ):
            raise PriceGovernanceError(
                f"CONVERSION_UNIT_MISMATCH: conversion {conversion.from_unit}->{conversion.to_unit} "
                f"does not match {candidate.purchase_unit}->{installed_unit}"
            )
        if conversion.units_per_purchase <= Decimal("0"):
            raise PriceGovernanceError("INVALID_CONVERSION: units_per_purchase must be positive")
        unit_rate = candidate.purchase_unit_price_thb / conversion.units_per_purchase
        if conversion.basis == "whole_purchase_unit":
            # Round up to whole commercial sticks/rolls/bags without silently blending bases
            raw_units = installed_quantity / conversion.units_per_purchase
            whole = int(raw_units)
            if raw_units > Decimal(whole):
                whole += 1
            purchase_qty = Decimal(whole)
            exact_extended = purchase_qty * candidate.purchase_unit_price_thb
        else:
            purchase_qty = installed_quantity / conversion.units_per_purchase
            exact_extended = installed_quantity * unit_rate
        conv_basis = conversion.basis

    rounded_extended = exact_extended.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    excludes = []
    if not candidate.includes_labor:
        excludes.append("labor")
    excludes.extend(["waste_factor", "factor_f"])
    if (candidate.vat_basis or "").lower() == "excl_vat":
        excludes.append("vat")

    return {
        "catalog_code": catalog_code,
        "quantity_evidence_id": quantity_evidence_id,
        "source_code": candidate.source_code,
        "installed_quantity": str(installed_quantity),
        "installed_unit": installed_unit,
        "purchase_quantity": str(purchase_qty),
        "purchase_unit": candidate.purchase_unit,
        "conversion_basis": conv_basis,
        "unit_price_thb": str(unit_rate),
        "exact_extended_thb": str(exact_extended),
        "extended_thb": str(rounded_extended),
        "status": candidate.status.upper(),
        "vat_basis": candidate.vat_basis,
        "includes_labor": candidate.includes_labor,
        "excludes": excludes,
        "provenance": {
            "supplier": candidate.supplier,
            "captured_date": candidate.captured_date,
            "region": candidate.region,
        },
    }


def compare_boq_revisions_same_book(
    *,
    baseline_price_book_id: str,
    revised_price_book_id: str,
    baseline_lines: list[dict[str, Any]],
    revised_lines: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two BOQ revisions strictly under the same price book (P7)."""
    if baseline_price_book_id != revised_price_book_id:
        raise PriceGovernanceError(
            "PRICE_BOOK_MISMATCH: isolate quantity deltas using the same price_book_id "
            f"({baseline_price_book_id} != {revised_price_book_id})"
        )
    base_priced = sum(
        (Decimal(str(r["extended_thb"])) for r in baseline_lines if r.get("extended_thb") is not None),
        Decimal("0"),
    )
    rev_priced = sum(
        (Decimal(str(r["extended_thb"])) for r in revised_lines if r.get("extended_thb") is not None),
        Decimal("0"),
    )
    base_unpriced = [r["quantity_evidence_id"] for r in baseline_lines if r.get("extended_thb") is None]
    rev_unpriced = [r["quantity_evidence_id"] for r in revised_lines if r.get("extended_thb") is None]
    return {
        "price_book_id": baseline_price_book_id,
        "baseline_priced_subtotal_thb": str(base_priced),
        "revised_priced_subtotal_thb": str(rev_priced),
        "quantity_driven_delta_thb": str(rev_priced - base_priced),
        "baseline_unpriced_ids": base_unpriced,
        "revised_unpriced_ids": rev_unpriced,
    }
