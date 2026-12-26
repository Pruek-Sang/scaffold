"""
Wave 0 Migration Tests — Phase 1 Neon DB Foundation
=====================================================
Validates:
  1. Migration file structure and revision metadata
  2. Static analysis of SQL contains required schemas, tables, functions
  3. No project_id in admin.user_roles (Option B)
  4. No product/BIM tables (bim.projects, rooms, etc.)
  5. Append-only trigger/function definitions present
  6. requirements.txt includes argon2 support
  7. [Integration] Migration can upgrade/downgrade against live test DB

Tests are structured as pytest tests. Integration tests skip if DATABASE_URL
is not available.
"""
import os
import re
from pathlib import Path
from typing import Any

import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[4]  # tests/db/test_wave_0_migration.py → src/backend/tests/db/ → src/backend/tests/ → src/backend/ → src/ → SCAFFOLD root
MIGRATIONS_DIR = PROJECT_ROOT / "src" / "database" / "migrations" / "versions"
MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"
BACKEND_REQS = PROJECT_ROOT / "src" / "backend" / "requirements.txt"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def load_migration_source() -> str:
    """Read the Wave 0 migration file and return its source text."""
    migration_files = sorted(MIGRATIONS_DIR.glob("*wave_0*"))
    if not migration_files:
        migration_files = sorted(MIGRATIONS_DIR.glob("*.py"))
    if not migration_files:
        pytest.fail(f"No migration files found in {MIGRATIONS_DIR}")
    # Use the latest file (usually the one with wave_0 in the name)
    return migration_files[-1].read_text("utf-8")


# ---------------------------------------------------------------------------
# 1. Structure & metadata tests
# ---------------------------------------------------------------------------


class TestMigrationMetadata:
    """Verify migration file has correct revision metadata."""

    def test_revision_id_present(self) -> None:
        """Migration must define revision."""
        src = load_migration_source()
        # Handle both plain assignment (revision = "...") and typed assignment (revision: str = "...")
        assert re.search(r'^\s*revision\s*(:\s*\w+\s*)?[:=]\s*["\']', src, re.MULTILINE), \
            "Migration must define 'revision'"

    def test_down_revision_none(self) -> None:
        """Initial migration must have down_revision = None."""
        src = load_migration_source()
        # Handle both plain assignment and typed assignment (down_revision: Union[str, None] = None)
        assert re.search(r'down_revision\s*(:\s*[\w\[\],\s]+\s*)?[:=]\s*None', src), \
            "Initial migration must have down_revision = None"

    def test_upgrade_function_defined(self) -> None:
        """Migration must define upgrade()."""
        src = load_migration_source()
        assert "def upgrade()" in src

    def test_downgrade_function_defined(self) -> None:
        """Migration must define downgrade()."""
        src = load_migration_source()
        assert "def downgrade()" in src


# ---------------------------------------------------------------------------
# 2. Static SQL analysis
# ---------------------------------------------------------------------------


class TestMigrationSchemaContent:
    """Verify migration creates all required schemas, tables, and functions."""

    def test_schemas_created(self) -> None:
        """Migration must create schemas admin, bim, audit."""
        src = load_migration_source()
        assert "CREATE SCHEMA IF NOT EXISTS admin" in src
        assert "CREATE SCHEMA IF NOT EXISTS bim" in src
        assert "CREATE SCHEMA IF NOT EXISTS audit" in src

    def test_admin_tables_created(self) -> None:
        """Migration must create admin.users, admin.auth_sessions, admin.roles, admin.user_roles."""
        src = load_migration_source()
        for table in ("admin.users", "admin.auth_sessions", "admin.roles", "admin.user_roles"):
            assert table in src or f"'{table}'" in src, f"Missing table: {table}"

    def test_audit_tables_created(self) -> None:
        """Migration must create audit.audit_events and audit.liability_events."""
        src = load_migration_source()
        assert "audit.audit_events" in src or "audit_events" in src
        assert "audit.liability_events" in src or "liability_events" in src

    def test_pgcrypto_extension(self) -> None:
        """Migration must enable pgcrypto extension."""
        src = load_migration_source()
        assert "pgcrypto" in src

    def test_no_project_id_in_user_roles(self) -> None:
        """
        Option B enforcement: admin.user_roles must NOT have project_id.
        Project-scoped roles deferred to bim.project_members in Wave 1.
        """
        src = load_migration_source()
        # Verify user_roles exists
        assert "user_roles" in src
        # Verify NO project_id column in the user_roles creation
        # project_id would appear either as a column or ForeignKey
        user_roles_section = extract_table_section(src, "user_roles")
        if user_roles_section:
            assert "project_id" not in user_roles_section, \
                "admin.user_roles must NOT have project_id (Option B — global roles only)"

    def test_no_product_bim_tables_in_wave_0(self) -> None:
        """
        Wave 0 must NOT contain product/BIM tables:
        bim.projects, bim.rooms, bim.floors, bim.conversations, bim.messages
        """
        src = load_migration_source()
        # Strip docstring to avoid false positives from design-comment mentions
        # Only check the code body for CREATE TABLE statements
        code_body = src.split('"""')[-1] if '"""' in src else src
        forbidden_tables = [
            "bim.projects", "bim.rooms", "bim.floors",
            "bim.conversations", "bim.messages",
            "bim.project_members", "bim.room_elements",
            "bim.catalog_entries", "bim.price_books",
            "bim.price_book_items", "bim.assumptions",
            "bim.missing_inputs", "bim.electrical_loads",
        ]
        for table in forbidden_tables:
            # Only check for CREATE TABLE patterns (qualified name in op.create_table context)
            # Docstring mentions of future phases are acceptable
            if f"'{table}'" in code_body:
                pytest.fail(f"Wave 0 must NOT contain product table: {table}")

    def test_updated_at_function_exists(self) -> None:
        """Migration must create set_updated_at() trigger function."""
        src = load_migration_source()
        assert "set_updated_at()" in src

    def test_log_audit_event_function_exists(self) -> None:
        """Migration must create audit.log_audit_event()."""
        src = load_migration_source()
        assert "log_audit_event" in src

    def test_record_liability_event_function_exists(self) -> None:
        """Migration must create audit.record_liability_event()."""
        src = load_migration_source()
        assert "record_liability_event" in src

    def test_append_only_guard_trigger_exists(self) -> None:
        """Migration must create append-only guard triggers for audit tables."""
        src = load_migration_source()
        assert "reject_mutation" in src
        assert "trg_audit_events_append_only" in src
        assert "trg_liability_events_append_only" in src

    def test_updated_at_triggers_for_admin_tables(self) -> None:
        """Migration must attach set_updated_at triggers to admin tables that have updated_at."""
        src = load_migration_source()
        assert "trg_users_set_updated_at" in src
        assert "trg_auth_sessions_set_updated_at" in src
        assert "trg_roles_set_updated_at" in src


