"""Keep the progress of a document batch, so another worker can finish it."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "034_export_batch_progress"
down_revision = "033_layout_drafts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every column has a default or accepts null, so an older server can still write this table.
    op.add_column("export_batches", sa.Column(
        "pending_codes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")), schema="bim")
    op.add_column("export_batches", sa.Column(
        "attempts", sa.Integer(), nullable=False, server_default=sa.text("0")), schema="bim")
    op.add_column("export_batches", sa.Column(
        "worker_id", postgresql.UUID(as_uuid=True), nullable=True), schema="bim")
    op.add_column("export_batches", sa.Column("failure", sa.Text(), nullable=True), schema="bim")


def downgrade() -> None:
    for name in ("failure", "worker_id", "attempts", "pending_codes"):
        op.drop_column("export_batches", name, schema="bim")
