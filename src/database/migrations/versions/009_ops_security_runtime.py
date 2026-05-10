"""
Add operations and security runtime tables.

Revision ID: 009_ops_security_runtime
Revises: 008_auth_totp_fields

Adds the missing production baseline tables for:
  - rate-limit counters and event history
  - CORS allowlist and CSRF token tracking
  - WebSocket/SSE connection auth tracking
  - background job queue
  - upload policies
  - review tasks and approval requests
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "009_ops_security_runtime"
down_revision: Union[str, None] = "008_auth_totp_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _jsonb_default() -> sa.TextClause:
    return sa.text("'{}'::jsonb")


def upgrade() -> None:
    # ---------------------------------------------------------------------
    # Rate-limit runtime
    # ---------------------------------------------------------------------
    op.create_table(
        "rate_limit_buckets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("scope", sa.VARCHAR(80), nullable=False),
        sa.Column("subject_type", sa.VARCHAR(30), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("key_hash", sa.TEXT, nullable=False),
        sa.Column("window_start", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("window_end", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("limit_count", sa.INTEGER, nullable=False),
        sa.Column(
            "request_count",
            sa.INTEGER,
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "blocked_count",
            sa.INTEGER,
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=_jsonb_default(),
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("limit_count > 0", name="ck_rate_limit_buckets_limit_positive"),
        sa.CheckConstraint("request_count >= 0", name="ck_rate_limit_buckets_request_nonnegative"),
        sa.CheckConstraint("blocked_count >= 0", name="ck_rate_limit_buckets_blocked_nonnegative"),
        schema="admin",
    )
    op.create_unique_constraint(
        "uq_admin_rate_limit_buckets_window",
        "rate_limit_buckets",
        ["scope", "subject_type", "key_hash", "window_start"],
        schema="admin",
    )
    op.create_index(
        "ix_admin_rate_limit_buckets_lookup",
        "rate_limit_buckets",
        ["scope", "subject_type", "key_hash", "window_end"],
        schema="admin",
    )

    op.create_table(
        "rate_limit_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "bucket_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.rate_limit_buckets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scope", sa.VARCHAR(80), nullable=False),
        sa.Column("subject_type", sa.VARCHAR(30), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("key_hash", sa.TEXT, nullable=False),
        sa.Column("decision", sa.VARCHAR(20), nullable=False),
        sa.Column("ip_address", postgresql.INET, nullable=True),
        sa.Column("user_agent", sa.TEXT, nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=_jsonb_default(),
        ),
        sa.Column(
            "occurred_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "decision in ('allowed', 'blocked', 'shadow_blocked')",
            name="ck_rate_limit_events_decision",
        ),
        schema="admin",
    )
    op.create_index(
        "ix_admin_rate_limit_events_scope_occurred",
        "rate_limit_events",
        ["scope", "occurred_at"],
        schema="admin",
    )
    op.create_index(
        "ix_admin_rate_limit_events_key_hash",
        "rate_limit_events",
        ["key_hash"],
        schema="admin",
    )

    # ---------------------------------------------------------------------
    # CORS / CSRF runtime
    # ---------------------------------------------------------------------
    op.create_table(
        "allowed_origins",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("origin", sa.TEXT, nullable=False),
        sa.Column("environment", sa.VARCHAR(30), nullable=False),
        sa.Column(
            "is_active",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "allow_credentials",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=_jsonb_default(),
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="admin",
    )
    op.create_unique_constraint(
        "uq_admin_allowed_origins_origin_environment",
        "allowed_origins",
        ["origin", "environment"],
        schema="admin",
    )

    op.create_table(
        "csrf_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.auth_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.TEXT, nullable=False),
        sa.Column(
            "is_used",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "expires_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
        ),
        sa.Column("used_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        schema="admin",
    )
    op.create_index(
        "ix_admin_csrf_tokens_session_id",
        "csrf_tokens",
        ["session_id"],
        schema="admin",
    )
    op.create_index(
        "ix_admin_csrf_tokens_token_hash",
        "csrf_tokens",
        ["token_hash"],
        unique=True,
        schema="admin",
    )

    # ---------------------------------------------------------------------
    # Realtime and worker runtime
    # ---------------------------------------------------------------------
    op.create_table(
        "realtime_connections",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.auth_sessions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("connection_type", sa.VARCHAR(20), nullable=False),
        sa.Column("channel", sa.VARCHAR(120), nullable=False),
        sa.Column(
            "connection_token_hash",
            sa.TEXT,
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.BOOLEAN,
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("connected_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("disconnected_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB,
            nullable=False,
            server_default=_jsonb_default(),
        ),
        sa.CheckConstraint(
            "connection_type in ('websocket', 'sse')",
            name="ck_realtime_connections_type",
        ),
        schema="admin",
    )
    op.create_index(
        "ix_admin_realtime_connections_project_channel",
        "realtime_connections",
        ["project_id", "channel", "is_active"],
        schema="admin",
    )
    op.create_index(
        "ix_admin_realtime_connections_user_id",
        "realtime_connections",
        ["user_id"],
        schema="admin",
    )

    op.create_table(
        "job_queue",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("job_type", sa.VARCHAR(80), nullable=False),
        sa.Column("queue_name", sa.VARCHAR(80), nullable=False, server_default=sa.text("'default'")),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("bim.projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "requested_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("admin.users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.VARCHAR(30), nullable=False, server_default=sa.text("'queued'")),
        sa.Column("priority", sa.INTEGER, nullable=False, server_default=sa.text("100")),
        sa.Column("payload", postgresql.JSONB, nullable=False, server_default=_jsonb_default()),
        sa.Column("result", postgresql.JSONB, nullable=True),
        sa.Column("error_message", sa.TEXT, nullable=True),
        sa.Column("attempts", sa.INTEGER, nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.INTEGER, nullable=False, server_default=sa.text("3")),
        sa.Column("run_after", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_by", sa.VARCHAR(120), nullable=True),
        sa.Column("locked_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('queued', 'running', 'succeeded', 'failed', 'cancelled')",
            name="ck_job_queue_status",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_job_queue_attempts_nonnegative"),
        sa.CheckConstraint("max_attempts > 0", name="ck_job_queue_max_attempts_positive"),
        schema="admin",
    )
    op.create_index(
        "ix_admin_job_queue_claim",
        "job_queue",
        ["queue_name", "status", "priority", "run_after"],
        schema="admin",
    )
    op.create_index(
        "ix_admin_job_queue_project_id",
        "job_queue",
        ["project_id"],
        schema="admin",
    )

    # ---------------------------------------------------------------------
    # Upload policies and review/approval queues
    # ---------------------------------------------------------------------
    op.create_table(
        "upload_policies",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("policy_name", sa.VARCHAR(80), nullable=False),
        sa.Column("scope", sa.VARCHAR(50), nullable=False),
        sa.Column("max_file_size_bytes", sa.BIGINT, nullable=False),
        sa.Column("allowed_mime_types", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("allowed_extensions", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("requires_virus_scan", sa.BOOLEAN, nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.BOOLEAN, nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("max_file_size_bytes > 0", name="ck_upload_policies_max_file_size_positive"),
        schema="bim",
    )
    op.create_unique_constraint(
        "uq_bim_upload_policies_name_scope",
        "upload_policies",
        ["policy_name", "scope"],
        schema="bim",
    )

    op.create_table(
        "review_tasks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bim.projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_spec_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bim.project_specs.id", ondelete="CASCADE"), nullable=True),
        sa.Column("design_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bim.design_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_type", sa.VARCHAR(60), nullable=False),
        sa.Column("status", sa.VARCHAR(30), nullable=False, server_default=sa.text("'open'")),
        sa.Column("priority", sa.VARCHAR(20), nullable=False, server_default=sa.text("'normal'")),
        sa.Column("title", sa.VARCHAR(255), nullable=False),
        sa.Column("description", sa.TEXT, nullable=True),
        sa.Column("assigned_role", sa.VARCHAR(50), nullable=True),
        sa.Column("assigned_to", postgresql.UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("resolution", postgresql.JSONB, nullable=True),
        sa.Column("metadata", postgresql.JSONB, nullable=False, server_default=_jsonb_default()),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('open', 'in_review', 'approved', 'rejected', 'resolved', 'cancelled')",
            name="ck_review_tasks_status",
        ),
        sa.CheckConstraint(
            "priority in ('low', 'normal', 'high', 'critical')",
            name="ck_review_tasks_priority",
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_review_tasks_project_status_priority",
        "review_tasks",
        ["project_id", "status", "priority"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_review_tasks_assigned_to",
        "review_tasks",
        ["assigned_to"],
        schema="bim",
    )

    op.create_table(
        "approval_requests",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bim.projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("review_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("bim.review_tasks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approver_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("admin.users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approval_type", sa.VARCHAR(60), nullable=False),
        sa.Column("status", sa.VARCHAR(30), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("entity_type", sa.VARCHAR(80), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("request_payload", postgresql.JSONB, nullable=False, server_default=_jsonb_default()),
        sa.Column("decision_payload", postgresql.JSONB, nullable=True),
        sa.Column("requested_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("decided_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_approval_requests_status",
        ),
        schema="bim",
    )
    op.create_index(
        "ix_bim_approval_requests_project_status",
        "approval_requests",
        ["project_id", "status"],
        schema="bim",
    )
    op.create_index(
        "ix_bim_approval_requests_approver_id",
        "approval_requests",
        ["approver_id"],
        schema="bim",
    )

    # Updated-at triggers for mutable tables.
    for schema, table in [
        ("admin", "rate_limit_buckets"),
        ("admin", "allowed_origins"),
        ("admin", "job_queue"),
        ("bim", "upload_policies"),
        ("bim", "review_tasks"),
    ]:
        op.execute(
            f"""
            CREATE TRIGGER trg_{table}_set_updated_at
            BEFORE UPDATE ON {schema}.{table}
            FOR EACH ROW EXECUTE FUNCTION set_updated_at();
            """
        )


def downgrade() -> None:
    for schema, table in [
        ("bim", "review_tasks"),
        ("bim", "upload_policies"),
        ("admin", "job_queue"),
        ("admin", "allowed_origins"),
        ("admin", "rate_limit_buckets"),
    ]:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{table}_set_updated_at ON {schema}.{table}")

    op.drop_table("approval_requests", schema="bim")
    op.drop_table("review_tasks", schema="bim")
    op.drop_table("upload_policies", schema="bim")
    op.drop_table("job_queue", schema="admin")
    op.drop_table("realtime_connections", schema="admin")
    op.drop_table("csrf_tokens", schema="admin")
    op.drop_table("allowed_origins", schema="admin")
    op.drop_table("rate_limit_events", schema="admin")
    op.drop_table("rate_limit_buckets", schema="admin")
