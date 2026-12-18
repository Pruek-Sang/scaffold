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

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.design_runs import execute_run_or_http_error
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.models.run_results import DesignRun
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.spec import (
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
from app.services.bounded_relayout import (
    LayoutChangeRequest,
    LayoutPolicy,
    SourceLayoutMismatch,
    default_company_layout_policy,
    solve_bounded_relayout,
)
from app.services.design_runs import create_design_run
from app.services.pilot_layout import APPROVED_SCHEMA, FIXED_FRAME
from app.services.spec_service import SpecService
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)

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
    spec, preview, _source = await _solve_layout(spec_id, payload, project, db)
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


async def _solve_layout(
    spec_id: uuid.UUID, payload: SpecLayoutPreviewRequest, project: Project, db: AsyncSession,
) -> tuple[ProjectSpec, dict[str, Any], DesignRun | None]:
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
    source: DesignRun | None = None
    source_ledger = None
    if payload.source_run_id is not None:
        try:
            run_id = uuid.UUID(payload.source_run_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid source run ID.") from exc
        source = (await db.execute(select(DesignRun).where(
            DesignRun.id == run_id, DesignRun.project_id == project.id, DesignRun.spec_id == spec.id,
        ))).scalars().first()
        if source is None:
            raise HTTPException(status_code=404, detail="Source run not found for this project and spec.")
        brief = source.input_snapshot.get("brief_configuration")
        source_ledger = brief.get("pilot_area_ledger") if isinstance(brief, dict) else None
        if (source.status != "completed" or not isinstance(source_ledger, dict)
                or source_ledger.get("source_spec_id") != str(spec.id)):
            raise HTTPException(status_code=409, detail="Source run has no matching completed pilot layout.")
    spec_json = spec.spec_json if isinstance(spec.spec_json, dict) else {}
    brief_cfg = spec_json.get("brief_configuration")
    if source_ledger is None and isinstance(brief_cfg, dict) and brief_cfg.get("approved_layout") is not None:
        # The catalog plan would silently undo an earlier swap.
        raise HTTPException(status_code=409, detail="Select the calculated run of this swapped layout.")
    pilot_cfg = brief_cfg.get("pilot_layout") if isinstance(brief_cfg, dict) else None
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
    return spec, preview, source


@router.post("/{spec_id}/layout-commit", response_model=SpecLayoutCommitResponse, status_code=201)
async def commit_bounded_layout(
    spec_id: uuid.UUID,
    payload: SpecLayoutCommitRequest,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> SpecLayoutCommitResponse:
    """Turn a reviewed preview into a new spec revision, then calculate the whole house again.

    The client sends identifiers only. Room coordinates come from a fresh server solve.
    The revision and its geometry roll back together, so a rejected plan leaves the source untouched.
    """
    spec, preview, source_run = await _solve_layout(spec_id, payload, project, db)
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
    edits: dict[str, Any] = {"brief_configuration.approved_layout": approved}
    # A rollback expires loaded rows, so keep the identifiers needed afterwards.
    project_id, user_id = project.id, current_user.id
    inherited_price_book = source_run.price_book_id if source_run is not None else None
    inherited_std_profile = source_run.standard_profile_id if source_run is not None else None
    inherited_snapshot = (
        dict(source_run.input_snapshot)
        if source_run is not None and isinstance(source_run.input_snapshot, dict)
        else None
    )
    try:
        revised = await SpecService(db).revise_spec(
            project_id=project_id,
            spec_id=spec_id,
            edits=edits,
            current_user=current_user,
            _allow_approved_layout=True,
        )
    except ValueError as exc:
        if not str(exc).startswith("NEEDS_"):
            raise
        # The service already rolled back. Keep the source reason for the reviewer.
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail={
            "code": "LAYOUT_NOT_BUILDABLE",
            "message": str(exc),
        }) from exc
    new_spec_id, version = revised.id, revised.version
    run_id: uuid.UUID | None = None
    run_status = "not_created"
    run_error: Any = None
    try:
        run_id = (
            await create_design_run(
                db=db,
                project_id=project_id,
                spec_id=new_spec_id,
                user_id=user_id,
                price_book_id=inherited_price_book,
                standard_profile_id=inherited_std_profile,
                inherit_from_snapshot=inherited_snapshot,
            )
        ).id
        run_status = "failed"
        run_status = (await execute_run_or_http_error(db, run_id)).status
    except HTTPException as exc:
        # The revision is already saved. Return it with the failure instead of hiding it.
        await db.rollback()
        run_error = exc.detail
    return SpecLayoutCommitResponse(
        spec_id=new_spec_id, version=version, source_spec_id=spec_id,
        design_run_id=run_id, run_status=run_status, run_error=run_error,
    )
