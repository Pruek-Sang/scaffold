"""Project access control dependency — Wave 1 Auth Guard.

Enforces that the authenticated user has a required access level on a
Project before the route handler runs. Returns the loaded Project so
endpoints do not need to re-query.

Usage:
    @router.get("/projects/{project_id}")
    async def get_project(
        project: Project = Depends(require_project_access(AccessPolicy.READ)),
    ) -> Project:
        return project

    @router.patch("/projects/{project_id}")
    async def update_project(
        payload: ProjectUpdate,
        project: Project = Depends(require_project_access(AccessPolicy.WRITE)),
    ) -> Project:
        ...

    @router.delete("/projects/{project_id}", status_code=204)
    async def delete_project(
        project: Project = Depends(require_project_access(AccessPolicy.OWNER_ONLY)),
    ) -> None:
        ...

AccessPolicy:
    READ        — owner or any ProjectMember
    WRITE       — owner or ProjectMember with a role (Wave 1: same as READ;
                  finer-grained write roles can be added later)
    OWNER_ONLY  — only the project owner

Response policy:
    READ ops       → 404 (no existence leak)
    WRITE/OWNER    → 403 if project exists but access denied;
                      404 if project does not exist
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, Awaitable, Callable

from fastapi import Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project


class AccessPolicy(str, Enum):
    """Access level required for a project-scoped endpoint.

    The policy controls both the role check and the HTTP response
    status (404 vs 403) on denial.
    """

    READ = "read"
    WRITE = "write"
    OWNER_ONLY = "owner"


class ProjectAccessError(HTTPException):
    """Raised when the project does not exist or the user has no access.
    Returns 404 so the caller cannot distinguish between "does not exist"
    and "no permission".
    """

    def __init__(self, detail: str = "Project not found") -> None:
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


class ProjectForbiddenError(HTTPException):
    """Raised when the user can see the project but lacks the required
    write/owner permission. Returns 403.
    """

    def __init__(self, detail: str = "Insufficient permissions") -> None:
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _check_project_access(
    project: Project,
    user: User,
    policy: AccessPolicy,
) -> bool:
    """Return True if *user* satisfies *policy* for *project*.

    Wave 1 v1: no admin bypass. Admin role bypass can be added in a
    follow-up wave.
    """
    # Owner always has full access
    if project.owner_id == user.id:
        return True

    if policy == AccessPolicy.OWNER_ONLY:
        return False

    # Check ProjectMember table for non-owners
    # We use a simple linear scan of the loaded members relationship
    # because the relationship is eagerly loaded (see joinedload in _dep).
    for member in project.members:
        if member.user_id == user.id:
            # Wave 1: any project membership grants READ and WRITE.
            # Finer-grained write roles can be added when needed.
            return True

    return False


def require_project_access(
    policy: AccessPolicy = AccessPolicy.READ,
) -> Callable[..., Awaitable[Project]]:
    """FastAPI dependency factory that enforces project-level access.

    Args:
        policy: Required access level (default: READ).

    Returns:
        A FastAPI dependency that returns the validated ``Project``.

    Raises:
        404: project not found or user has no READ access.
        403: user can read but lacks WRITE/OWNER access.
    """
    async def _dep(
        project_id: uuid.UUID = Path(..., description="Project UUID"),
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> Project:
        # Eagerly load members to avoid N+1 on the membership check
        stmt = (
            select(Project)
            .where(Project.id == project_id)
            .options(joinedload(Project.members))
        )
        result = await db.execute(stmt)
        # .unique() is required because joinedload produces duplicate
        # Project rows when there are multiple members
        project = result.unique().scalars().first()

        if project is None:
            # 404 — do not reveal whether the project exists
            raise ProjectAccessError()

        if not _check_project_access(project, current_user, policy):
            # Determine if user has ANY project relationship
            is_owner_or_member: bool = (
                project.owner_id == current_user.id
                or any(m.user_id == current_user.id for m in project.members)
            )
            if is_owner_or_member:
                # User can see project but lacks required policy level → 403
                raise ProjectForbiddenError()
            # No relationship at all → 404 (no existence leak)
            raise ProjectAccessError()

        return project

    return _dep
