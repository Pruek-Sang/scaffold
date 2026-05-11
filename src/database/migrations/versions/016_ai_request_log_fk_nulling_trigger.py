"""Allow FK nulling on append-only AI request logs.

Revision ID: 016_ai_log_fk_nulling
Revises: 015_ai_request_log_set_null_fk
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "016_ai_log_fk_nulling"
down_revision: Union[str, None] = "015_ai_request_log_set_null_fk"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION bim.prevent_ai_request_log_mutation()
        RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'bim.ai_request_log is append-only';
            END IF;

            IF TG_OP = 'UPDATE' THEN
                IF NEW.id IS NOT DISTINCT FROM OLD.id
                   AND NEW.request_path IS NOT DISTINCT FROM OLD.request_path
                   AND NEW.request_method IS NOT DISTINCT FROM OLD.request_method
                   AND NEW.request_kind IS NOT DISTINCT FROM OLD.request_kind
                   AND NEW.role_name IS NOT DISTINCT FROM OLD.role_name
                   AND NEW.decision IS NOT DISTINCT FROM OLD.decision
                   AND NEW.block_reason IS NOT DISTINCT FROM OLD.block_reason
                   AND NEW.quota_limit IS NOT DISTINCT FROM OLD.quota_limit
                   AND NEW.quota_used_before IS NOT DISTINCT FROM OLD.quota_used_before
                   AND NEW.quota_used_after IS NOT DISTINCT FROM OLD.quota_used_after
                   AND NEW.prompt_tokens IS NOT DISTINCT FROM OLD.prompt_tokens
                   AND NEW.completion_tokens IS NOT DISTINCT FROM OLD.completion_tokens
                   AND NEW.total_tokens IS NOT DISTINCT FROM OLD.total_tokens
                   AND NEW.latency_ms IS NOT DISTINCT FROM OLD.latency_ms
                   AND NEW.metadata IS NOT DISTINCT FROM OLD.metadata
                   AND NEW.occurred_at IS NOT DISTINCT FROM OLD.occurred_at
                   AND (NEW.user_id IS NOT DISTINCT FROM OLD.user_id OR NEW.user_id IS NULL)
                   AND (NEW.project_id IS NOT DISTINCT FROM OLD.project_id OR NEW.project_id IS NULL)
                THEN
                    RETURN NEW;
                END IF;

                RAISE EXCEPTION 'bim.ai_request_log is append-only';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )


def downgrade() -> None:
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
