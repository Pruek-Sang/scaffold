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
from typing import Awaitable, Callable

from fastapi import Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, joinedload, load_only

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project
from app.models.drawing_export import Export
from app.models.run_results import DesignRun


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


SALES_PROPOSAL_ONLY_ROLES: frozenset[str] = frozenset({"sales", "sales_advisor"})


def is_sales_member(project: Project, user: User) -> bool:
    """Return True if *user* is a non-owner ProjectMember restricted to sales proposals."""
    if project.owner_id == user.id:
        return False
    return any(
        member.user_id == user.id
        and str(getattr(member, "role", "") or "").strip().lower() in SALES_PROPOSAL_ONLY_ROLES
        for member in project.members
    )


def _check_project_access(
    project: Project,
    user: User,
    policy: AccessPolicy,
) -> bool:
    """Return True if *user* satisfies *policy* for *project*.

    Wave 1 v1: no admin bypass. Admin role bypass can be added in a
    follow-up wave. Sales members retain READ (including read-only layout
    previews) while WRITE mutations are denied with 403.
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
            role_norm = str(getattr(member, "role", "") or "").strip().lower()
            if policy == AccessPolicy.WRITE and role_norm in SALES_PROPOSAL_ONLY_ROLES:
                return False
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
            .where(Project.id == project_id, Project.status != "archived")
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


def require_design_run_access(
    policy: AccessPolicy = AccessPolicy.READ,
    *,
    metadata_only: bool = False,
    snapshot_only: bool = False,
    scene_identity_only: bool = False,
) -> Callable[..., Awaitable[DesignRun]]:
    """FastAPI dependency factory that enforces project-level access via a
    design_run_id path parameter.

    Loads the DesignRun with the owning Project + ProjectMember eagerly
    loaded, then checks ownership/membership using the same logic as
    ``require_project_access``.

    Because ``DesignRun`` has no ORM-level ``project`` relationship, we join
    explicitly via the ``project_id`` column and load ``Project.members``.

    Args:
        policy: Required access level (default: READ).
        metadata_only: Load only the run identity and project ownership link.
        snapshot_only: Load the frozen run for BOQ and scene reads without its result summary.
        scene_identity_only: Check access and completion before loading any large inputs.

    Returns:
        A FastAPI dependency that returns the validated ``DesignRun``.

    Raises:
        404: design run not found, or user has no relationship to its project.
        403: user can access the project but lacks the required policy level.
    """
    async def _dep(
        design_run_id: uuid.UUID = Path(..., description="DesignRun UUID"),
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> DesignRun:
        stmt = select(DesignRun).where(DesignRun.id == design_run_id)
        if metadata_only:
            stmt = stmt.options(load_only(DesignRun.id, DesignRun.project_id, raiseload=True))
        elif scene_identity_only:
            stmt = stmt.options(load_only(
                DesignRun.id, DesignRun.project_id, DesignRun.spec_id, DesignRun.status, raiseload=True,
            ))
        elif snapshot_only:
            stmt = stmt.options(load_only(
                DesignRun.id, DesignRun.project_id, DesignRun.spec_id, DesignRun.status,
                DesignRun.input_snapshot, DesignRun.created_at, DesignRun.finished_at,
                raiseload=True,
            ))
        result = await db.execute(stmt)
        run = result.unique().scalars().first()

        if run is None:
            raise ProjectAccessError("DesignRun not found")

        # Re-fetch project to pass to _check_project_access (it's already in
        # the identity map from the join, so this is a no-op DB round-trip).
        proj_stmt = (
            select(Project)
            .where(Project.id == run.project_id, Project.status != "archived")
            .options(joinedload(Project.members))
        )
        proj_result = await db.execute(proj_stmt)
        project = proj_result.unique().scalars().first()

        if project is None:
            raise ProjectAccessError("DesignRun not found")

        if not _check_project_access(project, current_user, policy):
            is_owner_or_member: bool = (
                project.owner_id == current_user.id
                or any(m.user_id == current_user.id for m in project.members)
            )
            if is_owner_or_member:
                raise ProjectForbiddenError()
            raise ProjectAccessError("DesignRun not found")

        return run

    return _dep


def require_export_access(
    policy: AccessPolicy = AccessPolicy.READ,
) -> Callable[..., Awaitable[Export]]:
    """FastAPI dependency factory that enforces project-level access via an
    export_id path parameter.

    Loads the Export, joins through DesignRun → Project + ProjectMember, and
    checks ownership/membership using the same logic as ``require_project_access``.

    Because ``Export`` has no ORM-level ``project`` relationship, we chain
    through ``design_run_id`` → ``project_id``.

    Args:
        policy: Required access level (default: READ).

    Returns:
        A FastAPI dependency that returns the validated ``Export``.

    Raises:
        404: export not found, or user has no relationship to its project.
        403: user can access the project but lacks the required policy level.
    """
    async def _dep(
        export_id: uuid.UUID = Path(..., description="Export UUID"),
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ) -> Export:
        # Authorize via the owning run before fetching any content or trace data.
        stmt = (
            select(Export)
            .join(DesignRun, DesignRun.id == Export.design_run_id)
            .join(Project, Project.id == DesignRun.project_id)
            .where(Export.id == export_id, Project.status != "archived")
            .options(
                load_only(Export.id, Export.design_run_id, raiseload=True),
                contains_eager(Export.design_run).load_only(
                    DesignRun.id, DesignRun.project_id, raiseload=True,
                ),
            )
        )
        result = await db.execute(stmt)
        export = result.unique().scalars().first()

        if export is None:
            raise ProjectAccessError("Export not found")

        # Re-fetch project to pass to _check_project_access
        proj_stmt = (
            select(Project)
            .where(
                Project.id == export.design_run.project_id,
                Project.status != "archived",
            )
            .options(joinedload(Project.members))
        )
        proj_result = await db.execute(proj_stmt)
        project = proj_result.unique().scalars().first()

        if project is None:
            raise ProjectAccessError("Export not found")

        if not _check_project_access(project, current_user, policy):
            is_owner_or_member: bool = (
                project.owner_id == current_user.id
                or any(m.user_id == current_user.id for m in project.members)
            )
            if is_owner_or_member:
                raise ProjectForbiddenError()
            raise ProjectAccessError("Export not found")

        return export

    return _dep
