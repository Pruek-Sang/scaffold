"""Allow calculated BOQ quantities before catalog product selection.

Revision ID: 027_boq_catalog_selection_optional
Revises: 026_ampacity_derating_profile
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "027_boq_catalog_selection_optional"
down_revision = "026_ampacity_derating_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Alembic creates version_num as VARCHAR(32), but Phase 28 and later use
    # descriptive revision ids longer than 32 characters. Expand the control
    # column before Alembic records this revision so a fresh database can reach
    # head without changing any published revision identifiers.
    op.alter_column(
        "alembic_version",
        "version_num",
        existing_type=sa.String(length=32),
        type_=sa.String(length=128),
        existing_nullable=False,
    )
    op.alter_column(
        "boq_items",
        "catalog_entry_id",
        schema="bim",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )


def downgrade() -> None:
    missing_catalog_count = op.get_bind().execute(
        sa.text(
            "SELECT count(*) FROM bim.boq_items "
            "WHERE catalog_entry_id IS NULL"
        )
    ).scalar_one()
    if missing_catalog_count:
        raise RuntimeError(
            "Cannot restore NOT NULL catalog_entry_id while BOQ rows still "
            f"need catalog selection ({missing_catalog_count} rows)."
        )
    op.alter_column(
        "boq_items",
        "catalog_entry_id",
        schema="bim",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )
