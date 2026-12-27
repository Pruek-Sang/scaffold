"""
Project CRUD Routes — /api/v1/projects
=======================================
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectMember
from app.repositories.base import BaseRepository
from app.services.base import BaseService
from app.schemas.common import PaginationParams, PaginatedResponse
from app.schemas.project import (
    ProjectCreate,
    ProjectMemberCreate,
    ProjectMemberRead,
    ProjectRead,
    ProjectUpdate,
)
from app.schemas.filters import ProjectFilterParams, ProjectSortParams
from app.auth.dependencies import get_current_user, require_role
from app.security.project_access import (
    AccessPolicy,
    require_project_access,
)

router = APIRouter(prefix="/projects", tags=["Projects"])

PROJECT_CODE_INDEX = "ix_bim_projects_code"
UNIQUE_VIOLATION = "23505"


# ── Dependency factories ────────────────────────────────────────────

def _get_repo(db: AsyncSession = Depends(get_db)) -> BaseRepository[Project]:
    return BaseRepository(Project, db)


def _get_service(
    repo: BaseRepository[Project] = Depends(_get_repo),
) -> BaseService[Project, ProjectCreate, ProjectUpdate]:
    return BaseService(repo)


def _is_duplicate_code(exc: IntegrityError) -> bool:
    """Read the SQLSTATE and constraint that asyncpg reports. The error text also holds submitted values."""
    driver_error = getattr(exc.orig, "__cause__", None)
    return (
        getattr(driver_error, "sqlstate", None) == UNIQUE_VIOLATION
        and getattr(driver_error, "constraint_name", None) == PROJECT_CODE_INDEX
    )


# ── Routes ──────────────────────────────────────────────────────────

@router.post("", response_model=ProjectRead, status_code=201)
async def create_project(
    payload: ProjectCreate,
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> Project:
    """Create a project owned by the current user.

    The ``owner_id`` from the payload is overridden with the current
    user's ID to prevent client-side owner impersonation. Role check
    is retained so users without a valid role receive 403.

    Codes are unique across all projects. A used code returns 409 without
    any detail of the project that holds it.
    """
    payload.owner_id = current_user.id
    try:
        return await service.create(payload)
    except IntegrityError as exc:
        await service.repo.db.rollback()
        if not _is_duplicate_code(exc):
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This project code is already in use. Choose a different code.",
        ) from exc


@router.get("", response_model=PaginatedResponse[ProjectRead])
async def list_projects(
    filters: ProjectFilterParams = Depends(),
    sort: ProjectSortParams = Depends(),
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ProjectRead]:
    """List projects accessible to the current user.

    Returns active projects where the user is the owner OR a ProjectMember.
    Archived projects are hidden from normal product flows; hard purge is a
    separate admin/test-maintenance concern.
    """
    # Build an owner-or-member WHERE clause
    filter_dict = filters.model_dump(exclude_none=True)
    # We need to bypass the generic get_multi_filtered for the
    # ownership filter — we query raw with scoping instead.
    owner_member_filter = or_(
        Project.owner_id == current_user.id,
        Project.id.in_(
            select(ProjectMember.project_id).where(
                ProjectMember.user_id == current_user.id,
            )
        ),
    )

    # Build the select query manually for safe scoping
    active_project_filter = Project.status != "archived"

    stmt = select(Project).where(owner_member_filter, active_project_filter)

    if filter_dict:
        for key, value in filter_dict.items():
            column = getattr(Project, key, None)
            if column is not None:
                stmt = stmt.where(column == value)

    # Use the same access and search predicates for both queries. Transfer one
    # count, not an unbounded list of project IDs to count in Python.
    count_stmt = stmt.with_only_columns(func.count(Project.id))
    total = (await db.execute(count_stmt)).scalar_one()

    # Sorting
    sort_column = getattr(Project, sort.sort_by, Project.created_at)
    if sort.order == "desc":
        stmt = stmt.order_by(sort_column.desc())
    else:
        stmt = stmt.order_by(sort_column.asc())

    stmt = stmt.offset(pagination.offset).limit(pagination.limit)
    result = await db.execute(stmt)
    items: list[Project] = list(result.scalars().all())

    return PaginatedResponse(
        items=items,  # type: ignore[arg-type]
        total=total,
        offset=pagination.offset, limit=pagination.limit,
    )


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(
    project: Project = Depends(require_project_access(AccessPolicy.READ)),
) -> Project:
    """Get a single project. Returns 404 if not found or not accessible."""
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    service: BaseService[Project, ProjectCreate, ProjectUpdate] = Depends(_get_service),
) -> Project:
    """Update a project. Requires WRITE access."""
    return await service.update(project.id, payload)


@router.delete("/{project_id}", status_code=204)
async def delete_project(
    project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Archive a project. Only the project owner can archive.

    Owner-facing delete is intentionally non-destructive: the project becomes
    invisible to normal product access while design runs/specs/exports remain
    retained for audit and future restore/purge policy.
    """
    project.status = "archived"
    await db.commit()


@router.post("/{project_id}/members", response_model=ProjectMemberRead, status_code=201)
async def add_project_member(
    payload: ProjectMemberCreate,
    project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    db: AsyncSession = Depends(get_db),
) -> ProjectMember:
    """Add a member to a project. Only the project owner can add members.

    The caller must be the project owner. The target user must exist
    in the admin.users table. Returns the created ProjectMember record.
    """
    # Verify the target user exists
    user_stmt = select(User).where(User.id == payload.user_id)
    user_result = await db.execute(user_stmt)
    target_user = user_result.scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Check if already a member
    existing_stmt = select(ProjectMember).where(
        ProjectMember.project_id == project.id,
        ProjectMember.user_id == payload.user_id,
    )
    existing_result = await db.execute(existing_stmt)
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this project",
        )

    member = ProjectMember(
        project_id=project.id,
        user_id=payload.user_id,
        role=payload.role,
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return member
