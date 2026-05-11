"""Make append-only AI request logs survive user/project deletion.

Revision ID: 015_ai_request_log_set_null_fk
Revises: 014_rag_pgvector
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "015_ai_request_log_set_null_fk"
down_revision: Union[str, None] = "014_rag_pgvector"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "ai_request_log_user_id_fkey",
        "ai_request_log",
        schema="bim",
        type_="foreignkey",
    )
    op.drop_constraint(
        "ai_request_log_project_id_fkey",
        "ai_request_log",
        schema="bim",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "ai_request_log_user_id_fkey",
        "ai_request_log",
        "users",
        ["user_id"],
        ["id"],
        source_schema="bim",
        referent_schema="admin",
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "ai_request_log_project_id_fkey",
        "ai_request_log",
        "projects",
        ["project_id"],
        ["id"],
        source_schema="bim",
        referent_schema="bim",
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ai_request_log_user_id_fkey",
        "ai_request_log",
        schema="bim",
        type_="foreignkey",
    )
    op.drop_constraint(
        "ai_request_log_project_id_fkey",
        "ai_request_log",
        schema="bim",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "ai_request_log_user_id_fkey",
        "ai_request_log",
        "users",
        ["user_id"],
        ["id"],
        source_schema="bim",
        referent_schema="admin",
    )
    op.create_foreign_key(
        "ai_request_log_project_id_fkey",
        "ai_request_log",
        "projects",
        ["project_id"],
        ["id"],
        source_schema="bim",
        referent_schema="bim",
    )
