"""Add brief mapping run audit table.

Revision ID: 013_brief_mapping_catalog
Revises: 012_ai_governance
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


revision: str = "013_brief_mapping_catalog"
down_revision: Union[str, None] = "012_ai_governance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "brief_mapping_runs",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "project_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_message_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "mapping_json",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "unresolved_json",
            JSONB,
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "confidence_json",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column(
            "created_by",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "resulting_project_spec_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.project_specs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'confirmed', 'rejected', 'superseded')",
            name="ck_bim_brief_mapping_runs_status",
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_brief_mapping_runs_project_created",
        "brief_mapping_runs",
        ["project_id", "created_at"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_brief_mapping_runs_status",
        "brief_mapping_runs",
        ["status"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_brief_mapping_runs_source_message",
        "brief_mapping_runs",
        ["source_message_id"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_brief_mapping_runs_project_spec",
        "brief_mapping_runs",
        ["resulting_project_spec_id"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_brief_mapping_runs_mapping_json_gin",
        "brief_mapping_runs",
        ["mapping_json"],
        schema="bim",
        postgresql_using="gin",
    )
    op.execute(
        """
        COMMENT ON TABLE bim.brief_mapping_runs IS
        'Audit trail for natural-language design brief mapping before user confirmation.';

        COMMENT ON COLUMN bim.brief_mapping_runs.mapping_json IS
        'Controlled catalog keys mapped from user text. AI must not invent keys.';

        COMMENT ON COLUMN bim.brief_mapping_runs.unresolved_json IS
        'Fields that remain unknown and require user confirmation or follow-up.';

        COMMENT ON COLUMN bim.brief_mapping_runs.resulting_project_spec_id IS
        'Project spec created after the user confirms this mapping run.';
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_bim_brief_mapping_runs_mapping_json_gin",
        table_name="brief_mapping_runs",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_brief_mapping_runs_project_spec",
        table_name="brief_mapping_runs",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_brief_mapping_runs_source_message",
        table_name="brief_mapping_runs",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_brief_mapping_runs_status",
        table_name="brief_mapping_runs",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_brief_mapping_runs_project_created",
        table_name="brief_mapping_runs",
        schema="bim",
    )
    op.drop_table("brief_mapping_runs", schema="bim")
