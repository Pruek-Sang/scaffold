"""
Admin Security Models — Phase 6 (admin schema)
===============================================
Tables in the `admin` schema for security events and user consents.

Tables:
  - SecurityEvent   — Login failures, suspicious activity
  - UserConsent     — Disclaimer/ToS acceptance

Design:
  - SecurityEvent.event_metadata maps DB column "metadata" to avoid collision
    with Python/SQLAlchemy reserved word `metadata`.
  - UserConsent.content_snapshot is a JSONB column (no name collision needed).
  - ip_address uses INET type for network-aware storage (handled via String
    in ORM for compatibility; the DB column is INET).
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, UUIDMixin


class SecurityEvent(UUIDMixin, SQLAlchemyBase):
    """
    Login failures, suspicious activity, and other security-relevant events.

    ip_address uses PostgreSQL INET type for network-aware storage. The DB
    column is named "metadata" but mapped via event_metadata in the ORM to
    avoid collision with Python's reserved `metadata` name (used by
    SQLAlchemy's DeclarativeBase).
    """

    __tablename__ = "security_events"
    __table_args__: tuple[Any, ...] = ({"schema": "admin"},)

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    ip_address: Mapped[Optional[str]] = mapped_column(
        String(45), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(  # noqa: F821
        back_populates="security_events"
    )

    def __repr__(self) -> str:
        return (
            f"<SecurityEvent id={self.id} "
            f"event_type={self.event_type} "
            f"user_id={self.user_id}>"
        )


class UserConsent(UUIDMixin, SQLAlchemyBase):
    """
    Disclaimer/ToS acceptance records.

    Each row captures a user's acceptance of a specific consent_type
    (e.g. 'terms_of_service', 'disclaimer') at a particular version.
    content_snapshot stores the full text/snapshot at the time of acceptance
    for audit trail.
    """

    __tablename__ = "user_consents"
    __table_args__: tuple[Any, ...] = ({"schema": "admin"},)

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="CASCADE"),
        nullable=False,
    )
    consent_type: Mapped[str] = mapped_column(String(50), nullable=False)
    version: Mapped[str] = mapped_column(String(20), nullable=False)
    content_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(  # noqa: F821
        back_populates="user_consents"
    )

    def __repr__(self) -> str:
        return (
            f"<UserConsent id={self.id} "
            f"consent_type={self.consent_type} "
            f"version={self.version}>"
        )
