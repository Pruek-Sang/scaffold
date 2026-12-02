"""Add composite index for list_exports run + batch_id + exported_at queries."""

from alembic import op

revision = "032_exports_run_batch_index"
down_revision = "031_export_batches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_bim_exports_run_batch_exported_at
        ON bim.exports (design_run_id, (metadata->>'batch_id'), exported_at)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS bim.ix_bim_exports_run_batch_exported_at")
