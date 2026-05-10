"""Authenticated account endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.repositories.auth import UserRepository
from app.schemas.account import CurrentUserRead

router = APIRouter(tags=["Account"])


@router.get("/me", response_model=CurrentUserRead)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CurrentUserRead:
    """Return the authenticated user and global role names."""

    repo = UserRepository(db)
    user_with_roles = await repo.get_with_roles(current_user.id)
    roles: list[str] = []
    if user_with_roles is not None:
        roles = [
            user_role.role.name
            for user_role in user_with_roles.user_roles
            if user_role.role and user_role.role.name
        ]

    return CurrentUserRead(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        is_active=current_user.is_active,
        is_superuser=current_user.is_superuser,
        roles=roles,
    )
