"""
Design Run Service — Core Glue Between Calculator Engine & Database
=====================================================================
Orchestrates creation, execution, and querying of design runs. Maps
project spec + rooms to HouseSpec, invokes the parallel orchestrator,
and persists results (CalcResult, BOQItem, QuantityTrace).

Design:
  - create_design_run: persist pending run, return ORM object.
  - execute_design_run: run the calculator engine, persist all results.
  - Partial-discipline success: if one discipline fails, others are still
    saved and the run is marked 'completed' with warnings — never 'failed'
    for partial errors.
  - Lookup helpers: get_design_run, list_design_runs, get_boq_for_run,
    get_calc_results_for_run.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import uuid
from collections.abc import Sequence
from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal
from importlib import import_module
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.core.config import settings
from app.core.money import line_total_thb, sum_thb
from app.services.calculators.boq_selection import FLOOR_DEFAULTS
from app.services.house_traits import has_fixed_frame, is_multi_storey
from app.services.calculators.eave_board import KEY as EAVE_BOARD, RULE as EAVE_BOARD_RULE
from app.services.calculators.entry_stair import KEY as ENTRY_STAIR, entry_basis
from app.services.calculators.floor_plate_source import FLOOR_PLATE_RULE
from app.services.calculators.wall_datum_source import WALL_DATUM_RULE
from app.services.calculators.foundation_source import (
    FOUNDATION_RULE, align_preliminary_foundations, realign_preliminary_footings_for_grade_beams,
)
from app.models.bim_core import Assumption, Project, ProjectSpec, Room
from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem, StandardProfile
from app.models.layout_draft import LayoutDraft
from app.models.run_results import (
    BOQItem,
    CalcResult,
    DesignRun,
    QuantityTrace,
)

logger = logging.getLogger("scaffold.services.design_runs")

FOREIGN_KEY_VIOLATION = "23503"

# ── Mapping: calculator discipline names → DB discipline values ──────────────
_DISCIPLINE_MAP: dict[str, str] = {
    "architecture": "architecture",
    "electrical": "electrical",
    "civil": "civil",
    "sanitary": "sanitary",
    "solar": "solar",
    "boq": "boq",
    "hvac": "hvac",
    "earthing": "earthing",
    "rcd_compliance": "rcd_compliance",
}


class SpecRevisionSupersededError(ValueError):
    """The live rooms belong to another revision, so this older one has no plan to calculate."""

    detail = {
        "code": "SPEC_REVISION_SUPERSEDED",
        "message": "The current plan belongs to another revision. Open the current revision and calculate it.",
    }


class PlanChangedDuringRunError(SpecRevisionSupersededError):
    """Another change reached the live plan while this run was repairing it, so the repair is dropped."""

    detail = {
        "code": "PLAN_CHANGED_DURING_RUN",
        "message": "This plan changed while it was being calculated. Open the current revision and calculate it again.",
    }


def _architecture_openings_need_repair(openings: Sequence[Any]) -> bool:
    """Require a source-backed residential entry path before run snapshotting.

    Atomic wall geometry can be topologically complete while a legacy project
    has lost every door.  Windows alone must not suppress Brief materialization.
    """

    return not any(
        str(getattr(opening, "opening_type", "") or "").strip().casefold()
        == "door"
        for opening in openings
    )


def _require_foundation_basis(results: dict[str, Any]) -> None:
    """Never align footings with an empty or failed civil result."""
    civil = results.get("civil")
    if not isinstance(civil, dict) or not civil.get("column_basis") or not civil.get("footing"):
        raise ValueError(
            "NEEDS_ENGINEER_INPUT: civil calculation did not produce column and footing data."
        )


def _raise_for_blocking_calculation_errors(calc_results: dict[str, Any]) -> None:
    """Fail the design run before persistence when an engineer decision is required."""

    errors = calc_results.get("errors")
    if not isinstance(errors, list):
        return
    blockers = [
        error
        for error in errors
        if isinstance(error, dict)
        and str(error.get("error") or "").startswith("NEEDS_ENGINEER_INPUT:")
    ]
    if blockers:
        details = "; ".join(
            f"{error.get('discipline', 'unknown')}: {error.get('error')}"
            for error in blockers
        )
        raise ValueError(details)


async def _resolve_active_price_book_id(db: AsyncSession) -> uuid.UUID:
    """Select one effective active price book for an auditable design run."""

    today = date.today()
    stmt = (
        select(PriceBook)
        .where(PriceBook.is_active.is_(True))  # type: ignore[attr-defined]
        .where(PriceBook.effective_from <= today)
        .where(
            (PriceBook.effective_to.is_(None))
            | (PriceBook.effective_to >= today)
        )
        .order_by(
            PriceBook.effective_from.desc(),
            PriceBook.created_at.desc(),
            PriceBook.id.desc(),
        )
        .limit(1)
    )
    result = await db.execute(stmt)
    price_book = result.scalars().first()
    if price_book is None:
        raise ValueError(
            "NO_PRICE_BOOK_SELECTED: no effective active BOQ price book exists."
        )
    return cast(uuid.UUID, price_book.id)


def _normalized_boq_unit(value: str) -> str:
    aliases = {"ea": "each", "pcs": "each", "pc": "each", "m²": "m2", "sqm": "m2", "m³": "m3"}
    normalized = value.strip().lower()
    return aliases.get(normalized, normalized)


def _validated_price_snapshot(
    *,
    price_lookup: dict[str, Any],
    item_name: str,
) -> tuple[float, dict[str, Any]]:
    """Reject incomplete catalog pricing before it can enter an export."""

    def positive_price(raw: Any) -> float:
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no numeric unit price.") from exc
        if isinstance(raw, bool) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no positive unit price.")
        return value

    unit_price = positive_price(price_lookup.get("unit_price"))
    currency = str(price_lookup.get("currency") or "").upper()
    snapshot = price_lookup.get("snapshot")
    if currency != "THB":
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} price currency must be THB, got {currency}."
        )
    if not isinstance(snapshot, dict):
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no immutable snapshot.")
    if "unit_price" in snapshot and positive_price(snapshot["unit_price"]) != unit_price:
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} frozen unit price differs from lookup.")
    if "currency" in snapshot and str(snapshot["currency"]).upper() != currency:
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} frozen currency differs from lookup.")
    source_meta = snapshot.get("source_meta")
    if not isinstance(source_meta, dict):
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no source metadata.")
    required_fields = (
        "supplier",
        "source_url",
        "captured_date",
        "region",
        "vat_basis",
        "status",
    )
    missing = [field for field in required_fields
               if not isinstance(source_meta.get(field), str) or not source_meta[field].strip()]
    if missing:
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} is missing {', '.join(missing)}."
        )
    try:
        date.fromisoformat(source_meta["captured_date"])
    except ValueError as exc:
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} has an invalid capture date.") from exc
    price_status = str(source_meta["status"]).upper()
    if price_status not in {"PROVISIONAL", "VERIFIED"}:
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} has unsupported status {price_status}."
        )
    resolved_snapshot = dict(snapshot)
    resolved_snapshot["source_meta"] = dict(source_meta)
    resolved_snapshot["price_source_status"] = price_status
    return unit_price, resolved_snapshot


async def _ensure_provisional_insulation_price(
    db: AsyncSession,
    *,
    price_book_id: uuid.UUID,
    insulation_regions: Sequence[dict[str, Any]],
) -> None:
    """Seed provisional DURAONE 75mm m2 catalog/price row ONLY if absent from DB/PriceBook.

    Any existing owner-approved PriceBookItem for INSUL-GLASS-75-ABOVE-CEILING is preserved
    and always takes precedence.
    """
    if not insulation_regions:
        return
    sample = insulation_regions[0]
    code = str(sample.get("catalog_code") or "INSUL-GLASS-75-ABOVE-CEILING")
    entry = await _find_catalog_entry(db, discipline="architectural", kind="thermal_insulation", code_hint=code)
    if entry is None:
        ref_mat = round(float(sample["reference_material_thb_per_roll"]) / float(sample["reference_roll_area_m2"]), 2)
        comp_mat = round(float(sample["comparison_material_thb_per_roll"]) / float(sample["reference_roll_area_m2"]), 2)
        entry = CatalogEntry(
            kind="thermal_insulation",
            code=code,
            name="ฉนวนใยแก้วเหนือฝ้า 75 มม. (DURAONE อ้างอิง)",
            description=(
                "Preliminary above-ceiling foil-faced glass wool insulation 75 mm over roof-backed habitable rooms; "
                "owner price-book updates take precedence."
            ),
            manufacturer="DURAONE",
            model="Foil-Faced Glass Wool 75 mm",
            unit="m2",
            discipline="architectural",
            data={
                "thickness_mm": int(sample.get("thickness_mm", 75)),
                "reference_product": sample.get("reference_product"),
                "reference_material_thb_per_m2": ref_mat,
                "provisional_labor_thb_per_m2": 45.00,
                "reference_source": sample.get("reference_source"),
                "comparison_product": "SCG STAY COOL Premium 75 mm",
                "comparison_material_thb_per_m2": comp_mat,
                "comparison_source": sample.get("comparison_source"),
                "source_status": "PROVISIONAL",
            },
            is_active=True,
        )
        db.add(entry)
        await db.flush()
    existing_price = await _find_price(db, entry.id, price_book_id)
    if existing_price is None:
        ref_mat = round(float(sample["reference_material_thb_per_roll"]) / float(sample["reference_roll_area_m2"]), 2)
        labor_thb = 45.00
        unit_price = Decimal(f"{ref_mat + labor_thb:.2f}")
        pbi = PriceBookItem(
            price_book_id=price_book_id,
            catalog_entry_id=entry.id,
            unit_price=unit_price,
            currency="THB",
            source_meta={
                "supplier": "HomePro Thailand (DURAONE 75mm material ref + provisional install)",
                "source_url": str(sample.get("reference_source") or "https://www.homepro.co.th/p/1212728"),
                "captured_date": str(sample.get("reference_date") or "2026-12-04"),
                "region": "Thailand-BKK",
                "vat_basis": "inc_vat_7",
                "status": "PROVISIONAL",
                "unit": "m2",
                "material_cost_thb": ref_mat,
                "labor_cost_thb": labor_thb,
                "comparison_product": "SCG STAY COOL Premium 75 mm",
                "comparison_material_thb_per_m2": round(
                    float(sample["comparison_material_thb_per_roll"]) / float(sample["reference_roll_area_m2"]), 2
                ),
                "comparison_source_url": str(sample.get("comparison_source") or "https://www.homepro.co.th/p/213895"),
            },
        )
        db.add(pbi)
        await db.flush()


def _rating_value_matches(actual: Any, expected: Any) -> bool:
    """Compare catalog rating metadata against a required engineering rating."""
    if actual is None or expected is None:
        return False
    if isinstance(actual, bool) or isinstance(expected, bool):
        return type(actual) is bool and type(expected) is bool and actual is expected
    if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        return (
            math.isfinite(actual)
            and math.isfinite(expected)
            and math.isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=1e-6)
        )
    return bool(actual == expected)


def _branch_requirement(entry: dict[str, Any]) -> bool:
    """Only a complete circuit protection requirement may bypass the SKU hold."""
    spec = entry.get("required_protection")
    if (entry.get("discipline") != "electrical" or entry.get("kind") != "branch_breaker"
            or entry.get("section") != "branch_protection" or not isinstance(spec, dict)
            or spec.get("type") != "RCBO 30mA" or spec.get("requires_rcd") is not True
            or type(spec.get("poles")) is not int or spec["poles"] <= 0
            or _normalized_boq_unit(str(entry.get("unit"))) != "each"):
        return False
    for field in ("rating_a", "ic_ka"):
        value = spec.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
            return False
    code = str(entry.get("catalog_code"))
    return code.startswith("REQUIREMENT-") and code.endswith(f"-{spec['poles']}P-{spec['rating_a']:g}A")


def _rating_mismatch(entry: dict[str, Any], snapshot: dict[str, Any]) -> bool:
    """Check each occurrence even when several circuits share a cached SKU."""
    data = (snapshot.get("catalog_presentation") or {}).get("data") or {}
    for field in ("required_rating", "required_protection"):
        if field not in entry:
            continue
        spec = entry[field]
        if not isinstance(spec, dict) or not spec or not isinstance(data, dict):
            return True
        if any(not _rating_value_matches(data.get(key), value) for key, value in spec.items()):
            return True
    return False


async def _branch_sku(
    db: AsyncSession, entry: dict[str, Any], price_book_id: uuid.UUID,
) -> tuple[CatalogEntry, PriceBookItem, PriceBook]:
    from app.services.catalog_prices import catalog_price_query

    if not _branch_requirement(entry):
        raise ValueError("NEEDS_CATALOG_SOURCE: incomplete branch protection requirement.")
    today = date.today()
    stmt = catalog_price_query().where(
        PriceBook.id == price_book_id, PriceBook.is_active.is_(True),
        PriceBook.effective_from <= today, PriceBook.effective_to.is_(None) | (PriceBook.effective_to >= today),
        CatalogEntry.is_active.is_(True), CatalogEntry.discipline == "electrical",
        CatalogEntry.kind == "branch_breaker", ~CatalogEntry.code.startswith("REQUIREMENT-"),
        CatalogEntry.data.contains(entry["required_protection"]),
    )
    if entry.get("required_rating"):
        stmt = stmt.where(CatalogEntry.data.contains(entry["required_rating"]))
    matches = [(sku, item, book) for sku, item, book in (await db.execute(stmt)).all()
               if _normalized_boq_unit(sku.unit) == "each"]
    if not matches:
        raise ValueError("NEEDS_CATALOG_SOURCE: no priced branch SKU matches protection.")
    if len(matches) != 1:
        raise ValueError("NEEDS_CATALOG_SOURCE: ambiguous branch SKUs in the selected price book.")
    return matches[0]


def _pending_electrical(entry: dict[str, Any], reason: str) -> dict[str, Any]:
    if entry.get("discipline") != "electrical" or not entry.get("quantity_evidence_id"):
        raise ValueError("Missing electrical quantity evidence for a deferred price")
    return _pending_quantity(entry, reason)


def _measured_floor(entry: dict[str, Any]) -> bool:
    trace = entry.get("quantity_trace")
    if not isinstance(trace, dict) or len(trace) != 1:
        return False
    room, measured = next(iter(trace.items()))
    return (entry.get("discipline") == "architecture" and entry.get("section") == "floor_finish"
            and entry.get("kind") == "floor_finish" and entry.get("unit") == "m2"
            and bool(room) and measured == entry.get("quantity") and bool(entry.get("catalog_code"))
            and entry.get("quantity_evidence_id") == f"boq.floor_finish.{room}")


def _pending_quantity(entry: dict[str, Any], reason: str) -> dict[str, Any]:
    if not entry.get("quantity_evidence_id") or (
        entry.get("discipline") not in {"electrical", "door_window"} and not _measured_floor(entry)
    ):
        raise ValueError("Missing measured quantity evidence for a deferred price")
    return {
        **{key: entry[key] for key in (
            "quantity_evidence_id", "discipline", "section", "kind", "quantity", "unit", "description",
            "quantity_trace", "required_rating", "required_protection", "quantity_source_refs",
        ) if key in entry},
        **({"catalog_code": entry["catalog_code"]} if _measured_floor(entry) else {}),
        "source_ids": entry.get("quantity_source_ids") or [],
        "status": "PRELIMINARY", "price_status": "UNPRICED", "finding": reason,
        "review_status": "ENGINEER REVIEW REQUIRED",
    }


async def _resolve_boq_catalog_price(
    db: AsyncSession,
    *,
    boq_entry: dict[str, Any],
    price_book_id: uuid.UUID,
) -> tuple[CatalogEntry, float, dict[str, Any]]:
    """Resolve one exact catalog row and its source-backed price."""

    item_name = str(boq_entry.get("item") or boq_entry.get("description") or "item")
    discipline = str(boq_entry.get("discipline") or "").strip().lower()
    kind = str(boq_entry.get("kind") or "").strip().lower()
    catalog_code = str(boq_entry.get("catalog_code") or "").strip()
    catalog_discipline = ("architectural" if discipline == "architecture"
                          and kind in {"wall_type", "ceiling_finish", "wall_head_joint", "thermal_insulation"} else discipline)
    if not discipline or not kind or not catalog_code:
        raise ValueError(
            f"NEEDS_CATALOG_SOURCE: {item_name} requires discipline, kind, and code."
        )
    branch_item = None
    branch_book = None
    catalog_entry: CatalogEntry | None
    if "required_protection" in boq_entry:
        catalog_entry, branch_item, branch_book = await _branch_sku(db, boq_entry, price_book_id)
    else:
        catalog_entry = await _find_catalog_entry(db, discipline=catalog_discipline, kind=kind, code_hint=catalog_code)
    if catalog_entry is None:
        raise ValueError(
            "NEEDS_CATALOG_SOURCE: "
            f"no exact active catalog row for {catalog_code}."
        )
    expected_unit = _normalized_boq_unit(str(boq_entry.get("unit") or ""))
    catalog_unit = _normalized_boq_unit(str(catalog_entry.unit or ""))
    if not expected_unit or expected_unit != catalog_unit:
        raise ValueError(
            f"CATALOG_UNIT_MISMATCH: {catalog_code} uses {catalog_entry.unit!r}, "
            f"but calculation uses {boq_entry.get('unit')!r}."
        )
    price_lookup = (_price_lookup(branch_item) if branch_item is not None
                    else await _find_price(db, catalog_entry.id, price_book_id))
    if price_lookup is None:
        raise ValueError(
            f"NO_PRICE_SOURCE: {catalog_code} is absent from price book {price_book_id}."
        )
    unit_price, price_snapshot = _validated_price_snapshot(
        price_lookup=price_lookup,
        item_name=item_name,
    )
    for key, expected in (("price_book_id", price_book_id), ("catalog_entry_id", catalog_entry.id)):
        if key in price_snapshot and str(price_snapshot[key]) != str(expected):
            raise ValueError(f"NO_PRICE_SOURCE: {catalog_code} frozen {key} differs from lookup.")
    source_unit = price_snapshot["source_meta"].get("unit")
    if source_unit is not None and _normalized_boq_unit(str(source_unit)) != expected_unit:
        raise ValueError(f"CATALOG_UNIT_MISMATCH: {catalog_code} price source uses {source_unit!r}.")
    price_snapshot["catalog_presentation"] = {
        "name": catalog_entry.name,
        "code": catalog_entry.code,
        "manufacturer": catalog_entry.manufacturer,
        "model": catalog_entry.model,
        "data": deepcopy(catalog_entry.data or {}),
    }
    if branch_book is not None:
        meta = price_snapshot["source_meta"]
        if (str(meta["vat_basis"]).strip().upper() not in {"VAT_INCLUDED", "VAT_EXCLUDED", "INC_VAT_7"}
                or date.fromisoformat(meta["captured_date"]) > date.today()
                or _rating_mismatch(boq_entry, price_snapshot)):
            raise ValueError(f"NO_PRICE_SOURCE: {catalog_code} incompatible protection or price basis.")
        price_snapshot["price_book_version"] = branch_book.version
    return catalog_entry, unit_price, price_snapshot


def _attach_calculation_evidence(
    calc_results: dict[str, Any],
    runtime_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """Persist calculator-owned evidence before DB rows and exports consume it."""

    from app.services.calculators.electrical_document import (
        resolve_electrical_document_source,
        verify_electrical_evidence_manifest,
    )
    from app.services.calculators.quantity_evidence import (
        resolve_quantity_evidence,
        verify_quantity_evidence_manifest,
    )
    from app.services.calculators.sanitary_document import (
        resolve_sanitary_document_source,
        verify_sanitary_evidence_manifest,
    )
    from app.services.calculators.structural_document import (
        resolve_structural_document_source,
        verify_structural_evidence_manifest,
    )

    basis = runtime_snapshot.get("mep_design_basis")
    if not isinstance(basis, dict):
        raise ValueError("Design run has no frozen MEP design basis.")
    effective_rules = basis.get("effective_rules")
    electrical_rules = (
        effective_rules.get("electrical")
        if isinstance(effective_rules, dict)
        else None
    )
    electrical = calc_results.get("electrical")
    sanitary_rules = (
        effective_rules.get("sanitary")
        if isinstance(effective_rules, dict)
        else None
    )
    sanitary = calc_results.get("sanitary")
    if not isinstance(electrical_rules, dict) or not isinstance(electrical, dict):
        raise ValueError("Design run has no electrical calculation authority.")
    if not isinstance(sanitary_rules, dict) or not isinstance(sanitary, dict):
        raise ValueError("Design run has no sanitary calculation authority.")

    resolved = resolve_electrical_document_source(
        electrical,
        electrical_rules,
        design_basis_hash=str(basis.get("design_basis_hash") or ""),
    )
    manifest = resolved.get("calculation_evidence_manifest")
    if not isinstance(manifest, dict):
        raise ValueError("Electrical calculation evidence manifest was not produced.")
    evidence_errors = verify_electrical_evidence_manifest(manifest)
    if evidence_errors:
        raise ValueError(
            "Electrical calculation evidence failed verification: "
            + "; ".join(evidence_errors)
        )

    attached = dict(calc_results)
    attached["electrical"] = resolved
    resolved_sanitary = resolve_sanitary_document_source(
        sanitary,
        sanitary_rules,
        design_basis_hash=str(basis.get("design_basis_hash") or ""),
    )
    sanitary_manifest = resolved_sanitary.get("calculation_evidence_manifest")
    if not isinstance(sanitary_manifest, dict):
        raise ValueError("Sanitary calculation evidence manifest was not produced.")
    sanitary_errors = verify_sanitary_evidence_manifest(sanitary_manifest)
    if sanitary_errors:
        raise ValueError(
            "Sanitary calculation evidence failed verification: "
            + "; ".join(sanitary_errors)
        )
    attached["sanitary"] = resolved_sanitary
    civil = attached.get("civil")
    if not isinstance(civil, dict):
        raise ValueError("Design run has no structural calculation authority.")
    resolved_structural = resolve_structural_document_source(
        civil,
        runtime_snapshot,
        design_basis_hash=str(basis.get("design_basis_hash") or ""),
    )
    structural_manifest = resolved_structural.get("calculation_evidence_manifest")
    if not isinstance(structural_manifest, dict):
        raise ValueError("Structural calculation evidence manifest was not produced.")
    structural_errors = verify_structural_evidence_manifest(structural_manifest)
    if structural_errors:
        raise ValueError(
            "Structural calculation evidence failed verification: "
            + "; ".join(structural_errors)
        )
    attached["civil"] = resolved_structural
    quantity_result = resolve_quantity_evidence(attached, runtime_snapshot)
    quantity_manifest = quantity_result.get("quantity_evidence_manifest")
    if not isinstance(quantity_manifest, dict):
        raise ValueError("BOQ quantity evidence manifest was not produced.")
    quantity_errors = verify_quantity_evidence_manifest(quantity_manifest)
    if quantity_errors:
        raise ValueError(
            "BOQ quantity evidence failed verification: "
            + "; ".join(quantity_errors)
        )
    attached["boq"] = quantity_result
    return attached


def _brief_region(spec: Any) -> str:
    """Price and soil region of a request without one: the region of the named province, else the reference region."""
    from app.services.calculators.province_basis import named_province, province_region

    return province_region(named_province(spec.get("site")) if isinstance(spec, dict) else None) or "central_bkk"


def _brief_panel_profile(spec: dict[str, Any]) -> str | None:
    """Resolve the saved choice, never an arbitrary profile from a display label."""
    from app.services.calculators.estimate_reference import THREE_PHASE_PANEL

    program = spec.get("program") or {}

    def value(key: str) -> Any:
        field = program.get(key)
        return field.get("value") if isinstance(field, dict) else field

    phase, panel = value("electrical_phases"), value("panel_profile")
    if panel is None:
        return THREE_PHASE_PANEL if phase == 3 else None
    if type(phase) is int and (
        (phase == 1 and panel in ("thai_standard_plugon", "full_rcbo_din_rail"))
        or (phase == 3 and panel == THREE_PHASE_PANEL)
    ):
        return str(panel)
    raise ValueError("Brief panel and phase selection disagree")


async def create_design_run(
    db: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    user_id: uuid.UUID,
    price_book_id: uuid.UUID | None = None,
    region_code: str | None = None,
    panel_profile: str | None = None,
    reserved_id: uuid.UUID | None = None,
    standard_profile_id: uuid.UUID | None = None,
    inherit_from_snapshot: dict[str, Any] | None = None,
) -> DesignRun:
    """Create a new DesignRun with status='pending'.

    Looks up the active StandardProfile. Raises if none found.
    """
    from fastapi import HTTPException, status

    spec_result = await db.execute(
        select(ProjectSpec).where(
            ProjectSpec.id == spec_id,
            ProjectSpec.project_id == project_id,
        )
    )
    project_spec = spec_result.scalars().first()
    if project_spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ProjectSpec does not belong to the requested project",
        )

    config = (getattr(project_spec, "spec_json", None) or {}).get("brief_configuration") or {}
    if config.get("layout_pending") is True:
        raise HTTPException(status_code=409, detail={
            "code": "REFERENCE_LAYOUT_PENDING",
            "message": "A catalog draft cannot use geometry from another design.",
        })

    # Look up inherited or active standard profile
    if standard_profile_id is not None:
        stmt = select(StandardProfile).where(StandardProfile.id == standard_profile_id).limit(1)
    else:
        stmt = select(StandardProfile).where(
            StandardProfile.is_active.is_(True)  # type: ignore[attr-defined]
        ).limit(1)
    result = await db.execute(stmt)
    profile = result.scalars().first()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No active StandardProfile found — cannot create design run",
        )

    resolved_price_book_id = price_book_id
    if resolved_price_book_id is None:
        try:
            resolved_price_book_id = await _resolve_active_price_book_id(db)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    from app.services.calculators.estimate_reference import (
        PRELIMINARY_BOOK_ID, comparison_snapshot, preliminary_basis, regional_snapshot, resolve_preliminary_book,
    )

    from app.services.calculators.public_price_reference import BOOK_ID as PUBLIC_BOOK_ID

    if resolved_price_book_id in (PRELIMINARY_BOOK_ID, PUBLIC_BOOK_ID):
        raise HTTPException(status_code=409, detail="PRELIMINARY book cannot be a payable price book")
    draft: dict[str, Any] = {}
    spec_json = getattr(project_spec, "spec_json", None)
    # A request that chose a region, panel or price book also saved auto_panel. Without it the
    # source run derived its panel reference itself. This run derives it again from the same
    # rules, so no price book appears that the source run did not use. The draft soil follows the
    # site for every new run, also for a revision of a run from before that rule.
    inherited_basis = (
        inherit_from_snapshot.get("preliminary_basis")
        if isinstance(inherit_from_snapshot, dict) and "auto_panel" in inherit_from_snapshot
        and isinstance(inherit_from_snapshot.get("preliminary_basis"), dict)
        else None
    )
    table_rows: dict[str, Any] = {}
    if inherited_basis is not None:
        inherited_region = region_code or (inherited_basis.get("region") or {}).get("region_code")
        auto_panel = bool(inherit_from_snapshot.get("auto_panel")) if isinstance(inherit_from_snapshot, dict) else False
        inherited_panel = panel_profile or (None if auto_panel else inherited_basis.get("panel_profile"))
        if inherited_panel is None:
            try:
                inherited_panel = _brief_panel_profile(spec_json if isinstance(spec_json, dict) else {})
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        use_bundled = (
            (inherit_from_snapshot.get("preliminary_price_origin") == "bundled")
            if isinstance(inherit_from_snapshot, dict) and "preliminary_price_origin" in inherit_from_snapshot
            else bool(inherited_region or inherited_panel)
        )
        price_data, origin = await resolve_preliminary_book(db, use_bundled=use_bundled, row_ids=table_rows)
        if price_data:
            draft["preliminary_price_book"] = price_data
            draft["preliminary_price_origin"] = origin
        draft["auto_panel"] = inherited_panel is None
        draft["preliminary_basis"] = preliminary_basis(
            inherited_region or _brief_region(spec_json), inherited_panel or "full_rcbo_din_rail",
        )
    elif region_code or panel_profile or price_book_id is None:
        # Explicit payable-only runs remain available for independently verified projects.
        if panel_profile is None:
            try:
                panel_profile = _brief_panel_profile(spec_json if isinstance(spec_json, dict) else {})
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        price_data, origin = await resolve_preliminary_book(
            db, use_bundled=bool(region_code or panel_profile), row_ids=table_rows,
        )
        if price_data:
            draft["preliminary_price_book"] = price_data
            draft["preliminary_price_origin"] = origin
        if region_code or panel_profile or draft:
            draft["auto_panel"] = panel_profile is None
            draft["preliminary_basis"] = preliminary_basis(
                region_code or _brief_region(spec_json), panel_profile or "full_rcbo_din_rail",
            )
    if isinstance(inherit_from_snapshot, dict) and "preliminary_price_rows" in inherit_from_snapshot:
        if table_rows != inherit_from_snapshot["preliminary_price_rows"]:
            raise HTTPException(status_code=409, detail="Reference price rows changed since the source run")
    if table_rows:
        draft["preliminary_price_rows"] = table_rows
    if isinstance(spec_json, dict) and "brief_configuration" in spec_json:
        draft["brief_configuration"] = deepcopy(spec_json["brief_configuration"])

    from app.services.calculators.civil_v2.profile_v2 import EDGE_HOOK_RULE
    from app.services.runtime_spec import draft_soil_basis

    run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=profile.id,
        price_book_id=resolved_price_book_id,
        created_by=user_id,
        status="pending",
        input_snapshot={
            **draft,
            "estimate_reference_book": comparison_snapshot(),
            "regional_cost_reference": regional_snapshot(),
            "floor_plate_policy": FLOOR_PLATE_RULE,
            "foundation_policy": FOUNDATION_RULE,
            # The soil follows the site. It must not depend on which price book this run uses.
            "draft_soil_basis": draft_soil_basis(
                spec_json, region_code or ((inherited_basis or {}).get("region") or {}).get("region_code"),
            ),
            "edge_hook_rule": EDGE_HOOK_RULE,
            "wall_datum_policy": WALL_DATUM_RULE,
            "civil_method_version": "TH_RESIDENTIAL_RC_LEVEL2/2",
            # Every new run screens the space in front of its panel, also when no cabinet is chosen yet.
            "panel_space_review_version": 1,
        },
    )
    if reserved_id is not None:
        run.id = reserved_id
    db.add(run)
    await db.commit()
    await db.refresh(run)
    logger.info("Created DesignRun %s for project %s", run.id, project_id)
    return run


async def _refuse_superseded_revision(db: AsyncSession, run: DesignRun) -> None:
    """Stop when this older revision no longer owns the live rooms. Every call reads the stored rows again."""
    if (await db.execute(select(Room.id).where(
        Room.project_id == run.project_id,
        Room.source_spec_id != run.spec_id,
        select(ProjectSpec.id).where(
            ProjectSpec.id == run.spec_id, ProjectSpec.is_latest.is_(False),
        ).exists(),
    ).limit(1))).scalars().first() is not None:
        raise SpecRevisionSupersededError(
            f"DesignRun {run.id}: the live rooms no longer belong to spec {run.spec_id}"
        )


async def _latest_specs(db: AsyncSession, project_id: uuid.UUID) -> list[uuid.UUID]:
    """Every change that replaces the live plan also changes which revision is latest."""
    return list((await db.scalars(select(ProjectSpec.id).where(
        ProjectSpec.project_id == project_id, ProjectSpec.is_latest.is_(True),
    ).order_by(ProjectSpec.id))).all())


async def _refuse_changed_plan(db: AsyncSession, run: DesignRun, latest_before: list[uuid.UUID]) -> None:
    """Check a repaired plan in the transaction that saves it, directly before the commit.

    The rooms cannot answer this, because the repair already rebound them to this revision here.
    A writer of the live plan locks the project's specs before its rooms. Sharing those rows
    holds back a new writer until the commit. This never waits inside the database, so a writer
    that already waits for the repaired rows cannot deadlock with this run.
    """
    await db.flush()
    specs = select(ProjectSpec.id).where(ProjectSpec.project_id == run.project_id)
    for _attempt in range(20):
        shared = set((await db.scalars(specs.with_for_update(read=True, skip_locked=True))).all())
        if shared == set((await db.scalars(specs)).all()):
            break
        # Creating a run also locks its spec for a moment.
        await asyncio.sleep(0.1)
    else:
        raise PlanChangedDuringRunError(f"DesignRun {run.id}: another change to this plan is still being saved")
    if await _latest_specs(db, run.project_id) != latest_before:
        raise PlanChangedDuringRunError(f"DesignRun {run.id}: a newer revision was saved during the repair")


def _lost_room_or_floor(exc: Exception) -> bool:
    """True when a result row names a room or floor that is no longer stored.

    PostgreSQL names these keys <table>_<column>_fkey. Any other broken key is not a lost plan.
    """
    if not isinstance(exc, IntegrityError):
        return False
    driver_error = getattr(exc.orig, "__cause__", None)
    return (
        getattr(driver_error, "sqlstate", None) == FOREIGN_KEY_VIOLATION
        and str(getattr(driver_error, "constraint_name", None)).endswith(("_room_id_fkey", "_floor_id_fkey"))
    )


def _failure_text(exc: Exception) -> str:
    """The reason kept with a failed run. A database error also prints its SQL and values, so keep only its codes."""
    if not isinstance(exc, StatementError):
        return str(exc)
    driver_error = getattr(exc.orig, "__cause__", None)
    codes = (getattr(driver_error, name, None) for name in ("sqlstate", "constraint_name"))
    return " ".join(["Database error", type(driver_error or exc).__name__, *(str(code) for code in codes if code)])


async def execute_design_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
    *,
    layout_draft: LayoutDraft | None = None,
) -> DesignRun:
    """Execute a design run: calculate all disciplines and persist results.

    Steps:
      1. Set status='running', started_at=now.
      2. Load project, spec, rooms from DB.
      3. Build HouseSpec dict from spec_json + rooms.
      4. Call calculate_house(spec).
      5. For each discipline result → create CalcResult rows.
      6. For BOQ items → create BOQItem + QuantityTrace rows.
      7. Set status='completed', finished_at=now, populate result_summary.
      8. On any error → mark 'completed' with warnings (partial success).

    Returns the updated DesignRun.
    """
    # The calculation uses its own newly built rows. Eager collections here
    # would also reload all child payloads during the post-commit refresh.
    stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    result = await db.execute(stmt)
    run = result.scalars().first()
    if run is None:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"DesignRun {design_run_id} not found",
        )

    initial_snapshot = run.input_snapshot
    floor_plate_policy = (initial_snapshot.get("floor_plate_policy")
                          if isinstance(initial_snapshot, dict) else None)
    foundation_policy = (initial_snapshot.get("foundation_policy")
                         if isinstance(initial_snapshot, dict) else None)
    wall_datum_policy = (initial_snapshot.get("wall_datum_policy")
                         if isinstance(initial_snapshot, dict) else None)
    civil_method_version = (initial_snapshot.get("civil_method_version")
                            if isinstance(initial_snapshot, dict) else None)

    # ── 2. Mark running ──────────────────────────────────────────────────
    if run.price_book_id is None:
        run.price_book_id = await _resolve_active_price_book_id(db)

    run.status = "running"
    run.started_at = datetime.now(timezone.utc)
    await db.commit()

    from app.services import layout_drafts

    active_geometry: dict[str, str] | None = None
    # Set only when this run repairs the live plan.
    latest_before: list[uuid.UUID] | None = None
    try:
        if layout_draft is not None:
            # A layout draft keeps its own rooms. Use them for this transaction only, then put
            # the active rooms back before the results are committed.
            if layout_draft.spec_id != run.spec_id:
                raise ValueError("The layout draft belongs to another revision")
            active_geometry = await layout_drafts.borrow_geometry(db, layout_draft)
        # ── 3. Load project, spec, rooms ─────────────────────────────────
        project_stmt = select(Project).where(Project.id == run.project_id)
        project_result = await db.execute(project_stmt)
        project = project_result.scalars().first()
        if project is None:
            raise ValueError(f"Project {run.project_id} not found")

        spec_stmt = select(ProjectSpec).where(
            ProjectSpec.id == run.spec_id,
            ProjectSpec.project_id == run.project_id,
        )
        spec_result = await db.execute(spec_stmt)
        spec = spec_result.scalars().first()
        if spec is None:
            raise ValueError(f"ProjectSpec {run.spec_id} not found")

        profile_stmt = select(StandardProfile).where(
            StandardProfile.id == run.standard_profile_id
        )
        profile_result = await db.execute(profile_stmt)
        profile = profile_result.scalars().first()
        if profile is None:
            raise ValueError(f"StandardProfile {run.standard_profile_id} not found")

        rooms_stmt = (
            select(Room)
            .where(
                Room.project_id == run.project_id,
                Room.source_spec_id == run.spec_id,
            )
            .order_by(Room.sort_order)
            .options(selectinload(Room.floor))
        )
        rooms_result = await db.execute(rooms_stmt)
        rooms = list(rooms_result.scalars().all())
        if not rooms:
            if layout_draft is None:
                await _refuse_superseded_revision(db, run)
            raise ValueError(
                f"DesignRun {run.id} has no materialized rooms for spec {run.spec_id}"
            )

        # ── 4. Build RuntimeHouseSpec via Wave 2 adapter ────────────────
        from app.services.runtime_spec import compile_runtime_house_spec

        runtime_spec = compile_runtime_house_spec(
            spec,
            list(rooms),
            standard_profile={
                "id": str(profile.id),
                "name": profile.name,
                "version": profile.version,
                "rules": profile.rules_json or {},
            },
        )
        house_spec = runtime_spec.to_calculator_payload()
        # The first run of a server loads these for seconds. Keep that off the API event loop.
        for module in ("mep_design_basis", "calculators.roof_framing_draft", "calculators.roof_level2_auto_pipeline"):
            await asyncio.to_thread(import_module, f"app.services.{module}")
        from app.services.mep_design_basis import build_mep_design_basis

        runtime_snapshot = runtime_spec.model_dump(mode="json")

        # Floor/Room rows are the editable latest Brief state. Bind a complete
        # immutable copy to this run before calculations so later Brief
        # revisions cannot silently change Canvas or document exports.
        from app.services.architecture_snapshot import (
            ARCHITECTURE_SNAPSHOT_KEY,
            build_architecture_geometry_snapshot,
            load_architecture_ancillary_geometry,
        )
        from app.services.geometry_selection import load_atomic_room_geometry

        architecture_geometry = await load_atomic_room_geometry(
            db,
            project_id=run.project_id,
            spec_id=run.spec_id,
            design_run_id=run.id,
            room_ids=[room.id for room in rooms],
        )
        has_incomplete_geometry = any(
            lineage == "incomplete"
            for lineage in architecture_geometry.lineage_by_room.values()
        )
        needs_opening_repair = _architecture_openings_need_repair(
            architecture_geometry.openings
        )
        if has_incomplete_geometry or needs_opening_repair:
            if layout_draft is None:
                # A newer revision may have replaced the plan after the rooms were read.
                # This only reads. A revision that starts after it is found before the commit.
                latest_before = await _latest_specs(db, run.project_id)
                await _refuse_superseded_revision(db, run)
            # Legacy projects can have a valid latest Brief but predate the
            # atomic room-geometry contract. Repair preliminary rows from that
            # same Brief; protected engineer/user geometry remains untouched.
            from app.services.brief_materialization import materialize_brief_to_rooms

            await materialize_brief_to_rooms(
                db=db,
                project=project,
                project_spec=spec,
            )
            await db.flush()

            rooms_result = await db.execute(rooms_stmt)
            rooms = list(rooms_result.scalars().all())
            architecture_geometry = await load_atomic_room_geometry(
                db,
                project_id=run.project_id,
                spec_id=run.spec_id,
                design_run_id=run.id,
                room_ids=[room.id for room in rooms],
            )
            incomplete_room_ids = [
                room_id
                for room_id, lineage in architecture_geometry.lineage_by_room.items()
                if lineage == "incomplete"
            ]
            if incomplete_room_ids:
                room_codes = ", ".join(
                    room.room_code
                    for room in rooms
                    if room.id in incomplete_room_ids
                )
                raise ValueError(
                    "NEEDS_ENGINEER_RECONFIRMATION: Brief materialization could "
                    "not restore complete atomic geometry for protected room(s) "
                    f"{room_codes or 'unknown'}."
                )
            if _architecture_openings_need_repair(architecture_geometry.openings):
                raise ValueError(
                    "OPENING_SOURCE_INCOMPLETE: Brief materialization could not "
                    "restore a source-backed residential door without changing "
                    "protected engineer/user geometry."
                )

            # The calculator input must use the repaired persisted room rows,
            # rather than the stale list captured before materialization.
            runtime_spec = compile_runtime_house_spec(
                spec,
                list(rooms),
                standard_profile={
                    "id": str(profile.id),
                    "name": profile.name,
                    "version": profile.version,
                    "rules": profile.rules_json or {},
                },
            )
            house_spec = runtime_spec.to_calculator_payload()
            runtime_snapshot = runtime_spec.model_dump(mode="json")
        # Both runtime paths above reconstruct the payload. Pin only after the
        # final reconstruction, before calculations freeze the run.
        from app.services.spec_version import verified_spec_version

        runtime_snapshot["version"] = verified_spec_version(initial_snapshot or {}, spec.version)
        # A layout replay must distinguish an automatic selection, an explicit
        # choice, and a derived reference with no regional or price selection.
        if isinstance(initial_snapshot, dict) and "auto_panel" in initial_snapshot:
            runtime_snapshot["auto_panel"] = initial_snapshot["auto_panel"]
        if (initial_snapshot or {}).get("panel_space_review_version") == 1:
            runtime_snapshot["panel_space_review_version"] = 1
        if "brief_configuration" in spec.spec_json:
            runtime_snapshot["brief_configuration"] = deepcopy(spec.spec_json["brief_configuration"])
        if "professional_inputs" in spec.spec_json:
            runtime_snapshot["professional_inputs"] = deepcopy(spec.spec_json["professional_inputs"])
        ancillary_geometry = await load_architecture_ancillary_geometry(
            db,
            project_id=run.project_id,
            spec_id=run.spec_id,
        )
        if layout_draft is None:
            # Each query sees newer commits. A plan that is still current here was read whole.
            # Stair lighting and result foreign keys can still encounter a later room or floor removal.
            await _refuse_superseded_revision(db, run)
        from app.services.calculators.roof_framing_draft import select_framing_declaration

        roof_spec = spec.spec_json.get("roof") or {}
        ancillary_roofs = list(ancillary_geometry.get("roof_planes") or [])
        has_explicit_ancillary_roof_structure = any(
            any(
                (getattr(rp, "properties", None) or {}).get(k) is not None
                for k in ("structure_layout", "member_calculations", "frame_analysis")
            )
            for rp in ancillary_roofs
        )
        framing_declaration = select_framing_declaration(
            roof_spec, profile.rules_json or {},
            residential_2f=(
                runtime_spec.floors.value == 2
                and runtime_spec.structure_type.value == "concrete_frame"
                and not has_explicit_ancillary_roof_structure
            ),
        )
        if "project_wind" in roof_spec:
            from app.services.calculators.roof_framing_search import with_project_wind

            framing_declaration = with_project_wind(framing_declaration, roof_spec["project_wind"])
        preliminary_wall_catalog = None
        # Match the declared wall family and actual thickness on new single-storey drafts too.
        # Keep the two-storey ceiling, head-joint and grade-beam proposals separately gated.
        two_storeys = runtime_spec.floors.value == 2
        if (wall_datum_policy is not None and runtime_spec.floors.value in (1, 2)
                and runtime_spec.structure_type.value == "concrete_frame"
                and runtime_spec.wall_type.value == "brick_plaster"):
            preliminary_wall_catalog = list((await db.scalars(
                select(CatalogEntry).where(CatalogEntry.kind == "wall_type", CatalogEntry.is_active.is_(True))
                .order_by(CatalogEntry.code)
            )).all())
        architecture_snapshot = build_architecture_geometry_snapshot(
                project_id=run.project_id,
                spec_id=run.spec_id,
                design_run_id=run.id,
                rooms=rooms,
                boundaries=architecture_geometry.boundaries,
                walls=architecture_geometry.walls,
                openings=architecture_geometry.openings,
                lineage_by_room=architecture_geometry.lineage_by_room,
                ancillary_geometry=ancillary_geometry,
                floor_plate_policy=floor_plate_policy,
                wall_datum_policy=wall_datum_policy,
                roof_storey_surfaces=roof_spec.get("storey_surfaces"),
                roof_framing_draft=framing_declaration,
                roof_eave_drainage_draft=roof_spec.get("eave_drainage_draft"),
                preliminary_wall_catalog=preliminary_wall_catalog,
            )
        runtime_snapshot["wall_identity_rule"] = "source_only/1"
        runtime_snapshot[EAVE_BOARD] = EAVE_BOARD_RULE
        from app.services.muji_preliminary import frozen_defaults, with_draft_gutters

        ground_floor = min(architecture_snapshot["floors"], key=lambda floor: int(floor["floor_number"]))
        runtime_snapshot[ENTRY_STAIR] = entry_basis(ground_floor["level_z_m"], frozen_defaults(spec.spec_json))
        if ancillary_geometry.get("stair_shafts"):
            runtime_snapshot["landing_switch_rule"] = "wall_face/1"
        pilot_config = spec.spec_json.get("brief_configuration") or {}
        if isinstance(pilot_config,dict) and pilot_config.get("pilot_layout"):
            architecture_snapshot["pilot_layout"] = deepcopy(pilot_config["pilot_layout"])
            if pilot_config["pilot_layout"]["archetype_id"] == "SC-1F-MUJI":
                # Only newly captured designs opt into the reflected service anchor.
                runtime_snapshot["electrical_site_anchor_rule"] = "muji_template_axis/1"

        draft = frozen_defaults(spec.spec_json)
        hip_fixed = ((architecture_snapshot.get("pilot_layout") or {}).get("archetype_id") == "SC-2F-HIP"
                     and architecture_snapshot["pilot_layout"].get("frame_study") == "fixed-frame-1217-v1")
        if draft:
            from app.services.pilot_area_ledger import verify_muji_plan

            runtime_snapshot["muji_plan_review"] = verify_muji_plan(
                architecture_snapshot, pilot_config["pilot_area_ledger"]
            )
            architecture_snapshot = with_draft_gutters(architecture_snapshot, draft, spec.spec_json.get("site"))
        elif hip_fixed:
            from app.services.calculators.roof_draft_drainage import with_hip_gutters

            architecture_snapshot = with_hip_gutters(architecture_snapshot, spec.spec_json.get("site"))
        existing_roof_planes = architecture_snapshot.get("ancillary_geometry", {}).get("roof_planes", [])
        existing_rp_props = (
            existing_roof_planes[0].get("properties") or {}
            if len(existing_roof_planes) == 1 and isinstance(existing_roof_planes[0], dict)
            else {}
        )
        has_explicit_roof_structure = any(
            existing_rp_props.get(k) is not None
            for k in ("structure_layout", "member_calculations", "frame_analysis")
        )
        if (
            framing_declaration is None
            and not has_explicit_roof_structure
            and runtime_spec.floors.value == 2
            and runtime_spec.structure_type.value == "concrete_frame"
            and architecture_snapshot.get("roof_framing_draft_basis") is None
            and len(existing_roof_planes) == 1
        ):
            try:
                from app.services.calculators.roof_framing_draft import propose_roof_framing
                from app.services.calculators.roof_level2_auto_pipeline import (
                    build_level2_preliminary_roof_profile,
                )

                def _build_level2_roof_draft(snapshot: dict[str, Any]) -> dict[str, Any]:
                    level2_profile = build_level2_preliminary_roof_profile(snapshot)
                    return cast(dict[str, Any], propose_roof_framing(snapshot, level2_profile))

                architecture_snapshot = await asyncio.to_thread(
                    _build_level2_roof_draft, architecture_snapshot,
                )
            except (FileNotFoundError, KeyError, ValueError):
                # Never reuse a mismatched 3D FEM receipt on different roof geometry.
                pass
        runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = architecture_snapshot
        program = spec.spec_json.get("program") or {}
        parking_basis = program.get("parking_included_in_target_area") or {}
        area_target = program.get("target_house_area_m2") or {}
        if (isinstance(parking_basis, dict) and isinstance(parking_basis.get("value"), bool)
                and isinstance(area_target, dict) and type(area_target.get("value")) in (int, float)):
            house_area = sum(float(room.area_sqm or 0) for room in rooms
                             if room.room_type not in {"parking", "garage"})
            parking_area = sum(float(room.area_sqm or 0) for room in rooms
                               if room.room_type in {"parking", "garage"})
            includes_parking = parking_basis["value"]
            target_area = float(area_target["value"])
            compared_area = house_area + parking_area if includes_parking else house_area
            runtime_snapshot["brief_area_basis"] = {
                "target_area_m2": target_area,
                "includes_parking": includes_parking,
                "actual_house_room_area_m2": round(house_area, 2),
                "actual_parking_room_area_m2": round(parking_area, 2),
                "actual_compared_area_m2": round(compared_area, 2),
                "difference_from_target_m2": round(compared_area - target_area, 2),
                "source_spec_id": str(spec.id),
                "area_method": "sum_of_frozen_room_schedule_areas",
            }
        if preliminary_wall_catalog is not None:
            runtime_snapshot["preliminary_wall_parameter_register"] = deepcopy(
                architecture_snapshot["preliminary_wall_catalog"]
            )
        # Freeze the declared drawing source outside the typed calculation payload.
        declared_architecture = spec.spec_json.get("architecture")
        if not isinstance(declared_architecture, dict):
            declared_architecture = {}
        from app.services.muji_preliminary import ceiling_references, opening_references
        from app.services import hip_preliminary

        hip_rcp = (hip_fixed and not {"ceiling_height_m", "ceiling_finishes"}.intersection(declared_architecture)
                   and isinstance(declared_architecture.get("ceiling_targets_m", {}), dict)
                   and declared_architecture.get("parking_ceiling_mode", "exposed_slab") == "exposed_slab")
        if hip_rcp:
            hip_targets = {r["room_type"]: 2.60 for r in architecture_snapshot["rooms"]
                           if r["room_type"] not in ("terrace", "parking")}
            brief_targets = declared_architecture.get("ceiling_targets_m", {})
            raised = hip_preliminary.living_target(architecture_snapshot, brief_targets)
            runtime_snapshot["hip_ceiling_default_types"] = sorted((set(hip_targets) - set(brief_targets)) | set(raised))
            hip_targets.update({**brief_targets, **raised})
            declared_architecture = {**declared_architecture, "parking_ceiling_mode": "exposed_slab",
                                     "ceiling_targets_m": hip_targets}

        if draft:
            runtime_snapshot["muji_opening_references"] = opening_references(draft, architecture_snapshot)
            if "ceiling_height_m" not in declared_architecture and "ceiling_finishes" not in declared_architecture:
                target = draft["ceiling"]["height_above_ffl_m"]
                declared_architecture = {
                    **declared_architecture,
                    "ceiling_targets_m": {room["room_type"]: target for room in architecture_snapshot["rooms"]},
                }
        if "ceiling_finishes" in declared_architecture:
            runtime_snapshot["architecture"] = {"ceiling_finishes": declared_architecture["ceiling_finishes"]}
        has_level2_wall_catalog = two_storeys and any(
            row.code == "wall_brick_150_nonbearing" for row in preliminary_wall_catalog or []
        )
        ceiling_targets = declared_architecture.get("ceiling_targets_m")
        if (two_storeys and preliminary_wall_catalog is not None and "ceiling_height_m" in declared_architecture
                or (has_level2_wall_catalog or isinstance(ceiling_targets, dict))
                and "ceiling_finishes" not in declared_architecture):
            from app.services.calculators.preliminary_ceiling_catalog import resolve_preliminary_ceiling_finishes

            systems = list((await db.scalars(
                select(CatalogEntry).where(CatalogEntry.kind == "ceiling_finish", CatalogEntry.is_active.is_(True))
            )).all())
            finishes, parameters = resolve_preliminary_ceiling_finishes(
                architecture_snapshot, declared_architecture, systems,
                draft_systems=ceiling_references(draft) if draft else hip_preliminary.ceilings() if hip_rcp else None,
            )
            runtime_snapshot["architecture"] = {"ceiling_finishes": finishes}
            runtime_snapshot["preliminary_ceiling_parameter_register"] = parameters
            if hip_rcp:
                runtime_snapshot["hip_ceiling_review_version"] = 1
                runtime_snapshot["hip_ceiling_review"] = hip_preliminary.review(architecture_snapshot, finishes)
            economy = program.get("economical_design_requested") or {}
            if isinstance(economy, dict) and economy.get("value") is True:
                from app.services.calculators.preliminary_ceiling_catalog import resolve_preliminary_roof_insulation

                insulation = resolve_preliminary_roof_insulation(architecture_snapshot, parameters)
                if insulation:
                    runtime_snapshot["architecture"]["above_ceiling_insulation"] = insulation
        if isinstance(ceiling_targets, dict):
            from app.services.calculators.preliminary_ceiling_catalog import ceiling_target_fields

            finishes_by_room = {
                row["room_id"]: row for row in runtime_snapshot.get("architecture", {}).get("ceiling_finishes", [])
            }
            target_rows = []
            for room in architecture_snapshot["rooms"]:
                target_m = ceiling_targets.get(room["room_type"])
                if type(target_m) not in (int, float):
                    continue
                finish = finishes_by_room.get(room["id"])
                target_rows.append({
                    "room_id": room["id"], "room_type": room["room_type"], "target_m": target_m,
                    **({"target_source": ("draft_default" if room["room_type"] in runtime_snapshot["hip_ceiling_default_types"]
                                          else "brief")} if hip_rcp else {}),
                    **ceiling_target_fields(finish, target_m),
                })
            runtime_snapshot["brief_ceiling_targets"] = target_rows
            parking_rooms = {row["room_id"] for row in target_rows if row["room_type"] == "parking"}
            if parking_rooms:
                vehicle_height = (program.get("parking_vehicle_height_m") or {}).get("value")
                vehicle = {"height_m": vehicle_height, "source": "Brief vehicle overall height"}
                if vehicle_height is None:
                    vehicle = {
                        "name": "Toyota Corolla Altis HEV GR Sport (2023 catalogue)",
                        "length_m": 4.635, "width_m": 1.780, "height_m": 1.455,
                        "source": "https://www.toyota.co.th/media/product/series/download/Catalog_Corolla_Altis_2023.pdf#page=10",
                    }
                apertures = [
                    {"opening_id": opening["id"], "height_m": opening["height_m"]}
                    for opening in architecture_snapshot["openings"]
                    if opening["room_id"] in parking_rooms and opening.get("opening_subtype") == "vehicle_open_front"
                ]
                ceiling_heights = [row["modeled_height_m"] for row in target_rows
                                   if row["room_id"] in parking_rooms and row["modeled_height_m"] is not None]
                measured = [row["height_m"] for row in apertures] + ceiling_heights
                lowest_modeled = min(measured) if measured else None
                target_h = float(ceiling_targets["parking"])
                runtime_snapshot["brief_parking_clearance"] = {
                    "ceiling_target_m": target_h,
                    "ceiling_mode": declared_architecture.get("parking_ceiling_mode", "sheltered_ceiling"),
                    "vehicle": vehicle, "front_openings": apertures,
                    "lowest_modeled_opening_or_ceiling_m": lowest_modeled,
                    "ceiling_target_shortfall_m": (
                        round(max(0.0, target_h - float(lowest_modeled)), 3)
                        if lowest_modeled is not None else None
                    ),
                    "opening_height_shortfall_for_vehicle": any(row["height_m"] < vehicle["height_m"]
                                                               for row in apertures),
                    "status": "NEEDS_EVIDENCE",
                    "remaining_checks": ["continuous_vehicle_path", "beams_doors_and_services"],
                }
        wall_basis = build_brief_wall_thickness_basis(spec.spec_json, architecture_snapshot)
        if wall_basis is not None:
            runtime_snapshot["brief_wall_thickness_basis"] = wall_basis
        choices = declared_architecture.get("floor_material_by_use")
        if choices is None and has_fixed_frame(architecture_snapshot.get("pilot_layout")):
            choices = FLOOR_DEFAULTS
            runtime_snapshot["floor_material_basis"] = "ASSUMED"
        if choices is not None:
            runtime_snapshot.setdefault("architecture", {})["floor_material_by_use"] = deepcopy(choices)
            house_spec.setdefault("architecture", {})["floor_material_by_use"] = deepcopy(choices)
        from app.services.calculators.roof_design_first import resolve_residential_inputs

        residential_inputs=resolve_residential_inputs(
            architecture_snapshot,spec.spec_json.get("roof") or {},spec.spec_json.get("site") or {},
            floor_count=runtime_spec.floors.value,structure_type=runtime_spec.structure_type.value)
        if residential_inputs is not None:
            runtime_snapshot["residential_roof_design_inputs"]=deepcopy(residential_inputs)
            house_spec["residential_roof_design_inputs"]=deepcopy(residential_inputs)
        framing_basis = architecture_snapshot.get("roof_framing_draft_basis")
        framing_assumptions = []
        if framing_basis is not None:
            framing_assumptions = [row["statement"] for row in framing_basis["roofs"]]
        if framing_basis is not None or "roof_drainage_draft_basis" in architecture_snapshot:
            house_spec["architecture_geometry"] = deepcopy(architecture_snapshot)
        wall_assumptions = []
        if wall_datum_policy is not None:
            from app.services.calculators.wall_datum_source import (
                derive_wall_head_assemblies,
                measure_wall_head_contact,
                propose_preliminary_wall_heads,
                unresolved_wall_head_contacts,
            )

            runtime_snapshot["wall_datum_policy"] = wall_datum_policy
            runtime_snapshot["derived_wall_datum"] = deepcopy(architecture_snapshot["wall_datum_basis"])
            unresolved_heads = unresolved_wall_head_contacts(architecture_snapshot)
            has_explicit_heads = "wall_head_assemblies" in declared_architecture
            declarations = (declared_architecture["wall_head_assemblies"] if has_explicit_heads else
                propose_preliminary_wall_heads(architecture_snapshot)
                            if two_storeys and preliminary_wall_catalog is not None else [])
            if declarations or has_explicit_heads:
                architecture_snapshot["wall_head_assemblies"] = derive_wall_head_assemblies(architecture_snapshot, declarations)
            heads_by_id = {row["wall_id"]: row for row in architecture_snapshot.get("wall_head_assemblies", {}).get("assemblies", [])}
            runtime_snapshot["unresolved_wall_head_contacts"] = [row for row in unresolved_heads if row["wall_id"] not in heads_by_id]
            if any("movement_joint_design" in row for row in heads_by_id.values()):
                walls_by_id = {wall["id"]: wall for wall in architecture_snapshot["walls"]}
                runtime_snapshot["preliminary_wall_head_parameter_register"] = [
                    {"wall_id": row["wall_id"], "assembly_code": row["assembly_code"],
                     "source_ref": row["product_detail_ref"], **row["movement_joint_design"],
                     "contact_takeoff": measure_wall_head_contact(walls_by_id[row["wall_id"]], row)}
                    for row in heads_by_id.values() if "movement_joint_design" in row
                ]
            house_spec["architecture_geometry"] = deepcopy(architecture_snapshot)
            wall_assumptions.append(architecture_snapshot["wall_datum_basis"]["statement"])
        if foundation_policy is not None:
            runtime_snapshot["foundation_policy"] = foundation_policy
            house_spec["foundation_policy"] = foundation_policy
            house_spec["architecture_geometry"] = deepcopy(architecture_snapshot)
        floor_assumptions = []
        if floor_plate_policy is not None:
            runtime_snapshot["floor_plate_policy"] = floor_plate_policy
            house_spec["architecture_geometry"] = deepcopy(architecture_snapshot)
            for floor in architecture_snapshot["floors"]:
                source = floor["floor_plate_source"]
                statement = (f"Floor {floor['floor_number']}: preliminary net slab area {source['net_area_m2']:.6f} m2 "
                    "from source rooms/walls/landings minus upper stair voids; engineer review required.")
                floor_assumptions.append({"floor_id": floor["id"], "source_rule": floor_plate_policy,
                    "net_area_m2": source["net_area_m2"], "profile_sha256": source["profile_sha256"],
                    "statement": statement})
            runtime_snapshot["derived_floor_assumptions"] = floor_assumptions
        selected = (initial_snapshot or {}).get("preliminary_basis")
        if hook_rule := (initial_snapshot or {}).get("edge_hook_rule"):
            house_spec["civil"] = {**(house_spec.get("civil") or {}), "edge_hook_rule": hook_rule}
            runtime_snapshot["edge_hook_rule"] = hook_rule
            runtime_snapshot["civil"] = deepcopy(house_spec["civil"])
        soil_basis = (initial_snapshot or {}).get("draft_soil_basis")
        if selected or soil_basis:
            from app.services.runtime_spec import apply_draft_soil, apply_regional_soil

            # A run created before the soil rule keeps the soil of its price selection.
            note = apply_draft_soil(house_spec, soil_basis) if soil_basis else apply_regional_soil(house_spec, selected or {})
            if soil_basis:
                runtime_snapshot["draft_soil_basis"] = deepcopy(soil_basis)
            if note:
                runtime_snapshot["civil"] = deepcopy(house_spec["civil"])
                wall_assumptions.append(note)
        if selected:
            runtime_snapshot["preliminary_basis"] = deepcopy(selected)
        elif draft:
            # A paid price book must not remove the draft panel from the coordination review.
            # Never change the bound price book here.
            from app.services.calculators.estimate_reference import preliminary_basis

            selected = preliminary_basis("central_bkk", "thai_standard_plugon")
            selected["panel"] = deepcopy(draft["lp1_reference"])
            runtime_snapshot["preliminary_basis"] = deepcopy(selected)
        price_cache: dict[tuple[str, str, str, str], tuple[CatalogEntry, float, dict[str, Any]] | ValueError] = {}
        if (run.price_book_id is not None
                and (architecture_snapshot.get("pilot_layout") or {}).get("frame_study") == "fixed-frame-1217-v1"):
            from app.services.sanitary_fixture_profile import FIXTURE_REFERENCES, fixture_reservation
            from app.services.sanitary_products import freeze_products, product_envelope, selected_codes

            reservations = {}
            for fixture_kind in FIXTURE_REFERENCES:
                fixture_code = f"SAN-FIXTURE-{fixture_kind.upper()}"
                cache_id = ("sanitary", fixture_kind, fixture_code, "each")
                try:
                    fixture_price = await _resolve_boq_catalog_price(
                        db, price_book_id=run.price_book_id,
                        boq_entry=dict(discipline="sanitary", kind=fixture_kind, catalog_code=fixture_code, unit="each"),
                    )
                except ValueError as error:
                    # The takeoff will surface the lookup error only for fixtures actually used.
                    price_cache[cache_id] = error
                    continue
                price_cache[cache_id] = fixture_price
                envelope = fixture_reservation(fixture_kind, fixture_price[2])
                if envelope:
                    reservations[fixture_kind] = envelope
            chosen = selected_codes(runtime_snapshot.get("brief_configuration"))
            if chosen:
                rows = (await db.execute(select(CatalogEntry).where(CatalogEntry.code.in_(chosen.values())))).scalars()
                products = freeze_products(chosen, [
                    {"code": row.code, "kind": row.kind, "is_active": row.is_active, "data": row.data} for row in rows])
                runtime_snapshot["sanitary_products"] = products
                for fixture_kind, chosen_product in products.items():
                    # The reference model keeps its measured connection points.
                    if chosen_product["model"] != (reservations.get(fixture_kind) or {}).get("product", {}).get("model"):
                        reservations[fixture_kind] = product_envelope(fixture_kind, chosen_product)
            runtime_snapshot["fixture_reservations"] = reservations
        if (architecture_snapshot.get("pilot_layout") or {}).get("frame_study") == "fixed-frame-1217-v1":
            from app.services.calculators.sanitary_wall_layout import RULE as WALL_LAYOUT_RULE

            # Freeze the layout rule in this Run. A Run without the key keeps its first layout.
            runtime_snapshot["sanitary_layout_rule"] = WALL_LAYOUT_RULE["rule_id"]
        runtime_snapshot["mep_design_basis"] = build_mep_design_basis(runtime_snapshot)
        house_spec["electrical_spatial_source"] = deepcopy(
            runtime_snapshot["mep_design_basis"]["electrical_spatial_source"]
        )
        from app.services.calculators.entry_porch import entry_light

        porch_light = entry_light(architecture_snapshot)
        if porch_light:
            # New Runs only. A Run without this record keeps its first light count.
            house_spec["entry_light"] = runtime_snapshot["entry_light"] = {
                key: porch_light[key] for key in ("schema", "room_id", "floor_id", "door_id")}
        house_spec["sanitary_spatial_source"] = deepcopy(
            runtime_snapshot["mep_design_basis"]["sanitary_spatial_source"]
        )
        source_assumptions = list((await db.execute(select(Assumption).where(
            Assumption.project_spec_id == run.spec_id).order_by(Assumption.field_path, Assumption.id))).scalars())
        runtime_snapshot["source_assumptions"] = [{
            "id": str(row.id), "project_spec_id": str(row.project_spec_id),
            "field_path": row.field_path, "assumption_text": row.assumption_text,
            "source": row.source, "status": row.status,
            "confidence": float(row.confidence) if row.confidence is not None else None,
        } for row in source_assumptions]
        # BOQ counts doors/windows from the same immutable geometry consumed by
        # PDF and DXF. The calculator never synthesizes openings independently.
        house_spec["openings"] = list(architecture_snapshot.get("openings", []))
        run.assumptions = [*runtime_spec.assumptions(), *[row["statement"] for row in floor_assumptions],
                           *wall_assumptions, *framing_assumptions]
        await db.flush()

        # ── 5. Run calculator engine ─────────────────────────────────────
        from app.services.calculators.orchestrator import (
            HouseCalculationResult,
            calculate_house,
        )

        if ((architecture_snapshot.get("pilot_layout") or {}).get("frame_study") == "fixed-frame-1217-v1"
                and not any(load.get("type") in {"pump", "water_pump"}
                            for load in (house_spec.get("electrical") or {}).get("loads") or []
                            if isinstance(load, dict))):
            from app.services.calculators.pump_duty import EDITION as pump_edition

            house_spec["pump_curve_edition"] = runtime_snapshot["pump_curve_edition"] = pump_edition
        finishes_for_cooling = (runtime_snapshot.get("architecture") or {}).get("ceiling_finishes")
        if finishes_for_cooling and (architecture_snapshot.get("pilot_layout") or {}).get("frame_study") == "fixed-frame-1217-v1":
            from app.services.calculators.equipment_selection import EDITION as equipment_edition

            house_spec["equipment_edition"] = runtime_snapshot["equipment_edition"] = equipment_edition
            house_spec["architecture_geometry"] = deepcopy(architecture_snapshot)
            house_spec["cooling_finishes"] = finishes_for_cooling
        if finishes_for_cooling and has_fixed_frame(architecture_snapshot.get("pilot_layout")) and (
                (runtime_snapshot.get("brief_configuration") or {}).get("pilot_area_ledger")):
            # The room ventilation review sizes the fans before the circuits and the panel are chosen.
            house_spec["mechanical_source"] = {
                "snapshot": {key: runtime_snapshot[key] for key in (
                    ARCHITECTURE_SNAPSHOT_KEY, "brief_configuration", "architecture")},
                "run_id": str(run.id), "spec_id": str(run.spec_id),
            }
        calc_result: HouseCalculationResult = await calculate_house(house_spec)
        # The Run already keeps this snapshot, so the result rows do not store it again.
        house_spec.pop("mechanical_source", None)
        calc_dict = calc_result.to_dict()
        _raise_for_blocking_calculation_errors(calc_dict)
        if foundation_policy is not None:
            _require_foundation_basis(calc_dict)
            aligned_geometry, foundation_assumption = await asyncio.to_thread(
                align_preliminary_foundations,
                architecture_snapshot,
                calc_dict["civil"],
                foundation_policy,
            )
            if has_level2_wall_catalog and not aligned_geometry["ancillary_geometry"]["grade_beams"]:
                from app.services.calculators.grade_beam_source import (
                    grade_beam_bearing_screen, grade_beam_service_reactions, propose_grade_beams,
                )

                civil = calc_dict["civil"]
                profile = civil["calculation_profile"]
                beam_design = await asyncio.to_thread(propose_grade_beams, aligned_geometry, profile)
                aligned_geometry["grade_beam_design"] = beam_design
                aligned_geometry["ancillary_geometry"]["grade_beams"] = beam_design["beams"]
                runtime_snapshot["preliminary_grade_beam_parameter_register"] = [
                    {"source_id": beam["id"], **beam["properties"]} for beam in beam_design["beams"]
                ]
                calc_dict["civil"]["warnings"].extend(beam_design["findings"])
                if beam_design["beams"]:
                    def _screen_grade_beams() -> dict[str, Any]:
                        realign_preliminary_footings_for_grade_beams(
                            aligned_geometry, foundation_assumption,
                            building_service_kn=civil["total_dead_load_kn"] + civil["total_live_load_kn"],
                            reactions_by_pad=grade_beam_service_reactions(beam_design["beams"]),
                            concrete_weight_kn_m3=profile["reinforced_concrete_unit_weight_kn_m3"],
                        )
                        screen: dict[str, Any] = grade_beam_bearing_screen(
                            aligned_geometry, beam_design["beams"], profile, civil["total_dead_load_kn"],
                            civil["total_live_load_kn"], civil["footing"]["soil_bearing_kpa"],
                        )
                        return screen

                    bearing = await asyncio.to_thread(_screen_grade_beams)
                    aligned_geometry["grade_beam_bearing_screen"] = bearing
                    calc_dict["civil"]["grade_beam_bearing_screen"] = bearing
                    runtime_snapshot["preliminary_grade_beam_bearing_parameter_register"] = bearing
                    exceeded = [row for row in bearing["rows"] if row["exceeds_assumed_bearing"]]
                    if exceeded:
                        peak = max(row["average_service_pressure_kpa"] for row in exceeded)
                        civil["warnings"].append(
                            f"Draft grade-beam bearing screen: {len(exceeded)}/{len(bearing['rows'])} pads "
                            f"above the assumed {bearing['assumed_allowable_bearing_kpa']:g} kPa; "
                            f"peak {peak:g} kPa. Engineer review required."
                        )
                    calc_dict["civil"]["warnings"].append(
                        "Preliminary grade-beam gravity screen. Confirm load allocation, foundation reactions, joint levels, "
                        "reinforcement anchorage and settlement before construction."
                    )
            runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = aligned_geometry
            runtime_snapshot["derived_foundation_assumption"] = foundation_assumption
            house_spec["architecture_geometry"] = deepcopy(aligned_geometry)
            calc_dict["civil"]["foundation_concrete_volume_m3"] = foundation_assumption["concrete_volume_m3"]
            calc_dict["civil"]["warnings"].append(foundation_assumption["statement"])
            run.assumptions = [*run.assumptions, foundation_assumption["statement"]]
        if civil_method_version == "TH_RESIDENTIAL_RC_LEVEL2/2":
            from app.services.calculators.civil_v2 import run_civil_v2_pipeline
            from app.services.calculators.province_basis import reference_wind_kpa
            from app.services.calculators.civil_v2.framing_load_path import OPENING_GRID_SOURCE

            v2_geometry_src = runtime_snapshot.get(ARCHITECTURE_SNAPSHOT_KEY)
            if isinstance(v2_geometry_src, dict) and v2_geometry_src.get("floors"):
                coordination = [row for row in source_assumptions if row.field_path == OPENING_GRID_SOURCE]
                if coordination:
                    if len(coordination) != 1 or coordination[0].source != "design_rule":
                        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: ambiguous opening coordination grid")
                    grid_source = json.loads(coordination[0].assumption_text)
                    if not isinstance(grid_source, dict):
                        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: malformed opening coordination grid")
                    v2_geometry_src["opening_framing_coordination"] = grid_source
                san_tank = (calc_dict.get("sanitary") or {}).get("tank") or {}
                tank_vol_l = float(san_tank.get("rounded_volume_l") or san_tank.get("volume_l") or 0.0)
                sol_res = calc_dict.get("solar") or {}
                sol_panels = int(sol_res.get("panel_count") or 0) if sol_res.get("installed") else 0
                hvac_wt = float((calc_dict.get("hvac") or {}).get("outdoor_unit_weight_kg") or 0.0)
                roof_inputs = runtime_snapshot.get("residential_roof_design_inputs") or {}
                wind_ref = roof_inputs.get("wind_reference") if isinstance(roof_inputs, dict) else None
                wind_kpa = (
                    float(wind_ref["value_kn_m2"])
                    if isinstance(wind_ref, dict) and wind_ref.get("value_kn_m2") is not None
                    else reference_wind_kpa(spec.spec_json.get("site"))
                )
                v2_out = await asyncio.to_thread(
                    run_civil_v2_pipeline,
                    # The calculator payload has no site section. The roof wind reads the province from it.
                    spec={**house_spec, "site": spec.spec_json.get("site")},
                    architecture_geometry=v2_geometry_src,
                    water_tank_volume_l=tank_vol_l,
                    solar_panel_count=sol_panels,
                    hvac_outdoor_unit_weight_kg=hvac_wt,
                    outdoor_units=(calc_dict.get("hvac") or {}).get("outdoor_units"),
                    roof_wind_pressure_kn_m2=wind_kpa,
                    prepare_draft_frame=framing_declaration is None and bool(v2_geometry_src.get("hip_drainage_rule")),
                )
                runtime_snapshot["civil_method_version"] = civil_method_version
                runtime_snapshot["formwork_scope_version"] = 1
                runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = v2_out["updated_geometry"]
                calc_dict["civil"]["civil_v2"] = v2_out["civil_v2"]
                if v2_out["roof_frame"] is not None:
                    runtime_snapshot["hip_roof_framing"] = v2_out["roof_frame"]
        pilot_layout = architecture_snapshot.get("pilot_layout") or {}
        plumbing = calc_dict.get("sanitary") or {}
        if runtime_snapshot.get("sanitary_layout_rule"):
            from app.services.sanitary_fixture_bodies import freeze_layout

            final_columns = (runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY].get("ancillary_geometry") or {}).get("columns_v2")
            if final_columns:
                from app.services.calculators.sanitary_placement import fit_counters_to_columns

                fit_counters_to_columns(plumbing.get("fixtures") or [],
                                        runtime_snapshot["mep_design_basis"]["sanitary_spatial_source"], final_columns)
            # Every view of this Run draws these bodies instead of its own bathroom furniture.
            fixture_layout = freeze_layout(plumbing.get("fixtures") or [], str(run.id))
            if fixture_layout is not None:
                from app.services.sanitary_products import hot_water_choice

                runtime_snapshot["sanitary_layout"] = fixture_layout
                hot_water = hot_water_choice(runtime_snapshot.get("brief_configuration"))
                if hot_water is not None:
                    runtime_snapshot["hot_water_study"] = hot_water
        if (has_fixed_frame(pilot_layout)
                and not (architecture_snapshot.get("ancillary_geometry") or {}).get("riser_zones")
                and not any(plumbing.get(key) for key in ("riser_zones", "pipe_routes", "route_measurements"))
                and not (plumbing.get("route_constraints") or {}).get("wastewater_terminal")):
            from app.services.calculators.pipe_dimensions import PROFILE as pipe_profile

            runtime_snapshot["pipe_dimension_profile"] = pipe_profile
            runtime_snapshot["site_drain_lane_version"] = 1
            from app.services.sanitary_site_parts import frozen_choice

            runtime_snapshot["site_parts"] = frozen_choice(runtime_snapshot.get("brief_configuration"))
            if any(runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY].get(key)
                   for key in ("hip_drainage_rule", "roof_draft_design_basis")):
                runtime_snapshot["rain_pipe_dimension_profile"] = pipe_profile
            runtime_snapshot["supply_main_nominal_mm"] = plumbing["route_constraints"]["main_supply_diameter_mm"]
        if pilot_layout.get("archetype_id") == "SC-2F-HIP":
            from app.services.pilot_area_ledger import verify_hip_plan
            from app.services.pilot_stack_review import common_wc_axis

            runtime_snapshot["hip_plan_review"] = verify_hip_plan(
                runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY], pilot_config["pilot_area_ledger"]
            )
            draft_axis = common_wc_axis(runtime_snapshot, calc_dict.get("sanitary") or {},
                                        screen_vent=True, clear_footings=True)
            if draft_axis is not None:
                runtime_snapshot["pilot_wc_axis"] = draft_axis
        if (draft and pilot_layout.get("archetype_id") == "SC-1F-MUJI"
                and pilot_layout.get("frame_study") == "fixed-frame-1217-v1"):
            runtime_snapshot["muji_quantity_review_version"] = 1
            runtime_snapshot["muji_light_review_version"] = 1
        roof_boxed = False
        if (pilot_layout.get("archetype_id") == "SC-2F-HIP"
                and pilot_layout.get("frame_study") == "fixed-frame-1217-v1"):
            hip_geometry = runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY]
            if hip_rcp:
                hip_preliminary.coordinate(hip_geometry, runtime_snapshot, declared_architecture)
                roof_boxed = True
            runtime_snapshot["hip_quantity_review_version"] = 1
            runtime_snapshot["hip_placement_review_version"] = 1
            runtime_snapshot["hip_envelope_takeoff_version"] = 1
            runtime_snapshot["hip_terrace_review_version"] = 1
            runtime_snapshot["hip_pump_review_version"] = 1
        if not roof_boxed and runtime_snapshot.get("civil_method_version") and isinstance(
                runtime_snapshot.get(ARCHITECTURE_SNAPSHOT_KEY), dict):
            from app.services.calculators.roof_beam_boxes import box_roof_beams

            # Every other house: the roof frame exists only now, after its ceilings were set.
            box_roof_beams(runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY], runtime_snapshot)
        if runtime_snapshot.get("hip_roof_framing") or (draft and architecture_snapshot.get("roof_draft_design_basis")):
            runtime_snapshot["roof_review_version"] = 1
        if runtime_snapshot.get("pipe_dimension_profile"):
            from app.services.bim_lapin.pilot_pipe_study import VERSION as pipe_study_version

            runtime_snapshot["pilot_pipe_study_version"] = pipe_study_version
            from app.services.sanitary_route_design import HIP_VERSION, VERSION as route_design_version

            runtime_snapshot["sanitary_route_design_version"] = (
                HIP_VERSION if is_multi_storey(runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY]) else route_design_version)
        if draft and "brief_parking_clearance" in runtime_snapshot:
            from app.services.muji_preliminary import review_carport_section

            runtime_snapshot["brief_parking_clearance"]["muji_section"] = review_carport_section(
                runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY], runtime_snapshot["muji_plan_review"], draft,
            )
        runtime_snapshot["takeoff_review_version"] = 1
        from app.services.generators.unbilled_work import VERSION as unbilled_work_version

        runtime_snapshot["unbilled_work_version"] = unbilled_work_version
        from app.services.calculators.solar_reserve import VERSION as solar_reserve_version

        runtime_snapshot["solar_reserve_version"] = solar_reserve_version

        # Materialize the same geometry-enriched calculation snapshot that
        # document generators consume.  This prevents typed DB rows and export
        # artifacts from carrying different route-length / voltage-drop bases.
        from app.services.mep_geometry_enrichment import (
            enrich_mep_calculations_with_geometry,
        )

        room_boundary_vertices = architecture_geometry.boundaries
        room_payload = [
            {
                "id": str(room.id),
                "room_code": room.room_code,
                "name": room.name,
                "type": room.room_type,
                "floor_number": int(room.floor.floor_number) if room.floor else 1,
                "floor_id": str(room.floor_id),
                "width": float(room.width_m) if room.width_m is not None else None,
                "length": float(room.length_m) if room.length_m is not None else None,
                "area_sqm": float(room.area_sqm) if room.area_sqm is not None else None,
            }
            for room in rooms
        ]
        from app.services.electrical_placement_model import locate_main_panel
        from app.services.pilot_layout import rooms_by_slot

        electrical = calc_dict.get("electrical")
        architecture = runtime_snapshot.get(ARCHITECTURE_SNAPSHOT_KEY) or {}
        from app.services.calculators import hip_panel
        from app.services.mep_design_basis import has_explicit_panel

        saved_panel = (spec.spec_json.get("program") or {}).get("panel_profile")
        hip_draft = (hip_fixed and isinstance(electrical, dict) and bool(electrical.get("circuits"))
                     and not (saved_panel.get("value") if isinstance(saved_panel, dict) else saved_panel)
                     and not has_explicit_panel(electrical, runtime_snapshot["mep_design_basis"]))
        hip_auto = hip_draft and not selected
        if selected and isinstance(electrical, dict) and electrical.get("circuits"):
            from app.services.calculators import din_panel
            from app.services.calculators.estimate_reference import THREE_PHASE_PANEL, preliminary_basis
            from app.services.mep_design_basis import apply_preliminary_panel

            if (initial_snapshot or {}).get("auto_panel") and electrical.get("phase_count") == 3:
                # The plug-on load center has no 6 A RCBO, so it cannot take the branches of this house. Without an
                # owner's choice the drawn DIN rail panel serves with a regional price table as it does without one.
                hip_auto = hip_draft and hip_panel.layout(electrical) is not None
                selected = preliminary_basis(
                    selected["region"]["region_code"], hip_panel.PROFILE if hip_auto else THREE_PHASE_PANEL)
                runtime_snapshot["preliminary_basis"] = selected
                runtime_snapshot["mep_design_basis"] = build_mep_design_basis(runtime_snapshot)
            elif (draft and draft.get("lp1_candidate") == din_panel.PROFILE
                  and (initial_snapshot or {}).get("auto_panel", True)
                  and not _brief_panel_profile(spec.spec_json)
                  and not has_explicit_panel(electrical, runtime_snapshot["mep_design_basis"])
                  and din_panel.matches(electrical)):
                selected = preliminary_basis(selected["region"]["region_code"], din_panel.PROFILE)
                runtime_snapshot["preliminary_basis"] = selected
                runtime_snapshot["mep_design_basis"] = build_mep_design_basis(runtime_snapshot)
            if not hip_auto:
                apply_preliminary_panel(electrical, runtime_snapshot["mep_design_basis"])
        # Automatic panel selection can rebuild the basis. Freeze the resolved
        # JSONB value before device planning and the independent stair hash check.
        run.input_snapshot = deepcopy(runtime_snapshot)
        rules = runtime_snapshot["mep_design_basis"]["effective_rules"]["electrical"]
        if isinstance(electrical, dict) and electrical.get("circuits") and architecture:
            panel_id = str(electrical.get("panel_id") or electrical.get("panel") or rules["default_panel_id"])
            columns = ((calc_dict.get("civil") or {}).get("civil_v2") or {}).get("columns") or []
            # Select a clear wall with the enclosure that is reviewed below, before the
            # origin is frozen and used by geometry enrichment and the materializer.
            envelope = selected if electrical.get("preliminary_panel") else None
            reference_profile = None
            space_review = runtime_snapshot.get("panel_space_review_version") == 1
            hip_review = runtime_snapshot.get("hip_placement_review_version") == 1
            if (not envelope and electrical.get("phase_count") in (1, 3)
                    and (space_review or (hip_review and panel_id == "LP-1"))):
                from app.services.calculators.estimate_reference import THREE_PHASE_PANEL, preliminary_basis

                # Reserve physical space without changing any price or soil rule.
                if hip_auto and electrical["phase_count"] == 3:
                    envelope = hip_panel.envelope()
                else:
                    envelope = preliminary_basis(
                        "central_bkk", THREE_PHASE_PANEL if electrical["phase_count"] == 3 else "thai_standard_plugon")
                reference_profile = envelope["panel_profile"]
            panel = locate_main_panel(
                rooms=rooms_by_slot(room_payload, runtime_snapshot), architecture=architecture, panel_id=panel_id,
                panel_choice=envelope,
                column_coords=[(float(col["x_m"]), float(col["y_m"])) for col in columns
                               if isinstance(col, dict) and "x_m" in col and "y_m" in col],
            )
            if panel is not None:
                if envelope and reference_profile:
                    panel["coordination_reference"] = {
                        "status": "REFERENCE_ONLY", "installation_verified": False,
                        "profile": reference_profile, "source_sha256": envelope["sha256"],
                        "dimensions_mm": envelope["panel"]["dimensions_mm"],
                        "source": envelope["panel"].get("source"),
                        "model": envelope["panel"]["model"],
                        "layout": envelope["panel"]["panel_layout"],
                        "manufacturer_source": envelope["panel"].get("manufacturer_source"),
                        "main_protection": "NEEDS_EVIDENCE",
                    }
                if envelope:
                    from app.services.electrical_placement_model import review_panel_space

                    panel["placement_review"] = review_panel_space(
                        panel, architecture, envelope,
                        detail_sweeps=space_review or hip_review,
                    )
                    if "mounting_center_above_floor_m" in panel["placement_review"]:
                        panel.update(
                            mounting_height_m=panel["placement_review"]["mounting_center_above_floor_m"],
                            mounting_height_status="derived_preliminary",
                            mounting_height_basis=f"preliminary_panel:{envelope['panel_profile']}",
                        )
                    if panel["placement_review"]["status"] == "review_obstruction":
                        electrical.setdefault("warnings", []).append(
                            "ตรวจตำแหน่งตู้ไฟและสิ่งกีดขวางในพื้นที่ทำงานก่อนติดตั้ง"
                            + (" · HOLD ไม่มีผนังชั้นล่างที่ว่างพอตามขนาดตู้อ้างอิง" if space_review else "")
                        )
                        zones = panel["placement_review"].get("door_swing_zones")
                        if zones:
                            names = {"cabinet": "ตัวตู้", "working_space": "พื้นที่ทำงานหน้าตู้"}
                            conflict = "และ".join(names[z] for z in zones)
                            electrical["warnings"].append(
                                f"วงเปิดประตูทับ{conflict} {panel_id} ตามขนาดอ้างอิง คงตำแหน่งเดิมไว้รอตรวจ"
                            )
                    elif space_review and panel["placement_review"]["status"] == "needs_data":
                        electrical.setdefault("warnings", []).append(
                            "ยังยืนยันพื้นที่ว่างหน้าตู้ไฟไม่ได้ ข้อมูลผนังหรือเสาชั้นล่างไม่ครบ · HOLD"
                        )
                electrical["service_panel_placement"] = panel

        from app.services.mep_materializer import (
            branch_devices,
            equipment_beside_pipes,
            equipment_pipe_zones,
            plan_electrical_devices,
        )

        prepared = None
        pipes = None
        route_geometry: dict[str, Any] = {"room_boundary_vertices": room_boundary_vertices}
        if (isinstance(electrical, dict) and electrical.get("circuits")
                and (runtime_snapshot.get("muji_light_review_version") or runtime_snapshot.get("hip_placement_review_version"))
                and (electrical.get("service_panel_placement") or {}).get("mounting_height_m") is not None):
            # Routing takes tens of seconds for a two-storey house. Every other request waits for the event loop.
            prepared = await asyncio.to_thread(
                plan_electrical_devices, run, list(rooms), room_boundary_vertices, calc_dict)
            devices = branch_devices(prepared[0], list(rooms))
            runtime_snapshot["branch_route_version"] = 2 if runtime_snapshot.get("equipment_edition") else 1
            electrical["branch_route_version"] = runtime_snapshot["branch_route_version"]
            if electrical["branch_route_version"] == 2:
                from app.services.calculators.branch_route import unresolved_terminals

                gaps = unresolved_terminals(devices)
                if gaps:
                    electrical["unresolved_terminals"] = gaps
                    runtime_snapshot["unresolved_terminals"] = deepcopy(gaps)
            from app.services.calculators.branch_route import ceiling_run_levels
            from app.services.calculators.roof_beam_boxes import roof_beam_bodies

            run_levels = ceiling_run_levels(
                devices, electrical["service_panel_placement"], architecture["floors"], roof_beam_bodies(architecture))
            if run_levels:
                from app.services.calculators.conduit_detour import freeze_obstacles
                from app.services.mep_materializer import draft_pipes

                electrical["branch_run_levels"] = run_levels
                pipes = await asyncio.to_thread(
                    draft_pipes, run, list(rooms), room_boundary_vertices, calc_dict, prepared[1])
                if pipes:
                    zones = equipment_pipe_zones(pipes.axes, list(rooms), architecture["floors"], run_levels)
                    if equipment_beside_pipes(prepared, pipes, zones):
                        # The pipes only keep clear of switches, outlets and fans, so the other equipment moves.
                        prepared = await asyncio.to_thread(
                            plan_electrical_devices,
                            run, list(rooms), room_boundary_vertices, calc_dict, pipe_zones=zones)
                        devices = branch_devices(prepared[0], list(rooms))
                        if left := equipment_beside_pipes(prepared, pipes, zones):
                            # The pipes were drawn around the first places. Draw them again around the final ones.
                            redrawn = await asyncio.to_thread(
                                draft_pipes, run, list(rooms), room_boundary_vertices, calc_dict, prepared[1])
                            if redrawn and len(equipment_beside_pipes(prepared, redrawn, equipment_pipe_zones(
                                    redrawn.axes, list(rooms), architecture["floors"], run_levels))) < len(left):
                                pipes = redrawn
                # The frame has already lowered the ceilings at its beams, so these are the final levels.
                electrical["branch_obstacles"] = freeze_obstacles(
                    architecture, pipes.axes if pipes else [],
                    (runtime_snapshot.get("architecture") or {}).get("ceiling_finishes") or [],
                    runtime_snapshot.get("preliminary_ceiling_parameter_register") or [])
            route_geometry.update(branch_devices=devices, floors=architecture["floors"])
        calc_dict = await asyncio.to_thread(
            enrich_mep_calculations_with_geometry,
            calc_dict,
            rooms=room_payload,
            geom_data=route_geometry,
        )
        calc_dict = _attach_calculation_evidence(calc_dict, runtime_snapshot)
        if hip_auto:
            hip_panel.apply(calc_dict["electrical"])

        from app.services.mep_materializer import materialize_mep_results, read_electrical_coordination

        mep_counts = await materialize_mep_results(
            db,
            design_run=run,
            rooms=list(rooms),
            room_boundary_vertices=room_boundary_vertices,
            calc_results=calc_dict,
            design_basis_hash=runtime_snapshot["mep_design_basis"]["design_basis_hash"],
            prepared=prepared, pipes=pipes,
        )

        if isinstance(electrical, dict):
            coordination_devices = await read_electrical_coordination(db, run.id)
            if coordination_devices:
                calc_dict["electrical"]["coordination_devices"] = coordination_devices
                if (runtime_snapshot.get("muji_light_review_version") or runtime_snapshot.get("hip_stair_clearance")):
                    from app.services.calculators.lighting_review import review_lighting

                    calc_dict["electrical"]["lighting_review"] = review_lighting(
                        runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY], calc_dict["electrical"],
                    )
                    if runtime_snapshot.get("equipment_edition"):
                        runtime_snapshot["luminaire_budget_version"] = 1
                    from app.services.communication_layout import communication_layout
                    from app.services.electrical_choices import surge_protection

                    frame = ((calc_dict.get("civil") or {}).get("civil_v2") or {}).get("columns") or []
                    points = communication_layout(
                        runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY], coordination_devices, run_id=str(run.id),
                        columns=[(float(c["x_m"]), float(c["y_m"])) for c in frame
                                 if isinstance(c, dict) and "x_m" in c and "y_m" in c],
                        run_levels=calc_dict["electrical"].get("branch_run_levels"),
                        obstacles=calc_dict["electrical"].get("branch_obstacles"),
                        circuits=calc_dict["electrical"].get("circuits") or [],
                    )
                    surge = surge_protection(calc_dict["electrical"])
                    if surge:
                        calc_dict["electrical"]["surge_protection"] = surge
                    if points:
                        calc_dict["electrical"]["communication_layout"] = points
                        waiting = [points["missing"]] if points.get("missing") else [
                            row["reason"] for row in points["gaps"]]
                        calc_dict["electrical"].setdefault("warnings", []).append(
                            "จุดอินเทอร์เน็ต ทีวี WiFi และกล้องเป็นแบบร่างใน E4 งบไม่รวมตัวกล้อง เครื่องบันทึก และเครื่อง WiFi"
                            + (" · ยังวางไม่ได้ " + ", ".join(waiting) if waiting else ""))

        if prepared:
            from app.services.calculators.branch_route import verify_branch_routes

            verify_branch_routes(calc_dict["electrical"], architecture, runtime_snapshot)

        # ── 6. Persist CalcResult for each discipline ────────────────────
        all_warnings: list[str] = [*[row["statement"] for row in floor_assumptions], *wall_assumptions]
        if runtime_snapshot.get("unresolved_terminals"):
            all_warnings.append("ไม่มีระดับอุปกรณ์อ้างอิง แยกวงจรที่ยังวัดระยะสายไม่ได้ "
                                + ", ".join(runtime_snapshot["unresolved_terminals"]))
        lighting_review = (calc_dict.get("electrical") or {}).get("lighting_review")
        if lighting_review:
            all_warnings.append(
                f"แสงตรงที่พื้นต่ำกว่าเกณฑ์อ้างอิง {len(lighting_review['below_target'])} เขต "
                f"พื้นที่ไม่มีโคมในทะเบียน {len(lighting_review['unlit_zones'])} เขต "
                "ใช้ไฟล์ IES ตามรุ่นหรือประมาณจากมุมกระจายแสง ยังไม่รวมเงาบัง แสงสะท้อนและไฟเฉพาะงาน"
            )
        if runtime_snapshot.get("hip_placement_review_version") == 1:
            all_warnings.append(
                "ระดับโคมที่ยังไม่มีแบบฝ้าอ้างอิงเป้าหมายของบัญชีฝ้าร่าง จำกัดด้วยท้องชิ้นส่วนเหนือจุดติดตั้ง "
                "โคมระเบียงวางตามแนวชายคาที่คลุมจริง เผื่อศูนย์โคมจากขอบ 150 มม. ในแบบร่าง "
                "ตรวจจุดยึด รุ่นโคมภายนอก ระยะเหนือบันได และพื้นที่ติดตั้งตู้ LP-1 กับแบบจริงก่อนใช้งาน"
            )
        carport = runtime_snapshot.get("brief_parking_clearance", {}).get("muji_section")
        if carport:
            from app.services.muji_preliminary import carport_warnings

            all_warnings.extend(carport_warnings(carport))
        if foundation_policy is not None:
            all_warnings.append(runtime_snapshot["derived_foundation_assumption"]["statement"])
        calc_results_created: dict[str, CalcResult] = {}
        discipline_ids: dict[str, uuid.UUID] = {}
        calc_duration_ms: dict[str, int] = {}

        for disc_name, db_disc_name in _DISCIPLINE_MAP.items():
            disc_data = calc_dict.get(disc_name, {})
            if not isinstance(disc_data, dict):
                disc_data = {}

            disc_warnings: list[Any] = disc_data.get("warnings", [])
            if isinstance(disc_warnings, list):
                for w in disc_warnings:
                    all_warnings.append(f"[{disc_name}] {w}")

            # Determine room_id/floor_id — use first room as sentinel or
            # project-level placeholder
            room_id: uuid.UUID | None = None
            floor_id: uuid.UUID | None = None
            if rooms:
                room_id = rooms[0].id
                floor_id = rooms[0].floor_id

            # Estimate duration per discipline (orchestrator only gives total)
            disc_ms = int(calc_dict.get("duration_ms", 0) / max(len(_DISCIPLINE_MAP), 1))

            cr = CalcResult(
                design_run_id=run.id,
                project_id=run.project_id,
                room_id=room_id or uuid.uuid4(),
                floor_id=floor_id or uuid.uuid4(),
                discipline=db_disc_name,
                calculator_name=f"orchestrator.{disc_name}",
                source_table="design_runs",
                source_id=run.id,
                input_data=house_spec,
                output_data=disc_data,
                warnings=disc_warnings if isinstance(disc_warnings, list) else [],
                duration_ms=disc_ms,
            )
            db.add(cr)
            await db.flush()
            calc_results_created[disc_name] = cr
            discipline_ids[disc_name] = cr.id
            calc_duration_ms[disc_name] = disc_ms

        # ── 7. Persist BOQ items (from boq + other discipline outputs) ─────
        boq_data = calc_dict.get("boq", {})
        boq_items_list: list[dict[str, Any]] = (
            list(boq_data.get("items", []))
            if isinstance(boq_data, dict)
            else []
        )
        for insulation in runtime_snapshot.get("architecture", {}).get("above_ceiling_insulation", []):
            boq_items_list.append({
                "item": "Above-ceiling insulation 75 mm",
                "description": f"ฉนวนเหนือฝ้า 75 มม. · {insulation['room_name']}",
                "quantity": insulation["net_area_m2"], "unit": "m2", "discipline": "architecture",
                "kind": "thermal_insulation", "section": "roofing", "catalog_code": insulation["catalog_code"],
                "quantity_source_ids": [insulation["id"]], "quantity_source_status": "preliminary",
                "quantity_basis": "net frozen ceiling region under a metal roof",
            })
        boq_warnings: list[str] = (
            list(boq_data.get("warnings", []))
            if isinstance(boq_data, dict)
            else []
        )
        if runtime_snapshot.get("sanitary_products"):
            from app.services.sanitary_products import price_notes

            boq_warnings.extend(price_notes(runtime_snapshot["sanitary_products"]))
        rooms_by_id = {str(room.id): room for room in rooms}

        # Price book selection is frozen on the design run. Legacy pending
        # runs are upgraded before calculation and cannot export unpriced rows.
        price_book_id = run.price_book_id
        if price_book_id is None:
            raise ValueError("NO_PRICE_BOOK_SELECTED: design run has no price book.")
        insulation_regions = runtime_snapshot.get("architecture", {}).get("above_ceiling_insulation", [])
        if insulation_regions:
            await _ensure_provisional_insulation_price(
                db, price_book_id=price_book_id, insulation_regions=insulation_regions,
            )

        preliminary_boq_register: list[dict[str, Any]] = []
        for idx, boq_entry in enumerate(boq_items_list):
            item_name = boq_entry.get("item", f"item_{idx}")
            qty = float(boq_entry.get("quantity", 0))
            unit_str = boq_entry.get("unit", "ea")
            discipline_name = boq_entry.get("discipline", "boq")
            section = boq_entry.get("section")
            kind = boq_entry.get("kind", "general")
            description = boq_entry.get("description", item_name)

            source_ids = boq_entry.get("quantity_source_ids")
            parameter = {
                "catalog_code": boq_entry.get("catalog_code"), "quantity": qty, "unit": unit_str,
                "quantity_evidence_id": boq_entry.get("quantity_evidence_id"), "source_ids": source_ids,
                "section": section,
                **({"solid_takeoff": boq_entry["solid_takeoff"]} if "solid_takeoff" in boq_entry else {}),
                "basis": boq_entry.get("quantity_basis"), "status": "PRELIMINARY",
                "review_status": "ENGINEER REVIEW REQUIRED",
            } if source_ids else None
            branch = _branch_requirement(boq_entry)
            if boq_entry.get("pricing_hold") and not branch:
                reason = boq_entry["pricing_hold"]
                preliminary_boq_register.append(_pending_quantity(boq_entry, reason))
                boq_warnings.append(f"{description} · {reason}")
                continue
            lookup_key = str(boq_entry.get("catalog_code"))
            if branch:
                lookup_key = json.dumps([boq_entry["required_protection"], boq_entry.get("required_rating")], sort_keys=True)
            cache_key = (discipline_name, kind, lookup_key, unit_str)
            if cache_key not in price_cache:
                try:
                    price_cache[cache_key] = await _resolve_boq_catalog_price(db, boq_entry=boq_entry, price_book_id=price_book_id)
                except ValueError as error:
                    price_cache[cache_key] = error
            resolved_price = price_cache[cache_key]
            if isinstance(resolved_price, ValueError):
                if not str(resolved_price).startswith((
                    "NEEDS_CATALOG_SOURCE:", "NO_PRICE_SOURCE:", "CATALOG_UNIT_MISMATCH:",
                )):
                    raise resolved_price
                if _measured_floor(boq_entry):
                    preliminary_boq_register.append(_pending_quantity(boq_entry, str(resolved_price)))
                    boq_warnings.append(str(resolved_price))
                    continue
                if branch or boq_entry.get("required_rating"):
                    reason = "ยังไม่มีราคาที่ตรงกับขนาดและหน่วยในบัญชีกลาง"
                    if branch:
                        reason = ("พบสินค้าตรงสเปกมากกว่าหนึ่งรุ่นในสมุดราคา" if "ambiguous" in str(resolved_price)
                                  else "ไม่พบราคาสินค้าที่ตรงกับชนิดและค่าป้องกันของวงจรในสมุดที่เลือก")
                    preliminary_boq_register.append(_pending_electrical(boq_entry, reason))
                    boq_warnings.append(f"{description} · {reason}")
                    continue
                if parameter is None:
                    raise resolved_price
                preliminary_boq_register.append({**parameter, "price_status": "UNPRICED", "finding": str(resolved_price)})
                boq_warnings.append(str(resolved_price))
                continue
            catalog_entry, unit_price, cached_snapshot = resolved_price
            if _rating_mismatch(boq_entry, cached_snapshot):
                reason = "ขนาดในบัญชีกลางไม่ตรงกับผลคำนวณ"
                preliminary_boq_register.append(_pending_electrical(boq_entry, reason))
                boq_warnings.append(f"{description} · {reason}")
                continue
            price_snapshot = deepcopy(cached_snapshot)
            if branch:
                price_snapshot["required_protection"] = deepcopy(boq_entry["required_protection"])
            if parameter is not None:
                price_snapshot["quantity_source_ids"] = source_ids
                preliminary_boq_register.append({**parameter, "unit_price_thb": unit_price,
                    "price_status": price_snapshot["price_source_status"], "price_snapshot": deepcopy(price_snapshot),
                })
            price_snapshot.update(
                {
                "catalog_resolution": {
                    "discipline": discipline_name,
                    "kind": kind,
                    "code_hint": boq_entry.get("catalog_code"),
                },
                "quantity_evidence_id": boq_entry.get("quantity_evidence_id"),
                "quantity_source_status": boq_entry.get(
                    "quantity_source_status",
                    "needs_data",
                ),
                }
            )

            total_price = line_total_thb(qty, unit_price)

            # Create BOQItem
            boq_item = BOQItem(
                design_run_id=run.id,
                project_id=run.project_id,
                catalog_entry_id=catalog_entry.id,
                price_book_id=price_book_id,
                discipline=discipline_name,
                section=section,
                description=description,
                quantity=qty,
                unit=unit_str,
                unit_price_thb=unit_price,
                total_price_thb=total_price,
                source_table="calc_results",
                source_id=discipline_ids.get(discipline_name, run.id),
                price_snapshot=price_snapshot,
            )
            db.add(boq_item)
            await db.flush()

            # Persist the calculator-owned room allocation instead of assigning
            # every quantity to a sentinel room.
            calc_result_id = discipline_ids.get(
                discipline_name,
                discipline_ids.get("boq", run.id),
            )
            raw_trace = boq_entry.get("quantity_trace")
            trace_rows: list[tuple[Room, float]] = []
            if isinstance(raw_trace, dict):
                for raw_room_id, raw_quantity in raw_trace.items():
                    trace_room = rooms_by_id.get(str(raw_room_id))
                    if trace_room is None:
                        raise ValueError(
                            "BOQ quantity trace references a room outside the "
                            f"design run: {raw_room_id}"
                        )
                    trace_rows.append((trace_room, float(raw_quantity)))
            if not trace_rows:
                if not rooms:
                    raise ValueError("BOQ quantity trace requires a persisted room.")
                trace_rows = [(rooms[0], qty)]
                boq_item.price_snapshot = {**price_snapshot, "trace_scope": "project_wide"}
                boq_warnings.append(
                    f"Quantity trace for {item_name} has project-level lineage only."
                )
            if abs(sum(value for _, value in trace_rows) - qty) > 0.011:
                raise ValueError(
                    f"BOQ quantity trace for {item_name} does not reconcile."
                )
            for trace_room, trace_quantity in trace_rows:
                db.add(
                    QuantityTrace(
                        boq_item_id=boq_item.id,
                        calc_result_id=calc_result_id,
                        room_id=trace_room.id,
                        quantity=trace_quantity,
                        unit=unit_str,
                    )
                )

        if isinstance(initial_snapshot, dict) and initial_snapshot.get("estimate_reference_book"):
            runtime_snapshot["estimate_reference_book"] = deepcopy(initial_snapshot["estimate_reference_book"])
            if initial_snapshot.get("regional_cost_reference"):
                runtime_snapshot["regional_cost_reference"] = deepcopy(initial_snapshot["regional_cost_reference"])
            if initial_snapshot.get("preliminary_price_book"):
                runtime_snapshot["preliminary_price_book"] = initial_snapshot["preliminary_price_book"]
                if "preliminary_price_origin" in initial_snapshot:
                    runtime_snapshot["preliminary_price_origin"] = initial_snapshot["preliminary_price_origin"]
                if "preliminary_price_rows" in initial_snapshot:
                    runtime_snapshot["preliminary_price_rows"] = initial_snapshot["preliminary_price_rows"]
        if (has_fixed_frame(pilot_layout)
                and runtime_snapshot.get("regional_cost_reference")):
            from app.services.calculators.public_price_reference import (
                breaker_price_snapshot, ceiling_price_snapshot, equipment_price_snapshot, fan_price_snapshot,
                floor_price_snapshot, masonry_price_snapshot, panel_price_snapshot, resolve_public_snapshot,
                septic_price_snapshot, site_parts_price_snapshot, unbilled_price_snapshot, wet_door_price_snapshot,
            )

            runtime_snapshot["public_price_reference"] = await resolve_public_snapshot(db)
            runtime_snapshot["septic_price_reference"] = septic_price_snapshot()
            runtime_snapshot["wet_door_price_reference"] = wet_door_price_snapshot()
            runtime_snapshot["panel_price_reference"] = panel_price_snapshot()
            runtime_snapshot["breaker_price_reference"] = breaker_price_snapshot()
            runtime_snapshot["floor_price_reference"] = floor_price_snapshot()
            runtime_snapshot["ceiling_price_reference"] = ceiling_price_snapshot()
            runtime_snapshot["fan_price_reference"] = fan_price_snapshot()
            runtime_snapshot["equipment_price_reference"] = equipment_price_snapshot()
            runtime_snapshot["unbilled_price_reference"] = unbilled_price_snapshot()
            runtime_snapshot["comparable_pricing_version"] = 1
            runtime_snapshot["roof_steel_check_version"] = 1
            if runtime_snapshot.get("site_parts"):
                runtime_snapshot["site_parts_price_reference"] = site_parts_price_snapshot()
            runtime_snapshot["rain_pipe_price_version"] = 1
            if runtime_spec.wall_type.value == "brick_plaster":
                runtime_snapshot["masonry_price_reference"] = masonry_price_snapshot()
            # Pricing an allowance never selects a different regional soil or electrical panel.
            if "preliminary_price_book" not in runtime_snapshot:
                from app.services.calculators.estimate_reference import resolve_preliminary_book

                rates, price_origin = await resolve_preliminary_book(db, use_bundled=True)
                runtime_snapshot.update(budget_price_book=rates, budget_price_origin=price_origin)
        if preliminary_boq_register:
            runtime_snapshot["preliminary_boq_parameter_register"] = preliminary_boq_register
        run.input_snapshot = deepcopy(runtime_snapshot)

        if runtime_snapshot.get("architecture", {}).get("above_ceiling_insulation"):
            all_warnings.append(
                "Above-ceiling insulation is preliminary. Confirm installed dead load and coordination before engineer review."
            )

        pilot_request = (runtime_snapshot.get("brief_configuration") or {}).get("pilot_layout") or {}
        if pilot_request.get("frame_study") == "fixed-frame-1217-v1":
            all_warnings.append(
                "แบบร่างจัดห้องใหม่ในกรอบมาตรฐานเดิม รอทวนช่องเปิด โครงสร้าง ระบบและราคา "
                "ยังไม่ใช่การอนุมัติแบบก่อสร้าง"
            )
        elif pilot_request.get("frame_study"):
            all_warnings.append(
                "ทางเลือกเปรียบเทียบกรอบบ้านสำหรับทวนพื้นที่และราคาบางรายการ "
                "ยังไม่ได้รับอนุมัติให้ใช้แทนผังเดิมหรือใช้ก่อสร้าง"
            )
        route_register = (calc_dict.get("sanitary") or {}).get("route_measurements") or {}
        for alert in route_register.get("ceiling_alerts", []):
            all_warnings.append(
                f"ชั้น 1 {alert['room_name']} · ท่อ {alert['pipe_id']} จากชั้นบน "
                f"ท้องท่อ {alert['underside_mm'] / 1000:.3f} ม. เหนือพื้น "
                f"ต่ำกว่าฝ้า {alert['below_ceiling_mm']:.0f} มม. ต้องทวนแนวท่อและช่องงานระบบ"
            )
        if runtime_snapshot.get("sanitary_route_design_version") and route_register.get("missing_z_count") == 0 and route_register.get("rows"):
            all_warnings.append(
                "แนวท่อมีระดับครบตามข้อมูลเบื้องต้น ต้องตรวจรายงานการชนของแบบรุ่นนี้  "
                "วิศวกรต้องยืนยันระดับท้องท่อ ขนาดนอก ข้อต่อ ช่องลอดพื้น ฝ้า และหลังคาก่อนก่อสร้าง"
            )
            if blocked := route_register.get("pipes_before_devices"):
                all_warnings.append("ท่อน้ำบังหน้าอุปกรณ์ไฟฟ้า ต้องย้ายก่อนก่อสร้าง: " + " · ".join(
                    sorted({f"{row['label']} ({row['pipe_id']})" for row in blocked})))
            site_works = route_register.get("site_works") or {}
            if site_works.get("missing"):
                all_warnings.append("ยังร่างท่อนอกบ้านไม่ครบ: " + " · ".join(sorted(set(site_works["missing"].values()))))
            if (site_works.get("parts") or {}).get("missing"):
                all_warnings.append("ยังวางอุปกรณ์ท่อนอกบ้านไม่ได้: " + " · ".join(site_works["parts"]["missing"].values()))
            if (site_works.get("soakaway") or {}).get("status") in {"HOLD", "NOT_FEASIBLE"}:
                all_warnings.append("ปลายน้ำทิ้ง: " + site_works["soakaway"]["reason"])
            if (site_works.get("storm") or {}).get("missing"):
                all_warnings.append("ยังร่างท่อน้ำฝนนอกบ้านไม่ได้: " + site_works["storm"]["missing"])
            if site_works.get("meets_design_head") is False:
                all_warnings.append("เฮดที่รวมท่อจากถังน้ำถึงบ้านเกินค่าออกแบบของปั๊ม ต้องทวนรุ่นปั๊มหรือขนาดท่อ")
        elif runtime_snapshot.get("pilot_pipe_study_version"):
            all_warnings.append(
                "ระดับแกนท่อทดลองคำนวณจากแบบเพื่อคัดกรองการชน XYZ เท่านั้น "
                "รอยืนยันขนาดนอก ระดับจุดต่อและท้องท่อ ห้ามใช้เป็นปริมาณติดตั้งหรืออนุมัติก่อสร้าง"
            )
        vent_screen = (runtime_snapshot.get("pilot_wc_axis") or {}).get("vent")
        if vent_screen:
            all_warnings.append(
                "แนวท่ออากาศเป็นเพียงแบบร่างตามขนาดระบุ ยังต้องยืนยันขนาดภายนอก ข้อต่อ ช่องทะลุ และระดับจริง"
                if vent_screen.get("y_m") is not None else
                "ไม่พบแนวท่ออากาศร่วมที่ผ่านการคัดกรอง แนวเดิมในผังยังรอตรวจสอบ"
            )
        for segment_id, review in sorted(route_register.get("soil_riser_review", {}).items()):
            offset = review["offset_xy_m"]
            all_warnings.append(
                f"{segment_id} แนวปลายท่อในผังชั้น {review['from_floor']} และ {review['to_floor']} "
                f"ห่างกัน {offset:.6f} ม. รอยืนยันแนวท่อ ช่องเปิด ระยะติดตั้ง และระดับท้องท่อ "
                "ห้ามใช้ความยาวเส้นสัญลักษณ์ถอดปริมาณ"
            )
        framing = ((calc_dict.get("civil") or {}).get("civil_v2") or {}).get("framing") or {}
        support_review = framing.get("support_transfer") or {}
        for floor_key, wall_review in sorted(support_review.get("walls_by_floor", {}).items()):
            affected = wall_review.get("review_wall_ids", [])
            if affected:
                all_warnings.append(
                    f"ชั้น {floor_key} รอตรวจแนวรองรับหรือหน้าตัดผนัง {len(affected)} รหัสไม่ซ้ำ "
                    "สมดุลแรงครอบคลุมเฉพาะน้ำหนักที่มีการถ่ายแรงในแบบจำลอง"
                )
        if mep_counts.get("sanitary_segments"):
            all_warnings.append(
                "ยังไม่รับรองระยะห่างท่อกับตู้ไฟ ต้องตรวจระดับท้องท่อ "
                "ความสูงและพื้นที่ซ่อมบำรุงของตู้ไฟ งานท่อยังไม่รวมในราคา"
            )
        # Merge BOQ warnings into all_warnings
        for bw in boq_warnings:
            all_warnings.append(f"[boq] {bw}")

        # ── 8. Build result_summary ───────────────────────────────────────
        priced_rows = await _fetch_boq_items_for_run(db, run.id)
        total_boq_price = sum_thb(row.total_price_thb for row in priced_rows)
        budget_enabled = "public_price_reference" in runtime_snapshot
        if "preliminary_price_book" in runtime_snapshot or budget_enabled:
            from app.services.architecture_snapshot import load_architecture_geometry_snapshot
            from app.services.exports import _map_dxf_composition
            from app.services.generators.base import GeneratorInput
            from app.services.generators.estimate_review import estimate_review

            frozen = load_architecture_geometry_snapshot(
                runtime_snapshot, project_id=run.project_id, spec_id=run.spec_id, design_run_id=run.id,
            )
            if frozen is None:
                raise ValueError("Missing geometry for preliminary takeoff")
            takeoff_rooms = [
                {**payload, "id": room.id, "floor_id": room.floor_id, "room_type": room.room_type,
                 "source_spec_id": room.source_spec_id, "floor_source_spec_id": room.floor.source_spec_id,
                 "_floor_level_z_m": room.floor.level_z_m, "_floor_slab_thickness_m": room.floor.slab_thickness_m}
                for room, payload in zip(rooms, room_payload, strict=True) if room.floor is not None
            ]
            composition = _map_dxf_composition(run, project, takeoff_rooms, {
                "room_boundary_vertices": frozen.boundaries, "wall_segments": frozen.walls,
                "openings": frozen.openings, **frozen.ancillary_geometry,
            }, runtime_snapshot)

            # Use the workbook's quantity and conflict checks before freezing a separate draft subtotal.
            if budget_enabled:
                # Older runs omitted the scope sheet whenever a measured rate was missing.
                runtime_snapshot["measured_gap_trace_version"] = 1
            takeoff = GeneratorInput(
                project_id=run.project_id, project_name=project.name, project_code=project.code,
                design_run_id=run.id, spec_id=run.spec_id, spec_version=runtime_snapshot["version"],
                rooms=takeoff_rooms, spec_json=runtime_snapshot, calc_results=calc_dict, dxf_composition=composition,
                boq_items=[{
                    "discipline": row.discipline, "section": row.section, "description": row.description,
                    "quantity": row.quantity, "unit": row.unit, "unit_price_thb": row.unit_price_thb,
                    "total_price_thb": row.total_price_thb, "price_snapshot": row.price_snapshot,
                    "quantity_evidence_id": (row.price_snapshot or {}).get("quantity_evidence_id"),
                    "quantity_source_status": (row.price_snapshot or {}).get("quantity_source_status"),
                } for row in priced_rows],
            )
            review = await asyncio.to_thread(estimate_review, takeoff, include_supplement=budget_enabled)
            if "preliminary_estimate" in review:
                runtime_snapshot["preliminary_estimate"] = review["preliminary_estimate"]
            if budget_enabled:
                from app.services.calculators.boq_budget import build_budget

                runtime_snapshot["boq_budget"] = build_budget(takeoff, review)
                runtime_snapshot["boq_budget_review_version"] = 1
            run.input_snapshot = deepcopy(runtime_snapshot)
        economy_requested = program.get("economical_design_requested") or {}
        if (runtime_spec.floors.value == 1 and isinstance(economy_requested, dict)
                and economy_requested.get("value") is True):
            book = await db.get(PriceBook, price_book_id)
            if book is None:
                raise ValueError("NO_PRICE_BOOK_SELECTED: cannot freeze estimate price version")
            # Reuse the validated amount instead of reading one legacy alias.
            budget = runtime_spec.budget_thb.value
            budget_thb = float(budget) if isinstance(budget, (int, float)) and budget > 0 else None
            unpriced_count = sum(row["price_status"] == "UNPRICED" for row in preliminary_boq_register)
            budget_conflict = budget_thb is not None and total_boq_price > budget_thb
            runtime_snapshot["brief_economical_estimate"] = {
                "price_book": {"id": str(book.id), "name": book.name, "version": book.version,
                               "effective_from": book.effective_from.isoformat()},
                "priced_subtotal_thb": total_boq_price,
                "priced_disciplines": sorted({row.discipline for row in priced_rows}),
                "priced_row_count": len(priced_rows), "unpriced_row_count": unpriced_count,
                "actual_room_area_m2": round(sum(float(room.area_sqm or 0) for room in rooms), 2),
                "budget_thb": budget_thb,
                "budget_status": "NEEDS_OWNER_DECISION" if budget_conflict else "PRELIMINARY",
            }
            run.input_snapshot = deepcopy(runtime_snapshot)
            if budget_conflict:
                all_warnings.append(
                    "BOQ priced subtotal exceeds the requested budget. Confirm the budget or scope before reducing the room program."
                )

        run.result_summary = {
            "discipline_count": calc_dict.get("discipline_count", 0),
            "discipline_results": calc_dict.get("discipline_results", {}),
            "total_duration_ms": calc_dict.get("duration_ms", 0),
            "calc_result_count": len(calc_results_created),
            "boq_item_count": len(boq_items_list),
            "boq_priced_row_count": len(priced_rows),
            "boq_pending_rate_count": sum(row["price_status"] == "UNPRICED" for row in preliminary_boq_register),
            "boq_grand_total_thb": total_boq_price,
            "mep_materialized": mep_counts,
            "sanitary_plan_only_count": route_register.get("plan_only_count"),
            "sanitary_schematic_riser_count": route_register.get("schematic_riser_count"),
            "sanitary_missing_z_count": route_register.get("missing_z_count"),
            "pipe_panel_clearance": "NOT_VERIFIED" if mep_counts.get("sanitary_segments") else "NO_ROUTE_EVIDENCE",
            "mep_design_basis_hash": runtime_snapshot["mep_design_basis"]["design_basis_hash"],
            "warnings": all_warnings,
        }

        for key in ("brief_area_basis", "brief_ceiling_targets", "brief_parking_clearance",
                    "brief_wall_thickness_basis", "brief_economical_estimate", "preliminary_estimate"):
            if key in runtime_snapshot:
                run.result_summary[key] = runtime_snapshot[key]

        if "boq_budget" in runtime_snapshot:
            budget = runtime_snapshot["boq_budget"]
            run.result_summary["budget_total_thb"] = budget["budget_total_thb"]
            run.result_summary["budget_unmatched_count"] = len(budget["unmatched"])
        run.status = "completed"
        run.finished_at = datetime.now(timezone.utc)
        if active_geometry is not None:
            await layout_drafts.apply_geometry(db, run.project_id, active_geometry)
        if latest_before is not None:
            await _refuse_changed_plan(db, run, latest_before)
        if settings.AUTO_ISSUE_DOCUMENTS and layout_draft is None:
            # The check of a draft asks for its own documents.
            from app.services.exports import ExportService

            await ExportService().queue_documents(db, run.id)
        await db.commit()
        await db.refresh(run)

        logger.info(
            "DesignRun %s completed: %d disciplines, %d BOQ items, "
            "total THB %.2f",
            run.id,
            calc_dict.get("discipline_count", 0),
            len(boq_items_list),
            total_boq_price,
        )

    except Exception as exc:
        reason = _failure_text(exc)
        logger.error("DesignRun %s failed: %s", design_run_id, reason)
        # Discard calculation, typed MEP, BOQ, and summary mutations before
        # recording the run failure in a clean transaction.
        await db.rollback()
        failed_result = await db.execute(
            select(DesignRun).where(DesignRun.id == design_run_id)
        )
        run = failed_result.scalars().first()
        if run is None:
            raise RuntimeError(
                f"DesignRun {design_run_id} disappeared during rollback"
            ) from exc
        failure: Exception = exc
        if (latest_before is not None and not isinstance(exc, SpecRevisionSupersededError)
                and await _latest_specs(db, run.project_id) != latest_before):
            # The repair met rows of a newer revision, so its own error would mislead the reader.
            failure = PlanChangedDuringRunError(
                f"DesignRun {run.id}: a newer revision was saved during the repair ({reason})")
        elif latest_before is None and layout_draft is None and (
                _lost_room_or_floor(exc)
                or (isinstance(exc, ValueError) and str(exc) == "ELECTRICAL_STAIR_FLOOR_SOURCE_CONFLICT")):
            # The stair lights are checked against the live floors, and the result rows name live
            # rooms and floors. A revision saved during the calculation may have removed one.
            # Without such a revision this stays a real error.
            try:
                await _refuse_superseded_revision(db, run)
            except SpecRevisionSupersededError as superseded:
                failure = SpecRevisionSupersededError(f"{superseded} ({reason})")
        run.status = "failed"
        run.result_summary = {
            "error": reason if failure is exc else str(failure),
            "discipline_count": 0,
            "boq_item_count": 0,
            "boq_grand_total_thb": 0.0,
            "warnings": [],
        }
        run.finished_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(run)
        if failure is not exc:
            raise failure from exc
        raise

    return run


# ── Query helpers ──────────────────────────────────────────────────────────


async def get_design_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
) -> DesignRun | None:
    """Lookup a design run by ID."""
    stmt = select(DesignRun).where(DesignRun.id == design_run_id)
    result = await db.execute(stmt)
    return result.scalars().first()


async def list_design_runs(
    db: AsyncSession,
    project_id: uuid.UUID,
    limit: int = 20,
) -> tuple[Sequence[DesignRun], int]:
    """List design runs for a project, ordered by created_at desc."""
    from app.services.layout_drafts import open_draft_specs

    # An unfinished layout draft must not look like the project's newest design.
    visible = (DesignRun.project_id == project_id, DesignRun.spec_id.not_in(open_draft_specs()))
    stmt = (
        select(DesignRun)
        .options(load_only(
            DesignRun.id, DesignRun.project_id, DesignRun.spec_id, DesignRun.price_book_id,
            DesignRun.status, DesignRun.input_snapshot, DesignRun.result_summary, DesignRun.started_at,
            DesignRun.finished_at, DesignRun.created_at, raiseload=True,
        ))
        .where(*visible)
        .order_by(DesignRun.created_at.desc())  # type: ignore[attr-defined]
        .limit(limit)
    )
    count_stmt = select(func.count()).select_from(DesignRun).where(*visible)
    result = await db.execute(stmt)
    count_result = await db.execute(count_stmt)
    items = result.scalars().all()
    total: int = count_result.scalar_one()
    return items, total


async def get_boq_for_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
) -> Sequence[BOQItem]:
    """Get all BOQ items for a design run."""
    stmt = (
        select(BOQItem)
        .where(BOQItem.design_run_id == design_run_id)
        .order_by(BOQItem.discipline, BOQItem.created_at)
    )
    result = await db.execute(stmt)
    return result.scalars().all()


async def get_calc_results_for_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
) -> Sequence[CalcResult]:
    """Read the calculation response fields shared by the API, exports and viewer.

    Each discipline persists a copy of the complete HouseSpec in input_data.
    Reading the results must not transfer those copies or lazy-load one per row.
    """
    stmt = (
        select(CalcResult)
        .options(load_only(
            CalcResult.id, CalcResult.discipline, CalcResult.calculator_name,
            CalcResult.output_data, CalcResult.warnings, CalcResult.duration_ms,
            CalcResult.created_at, raiseload=True,
        ))
        .where(CalcResult.design_run_id == design_run_id)
        .order_by(CalcResult.discipline)
    )
    result = await db.execute(stmt)
    return result.scalars().all()


# ── Internal helpers ──────────────────────────────────────────────────────


async def _find_catalog_entry(
    db: AsyncSession,
    discipline: str,
    kind: str,
    code_hint: str = "",
) -> CatalogEntry | None:
    """Resolve an exact selected catalog product without guessing."""
    normalized_code = code_hint.strip()
    if not normalized_code:
        return None
    stmt = (
        select(CatalogEntry)
        .where(CatalogEntry.discipline == discipline)
        .where(CatalogEntry.kind == kind)
        .where(CatalogEntry.code == normalized_code)
        .where(CatalogEntry.is_active.is_(True))  # type: ignore[attr-defined]
    )
    result = await db.execute(stmt)
    return result.scalars().first()


async def _find_price(
    db: AsyncSession,
    catalog_entry_id: uuid.UUID,
    price_book_id: uuid.UUID,
) -> dict[str, Any] | None:
    """Lookup unit price for a catalog entry in a specific price book."""
    stmt = (
        select(PriceBookItem)
        .where(PriceBookItem.catalog_entry_id == catalog_entry_id)
        .where(PriceBookItem.price_book_id == price_book_id)
    )
    result = await db.execute(stmt)
    pbi = result.scalars().first()
    if pbi is None:
        return None

    return _price_lookup(pbi)


def _price_lookup(pbi: PriceBookItem) -> dict[str, Any]:
    return {
        "unit_price": pbi.unit_price,
        "currency": pbi.currency,
        "snapshot": {
            "price_book_item_id": str(pbi.id),
            "price_book_id": str(pbi.price_book_id),
            "catalog_entry_id": str(pbi.catalog_entry_id),
            "unit_price": float(pbi.unit_price),
            "currency": pbi.currency,
            "source_meta": pbi.source_meta or {},
        },
    }


async def _fetch_boq_items_for_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
) -> Sequence[BOQItem]:
    """Internal: fetch BOQ items for total calculation."""
    stmt = select(BOQItem).where(BOQItem.design_run_id == design_run_id)
    result = await db.execute(stmt)
    return result.scalars().all()


def build_brief_wall_thickness_basis(
    spec_json: dict[str, Any] | None,
    architecture_snapshot: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Compare requested Brief wall thicknesses (e.g. 200/100 mm) against actual modeled walls.

    Prevents claiming dual-thickness wall support when the geometry snapshot uses a single
    uniform wall thickness (e.g. 150 mm) — surfaces an explicit confirmation notice instead.
    """
    if not isinstance(spec_json, dict) or not isinstance(architecture_snapshot, dict):
        return None
    walls = architecture_snapshot.get("walls")
    if not isinstance(walls, list) or not walls:
        return None

    def _raw_mm(container: Any, key: str) -> float | None:
        if not isinstance(container, dict) or key not in container:
            return None
        val = container[key]
        if isinstance(val, dict):
            val = val.get("value")
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return None
        return float(val) if math.isfinite(float(val)) and float(val) > 0 else None

    structure = spec_json.get("structure")
    defaults = spec_json.get("defaults")
    ext_mm = _raw_mm(structure, "external_wall_mm") or _raw_mm(defaults, "external_wall_mm")
    int_mm = _raw_mm(structure, "internal_wall_mm") or _raw_mm(defaults, "internal_wall_mm")
    if ext_mm is None and int_mm is None:
        return None

    modeled_set: set[float] = set()
    for wall in walls:
        if not isinstance(wall, dict):
            continue
        raw_t = wall.get("thickness_m")
        if isinstance(raw_t, (int, float)) and not isinstance(raw_t, bool) and float(raw_t) > 0:
            modeled_set.add(round(float(raw_t) * 1000.0, 1))
        elif isinstance(wall.get("thickness_mm"), (int, float)) and not isinstance(wall.get("thickness_mm"), bool):
            modeled_set.add(round(float(wall["thickness_mm"]), 1))
    modeled_mm = sorted(modeled_set)
    if not modeled_mm:
        return None

    requested_distinct = sorted({v for v in (ext_mm, int_mm) if v is not None})
    matches = all(any(math.isclose(req, actual, abs_tol=1.0) for actual in modeled_mm) for req in requested_distinct)
    dual_requested = ext_mm is not None and int_mm is not None and not math.isclose(ext_mm, int_mm, abs_tol=1.0)
    modeled_str = ", ".join(f"{v:g}" for v in modeled_mm)
    if matches:
        status = "MODELED_MATCH"
        notice_th = f"ความหนาผนังในแบบจำลองตรงตามคำขอ ({modeled_str} มม.)"
    elif dual_requested:
        status = "SINGLE_THICKNESS_FALLBACK_NEEDS_CONFIRMATION"
        notice_th = (
            f"ความหนาผนัง: แบบจำลองปัจจุบันใช้ผนังความหนาเดียว {modeled_str} มม. "
            f"(ยังไม่แยกผนังภายนอก {ext_mm:g} มม. / ภายใน {int_mm:g} มม.) — "
            "กรุณายืนยันความหนาผนังที่ใช้งานก่อนออกแบบก่อสร้าง"
        )
    else:
        req_str = ", ".join(f"{v:g}" for v in requested_distinct)
        status = "THICKNESS_MISMATCH_NEEDS_CONFIRMATION"
        notice_th = (
            f"ความหนาผนัง: แบบจำลองใช้ {modeled_str} มม. ต่างจากค่าคำขอ {req_str} มม. — "
            "กรุณายืนยันก่อนออกแบบก่อสร้าง"
        )
    return {
        "requested_external_mm": ext_mm,
        "requested_internal_mm": int_mm,
        "modeled_thicknesses_mm": modeled_mm,
        "dual_thickness_supported": len(modeled_mm) > 1,
        "matches_requested": matches,
        "status": status,
        "notice_th": notice_th,
    }
