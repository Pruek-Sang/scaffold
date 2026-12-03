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

import logging
import math
import uuid
from collections.abc import Sequence
from copy import deepcopy
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.money import line_total_thb, sum_thb
from app.services.calculators.floor_plate_source import FLOOR_PLATE_RULE
from app.services.calculators.wall_datum_source import WALL_DATUM_RULE
from app.services.calculators.foundation_source import (
    FOUNDATION_RULE, align_preliminary_foundations, realign_preliminary_footings_for_grade_beams,
)
from app.models.bim_core import Assumption, Project, ProjectSpec, Room
from app.models.catalog import CatalogEntry, PriceBook, PriceBookItem, StandardProfile
from app.models.run_results import (
    BOQItem,
    CalcResult,
    DesignRun,
    QuantityTrace,
)

logger = logging.getLogger("scaffold.services.design_runs")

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
    return price_book.id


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

    unit_price = float(price_lookup.get("unit_price") or 0.0)
    currency = str(price_lookup.get("currency") or "").upper()
    snapshot = price_lookup.get("snapshot")
    if not math.isfinite(unit_price) or unit_price <= 0:
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no positive unit price.")
    if currency != "THB":
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} price currency must be THB, got {currency}."
        )
    if not isinstance(snapshot, dict):
        raise ValueError(f"NO_PRICE_SOURCE: {item_name} has no immutable snapshot.")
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
    missing = [field for field in required_fields if not source_meta.get(field)]
    if missing:
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} is missing {', '.join(missing)}."
        )
    price_status = str(source_meta["status"]).upper()
    if price_status not in {"PROVISIONAL", "VERIFIED"}:
        raise ValueError(
            f"NO_PRICE_SOURCE: {item_name} has unsupported status {price_status}."
        )
    resolved_snapshot = dict(snapshot)
    resolved_snapshot["source_meta"] = dict(source_meta)
    resolved_snapshot["price_source_status"] = price_status
    return unit_price, resolved_snapshot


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
                          and kind in {"wall_type", "ceiling_finish", "wall_head_joint"} else discipline)
    if not discipline or not kind or not catalog_code:
        raise ValueError(
            f"NEEDS_CATALOG_SOURCE: {item_name} requires discipline, kind, and code."
        )
    catalog_entry = await _find_catalog_entry(
        db,
        discipline=catalog_discipline,
        kind=kind,
        code_hint=catalog_code,
    )
    if catalog_entry is None:
        raise ValueError(
            "NEEDS_CATALOG_SOURCE: "
            f"{item_name} has no exact active catalog row for {catalog_code}."
        )
    expected_unit = _normalized_boq_unit(str(boq_entry.get("unit") or ""))
    catalog_unit = _normalized_boq_unit(str(catalog_entry.unit or ""))
    if not expected_unit or expected_unit != catalog_unit:
        raise ValueError(
            f"CATALOG_UNIT_MISMATCH: {catalog_code} uses {catalog_entry.unit!r}, "
            f"but calculation uses {boq_entry.get('unit')!r}."
        )
    price_lookup = await _find_price(db, catalog_entry.id, price_book_id)
    if price_lookup is None:
        raise ValueError(
            f"NO_PRICE_SOURCE: {catalog_code} is absent from price book {price_book_id}."
        )
    unit_price, price_snapshot = _validated_price_snapshot(
        price_lookup=price_lookup,
        item_name=item_name,
    )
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


async def create_design_run(
    db: AsyncSession,
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    user_id: uuid.UUID,
    price_book_id: uuid.UUID | None = None,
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
    if spec_result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ProjectSpec does not belong to the requested project",
        )

    # Look up active standard profile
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

    run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=profile.id,
        price_book_id=resolved_price_book_id,
        created_by=user_id,
        status="pending",
        input_snapshot={
            "floor_plate_policy": FLOOR_PLATE_RULE,
            "foundation_policy": FOUNDATION_RULE,
            "wall_datum_policy": WALL_DATUM_RULE,
            "civil_method_version": "TH_RESIDENTIAL_RC_LEVEL2/2",
        },
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    logger.info("Created DesignRun %s for project %s", run.id, project_id)
    return run


