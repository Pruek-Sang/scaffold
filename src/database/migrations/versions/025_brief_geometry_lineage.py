"""Repair Brief geometry that stored a mapping-run id as a design-run id.

Revision ID: 025_brief_geometry_lineage
Revises: 024_sanitary_slope_profile

Brief materialization creates spec-level geometry.  Historical code wrote the
BriefMappingRun UUID into ``design_run_id`` even though those UUIDs do not
identify rows in ``bim.design_runs``.  Export loading therefore could not find
the geometry either as run data or as the spec fallback.

The migration records every repaired value in a dedicated backup table so a
downgrade restores the exact prior UUIDs.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "025_brief_geometry_lineage"
down_revision = "024_sanitary_slope_profile"
branch_labels = None
depends_on = None


GEOMETRY_TABLES = (
    "room_boundary_vertices",
    "wall_segments",
    "openings",
    "electrical_device_placements",
    "plumbing_fixture_placements",
    "pipe_routes",
    "site_boundary_vertices",
    "roof_planes",
    "structural_grids",
    "columns",
    "footings",
    "section_lines",
    "grade_beams",
    "stair_shafts",
    "riser_zones",
)

BACKUP_TABLE = "migration_025_geometry_lineage_backup"


def upgrade() -> None:
    op.create_table(
        BACKUP_TABLE,
        sa.Column("table_name", sa.String(length=80), nullable=False),
        sa.Column("row_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("old_design_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("table_name", "row_id"),
        schema="bim",
    )
    bind = op.get_bind()
    for table_name in GEOMETRY_TABLES:
        bind.execute(
            sa.text(
                f"""
                INSERT INTO bim.{BACKUP_TABLE}
                    (table_name, row_id, old_design_run_id)
                SELECT :table_name, geometry_row.id, geometry_row.design_run_id
                FROM bim.{table_name} AS geometry_row
                WHERE geometry_row.source_spec_id IS NOT NULL
                  AND geometry_row.design_run_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1
                      FROM bim.brief_mapping_runs AS mapping_run
                      WHERE mapping_run.id = geometry_row.design_run_id
                  )
                  AND NOT EXISTS (
                      SELECT 1
                      FROM bim.design_runs AS design_run
                      WHERE design_run.id = geometry_row.design_run_id
                  )
                """
            ),
            {"table_name": table_name},
        )
        bind.execute(
            sa.text(
                f"""
                UPDATE bim.{table_name} AS geometry_row
                SET design_run_id = NULL
                FROM bim.{BACKUP_TABLE} AS backup
                WHERE backup.table_name = :table_name
                  AND backup.row_id = geometry_row.id
                """
            ),
            {"table_name": table_name},
        )


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in reversed(GEOMETRY_TABLES):
        bind.execute(
            sa.text(
                f"""
                UPDATE bim.{table_name} AS geometry_row
                SET design_run_id = backup.old_design_run_id
                FROM bim.{BACKUP_TABLE} AS backup
                WHERE backup.table_name = :table_name
                  AND backup.row_id = geometry_row.id
                """
            ),
            {"table_name": table_name},
        )
    op.drop_table(BACKUP_TABLE, schema="bim")
