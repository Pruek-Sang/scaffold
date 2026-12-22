"""AuthService — register, login, refresh, logout, session management.

All business logic for authentication lives here. Routes are thin wrappers.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Response
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import (
    E401001,
    E401003,
    E401004,
    E401005,
)
from app.auth.errors import raise_unauthorized
from app.auth.jwt import create_access_token
from app.auth.password import hash_password, verify_password
from app.core.config import settings
from app.models.admin import AuthSession, Role, User, UserRole
from app.repositories.auth import AuthSessionRepository, UserRepository
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    SessionListResponse,
    SessionResponse,
)

logger = logging.getLogger("scaffold.services.auth")


def _hash_token(raw: str) -> str:
    """Return SHA-256 hex digest of a raw token string."""
    return hashlib.sha256(raw.encode()).hexdigest()


def _generate_refresh_token() -> str:
    """Generate a cryptographically secure random token."""
    return secrets.token_urlsafe(32)


class AuthService:
    """Authentication service — register, login, refresh, logout, sessions."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.session_repo = AuthSessionRepository(db)

    # ------------------------------------------------------------------
    # Register
    # ------------------------------------------------------------------

    async def register(self, schema: RegisterRequest) -> User:
        """Register a new user with Argon2id password hashing.

        Assigns the "Project Owner" role by default (looked up from
        admin.roles). Raises 409 if the email is already taken.
        """
        existing = await self.user_repo.get_by_email(schema.email)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "E409001", "message": "Email already registered"},
            )

        password_hash = hash_password(schema.password)
        user = User(
            email=schema.email,
            password_hash=password_hash,
            display_name=schema.display_name,
            is_active=True,
            is_superuser=False,
        )
        self.db.add(user)
        await self.db.flush()

        # Assign default role: "Project Owner"
        await self._assign_default_role(user)

        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def _assign_default_role(self, user: User) -> None:
        """Look up the 'Project Owner' role and create a UserRole row."""
        from sqlalchemy import select
        stmt = select(Role).where(Role.name == "Project Owner")
        result = await self.db.execute(stmt)
        owner_role: Optional[Role] = result.scalars().first()

        if owner_role is None:
            logger.warning(
                "Default role 'Project Owner' not found in admin.roles. "
                "User %s created with no role.",
                user.id,
            )
            return

        user_role = UserRole(user_id=user.id, role_id=owner_role.id)
        self.db.add(user_role)

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    async def login(
        self,
        schema: LoginRequest,
        ip_address: str,
        user_agent: str,
        response: Response,
    ) -> dict[str, Any]:
        """Authenticate a user and issue access + refresh tokens.

        Returns dict with access_token, token_type, expires_in.
        Sets refresh_token as an httpOnly cookie on the response.
        """
        user = await self.user_repo.get_by_email(schema.email)
        if user is None or not verify_password(schema.password, user.password_hash):
            raise_unauthorized(E401001, "Invalid email or password")

        if not user.is_active:
            raise_unauthorized(E401001, "Account is inactive")

        # Check if TOTP is required (engineer role)
        roles = await self._get_user_role_names(user.id)
        requires_totp = "Design Engineer" in roles

        if requires_totp and user.totp_enabled:
            if not schema.totp_code:
                raise_unauthorized(
                    E401005,
                    "TOTP code required for this account",
                )
            # Verify TOTP code
            from app.services.totp_service import TOTPService
            totp_service = TOTPService(self.db)
            # We verify the TOTP code inline here — session will be
            # created and marked as 2fa-verified directly.
            if not totp_service.verify_code(user, schema.totp_code):
                raise_unauthorized(E401005, "Invalid TOTP code")

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            role_names=roles,
        )

        raw_refresh = _generate_refresh_token()
        token_hash = _hash_token(raw_refresh)

        expires_at = datetime.now(tz=timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
        )

        session = await self.session_repo.create_session(
            user_id=user.id,
            token_hash=token_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
        )

        # If TOTP was verified, mark session as 2fa-verified
        if requires_totp and user.totp_enabled and schema.totp_code:
            session.is_2fa_verified = True
            session.twofactor_verified_at = datetime.now(tz=timezone.utc)
            await self.db.commit()

        # Set refresh cookie
        response.set_cookie(
            key=settings.COOKIE_REFRESH_NAME,
            value=raw_refresh,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAME_SITE,
            path=settings.COOKIE_PATH,
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        }

    async def _get_user_role_names(self, user_id: uuid.UUID) -> list[str]:
        """Fetch role names for a user via eager-loaded user_roles."""
        from sqlalchemy.orm import joinedload
        from sqlalchemy import select

        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(joinedload(User.user_roles).joinedload(UserRole.role))
        )
        result = await self.db.execute(stmt)
        user = result.unique().scalars().first()

        if user is None:
            return []
        return [ur.role.name for ur in user.user_roles if ur.role]

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------

    async def refresh(
        self,
        raw_token: str,
        ip_address: str,
        user_agent: str,
        response: Response,
    ) -> dict[str, Any]:
        """Rotate a refresh token.

        Reuse detection: if the presented token was already revoked,
        revoke ALL sessions for that user (token theft assumed).

        Returns new access_token + sets new refresh cookie.
        """
        token_hash = _hash_token(raw_token)

        # Check for token reuse (presented a revoked token)
        revoked_session = await self.session_repo.get_revoked_by_hash(token_hash)
        if revoked_session:
            # Token theft detected — mass revoke all user sessions
            await self.session_repo.revoke_all_for_user(revoked_session.user_id)
            logger.warning(
                "Refresh token reuse detected — mass revoke for user %s",
                revoked_session.user_id,
            )
            raise_unauthorized(
                E401003,
                "Session revoked — possible token theft. All sessions invalidated.",
            )

        # Find valid session with row-level locking to prevent concurrent
        # refresh races (CRITICAL 3 fix — SELECT ... FOR UPDATE).
        #
        # The entire rotation is performed as a SINGLE atomic transaction:
        #   1. Lock the row (FOR UPDATE)
        #   2. Revoke old session (flush, no commit)
        #   3. Create new session (flush, no commit)
        #   4. Carry forward 2FA state
        #   5. One final commit
        # This eliminates the failure window where the old token is revoked
        # but no replacement session exists.
        session = await self.session_repo.get_by_hash_for_update(token_hash)
        if session is None:
            raise_unauthorized(
                E401004,
                "Refresh token expired or invalid",
            )

        # Step 2: Revoke old session (no commit yet)
        await self.session_repo.revoke_without_commit(session.id)

        # Step 3: Create new session (no commit yet)
        was_2fa_verified = session.is_2fa_verified
        raw_new = _generate_refresh_token()
        new_hash = _hash_token(raw_new)

        user_id = session.user_id
        expires_at = datetime.now(tz=timezone.utc) + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
        )

        new_session = await self.session_repo.create_session_without_commit(
            user_id=user_id,
            token_hash=new_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
        )

        # Step 4: Carry forward 2FA verification status
        if was_2fa_verified:
            new_session.is_2fa_verified = True
            new_session.twofactor_verified_at = datetime.now(tz=timezone.utc)

        # Step 5: One atomic commit for the entire rotation
        await self.db.commit()

        # Issue new access token
        roles = await self._get_user_role_names(user_id)
        access_token = create_access_token(
            user_id=str(user_id),
            role_names=roles,
        )

        # Set new refresh cookie
        response.set_cookie(
            key=settings.COOKIE_REFRESH_NAME,
            value=raw_new,
            httponly=True,
            secure=settings.COOKIE_SECURE,
            samesite=settings.COOKIE_SAME_SITE,
            path=settings.COOKIE_PATH,
            max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        }

    # ------------------------------------------------------------------
    # Logout
    # ------------------------------------------------------------------

    async def logout(self, raw_token: str, response: Response) -> None:
        """Revoke the session identified by the refresh token hash."""
        token_hash = _hash_token(raw_token)
        session = await self.session_repo.get_revoked_by_hash(token_hash)

        # Also try active sessions
        if session is None:
            session = await self.session_repo.get_by_hash(token_hash)

        if session is not None:
            await self.session_repo.revoke(session.id)

        # Always clear the cookie regardless
        response.delete_cookie(
            key=settings.COOKIE_REFRESH_NAME,
            path=settings.COOKIE_PATH,
            secure=settings.COOKIE_SECURE,
            httponly=True,
            samesite=settings.COOKIE_SAME_SITE,
        )

    # ------------------------------------------------------------------
    # Session listing / revocation
    # ------------------------------------------------------------------

    async def list_sessions(self, user_id: uuid.UUID) -> SessionListResponse:
        """Return all active sessions for a user."""
        sessions = await self.session_repo.list_active_for_user(user_id)
        items = [
            SessionResponse(
                id=s.id,
                ip_address=s.ip_address,
                user_agent=s.user_agent,
                created_at=s.created_at,
                expires_at=s.expires_at,
            )
            for s in sessions
        ]
        return SessionListResponse(items=items, total=len(items))

    async def revoke_session(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Revoke a specific session, verifying ownership."""
        from sqlalchemy import select

        stmt = select(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
            AuthSession.is_revoked.is_(False),
        )
        result = await self.db.execute(stmt)
        session = result.scalars().first()

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found",
            )

        await self.session_repo.revoke(session.id)

    async def revoke_all_sessions(self, user_id: uuid.UUID) -> int:
        """Revoke all active sessions for a user. Returns count."""
        return await self.session_repo.revoke_all_for_user(user_id)
