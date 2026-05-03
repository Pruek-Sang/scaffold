"""
Catalog / Price / Standard Profile Models — Wave 1
===================================================
Global reference data tables in the `bim` schema:

  - CatalogEntry        — Global product/material catalog
  - PriceBook           — Global price reference (versioned)
  - PriceBookItem       — Junction: catalog entry priced in a price book
  - StandardProfile     — Global standards/regulations
  - ValidationRule      — Per-standard validation rules

All tables are global reference data — NO project_id FK (ADR-012).

Design:
  - catalog_entries.data is polymorphic JSONB per kind (ADR-012)
  - standard_profiles.rules_json and validation_rules.rule_config are JSONB
  - price_book_items uses ON DELETE CASCADE for price_book_id,
    ON DELETE RESTRICT for catalog_entry_id
  - validation_rules uses ON DELETE CASCADE for standard_profile_id

References:
  - ADR-001: UUID PKs via gen_random_uuid()
  - ADR-002: TIMESTAMPTZ timestamps
  - ADR-012: Catalog polymorphism via JSONB
"""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import SQLAlchemyBase, TimestampMixin, UUIDMixin


class CatalogEntry(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Global product/material catalog entry.

    Polymorphic via kind + JSONB data column. NO project_id FK —
    this is global reference data shared across all projects.

    kind values: 'load', 'fixture', 'panel', 'cable', 'pipe', 'element', etc.
    data structure varies per kind per application convention.
    """
    __tablename__ = "catalog_entries"
    __table_args__ = (
        Index("ix_bim_catalog_entries_kind_code", "kind", "code"),
        {"schema": "bim"},
    )

    kind: Mapped[str] = mapped_column(String(50), nullable=False)
    code: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    manufacturer: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    discipline: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False
    )

    # Relationships
    price_book_items: Mapped[list["PriceBookItem"]] = relationship(
        back_populates="catalog_entry"
    )

    def __repr__(self) -> str:
        return f"<CatalogEntry id={self.id} kind={self.kind} code={self.code}>"


class PriceBook(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Global price reference.

    Versioned with effective date range. NO project_id FK —
    shared across all projects. A price book belongs to no single project.
    """
    __tablename__ = "price_books"
    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_bim_price_books_name_version"),
        {"schema": "bim"},
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False
    )

    # Relationships
    price_book_items: Mapped[list["PriceBookItem"]] = relationship(
        back_populates="price_book"
    )

    def __repr__(self) -> str:
        return f"<PriceBook id={self.id} name={self.name} version={self.version}>"


class PriceBookItem(UUIDMixin, SQLAlchemyBase):
    """
    Junction: maps catalog entries to prices in a specific price book.

    UK on (price_book_id, catalog_entry_id) ensures one price per entry
    per book. Uses ON DELETE CASCADE for price_book_id (orphaned junction
    rows are meaningless) and ON DELETE RESTRICT for catalog_entry_id
    (prevent silent removal of pricing data).
    """
    __tablename__ = "price_book_items"
    __table_args__ = (
        UniqueConstraint(
            "price_book_id",
            "catalog_entry_id",
            name="uq_bim_price_book_items_book_entry",
        ),
        {"schema": "bim"},
    )

    price_book_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.price_books.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    catalog_entry_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.catalog_entries.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), server_default="THB", nullable=False
    )
    source_meta: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB, nullable=True, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    price_book: Mapped["PriceBook"] = relationship(back_populates="price_book_items")
    catalog_entry: Mapped["CatalogEntry"] = relationship(
        back_populates="price_book_items"
    )

    def __repr__(self) -> str:
        return (
            f"<PriceBookItem id={self.id} "
            f"price_book_id={self.price_book_id} "
            f"catalog_entry_id={self.catalog_entry_id}>"
        )


class StandardProfile(UUIDMixin, TimestampMixin, SQLAlchemyBase):
    """
    Global standards/regulations profile.

    Contains rules expressed as JSONB. NO project_id FK —
    shared across all projects. A standard governing design runs
    is referenced by its UUID in bim.design_runs.
    """
    __tablename__ = "standard_profiles"
    __table_args__ = (
        UniqueConstraint(
            "name", "version", name="uq_bim_standard_profiles_name_version"
        ),
        {"schema": "bim"},
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    rules_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False
    )

    # Relationships
    validation_rules: Mapped[list["ValidationRule"]] = relationship(
        back_populates="standard_profile", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<StandardProfile id={self.id} name={self.name} version={self.version}>"


class ValidationRule(UUIDMixin, SQLAlchemyBase):
    """
    Per-standard validation rule.

    Each rule is a check that can be evaluated during design runs.
    Severity determines whether a violation blocks the run.

    Uses ON DELETE CASCADE for standard_profile_id — rules are meaningless
    without their parent standard.
    """
    __tablename__ = "validation_rules"
    __table_args__ = (
        UniqueConstraint(
            "standard_profile_id",
            "rule_code",
            name="uq_bim_validation_rules_profile_rule",
        ),
        {"schema": "bim"},
    )

    standard_profile_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("bim.standard_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rule_code: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    severity: Mapped[str] = mapped_column(
        String(20), server_default="warning", nullable=False
    )
    rule_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=func.cast("{}", JSONB)
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default="true", nullable=False
    )

    # Relationships
    standard_profile: Mapped["StandardProfile"] = relationship(
        back_populates="validation_rules"
    )

    def __repr__(self) -> str:
        return (
            f"<ValidationRule id={self.id} "
            f"rule_code={self.rule_code} severity={self.severity}>"
        )
