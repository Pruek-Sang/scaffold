"""A room layout that is calculated and checked before it may replace the active design."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import SQLAlchemyBase, UUIDMixin


class LayoutDraft(UUIDMixin, SQLAlchemyBase):
    """One swap request on one unchanged source revision.

    ``geometry`` holds the draft rows of every live geometry table. The live rows keep
    describing the active revision until the draft is promoted.
    """

    __tablename__ = "layout_drafts"
    __table_args__ = (
        UniqueConstraint("source_spec_id", "draft_id", "source_state_sha256", name="uq_bim_layout_drafts_request"),
        sa.CheckConstraint(
            "status IN ('calculating', 'checking', 'held', 'superseded', 'promoted')",
            name="ck_bim_layout_drafts_status"),
        sa.Index(
            "uq_bim_layout_drafts_promoted_source", "source_spec_id", unique=True,
            postgresql_where=sa.text("status = 'promoted'")),
        {"schema": "bim"},
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("bim.projects.id", ondelete="CASCADE"), nullable=False, index=True)
    source_spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("bim.project_specs.id", ondelete="CASCADE"), nullable=False)
    source_run_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("bim.project_specs.id", ondelete="CASCADE"), nullable=False, unique=True)
    design_run_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("bim.design_runs.id", ondelete="SET NULL"), nullable=True)
    draft_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source_state_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    geometry: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    gate_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    gates: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=sa.text("'[]'::jsonb"))
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Who checks the draft now. A slow worker cannot renew the claim of the next one.
    worker_id: Mapped[Optional[uuid.UUID]] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    promoted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