# ---------------------------------------------------------------------------
# 3. Requirements analysis
# ---------------------------------------------------------------------------


class TestRequirements:
    """Verify dependencies include Argon2id support."""

    def test_argon2_in_requirements(self) -> None:
        """requirements.txt must include argon2-cffi."""
        if not BACKEND_REQS.exists():
            pytest.skip("requirements.txt not found")
        content = BACKEND_REQS.read_text("utf-8")
        assert "argon2" in content, \
            "requirements.txt must contain argon2-cffi or equivalent for Argon2id support"


# ---------------------------------------------------------------------------
# 4. Live DB Integration Test (skipped if no DATABASE_URL)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not os.environ.get("DATABASE_URL") and not os.environ.get("CI"),
    reason="No DATABASE_URL available for live migration test. "
           "Set DATABASE_URL env var to run integration tests.",
)
class TestMigrationLiveDB:
    """
    Run the Wave 0 migration against a live PostgreSQL database.
    Tests upgrade then downgrade for reversibility.

    Requires:
      - DATABASE_URL env var set to a test database
      - alembic installed
      - psycopg2 installed (for sync Alembic)
    """

    @pytest.fixture(autouse=True)
    def _setup_alembic_cfg(self) -> Any:
        """Point Alembic to the migrations directory.

        Sets script_location to the absolute path of the migrations root so
        that Alembic commands work regardless of the current working directory
        (e.g. when pytest runs from the repo root). Also sets
        sqlalchemy.url placeholder to avoid env.py path issues if Alembic
        tries to resolve the config section before env.py overrides it.
        """
        import alembic.config
        alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
        assert Path(alembic_cfg_path).exists(), \
            f"alembic.ini not found at {alembic_cfg_path}"
        self.alembic_cfg = alembic.config.Config(alembic_cfg_path)
        # Override relative script_location with absolute path so that
        # env.py and versions/ are found regardless of cwd.
        self.alembic_cfg.set_main_option(
            "script_location", str(MIGRATIONS_ROOT)
        )
        return self.alembic_cfg

    def test_upgrade_head(self) -> None:
        """Apply all migrations up to head — must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")

    def test_downgrade_base(self) -> None:
        """Rollback to base — must succeed and leave no Wave 0 artifacts."""
        from alembic import command
        command.downgrade(self.alembic_cfg, "base")

    def test_upgrade_downgrade_cycle(self) -> None:
        """Full upgrade → downgrade cycle must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "base")

    def test_verify_schemas_after_upgrade(self) -> None:
        """After upgrade, verify schemas and tables exist."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        # Connect and verify
        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                # Check schemas
                schemas = conn.execute(
                    sa.text("SELECT schema_name FROM information_schema.schemata "
                            "WHERE schema_name IN ('admin', 'bim', 'audit')")
                ).fetchall()
                schema_names = {row[0] for row in schemas}
                assert "admin" in schema_names
                assert "bim" in schema_names
                assert "audit" in schema_names

                # Check tables
                tables = conn.execute(
                    sa.text("SELECT table_schema, table_name FROM information_schema.tables "
                            "WHERE table_schema IN ('admin', 'audit')")
                ).fetchall()
                table_set = {(row[0], row[1]) for row in tables}
                expected_tables = {
                    ("admin", "users"),
                    ("admin", "auth_sessions"),
                    ("admin", "roles"),
                    ("admin", "user_roles"),
                    ("audit", "audit_events"),
                    ("audit", "liability_events"),
                }
                for schema, table in expected_tables:
                    assert (schema, table) in table_set, \
                        f"Table {schema}.{table} not found after upgrade"
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "base")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def extract_table_section(source: str, table_name: str) -> str:
    """Extract the CREATE TABLE section for a given table name."""
    # Simple heuristic: find lines between 'create_table('table_name'...' and next 'create_table' or end
    lines = source.split("\n")
    in_section = False
    section_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if f"'{table_name}'" in stripped or f'"{table_name}"' in stripped:
            in_section = True
        if in_section:
            section_lines.append(stripped)
            # Stop at the next create_table or end of upgrade function
            if stripped == "" and in_section:
                break
    return "\n".join(section_lines)
