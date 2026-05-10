"""
Sign-Off CRUD Stub Routes (Phase 18 placeholder).

Routes nested under specs — ``/api/v1/projects/{pid}/specs/{sid}/sign-offs``.

Only ``Design Engineer`` may create/update sign-offs. All authenticated
users may list sign-offs. Phase 18 will add the full sign-off workflow.

Routes:
  - POST   .../sign-offs               — Create sign-off request
  - GET    .../sign-offs               — List sign-offs for a spec
  - PATCH  .../sign-offs/{sign_off_id} — Update sign-off status/notes
"""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec, SignOff
from app.repositories.base import BaseRepository
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.sign_off import SignOffCreate, SignOffRead, SignOffUpdate
from app.auth.dependencies import require_role

router = APIRouter(
    prefix="/projects/{project_id}/specs/{spec_id}/sign-offs",
    tags=["Sign-Offs"],
)


# ── Helpers ─────────────────────────────────────────────────────────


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


async def _get_sign_off_or_404(
    sign_off_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession,
) -> SignOff:
    """Fetch sign-off by ID, verifying it belongs to the given spec.

    Raises:
        HTTPException 404: If the sign-off is not found or does not
                           belong to the specified spec.
    """
    stmt = select(SignOff).where(
        SignOff.id == sign_off_id,
        SignOff.project_spec_id == spec_id,
    )
    result = await db.execute(stmt)
    sign_off = result.scalars().first()
    if sign_off is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sign-off not found",
        )
    return sign_off


# ── Routes ──────────────────────────────────────────────────────────


@router.post("", response_model=SignOffRead, status_code=201)
async def create_sign_off(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    payload: SignOffCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Design Engineer")),
) -> SignOffRead:
    """Create a new sign-off request in ``pending`` status.

    Only Design Engineer role may create sign-offs.
    """
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    repo = BaseRepository(SignOff, db)
    sign_off = await repo.create(
        project_spec_id=spec_id,
        field_path=payload.field_path,
        signed_by=current_user.id,
        role_at_signing=payload.role_at_signing,
        status="pending",
        notes=payload.notes,
    )

    return SignOffRead.model_validate(sign_off)


@router.get("", response_model=PaginatedResponse[SignOffRead])
async def list_sign_offs(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer", "Contractor")),
) -> PaginatedResponse[SignOffRead]:
    """List all sign-offs for a given spec, with pagination.

    All authenticated users may list sign-offs.
    """
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    repo = BaseRepository(SignOff, db)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters={"project_spec_id": str(spec_id)},
    )

    return PaginatedResponse(
        items=[SignOffRead.model_validate(s) for s in items],
        total=total,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.patch("/{sign_off_id}", response_model=SignOffRead)
async def update_sign_off(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    sign_off_id: uuid.UUID,
    payload: SignOffUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Design Engineer")),
) -> SignOffRead:
    """Update a sign-off's status or notes.

    Status transition stub: ``pending`` → ``approved`` / ``rejected``.
    Only Design Engineer role may update sign-offs.
    """
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    sign_off = await _get_sign_off_or_404(sign_off_id, spec_id, db)

    update_kwargs: dict[str, str | None] = {}
    if payload.status is not None:
        valid_statuses = {"approved", "rejected"}
        if payload.status not in valid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Invalid status '{payload.status}'. "
                    f"Must be one of: {', '.join(sorted(valid_statuses))}"
                ),
            )
        if sign_off.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot transition from '{sign_off.status}' — "
                    f"only pending sign-offs may be approved or rejected"
                ),
            )
        update_kwargs["status"] = payload.status
        if payload.status == "approved" and sign_off.signed_at is None:
            from datetime import datetime, timezone
            update_kwargs["signed_at"] = datetime.now(timezone.utc)
    if payload.notes is not None:
        update_kwargs["notes"] = payload.notes

    repo = BaseRepository(SignOff, db)
    updated = await repo.update(sign_off, **update_kwargs)

    return SignOffRead.model_validate(updated)
