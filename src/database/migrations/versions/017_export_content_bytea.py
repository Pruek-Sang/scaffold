"""Add content BYTEA column to bim.exports for in-DB file storage.

Revision ID: 017_export_content_bytea
Revises: 016_ai_log_fk_nulling

Migrates ExportService from in-memory ExportStorage to persistent
BYTEA column on the exports table. The column is nullable to
remain backward-compatible with existing exports that do not
have content stored in the database.

See: Phase 7B-lite — Async Export Pipeline with Persistent Storage
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "017_export_content_bytea"
down_revision: Union[str, None] = "016_ai_log_fk_nulling"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "exports",
        sa.Column(
            "content",
            sa.LargeBinary,
            nullable=True,
            comment="Export file content stored as BYTEA. "
                    "Migrated from in-memory ExportStorage in Phase 7B-lite.",
        ),
        schema="bim",
    )
    op.execute("""
        COMMENT ON COLUMN bim.exports.content IS
        'Export file content stored as BYTEA. '
        'Migrated from in-memory ExportStorage in Phase 7B-lite.';
    """)


def downgrade() -> None:
    op.drop_column("exports", "content", schema="bim")
