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
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.bim_core import Project, ProjectSpec, Room
from app.models.catalog import CatalogEntry, PriceBookItem, StandardProfile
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


def _scalar_value(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def _float_value(value: Any) -> float | None:
    value = _scalar_value(value)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _spec_slab_thickness_m(spec_json: dict[str, Any]) -> float | None:
    civil = spec_json.get("civil")
    if isinstance(civil, dict):
        civil_value = _float_value(civil.get("slab_thickness_m"))
        if civil_value is not None:
            return civil_value if civil_value <= 1.0 else civil_value / 1000.0

    structure = spec_json.get("structure")
    if isinstance(structure, dict):
        for key in ("floor_thickness", "slab_thickness_mm"):
            raw_value = _float_value(structure.get(key))
            if raw_value is not None:
                return raw_value if raw_value <= 1.0 else raw_value / 1000.0
    return None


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

    run = DesignRun(
        project_id=project_id,
        spec_id=spec_id,
        standard_profile_id=profile.id,
        price_book_id=price_book_id,
        created_by=user_id,
        status="pending",
        input_snapshot={},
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

    # ── 2. Mark running ──────────────────────────────────────────────────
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
        runtime_snapshot["mep_design_basis"] = build_mep_design_basis(runtime_snapshot)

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
        if any(
            lineage == "incomplete"
            for lineage in architecture_geometry.lineage_by_room.values()
        ):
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
            runtime_snapshot["mep_design_basis"] = build_mep_design_basis(
                runtime_snapshot
            )
        ancillary_geometry = await load_architecture_ancillary_geometry(
            db,
            project_id=run.project_id,
            spec_id=run.spec_id,
        )
        runtime_snapshot[ARCHITECTURE_SNAPSHOT_KEY] = (
            build_architecture_geometry_snapshot(
                project_id=run.project_id,
                spec_id=run.spec_id,
                design_run_id=run.id,
                rooms=rooms,
                boundaries=architecture_geometry.boundaries,
                walls=architecture_geometry.walls,
                openings=architecture_geometry.openings,
                lineage_by_room=architecture_geometry.lineage_by_room,
                ancillary_geometry=ancillary_geometry,
            )
        )
        run.input_snapshot = runtime_snapshot
        run.assumptions = runtime_spec.assumptions()
        await db.flush()

        # ── 5. Run calculator engine ─────────────────────────────────────
        from app.services.calculators.orchestrator import (
            HouseCalculationResult,
            calculate_house,
        )

        calc_result: HouseCalculationResult = await calculate_house(house_spec)
        calc_dict = calc_result.to_dict()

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
        all_warnings: list[str] = []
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

        # Price book lookup
        price_book_id: uuid.UUID | None = run.price_book_id

        for idx, boq_entry in enumerate(boq_items_list):
            item_name = boq_entry.get("item", f"item_{idx}")
            qty = float(boq_entry.get("quantity", 0))
            unit_str = boq_entry.get("unit", "ea")
            discipline_name = boq_entry.get("discipline", "boq")
            section = boq_entry.get("section")
            kind = boq_entry.get("kind", "general")
            description = boq_entry.get("description", item_name)

            # Lookup catalog entry
            catalog_entry = await _find_catalog_entry(
                db,
                discipline=discipline_name,
                kind=kind,
                code_hint=str(boq_entry.get("catalog_code") or ""),
            )

            # Price lookup
            unit_price = 0.0
            price_snapshot: dict[str, Any] = {
                "price_source_status": "NEEDS_CATALOG_SOURCE",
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
            if catalog_entry and price_book_id:
                price_lookup = await _find_price(
                    db, catalog_entry.id, price_book_id
                )
                if price_lookup is not None:
                    unit_price = float(price_lookup["unit_price"])
                    price_snapshot.update(price_lookup["snapshot"])
                    price_snapshot["price_source_status"] = "VERIFIED"
                else:
                    price_snapshot["price_source_status"] = "NO_PRICE_SOURCE"
                    boq_warnings.append(
                        f"No price found for {item_name} in price book {price_book_id}"
                    )
            elif catalog_entry:
                price_snapshot["price_source_status"] = "NO_PRICE_BOOK_SELECTED"
                price_snapshot["catalog_entry_id"] = str(catalog_entry.id)
                boq_warnings.append(
                    f"No price book selected for {item_name}"
                )
            else:
                boq_warnings.append(
                    "NEEDS_CATALOG_SOURCE: "
                    f"{item_name} (discipline={discipline_name}, kind={kind})"
                )

            total_price = qty * unit_price

            # A calculated quantity can exist before an exact catalog product
            # is selected. Persist that honest gap instead of borrowing or
            # auto-creating an unrelated global catalog row.
            resolved_catalog_id = (
                catalog_entry.id if catalog_entry is not None else None
            )

            # Create BOQItem
            boq_item = BOQItem(
                design_run_id=run.id,
                project_id=run.project_id,
                catalog_entry_id=resolved_catalog_id,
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

        # Merge BOQ warnings into all_warnings
        for bw in boq_warnings:
            all_warnings.append(f"[boq] {bw}")

        # ── 8. Build result_summary ───────────────────────────────────────
        total_boq_price = sum(
            float(b.quantity) * float(b.unit_price_thb)
            for b in (await _fetch_boq_items_for_run(db, run.id))
        )

        run.result_summary = {
            "discipline_count": calc_dict.get("discipline_count", 0),
            "discipline_results": calc_dict.get("discipline_results", {}),
            "total_duration_ms": calc_dict.get("duration_ms", 0),
            "calc_result_count": len(calc_results_created),
            "boq_item_count": len(boq_items_list),
            "boq_grand_total_thb": round(total_boq_price, 2),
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


def _build_house_spec(
    spec_json: dict[str, Any],
    rooms: list[Room],
) -> dict[str, Any]:
    """Build a HouseSpec-compatible dict from spec_json + Room list.

    The spec_json from ProjectSpec already contains structured BIM data.
    We merge room dimensions into the rooms array for the calculator engine.
    """
    house_spec = dict(spec_json)

    # Convert Room ORM objects to dicts the calculator engine understands
    room_dicts: list[dict[str, Any]] = []
    for room in rooms:
        room_dicts.append({
            "name": room.name,
            "width": float(room.width_m) if room.width_m else 3.0,
            "length": float(room.length_m) if room.length_m else 4.0,
            "type": room.room_type,
        })

    house_spec["rooms"] = room_dicts

    # Ensure floor count is present
    if "floors" not in house_spec:
        # Deduplicate by floor_id
        floor_ids = {r.floor_id for r in rooms}
        house_spec["floors"] = max(len(floor_ids), 1)

    # Set sensible defaults for optional top-level fields
    defaults: dict[str, Any] = {
        "occupants": 4,
        "orientation": "south",
        "has_solar": False,
        "has_ev": False,
        "has_pool": False,
        "has_water_tank": True,
        "land_area_sqw": 80.0,
        "rcd_installed": True,
    }
    for key, val in defaults.items():
        if key not in house_spec:
            house_spec[key] = val

    # Ensure nested specs exist
    nested_defaults: dict[str, dict[str, Any]] = {
        "electrical": {
            "voltage": 220.0,
            "phases": 1,
            "pf": 0.85,
            "loads": [],
        },
        "solar": {
            "target_kwh_month": 1000,
            "panel_watt": 400,
            "roof_area_m2": 30.0,
        },
        "ev": {
            "charger_power_kw": 7.0,
        },
        "civil": {
            "soil_bearing_kpa": 80.0,
            "slab_thickness_m": 0.15,
        },
        "earthing": {
            "rod_length_m": 3.0,
            "rod_diameter_m": 0.016,
            "soil_resistivity_ohm_m": 100.0,
            "system_type": "TT",
            "has_rcd": True,
            "spacing_m": 3.0,
            "fault_current_a": 1000.0,
            "disconnect_time_s": 1.0,
        },
        "hvac": {
            "occupants_per_room": 2,
        },
    }
    for key, nd in nested_defaults.items():
        if key not in house_spec or not isinstance(house_spec.get(key), dict):
            house_spec[key] = nd
        else:
            for nk, nv in nd.items():
                if nk not in house_spec[key]:
                    house_spec[key][nk] = nv

    slab_thickness_m = _spec_slab_thickness_m(spec_json)
    if slab_thickness_m is not None and isinstance(house_spec.get("civil"), dict):
        house_spec["civil"]["slab_thickness_m"] = slab_thickness_m

    return house_spec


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
