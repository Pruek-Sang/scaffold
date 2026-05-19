"""Add room provenance columns — source tracking for bim.floors, bim.rooms, bim.exports, bim.design_runs.

Adds:
  - bim.floors: status, source_spec_id
  - bim.rooms: status, source, confidence, source_spec_id, source_mapping_run_id, name_th
  - bim.exports: scope, room_id
  - bim.design_runs: assumptions

Revision ID: 019_room_provenance
Revises: 018_fix_voltage_230v
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "019_room_provenance"
down_revision: Union[str, None] = "018_fix_voltage_230v"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── bim.floors ────────────────────────────────────────────────────────
    op.add_column(
        "floors",
        sa.Column("status", sa.String(20), server_default="preliminary", nullable=False),
        schema="bim",
    )
    op.add_column(
        "floors",
        sa.Column("source_spec_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="bim",
    )
    op.create_foreign_key(
        "fk_bim_floors_source_spec_id",
        "floors", "project_specs",
        ["source_spec_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_bim_floors_source_spec_id", "floors", ["source_spec_id"],
        schema="bim",
    )

    # ── bim.rooms ─────────────────────────────────────────────────────────
    op.add_column(
        "rooms",
        sa.Column("status", sa.String(20), server_default="preliminary", nullable=False),
        schema="bim",
    )
    op.add_column(
        "rooms",
        sa.Column("source", sa.String(20), server_default="ai", nullable=False),
        schema="bim",
    )
    op.add_column(
        "rooms",
        sa.Column("confidence", sa.Numeric(3, 2), nullable=True),
        schema="bim",
    )
    op.add_column(
        "rooms",
        sa.Column("source_spec_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="bim",
    )
    op.add_column(
        "rooms",
        sa.Column("source_mapping_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="bim",
    )
    op.add_column(
        "rooms",
        sa.Column("name_th", sa.String(200), nullable=True),
        schema="bim",
    )
    op.create_foreign_key(
        "fk_bim_rooms_source_spec_id",
        "rooms", "project_specs",
        ["source_spec_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_bim_rooms_source_mapping_run_id",
        "rooms", "brief_mapping_runs",
        ["source_mapping_run_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_bim_rooms_source_spec_id", "rooms", ["source_spec_id"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_rooms_status", "rooms", ["status"],
        schema="bim",
    )

    # ── bim.exports ───────────────────────────────────────────────────────
    op.add_column(
        "exports",
        sa.Column("scope", sa.String(20), server_default="project", nullable=False),
        schema="bim",
    )
    op.add_column(
        "exports",
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=True),
        schema="bim",
    )
    op.create_foreign_key(
        "fk_bim_exports_room_id",
        "exports", "rooms",
        ["room_id"], ["id"],
        source_schema="bim", referent_schema="bim",
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_bim_exports_scope", "exports", ["scope"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_exports_room_id", "exports", ["room_id"],
        schema="bim",
    )

    # ── bim.design_runs ───────────────────────────────────────────────────
    op.add_column(
        "design_runs",
        sa.Column("assumptions", postgresql.JSONB, nullable=True),
        schema="bim",
    )


def downgrade() -> None:
    # ── bim.design_runs ───────────────────────────────────────────────────
    op.drop_column("design_runs", "assumptions", schema="bim")

    # ── bim.exports ───────────────────────────────────────────────────────
    op.drop_index("ix_bim_exports_room_id", table_name="exports", schema="bim")
    op.drop_index("ix_bim_exports_scope", table_name="exports", schema="bim")
    op.drop_constraint("fk_bim_exports_room_id", "exports", type_="foreignkey", schema="bim")
    op.drop_column("exports", "room_id", schema="bim")
    op.drop_column("exports", "scope", schema="bim")

    # ── bim.rooms ─────────────────────────────────────────────────────────
    op.drop_index("ix_bim_rooms_status", table_name="rooms", schema="bim")
    op.drop_index("ix_bim_rooms_source_spec_id", table_name="rooms", schema="bim")
    op.drop_constraint("fk_bim_rooms_source_mapping_run_id", "rooms", type_="foreignkey", schema="bim")
    op.drop_constraint("fk_bim_rooms_source_spec_id", "rooms", type_="foreignkey", schema="bim")
    op.drop_column("rooms", "name_th", schema="bim")
    op.drop_column("rooms", "source_mapping_run_id", schema="bim")
    op.drop_column("rooms", "source_spec_id", schema="bim")
    op.drop_column("rooms", "confidence", schema="bim")
    op.drop_column("rooms", "source", schema="bim")
    op.drop_column("rooms", "status", schema="bim")

    # ── bim.floors ────────────────────────────────────────────────────────
    op.drop_index("ix_bim_floors_source_spec_id", table_name="floors", schema="bim")
    op.drop_constraint("fk_bim_floors_source_spec_id", "floors", type_="foreignkey", schema="bim")
    op.drop_column("floors", "source_spec_id", schema="bim")
    op.drop_column("floors", "status", schema="bim")
