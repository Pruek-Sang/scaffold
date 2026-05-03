"""
Add source_meta JSONB to bim.price_book_items

Revision ID: 007_price_source_meta
Revises: 006_drawing_export_files
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy.dialects.postgresql import JSONB
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "007_price_source_meta"
down_revision: Union[str, None] = "006_drawing_export_files"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "price_book_items",
        sa.Column("source_meta", JSONB, nullable=True, server_default=sa.text("'{}'::jsonb")),
        schema="bim",
    )
    op.execute(
        """
        COMMENT ON COLUMN bim.price_book_items.source_meta IS
        'Price provenance metadata: source, confidence, status, verification tracking. '
        'JSONB structure: {source, source_name, source_date, source_url, confidence, '
        'status, verified_by, verified_at, notes}';
        """
    )


def downgrade() -> None:
    op.drop_column("price_book_items", "source_meta", schema="bim")
