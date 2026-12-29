"""
Design Runs API Routes — /api/v1/projects/{project_id}/design-runs
===================================================================
Endpoints:
  POST   /projects/{project_id}/design-runs        — Create & execute a design run
  GET    /projects/{project_id}/design-runs         — List design runs for project
  GET    /design-runs/{design_run_id}               — Get single design run
  GET    /design-runs/{design_run_id}/calc-results  — Get calc results for run
  GET    /design-runs/{design_run_id}/boq           — Get BOQ items for run
  GET    /design-runs/{design_run_id}/design-checks — Measured usability points of the plan
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.money import sum_thb
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.models.drawing_export import ExportBatch
from app.models.layout_draft import LayoutDraft
from app.models.run_results import DesignRun
from app.services import document_jobs
from app.services.calculators.optional_scope import OptionalDraft, OptionalReview, optional_context, optional_review
from app.security.project_access import (
    AccessPolicy,
    require_design_run_access,
    require_project_access,
)
from app.schemas.design_runs import (
    BOQItemResponse,
    BOQSummaryResponse,
    CalcResultResponse,
    CreateDesignRunRequest,
    DesignRunListResponse,
    DesignRunResponse,
    RunHistoryEntry,
    RunHistoryPage,
)
from app.services.design_runs import (
    SpecRevisionSupersededError,
    create_design_run,
    execute_design_run,
    get_boq_for_run,
    get_calc_results_for_run,
    list_design_runs,
)

router = APIRouter(tags=["Design Runs"])
logger = logging.getLogger("scaffold.api.design_runs")


# ── POST /projects/{project_id}/design-runs ─────────────────────────────


@router.post(
    "/projects/{project_id}/design-runs",
    response_model=DesignRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create & execute a design run",
    description=(
        "Creates a new design run for the given project + spec version, "
        "then immediately executes all discipline calculators. "
        "Returns the completed (or failed) run with result_summary."
    ),
)
async def create_and_run_design(
    payload: CreateDesignRunRequest,
    background_tasks: BackgroundTasks,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DesignRun:
    """Create a design run and execute all discipline calculators."""
    reserved_id = None
    if payload.request_id is not None:
        # The scoped primary key survives replacement of pending input_snapshot.
        # Serialize the lookup and pending INSERT only; calculation runs unlocked.
        bound = await db.scalar(
            select(ProjectSpec.id)
            .where(ProjectSpec.id == payload.spec_id, ProjectSpec.project_id == project.id)
            .with_for_update()
        )
        if bound is None:
            raise HTTPException(status_code=404, detail="ProjectSpec does not belong to the requested project")
        scope = (project.id, current_user.id, payload.spec_id, payload.price_book_id,
                 payload.region_code, payload.panel_profile, payload.request_id)
        reserved_id = uuid.uuid5(uuid.NAMESPACE_URL, "scaffold/design-run/" + "/".join(map(str, scope)))
        existing = await db.scalar(
            select(DesignRun).where(
                DesignRun.id == reserved_id, DesignRun.project_id == project.id,
                DesignRun.spec_id == bound, DesignRun.created_by == current_user.id,
            )
        )
        if existing is not None:
            if existing.status == "completed":
                return existing
            failed = existing.status == "failed"
            raise HTTPException(status_code=409, detail={
                "code": "RUN_FAILED" if failed else "RUN_IN_PROGRESS",
                "message": "Run failed; start a new attempt" if failed else "Run already in progress",
            })

    # Create pending run
    run = await create_design_run(
        db=db,
        project_id=project.id,
        spec_id=payload.spec_id,
        user_id=current_user.id,
        price_book_id=payload.price_book_id,
        region_code=payload.region_code,
        panel_profile=payload.panel_profile,
        reserved_id=reserved_id,
    )

    finished = await execute_run_or_http_error(db, run.id)
    if settings.AUTO_ISSUE_DOCUMENTS:
        await _start_documents(db, finished.id, background_tasks)
    return finished


async def _start_documents(db: AsyncSession, run_id: uuid.UUID, background_tasks: BackgroundTasks) -> None:
    """Give the documents of a completed run a worker. The run never fails because of them."""
    try:
        batch_id = await db.scalar(select(ExportBatch.batch_id).where(
            ExportBatch.design_run_id == run_id, ExportBatch.status == "processing"))
        if batch_id is not None and not await document_jobs.hand_off("export", batch_id):
            background_tasks.add_task(document_jobs.run, "export", batch_id)
    except Exception:
        # The saved batch waits for recovery, so the finished run is still the right answer.
        logger.exception("The documents of run %s wait for recovery", run_id)


async def execute_run_or_http_error(
    db: AsyncSession, run_id: uuid.UUID, *, draft: LayoutDraft | None = None,
) -> DesignRun:
    """Execute a pending run and translate design conflicts for API callers."""
    try:
        run = await (execute_design_run(db, run_id) if draft is None
                     else execute_design_run(db, run_id, layout_draft=draft))
    except HTTPException:
        raise
    except SpecRevisionSupersededError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.detail) from exc
    except ValueError as exc:
        from app.services.calculators.stair_geometry import StairGeometryInputError
        from app.services.site_spec_fields import SiteInputError

        if isinstance(exc, SiteInputError) and exc.detail["field_path"] == "brief_configuration.pilot_layout":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={**exc.detail, "code": "NEEDS_ENGINEER_INPUT"},
            ) from exc
        if isinstance(exc, StairGeometryInputError):
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=exc.detail) from exc
        message = str(exc)
        engineer_input_marker = "NEEDS_ENGINEER_INPUT:"
        if engineer_input_marker in message:
            detail = message.split(engineer_input_marker, 1)[1]
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "NEEDS_ENGINEER_INPUT",
                    "message": detail.strip() or "Design input needs review",
                },
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design run execution failed unexpectedly",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design run execution failed unexpectedly",
        ) from exc

    return run


@router.get("/projects/{project_id}/run-history", response_model=RunHistoryPage)
async def project_run_history(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    run_id: uuid.UUID | None = None,
    compare_id: uuid.UUID | None = None,
) -> RunHistoryPage:
    """Page through runs or resolve both sides of a comparison in this project."""
    if compare_id is not None and run_id is None:
        raise HTTPException(status_code=422, detail="Specify a base run to compare")
    requested = {value for value in (run_id, compare_id) if value is not None}

    # As for document bundles, running a spec twice only makes the last
    # completed run current. Apply this rule independently of pagination.
    current = (
        select(DesignRun.id)
        .join(ProjectSpec, ProjectSpec.id == DesignRun.spec_id)
        .where(
            ProjectSpec.project_id == project.id,
            ProjectSpec.is_latest.is_(True),
            DesignRun.project_id == project.id,
            DesignRun.status == "completed",
        )
        .order_by(ProjectSpec.version.desc(), DesignRun.created_at.desc(), DesignRun.id.desc())
        .limit(1)
        .correlate(None)
        .scalar_subquery()
    )
    stmt = (
        select(
            DesignRun.id, DesignRun.project_id, DesignRun.spec_id, ProjectSpec.version,
            DesignRun.status, DesignRun.created_at, LayoutDraft.status.label("draft_status"),
            DesignRun.id.is_not_distinct_from(current).label("is_current"),
        )
        .join(ProjectSpec, ProjectSpec.id == DesignRun.spec_id)
        .outerjoin(LayoutDraft, (LayoutDraft.spec_id == ProjectSpec.id)
                   & (LayoutDraft.project_id == project.id))
        .where(DesignRun.project_id == project.id, ProjectSpec.project_id == project.id)
        .order_by(DesignRun.created_at.desc(), DesignRun.id.desc())
    )
    if requested:
        stmt = stmt.where(DesignRun.id.in_(requested))
        limit = len(requested)
    else:
        stmt = stmt.offset(offset)
    rows = (await db.execute(stmt.limit(limit + 1))).all()
    if requested and {row.id for row in rows} != requested:
        raise HTTPException(status_code=404, detail="Revision unavailable for this project")
    return RunHistoryPage(
        project_id=project.id,
        runs=[RunHistoryEntry.model_validate(row) for row in rows[:limit]],
        has_more=len(rows) > limit,
    )


# ── GET /projects/{project_id}/design-runs ──────────────────────────────


@router.get(
    "/projects/{project_id}/design-runs",
    response_model=DesignRunListResponse,
    summary="List design runs for a project",
    description="Return all design runs for a project, newest first.",
)
async def list_project_runs(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DesignRunListResponse:
    """List design runs for a project."""
    runs, total = await list_design_runs(db, project_id=project.id)
    return DesignRunListResponse(
        runs=[DesignRunResponse.model_validate(r) for r in runs],
        total=total,
    )


# ── GET /design-runs/{design_run_id} ────────────────────────────────────


@router.get(
    "/design-runs/{design_run_id}",
    response_model=DesignRunResponse,
    summary="Get a single design run",
    description="Return a single design run by ID with result_summary.",
)
async def get_design_run_by_id(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DesignRun:
    """Get a single design run by ID."""
    return run


# ── GET /design-runs/{design_run_id}/calc-results ───────────────────────


@router.get(
    "/design-runs/{design_run_id}/calc-results",
    response_model=list[CalcResultResponse],
    summary="Get calc results for a design run",
    description="Return all calculation results for the given run.",
)
async def get_calc_results(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, metadata_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[CalcResultResponse]:
    """Get all calc results for a design run."""
    results = await get_calc_results_for_run(db, run.id)
    return [CalcResultResponse.model_validate(r) for r in results]


# ── GET /design-runs/{design_run_id}/design-checks ──────────────────────


@router.get("/design-runs/{design_run_id}/design-checks", summary="Measured usability points of the plan")
async def get_design_checks(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Places, measured values and limits for review. Nothing in the design changes."""
    from app.services.calculators.design_checks import run_design_checks
    from app.services.exports import ExportService, _build_generator_input

    try:
        loaded = await ExportService()._load_generation_data(db, run.id, authorized_run=run)
        result = run_design_checks(_build_generator_input(*loaded))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="ตรวจผังของรุ่นแบบนี้ไม่ได้ ข้อมูลต้นทางไม่ครบ") from exc
    if result is None:
        raise HTTPException(status_code=409, detail="รุ่นแบบนี้ไม่มีผังที่บันทึกไว้ให้วัด")
    return {"run_id": str(run.id), **result}


