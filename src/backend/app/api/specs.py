"""
ProjectSpec CRUD Routes — /api/v1/projects/{project_id}/specs
===============================================================
Versioned BIM spec with service-layer business rules.

Business rules (delegated to SpecService):
  - Spec version creation with is_latest management
  - Immutability: only is_latest=True specs can be updated
  - Engineer-only field enforcement on spec_json changes
  - Event emission (SPEC_CREATED, SPEC_UPDATED, SPEC_FINALIZED)
  - Finalization endpoint (POST /{spec_id}/finalize)
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, load_only

from app.api.design_runs import execute_run_or_http_error
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.models.layout_draft import LayoutDraft
from app.models.run_results import DesignRun
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.spec import (
    LayoutDraftRead,
    LayoutPromotionRead,
    ProjectSpecCreate,
    ProjectSpecRead,
    ProjectSpecUpdate,
    SpecLayoutCommitRequest,
    SpecLayoutCommitResponse,
    SpecLayoutPreviewRequest,
    SpecReviseRequest,
)
from app.schemas.filters import SpecFilterParams, SpecSortParams
from app.auth.dependencies import require_role
from app.services import document_jobs, layout_drafts
from app.services.bounded_relayout import (
    LayoutChangeRequest,
    LayoutPolicy,
    SourceLayoutMismatch,
    default_company_layout_policy,
    solve_bounded_relayout,
)
from app.services.design_runs import create_design_run
from app.services.layout_gates import gate
from app.services.pilot_layout import APPROVED_SCHEMA, FIXED_FRAME
from app.services.spec_service import SpecService
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)

logger = logging.getLogger("scaffold.specs")

router = APIRouter(
    prefix="/projects/{project_id}/specs",
    tags=["Project Specs"],
)


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=ProjectSpecRead, status_code=201)
async def create_spec(
    payload: ProjectSpecCreate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    """Create a new spec version.

    Delegates to SpecService which handles:
    - is_latest management (marks prior versions as not latest)
    - Version auto-increment with retry on IntegrityError
    - Event emission (SPEC_CREATED)
    """
    service = SpecService(db)
    return await service.create_spec(
        project_id=project.id,
        current_user=current_user,
        **payload.model_dump(),
    )


@router.get("", response_model=PaginatedResponse[ProjectSpecRead])
async def list_specs(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    filters: SpecFilterParams = Depends(),
    sort: SpecSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ProjectSpecRead]:
    """List spec versions for a project with filtering, sorting, pagination."""
    repo = BaseRepository(ProjectSpec, db)
    filter_dict = filters.model_dump(exclude_none=True)
    filter_dict["project_id"] = str(project.id)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,  # type: ignore[arg-type]
        offset=pagination.offset, limit=pagination.limit,
    )


# This fixed path must stay above "/{spec_id}".
@router.get("/layout-drafts", response_model=list[LayoutDraftRead])
async def list_layout_drafts(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
) -> list[LayoutDraftRead]:
    """List the newest swapped layouts that are not the active design, so each can be opened by its run."""
    # A stopped calculation is held once its promotion is read. Say so here without a write.
    stopped = layout_drafts.interrupted()
    rows = await db.execute(
        select(
            LayoutDraft.spec_id, ProjectSpec.version, LayoutDraft.source_spec_id, LayoutDraft.design_run_id,
            DesignRun.status.label("run_status"),
            case((stopped, "held"), else_=LayoutDraft.status).label("status"),
            case((stopped, "GATE_FAILED"), else_=LayoutDraft.gate_status).label("gate_status"),
            LayoutDraft.created_at,
        )
        .join(ProjectSpec, ProjectSpec.id == LayoutDraft.spec_id)
        .outerjoin(DesignRun, DesignRun.id == LayoutDraft.design_run_id)
        .where(LayoutDraft.project_id == project.id, LayoutDraft.status != "promoted")
        .order_by(LayoutDraft.created_at.desc(), LayoutDraft.id.desc())
        .limit(20)
    )
    return [LayoutDraftRead.model_validate(row) for row in rows]


@router.get("/{spec_id}", response_model=ProjectSpecRead)
async def get_spec(
    spec_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    """Get a specific spec version by ID."""
    stmt = select(ProjectSpec).where(
        ProjectSpec.id == spec_id,
        ProjectSpec.project_id == project.id,
    )
    result = await db.execute(stmt)
    spec = result.scalars().first()
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Spec version not found in this project",
        )
    return spec


@router.patch("/{spec_id}", response_model=ProjectSpecRead)
async def update_spec_status(
    spec_id: uuid.UUID,
    payload: ProjectSpecUpdate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    """Update a spec version.

    Delegates to SpecService which enforces:
    - Immutability: only is_latest=True specs can be updated
    - Engineer-only field checks on spec_json changes
    - Event emission (SPEC_UPDATED)
    """
    service = SpecService(db)
    data = payload.model_dump(exclude_unset=True)
    return await service.update_spec(
        project_id=project.id,
        spec_id=spec_id,
        data=data,
        current_user=current_user,
    )


@router.post("/{spec_id}/finalize", response_model=ProjectSpecRead)
async def finalize_spec(
    spec_id: uuid.UUID,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> ProjectSpec:
    """Finalize a spec version (status = 'finalized', immutable forever).

    Only Project Owner or Design Engineer can finalize.
    """
    service = SpecService(db)
    return await service.finalize_spec(
        project_id=project.id,
        spec_id=spec_id,
        current_user=current_user,
    )


@router.post("/{spec_id}/revise", response_model=ProjectSpecRead)
async def revise_spec(
    spec_id: uuid.UUID,
    payload: SpecReviseRequest,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    """Create a new spec version with inline LOD 200-300 edits.

    1. Validate spec exists and is the latest version.
    2. Deep-merge dotted-path edits into the existing spec_json.
    3. Check RBAC: if any changed field is engineer_only, require Design Engineer role.
    4. Check signed discipline locks.
    5. Create NEW ProjectSpec row (version+1, is_latest=True, source_type="inline_edit").
    6. Emit SPEC_REVISED event.
    7. Return new spec.
    """
    _reject_unsolved_layout(payload.edits)
    service = SpecService(db)
    return await service.revise_spec(
        project_id=project.id,
        spec_id=spec_id,
        edits=payload.edits,
        current_user=current_user,
    )


@router.post("/{spec_id}/layout-preview")
async def preview_bounded_layout(
    spec_id: uuid.UUID,
    payload: SpecLayoutPreviewRequest,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor", "Sales Advisor", "Sales")
    ),
) -> JSONResponse:
    """Read-only bounded room re-layout preview inside the company-approved frame (#139).

    Never mutates specs, never creates a DesignRun, and derives policy strictly from the
    persisted spec rather than client-supplied privileges or policy overrides.
    """
    _ = current_user
    spec, preview = await _solve_layout(spec_id, payload, project, db)
    return JSONResponse(
        content={**preview, "project_id": str(project.id), "spec_id": str(spec.id)},
        headers={"Cache-Control": "private, no-store"},
    )


def _reject_unsolved_layout(edits: dict[str, Any]) -> None:
    """Only layout-commit may write solved rooms or layout policy."""
    whole = edits.get("brief_configuration")
    for blocked, code, msg in (
        ("approved_layout", "LAYOUT_COMMIT_REQUIRED", "Approved rooms can only change through layout-commit."),
        ("layout_policy", "LAYOUT_POLICY_LOCKED", "Company layout policy cannot be modified through spec edits."),
    ):
        path = f"brief_configuration.{blocked}"
        if (any(key == path or key.startswith(path + ".") for key in edits)
                or isinstance(whole, dict) and blocked in whole):
            raise HTTPException(status_code=409, detail={"code": code, "message": msg})


def _layout_source(run_id: uuid.UUID, project_id: uuid.UUID, spec_id: uuid.UUID):
    # Preview and commit only need the pilot ledger, not the full calculation.
    return select(
        DesignRun.id, DesignRun.status,
        DesignRun.input_snapshot["brief_configuration"]["pilot_area_ledger"].label("ledger"),
    ).where(DesignRun.id == run_id, DesignRun.project_id == project_id, DesignRun.spec_id == spec_id)


def _layout_inheritance(run_id: uuid.UUID, project_id: uuid.UUID, spec_id: uuid.UUID):
    # create_design_run distinguishes absent keys from explicit JSON nulls.
    # Aggregate only the original keys, without transmitting geometry or reports.
    snapshot = DesignRun.input_snapshot
    entries = func.jsonb_each(case(
        (func.jsonb_typeof(snapshot) == "object", snapshot),
        else_=func.jsonb_build_object(),
    )).table_valued("key", "value")
    inherited = (
        select(func.jsonb_object_agg(entries.c.key, entries.c.value))
        .where(entries.c.key.in_(("auto_panel", "preliminary_basis", "preliminary_price_origin", "preliminary_price_rows")))
        .correlate(DesignRun)
        .scalar_subquery()
    )
    return select(
        DesignRun.price_book_id, DesignRun.standard_profile_id, inherited.label("basis"),
    ).where(DesignRun.id == run_id, DesignRun.project_id == project_id, DesignRun.spec_id == spec_id)


async def _solve_layout(
    spec_id: uuid.UUID, payload: SpecLayoutPreviewRequest, project: Project, db: AsyncSession,
) -> tuple[ProjectSpec, dict[str, Any]]:
    """Solve from the persisted policy. Preview and commit share every check."""
    stmt = select(ProjectSpec).where(
        ProjectSpec.id == spec_id,
        ProjectSpec.project_id == project.id,
    )
    spec = (await db.execute(stmt)).scalars().first()
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Spec version not found in this project",
        )
    if not spec.is_latest:
        raise HTTPException(status_code=409, detail="Layout preview requires the current spec revision.")
    source = None
    source_ledger = None
    if payload.source_run_id is not None:
        try:
            run_id = uuid.UUID(payload.source_run_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid source run ID.") from exc
        source = (await db.execute(_layout_source(run_id, project.id, spec.id))).first()
        if source is None:
            raise HTTPException(status_code=404, detail="Source run not found for this project and spec.")
        source_ledger = source.ledger
        if (source.status != "completed" or not isinstance(source_ledger, dict)
                or source_ledger.get("source_spec_id") != str(spec.id)):
            raise HTTPException(status_code=409, detail="Source run has no matching completed pilot layout.")
        if not await layout_drafts.is_current_run(db, spec.id, source.id):
            raise HTTPException(status_code=409, detail={
                "code": "LAYOUT_RUN_SUPERSEDED", "message": "A newer run of this revision is current. Open it first.",
            })
    spec_json = spec.spec_json if isinstance(spec.spec_json, dict) else {}
    brief_cfg = spec_json.get("brief_configuration")
    if source_ledger is None and isinstance(brief_cfg, dict) and brief_cfg.get("approved_layout") is not None:
        # The catalog plan would silently undo an earlier swap.
        raise HTTPException(status_code=409, detail="Select the calculated run of this swapped layout.")
    pilot_cfg = brief_cfg.get("pilot_layout") if isinstance(brief_cfg, dict) else None
    if source is not None and (pilot_cfg or {}).get("frame_study") != FIXED_FRAME:
        # Refuse before the reader reviews a swap that could never be saved.
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_FRAME_MISMATCH", "message": "This plan was not drafted on the fixed frame.",
        })
    stored_policy = brief_cfg.get("layout_policy") if isinstance(brief_cfg, dict) else None
    if isinstance(stored_policy, dict):
        try:
            policy = LayoutPolicy.model_validate(stored_policy)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Invalid persisted layout_policy: {exc}",
            ) from exc
    else:
        from app.services.archetype_catalog import supports_bounded_relayout

        archetype_id = (
            str(pilot_cfg.get("archetype_id") or "")
            if isinstance(pilot_cfg, dict)
            else ""
        )
        if not supports_bounded_relayout(archetype_id):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Bounded layout preview requires a pilot archetype or persisted layout_policy.",
            )
        mirror_default = bool(pilot_cfg.get("mirror_x", False)) if isinstance(pilot_cfg, dict) else False
        policy = default_company_layout_policy(
            "SC-1F-MUJI" if archetype_id == "SC-1F-MUJI" else "SC-2F-HIP",
            mirror_x=mirror_default,
        )
    change_req = LayoutChangeRequest(
        swap=payload.swap,
        target_bedrooms=payload.target_bedrooms,
        target_bathrooms=payload.target_bathrooms,
        target_parking_count=payload.target_parking_count,
        mirror_x=payload.mirror_x,
        source_run_id=payload.source_run_id,
        source_revision_id=str(spec.id),
        request_sequence=payload.request_sequence,
    )
    if payload.mirror_x is not None and payload.mirror_x != policy.mirror_x:
        raise HTTPException(status_code=409, detail="A parking-side change requires a new approved layout.")
    try:
        preview = solve_bounded_relayout(policy, change_req, source_ledger=source_ledger)
    except SourceLayoutMismatch as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return spec, preview


@router.post("/{spec_id}/layout-commit", response_model=SpecLayoutCommitResponse, status_code=201)
async def commit_bounded_layout(
    spec_id: uuid.UUID,
    payload: SpecLayoutCommitRequest,
    background_tasks: BackgroundTasks,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> SpecLayoutCommitResponse:
    """Calculate a reviewed preview as a draft, then promote it once every gate passes.

    The client sends identifiers only. Room coordinates come from a fresh server solve.
    The active revision keeps its rooms, run and documents until the draft replaces all of
    them together. Sending the same request again resumes or returns the same draft.
    """
    # A rollback expires loaded rows, so keep the identifiers needed afterwards.
    project_id, user_id = project.id, current_user.id
    draft = await _requested_draft(db, project_id, spec_id, payload)
    if draft is not None and draft.status == "promoted":
        return await _commit_response(db, draft.id)
    if draft is None:
        draft = await _open_draft(spec_id, payload, project, db, current_user)
        draft_row_id, lease, resume_run_id = draft.id, draft.lease_expires_at, None
    else:
        draft_row_id = draft.id
        # The calculation already finished when only the document step was interrupted.
        resume_run_id = draft.design_run_id if draft.status == "checking" else None
        claimed = None if draft.status == "superseded" else await layout_drafts.claim(db, draft_row_id)
        if claimed is None:
            raise HTTPException(status_code=409, detail={
                "code": "LAYOUT_DRAFT_SUPERSEDED" if draft.status == "superseded" else "LAYOUT_COMMIT_IN_PROGRESS",
                "message": "Open the current revision." if draft.status == "superseded"
                else "This layout is already being calculated.",
            })
        lease = claimed
    run_id = resume_run_id
    run_error: Any = None
    if run_id is None:
        run_id, run_error = await _calculate_draft(db, draft_row_id, project_id, user_id)
    if run_error is None and run_id is not None:
        owned = await layout_drafts.start_checking(db, draft_row_id, run_id, lease=lease)
        if owned and not await document_jobs.hand_off("draft", draft_row_id):
            background_tasks.add_task(layout_drafts.finish_draft, draft_row_id, run_id)
    else:
        owned = await layout_drafts.hold(db, draft_row_id, [gate("CALCULATION", [str(run_error)])], lease=lease)
    if not owned:
        # Another request claimed the draft after this lease ended. Answer with that attempt, not this one.
        return await _commit_response(db, draft_row_id)
    return await _commit_response(db, draft_row_id, run_id=run_id, run_error=run_error)


async def _requested_draft(
    db: AsyncSession, project_id: uuid.UUID, spec_id: uuid.UUID, payload: SpecLayoutCommitRequest,
) -> LayoutDraft | None:
    source = (await db.execute(select(ProjectSpec).where(
        ProjectSpec.id == spec_id, ProjectSpec.project_id == project_id,
    ))).scalars().first()
    draft = None if source is None else await layout_drafts.find_request(db, source, payload.draft_id)
    if draft is None or source is None:
        return None
    if draft.source_fingerprint != payload.source_fingerprint or str(draft.source_run_id) != payload.source_run_id:
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_DRAFT_MISMATCH",
            "message": "The preview no longer matches this request. Preview the layout again.",
        })
    # A promoted request stays answerable. Only unfinished work needs a source that is still current.
    if draft.status != "promoted" and not (
            source.is_latest and await layout_drafts.is_current_run(db, source.id, draft.source_run_id)):
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_DRAFT_SUPERSEDED", "message": "Open the current revision.",
        })
    return draft


async def _open_draft(
    spec_id: uuid.UUID, payload: SpecLayoutCommitRequest, project: Project, db: AsyncSession, current_user: User,
) -> LayoutDraft:
    """Validate the request again on the server and save the draft beside the active revision."""
    spec, preview = await _solve_layout(spec_id, payload, project, db)
    if (preview["draft_id"] != str(payload.draft_id)
            or preview["source_fingerprint"] != payload.source_fingerprint):
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_DRAFT_MISMATCH",
            "message": "The preview no longer matches this request. Preview the layout again.",
        })
    if preview["status"] != "FEASIBLE":
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_NOT_FEASIBLE", "message": "Only a feasible preview can be committed.",
            "reasons": preview["infeasibility_reasons"],
        })
    pilot = (spec.spec_json.get("brief_configuration") or {}).get("pilot_layout") or {}
    if (pilot.get("frame_study") != FIXED_FRAME or pilot.get("archetype_id") != preview["archetype_id"]
            or bool(pilot.get("mirror_x", False)) is not preview["mirror_x"]):
        raise HTTPException(status_code=409, detail={
            "code": "LAYOUT_FRAME_MISMATCH",
            "message": "The preview uses the fixed frame. This plan has a different frame or orientation.",
        })
    approved = {
        "schema": APPROVED_SCHEMA,
        **{key: preview[key] for key in (
            "draft_id", "source_fingerprint", "policy_version", "frame_study", "archetype_id", "mirror_x")},
        "source_spec_id": str(spec.id),
        "source_run_id": payload.source_run_id,
        "floors": [{
            "floor_number": floor["floor_number"],
            "rooms": [{key: room[key] for key in (
                "room_code", "slot_code", "name", "room_type", "x_m", "y_m", "width_m", "length_m")}
                for room in floor["rooms"]],
        } for floor in preview["floors"]],
    }
    try:
        revised = await SpecService(db).revise_spec(
            project_id=project.id,
            spec_id=spec_id,
            edits={"brief_configuration.approved_layout": approved},
            current_user=current_user,
            _allow_approved_layout=True,
            _draft={
                "draft_id": payload.draft_id, "source_fingerprint": payload.source_fingerprint,
                "source_run_id": uuid.UUID(payload.source_run_id),
            },
        )
    except ValueError as exc:
        if not str(exc).startswith("NEEDS_"):
            raise
        # The service already rolled back. Keep the source reason for the reviewer.
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail={
            "code": "LAYOUT_NOT_BUILDABLE",
            "message": str(exc),
        }) from exc
    draft = await layout_drafts.open_draft_for_spec(db, revised.id)
    if draft is None:
        raise HTTPException(status_code=500, detail="The layout draft was not saved")
    return draft


async def _calculate_draft(
    db: AsyncSession, draft_row_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID,
) -> tuple[uuid.UUID | None, Any]:
    """Calculate the whole house on the price and standard basis of the source run."""
    run_id: uuid.UUID | None = None
    try:
        draft = await db.get(LayoutDraft, draft_row_id, populate_existing=True)
        source_run = None if draft is None else (await db.execute(
            _layout_inheritance(draft.source_run_id, project_id, draft.source_spec_id)
        )).first()
        if draft is None or source_run is None:
            raise HTTPException(status_code=409, detail="The source run is no longer available.")
        snapshot = source_run.basis
        run_id = (
            await create_design_run(
                db=db,
                project_id=project_id,
                spec_id=draft.spec_id,
                user_id=user_id,
                price_book_id=source_run.price_book_id,
                standard_profile_id=source_run.standard_profile_id,
                inherit_from_snapshot=dict(snapshot) if isinstance(snapshot, dict) else None,
            )
        ).id
        run = await execute_run_or_http_error(db, run_id, draft=draft)
        return run_id, None if run.status == "completed" else f"The design run is {run.status}"
    except HTTPException as exc:
        await db.rollback()
        return run_id, exc.detail
    except Exception as exc:
        # An unexpected failure must not leave the draft leased or touch the active revision.
        logger.exception("Layout draft %s could not be calculated", draft_row_id)
        await db.rollback()
        return run_id, f"{type(exc).__name__}: design run could not be created"


async def _commit_response(
    db: AsyncSession, draft_row_id: uuid.UUID, *, run_id: uuid.UUID | None = None, run_error: Any = None,
) -> SpecLayoutCommitResponse:
    draft = await db.get(
        LayoutDraft, draft_row_id, populate_existing=True,
        options=[defer(LayoutDraft.geometry, raiseload=True)],
    )
    if draft is None:
        raise HTTPException(status_code=404, detail="Layout draft not found")
    run_id = run_id or draft.design_run_id
    run_status = None if run_id is None else await db.scalar(select(DesignRun.status).where(DesignRun.id == run_id))
    version = await db.scalar(select(ProjectSpec.version).where(ProjectSpec.id == draft.spec_id))
    if version is None:
        raise HTTPException(status_code=404, detail="The revision of this layout draft is missing")
    return SpecLayoutCommitResponse(
        spec_id=draft.spec_id, version=version, source_spec_id=draft.source_spec_id, design_run_id=run_id,
        run_status=run_status or "not_created", run_error=run_error,
        promotion=LayoutPromotionRead.model_validate(draft),
    )


@router.get("/{spec_id}/layout-promotion", response_model=LayoutPromotionRead | None)
async def read_layout_promotion(
    spec_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
) -> LayoutDraft | None:
    """Return how far a swapped revision got through its gates. Other revisions return null."""
    # Polling needs the gate findings but never the draft's geometry tables.
    stmt = (
        select(LayoutDraft)
        .where(LayoutDraft.spec_id == spec_id, LayoutDraft.project_id == project.id)
        .options(load_only(
            LayoutDraft.spec_id, LayoutDraft.source_spec_id, LayoutDraft.design_run_id,
            LayoutDraft.status, LayoutDraft.gate_status, LayoutDraft.gates,
            LayoutDraft.promoted_at, raiseload=True,
        ))
    )
    draft = (await db.execute(stmt)).scalars().first()
    if draft is None or draft.status not in ("calculating", "checking"):
        return draft
    if await layout_drafts.release_interrupted(db, project.id, spec_id):
        return (await db.execute(stmt.execution_options(populate_existing=True))).scalars().first()
    # A reader who waits for a stopped worker also brings the next one.
    if (draft.status == "checking" and await layout_drafts.waits_for_worker(db, draft.id)
            and not await document_jobs.hand_off("draft", draft.id)):
        background_tasks.add_task(document_jobs.run, "draft", draft.id)
    return draft
