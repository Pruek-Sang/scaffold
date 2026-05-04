"""
Admin Models — users, roles, auth_sessions, user_roles
======================================================
Global auth domain (Option B). Project-scoped roles deferred to
bim.project_members in Wave 1 (Phase 4).

All tables live in the `admin` schema.

References:
  - ADR-001: UUID PKs via gen_random_uuid()
  - ADR-002: TIMESTAMPTZ timestamps
  - ADR-003: Neon PostgreSQL primary
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin


class User(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    __tablename__ = "users"
    __table_args__ = {"schema": "admin"}

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    # email_verified_at deferred per user decision — not included in Wave 0

    # TOTP 2FA (Phase 7)
    totp_secret: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    totp_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    auth_sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    user_roles: Mapped[list["UserRole"]] = relationship(
        back_populates="user", cascade="all, delete-orphan",
        foreign_keys="[UserRole.user_id]",
    )
    security_events: Mapped[list["SecurityEvent"]] = relationship(  # noqa: F821
        back_populates="user", cascade="all, delete-orphan"
    )
    user_consents: Mapped[list["UserConsent"]] = relationship(  # noqa: F821
        back_populates="user", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"


class Role(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    __tablename__ = "roles"
    __table_args__ = {"schema": "admin"}

    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    # Relationships
    user_roles: Mapped[list["UserRole"]] = relationship(
        back_populates="role", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Role id={self.id} name={self.name}>"


class UserRole(UUIDMixin, SQLAlchemyBase):
    """
    Global user-role assignment (Option B).
    NO project_id column — project-scoped roles will be in bim.project_members (Wave 1).

    Unique constraint: (user_id, role_id) — a user can have a global role only once.
    """
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_admin_user_roles_user_role"),
        {"schema": "admin"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    granted_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    # NOTE: foreign_keys=[user_id] is required because UserRole has two FKs to admin.users
    # (user_id and granted_by). Without it SQLAlchemy cannot resolve which FK drives the relationship.
    user: Mapped["User"] = relationship(
        back_populates="user_roles",
        foreign_keys=[user_id],
    )
    role: Mapped["Role"] = relationship(back_populates="user_roles")

    def __repr__(self) -> str:
        return f"<UserRole user_id={self.user_id} role_id={self.role_id}>"


class AuthSession(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    __tablename__ = "auth_sessions"
    __table_args__ = {"schema": "admin"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    refresh_token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    # TOTP 2FA session flag (in-DB; Redis deferred per TD-004)
    is_2fa_verified: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    twofactor_verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="auth_sessions")

    def __repr__(self) -> str:
        return f"<AuthSession id={self.id} user_id={self.user_id}>"


class TOTPRecoveryCode(UUIDMixin, SQLAlchemyBase):
    """One-time recovery codes for TOTP loss.

    code_hash stores SHA-256 of the recovery code (not plaintext).
    used_at is NULL when the code is still valid.
    """

    __tablename__ = "totp_recovery_codes"
    __table_args__ = {"schema": "admin"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<TOTPRecoveryCode id={self.id} "
            f"user_id={self.user_id} "
            f"used={'yes' if self.used_at else 'no'}>"
        )