# ── GET /design-runs/{design_run_id}/boq ────────────────────────────────


@router.get(
    "/design-runs/{design_run_id}/boq",
    response_model=BOQSummaryResponse,
    summary="Get BOQ items for a design run",
    description=(
        "Return all BOQ items for the given run with per-discipline "
        "totals and grand total."
    ),
)
async def get_boq(
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    include_review: bool = False,
) -> BOQSummaryResponse:
    """Get all BOQ items for a design run with totals."""
    review = None
    snapshot = run.input_snapshot or {}
    validate_budget = snapshot.get("boq_budget_review_version") == 1
    if include_review or validate_budget:
        from app.services.exports import ExportService, _build_generator_input
        from app.services.generators.estimate_review import estimate_review

        try:
            loaded = await ExportService()._load_generation_data(db, run.id, authorized_run=run)
            source = _build_generator_input(*loaded)
            review = estimate_review(source, include_supplement=True)
            if include_review and run.status == "completed":
                review["optional_scope"] = optional_context(source, review)
            items = loaded[4]
        except ValueError as exc:
            raise HTTPException(status_code=409, detail="ตรวจข้อมูลต้นทางของประมาณการรอบนี้ไม่ได้") from exc
    else:
        items = await get_boq_for_run(db, run.id)
    item_responses = [BOQItemResponse.model_validate(it) for it in items]

    # Compute totals
    discipline_totals: dict[str, float] = {}
    for it in item_responses:
        discipline_totals.setdefault(it.discipline, 0.0)
        discipline_totals[it.discipline] = sum_thb(
            (discipline_totals[it.discipline], it.total_price_thb)
        )

    grand_total = sum_thb(it.total_price_thb for it in item_responses)

    return BOQSummaryResponse(
        items=item_responses,
        grand_total_thb=grand_total,
        discipline_totals=discipline_totals,
        item_count=len(item_responses),
        review=review if include_review else None,
        provisional_estimate=(review.get("boq_budget") if validate_budget and review is not None else
                              snapshot.get("boq_budget") or (snapshot.get("preliminary_estimate") or {}).get("provisional")),
    )


