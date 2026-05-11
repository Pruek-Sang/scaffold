"""RAG source, chunk, and retrieval audit models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import UserDefinedType

from app.models.base import SQLAlchemyBase, UUIDMixin


class Vector(UserDefinedType):
    """Minimal pgvector SQLAlchemy type for fixed-dimension columns."""

    cache_ok = True

    def __init__(self, dimensions: int) -> None:
        self.dimensions = dimensions

    def get_col_spec(self, **kw: Any) -> str:
        return f"vector({self.dimensions})"


class RagSource(UUIDMixin, SQLAlchemyBase):
    """Curated knowledge source available to RAG retrieval."""

    __tablename__ = "rag_sources"
    __table_args__ = (
        Index("ix_bim_rag_sources_type_active", "source_type", "is_active"),
        Index("ix_bim_rag_sources_discipline", "discipline"),
        Index("ix_bim_rag_sources_metadata_gin", "metadata", postgresql_using="gin"),
        {"schema": "bim"},
    )

    source_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    source_path: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    discipline: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        server_default="curated",
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        server_default=func.cast("{}", JSONB),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=sa.text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    chunks: Mapped[list["RagChunk"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )


class RagChunk(UUIDMixin, SQLAlchemyBase):
    """Chunked source content with optional pgvector embedding."""

    __tablename__ = "rag_chunks"
    __table_args__ = (
        UniqueConstraint("source_id", "chunk_index", name="uq_bim_rag_chunks_source_index"),
        Index("ix_bim_rag_chunks_source", "source_id"),
        Index("ix_bim_rag_chunks_metadata_gin", "metadata", postgresql_using="gin"),
        Index("ix_bim_rag_chunks_content_hash", "content_hash"),
        {"schema": "bim"},
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rag_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_key: Mapped[str] = mapped_column(String(190), unique=True, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    embedding: Mapped[Optional[list[float]]] = mapped_column(Vector(768), nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    embedding_dim: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        server_default=func.cast("{}", JSONB),
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    source: Mapped[RagSource] = relationship(back_populates="chunks")


class RagRetrievalLog(UUIDMixin, SQLAlchemyBase):
    """Append-style audit row for retrieval calls used by AI routes."""

    __tablename__ = "rag_retrieval_log"
    __table_args__ = (
        Index("ix_bim_rag_retrieval_log_project_created", "project_id", "created_at"),
        Index("ix_bim_rag_retrieval_log_user_created", "user_id", "created_at"),
        {"schema": "bim"},
    )

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=True,
    )
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False, server_default="5")
    filters: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=func.cast("{}", JSONB),
    )
    retrieved_chunks: Mapped[list[Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=func.cast("[]", JSONB),
    )
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
