"""
Assumption CRUD + Lifecycle Routes — /api/v1/projects/.../specs/.../assumptions
================================================================================

All routes are nested under a project + spec path and require
authentication with role ``Project Owner``, ``Design Engineer``, or
``Contractor``.

Routes:
  - POST   .../assumptions           — Create a new assumption
  - GET    .../assumptions           — List assumptions for a spec
  - GET    .../assumptions/{id}      — Get a single assumption
  - PATCH  .../assumptions/{id}      — Update assumption text/confidence
  - POST   .../assumptions/{id}/transition — Change assumption status
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.models.bim_core import Assumption
from app.schemas.assumption import (
    AssumptionCreate,
    AssumptionRead,
    AssumptionStatusChange,
    AssumptionUpdate,
)
from app.schemas.common import PaginatedResponse, PaginationParams
from app.services.assumption_service import AssumptionService
from app.auth.dependencies import require_role

router = APIRouter(
    prefix="/projects/{project_id}/specs/{spec_id}/assumptions",
    tags=["Assumptions"],
)


# ── Helpers ─────────────────────────────────────────────────────────


async def _get_assumption_or_404(
    assumption_id: uuid.UUID,
    spec_id: uuid.UUID,
    service: AssumptionService,
) -> Assumption:
    """Fetch assumption by ID, verifying it belongs to the given spec.

    Raises:
        HTTPException 404: If the assumption is not found or does not
                           belong to the specified spec.
    """
    assumption = await service.get_by_id(assumption_id)
    if assumption is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assumption not found",
        )
    if assumption.project_spec_id != spec_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Assumption not found in this spec",
        )
    return assumption


async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession
) -> None:
    """Raise 404 if the project does not exist."""
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _verify_spec_belongs_to_project(
    project_id: uuid.UUID, spec_id: uuid.UUID, db: AsyncSession
) -> ProjectSpec:
    """Verify the spec exists and belongs to the given project.

    Returns the matched :class:`ProjectSpec` or raises 404.
    """
    stmt = select(ProjectSpec).where(
        ProjectSpec.id == spec_id,
        ProjectSpec.project_id == project_id,
    )
    result = await db.execute(stmt)
    spec = result.scalars().first()
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Spec version not found in this project",
        )
    return spec


# ── Routes ──────────────────────────────────────────────────────────


@router.post("", response_model=AssumptionRead, status_code=201)
async def create_assumption(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    payload: AssumptionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor"),
    ),
) -> AssumptionRead:
    """Create a new assumption for the given spec."""
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    service = AssumptionService(db)
    try:
        assumption = await service.create(
            project_spec_id=spec_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    return AssumptionRead.model_validate(assumption)


@router.get("", response_model=PaginatedResponse[AssumptionRead])
async def list_assumptions(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor"),
    ),
) -> PaginatedResponse[AssumptionRead]:
    """List all assumptions for a given spec, with pagination."""
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    service = AssumptionService(db)
    items, total = await service.list_for_spec(
        project_spec_id=spec_id,
        offset=pagination.offset,
        limit=pagination.limit,
    )

    return PaginatedResponse(
        items=[AssumptionRead.model_validate(a) for a in items],
        total=total,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.get("/{assumption_id}", response_model=AssumptionRead)
async def get_assumption(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    assumption_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor"),
    ),
) -> AssumptionRead:
    """Get a single assumption by ID, validating it belongs to the given spec."""
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    service = AssumptionService(db)
    assumption = await _get_assumption_or_404(assumption_id, spec_id, service)

    return AssumptionRead.model_validate(assumption)


@router.patch("/{assumption_id}", response_model=AssumptionRead)
async def update_assumption(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    assumption_id: uuid.UUID,
    payload: AssumptionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor"),
    ),
) -> AssumptionRead:
    """Update assumption text, confidence, or source.

    Does **not** change the status field. Use the ``/transition``
    endpoint for status changes.
    """
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    service = AssumptionService(db)
    # Validate the assumption belongs to this spec before mutating
    await _get_assumption_or_404(assumption_id, spec_id, service)

    try:
        assumption = await service.update(
            assumption_id,
            **payload.model_dump(exclude_unset=True),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    return AssumptionRead.model_validate(assumption)


@router.post("/{assumption_id}/transition", response_model=AssumptionRead)
async def transition_assumption(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    assumption_id: uuid.UUID,
    payload: AssumptionStatusChange,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Contractor"),
    ),
) -> AssumptionRead:
    """Transition an assumption to a new status.

    Validates the transition against the assumption lifecycle state
    machine. On success, emits an ``assumption.changed`` event.
    """
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    service = AssumptionService(db)
    # Validate the assumption belongs to this spec before mutating
    await _get_assumption_or_404(assumption_id, spec_id, service)

    try:
        assumption = await service.transition(
            assumption_id,
            target_status=payload.status,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    return AssumptionRead.model_validate(assumption)
