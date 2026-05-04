"""
Project CRUD Routes — /api/v1/projects
=======================================
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.repositories.base import BaseRepository
from app.services.base import BaseService
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.schemas.filters import ProjectFilterParams, ProjectSortParams
from app.auth.dependencies import require_role

router = APIRouter(prefix="/projects", tags=["Projects"])


# ── Dependency factories ────────────────────────────────────────────

def _get_repo(db: AsyncSession = Depends(get_db)) -> BaseRepository[Project]:
    return BaseRepository(Project, db)


def _get_service(
    repo: BaseRepository[Project] = Depends(_get_repo),
) -> BaseService[Project, ProjectCreate, ProjectUpdate]:
    return BaseService(repo)


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=ProjectRead, status_code=201)
async def create_project(
    payload: ProjectCreate,
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Project:
    return await service.create(payload)


@router.get("", response_model=PaginatedResponse[ProjectRead])
async def list_projects(
    filters: ProjectFilterParams = Depends(),
    sort: ProjectSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ProjectRead]:
    repo = BaseRepository(Project, db)
    filter_dict = filters.model_dump(exclude_none=True)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters=filter_dict if filter_dict else None,
        sort_by=sort.sort_by,
        order=sort.order,
    )
    return PaginatedResponse(
        items=items, total=total,  # type: ignore[arg-type]
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project_id: uuid.UUID,
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Project:
    return await service.get_by_id(project_id)


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Project:
    return await service.update(project_id, payload)


@router.delete("/{project_id}", status_code=204)
async def delete_project(
    project_id: uuid.UUID,
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> None:
    # service.delete() already raises 404 if not found
    await service.delete(project_id)
