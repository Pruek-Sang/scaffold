"""Add AI governance request logging and quota runtime tables.

Revision ID: 012_ai_governance
Revises: 011_lod_level_and_defaults
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


revision: str = "012_ai_governance"
down_revision: Union[str, None] = "011_lod_level_and_defaults"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_request_log",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id"),
            nullable=True,
        ),
        sa.Column("request_path", sa.Text(), nullable=False),
        sa.Column("request_method", sa.String(10), nullable=False),
        sa.Column("request_kind", sa.String(60), nullable=False),
        sa.Column("role_name", sa.String(50), nullable=False),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("block_reason", sa.Text(), nullable=True),
        sa.Column("quota_limit", sa.Integer(), nullable=False),
        sa.Column("quota_used_before", sa.Integer(), nullable=False),
        sa.Column("quota_used_after", sa.Integer(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "metadata",
            JSONB,
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "decision IN ('allowed', 'blocked')",
            name="ck_bim_ai_request_log_decision",
        ),
        sa.CheckConstraint(
            "prompt_tokens >= 0 AND completion_tokens >= 0 AND total_tokens >= 0",
            name="ck_bim_ai_request_log_tokens_nonnegative",
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_ai_request_log_user_occurred",
        "ai_request_log",
        ["user_id", "occurred_at"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_ai_request_log_project_occurred",
        "ai_request_log",
        ["project_id", "occurred_at"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_ai_request_log_decision",
        "ai_request_log",
        ["decision"],
        schema="bim",
    )

    op.create_table(
        "ai_token_usage",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column(
            "user_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("role_name", sa.String(50), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blocked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        schema="bim",
    )
    op.create_index(
        "uq_bim_ai_token_usage_date_user_project_role",
        "ai_token_usage",
        [
            sa.text("usage_date"),
            sa.text("user_id"),
            sa.text("COALESCE(project_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            sa.text("role_name"),
        ],
        unique=True,
        schema="bim",
    )

    op.create_table(
        "edit_quota_state",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("quota_date", sa.Date(), nullable=False),
        sa.Column(
            "user_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "project_id",
            PG_UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("role_name", sa.String(50), nullable=False),
        sa.Column("quota_limit", sa.Integer(), nullable=False),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blocked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_request_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("quota_limit >= 0", name="ck_bim_edit_quota_limit_nonnegative"),
        sa.CheckConstraint("used_count >= 0", name="ck_bim_edit_quota_used_nonnegative"),
        sa.CheckConstraint("blocked_count >= 0", name="ck_bim_edit_quota_blocked_nonnegative"),
        schema="bim",
    )
    op.create_index(
        "uq_bim_edit_quota_state_date_user_project_role",
        "edit_quota_state",
        [
            sa.text("quota_date"),
            sa.text("user_id"),
            sa.text("COALESCE(project_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            sa.text("role_name"),
        ],
        unique=True,
        schema="bim",
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION bim.prevent_ai_request_log_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'bim.ai_request_log is append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER tr_bim_ai_request_log_append_only
        BEFORE UPDATE OR DELETE ON bim.ai_request_log
        FOR EACH ROW EXECUTE FUNCTION bim.prevent_ai_request_log_mutation();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS tr_bim_ai_request_log_append_only ON bim.ai_request_log"
    )
    op.execute("DROP FUNCTION IF EXISTS bim.prevent_ai_request_log_mutation()")

    op.drop_index(
        "uq_bim_edit_quota_state_date_user_project_role",
        table_name="edit_quota_state",
        schema="bim",
    )
    op.drop_table("edit_quota_state", schema="bim")

    op.drop_index(
        "uq_bim_ai_token_usage_date_user_project_role",
        table_name="ai_token_usage",
        schema="bim",
    )
    op.drop_table("ai_token_usage", schema="bim")

    op.drop_index(
        "ix_bim_ai_request_log_decision",
        table_name="ai_request_log",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_ai_request_log_project_occurred",
        table_name="ai_request_log",
        schema="bim",
    )
    op.drop_index(
        "ix_bim_ai_request_log_user_occurred",
        table_name="ai_request_log",
        schema="bim",
    )
    op.drop_table("ai_request_log", schema="bim")