async def execute_design_run(
    db: AsyncSession,
    design_run_id: uuid.UUID,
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
    # ── 1. Load run with eager relationships ──────────────────────────────
    stmt = (
        select(DesignRun)
        .where(DesignRun.id == design_run_id)
        .options(
            selectinload(DesignRun.calc_results),
            selectinload(DesignRun.boq_items),
        )
    )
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
    run.started_at = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.commit()

    try:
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
        ancillary_geometry = await load_architecture_ancillary_geometry(
            db,
            project_id=run.project_id,
            spec_id=run.spec_id,
        )
        from app.services.calculators.roof_framing_draft import select_framing_declaration

        roof_spec = spec.spec_json.get("roof") or {}
        framing_declaration = select_framing_declaration(
            roof_spec, profile.rules_json or {},
            residential_2f=(runtime_spec.floors.value == 2 and runtime_spec.structure_type.value == "concrete_frame"),
        )
        if "project_wind" in roof_spec:
            from app.services.calculators.roof_framing_search import with_project_wind

            framing_declaration = with_project_wind(framing_declaration, roof_spec["project_wind"])
        preliminary_wall_catalog = None
        if (wall_datum_policy is not None and runtime_spec.floors.value == 2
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
        if (
            framing_declaration is None
            and runtime_spec.floors.value == 2
            and runtime_spec.structure_type.value == "concrete_frame"
            and architecture_snapshot.get("roof_framing_draft_basis") is None
            and len(architecture_snapshot.get("ancillary_geometry", {}).get("roof_planes", [])) == 1
        ):
            try:
                from app.services.calculators.roof_framing_draft import propose_roof_framing
                from app.services.calculators.roof_level2_auto_pipeline import (
                    build_level2_preliminary_roof_profile,
                )

                level2_profile = build_level2_preliminary_roof_profile(architecture_snapshot)
                architecture_snapshot = propose_roof_framing(architecture_snapshot, level2_profile)
            except (FileNotFoundError, KeyError, ValueError):
                # Never reuse a mismatched 3D FEM receipt on different roof geometry.
                pass
        runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = architecture_snapshot
        if preliminary_wall_catalog is not None:
            runtime_snapshot["preliminary_wall_parameter_register"] = deepcopy(
                architecture_snapshot["preliminary_wall_catalog"]
            )
        # Freeze the declared drawing source outside the typed calculation payload.
        declared_architecture = spec.spec_json.get("architecture")
        if not isinstance(declared_architecture, dict):
            declared_architecture = {}
        if "ceiling_finishes" in declared_architecture:
            runtime_snapshot["architecture"] = {"ceiling_finishes": declared_architecture["ceiling_finishes"]}
        has_level2_wall_catalog = any(row.code == "wall_brick_150_nonbearing" for row in preliminary_wall_catalog or [])
        if (preliminary_wall_catalog is not None and "ceiling_height_m" in declared_architecture
                or has_level2_wall_catalog and "ceiling_finishes" not in declared_architecture):
            from app.services.calculators.preliminary_ceiling_catalog import resolve_preliminary_ceiling_finishes

            systems = list((await db.scalars(
                select(CatalogEntry).where(CatalogEntry.kind == "ceiling_finish", CatalogEntry.is_active.is_(True))
            )).all())
            finishes, parameters = resolve_preliminary_ceiling_finishes(
                architecture_snapshot, declared_architecture, systems,
            )
            runtime_snapshot["architecture"] = {"ceiling_finishes": finishes}
            runtime_snapshot["preliminary_ceiling_parameter_register"] = parameters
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
                propose_preliminary_wall_heads(architecture_snapshot) if preliminary_wall_catalog is not None else [])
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
        runtime_snapshot["mep_design_basis"] = build_mep_design_basis(runtime_snapshot)
        house_spec["electrical_spatial_source"] = deepcopy(
            runtime_snapshot["mep_design_basis"]["electrical_spatial_source"]
        )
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

        calc_result: HouseCalculationResult = await calculate_house(house_spec)
        calc_dict = calc_result.to_dict()
        _raise_for_blocking_calculation_errors(calc_dict)
        if foundation_policy is not None:
            aligned_geometry, foundation_assumption = align_preliminary_foundations(
                architecture_snapshot, calc_dict["civil"], foundation_policy)
            if has_level2_wall_catalog and not aligned_geometry["ancillary_geometry"]["grade_beams"]:
                from app.services.calculators.grade_beam_source import (
                    grade_beam_bearing_screen, grade_beam_service_reactions, propose_grade_beams,
                )

                civil = calc_dict["civil"]
                profile = civil["calculation_profile"]
                beam_design = propose_grade_beams(aligned_geometry, profile)
                aligned_geometry["grade_beam_design"] = beam_design
                aligned_geometry["ancillary_geometry"]["grade_beams"] = beam_design["beams"]
                runtime_snapshot["preliminary_grade_beam_parameter_register"] = [
                    {"source_id": beam["id"], **beam["properties"]} for beam in beam_design["beams"]
                ]
                calc_dict["civil"]["warnings"].extend(beam_design["findings"])
                if beam_design["beams"]:
                    realign_preliminary_footings_for_grade_beams(
                        aligned_geometry, foundation_assumption,
                        building_service_kn=civil["total_dead_load_kn"] + civil["total_live_load_kn"],
                        reactions_by_pad=grade_beam_service_reactions(beam_design["beams"]),
                        concrete_weight_kn_m3=profile["reinforced_concrete_unit_weight_kn_m3"],
                    )
                    bearing = grade_beam_bearing_screen(
                        aligned_geometry, beam_design["beams"], profile, civil["total_dead_load_kn"],
                        civil["total_live_load_kn"], civil["footing"]["soil_bearing_kpa"],
                    )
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

            v2_geometry_src = runtime_snapshot.get(ARCHITECTURE_SNAPSHOT_KEY)
            if isinstance(v2_geometry_src, dict) and v2_geometry_src.get("floors"):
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
                    else 0.60
                )
                v2_out = run_civil_v2_pipeline(
                    spec=house_spec,
                    architecture_geometry=v2_geometry_src,
                    water_tank_volume_l=tank_vol_l,
                    solar_panel_count=sol_panels,
                    hvac_outdoor_unit_weight_kg=hvac_wt,
                    roof_wind_pressure_kn_m2=wind_kpa,
                )
                runtime_snapshot["civil_method_version"] = civil_method_version
                runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = v2_out["updated_geometry"]
                calc_dict["civil"]["civil_v2"] = v2_out["civil_v2"]
        # Assign once after source coordination; nested mutations of a JSONB
        # object already attached to the ORM are not tracked automatically.
        run.input_snapshot = deepcopy(runtime_snapshot)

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
                "name": room.name,
                "type": room.room_type,
                "floor_number": int(room.floor.floor_number) if room.floor else 1,
                "width": float(room.width_m) if room.width_m is not None else None,
                "length": float(room.length_m) if room.length_m is not None else None,
                "area_sqm": float(room.area_sqm) if room.area_sqm is not None else None,
            }
            for room in rooms
        ]
        calc_dict = enrich_mep_calculations_with_geometry(
            calc_dict,
            rooms=room_payload,
            geom_data={"room_boundary_vertices": room_boundary_vertices},
        )
        calc_dict = _attach_calculation_evidence(calc_dict, runtime_snapshot)

        from app.services.mep_materializer import materialize_mep_results

        mep_counts = await materialize_mep_results(
            db,
            design_run=run,
            rooms=list(rooms),
            room_boundary_vertices=room_boundary_vertices,
            calc_results=calc_dict,
            design_basis_hash=runtime_snapshot["mep_design_basis"]["design_basis_hash"],
        )

        # ── 6. Persist CalcResult for each discipline ────────────────────
        all_warnings: list[str] = [*[row["statement"] for row in floor_assumptions], *wall_assumptions]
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
        boq_warnings: list[str] = (
            list(boq_data.get("warnings", []))
            if isinstance(boq_data, dict)
            else []
        )
        rooms_by_id = {str(room.id): room for room in rooms}

        # Price book selection is frozen on the design run. Legacy pending
        # runs are upgraded before calculation and cannot export unpriced rows.
        price_book_id = run.price_book_id
        if price_book_id is None:
            raise ValueError("NO_PRICE_BOOK_SELECTED: design run has no price book.")

        preliminary_boq_register: list[dict[str, Any]] = []
        price_cache: dict[tuple[str, str, str, str], tuple[CatalogEntry, float, dict[str, Any]] | ValueError] = {}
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
            cache_key = (discipline_name, kind, str(boq_entry.get("catalog_code")), unit_str)
            if cache_key not in price_cache:
                try:
                    price_cache[cache_key] = await _resolve_boq_catalog_price(db, boq_entry=boq_entry, price_book_id=price_book_id)
                except ValueError as error:
                    price_cache[cache_key] = error
            resolved_price = price_cache[cache_key]
            if isinstance(resolved_price, ValueError):
                if parameter is None or not str(resolved_price).startswith((
                    "NEEDS_CATALOG_SOURCE:", "NO_PRICE_SOURCE:", "CATALOG_UNIT_MISMATCH:",
                )):
                    raise resolved_price
                preliminary_boq_register.append({**parameter, "price_status": "UNPRICED", "finding": str(resolved_price)})
                boq_warnings.append(str(resolved_price))
                continue
            catalog_entry, unit_price, cached_snapshot = resolved_price
            price_snapshot = deepcopy(cached_snapshot)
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

        if preliminary_boq_register:
            runtime_snapshot["preliminary_boq_parameter_register"] = preliminary_boq_register
            run.input_snapshot = deepcopy(runtime_snapshot)

        # Merge BOQ warnings into all_warnings
        for bw in boq_warnings:
            all_warnings.append(f"[boq] {bw}")

        # ── 8. Build result_summary ───────────────────────────────────────
        total_boq_price = sum_thb(
            b.total_price_thb
            for b in (await _fetch_boq_items_for_run(db, run.id))
        )

        run.result_summary = {
            "discipline_count": calc_dict.get("discipline_count", 0),
            "discipline_results": calc_dict.get("discipline_results", {}),
            "total_duration_ms": calc_dict.get("duration_ms", 0),
            "calc_result_count": len(calc_results_created),
            "boq_item_count": len(boq_items_list),
            "boq_grand_total_thb": total_boq_price,
            "mep_materialized": mep_counts,
            "mep_design_basis_hash": runtime_snapshot["mep_design_basis"]["design_basis_hash"],
            "warnings": all_warnings,
        }

        run.status = "completed"
        run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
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
        logger.error("DesignRun %s failed: %s", design_run_id, exc)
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
        run.status = "failed"
        run.result_summary = {
            "error": str(exc),
            "discipline_count": 0,
            "boq_item_count": 0,
            "boq_grand_total_thb": 0.0,
            "warnings": [],
        }
        run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await db.commit()
        await db.refresh(run)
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
    stmt = (
        select(DesignRun)
        .where(DesignRun.project_id == project_id)
        .order_by(DesignRun.created_at.desc())  # type: ignore[attr-defined]
        .limit(limit)
    )
    count_stmt = (
        select(func.count())
        .select_from(DesignRun)
        .where(DesignRun.project_id == project_id)
    )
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
    """Get all calc results for a design run."""
    stmt = (
        select(CalcResult)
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

    # Build snapshot
    return {
        "unit_price": pbi.unit_price,
        "currency": pbi.currency,
        "snapshot": {
            "price_book_item_id": str(pbi.id),
            "price_book_id": str(price_book_id),
            "catalog_entry_id": str(catalog_entry_id),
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
