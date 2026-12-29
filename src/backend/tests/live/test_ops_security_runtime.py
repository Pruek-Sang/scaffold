"""Tests for migration 009_ops_security_runtime on the current schema head.

Live tests require DATABASE_URL to be set.
Static migration-source tests run anywhere.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect, text


PROJECT_ROOT = Path(__file__).resolve().parents[4]
MIGRATIONS_DIR = PROJECT_ROOT / "src" / "database" / "migrations" / "versions"
CURRENT_ALEMBIC_HEAD = "034_export_batch_progress"

EXPECTED_TABLES: dict[str, set[str]] = {
    "admin": {
        "allowed_origins",
        "csrf_tokens",
        "job_queue",
        "rate_limit_buckets",
        "rate_limit_events",
        "realtime_connections",
    },
    "bim": {
        "approval_requests",
        "review_tasks",
        "upload_policies",
    },
}

EXPECTED_COLUMNS: dict[tuple[str, str], set[str]] = {
    ("admin", "rate_limit_buckets"): {
        "scope",
        "subject_type",
        "key_hash",
        "window_start",
        "window_end",
        "limit_count",
        "request_count",
        "blocked_count",
        "metadata",
    },
    ("admin", "rate_limit_events"): {
        "bucket_id",
        "scope",
        "subject_type",
        "key_hash",
        "decision",
        "ip_address",
        "occurred_at",
    },
    ("admin", "allowed_origins"): {
        "origin",
        "environment",
        "is_active",
        "allow_credentials",
    },
    ("admin", "csrf_tokens"): {
        "session_id",
        "token_hash",
        "is_used",
        "expires_at",
    },
    ("admin", "realtime_connections"): {
        "session_id",
        "user_id",
        "project_id",
        "connection_type",
        "channel",
        "connection_token_hash",
        "is_active",
    },
    ("admin", "job_queue"): {
        "job_type",
        "queue_name",
        "project_id",
        "status",
        "priority",
        "payload",
        "attempts",
        "max_attempts",
        "run_after",
    },
    ("bim", "upload_policies"): {
        "policy_name",
        "scope",
        "max_file_size_bytes",
        "allowed_mime_types",
        "allowed_extensions",
        "requires_virus_scan",
    },
    ("bim", "review_tasks"): {
        "project_id",
        "task_type",
        "status",
        "priority",
        "title",
        "assigned_role",
        "assigned_to",
        "metadata",
    },
    ("bim", "approval_requests"): {
        "project_id",
        "review_task_id",
        "approval_type",
        "status",
        "entity_type",
        "request_payload",
    },
}


def migration_source() -> str:
    migration_path = MIGRATIONS_DIR / "009_ops_security_runtime.py"
    assert migration_path.exists(), "009 migration file is missing"
    return migration_path.read_text(encoding="utf-8")


def sync_database_url() -> str | None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        return None
    # Name the installed driver. SQLAlchemy may default to another one for plain postgresql://.
    return sa.make_url(url).set(drivername="postgresql+psycopg2").render_as_string(hide_password=False)


class TestOpsSecurityMigrationSource:
    def test_revision_chain(self) -> None:
        src = migration_source()
        assert 'revision: str = "009_ops_security_runtime"' in src
        assert 'down_revision: Union[str, None] = "008_auth_totp_fields"' in src

    @pytest.mark.parametrize(
        ("schema", "table"),
        [(schema, table) for schema, tables in EXPECTED_TABLES.items() for table in sorted(tables)],
    )
    def test_expected_tables_declared(self, schema: str, table: str) -> None:
        src = migration_source()
        assert f'"{table}"' in src
        assert f'schema="{schema}"' in src

    def test_runtime_concepts_declared(self) -> None:
        src = migration_source()
        for term in [
            "rate_limit_buckets",
            "rate_limit_events",
            "allowed_origins",
            "csrf_tokens",
            "realtime_connections",
            "job_queue",
            "upload_policies",
            "review_tasks",
            "approval_requests",
        ]:
            assert term in src

    def test_has_downgrade(self) -> None:
        src = migration_source()
        assert "def downgrade() -> None:" in src
        for schema, tables in EXPECTED_TABLES.items():
            for table in tables:
                assert f'op.drop_table("{table}", schema="{schema}")' in src


@pytest.mark.live
@pytest.mark.skipif(not sync_database_url(), reason="DATABASE_URL is not set")
class TestOpsSecurityLiveDatabase:
    @pytest.fixture(scope="class")
    def engine(self) -> sa.Engine:
        engine = create_engine(sync_database_url(), poolclass=sa.pool.NullPool)
        try:
            yield engine
        finally:
            engine.dispose()

    def test_alembic_head_is_current(self, engine: sa.Engine) -> None:
        with engine.connect() as conn:
            version = conn.execute(text("select version_num from public.alembic_version")).scalar_one()
        assert version == CURRENT_ALEMBIC_HEAD

    @pytest.mark.parametrize(
        ("schema", "table"),
        [(schema, table) for schema, tables in EXPECTED_TABLES.items() for table in sorted(tables)],
    )
    def test_live_tables_exist(self, engine: sa.Engine, schema: str, table: str) -> None:
        inspector = inspect(engine)
        assert table in inspector.get_table_names(schema=schema)

    @pytest.mark.parametrize(
        ("schema", "table", "expected_columns"),
        [
            (schema, table, columns)
            for (schema, table), columns in sorted(EXPECTED_COLUMNS.items())
        ],
    )
    def test_live_columns_exist(
        self,
        engine: sa.Engine,
        schema: str,
        table: str,
        expected_columns: set[str],
    ) -> None:
        inspector = inspect(engine)
        columns = {column["name"] for column in inspector.get_columns(table, schema=schema)}
        assert expected_columns <= columns

    def test_live_key_indexes_exist(self, engine: sa.Engine) -> None:
        inspector = inspect(engine)
        expected_indexes = {
            ("admin", "rate_limit_buckets", "ix_admin_rate_limit_buckets_lookup"),
            ("admin", "rate_limit_events", "ix_admin_rate_limit_events_key_hash"),
            ("admin", "job_queue", "ix_admin_job_queue_claim"),
            ("admin", "realtime_connections", "ix_admin_realtime_connections_project_channel"),
            ("bim", "review_tasks", "ix_bim_review_tasks_project_status_priority"),
            ("bim", "approval_requests", "ix_bim_approval_requests_project_status"),
        }
        for schema, table, index_name in expected_indexes:
            indexes = {index["name"] for index in inspector.get_indexes(table, schema=schema)}
            assert index_name in indexes

    def test_smoke_insert_all_runtime_tables(self, engine: sa.Engine) -> None:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                user_id = conn.execute(
                    text(
                        """
                        insert into admin.users (
                          email, password_hash, display_name
                        )
                        values (
                          'pytest-' || gen_random_uuid()::text || '@scaffold.dev',
                          'pytest-password-hash',
                          'Pytest Runtime User'
                        )
                        returning id
                        """
                    )
                ).scalar_one()

                session_id = conn.execute(
                    text(
                        """
                        insert into admin.auth_sessions (
                          user_id, refresh_token_hash, expires_at
                        )
                        values (
                          :user_id,
                          'pytest-refresh-token-hash',
                          now() + interval '1 day'
                        )
                        returning id
                        """
                    ),
                    {"user_id": user_id},
                ).scalar_one()

                project_id = conn.execute(
                    text(
                        """
                        insert into bim.projects (
                          owner_id, code, name
                        )
                        values (
                          :user_id,
                          'PYTEST-' || substr(gen_random_uuid()::text, 1, 8),
                          'Pytest Runtime Project'
                        )
                        returning id
                        """
                    ),
                    {"user_id": user_id},
                ).scalar_one()

                bucket_id = conn.execute(
                    text(
                        """
                        insert into admin.rate_limit_buckets (
                          scope, subject_type, key_hash, window_start, window_end, limit_count
                        )
                        values (
                          'pytest', 'ip', 'pytest-key-hash', now(), now() + interval '1 minute', 60
                        )
                        returning id
                        """
                    )
                ).scalar_one()
                assert bucket_id is not None

                event_id = conn.execute(
                    text(
                        """
                        insert into admin.rate_limit_events (
                          bucket_id, scope, subject_type, key_hash, decision
                        )
                        values (
                          :bucket_id, 'pytest', 'ip', 'pytest-key-hash', 'allowed'
                        )
                        returning id
                        """
                    ),
                    {"bucket_id": bucket_id},
                ).scalar_one()
                assert event_id is not None

                origin_id = conn.execute(
                    text(
                        """
                        insert into admin.allowed_origins (origin, environment)
                        values ('http://127.0.0.1:3999', 'pytest')
                        returning id
                        """
                    )
                ).scalar_one()
                assert origin_id is not None

                csrf_id = conn.execute(
                    text(
                        """
                        insert into admin.csrf_tokens (session_id, token_hash, expires_at)
                        values (:session_id, 'pytest-csrf-hash', now() + interval '5 minutes')
                        returning id
                        """
                    ),
                    {"session_id": session_id},
                ).scalar_one()
                assert csrf_id is not None

                realtime_id = conn.execute(
                    text(
                        """
                        insert into admin.realtime_connections (
                          session_id, project_id, connection_type, channel, connection_token_hash
                        )
                        values (
                          :session_id, :project_id, 'websocket', 'project:pytest', 'pytest-realtime-hash'
                        )
                        returning id
                        """
                    ),
                    {"session_id": session_id, "project_id": project_id},
                ).scalar_one()
                assert realtime_id is not None

                job_id = conn.execute(
                    text(
                        """
                        insert into admin.job_queue (job_type, queue_name, project_id, payload)
                        values ('export_pdf', 'pytest', :project_id, '{"source":"pytest"}'::jsonb)
                        returning id
                        """
                    ),
                    {"project_id": project_id},
                ).scalar_one()
                assert job_id is not None

                upload_policy_id = conn.execute(
                    text(
                        """
                        insert into bim.upload_policies (
                          policy_name,
                          scope,
                          max_file_size_bytes,
                          allowed_mime_types,
                          allowed_extensions
                        )
                        values (
                          'pytest_smoke_policy',
                          'pytest',
                          1024,
                          '["application/pdf"]'::jsonb,
                          '[".pdf"]'::jsonb
                        )
                        returning id
                        """
                    )
                ).scalar_one()
                assert upload_policy_id is not None

                review_task_id = conn.execute(
                    text(
                        """
                        insert into bim.review_tasks (
                          project_id, task_type, priority, title
                        )
                        values (
                          :project_id, 'engineering_review', 'normal', 'Pytest smoke review'
                        )
                        returning id
                        """
                    ),
                    {"project_id": project_id},
                ).scalar_one()
                assert review_task_id is not None

                approval_id = conn.execute(
                    text(
                        """
                        insert into bim.approval_requests (
                          project_id, review_task_id, approval_type, entity_type, request_payload
                        )
                        values (
                          :project_id,
                          :review_task_id,
                          'owner_approval',
                          'review_task',
                          '{"source":"pytest"}'::jsonb
                        )
                        returning id
                        """
                    ),
                    {"project_id": project_id, "review_task_id": review_task_id},
                ).scalar_one()
                assert approval_id is not None
            finally:
                transaction.rollback()

    def test_smoke_unique_origin_constraint(self, engine: sa.Engine) -> None:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                conn.execute(
                    text(
                        """
                        insert into admin.allowed_origins (origin, environment)
                        values ('http://127.0.0.1:4888', 'pytest')
                        """
                    )
                )
                with pytest.raises(sa.exc.IntegrityError):
                    conn.execute(
                        text(
                            """
                            insert into admin.allowed_origins (origin, environment)
                            values ('http://127.0.0.1:4888', 'pytest')
                            """
                        )
                    )
            finally:
                transaction.rollback()

    def test_smoke_upload_policy_positive_limit_constraint(self, engine: sa.Engine) -> None:
        with engine.connect() as conn:
            transaction = conn.begin()
            try:
                with pytest.raises(sa.exc.IntegrityError):
                    conn.execute(
                        text(
                            """
                            insert into bim.upload_policies (
                              policy_name,
                              scope,
                              max_file_size_bytes,
                              allowed_mime_types,
                              allowed_extensions
                            )
                            values (
                              'pytest_bad_policy',
                              'pytest',
                              0,
                              '[]'::jsonb,
                              '[]'::jsonb
                            )
                            """
                        )
                    )
            finally:
                transaction.rollback()

    def test_smoke_insert_upload_policy_upsert(self, engine: sa.Engine) -> None:
        with engine.begin() as conn:
            inserted_id = conn.execute(
                text(
                    """
                    insert into bim.upload_policies (
                      policy_name,
                      scope,
                      max_file_size_bytes,
                      allowed_mime_types,
                      allowed_extensions
                    )
                    values (
                      'pytest_smoke_policy',
                      'pytest',
                      1024,
                      '["application/pdf"]'::jsonb,
                      '[".pdf"]'::jsonb
                    )
                    on conflict (policy_name, scope)
                    do update set max_file_size_bytes = excluded.max_file_size_bytes
                    returning id
                    """
                )
            ).scalar_one()
            assert inserted_id is not None
            conn.execute(
                text(
                    """
                    delete from bim.upload_policies
                    where policy_name = 'pytest_smoke_policy'
                      and scope = 'pytest'
                    """
                )
            )
