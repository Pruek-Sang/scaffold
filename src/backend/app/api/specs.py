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

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.spec import ProjectSpecCreate, ProjectSpecRead, ProjectSpecUpdate
from app.schemas.filters import SpecFilterParams, SpecSortParams
from app.auth.dependencies import require_role
from app.services.spec_service import SpecService

router = APIRouter(
    prefix="/projects/{project_id}/specs",
    tags=["Project Specs"],
)


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession
) -> None:
    """Verify project exists, raise 404 if not."""
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=ProjectSpecRead, status_code=201)
async def create_spec(
    project_id: uuid.UUID,
    payload: ProjectSpecCreate,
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
        project_id=project_id,
        current_user=current_user,
        **payload.model_dump(),
    )


@router.get("", response_model=PaginatedResponse[ProjectSpecRead])
async def list_specs(
    project_id: uuid.UUID,
    filters: SpecFilterParams = Depends(),
    sort: SpecSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ProjectSpecRead]:
    """List spec versions for a project with filtering, sorting, pagination."""
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(ProjectSpec, db)
    filter_dict = filters.model_dump(exclude_none=True)
    filter_dict["project_id"] = str(project_id)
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
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    """Get a specific spec version by ID."""
    await _verify_project_exists(project_id, db)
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


@router.patch("/{spec_id}", response_model=ProjectSpecRead)
async def update_spec_status(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    payload: ProjectSpecUpdate,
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
        project_id=project_id,
        spec_id=spec_id,
        data=data,
        current_user=current_user,
    )


@router.post("/{spec_id}/finalize", response_model=ProjectSpecRead)
async def finalize_spec(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> ProjectSpec:
    """Finalize a spec version (status = 'finalized', immutable forever).

    Only Project Owner or Design Engineer can finalize.
    """
    service = SpecService(db)
    return await service.finalize_spec(
        project_id=project_id,
        spec_id=spec_id,
        current_user=current_user,
    )
