"""
Phase 5 — Run/Results/BOQ (6 tables + Phase 4 FK additions)
=============================================================
Revision ID: 005_run_results_boq
Revises: 004_discipline_runtime

Creates (all in `bim` schema):

  1. bim.design_runs           — Immutable design run (ADR-005)
  2. bim.calc_results           — Polymorphic calculation results (ADR-004)
  3. bim.validation_results     — Per-rule validation (ADR-004)
  4. bim.design_artifacts       — Intermediate artifacts (SLD, pipe graphs)
  5. bim.boq_items              — Price-snapshotted BOQ (ADR-006)
  6. bim.quantity_traces        — BOQ quantity calc source mapping

Also adds FK constraints from Phase 4 discipline tables' design_run_id
columns to bim.design_runs.id (ON DELETE SET NULL):

  - bim.electrical_loads
  - bim.electrical_circuits
  - bim.plumbing_fixtures
  - bim.plumbing_segments
  - bim.structural_elements
  - bim.solar_components

Design decisions:
  - design_runs is immutable once finalised (ADR-005). status column governs
    lifecycle (pending → running → completed / failed).
  - calc_results uses polymorphic source_table/source_id for traceability
    (ADR-004, ADR-012).
  - boq_items snapshots unit_price_thb and total_price_thb at creation time
    (ADR-006). price_snapshot stores the full canonical JSON.
  - quantity_traces is a pure junction — no timestamps, no UUID primary
    key needed (composite PK on boq_item_id + calc_result_id + room_id
    would be natural; we use a UUID PK for ORM convenience).
  - Phase 4 FK additions use ON DELETE SET NULL so deleting a design run
    does not delete discipline data — it just disassociates it.
  - No updated_at triggers needed — these tables track run execution,
    not mutable business data.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "005_run_results_boq"
down_revision: Union[str, None] = "004_discipline_runtime"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================================================================
    # 1. Tables — bim.design_runs
    # =========================================================================
    # Immutable design run (ADR-005). Captures all inputs and outputs of a
    # single design execution. Once status='completed' or 'failed', the run
    # is considered immutable.
    # =========================================================================
    op.create_table(
        "design_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("spec_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.project_specs.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("standard_profile_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.standard_profiles.id",
                                ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("price_book_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.price_books.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("status", sa.VARCHAR(20), nullable=False,
                  server_default=sa.text("'pending'")),
        sa.Column("input_snapshot", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("result_summary", postgresql.JSONB, nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_design_runs_project_id_created_at", "design_runs",
        ["project_id", "created_at"], schema="bim",
    )

    # =========================================================================
    # 2. Tables — bim.calc_results
    # =========================================================================
    # Polymorphic calculation results (ADR-004). Each row stores the output
    # of a single calculator invocation. source_table/source_id provide
    # polymorphic trace back to the discipline row that generated this result.
    # =========================================================================
    op.create_table(
        "calc_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("floor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.floors.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("discipline", sa.VARCHAR(50), nullable=False),
        sa.Column("calculator_name", sa.VARCHAR(100), nullable=False),
        sa.Column("source_table", sa.VARCHAR(50), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("input_data", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("output_data", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("warnings", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'[]'::jsonb")),
        sa.Column("duration_ms", sa.INTEGER, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_calc_results_design_run_id_discipline", "calc_results",
        ["design_run_id", "discipline"], schema="bim",
    )
    op.create_index(
        "ix_bim_calc_results_source_table_source_id", "calc_results",
        ["source_table", "source_id"], schema="bim",
    )

    # =========================================================================
    # 3. Tables — bim.validation_results
    # =========================================================================
    # Per-rule validation results (ADR-004). Records the outcome of each
    # validation rule evaluated during a design run. source_table/source_id
    # indicate which row triggered the validation.
    # =========================================================================
    op.create_table(
        "validation_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("validation_rule_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.validation_rules.id",
                                ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("result", sa.VARCHAR(20), nullable=False),
        sa.Column("source_table", sa.VARCHAR(50), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("details", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_validation_results_design_run_id", "validation_results",
        ["design_run_id"], schema="bim",
    )

    # =========================================================================
    # 4. Tables — bim.design_artifacts
    # =========================================================================
    # Intermediate artifacts produced during a design run (e.g. schematic
    # line diagrams, pipe network graphs). content stores the artifact data
    # as JSONB; file_path optionally points to an external file for large
    # payloads.
    # =========================================================================
    op.create_table(
        "design_artifacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("artifact_type", sa.VARCHAR(50), nullable=False),
        sa.Column("format", sa.VARCHAR(20), nullable=False),
        sa.Column("content", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("file_path", sa.TEXT, nullable=True),
        sa.Column("file_size_bytes", sa.BIGINT, nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )

    # =========================================================================
    # 5. Tables — bim.boq_items
    # =========================================================================
    # Price-snapshotted Bill of Quantities (ADR-006). unit_price_thb and
    # total_price_thb are snapshotted at creation time. price_snapshot stores
    # the full canonical JSON for audit trail.
    # =========================================================================
    op.create_table(
        "boq_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("catalog_entry_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.catalog_entries.id",
                                ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("price_book_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.price_books.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("discipline", sa.VARCHAR(50), nullable=False),
        sa.Column("section", sa.VARCHAR(100), nullable=True),
        sa.Column("description", sa.TEXT, nullable=False),
        sa.Column("quantity", sa.FLOAT, nullable=False),
        sa.Column("unit", sa.VARCHAR(20), nullable=False),
        sa.Column("unit_price_thb", sa.FLOAT, nullable=False),
        sa.Column("total_price_thb", sa.FLOAT, nullable=False),
        sa.Column("source_table", sa.VARCHAR(50), nullable=False),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price_snapshot", postgresql.JSONB, nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        schema="bim",
    )
    op.create_index(
        "ix_bim_boq_items_design_run_id", "boq_items",
        ["design_run_id"], schema="bim",
    )

    # =========================================================================
    # 6. Tables — bim.quantity_traces
    # =========================================================================
    # BOQ quantity calc source mapping. Links each boq_item back to the
    # calc_result and room that produced its quantity.
    # =========================================================================
    op.create_table(
        "quantity_traces",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("boq_item_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.boq_items.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("calc_result_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.calc_results.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.rooms.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("quantity", sa.FLOAT, nullable=False),
        sa.Column("unit", sa.VARCHAR(20), nullable=False),
        schema="bim",
    )

    # =========================================================================
    # 7. Phase 4 FK additions — design_run_id → bim.design_runs.id
    # =========================================================================
    # These columns were created as plain nullable UUID columns in Phase 4.
    # Now that bim.design_runs exists, add FK constraints with
    # ON DELETE SET NULL — deleting a design run disassociates discipline
    # data without destroying it.
    # =========================================================================
    op.create_foreign_key(
        "fk_electrical_loads_design_run_id",
        "electrical_loads", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_electrical_circuits_design_run_id",
        "electrical_circuits", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_plumbing_fixtures_design_run_id",
        "plumbing_fixtures", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_plumbing_segments_design_run_id",
        "plumbing_segments", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_structural_elements_design_run_id",
        "structural_elements", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_solar_components_design_run_id",
        "solar_components", "design_runs",
        ["design_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )

    # =========================================================================
    # 8. Comments
    # =========================================================================
    op.execute("""
        COMMENT ON TABLE bim.design_runs IS
        'Immutable design run (ADR-005). Captures all inputs and outputs of a '
        'single design execution. status governs lifecycle: pending → running → '
        'completed / failed. Once finalised, the run is considered immutable.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.design_runs.status IS
        'Run lifecycle status: pending, running, completed, failed, cancelled.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.design_runs.input_snapshot IS
        'Snapshot of all inputs used for this run (spec + discipline data) at '
        'the time the run started. Enables reproducibility.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.design_runs.result_summary IS
        'Summary of run results (e.g. total cost, validation pass/fail counts, '
        'key metrics). Populated on completion.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.calc_results IS
        'Polymorphic calculation results (ADR-004). Each row stores the output '
        'of a single calculator invocation. source_table/source_id provide '
        'polymorphic trace back to the discipline row that generated this result.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.discipline IS
        'Discipline code: electrical, plumbing, structural, solar.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.calculator_name IS
        'Name of the calculator function/module that produced this result.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.source_table IS
        'Polymorphic source table name (app allow-list: electrical_loads, '
        'electrical_circuits, plumbing_fixtures, plumbing_segments, '
        'structural_elements, solar_components).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.source_id IS
        'Polymorphic source row UUID in the table named by source_table.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.warnings IS
        'Array of warning strings or warning objects produced during calculation.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.calc_results.duration_ms IS
        'Calculation duration in milliseconds. NULL if not measured.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.validation_results IS
        'Per-rule validation results (ADR-004). Records the outcome of each '
        'validation rule evaluated during a design run. source_table/source_id '
        'indicate which row triggered the validation.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.validation_results.result IS
        'Validation outcome: pass, fail, warning, error, skipped.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.design_artifacts IS
        'Intermediate artifacts produced during a design run (e.g. schematic '
        'line diagrams, pipe network graphs). content stores the artifact data '
        'as JSONB; file_path optionally points to an external file.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.design_artifacts.artifact_type IS
        'Artifact type: sld (schematic line diagram), pipe_graph, '
        'load_schedule, panel_schedule, etc.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.design_artifacts.format IS
        'Serialization format: json, svg, pdf, dxf, etc.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.boq_items IS
        'Price-snapshotted Bill of Quantities (ADR-006). unit_price_thb and '
        'total_price_thb are snapshotted at creation time. price_snapshot stores '
        'the full canonical JSON for audit trail.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.boq_items.discipline IS
        'Discipline code for this BOQ line item.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.boq_items.unit_price_thb IS
        'Snapshotted unit price in Thai Baht at time of BOQ generation.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.boq_items.total_price_thb IS
        'Snapshotted total price (quantity * unit_price_thb).';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.boq_items.price_snapshot IS
        'Full canonical price snapshot JSON per ADR-006 for audit trail.';
    """)

    op.execute("""
        COMMENT ON TABLE bim.quantity_traces IS
        'BOQ quantity calc source mapping. Links each boq_item back to the '
        'calc_result and room that produced its quantity.';
    """)

    op.execute("""
        COMMENT ON COLUMN bim.electrical_loads.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL — '
        'deleting a design run disassociates discipline data.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.electrical_circuits.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_fixtures.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.plumbing_segments.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.structural_elements.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL.';
    """)
    op.execute("""
        COMMENT ON COLUMN bim.solar_components.design_run_id IS
        'FK to bim.design_runs.id (added in Phase 5). ON DELETE SET NULL.';
    """)


def downgrade() -> None:
    # =========================================================================
    # 1. Drop Phase 4 FK constraints first
    # =========================================================================
    # These must be dropped before bim.design_runs is dropped.
    # =========================================================================
    op.drop_constraint(
        "fk_electrical_loads_design_run_id",
        "electrical_loads", schema="bim",
    )
    op.drop_constraint(
        "fk_electrical_circuits_design_run_id",
        "electrical_circuits", schema="bim",
    )
    op.drop_constraint(
        "fk_plumbing_fixtures_design_run_id",
        "plumbing_fixtures", schema="bim",
    )
    op.drop_constraint(
        "fk_plumbing_segments_design_run_id",
        "plumbing_segments", schema="bim",
    )
    op.drop_constraint(
        "fk_structural_elements_design_run_id",
        "structural_elements", schema="bim",
    )
    op.drop_constraint(
        "fk_solar_components_design_run_id",
        "solar_components", schema="bim",
    )

    # =========================================================================
    # 2. Drop tables in reverse dependency order
    # =========================================================================
    # quantity_traces → boq_items → design_artifacts → validation_results →
    # calc_results → design_runs
    # =========================================================================
    op.drop_table("quantity_traces", schema="bim")
    op.drop_table("boq_items", schema="bim")
    op.drop_table("design_artifacts", schema="bim")
    op.drop_table("validation_results", schema="bim")
    op.drop_table("calc_results", schema="bim")
    op.drop_table("design_runs", schema="bim")
