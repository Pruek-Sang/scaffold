"""Calculate a layout draft beside the active design, then promote it once or not at all.

The live floor, room, wall and structure rows describe one revision per project. A draft
borrows those tables only inside a transaction that puts the active rows back before it
commits, so no reader ever sees an unfinished design.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import database
from app.models.base import SQLAlchemyBase
from app.models.bim_core import ProjectSpec
from app.models.drawing_export import ExportBatch
from app.models.layout_draft import LayoutDraft
from app.models.run_results import DesignRun
from app.services.house_traits import has_fixed_frame
from app.services.layout_gates import GateContext, can_promote, evaluate_gates, gate, gate_status
from app.services.worker_lease import WORKER_LEASE, renewed

logger = logging.getLogger("scaffold.layout_drafts")

# Parents come first. Every table here holds one live copy per project.
GEOMETRY_TABLES = (
    "floors", "rooms", "room_boundary_vertices", "wall_segments", "openings", "site_boundary_vertices",
    "roof_planes", "roof_plane_boundary_vertices", "structural_grids", "columns", "footings",
    "section_lines", "grade_beams", "stair_shafts", "riser_zones",
)
LEASE = timedelta(minutes=15)
# A check that stopped longer ago does not continue by itself. The design may have moved on, and
# nobody expects the switch any more.
RESUME_LIMIT = timedelta(hours=1)
_BATCH_POLL_SECONDS = 5.0
_INTERRUPTED = gate("INTERRUPTED", [
    "The server stopped before this draft was finished. The active design did not change. Start it again.",
])


def _columns(table: str) -> list[str]:
    return [column.name for column in SQLAlchemyBase.metadata.tables[f"bim.{table}"].columns]


def _live(table: str) -> str:
    scope = " AND t.design_run_id IS NULL" if "design_run_id" in _columns(table) else ""
    return f"t.project_id = CAST(:project AS uuid){scope}"


async def capture_geometry(db: AsyncSession, project_id: uuid.UUID) -> dict[str, str]:
    """Read the live rows as JSON text, so no number passes through a float."""
    await db.flush()
    return {
        table: await db.scalar(text(
            f"SELECT CAST(coalesce(jsonb_agg(to_jsonb(t) ORDER BY t.id), '[]') AS text) "
            f"FROM bim.{table} t WHERE {_live(table)}"
        ), {"project": str(project_id)})
        for table in GEOMETRY_TABLES
    }


async def apply_geometry(db: AsyncSession, project_id: uuid.UUID, geometry: dict[str, str]) -> None:
    """Make the live rows equal to a captured set. The caller owns the transaction."""
    if geometry.keys() != set(GEOMETRY_TABLES):
        raise ValueError("Captured geometry does not cover every live table")
    await db.flush()
    # The rooms trigger would stamp a new edit time on rows that are only put back.
    restoring = text("SELECT set_config('scaffold.restoring_geometry', :state, true)")
    await db.execute(restoring, {"state": "on"})
    for table in reversed(GEOMETRY_TABLES):
        await db.execute(text(
            f"DELETE FROM bim.{table} t WHERE {_live(table)} AND t.id NOT IN "
            "(SELECT CAST(item ->> 'id' AS uuid) FROM jsonb_array_elements(CAST(:rows AS jsonb)) AS source(item))"
        ), {"project": str(project_id), "rows": geometry[table]})
    for table in GEOMETRY_TABLES:
        names = _columns(table)
        listed = ", ".join(f'"{name}"' for name in names)
        updated = ", ".join(f'"{name}" = EXCLUDED."{name}"' for name in names if name != "id")
        await db.execute(text(
            f"INSERT INTO bim.{table} ({listed}) SELECT {listed} "
            f"FROM jsonb_populate_recordset(CAST(NULL AS bim.{table}), CAST(:rows AS jsonb)) "
            f"ON CONFLICT (id) DO UPDATE SET {updated}"
        ), {"rows": geometry[table]})
    await db.execute(restoring, {"state": "off"})
    # Loaded rows describe the other revision now.
    for row in list(db.sync_session.identity_map.values()):
        if getattr(row, "__tablename__", None) in GEOMETRY_TABLES and row in db:
            db.expunge(row)


def source_state(spec: ProjectSpec, geometry: dict[str, str]) -> str:
    """Identify the exact source, including an engineer's edit of a live row."""
    payload = json.dumps([spec.spec_json, geometry], sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def find_request(db: AsyncSession, source: ProjectSpec, draft_id: uuid.UUID) -> LayoutDraft | None:
    """Return the draft this exact request already owns. A promoted request stays answerable."""
    rows = (await db.execute(select(LayoutDraft).where(
        LayoutDraft.source_spec_id == source.id, LayoutDraft.draft_id == draft_id,
    ).execution_options(populate_existing=True))).scalars().all()
    if not rows:
        return None
    promoted = next((row for row in rows if row.status == "promoted"), None)
    if promoted is not None:
        return promoted
    state = source_state(source, await capture_geometry(db, source.project_id))
    return next((row for row in rows if row.source_state_sha256 == state), None)


async def is_current_run(db: AsyncSession, spec_id: uuid.UUID, run_id: uuid.UUID) -> bool:
    """Recalculating a revision makes its last completed run current, as in run history."""
    newest = await db.scalar(select(DesignRun.id).where(
        DesignRun.spec_id == spec_id, DesignRun.status == "completed",
    ).order_by(DesignRun.created_at.desc(), DesignRun.id.desc()).limit(1))
    return newest == run_id


async def open_draft_for_spec(db: AsyncSession, spec_id: uuid.UUID) -> LayoutDraft | None:
    """Return the draft of a revision whose geometry is not live."""
    return (await db.execute(select(LayoutDraft).where(
        LayoutDraft.spec_id == spec_id, LayoutDraft.status != "promoted",
    ).execution_options(populate_existing=True))).scalars().first()


def open_draft_specs() -> Any:
    """Subquery of revisions that must not look like the project's current design."""
    return select(LayoutDraft.spec_id).where(LayoutDraft.status != "promoted")


async def borrow_geometry(db: AsyncSession, draft: LayoutDraft) -> dict[str, str]:
    """Put the draft rows in place for this transaction and return the active rows."""
    # The lock orders this against a revision, a Brief turn and another draft.
    await db.execute(select(ProjectSpec.id).where(
        ProjectSpec.project_id == draft.project_id,
    ).order_by(ProjectSpec.id).with_for_update(key_share=True))
    active = await capture_geometry(db, draft.project_id)
    await apply_geometry(db, draft.project_id, draft.geometry)
    return active


async def claim(db: AsyncSession, draft_row_id: uuid.UUID) -> datetime | None:
    """Take over a held draft, or one whose worker stopped. The returned lease proves who owns the attempt.

    ``design_run_id`` always names the run that the stored gates describe. The next attempt has
    neither yet, so the run of the last attempt is let go here. It stays open in the run history.
    """
    claimed = await db.scalar(update(LayoutDraft).where(
        LayoutDraft.id == draft_row_id,
        or_(LayoutDraft.status == "held",
            LayoutDraft.status.in_(("calculating", "checking")) & (LayoutDraft.lease_expires_at <= func.now())),
    ).values(status="calculating", design_run_id=None, gates=[], gate_status=None,
             lease_expires_at=func.now() + LEASE,
             ).returning(LayoutDraft.lease_expires_at).execution_options(synchronize_session=False))
    await db.commit()
    return claimed


async def _end_calculation(db: AsyncSession, draft_row_id: uuid.UUID, lease: datetime, **values: Any) -> bool:
    """Record how a calculation ended, unless another attempt has claimed the draft since.

    An attempt past its lease may still finish. Only a new claim changes the stored lease, so a draft
    that a reader found interrupted stays with this attempt until then.
    """
    ended = await db.scalar(update(LayoutDraft).where(
        LayoutDraft.id == draft_row_id, LayoutDraft.status.in_(("calculating", "held")),
        LayoutDraft.design_run_id.is_(None), LayoutDraft.lease_expires_at == lease,
    ).values(**values).returning(LayoutDraft.id).execution_options(synchronize_session=False))
    await db.commit()
    return ended is not None


async def hold(db: AsyncSession, draft_row_id: uuid.UUID, gates: list[dict[str, Any]], *, lease: datetime) -> bool:
    """Keep a draft without a finished calculation for another attempt. The active design is untouched."""
    await db.rollback()
    return await _end_calculation(db, draft_row_id, lease, status="held", gates=gates, gate_status="GATE_FAILED")


async def start_checking(db: AsyncSession, draft_row_id: uuid.UUID, run_id: uuid.UUID, *, lease: datetime) -> bool:
    # A reader may have marked a slow calculation as interrupted. That finding is not about this run.
    # The stored run is all that the check needs, so it has no owner until a worker takes it.
    return await _end_calculation(
        db, draft_row_id, lease, status="checking", design_run_id=run_id, gates=[], gate_status=None,
        lease_expires_at=func.now())


def resumable() -> Any:
    """Match a calculated draft that nobody checks, because its worker stopped a short time ago."""
    return ((LayoutDraft.status == "checking") & LayoutDraft.design_run_id.is_not(None)
            & (LayoutDraft.lease_expires_at <= func.now())
            & (LayoutDraft.lease_expires_at > func.now() - RESUME_LIMIT))


async def waits_for_worker(db: AsyncSession, draft_row_id: uuid.UUID) -> bool:
    """Tell whether a calculated draft has nobody who checks it, because its worker stopped."""
    return await db.scalar(select(LayoutDraft.id).where(
        LayoutDraft.id == draft_row_id, resumable())) is not None


def interrupted() -> Any:
    """Match a draft that only a new request can finish. A calculated one continues for ``RESUME_LIMIT``."""
    return (LayoutDraft.lease_expires_at <= func.now()) & or_(
        LayoutDraft.status == "calculating",
        (LayoutDraft.status == "checking") & or_(
            LayoutDraft.design_run_id.is_(None), LayoutDraft.lease_expires_at <= func.now() - RESUME_LIMIT))


async def release_interrupted(db: AsyncSession, project_id: uuid.UUID, spec_id: uuid.UUID) -> bool:
    """Hold a draft whose calculation stopped, so its reader sees why and can start it again."""
    released = await db.scalar(update(LayoutDraft).where(
        LayoutDraft.project_id == project_id, LayoutDraft.spec_id == spec_id, interrupted(),
    ).values(
        # An older server kept the last run on a draft that was being calculated again.
        status="held", gate_status="GATE_FAILED", gates=[_INTERRUPTED], design_run_id=None,
    ).returning(LayoutDraft.id).execution_options(synchronize_session=False))
    if released is not None:
        await db.commit()
    return released is not None


async def promote(db: AsyncSession, draft_row_id: uuid.UUID, *, expected_run: uuid.UUID,
                  expected_lease: datetime) -> str:
    """Check every registered gate, then switch revision, rooms and documents together."""
    draft = await db.get(LayoutDraft, draft_row_id, populate_existing=True)
    if draft is None:
        raise ValueError("Layout draft no longer exists")
    if (draft.status != "checking" or draft.design_run_id != expected_run
            or draft.lease_expires_at != expected_lease):
        return draft.status
    checked_run_id, checked_lease = draft.design_run_id, draft.lease_expires_at
    run = None if draft.design_run_id is None else await db.get(
        DesignRun, draft.design_run_id, populate_existing=True)
    gates = await evaluate_gates(db, GateContext(
        project_id=draft.project_id, spec_id=draft.spec_id, source_spec_id=draft.source_spec_id,
        source_run_id=draft.source_run_id, run=run))
    # The rollback expires every loaded row, so keep the identifiers needed afterwards.
    project_id = draft.project_id
    # Plan v2 allows existing named gaps during work toward D5 only.
    config = ((run.input_snapshot or {}).get("brief_configuration") or {}) if run else {}
    pilot = config.get("pilot_layout") or {}
    preliminary = has_fixed_frame(pilot)
    await db.rollback()
    if not can_promote(gates, preliminary=preliminary):
        # A new attempt may own this draft by the time a slow checker returns.
        held = await db.scalar(update(LayoutDraft).where(
            LayoutDraft.id == draft_row_id, LayoutDraft.status == "checking",
            LayoutDraft.design_run_id == checked_run_id, LayoutDraft.lease_expires_at == checked_lease,
        ).values(status="held", gates=gates, gate_status=gate_status(gates)).returning(LayoutDraft.id)
            .execution_options(synchronize_session=False))
        if held is not None:
            await db.commit()
            return "held"
        live_status = await db.scalar(select(LayoutDraft.status).where(LayoutDraft.id == draft_row_id))
        await db.rollback()
        return str(live_status or "missing")

    from app.services.events import SPEC_REVISED, EventBus
    from app.services.spec_service import SpecService

    specs = {spec.id: spec for spec in (await db.execute(select(ProjectSpec).where(
        ProjectSpec.project_id == project_id,
    ).order_by(ProjectSpec.id).with_for_update().execution_options(populate_existing=True))).scalars()}
    draft = await db.get(LayoutDraft, draft_row_id, populate_existing=True, with_for_update=True)
    if (draft is None or draft.status != "checking" or draft.design_run_id != checked_run_id
            or draft.lease_expires_at != checked_lease):
        status = "missing" if draft is None else draft.status
        await db.rollback()
        return status
    source, target = specs[draft.source_spec_id], specs[draft.spec_id]
    active = await capture_geometry(db, draft.project_id)
    if (not source.is_latest or source_state(source, active) != draft.source_state_sha256
            or not await is_current_run(db, source.id, draft.source_run_id)):
        # A late result never replaces newer work.
        draft.status, draft.gates, draft.gate_status = "superseded", gates, None
        await db.commit()
        return "superseded"
    await SpecService(db).require_unsigned(source.id)
    await apply_geometry(db, draft.project_id, draft.geometry)
    for spec in specs.values():
        spec.is_latest = spec.id == target.id
    draft.status, draft.gates, draft.gate_status = "promoted", gates, gate_status(gates)
    draft.promoted_at = func.now()
    event = {"spec_id": str(target.id), "previous_spec_id": str(source.id), "project_id": str(draft.project_id),
             "version": target.version, "edited_fields": ["brief_configuration.approved_layout"],
             "revised_by": str(target.created_by)}
    await db.commit()
    await EventBus.emit(SPEC_REVISED, event)
    return "promoted"


async def _issue_documents(db: AsyncSession, run_id: uuid.UUID, deadline: float | None) -> bool:
    """Make every document of the run once. Return False when time ran out before the end."""
    from app.api.exports import export_service
    from app.services.exports import BatchSupersededError

    clock = asyncio.get_running_loop().time
    while not await export_service.batch_covers_run(db, run_id):
        batch_id, _ = await export_service.claim_batch(db, run_id)
        opened = await export_service.open_batch(db, batch_id)
        if opened is not None:
            _, worker_id = opened
            try:
                await export_service.generate_all(
                    db, run_id, batch_id=batch_id, release_read_transaction=True,
                    worker_id=worker_id, deadline=deadline)
            except BatchSupersededError:
                await db.rollback()
                continue
            except Exception as exc:
                await db.rollback()
                await export_service.fail_batch(
                    db, run_id, batch_id, worker_id=worker_id, reason=str(exc) or type(exc).__name__)
                raise
            # The worker leaves documents behind only when its time is over.
            return deadline is None or clock() < deadline or not await export_service.hand_over(
                db, batch_id, worker_id)
        # A reader asked for the same documents first. That worker makes them for this draft too.
        if deadline is not None and clock() >= deadline:
            return False
        await asyncio.sleep(_BATCH_POLL_SECONDS)
    return True


async def finish_draft(draft_row_id: uuid.UUID, run_id: uuid.UUID, *, deadline: float | None = None) -> bool:
    """Issue the documents of a calculated draft, then promote it. Return whether work is left.

    Documents are rendered without holding a transaction. One worker owns the draft at a time.
    """
    from app.services.exports import MAX_BATCH_ATTEMPTS

    async with database._get_session_factory()() as db:
        owned: tuple[Any, ...] = (
            LayoutDraft.id == draft_row_id, LayoutDraft.design_run_id == run_id, LayoutDraft.status == "checking")

        worker_id = uuid.uuid4()

        async def extend(duration: timedelta, *condition: Any) -> datetime | None:
            until = await db.scalar(update(LayoutDraft).where(*owned, *condition).values(
                lease_expires_at=func.now() + duration, worker_id=worker_id,
            ).returning(LayoutDraft.lease_expires_at).execution_options(synchronize_session=False))
            await db.commit()
            return until

        lease = await extend(WORKER_LEASE, resumable())
        if lease is None:
            return False
        owned += (LayoutDraft.worker_id == worker_id,)
        try:
            async with renewed(update(LayoutDraft).where(*owned).values(
                lease_expires_at=func.now() + WORKER_LEASE,
            )):
                issued = await _issue_documents(db, run_id, deadline)
            if not issued:
                await extend(timedelta())
                return True
            # The exact lease proves ownership during the switch, so it stays fixed from here.
            lease = await extend(LEASE)
            if lease is None:
                return False
            owned += (LayoutDraft.lease_expires_at == lease,)
            if await _count_check(db, run_id) > MAX_BATCH_ATTEMPTS:
                # The check itself stopped the server each time, so it must not start again by itself.
                await db.execute(update(LayoutDraft).where(*owned).values(
                    status="held", gates=[_INTERRUPTED], gate_status="GATE_FAILED"))
                await db.commit()
                return False
            status = await promote(db, draft_row_id, expected_run=run_id, expected_lease=lease)
            logger.info("Layout draft %s: %s", draft_row_id, status)
        except Exception as exc:
            logger.exception("Layout draft %s was not promoted", draft_row_id)
            await db.rollback()
            await db.execute(update(LayoutDraft).where(*owned).values(
                status="held", gates=[gate("PROMOTION", [type(exc).__name__])], gate_status="GATE_FAILED"))
            await db.commit()
        return False


async def _count_check(db: AsyncSession, run_id: uuid.UUID) -> int:
    """Count one more check of this run. Its finished batch keeps the number across servers."""
    attempts = await db.scalar(update(ExportBatch).where(
        ExportBatch.design_run_id == run_id, ExportBatch.status != "processing",
    ).values(attempts=ExportBatch.attempts + 1).returning(ExportBatch.attempts).execution_options(
        synchronize_session=False))
    await db.commit()
    return attempts or 0
