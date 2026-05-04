"""FastAPI dependencies for authentication and role-based access.

Dependencies:
  - get_current_user — JWT Bearer token → User
  - require_role(*) — factory returning a dependency that checks roles

NOTE: 2FA verification is enforced at login time (AuthService.login),
not via a separate FastAPI dependency. See comment below.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import E401001, E401002, E403001
from app.auth.errors import raise_forbidden, raise_unauthorized
from app.auth.jwt import decode_access_token
from app.core.database import get_db
from app.models.admin import User
from app.repositories.auth import UserRepository

logger = logging.getLogger("scaffold.auth.dependencies")

# Reusable Bearer token extractor
_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Decode JWT Bearer token and return the active User.

    Raises:
        401 if token missing, expired, or invalid.
        401 if user not found or inactive.
    """
    if credentials is None:
        raise_unauthorized(E401001, "Missing authorization header")

    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise_unauthorized(E401001, "Token expired or invalid")

    sub: str | None = payload.get("sub")
    if sub is None:
        raise_unauthorized(E401001, "Invalid token payload")

    try:
        user_id = uuid.UUID(sub)
    except ValueError:
        raise_unauthorized(E401001, "Invalid token subject")

    repo = UserRepository(db)
    user = await repo.get_active_by_id(user_id)
    if user is None:
        raise_unauthorized(E401002, "User not found or inactive")

    return user


def require_role(*allowed_roles: str) -> Callable[..., Any]:
    """Factory: returns a dependency that checks the current user has at
    least one of the allowed roles.

    Usage:
        @router.get("/admin-only")
        async def admin_endpoint(
            user: User = Depends(require_role("Admin", "Superuser")),
        ):
            ...

    The returned dependency calls get_current_user internally, so you
    don't need both Depends(get_current_user) and this in the same route.
    """
    async def _role_checker(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        repo = UserRepository(db)
        user_with_roles = await repo.get_with_roles(current_user.id)

        if user_with_roles is None:
            raise_unauthorized(E401002, "User not found")

        user_role_names: set[str] = set()
        for ur in user_with_roles.user_roles:
            if ur.role and ur.role.name:
                user_role_names.add(ur.role.name)

        if not user_role_names.intersection(allowed_roles):
            raise_forbidden(
                f"Insufficient permissions. Required one of: {', '.join(allowed_roles)}",
            )

        return current_user

    return _role_checker


# NOTE: require_2fa is intentionally removed.
# 2FA verification is enforced at login time. The session's is_2fa_verified
# flag is set during login when TOTP code is provided. Refresh carries this
# flag forward. 2FA enforcement for the Design Engineer role is handled in
# AuthService.login() — not via a separate FastAPI dependency, because
# session-level context (is_2fa_verified) is not available from the JWT
# alone. See app/services/auth.py login() for the enforcement logic.
