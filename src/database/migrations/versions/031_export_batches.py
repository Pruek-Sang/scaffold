"""Persist the active Generate All attempt across API instances."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "031_export_batches"
down_revision = "030_electrical_optional_room"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "export_batches",
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("bim.design_runs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("failed_codes", postgresql.JSONB(), nullable=False),
        schema="bim",
    )


def downgrade() -> None:
    op.drop_table("export_batches", schema="bim")
