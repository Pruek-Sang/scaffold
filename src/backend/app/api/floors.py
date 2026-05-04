"""
Floor CRUD Routes — /api/v1/projects/{project_id}/floors
===========================================================
Nested under project. All routes verify the parent project exists.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Floor, Project
from app.repositories.base import BaseRepository
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.floor import FloorCreate, FloorRead, FloorUpdate
from app.schemas.filters import FloorFilterParams, FloorSortParams
from app.auth.dependencies import require_role

router = APIRouter(
    prefix="/projects/{project_id}/floors",
    tags=["Floors"],
)


# ── Helpers ─────────────────────────────────────────────────────────

async def _verify_project_exists(
    project_id: uuid.UUID, db: AsyncSession
) -> None:
    """Raise 404 if the parent project does not exist."""
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _verify_floor_belongs_to_project(
    floor_id: uuid.UUID, project_id: uuid.UUID, db: AsyncSession
) -> Floor:
    """Fetch floor and verify it belongs to the given project. Raises 404."""
    stmt = select(Floor).where(
        Floor.id == floor_id,
        Floor.project_id == project_id,
    )
    result = await db.execute(stmt)
    floor = result.scalars().first()
    if floor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Floor not found for this project",
        )
    return floor


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=FloorRead, status_code=201)
async def create_floor(
    project_id: uuid.UUID,
    payload: FloorCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Floor:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(Floor, db)
    return await repo.create(project_id=project_id, **payload.model_dump())


@router.get("", response_model=PaginatedResponse[FloorRead])
async def list_floors(
    project_id: uuid.UUID,
    filters: FloorFilterParams = Depends(),
    sort: FloorSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[FloorRead]:
    await _verify_project_exists(project_id, db)
    repo = BaseRepository(Floor, db)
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
        items=items, total=total,  # type: ignore[arg-type]
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{floor_id}", response_model=FloorRead)
async def get_floor(
    project_id: uuid.UUID,
    floor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Floor:
    return await _verify_floor_belongs_to_project(floor_id, project_id, db)


@router.patch("/{floor_id}", response_model=FloorRead)
async def update_floor(
    project_id: uuid.UUID,
    floor_id: uuid.UUID,
    payload: FloorUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Floor:
    floor = await _verify_floor_belongs_to_project(floor_id, project_id, db)
    repo = BaseRepository(Floor, db)
    data = payload.model_dump(exclude_unset=True)
    return await repo.update(floor, **data)


@router.delete("/{floor_id}", status_code=204)
async def delete_floor(
    project_id: uuid.UUID,
    floor_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    floor = await _verify_floor_belongs_to_project(floor_id, project_id, db)
    repo = BaseRepository(Floor, db)
    await repo.delete(floor)
