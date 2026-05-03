"""
Audit Models — audit_events, liability_events
==============================================
Append-only audit tables in the `audit` schema.
Both tables enforce append-only semantics at the DB level via triggers
(reject UPDATE/DELETE).

Design:
  - audit_events: general-purpose audit trail for application operations.
    Captures who did what, to which entity, with optional before/after.
  - liability_events: legally-significant events with cryptographic hash
    chain and legal reference. Higher integrity guarantees for engineering
    sign-off and BOQ freeze.

References:
  - ADR-001: UUID PKs via gen_random_uuid()
  - ADR-002: TIMESTAMPTZ timestamps
  - ADR-003: Neon PostgreSQL primary
  - ADR-004 (derived): Append-only audit/liability tables
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SQLAlchemyBase, UUIDMixin


class AuditEvent(UUIDMixin, SQLAlchemyBase):
    """
    General-purpose audit trail.

    Stores a record of who performed what action on which entity,
    along with the changes made and any additional context.
    """
    __tablename__ = "audit_events"
    __table_args__ = {"schema": "audit"}

    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    changes: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    event_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column("metadata", JSONB, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<AuditEvent id={self.id} action={self.action} entity={self.entity_type}:{self.entity_id}>"


class LiabilityEvent(UUIDMixin, SQLAlchemyBase):
    """
    Legally-significant event with integrity guarantees.

    Captures state before/after a boundary-crossing action (e.g. engineer
    sign-off, BOQ freeze, contract commitment) with optional cryptographic
    hash and legal reference. These records are append-only and designed
    for audit/legal review.
    """
    __tablename__ = "liability_events"
    __table_args__ = {"schema": "audit"}

    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    previous_state: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    new_state: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    signature_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    legal_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    event_metadata: Mapped[Optional[dict[str, Any]]] = mapped_column("metadata", JSONB, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<LiabilityEvent id={self.id} action={self.action} entity={self.entity_type}:{self.entity_id}>"
