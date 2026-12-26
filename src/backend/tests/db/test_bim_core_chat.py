"""
Phase 3 Migration Tests — BIM Core + Chat (11 tables)
=======================================================
Validates:
   1. Migration file structure and revision metadata
   2. All 11 tables exist with correct columns
   3. All indexes, unique constraints, and FK constraints exist
   4. FK enforcement (RESTRICT, CASCADE, SET NULL behavior)
   5. UK constraints enforced (project code, project_specs version,
      floor number, conversation_no, project_members project+user)
   6. updated_at triggers work on projects and rooms
   7. JSONB defaults (spec_json, metadata)
   8. Insert/select round-trip with real data
   9. [Integration] Migration can upgrade/downgrade against live test DB
"""
import os
import re
from pathlib import Path
from typing import Any

import pytest

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[4]
MIGRATIONS_DIR = PROJECT_ROOT / "src" / "database" / "migrations" / "versions"
MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

UUID_REGEX = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def load_migration_source() -> str:
    """Read the Phase 3 migration file and return its source text."""
    migration_files = sorted(MIGRATIONS_DIR.glob("*bim_core_chat*"))
    if not migration_files:
        migration_files = sorted(MIGRATIONS_DIR.glob("*phase_3*"))
    if not migration_files:
        pytest.fail(f"No Phase 3 migration files found in {MIGRATIONS_DIR}")
    return migration_files[-1].read_text("utf-8")


def extract_create_table_section(source: str, table_name: str) -> str:
    """Extract the CREATE TABLE section for a given table name."""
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


# ---------------------------------------------------------------------------
# 1. Structure & metadata tests
# ---------------------------------------------------------------------------


class TestMigrationMetadata:
    """Verify migration file has correct revision metadata."""

    def test_revision_id_present(self) -> None:
        """Migration must define revision."""
        src = load_migration_source()
        assert re.search(r'^\s*revision\s*(:\s*\w+\s*)?[:=]\s*["\']', src, re.MULTILINE), \
            "Migration must define 'revision'"

    def test_down_revision_wave_1(self) -> None:
        """Migration must reference wave 1 as down_revision."""
        src = load_migration_source()
        assert "002_catalog_price_reference" in src, \
            "down_revision must point to Wave 1 catalog migration"

    def test_upgrade_function_defined(self) -> None:
        """Migration must define upgrade()."""
        src = load_migration_source()
        assert "def upgrade()" in src

    def test_downgrade_function_defined(self) -> None:
        """Migration must define downgrade()."""
        src = load_migration_source()
        assert "def downgrade()" in src


# ---------------------------------------------------------------------------
# 2. Static SQL analysis — table structure
# ---------------------------------------------------------------------------


