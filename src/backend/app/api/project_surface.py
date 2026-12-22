"""Project command-surface read endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Sequence

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import Select, desc, func, select
from sqlalchemy.orm import defer
from sqlalchemy.sql import Subquery
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import require_role
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.models.drawing_export import Export
from app.models.ops_security import ReviewTask
from app.models.run_results import ValidationResult
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.project_surface import ExportRead, ReviewTaskRead, ValidationResultRead
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)

router = APIRouter(prefix="/projects/{project_id}", tags=["Project Surface"])

async def _verify_project_exists(project_id: uuid.UUID, db: AsyncSession) -> None:
    stmt = select(Project.id).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _paginate(
    stmt: Select[Any],
    db: AsyncSession,
    params: PaginationParams,
) -> tuple[Sequence[Any], int]:
    subq: Subquery = stmt.order_by(None).subquery()  # type: ignore[arg-type]
    count_stmt = select(func.count()).select_from(subq)
    count_result = await db.execute(count_stmt)
    total = count_result.scalar_one()

    result = await db.execute(stmt.offset(params.offset).limit(params.limit))
    return result.scalars().all(), total


@router.get("/validation", response_model=PaginatedResponse[ValidationResultRead])
async def list_project_validation_results(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ValidationResultRead]:
    """List validation results for one project."""

    stmt = (
        select(ValidationResult)
        .where(ValidationResult.project_id == project.id)
        .order_by(desc(ValidationResult.created_at))
    )
    items: Sequence[ValidationResult]
    items, total = await _paginate(stmt, db, pagination)
    return PaginatedResponse(
        items=[ValidationResultRead.model_validate(item) for item in items],
        total=total, offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/exports", response_model=PaginatedResponse[ExportRead])
async def list_project_exports(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ExportRead]:
    """List generated exports for one project."""

    stmt = (
        select(Export)
        .options(defer(Export.content, raiseload=True))
        .where(Export.project_id == project.id)
        .order_by(desc(Export.exported_at))
    )
    items: Sequence[Export]
    items, total = await _paginate(stmt, db, pagination)
    return PaginatedResponse(
        items=[ExportRead.model_validate(item) for item in items],
        total=total, offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/review-tasks", response_model=PaginatedResponse[ReviewTaskRead])
async def list_project_review_tasks(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[ReviewTaskRead]:
    """List review and approval tasks for one project."""

    stmt = (
        select(ReviewTask)
        .where(ReviewTask.project_id == project.id)
        .order_by(desc(ReviewTask.created_at))
    )
    items: Sequence[ReviewTask]
    items, total = await _paginate(stmt, db, pagination)
    return PaginatedResponse(
        items=[ReviewTaskRead.model_validate(item) for item in items],
        total=total, offset=pagination.offset, limit=pagination.limit,
    )
