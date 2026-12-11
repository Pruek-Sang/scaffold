"""
Run/Results/BOQ Models — Phase 5
=================================
Tables in the `bim` schema for design runs, calculation results, validation
results, design artifacts, BOQ items, and quantity traces.

Tables:
  - DesignRun          — Immutable design run (ADR-005)
  - CalcResult         — Polymorphic calculation results (ADR-004)
  - ValidationResult   — Per-rule validation (ADR-004)
  - DesignArtifact     — Intermediate artifacts (SLD, pipe graphs)
  - BOQItem            — Price-snapshotted BOQ (ADR-006)
  - QuantityTrace      — BOQ quantity calc source mapping

Design:
  - DesignRun is immutable once finalised (ADR-005).
  - CalcResult uses polymorphic source_table/source_id for traceability.
  - BOQItem snapshots prices at creation time per ADR-006.
  - QuantityTrace is a pure junction — no timestamps.
  - No updated_at triggers — these tables are append-only log/result tables.
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, UUIDMixin


class DesignRun(UUIDMixin, SQLAlchemyBase):
    """
    Immutable design run (ADR-005).

    Captures all inputs and outputs of a single design execution.
    status governs lifecycle: pending -> running -> completed / failed.
    Once finalised, the run is considered immutable — no modification
    of results after completion.

    FK relationships:
      - project_id: project this run belongs to (CASCADE only on hard purge)
      - spec_id: project_spec version used (CASCADE only on hard purge)
      - standard_profile_id: standard profile applied (RESTRICT)
      - price_book_id: price book used for pricing (SET NULL)
      - created_by: admin user who initiated the run (SET NULL)
    """

    __tablename__ = "design_runs"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    spec_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.project_specs.id", ondelete="CASCADE"),
        nullable=False,
    )
    standard_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.standard_profiles.id", ondelete="RESTRICT"),
        nullable=False,
    )
    price_book_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.price_books.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), server_default="pending", nullable=False
    )
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    result_summary: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True
    )
    assumptions: Mapped[Optional[list[str]]] = mapped_column(
        JSONB, nullable=True
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("admin.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    calc_results: Mapped[list["CalcResult"]] = relationship(
        back_populates="design_run", cascade="all, delete-orphan"
    )
    validation_results: Mapped[list["ValidationResult"]] = relationship(
        back_populates="design_run", cascade="all, delete-orphan"
    )
    design_artifacts: Mapped[list["DesignArtifact"]] = relationship(
        back_populates="design_run", cascade="all, delete-orphan"
    )
    boq_items: Mapped[list["BOQItem"]] = relationship(
        back_populates="design_run", cascade="all, delete-orphan"
    )
    exports: Mapped[list["Export"]] = relationship(  # noqa: F821
        back_populates="design_run", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<DesignRun id={self.id} "
            f"project_id={self.project_id} status={self.status}>"
        )


class CalcResult(UUIDMixin, SQLAlchemyBase):
    """
    Polymorphic calculation results (ADR-004).

    Each row stores the output of a single calculator invocation.
    source_table/source_id provide polymorphic trace back to the
    discipline row that generated this result.

    Indexes:
      - (design_run_id, discipline) for per-run per-discipline queries
      - (source_table, source_id) for reverse traceability
    """

    __tablename__ = "calc_results"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
    )
    floor_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.floors.id", ondelete="CASCADE"),
        nullable=False,
    )
    discipline: Mapped[str] = mapped_column(String(50), nullable=False)
    calculator_name: Mapped[str] = mapped_column(String(100), nullable=False)
    source_table: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    input_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    output_data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    warnings: Mapped[list[Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("[]", JSONB)
    )
    duration_ms: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    # Relationships
    design_run: Mapped["DesignRun"] = relationship(
        back_populates="calc_results"
    )
    quantity_traces: Mapped[list["QuantityTrace"]] = relationship(
        back_populates="calc_result", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<CalcResult id={self.id} "
            f"discipline={self.discipline} "
            f"calculator_name={self.calculator_name}>"
        )


class ValidationResult(UUIDMixin, SQLAlchemyBase):
    """
    Per-rule validation results (ADR-004).

    Records the outcome of each validation rule evaluated during a
    design run. source_table/source_id indicate which row triggered
    the validation. result values: pass, fail, warning, error, skipped.
    """

    __tablename__ = "validation_results"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    validation_rule_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.validation_rules.id", ondelete="RESTRICT"),
        nullable=False,
    )
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    source_table: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    # Relationships
    design_run: Mapped["DesignRun"] = relationship(
        back_populates="validation_results"
    )

    def __repr__(self) -> str:
        return (
            f"<ValidationResult id={self.id} "
            f"result={self.result} "
            f"validation_rule_id={self.validation_rule_id}>"
        )


class DesignArtifact(UUIDMixin, SQLAlchemyBase):
    """
    Intermediate artifacts produced during a design run.

    Examples: schematic line diagrams (SLD), pipe network graphs,
    load schedules, panel schedules. content stores the artifact
    data as JSONB; file_path optionally points to an external file
    for large payloads.
    """

    __tablename__ = "design_artifacts"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    artifact_type: Mapped[str] = mapped_column(String(50), nullable=False)
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(
        BigInteger, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    # Relationships
    design_run: Mapped["DesignRun"] = relationship(
        back_populates="design_artifacts"
    )

    def __repr__(self) -> str:
        return (
            f"<DesignArtifact id={self.id} "
            f"artifact_type={self.artifact_type} "
            f"format={self.format}>"
        )


class BOQItem(UUIDMixin, SQLAlchemyBase):
    """
    Price-snapshotted Bill of Quantities (ADR-006).

    unit_price_thb and total_price_thb are snapshotted at creation time.
    price_snapshot stores the full canonical JSON for audit trail.
    This table is append-only — prices never change after creation.
    """

    __tablename__ = "boq_items"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    design_run_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    catalog_entry_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.catalog_entries.id", ondelete="RESTRICT"),
        nullable=True,
    )
    price_book_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.price_books.id", ondelete="SET NULL"),
        nullable=True,
    )
    discipline: Mapped[str] = mapped_column(String(50), nullable=False)
    section: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_price_thb: Mapped[float] = mapped_column(Float, nullable=False)
    total_price_thb: Mapped[float] = mapped_column(Float, nullable=False)
    source_table: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), nullable=False
    )
    price_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )

    # Relationships
    design_run: Mapped["DesignRun"] = relationship(
        back_populates="boq_items"
    )
    quantity_traces: Mapped[list["QuantityTrace"]] = relationship(
        back_populates="boq_item", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return (
            f"<BOQItem id={self.id} "
            f"discipline={self.discipline} "
            f"total_price_thb={self.total_price_thb}>"
        )


class QuantityTrace(UUIDMixin, SQLAlchemyBase):
    """
    BOQ quantity calc source mapping.

    Links each boq_item back to the calc_result and room that produced
    its quantity. Pure junction table — no timestamps.
    """

    __tablename__ = "quantity_traces"
    __table_args__: tuple[Any, ...] = ({"schema": "bim"},)

    boq_item_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.boq_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    calc_result_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.calc_results.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.rooms.id", ondelete="CASCADE"),
        nullable=False,
    )
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)

    # Relationships
    boq_item: Mapped["BOQItem"] = relationship(
        back_populates="quantity_traces"
    )
    calc_result: Mapped["CalcResult"] = relationship(
        back_populates="quantity_traces"
    )

    def __repr__(self) -> str:
        return (
            f"<QuantityTrace id={self.id} "
            f"boq_item_id={self.boq_item_id} "
            f"quantity={self.quantity}>"
        )
