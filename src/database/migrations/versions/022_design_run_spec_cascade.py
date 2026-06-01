"""
022_design_run_spec_cascade.py
==============================
Changes DesignRun.spec_id FK from RESTRICT to CASCADE so that deleting a
Project does not hit a foreign-key violation.

Root cause (RCA):
  DELETE /api/v1/projects/{id} returned 500 because the PostgreSQL cascade
  order deletes project_specs before design_runs.  DesignRun.spec_id had
  ondelete="RESTRICT" which blocked the cascade.

  DesignRun is already cascade-deleted via DesignRun.project_id (CASCADE),
  so the RESTRICT on spec_id provides no protection — it only breaks the
  delete order.  Changing to CASCADE is safe because:
    - When a Project is deleted, all its DesignRuns are deleted (project_id CASCADE).
    - When only a ProjectSpec is deleted (not via Project), DesignRun should
      also be deleted because a run without its source spec is meaningless.

Revision ID: 022_design_run_spec_cascade
Revises: 021_constr_grade_source
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


# Revision identifiers
revision = "022_design_run_spec_cascade"
down_revision = "021_constr_grade_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "design_runs_spec_id_fkey",
        "design_runs",
        schema="bim",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "design_runs_spec_id_fkey",
        "design_runs",
        "project_specs",
        ["spec_id"],
        ["id"],
        source_schema="bim",
        referent_schema="bim",
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "design_runs_spec_id_fkey",
        "design_runs",
        schema="bim",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "design_runs_spec_id_fkey",
        "design_runs",
        "project_specs",
        ["spec_id"],
        ["id"],
        source_schema="bim",
        referent_schema="bim",
        ondelete="RESTRICT",
    )
