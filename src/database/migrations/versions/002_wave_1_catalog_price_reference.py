"""
Wave 1 — Catalog, Price Book, Standard Profile & Validation Rules
==================================================================
Revision ID: 002_wave_1_catalog_price_reference
Revises: 001_wave_0_foundation

Creates (all in `bim` schema — schema already exists from Wave 0):
  - bim.catalog_entries              — Global product/material catalog (NO project_id FK)
  - bim.price_books                  — Global price reference (NO project_id FK)
  - bim.price_book_items             — Junction: which catalog entry is priced in which price book
  - bim.standard_profiles            — Global standards/regulations (NO project_id FK)
  - bim.validation_rules             — Per-standard validation rules

Also attaches set_updated_at() triggers to tables with updated_at columns
(function already exists from Wave 0).

Design decisions (ADR-002, ADR-012):
  - Catalog entries, price books, and standard profiles are global reference
    data — they do NOT have a project_id FK (ADR-012, Reconciled §F).
  - JSONB is used for polymorphic specs per kind on catalog_entries.data
    (ADR-012 allows JSONB on catalog/reference data).
  - price_book_items uses ON DELETE CASCADE for price_book_id (orphaned
    junction rows are meaningless) and ON DELETE RESTRICT for catalog_entry_id
    (do not silently remove pricing data when a catalog entry is deleted).
  - validation_rules uses ON DELETE CASCADE for standard_profile_id (rules
    are meaningless without their parent standard).
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "002_catalog_price_reference"
down_revision: Union[str, None] = "001_wave_0_foundation"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Tables — bim.catalog_entries
    # =========================================================================
    # Global product/material catalog. Polymorphic via kind + JSONB data.
    # NO project_id FK — this is global reference data shared across projects.
    # =========================================================================
    op.create_table(
        "catalog_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("kind", sa.VARCHAR(50), nullable=False),
        sa.Column("code", sa.VARCHAR(100), nullable=False),
        sa.Column("name", sa.VARCHAR(255), nullable=False),
        sa.Column("description", sa.TEXT, nullable=True),
        sa.Column("manufacturer", sa.VARCHAR(255), nullable=True),
        sa.Column("model", sa.VARCHAR(255), nullable=True),
        sa.Column("unit", sa.VARCHAR(20), nullable=False),
        sa.Column("discipline", sa.VARCHAR(50), nullable=False),
        sa.Column("data", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_active", sa.BOOLEAN, nullable=False,
                  server_default=sa.text("true")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_catalog_entries_code", "catalog_entries",
                    ["code"], unique=True, schema="bim")
    op.create_index("ix_bim_catalog_entries_kind_code", "catalog_entries",
                    ["kind", "code"], schema="bim")
    op.create_index("ix_bim_catalog_entries_discipline", "catalog_entries",
                    ["discipline"], schema="bim")

    # =========================================================================
    # 2. Tables — bim.price_books
    # =========================================================================
    # Global price reference. NO project_id FK.
    # A versioned price book with an effective date range.
    # =========================================================================
    op.create_table(
        "price_books",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.VARCHAR(255), nullable=False),
        sa.Column("version", sa.VARCHAR(50), nullable=False),
        sa.Column("effective_from", sa.DATE, nullable=False),
        sa.Column("effective_to", sa.DATE, nullable=True),
        sa.Column("is_active", sa.BOOLEAN, nullable=False,
                  server_default=sa.text("true")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_unique_constraint(
        "uq_bim_price_books_name_version",
        "price_books",
        ["name", "version"],
        schema="bim",
    )

    # =========================================================================
    # 3. Tables — bim.price_book_items
    # =========================================================================
    # Junction: which catalog entry is priced at what unit price in which
    # price book. UK on (price_book_id, catalog_entry_id).
    # =========================================================================
    op.create_table(
        "price_book_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("price_book_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.price_books.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("catalog_entry_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.catalog_entries.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("unit_price", sa.NUMERIC(12, 2), nullable=False),
        sa.Column("currency", sa.VARCHAR(3), nullable=False,
                  server_default=sa.text("'THB'")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index("ix_bim_price_book_items_price_book_id", "price_book_items",
                    ["price_book_id"], schema="bim")
    op.create_index("ix_bim_price_book_items_catalog_entry_id", "price_book_items",
                    ["catalog_entry_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_price_book_items_book_entry",
        "price_book_items",
        ["price_book_id", "catalog_entry_id"],
        schema="bim",
    )

    # =========================================================================
    # 4. Tables — bim.standard_profiles
    # =========================================================================
    # Global standards/regulations. NO project_id FK.
    # =========================================================================
    op.create_table(
        "standard_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.VARCHAR(255), nullable=False),
        sa.Column("version", sa.VARCHAR(50), nullable=False),
        sa.Column("rules_json", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_active", sa.BOOLEAN, nullable=False,
                  server_default=sa.text("true")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_unique_constraint(
        "uq_bim_standard_profiles_name_version",
        "standard_profiles",
        ["name", "version"],
        schema="bim",
    )

    # =========================================================================
    # 5. Tables — bim.validation_rules
    # =========================================================================
    # Per-standard validation rules. ON DELETE CASCADE from standard_profiles.
    # =========================================================================
    op.create_table(
        "validation_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("standard_profile_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.standard_profiles.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("rule_code", sa.VARCHAR(100), nullable=False),
        sa.Column("description", sa.TEXT, nullable=True),
        sa.Column("severity", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'warning'")),
        sa.Column("rule_config", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_active", sa.BOOLEAN, nullable=False,
                  server_default=sa.text("true")),
        schema="bim",
    )
    op.create_index("ix_bim_validation_rules_standard_profile_id",
                    "validation_rules", ["standard_profile_id"], schema="bim")
    op.create_unique_constraint(
        "uq_bim_validation_rules_profile_rule",
        "validation_rules",
        ["standard_profile_id", "rule_code"],
        schema="bim",
    )

    # =========================================================================
    # 6. Attach set_updated_at() triggers (function exists from Wave 0)
    # =========================================================================
    op.execute("""
        CREATE TRIGGER trg_catalog_entries_set_updated_at
            BEFORE UPDATE ON bim.catalog_entries
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_price_books_set_updated_at
            BEFORE UPDATE ON bim.price_books
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)
    op.execute("""
        CREATE TRIGGER trg_standard_profiles_set_updated_at
            BEFORE UPDATE ON bim.standard_profiles
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)

    # =========================================================================
    # 7. Comments
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.catalog_entries IS
        'Global product/material catalog. Polymorphic via kind + JSONB data column. '
        'NO project_id FK — this is global reference data shared across all projects.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.catalog_entries.kind IS
        'Polymorphic discriminator: load, fixture, panel, cable, pipe, element, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.catalog_entries.code IS
        'Unique product code across all catalog kinds.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.catalog_entries.data IS
        'Polymorphic JSONB spec per kind. Structure varies by kind value. '
        'Examples: load → {watts, voltage, phases}; cable → {cross_section_mm2, material, ampacity}.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.catalog_entries.discipline IS
        'Engineering discipline: electrical, plumbing, structural, solar, architectural.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.catalog_entries.unit IS
        'Unit of measure: ea (each), m (meter), m² (square meter), kg (kilogram), set.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.price_books IS
        'Global price reference. Versioned with effective date range. '
        'NO project_id FK — shared across all projects.';
    """)
    op.execute("""
        COMMENT ON TABLE bim.price_book_items IS
        'Junction: maps catalog entries to prices in a specific price book. '
        'UK on (price_book_id, catalog_entry_id) ensures one price per entry per book.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.price_book_items.unit_price IS
        'Unit price in the specified currency. NUMERIC(12,2) supports up to 99,999,999.99.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.price_book_items.currency IS
        'ISO 4217 currency code. Defaults to THB (Thai Baht).';
    """)

    op.execute("""
        COMMENT ON TABLE bim.standard_profiles IS
        'Global standards/regulations. Contains rules expressed as JSONB. '
        'NO project_id FK — shared across all projects.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.standard_profiles.rules_json IS
        'JSONB structure containing the standard s rules. Structure varies per standard type.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.validation_rules IS
        'Per-standard validation rules. Each rule is a check that can be evaluated '
        'during design runs. Severity determines whether a violation blocks the run.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.validation_rules.severity IS
        'Severity level: error (blocks run), warning (allows run with warning), '
        'info (informational only).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.validation_rules.rule_config IS
        'JSONB configuration for the validation rule logic. Structure varies by rule type.';
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop triggers (depend on tables — must exist before DROP TABLE)
    # =========================================================================
    op.execute("DROP TRIGGER IF EXISTS trg_catalog_entries_set_updated_at ON bim.catalog_entries")
    op.execute("DROP TRIGGER IF EXISTS trg_price_books_set_updated_at ON bim.price_books")
    op.execute("DROP TRIGGER IF EXISTS trg_standard_profiles_set_updated_at ON bim.standard_profiles")

    # =========================================================================
    # 2. Drop tables in reverse dependency order
    # =========================================================================
    # validation_rules → price_book_items → price_books → catalog_entries → standard_profiles
    op.drop_table("validation_rules", schema="bim")
    op.drop_table("price_book_items", schema="bim")
    op.drop_table("price_books", schema="bim")
    op.drop_table("catalog_entries", schema="bim")
    op.drop_table("standard_profiles", schema="bim")
