"""Auth-specific repositories — User, AuthSession, TOTP."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import select, update, delete, func
from sqlalchemy.orm import joinedload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import AuthSession, User, UserRole
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for admin.users with auth-specific queries."""

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(User, db)

    async def get_by_email(self, email: str) -> Optional[User]:
        """Fetch a user by email address."""
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_active_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        """Fetch a user by ID where is_active is true."""
        stmt = select(User).where(User.id == user_id, User.is_active.is_(True))
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_with_roles(self, user_id: uuid.UUID) -> Optional[User]:
        """Fetch a user with eagerly loaded user_roles and role objects."""
        stmt = (
            select(User)
            .where(User.id == user_id)
            .options(joinedload(User.user_roles).joinedload(UserRole.role))
        )
        result = await self.db.execute(stmt)
        return result.unique().scalars().first()


class AuthSessionRepository(BaseRepository[AuthSession]):
    """Repository for admin.auth_sessions with token lifecycle queries."""

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(AuthSession, db)

    async def get_by_hash(self, token_hash: str) -> Optional[AuthSession]:
        """Fetch a non-revoked, non-expired session by refresh token hash."""
        stmt = select(AuthSession).where(
            AuthSession.refresh_token_hash == token_hash,
            AuthSession.is_revoked.is_(False),
            AuthSession.expires_at > func.now(),
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_by_hash_for_update(self, token_hash: str) -> Optional[AuthSession]:
        """Fetch a non-revoked, non-expired session by refresh token hash
        with row-level locking (FOR UPDATE) to prevent concurrent refresh races.

        Use this in the refresh flow to ensure only one request can rotate
        a given token at a time.
        """
        stmt = (
            select(AuthSession)
            .where(
                AuthSession.refresh_token_hash == token_hash,
                AuthSession.is_revoked.is_(False),
                AuthSession.expires_at > func.now(),
            )
            .with_for_update(True)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_revoked_by_hash(self, token_hash: str) -> Optional[AuthSession]:
        """Fetch a revoked session by refresh token hash (for reuse detection)."""
        stmt = select(AuthSession).where(
            AuthSession.refresh_token_hash == token_hash,
            AuthSession.is_revoked.is_(True),
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def revoke(self, session_id: uuid.UUID) -> None:
        """Mark a session as revoked and commit."""
        stmt = (
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(is_revoked=True)
        )
        await self.db.execute(stmt)
        await self.db.commit()

    async def revoke_without_commit(self, session_id: uuid.UUID) -> None:
        """Mark a session as revoked WITHOUT committing.

        Use this inside atomic multi-step flows (e.g., refresh rotation)
        where the caller controls the final commit.
        """
        stmt = (
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(is_revoked=True)
        )
        await self.db.execute(stmt)

    async def create_session_without_commit(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
        expires_at: datetime,
    ) -> AuthSession:
        """Create a new auth session WITHOUT committing.

        Use this inside atomic multi-step flows where the caller
        controls the final commit.
        """
        session = AuthSession(
            user_id=user_id,
            refresh_token_hash=token_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
        )
        self.db.add(session)
        await self.db.flush()
        await self.db.refresh(session)
        return session

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        """Revoke all active sessions for a user. Returns count of revoked sessions."""
        stmt = (
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.is_revoked.is_(False),
            )
            .values(is_revoked=True)
        )
        result = await self.db.execute(stmt)
        await self.db.commit()
        return result.rowcount  # type: ignore[return-value]

    async def list_active_for_user(self, user_id: uuid.UUID) -> Sequence[AuthSession]:
        """List all active (non-revoked) sessions for a user, newest first."""
        stmt = (
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.is_revoked.is_(False),
            )
            .order_by(AuthSession.created_at.desc())
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def create_session(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
        expires_at: datetime,
    ) -> AuthSession:
        """Create and return a new auth session."""
        session = AuthSession(
            user_id=user_id,
            refresh_token_hash=token_hash,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
        )
        self.db.add(session)
        await self.db.commit()
        await self.db.refresh(session)
        return session

    async def cleanup_expired(self) -> int:
        """Delete all sessions that have expired. Returns count of deleted rows."""
        stmt = delete(AuthSession).where(AuthSession.expires_at < func.now())
        result = await self.db.execute(stmt)
        await self.db.commit()
        return result.rowcount  # type: ignore[return-value]
