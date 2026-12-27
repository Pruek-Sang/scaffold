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

from asyncpg.exceptions import ConnectionDoesNotExistError, ProtocolViolationError
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import OperationalError, TimeoutError as PoolTimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import E401001, E401002
from app.auth.errors import raise_forbidden, raise_unauthorized
from app.auth.jwt import decode_access_token
from app.core.database import get_db
from app.models.admin import User
from app.repositories.auth import UserRepository

logger = logging.getLogger("scaffold.auth.dependencies")

# Reusable Bearer token extractor
_bearer_scheme = HTTPBearer(auto_error=False)

# Losses of the connection itself, as seen on the TEST service. The user was neither confirmed nor refused.
_LOST_CONNECTIONS = (
    (ProtocolViolationError, "Authentication timed out"),
    (ConnectionDoesNotExistError, "connection was closed in the middle of operation"),
)


def _lost_connection(exc: Exception) -> bool:
    """Compare the driver's own class and whole message. The wrapper also covers lasting faults and quotes SQL.

    SQLAlchemy 2.1 wraps an error met while connecting. Version 2.0 passes the driver's error on as it is.
    """
    driver = getattr(exc.orig, "__cause__", None) if isinstance(exc, OperationalError) else exc
    return any(isinstance(driver, kind) and driver.args == (text,) for kind, text in _LOST_CONNECTIONS)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Decode JWT Bearer token and return the active User.

    Raises:
        401 if token missing, expired, or invalid.
        401 if user not found or inactive.
        503 ``server_busy`` if a GET lost the database connection before the user could be read.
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
    try:
        user = await repo.get_active_by_id(user_id)
    except (OperationalError, ProtocolViolationError, ConnectionDoesNotExistError) as exc:
        # Only a read may be offered for another attempt. A write keeps its original error.
        if request.method != "GET" or not _lost_connection(exc):
            raise
        logger.warning("Database connection lost while reading the signed-in user")
        # The application already answers this error with 503, Retry-After and CORS headers.
        raise PoolTimeoutError("The database connection was lost") from exc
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