@router.post(
    "/design-runs/{design_run_id}/boq/optional",
    response_model=OptionalReview,
    summary="Compare optional work with this run's BOQ without changing the saved design",
)
async def review_optional_work(
    draft: OptionalDraft,
    run: DesignRun = Depends(require_design_run_access(AccessPolicy.READ, snapshot_only=True)),
    db: AsyncSession = Depends(get_db),
    workbook: bool = False,
) -> OptionalReview | Response:
    from app.services.exports import ExportService, _build_generator_input
    from app.services.generators.estimate_review import estimate_review
    from app.services.generators.optional_boq import optional_workbook

    if run.status != "completed" or (run.id, run.project_id, run.spec_id) != (
        draft.run_id, draft.project_id, draft.spec_id
    ):
        raise HTTPException(status_code=409, detail="ข้อมูลไม่ตรงกับรอบที่เสร็จแล้ว")
    try:
        loaded = await ExportService()._load_generation_data(db, run.id, authorized_run=run)
        source = _build_generator_input(*loaded)
        review = await asyncio.to_thread(estimate_review, source, include_supplement=True)
        result = optional_review(source, review, draft)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail="ตรวจรุ่นและยอด BOQ ก่อนรวมงานเพิ่ม") from exc
    if not workbook:
        return result
    return Response(
        content=await asyncio.to_thread(optional_workbook, result, review),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="BOQ-optional-{run.id}.xlsx"',
            "Cache-Control": "private, no-store",
        },
    )
