"""Keep the progress of a document batch, so another worker can finish it.

Move the gateway back to the older version before a downgrade, because this version needs the columns.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "034_export_batch_progress"
down_revision = "033_layout_drafts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every column has a default or accepts null, so an older server can still write these tables.
    op.add_column("export_batches", sa.Column(
        "pending_codes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")), schema="bim")
    op.add_column("export_batches", sa.Column(
        "pending_batch_id", postgresql.UUID(as_uuid=True), nullable=True), schema="bim")
    op.add_column("export_batches", sa.Column(
        "attempts", sa.Integer(), nullable=False, server_default=sa.text("0")), schema="bim")
    op.add_column("export_batches", sa.Column(
        "worker_id", postgresql.UUID(as_uuid=True), nullable=True), schema="bim")
    op.add_column("export_batches", sa.Column("failure", sa.Text(), nullable=True), schema="bim")
    op.add_column("layout_drafts", sa.Column(
        "worker_id", postgresql.UUID(as_uuid=True), nullable=True), schema="bim")


def downgrade() -> None:
    op.drop_column("layout_drafts", "worker_id", schema="bim")
    for name in ("failure", "worker_id", "attempts", "pending_batch_id", "pending_codes"):
        op.drop_column("export_batches", name, schema="bim")
