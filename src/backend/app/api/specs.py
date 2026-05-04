"""
ProjectSpec CRUD Routes — /api/v1/projects/{project_id}/specs
===============================================================
Versioned BIM spec with auto-incrementing version numbers.

Business rules:
  - Each new spec version gets version = max(version) + 1 for the project.
  - If no prior version exists, version starts at 1.
  - The project must exist (404 if not).
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.spec import ProjectSpecCreate, ProjectSpecRead, ProjectSpecUpdate
from app.schemas.filters import SpecFilterParams, SpecSortParams
from app.auth.dependencies import get_current_user, require_role

router = APIRouter(
    prefix="/projects/{project_id}/specs",
    tags=["Project Specs"],
)


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession
) -> None:
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _get_next_version(
    project_id: uuid.UUID, db: AsyncSession
) -> int:
    """Return the next version number for a project's specs.

    Retries once on IntegrityError to guard against concurrent inserts.
    """
    stmt = (
        select(func.coalesce(func.max(ProjectSpec.version), 0))
        .where(ProjectSpec.project_id == project_id)
    )
    result = await db.execute(stmt)
    max_version: int = result.scalar_one()
    return max_version + 1


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=ProjectSpecRead, status_code=201)
async def create_spec(
    project_id: uuid.UUID,
    payload: ProjectSpecCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(ProjectSpec, db)
    # Retry loop: allocate version → INSERT; on IntegrityError, rollback
    # and retry once with a fresh version number.
    for _attempt in range(2):
        version = await _get_next_version(project_id, db)
        try:
            return await repo.create(
                project_id=project_id,
                version=version,
                **payload.model_dump(),
            )
        except IntegrityError:
            await db.rollback()
    # Should not reach here under normal concurrency, but guard anyway
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Could not allocate spec version — please retry",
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
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(ProjectSpec, db)
    # Include project_id filter in addition to any query-param filters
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
        items=items, total=total,
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{spec_id}", response_model=ProjectSpecRead)
async def get_spec(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> ProjectSpec:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(ProjectSpec, db)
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
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(ProjectSpec, db)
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
    data = payload.model_dump(exclude_unset=True)
    return await repo.update(spec, **data)
