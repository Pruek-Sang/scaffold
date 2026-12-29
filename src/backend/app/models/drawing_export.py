"""
Drawing/Export/Files Models — Phase 6 (bim schema)
===================================================
Tables in the `bim` schema for drawing layers, drawing objects, project
files, exports, and RAG document chunks.

Tables:
  - DrawingLayer      — Layer definitions per project
  - DrawingObject     — 2D geometry per design run (ADR-005, ADR-004)
  - ProjectFile       — File metadata
  - Export            — Exported output records per design run
  - DocumentChunk     — RAG document chunks with embedding

Design:
  - DrawingObject uses polymorphic source_table/source_id for traceability
    (ADR-004).
  - Export DB column "metadata" is mapped as export_metadata in ORM to avoid
    collision with Python/SQLAlchemy reserved word `metadata`.
  - DocumentChunk DB column "metadata" is mapped as chunk_metadata for the
    same reason. embedding is TEXT until pgvector is available.
  - No updated_at triggers — these tables are log/export tables where
    immutability after creation is desirable.
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, UUIDMixin


class DrawingLayer(UUIDMixin, SQLAlchemyBase):
    """
    Layer definitions per project.

    Each project defines its own set of drawing layers with color, linetype,
    and sort order for Z-order rendering.
    """

    __tablename__ = "drawing_layers"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    layer_name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="#000000"
    )
    linetype: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="continuous"
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=func.cast("0", Integer)
    )

    def __repr__(self) -> str:
        return (
            f"<DrawingLayer id={self.id} "
            f"layer_name={self.layer_name} "
            f"project_id={self.project_id}>"
        )


class DrawingObject(UUIDMixin, SQLAlchemyBase):
    """
    2D geometry per design run (ADR-005, ADR-004).

    Each row stores a single 2D geometry element produced during a design run.
    source_table/source_id provide polymorphic trace back to the discipline
    row that generated this geometry.

    Indexes:
      - (design_run_id) for per-run geometry queries
      - (source_table, source_id) for reverse traceability
    """

    __tablename__ = "drawing_objects"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
    )
    geometry_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_table: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    geometry: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    layer_name: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<DrawingObject id={self.id} "
            f"geometry_type={self.geometry_type} "
            f"design_run_id={self.design_run_id}>"
        )


class ProjectFile(UUIDMixin, SQLAlchemyBase):
    """
    File metadata for project-scoped files.

    Stores metadata about uploaded documents, images, reference files, etc.
    Large file content is stored externally (S3, local filesystem) with the
    storage_key pointing to the external path.
    """

    __tablename__ = "project_files"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    file_size_bytes: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )
    storage_key: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<ProjectFile id={self.id} "
            f"file_name={self.file_name} "
            f"project_id={self.project_id}>"
        )


class ExportBatch(SQLAlchemyBase):
    """The current Generate All attempt for a run, with a reclaimable lease."""

    __tablename__ = "export_batches"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("bim.design_runs.id", ondelete="CASCADE"), primary_key=True,
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    failed_codes: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    # What is left to make. A worker removes a code in the transaction that saves its file.
    pending_codes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    # The batch that the list belongs to. An older server starts a batch without writing the list,
    # and then this id no longer matches ``batch_id``.
    pending_batch_id: Mapped[Optional[uuid.UUID]] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    # Workers that stopped while they worked on this batch, since the last saved file.
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    worker_id: Mapped[Optional[uuid.UUID]] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    failure: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Export(UUIDMixin, SQLAlchemyBase):
    """
    Exported output records per design run.

    Each row tracks a single export of design results in a specific format
    (DXF, PDF, JSON, SVG, CSV, etc.). The DB column is named "metadata" but
    mapped via export_metadata in the ORM to avoid collision with Python's
    reserved `metadata` name (used by SQLAlchemy's DeclarativeBase).
    """

    __tablename__ = "exports"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )
    export_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    content: Mapped[Optional[bytes]] = mapped_column(
        LargeBinary, nullable=True,
        comment="Export file content stored as BYTEA. "
                "Migrated from in-memory ExportStorage in Phase 7B-lite.",
    )
    exported_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    # ── Wave 2 provenance fields ──────────────────────────────────────────
    scope: Mapped[str] = mapped_column(
        String(20), server_default="project", nullable=False
    )
    room_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Relationships
    design_run: Mapped["DesignRun"] = relationship(  # noqa: F821
        back_populates="exports"
    )

    def __repr__(self) -> str:
        return (
            f"<Export id={self.id} "
            f"format={self.format} "
            f"design_run_id={self.design_run_id}>"
        )


class DocumentChunk(UUIDMixin, SQLAlchemyBase):
    """
    RAG document chunks with embedding.

    Stores chunked text content from project documents, along with an embedding
    vector for similarity search. The embedding column uses TEXT type because
    the pgvector extension may not be installed. A future migration will upgrade
    this to VECTOR(384) (or the appropriate dimension) when pgvector is available.

    The DB column is named "metadata" but mapped via chunk_metadata in the ORM
    to avoid collision with Python's reserved `metadata` name.
    """

    __tablename__ = "document_chunks"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True,
        comment="Placeholder TEXT until pgvector extension is installed. "
                "Future migration will upgrade to VECTOR(384).",
    )
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentChunk id={self.id} "
            f"project_id={self.project_id}>"
        )