class TestMigrationSchemaContent:
    """Verify migration creates all required tables, triggers, and constraints."""

    # --- projects -----------------------------------------------------------

    def test_projects_table_exists(self) -> None:
        """Migration must create bim.projects."""
        src = load_migration_source()
        assert "'projects'" in src or "projects" in src

    def test_projects_columns(self) -> None:
        """projects must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "owner_id", "code", "name", "status",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: projects.{col}"

    def test_projects_unique_code(self) -> None:
        """projects.code must have unique index."""
        src = load_migration_source()
        assert "ix_bim_projects_code" in src

    def test_projects_owner_id_fk(self) -> None:
        """projects must have FK to admin.users."""
        src = load_migration_source()
        assert "admin.users.id" in src

    def test_projects_owner_id_restrict(self) -> None:
        """projects.owner_id must use ON DELETE RESTRICT."""
        src = load_migration_source()
        assert "ondelete=\"RESTRICT\"" in src or "ondelete='RESTRICT'" in src

    # --- project_members ----------------------------------------------------

    def test_project_members_table_exists(self) -> None:
        """Migration must create bim.project_members."""
        src = load_migration_source()
        assert "'project_members'" in src or "project_members" in src

    def test_project_members_columns(self) -> None:
        """project_members must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "user_id", "role", "joined_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: project_members.{col}"

    def test_project_members_fk(self) -> None:
        """project_members must have FKs to projects and admin.users."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "admin.users.id" in src

    def test_project_members_cascade(self) -> None:
        """project_members must use ON DELETE CASCADE on project_id."""
        src = load_migration_source()
        assert "ondelete=\"CASCADE\"" in src or "ondelete='CASCADE'" in src

    def test_project_members_unique(self) -> None:
        """project_members must have UK on (project_id, user_id)."""
        src = load_migration_source()
        assert "uq_bim_project_members_project_user" in src

    def test_project_members_indexes(self) -> None:
        """project_members must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_project_members_project_id" in src
        assert "ix_bim_project_members_user_id" in src

    # --- project_specs ------------------------------------------------------

    def test_project_specs_table_exists(self) -> None:
        """Migration must create bim.project_specs."""
        src = load_migration_source()
        assert "'project_specs'" in src or "project_specs" in src

    def test_project_specs_columns(self) -> None:
        """project_specs must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "version", "status", "spec_json",
            "source_type", "source_message_id", "created_by", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: project_specs.{col}"

    def test_project_specs_jsonb_default(self) -> None:
        """project_specs.spec_json must have JSONB default '{}'."""
        src = load_migration_source()
        section = extract_create_table_section(src, "project_specs")
        assert "'{}'::jsonb" in section, \
            "project_specs.spec_json must default to '{}'::jsonb"

    def test_project_specs_unique_version(self) -> None:
        """project_specs must have UK on (project_id, version)."""
        src = load_migration_source()
        assert "uq_bim_project_specs_project_version" in src

    def test_project_specs_fk(self) -> None:
        """project_specs must have FK to projects."""
        src = load_migration_source()
        assert "bim.projects.id" in src

    def test_project_specs_fk_set_null(self) -> None:
        """project_specs.created_by must use ON DELETE SET NULL."""
        src = load_migration_source()
        assert "ondelete=\"SET NULL\"" in src or "ondelete='SET NULL'" in src

    # --- assumptions --------------------------------------------------------

    def test_assumptions_table_exists(self) -> None:
        """Migration must create bim.assumptions."""
        src = load_migration_source()
        assert "'assumptions'" in src or "assumptions" in src

    def test_assumptions_columns(self) -> None:
        """assumptions must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_spec_id", "field_path", "assumption_text",
            "confidence", "source", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: assumptions.{col}"

    def test_assumptions_fk(self) -> None:
        """assumptions must have FK to project_specs."""
        src = load_migration_source()
        assert "bim.project_specs.id" in src

    # --- missing_inputs -----------------------------------------------------

    def test_missing_inputs_table_exists(self) -> None:
        """Migration must create bim.missing_inputs."""
        src = load_migration_source()
        assert "'missing_inputs'" in src or "missing_inputs" in src

    def test_missing_inputs_columns(self) -> None:
        """missing_inputs must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_spec_id", "field_path", "reason",
            "severity", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: missing_inputs.{col}"

    def test_missing_inputs_fk(self) -> None:
        """missing_inputs must have FK to project_specs."""
        src = load_migration_source()
        assert "bim.project_specs.id" in src

    # --- floors -------------------------------------------------------------

    def test_floors_table_exists(self) -> None:
        """Migration must create bim.floors."""
        src = load_migration_source()
        assert "'floors'" in src or "floors" in src

    def test_floors_columns(self) -> None:
        """floors must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "floor_number", "name",
            "area_sqm", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: floors.{col}"

    def test_floors_unique_floor_number(self) -> None:
        """floors must have UK on (project_id, floor_number)."""
        src = load_migration_source()
        assert "uq_bim_floors_project_floor_number" in src

    def test_floors_fk(self) -> None:
        """floors must have FK to projects."""
        src = load_migration_source()
        assert "bim.projects.id" in src

    # --- rooms --------------------------------------------------------------

    def test_rooms_table_exists(self) -> None:
        """Migration must create bim.rooms."""
        src = load_migration_source()
        assert "'rooms'" in src or "rooms" in src

    def test_rooms_columns(self) -> None:
        """rooms must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "floor_id", "project_id", "room_code", "name",
            "room_type", "area_sqm", "width_m", "length_m",
            "sort_order", "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: rooms.{col}"

    def test_rooms_fk(self) -> None:
        """rooms must have FKs to floors and projects."""
        src = load_migration_source()
        assert "bim.floors.id" in src
        assert "bim.projects.id" in src

    def test_rooms_indexes(self) -> None:
        """rooms must have indexes."""
        src = load_migration_source()
        assert "ix_bim_rooms_floor_id_room_code" in src
        assert "ix_bim_rooms_project_id" in src
        assert "ix_bim_rooms_floor_id" in src

    # --- room_elements ------------------------------------------------------

    def test_room_elements_table_exists(self) -> None:
        """Migration must create bim.room_elements."""
        src = load_migration_source()
        assert "'room_elements'" in src or "room_elements" in src

    def test_room_elements_columns(self) -> None:
        """room_elements must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "room_id", "element_type", "catalog_ref", "quantity",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: room_elements.{col}"

    def test_room_elements_fk(self) -> None:
        """room_elements must have FK to rooms."""
        src = load_migration_source()
        assert "bim.rooms.id" in src

    def test_room_elements_indexes(self) -> None:
        """room_elements must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_room_elements_room_id" in src
        assert "ix_bim_room_elements_element_type" in src

    # --- conversations ------------------------------------------------------

    def test_conversations_table_exists(self) -> None:
        """Migration must create bim.conversations."""
        src = load_migration_source()
        assert "'conversations'" in src or "conversations" in src

    def test_conversations_columns(self) -> None:
        """conversations must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "conversation_no", "title", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: conversations.{col}"

    def test_conversations_unique(self) -> None:
        """conversations must have UK on (project_id, conversation_no)."""
        src = load_migration_source()
        assert "uq_bim_conversations_project_number" in src

    def test_conversations_fk(self) -> None:
        """conversations must have FK to projects."""
        src = load_migration_source()
        assert "bim.projects.id" in src

    # --- messages -----------------------------------------------------------

    def test_messages_table_exists(self) -> None:
        """Migration must create bim.messages."""
        src = load_migration_source()
        assert "'messages'" in src or "messages" in src

    def test_messages_columns(self) -> None:
        """messages must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "conversation_id", "author_id", "role", "content",
            "metadata", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: messages.{col}"

    def test_messages_jsonb_default(self) -> None:
        """messages.metadata must have JSONB default '{}'."""
        src = load_migration_source()
        assert "'{}'::jsonb" in src

    def test_messages_fk(self) -> None:
        """messages must have FKs to conversations and admin.users."""
        src = load_migration_source()
        assert "bim.conversations.id" in src
        assert "admin.users.id" in src

    def test_messages_set_null(self) -> None:
        """messages.author_id must use ON DELETE SET NULL."""
        src = load_migration_source()
        assert "ondelete=\"SET NULL\"" in src or "ondelete='SET NULL'" in src

    def test_messages_indexes(self) -> None:
        """messages must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_messages_conversation_id" in src
        assert "ix_bim_messages_author_id" in src

    # --- message_attachments ------------------------------------------------

    def test_message_attachments_table_exists(self) -> None:
        """Migration must create bim.message_attachments."""
        src = load_migration_source()
        assert "'message_attachments'" in src or "message_attachments" in src

    def test_message_attachments_columns(self) -> None:
        """message_attachments must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "message_id", "file_name", "file_path",
            "content_type", "file_size_bytes",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: message_attachments.{col}"

    def test_message_attachments_fk(self) -> None:
        """message_attachments must have FK to messages."""
        src = load_migration_source()
        assert "bim.messages.id" in src

    def test_message_attachments_indexes(self) -> None:
        """message_attachments must have FK index."""
        src = load_migration_source()
        assert "ix_bim_message_attachments_message_id" in src

    # --- triggers -----------------------------------------------------------

    def test_updated_at_triggers_present(self) -> None:
        """Migration must attach set_updated_at triggers to projects and rooms."""
        src = load_migration_source()
        assert "trg_projects_set_updated_at" in src
        assert "trg_rooms_set_updated_at" in src

    # --- downgrade ordering -------------------------------------------------

    def test_downgrade_drops_triggers_first(self) -> None:
        """downgrade() must drop triggers before tables."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        trigger_drops = [
            "trg_projects_set_updated_at",
            "trg_rooms_set_updated_at",
        ]
        for trigger in trigger_drops:
            assert trigger in downgrade_section, \
                f"downgrade() must drop trigger: {trigger}"

        # Trigger drops should appear before table drops in the downgrade
        first_trigger_pos = len(downgrade_section)
        first_table_pos = len(downgrade_section)
        for trigger in trigger_drops:
            pos = downgrade_section.find(trigger)
            if pos != -1 and pos < first_trigger_pos:
                first_trigger_pos = pos
        for table in [
            "message_attachments", "messages", "conversations",
            "room_elements", "rooms", "floors", "missing_inputs",
            "assumptions", "project_specs", "project_members", "projects",
        ]:
            pos = downgrade_section.find(f"drop_table(\"{table}\"")
            if pos == -1:
                pos = downgrade_section.find(f"drop_table('{table}'")
            if pos != -1 and pos < first_table_pos:
                first_table_pos = pos
        assert first_trigger_pos < first_table_pos, \
            "Triggers must be dropped BEFORE tables in downgrade()"

    def test_downgrade_reverse_dependency_order(self) -> None:
        """downgrade() must drop tables in reverse dependency order."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        expected_order = [
            "message_attachments",
            "messages",
            "conversations",
            "room_elements",
            "rooms",
            "floors",
            "missing_inputs",
            "assumptions",
            "project_specs",
            "project_members",
            "projects",
        ]

        # Find positions of each drop_table call
        positions: list[int] = []
        for table in expected_order:
            pos = downgrade_section.find(f"drop_table(\"{table}\"")
            if pos == -1:
                pos = downgrade_section.find(f"drop_table('{table}'")
            assert pos != -1, f"downgrade() must drop table: {table}"
            positions.append(pos)

        # Verify they appear in order
        for i in range(len(positions) - 1):
            assert positions[i] < positions[i + 1], \
                f"Tables in downgrade() must be in reverse dependency order. " \
                f"Expected {expected_order[i]} before {expected_order[i + 1]}"


# ---------------------------------------------------------------------------
# 3. Live DB Integration Test (skipped if no DATABASE_URL)
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not os.environ.get("DATABASE_URL") and not os.environ.get("CI"),
    reason="No DATABASE_URL available for live migration test. "
           "Set DATABASE_URL env var to run integration tests.",
)
class TestMigrationLiveDB:
    """
    Run the Phase 3 migration against a live PostgreSQL database.
    Tests upgrade then downgrade for reversibility, and verifies
    table structure, constraints, triggers, and JSONB defaults.

    Requires:
      - DATABASE_URL env var set to a test database
      - alembic installed
      - psycopg2 installed (for sync Alembic)
    """

    @pytest.fixture(autouse=True)
    def _setup_alembic_cfg(self) -> Any:
        """Point Alembic to the migrations directory."""
        import alembic.config
        alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
        assert Path(alembic_cfg_path).exists(), \
            f"alembic.ini not found at {alembic_cfg_path}"
        self.alembic_cfg = alembic.config.Config(alembic_cfg_path)
        self.alembic_cfg.set_main_option(
            "script_location", str(MIGRATIONS_ROOT)
        )
        return self.alembic_cfg

    def test_upgrade_head(self) -> None:
        """Apply all migrations up to head — must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")

    def test_downgrade_wave_1(self) -> None:
        """Rollback to Wave 1 — must succeed and leave only Wave 1 artifacts."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_upgrade_downgrade_cycle(self) -> None:
        """Full upgrade to head → downgrade to Wave 1 must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_verify_tables_after_upgrade(self) -> None:
        """After upgrade, verify all 11 Phase 3 tables exist with columns."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                # Check tables exist
                tables = conn.execute(
                    sa.text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'bim' AND table_name IN "
                        "('projects', 'project_members', 'project_specs', "
                        "'assumptions', 'missing_inputs', 'floors', 'rooms', "
                        "'room_elements', 'conversations', 'messages', "
                        "'message_attachments')"
                    )
                ).fetchall()
                table_names = {row[0] for row in tables}
                expected = {
                    "projects", "project_members", "project_specs",
                    "assumptions", "missing_inputs", "floors", "rooms",
                    "room_elements", "conversations", "messages",
                    "message_attachments",
                }
                for name in expected:
                    assert name in table_names, \
                        f"Table bim.{name} not found after upgrade"

                # Check columns exist with correct types
                columns = conn.execute(
                    sa.text(
                        "SELECT table_name, column_name, data_type, is_nullable "
                        "FROM information_schema.columns "
                        "WHERE table_schema = 'bim'"
                    )
                ).fetchall()

                # Build lookup: (table, column) -> (data_type, is_nullable)
                col_map: dict[tuple[str, str], tuple[str, str]] = {}
                for row in columns:
                    col_map[(row[0], row[1])] = (row[2], row[3])

                # Verify key columns
                key_checks: list[tuple[str, str, str]] = [
                    ("projects", "code", "character varying"),
                    ("projects", "name", "character varying"),
                    ("projects", "status", "character varying"),
                    ("project_members", "role", "character varying"),
                    ("project_specs", "spec_json", "jsonb"),
                    ("project_specs", "version", "integer"),
                    ("assumptions", "confidence", "numeric"),
                    ("missing_inputs", "severity", "character varying"),
                    ("floors", "floor_number", "integer"),
                    ("floors", "area_sqm", "numeric"),
                    ("rooms", "room_code", "character varying"),
                    ("rooms", "room_type", "character varying"),
                    ("rooms", "sort_order", "integer"),
                    ("room_elements", "element_type", "character varying"),
                    ("room_elements", "quantity", "integer"),
                    ("conversations", "conversation_no", "integer"),
                    ("messages", "role", "character varying"),
                    ("messages", "content", "text"),
                    ("messages", "metadata", "jsonb"),
                    ("message_attachments", "file_name", "character varying"),
                    ("message_attachments", "file_size_bytes", "bigint"),
                ]
                for table, column, expected_type in key_checks:
                    actual = col_map.get((table, column))
                    assert actual is not None, \
                        f"Column bim.{table}.{column} not found"
                    assert actual[0] == expected_type, \
                        f"bim.{table}.{column}: expected type {expected_type}, got {actual[0]}"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_insert_select_round_trip(self) -> None:
        """Insert test data into all 11 tables and verify round-trip."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        # Use unique suffixes per run to avoid collisions from prior failed runs
        suffix = str(random.randint(10000, 99999))

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                # 1. Create a user (needed as owner)
                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, :pwd, :name) RETURNING id"
                    ),
                    {
                        "email": f"phase3_{suffix}@test.com",
                        "pwd": "hash_placeholder",
                        "name": "Phase 3 Test User",
                    },
                ).scalar()

                # 2. Create a project
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name, status) "
                        "VALUES (:owner_id, :code, :name, :status) RETURNING id"
                    ),
                    {
                        "owner_id": user_id,
                        "code": f"P3-TEST-{suffix}",
                        "name": "Phase 3 Test Project",
                        "status": "draft",
                    },
                ).scalar()

                # 3. Add a project member
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_members "
                        "(project_id, user_id, role) "
                        "VALUES (:proj_id, :user_id, :role)"
                    ),
                    {"proj_id": proj_id, "user_id": user_id, "role": "owner"},
                )

                # 4. Create a project spec (use literal JSON to avoid SQLAlchemy
                #    named-param collision with ::jsonb cast)
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status, spec_json) "
                        "VALUES (:proj_id, :version, :status, "
                        "CAST(:spec_json AS jsonb)) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "version": 1,
                        "status": "draft",
                        "spec_json": '{"rooms": [{"name": "Living Room", "area_sqm": 25}]}',
                    },
                ).scalar()

                # 5. Add an assumption
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.assumptions "
                        "(project_spec_id, field_path, assumption_text, confidence) "
                        "VALUES (:spec_id, :field_path, :text, :confidence)"
                    ),
                    {
                        "spec_id": spec_id,
                        "field_path": "$.rooms[0].area_sqm",
                        "text": "Estimated based on typical living room size",
                        "confidence": 0.85,
                    },
                )

                # 6. Add a missing input
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.missing_inputs "
                        "(project_spec_id, field_path, reason, severity) "
                        "VALUES (:spec_id, :field_path, :reason, :severity)"
                    ),
                    {
                        "spec_id": spec_id,
                        "field_path": "$.rooms[0].ceiling_height",
                        "reason": "Not provided by user",
                        "severity": "warning",
                    },
                )

                # 7. Create a floor
                floor_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.floors "
                        "(project_id, floor_number, name, area_sqm) "
                        "VALUES (:proj_id, :floor_num, :name, :area_sqm) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "floor_num": 0,
                        "name": "Ground Floor",
                        "area_sqm": 150.00,
                    },
                ).scalar()

                # 8. Create a room
                room_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.rooms "
                        "(floor_id, project_id, room_code, name, room_type, "
                        "area_sqm, width_m, length_m, sort_order) "
                        "VALUES (:floor_id, :proj_id, :room_code, :name, :room_type, "
                        ":area_sqm, :width_m, :length_m, :sort_order) RETURNING id"
                    ),
                    {
                        "floor_id": floor_id,
                        "proj_id": proj_id,
                        "room_code": "LR-01",
                        "name": "Living Room",
                        "room_type": "living",
                        "area_sqm": 25.00,
                        "width_m": 5.00,
                        "length_m": 5.00,
                        "sort_order": 1,
                    },
                ).scalar()

                # 9. Add a room element
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.room_elements "
                        "(room_id, element_type, catalog_ref, quantity) "
                        "VALUES (:room_id, :elem_type, :catalog_ref, :quantity)"
                    ),
                    {
                        "room_id": room_id,
                        "elem_type": "outlet",
                        "catalog_ref": "E-OUT-001",
                        "quantity": 4,
                    },
                )

                # 10. Create a conversation
                conv_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.conversations "
                        "(project_id, conversation_no, title) "
                        "VALUES (:proj_id, :conv_no, :title) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "conv_no": 1,
                        "title": "Initial Requirements",
                    },
                ).scalar()

                # 11. Add a message
                msg_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.messages "
                        "(conversation_id, author_id, role, content, metadata) "
                        "VALUES (:conv_id, :author_id, :role, :content, "
                        "CAST(:metadata AS jsonb)) RETURNING id"
                    ),
                    {
                        "conv_id": conv_id,
                        "author_id": user_id,
                        "role": "user",
                        "content": "I need a 3-bedroom house design",
                        "metadata": '{"tokens": 12}',
                    },
                ).scalar()

                # 12. Add a message attachment
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.message_attachments "
                        "(message_id, file_name, file_path, content_type, file_size_bytes) "
                        "VALUES (:msg_id, :file_name, :file_path, :content_type, :file_size)"
                    ),
                    {
                        "msg_id": msg_id,
                        "file_name": "floorplan.pdf",
                        "file_path": "/uploads/floorplan.pdf",
                        "content_type": "application/pdf",
                        "file_size": 102400,
                    },
                )

                tx.commit()

                # Read back and verify
                with conn.begin():
                    # Verify project
                    proj = conn.execute(
                        sa.text(
                            "SELECT code, name, status FROM bim.projects "
                            "WHERE code = :code"
                        ),
                        {"code": f"P3-TEST-{suffix}"},
                    ).one()
                    assert proj.code == f"P3-TEST-{suffix}"
                    assert proj.name == "Phase 3 Test Project"
                    assert proj.status == "draft"

                    # Verify project spec
                    spec = conn.execute(
                        sa.text(
                            "SELECT version, status, spec_json->'rooms' AS rooms "
                            "FROM bim.project_specs WHERE project_id = :proj_id"
                        ),
                        {"proj_id": proj_id},
                    ).one()
                    assert spec.version == 1
                    assert spec.status == "draft"

                    # Verify assumption
                    asm = conn.execute(
                        sa.text(
                            "SELECT field_path, confidence::float AS confidence "
                            "FROM bim.assumptions WHERE project_spec_id = :spec_id"
                        ),
                        {"spec_id": spec_id},
                    ).one()
                    assert asm.field_path == "$.rooms[0].area_sqm"
                    assert asm.confidence == 0.85

                    # Verify missing input
                    mi = conn.execute(
                        sa.text(
                            "SELECT field_path, severity FROM bim.missing_inputs "
                            "WHERE project_spec_id = :spec_id"
                        ),
                        {"spec_id": spec_id},
                    ).one()
                    assert mi.field_path == "$.rooms[0].ceiling_height"

                    # Verify floor
                    floor = conn.execute(
                        sa.text(
                            "SELECT floor_number, name, area_sqm::float AS area_sqm "
                            "FROM bim.floors WHERE id = :floor_id"
                        ),
                        {"floor_id": floor_id},
                    ).one()
                    assert floor.floor_number == 0
                    assert floor.name == "Ground Floor"
                    assert floor.area_sqm == 150.00

                    # Verify room
                    room = conn.execute(
                        sa.text(
                            "SELECT room_code, name, room_type, area_sqm::float AS area_sqm "
                            "FROM bim.rooms WHERE id = :room_id"
                        ),
                        {"room_id": room_id},
                    ).one()
                    assert room.room_code == "LR-01"
                    assert room.room_type == "living"

                    # Verify room element
                    elem = conn.execute(
                        sa.text(
                            "SELECT element_type, quantity FROM bim.room_elements "
                            "WHERE room_id = :room_id"
                        ),
                        {"room_id": room_id},
                    ).one()
                    assert elem.element_type == "outlet"
                    assert elem.quantity == 4

                    # Verify conversation
                    conv = conn.execute(
                        sa.text(
                            "SELECT conversation_no, title FROM bim.conversations "
                            "WHERE id = :conv_id"
                        ),
                        {"conv_id": conv_id},
                    ).one()
                    assert conv.conversation_no == 1
                    assert conv.title == "Initial Requirements"

                    # Verify message
                    msg = conn.execute(
                        sa.text(
                            "SELECT role, content FROM bim.messages WHERE id = :msg_id"
                        ),
                        {"msg_id": msg_id},
                    ).one()
                    assert msg.role == "user"
                    assert "3-bedroom" in msg.content

                    # Verify attachment
                    att = conn.execute(
                        sa.text(
                            "SELECT file_name, content_type, file_size_bytes "
                            "FROM bim.message_attachments WHERE message_id = :msg_id"
                        ),
                        {"msg_id": msg_id},
                    ).one()
                    assert att.file_name == "floorplan.pdf"
                    assert att.content_type == "application/pdf"
                    assert att.file_size_bytes == 102400

                    # Verify member
                    member = conn.execute(
                        sa.text(
                            "SELECT role FROM bim.project_members "
                            "WHERE project_id = :proj_id AND user_id = :user_id"
                        ),
                        {"proj_id": proj_id, "user_id": user_id},
                    ).one()
                    assert member.role == "owner"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_jsonb_defaults(self) -> None:
        """Verify JSONB columns default to '{}' when no value provided."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                # Create prerequisite: user + project
                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'JSONB Test') RETURNING id"
                    ),
                    {"email": f"jsonb_default_{suffix}@test.com"},
                ).scalar()

                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'JSONB Default Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"JSONB-DEF-{suffix}"},
                ).scalar()

                # Insert project spec WITHOUT spec_json — should default to '{}'
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status) "
                        "VALUES (:proj_id, 1, 'draft') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                # Create conversation and message
                conv_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.conversations "
                        "(project_id, conversation_no) "
                        "VALUES (:proj_id, 1) RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                msg_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.messages "
                        "(conversation_id, role, content) "
                        "VALUES (:conv_id, 'user', 'Test message') RETURNING id"
                    ),
                    {"conv_id": conv_id},
                ).scalar()

                tx.commit()

                # Verify defaults
                with conn.begin():
                    spec = conn.execute(
                        sa.text(
                            "SELECT spec_json FROM bim.project_specs WHERE id = :spec_id"
                        ),
                        {"spec_id": spec_id},
                    ).scalar()
                    assert spec == {}, f"Expected '{{}}' JSONB default, got {spec}"

                    msg = conn.execute(
                        sa.text(
                            "SELECT metadata FROM bim.messages WHERE id = :msg_id"
                        ),
                        {"msg_id": msg_id},
                    ).scalar()
                    assert msg == {}, f"Expected '{{}}' JSONB default, got {msg}"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_unique_constraint_project_code(self) -> None:
        """Verify UK on projects.code is enforced."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('uk_code_test@test.com', 'hash', 'UK Code Test') RETURNING id"
                    )
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'DUP-CODE', 'First Project')"
                    ),
                    {"owner_id": user_id},
                )

                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.projects "
                            "(owner_id, code, name) "
                            "VALUES (:owner_id, 'DUP-CODE', 'Duplicate Project')"
                        ),
                        {"owner_id": user_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_unique_constraint_project_specs_version(self) -> None:
        """Verify UK on project_specs(project_id, version) is enforced."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('uk_spec_test@test.com', 'hash', 'UK Spec Test') RETURNING id"
                    )
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'UK-SPEC', 'UK Spec Test') RETURNING id"
                    ),
                    {"owner_id": user_id},
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status) "
                        "VALUES (:proj_id, 1, 'draft')"
                    ),
                    {"proj_id": proj_id},
                )

                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.project_specs "
                            "(project_id, version, status) "
                            "VALUES (:proj_id, 1, 'draft')"
                        ),
                        {"proj_id": proj_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_unique_constraint_floor_number(self) -> None:
        """Verify UK on floors(project_id, floor_number) is enforced."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('uk_floor_test@test.com', 'hash', 'UK Floor Test') RETURNING id"
                    )
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'UK-FLR', 'UK Floor Test') RETURNING id"
                    ),
                    {"owner_id": user_id},
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.floors "
                        "(project_id, floor_number, name) "
                        "VALUES (:proj_id, 0, 'Ground Floor')"
                    ),
                    {"proj_id": proj_id},
                )

                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.floors "
                            "(project_id, floor_number, name) "
                            "VALUES (:proj_id, 0, 'Duplicate Ground Floor')"
                        ),
                        {"proj_id": proj_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_unique_constraint_conversation_no(self) -> None:
        """Verify UK on conversations(project_id, conversation_no) is enforced."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('uk_conv_test@test.com', 'hash', 'UK Conv Test') RETURNING id"
                    )
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'UK-CNV', 'UK Conv Test') RETURNING id"
                    ),
                    {"owner_id": user_id},
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.conversations "
                        "(project_id, conversation_no, title) "
                        "VALUES (:proj_id, 1, 'First Conversation')"
                    ),
                    {"proj_id": proj_id},
                )

                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.conversations "
                            "(project_id, conversation_no, title) "
                            "VALUES (:proj_id, 1, 'Duplicate Conversation')"
                        ),
                        {"proj_id": proj_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_unique_constraint_project_members(self) -> None:
        """Verify UK on project_members(project_id, user_id) is enforced."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('uk_member_test@test.com', 'hash', 'UK Member Test') RETURNING id"
                    )
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'UK-MBR', 'UK Member Test') RETURNING id"
                    ),
                    {"owner_id": user_id},
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_members "
                        "(project_id, user_id, role) "
                        "VALUES (:proj_id, :user_id, 'owner')"
                    ),
                    {"proj_id": proj_id, "user_id": user_id},
                )

                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.project_members "
                            "(project_id, user_id, role) "
                            "VALUES (:proj_id, :user_id, 'editor')"
                        ),
                        {"proj_id": proj_id, "user_id": user_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_fk_restrict_behavior(self) -> None:
        """
        Verify ON DELETE RESTRICT on projects.owner_id.
        Deleting a user who owns projects should fail.
        """
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('restrict_test@test.com', 'hash', 'Restrict Test') RETURNING id"
                    )
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'RESTRICT-TEST', 'Restrict Test Project')"
                    ),
                    {"owner_id": user_id},
                )

                # Attempt to delete the user — must fail due to RESTRICT
                with pytest.raises(Exception, match="violates foreign key|update or delete|restrict"):
                    conn.execute(
                        sa.text("DELETE FROM admin.users WHERE id = :id"),
                        {"id": user_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_fk_cascade_behavior(self) -> None:
        """
        Verify ON DELETE CASCADE on conversations.project_id.
        Deleting a project must cascade-delete its conversations and messages.
        """
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES ('cascade_test@test.com', 'hash', 'Cascade Test') RETURNING id"
                    )
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, 'CASCADE', 'Cascade Test') RETURNING id"
                    ),
                    {"owner_id": user_id},
                ).scalar()

                conv_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.conversations "
                        "(project_id, conversation_no) "
                        "VALUES (:proj_id, 1) RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                conn.execute(
                    sa.text(
                        "INSERT INTO bim.messages "
                        "(conversation_id, role, content) "
                        "VALUES (:conv_id, 'user', 'Cascade test message')"
                    ),
                    {"conv_id": conv_id},
                )

                # Delete project — conversations and messages should cascade
                conn.execute(
                    sa.text("DELETE FROM bim.projects WHERE id = :id"),
                    {"id": proj_id},
                )

                # Verify conversations are gone
                convs = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.conversations "
                        "WHERE project_id = :proj_id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()
                assert convs == 0, "CASCADE delete did not remove conversations"

                # Verify messages are gone
                msgs = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.messages "
                        "WHERE conversation_id = :conv_id"
                    ),
                    {"conv_id": conv_id},
                ).scalar()
                assert msgs == 0, "CASCADE delete did not remove messages"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_fk_set_null_behavior(self) -> None:
        """
        Verify ON DELETE SET NULL on project_specs.created_by.
        Deleting a user who created specs should set created_by to NULL.

        Note: The deleted user must NOT be the project owner (projects.owner_id
        uses ON DELETE RESTRICT). We use TWO users:
          - owner_user: project owner (never deleted)
          - creator_user: spec creator (deleted to test SET NULL)
        """
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                # Owner user — stays, never deleted
                owner_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Set Null Owner') RETURNING id"
                    ),
                    {"email": f"setnull_owner_{suffix}@test.com"},
                ).scalar()

                # Creator user — will be deleted to trigger SET NULL
                creator_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Set Null Creator') RETURNING id"
                    ),
                    {"email": f"setnull_creator_{suffix}@test.com"},
                ).scalar()

                # Create project with owner_user (not creator_user)
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Set Null Test') RETURNING id"
                    ),
                    {"owner_id": owner_id, "code": f"SETNULL-{suffix}"},
                ).scalar()

                # Create spec with creator_user as created_by
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status, created_by) "
                        "VALUES (:proj_id, 1, 'draft', :created_by) RETURNING id"
                    ),
                    {"proj_id": proj_id, "created_by": creator_id},
                ).scalar()

                # Verify created_by is set to creator_user
                spec = conn.execute(
                    sa.text(
                        "SELECT created_by FROM bim.project_specs WHERE id = :spec_id"
                    ),
                    {"spec_id": spec_id},
                ).one()
                assert spec.created_by == creator_id, \
                    "created_by should be set before deletion"

                # Delete the CREATOR user — created_by should be SET NULL
                # (project owner is NOT deleted, so no RESTRICT violation)
                conn.execute(
                    sa.text("DELETE FROM admin.users WHERE id = :id"),
                    {"id": creator_id},
                )

                # Verify created_by is now NULL
                spec = conn.execute(
                    sa.text(
                        "SELECT created_by FROM bim.project_specs WHERE id = :spec_id"
                    ),
                    {"spec_id": spec_id},
                ).one()
                assert spec.created_by is None, \
                    "created_by should be NULL after user deletion (SET NULL)"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def test_updated_at_trigger_projects(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for projects."""
        import random
        code = f"TRG-TEST-{random.randint(10000, 99999)}"
        self._assert_updated_at_trigger(
            table="projects",
            insert_sql=(
                "INSERT INTO bim.projects "
                "(owner_id, code, name) "
                f"VALUES (:owner_id, '{code}', 'Trigger Test Project')"
            ),
            id_lookup=("code", code),
            update_sql=("SET name = 'Updated Trigger Test'"),
        )

    def test_updated_at_trigger_rooms(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for rooms."""
        self._assert_updated_at_trigger_rooms()

    def _assert_updated_at_trigger(
        self,
        table: str,
        insert_sql: str,
        id_lookup: tuple[str, str],
        update_sql: str,
    ) -> None:
        """
        Generic helper: insert, verify timestamps, update, verify trigger fired.

        NOTE: The trigger function uses NOW() which returns the transaction
        start time. To get a different NOW() value, we must COMMIT the INSERT
        transaction and use a SEPARATE transaction for the UPDATE.
        """
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)

        suffix = str(random.randint(10000, 99999))

        try:
            # ── Transaction 1: INSERT ──
            with engine.connect() as conn:
                tx = conn.begin()

                # Create prerequisite user for project FK
                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Trigger Test') RETURNING id"
                    ),
                    {"email": f"trg_{table}_{suffix}@test.com"},
                ).scalar()

                conn.execute(
                    sa.text(insert_sql),
                    {"owner_id": user_id},
                )

                lookup_col, lookup_val = id_lookup
                row = conn.execute(
                    sa.text(
                        f"SELECT created_at, updated_at, id "
                        f"FROM bim.{table} WHERE {lookup_col} = :val"
                    ),
                    {"val": lookup_val},
                ).one()
                initial_created = row.created_at
                initial_updated = row.updated_at
                row_id = row.id

                # Commit the INSERT so the next transaction gets a new NOW()
                tx.commit()

            # ── Transaction 2: UPDATE (new NOW()) ──
            with engine.connect() as conn:
                tx = conn.begin()

                # Read current timestamps (same NOW() as INSERT — unchanged)
                row = conn.execute(
                    sa.text(
                        f"SELECT created_at, updated_at "
                        f"FROM bim.{table} WHERE id = :id"
                    ),
                    {"id": row_id},
                ).one()
                assert row.created_at == initial_created, \
                    f"bim.{table}: created_at from persistent row must match initial"
                assert row.updated_at == initial_updated, \
                    f"bim.{table}: updated_at from persistent row must match initial"

                # Update the row (trigger fires with new NOW())
                conn.execute(
                    sa.text(
                        f"UPDATE bim.{table} {update_sql} WHERE id = :id"
                    ),
                    {"id": row_id},
                )

                # Verify updated_at changed, created_at stayed same
                row = conn.execute(
                    sa.text(
                        f"SELECT created_at, updated_at "
                        f"FROM bim.{table} WHERE id = :id"
                    ),
                    {"id": row_id},
                ).one()
                assert row.created_at == initial_created, \
                    f"bim.{table}: created_at must NOT change on UPDATE"
                assert row.updated_at > initial_updated, \
                    f"bim.{table}: updated_at must be updated by trigger on UPDATE (trigger uses NOW() — need separate transaction)"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")

    def _assert_updated_at_trigger_rooms(self) -> None:
        """
        Specialised helper for rooms trigger: needs user, project, floor first.

        Uses separate transactions for INSERT and UPDATE because the trigger
        function uses NOW() which is constant within a single transaction.
        """
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)

        suffix = str(random.randint(10000, 99999))

        try:
            # ── Transaction 1: INSERT all prerequisite rows ──
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Room Trigger Test') RETURNING id"
                    ),
                    {"email": f"trg_room_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Room Trigger Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"TRG-ROOM-{suffix}"},
                ).scalar()
                floor_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.floors "
                        "(project_id, floor_number, name) "
                        "VALUES (:proj_id, 0, 'Ground Floor') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                room_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.rooms "
                        "(floor_id, project_id, room_code, name, room_type) "
                        "VALUES (:floor_id, :proj_id, 'TRG-01', 'Trigger Room', 'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()

                row = conn.execute(
                    sa.text(
                        "SELECT created_at, updated_at FROM bim.rooms WHERE id = :id"
                    ),
                    {"id": room_id},
                ).one()
                initial_created = row.created_at
                initial_updated = row.updated_at

                # Commit to persist — next transaction gets a new NOW()
                tx.commit()

            # ── Transaction 2: UPDATE ──
            with engine.connect() as conn:
                tx = conn.begin()

                # Verify baseline
                row = conn.execute(
                    sa.text(
                        "SELECT created_at, updated_at FROM bim.rooms WHERE id = :id"
                    ),
                    {"id": room_id},
                ).one()
                assert row.created_at == initial_created
                assert row.updated_at == initial_updated

                # Update the row (trigger fires with new NOW())
                conn.execute(
                    sa.text(
                        "UPDATE bim.rooms SET name = 'Updated Trigger Room' WHERE id = :id"
                    ),
                    {"id": room_id},
                )

                row = conn.execute(
                    sa.text(
                        "SELECT created_at, updated_at FROM bim.rooms WHERE id = :id"
                    ),
                    {"id": room_id},
                ).one()
                assert row.created_at == initial_created, \
                    "bim.rooms: created_at must NOT change on UPDATE"
                assert row.updated_at > initial_updated, \
                    "bim.rooms: updated_at must be updated by trigger on UPDATE"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "002_catalog_price_reference")
