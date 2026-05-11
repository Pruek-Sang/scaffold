"""Sign-off API routes for field-level and discipline-level approvals."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_role
from app.core.database import get_db
from app.models.admin import User
from app.models.bim_core import Project, ProjectSpec, SignOff
from app.repositories.auth import UserRepository
from app.repositories.base import BaseRepository
from app.schemas.common import PaginatedResponse, PaginationParams
from app.schemas.sign_off import (
    EngineerReviewResponse,
    EngineerRevokeRequest,
    EngineerSignOffRequest,
    EngineerSignOffResponse,
    SignOffCreate,
    SignOffRead,
    SignOffUpdate,
)
from app.services.engineer_signoff import (
    SignoffServiceError,
    get_engineer_review,
    revoke_signoff,
    sign_disciplines,
)

router = APIRouter(tags=["Sign-Offs"])


async def _verify_project_exists(project_id: uuid.UUID, db: AsyncSession) -> None:
    stmt = select(Project).where(Project.id == project_id)
    result = await db.execute(stmt)
    if result.scalars().first() is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )


async def _verify_spec_belongs_to_project(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    db: AsyncSession,
) -> ProjectSpec:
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


async def _get_user_role_names(db: AsyncSession, user: User) -> set[str]:
    user_with_roles = await UserRepository(db).get_with_roles(user.id)
    if user_with_roles is None:
        return set()
    return {
        user_role.role.name
        for user_role in user_with_roles.user_roles
        if user_role.role and user_role.role.name
    }


@router.post(
    "/projects/{project_id}/specs/{spec_id}/sign-offs",
    response_model=SignOffRead,
    status_code=201,
)
async def create_sign_off(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    payload: SignOffCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Design Engineer", "Engineer")),
) -> SignOffRead:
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


@router.get(
    "/projects/{project_id}/specs/{spec_id}/sign-offs",
    response_model=PaginatedResponse[SignOffRead],
)
async def list_sign_offs(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    pagination: PaginationParams = Depends(),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Engineer", "Contractor")
    ),
) -> PaginatedResponse[SignOffRead]:
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    repo = BaseRepository(SignOff, db)
    items, total = await repo.get_multi_filtered(
        offset=pagination.offset,
        limit=pagination.limit,
        filters={"project_spec_id": str(spec_id)},
    )
    return PaginatedResponse(
        items=[SignOffRead.model_validate(item) for item in items],
        total=total,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.patch(
    "/projects/{project_id}/specs/{spec_id}/sign-offs/{sign_off_id}",
    response_model=SignOffRead,
)
async def update_sign_off(
    project_id: uuid.UUID,
    spec_id: uuid.UUID,
    sign_off_id: uuid.UUID,
    payload: SignOffUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Design Engineer", "Engineer")),
) -> SignOffRead:
    await _verify_project_exists(project_id, db)
    await _verify_spec_belongs_to_project(project_id, spec_id, db)

    sign_off = await _get_sign_off_or_404(sign_off_id, spec_id, db)
    update_kwargs: dict[str, str | datetime | None] = {}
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
                    f"Cannot transition from '{sign_off.status}'; "
                    "only pending sign-offs may be approved or rejected"
                ),
            )
        update_kwargs["status"] = payload.status
        if payload.status == "approved" and sign_off.signed_at is None:
            update_kwargs["signed_at"] = datetime.now(timezone.utc)
    if payload.notes is not None:
        update_kwargs["notes"] = payload.notes

    repo = BaseRepository(SignOff, db)
    updated = await repo.update(sign_off, **update_kwargs)
    return SignOffRead.model_validate(updated)


@router.get(
    "/projects/{project_id}/engineer/review",
    response_model=EngineerReviewResponse,
)
async def get_project_engineer_review(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_role("Project Owner", "Design Engineer", "Engineer", "Contractor", "Admin")
    ),
) -> EngineerReviewResponse:
    try:
        payload = await get_engineer_review(db, project_id)
        return EngineerReviewResponse.model_validate(payload)
    except SignoffServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_detail()) from exc


@router.post(
    "/projects/{project_id}/engineer/signoff",
    response_model=EngineerSignOffResponse,
    status_code=201,
)
async def approve_project_disciplines(
    project_id: uuid.UUID,
    payload: EngineerSignOffRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EngineerSignOffResponse:
    role_names = await _get_user_role_names(db, current_user)
    try:
        result = await sign_disciplines(
            db=db,
            project_id=project_id,
            user_id=current_user.id,
            role_names=role_names,
            disciplines=payload.disciplines,
            license_number=payload.license_number,
            comment=payload.comment,
        )
        return EngineerSignOffResponse.model_validate(result)
    except SignoffServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_detail()) from exc


@router.post(
    "/projects/{project_id}/engineer/revoke-signoff/{sign_off_id}",
    response_model=EngineerSignOffResponse,
)
async def revoke_project_signoff(
    project_id: uuid.UUID,
    sign_off_id: uuid.UUID,
    payload: EngineerRevokeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EngineerSignOffResponse:
    role_names = await _get_user_role_names(db, current_user)
    try:
        result = await revoke_signoff(
            db=db,
            project_id=project_id,
            user_id=current_user.id,
            role_names=role_names,
            signoff_id=sign_off_id,
            comment=payload.comment,
        )
        return EngineerSignOffResponse.model_validate(result)
    except SignoffServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.to_detail()) from exc
