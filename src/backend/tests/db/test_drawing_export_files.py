"""
Phase 6 Migration Tests — Drawing/Export/Files + Admin Security (7 tables)
===========================================================================
Validates:
   1. Migration file structure and revision metadata
   2. All 7 Phase 6 tables exist with correct columns
   3. All indexes and FK constraints exist
   4. FK enforcement (CASCADE behavior)
   5. Insert/select round-trip with real data
   6. [Integration] Migration can upgrade/downgrade against live test DB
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
    """Read the Phase 6 migration file and return its source text."""
    migration_files = sorted(MIGRATIONS_DIR.glob("*drawing_export_files*"))
    if not migration_files:
        pytest.fail(f"No Phase 6 migration files found in {MIGRATIONS_DIR}")
    return migration_files[-1].read_text("utf-8")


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

    def test_revision_id_length(self) -> None:
        """Revision ID must be ≤32 characters."""
        src = load_migration_source()
        match = re.search(r'^\s*revision\s*(:\s*\w+\s*)?[:=]\s*["\']([^"\']+)["\']', src, re.MULTILINE)
        assert match is not None, "Could not extract revision ID"
        rev_id = match.group(2)
        assert len(rev_id) <= 32, \
            f"Revision ID '{rev_id}' is {len(rev_id)} chars (max 32)"

    def test_down_revision_phase_5(self) -> None:
        """Migration must reference Phase 5 as down_revision."""
        src = load_migration_source()
        assert "005_run_results_boq" in src, \
            "down_revision must point to Phase 5 run_results migration"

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

    # --- drawing_layers -----------------------------------------------------

    def test_drawing_layers_table_exists(self) -> None:
        """Migration must create bim.drawing_layers."""
        src = load_migration_source()
        assert "'drawing_layers'" in src or "drawing_layers" in src

    def test_drawing_layers_columns(self) -> None:
        """drawing_layers must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "layer_name", "color", "linetype", "sort_order",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: drawing_layers.{col}"

    def test_drawing_layers_fk(self) -> None:
        """drawing_layers must have FK to bim.projects."""
        src = load_migration_source()
        assert "bim.projects.id" in src

    def test_drawing_layers_on_delete(self) -> None:
        """drawing_layers must use CASCADE for project FK."""
        src = load_migration_source()
        assert "ondelete=\"CASCADE\"" in src or "ondelete='CASCADE'" in src

    def test_drawing_layers_indexes(self) -> None:
        """drawing_layers must have index on project_id."""
        src = load_migration_source()
        assert "ix_bim_drawing_layers_project_id" in src

    # --- drawing_objects ----------------------------------------------------

    def test_drawing_objects_table_exists(self) -> None:
        """Migration must create bim.drawing_objects."""
        src = load_migration_source()
        assert "'drawing_objects'" in src or "drawing_objects" in src

    def test_drawing_objects_columns(self) -> None:
        """drawing_objects must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "design_run_id", "room_id",
            "geometry_type", "source_table", "source_id",
            "geometry", "properties", "layer_name", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: drawing_objects.{col}"

    def test_drawing_objects_indexes(self) -> None:
        """drawing_objects must have compound indexes."""
        src = load_migration_source()
        assert "ix_bim_drawing_objects_design_run_id" in src
        assert "ix_bim_drawing_objects_source_table_source_id" in src

    # --- project_files ------------------------------------------------------

    def test_project_files_table_exists(self) -> None:
        """Migration must create bim.project_files."""
        src = load_migration_source()
        assert "'project_files'" in src or "project_files" in src

    def test_project_files_columns(self) -> None:
        """project_files must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "file_name", "file_path",
            "content_type", "file_size_bytes", "storage_key", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: project_files.{col}"

    def test_project_files_indexes(self) -> None:
        """project_files must have index on project_id."""
        src = load_migration_source()
        assert "ix_bim_project_files_project_id" in src

    # --- exports ------------------------------------------------------------

    def test_exports_table_exists(self) -> None:
        """Migration must create bim.exports."""
        src = load_migration_source()
        assert "'exports'" in src or "exports" in src

    def test_exports_columns(self) -> None:
        """exports must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "design_run_id", "format",
            "file_path", "file_size_bytes",
            "exported_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: exports.{col}"

    def test_exports_metadata_column(self) -> None:
        """exports must have a 'metadata' column (DB name) for export_metadata."""
        src = load_migration_source()
        assert "metadata" in src

    def test_exports_indexes(self) -> None:
        """exports must have index on design_run_id."""
        src = load_migration_source()
        assert "ix_bim_exports_design_run_id" in src

    # --- document_chunks ----------------------------------------------------

    def test_document_chunks_table_exists(self) -> None:
        """Migration must create bim.document_chunks."""
        src = load_migration_source()
        assert "'document_chunks'" in src or "document_chunks" in src

    def test_document_chunks_columns(self) -> None:
        """document_chunks must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "chunk_text", "embedding",
            "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: document_chunks.{col}"

    def test_document_chunks_embedding_is_text(self) -> None:
        """document_chunks.embedding must be TEXT (pgvector not available)."""
        src = load_migration_source()
        assert "TEXT" in src

    # --- security_events ----------------------------------------------------

    def test_security_events_table_exists(self) -> None:
        """Migration must create admin.security_events."""
        src = load_migration_source()
        assert "'security_events'" in src or "security_events" in src

    def test_security_events_columns(self) -> None:
        """security_events must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "user_id", "event_type", "ip_address", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: security_events.{col}"

    def test_security_events_metadata_column(self) -> None:
        """security_events must have a 'metadata' column (DB name) for event_metadata."""
        src = load_migration_source()
        assert "metadata" in src

    def test_security_events_inet_type(self) -> None:
        """security_events must use INET type for ip_address."""
        src = load_migration_source()
        assert "INET" in src

    def test_security_events_indexes(self) -> None:
        """security_events must have indexes on user_id and event_type."""
        src = load_migration_source()
        assert "ix_admin_security_events_user_id" in src
        assert "ix_admin_security_events_event_type" in src

    # --- user_consents ------------------------------------------------------

    def test_user_consents_table_exists(self) -> None:
        """Migration must create admin.user_consents."""
        src = load_migration_source()
        assert "'user_consents'" in src or "user_consents" in src

    def test_user_consents_columns(self) -> None:
        """user_consents must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "user_id", "consent_type", "version",
            "content_snapshot", "accepted_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: user_consents.{col}"

    def test_user_consents_indexes(self) -> None:
        """user_consents must have indexes on user_id and consent_type."""
        src = load_migration_source()
        assert "ix_admin_user_consents_user_id" in src
        assert "ix_admin_user_consents_consent_type" in src

    # --- downgrade ordering -------------------------------------------------

    def test_downgrade_reverse_dependency_order_bim(self) -> None:
        """downgrade() must drop bim tables in reverse dependency order."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        expected_order = [
            "drawing_objects",
            "drawing_layers",
            "exports",
            "document_chunks",
            "project_files",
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

    def test_downgrade_reverse_dependency_order_admin(self) -> None:
        """downgrade() must drop admin tables in reverse dependency order."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        expected_order = [
            "user_consents",
            "security_events",
        ]

        positions: list[int] = []
        for table in expected_order:
            pos = downgrade_section.find(f"drop_table(\"{table}\"")
            if pos == -1:
                pos = downgrade_section.find(f"drop_table('{table}'")
            assert pos != -1, f"downgrade() must drop table: {table}"
            positions.append(pos)

        for i in range(len(positions) - 1):
            assert positions[i] < positions[i + 1], \
                f"Admin tables in downgrade() must be in reverse dependency order. " \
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
    Run the Phase 6 migration against a live PostgreSQL database.
    Tests upgrade then downgrade for reversibility, and verifies
    table structure, constraints, and data round-trips.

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

    def test_downgrade_phase_5(self) -> None:
        """Rollback to Phase 5 — must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_upgrade_downgrade_cycle(self) -> None:
        """Full upgrade to head -> downgrade to Phase 5 must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_verify_tables_after_upgrade(self) -> None:
        """After upgrade, verify all 7 Phase 6 tables exist with columns."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        url = os.environ.get("DATABASE_URL", "")
        sync_url = sa.engine.make_url(url).set(drivername="postgresql+psycopg2")
        engine = sa.create_engine(sync_url)
        try:
            with engine.connect() as conn:
                # Check Phase 6 bim tables exist
                bim_tables = conn.execute(
                    sa.text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'bim' AND table_name IN "
                        "('drawing_layers', 'drawing_objects', 'project_files', "
                        "'exports', 'document_chunks')"
                    )
                ).fetchall()
                bim_table_names = {row[0] for row in bim_tables}
                expected_bim = {
                    "drawing_layers", "drawing_objects", "project_files",
                    "exports", "document_chunks",
                }
                for name in expected_bim:
                    assert name in bim_table_names, \
                        f"Table bim.{name} not found after upgrade"

                # Check Phase 6 admin tables exist
                admin_tables = conn.execute(
                    sa.text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'admin' AND table_name IN "
                        "('security_events', 'user_consents')"
                    )
                ).fetchall()
                admin_table_names = {row[0] for row in admin_tables}
                expected_admin = {"security_events", "user_consents"}
                for name in expected_admin:
                    assert name in admin_table_names, \
                        f"Table admin.{name} not found after upgrade"

                # Check columns exist with correct types
                columns = conn.execute(
                    sa.text(
                        "SELECT table_name, column_name, data_type, is_nullable "
                        "FROM information_schema.columns "
                        "WHERE table_schema IN ('bim', 'admin')"
                    )
                ).fetchall()

                # Build lookup: (table, column) -> (data_type, is_nullable)
                col_map: dict[tuple[str, str], tuple[str, str]] = {}
                for row in columns:
                    col_map[(row[0], row[1])] = (row[2], row[3])

                # Verify key columns
                key_checks: list[tuple[str, str, str]] = [
                    # bim.drawing_layers
                    ("drawing_layers", "layer_name", "character varying"),
                    ("drawing_layers", "color", "character varying"),
                    ("drawing_layers", "linetype", "character varying"),
                    ("drawing_layers", "sort_order", "integer"),
                    # bim.drawing_objects
                    ("drawing_objects", "geometry_type", "character varying"),
                    ("drawing_objects", "source_table", "character varying"),
                    ("drawing_objects", "source_id", "uuid"),
                    ("drawing_objects", "geometry", "jsonb"),
                    ("drawing_objects", "properties", "jsonb"),
                    ("drawing_objects", "layer_name", "character varying"),
                    # bim.project_files
                    ("project_files", "file_name", "character varying"),
                    ("project_files", "content_type", "character varying"),
                    ("project_files", "file_size_bytes", "bigint"),
                    ("project_files", "storage_key", "character varying"),
                    # bim.exports
                    ("exports", "format", "character varying"),
                    ("exports", "file_size_bytes", "bigint"),
                    ("exports", "metadata", "jsonb"),
                    # bim.document_chunks
                    ("document_chunks", "chunk_text", "text"),
                    ("document_chunks", "embedding", "text"),
                    ("document_chunks", "metadata", "jsonb"),
                    # admin.security_events
                    ("security_events", "event_type", "character varying"),
                    ("security_events", "ip_address", "inet"),
                    ("security_events", "metadata", "jsonb"),
                    # admin.user_consents
                    ("user_consents", "consent_type", "character varying"),
                    ("user_consents", "version", "character varying"),
                    ("user_consents", "content_snapshot", "jsonb"),
                ]
                for table, column, expected_type in key_checks:
                    actual = col_map.get((table, column))
                    assert actual is not None, \
                        f"Column {table}.{column} not found"
                    assert actual[0] == expected_type, \
                        f"{table}.{column}: expected type {expected_type}, got {actual[0]}"
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_insert_select_round_trip(self) -> None:
        """Insert test data into all 7 Phase 6 tables and verify round-trip."""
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

                # 1. Create prerequisite: user
                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, :pwd, :name) RETURNING id"
                    ),
                    {
                        "email": f"phase6_{suffix}@test.com",
                        "pwd": "hash_placeholder",
                        "name": "Phase 6 Test User",
                    },
                ).scalar()

                # 2. Create project
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name, status) "
                        "VALUES (:owner_id, :code, :name, :status) RETURNING id"
                    ),
                    {
                        "owner_id": user_id,
                        "code": f"P6-TEST-{suffix}",
                        "name": "Phase 6 Test Project",
                        "status": "draft",
                    },
                ).scalar()

                # 3. Create floor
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

                # 4. Create room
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
                        "room_code": "P6-LR-01",
                        "name": "Living Room",
                        "room_type": "living",
                        "area_sqm": 25.00,
                        "width_m": 5.00,
                        "length_m": 5.00,
                        "sort_order": 1,
                    },
                ).scalar()

                # 5. Create project spec
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status, spec_json) "
                        "VALUES (:proj_id, 1, 'draft', '{}') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                # 6. Create standard profile
                std_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.standard_profiles "
                        "(name, version, rules_json) "
                        "VALUES (:name, '1.0', '{}') RETURNING id"
                    ),
                    {"name": f"P6-Standard-{suffix}"},
                ).scalar()

                # 7. Create design run
                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, "
                        "status, input_snapshot) "
                        "VALUES (:proj_id, :spec_id, :std_id, "
                        "'pending', '{}') RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "spec_id": spec_id,
                        "std_id": std_id,
                    },
                ).scalar()

                # 8. Insert a drawing layer
                layer_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.drawing_layers "
                        "(project_id, layer_name, color, linetype, sort_order) "
                        "VALUES (:proj_id, :name, :color, :linetype, :order) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "name": "Walls",
                        "color": "#FF0000",
                        "linetype": "continuous",
                        "order": 1,
                    },
                ).scalar()

                # 9. Insert a drawing object
                import json
                obj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.drawing_objects "
                        "(project_id, design_run_id, room_id, "
                        "geometry_type, source_table, source_id, "
                        "geometry, properties, layer_name) "
                        "VALUES (:proj_id, :run_id, :room_id, "
                        ":geo_type, :src_table, :src_id, "
                        "(:geometry)::jsonb, (:properties)::jsonb, :layer_name) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "run_id": run_id,
                        "room_id": room_id,
                        "geo_type": "rect",
                        "src_table": "rooms",
                        "src_id": room_id,
                        "geometry": json.dumps({"x": 0, "y": 0, "w": 500, "h": 400}),
                        "properties": json.dumps({"fill": "#ccc", "stroke": "#000"}),
                        "layer_name": "Walls",
                    },
                ).scalar()

                # 10. Insert a project file
                file_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_files "
                        "(project_id, file_name, file_path, content_type, "
                        "file_size_bytes, storage_key) "
                        "VALUES (:proj_id, :name, :path, :ctype, "
                        ":size, :skey) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "name": "floorplan.pdf",
                        "path": "/uploads/floorplan.pdf",
                        "ctype": "application/pdf",
                        "size": 102400,
                        "skey": "proj-uploads/floorplan.pdf",
                    },
                ).scalar()

                # 11. Insert an export
                export_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.exports "
                        "(project_id, design_run_id, format, file_path, "
                        "file_size_bytes, metadata) "
                        "VALUES (:proj_id, :run_id, :format, :path, "
                        ":size, :meta) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "run_id": run_id,
                        "format": "dxf",
                        "path": "/exports/run_1.dxf",
                        "size": 204800,
                        "meta": '{"scale": "1:100", "paper_size": "A3"}',
                    },
                ).scalar()

                # 12. Insert a document chunk
                chunk_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.document_chunks "
                        "(project_id, chunk_text, embedding, metadata) "
                        "VALUES (:proj_id, :chunk_text, :embedding, :meta) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "chunk_text": "This is a test chunk of project documentation.",
                        "embedding": "[0.1, 0.2, 0.3]",
                        "meta": '{"source": "manual.pdf", "page": 1}',
                    },
                ).scalar()

                # 13. Insert a security event
                se_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.security_events "
                        "(user_id, event_type, metadata, ip_address) "
                        "VALUES (:uid, :etype, :meta, :ip) RETURNING id"
                    ),
                    {
                        "uid": user_id,
                        "etype": "login_failure",
                        "meta": '{"reason": "invalid_password"}',
                        "ip": "192.168.1.100",
                    },
                ).scalar()

                # 14. Insert a user consent
                uc_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.user_consents "
                        "(user_id, consent_type, version, content_snapshot) "
                        "VALUES (:uid, :ctype, :version, :snapshot) RETURNING id"
                    ),
                    {
                        "uid": user_id,
                        "ctype": "terms_of_service",
                        "version": "1.0",
                        "snapshot": '{"text": "Terms of service v1.0"}',
                    },
                ).scalar()

                tx.commit()

                # Read back and verify
                with conn.begin():
                    # Verify drawing layer
                    layer = conn.execute(
                        sa.text(
                            "SELECT layer_name, color, linetype, sort_order "
                            "FROM bim.drawing_layers WHERE id = :id"
                        ),
                        {"id": layer_id},
                    ).one()
                    assert layer.layer_name == "Walls"
                    assert layer.color == "#FF0000"
                    assert layer.linetype == "continuous"
                    assert layer.sort_order == 1

                    # Verify drawing object
                    obj = conn.execute(
                        sa.text(
                            "SELECT geometry_type, source_table, source_id, "
                            "layer_name "
                            "FROM bim.drawing_objects WHERE id = :id"
                        ),
                        {"id": obj_id},
                    ).one()
                    assert obj.geometry_type == "rect"
                    assert obj.source_table == "rooms"
                    assert obj.layer_name == "Walls"

                    # Verify project file
                    pf = conn.execute(
                        sa.text(
                            "SELECT file_name, content_type, file_size_bytes, "
                            "storage_key "
                            "FROM bim.project_files WHERE id = :id"
                        ),
                        {"id": file_id},
                    ).one()
                    assert pf.file_name == "floorplan.pdf"
                    assert pf.content_type == "application/pdf"
                    assert pf.file_size_bytes == 102400
                    assert pf.storage_key == "proj-uploads/floorplan.pdf"

                    # Verify export
                    export = conn.execute(
                        sa.text(
                            "SELECT format, file_path, file_size_bytes "
                            "FROM bim.exports WHERE id = :id"
                        ),
                        {"id": export_id},
                    ).one()
                    assert export.format == "dxf"
                    assert export.file_size_bytes == 204800

                    # Verify document chunk
                    chunk = conn.execute(
                        sa.text(
                            "SELECT chunk_text, embedding "
                            "FROM bim.document_chunks WHERE id = :id"
                        ),
                        {"id": chunk_id},
                    ).one()
                    assert "test chunk" in chunk.chunk_text
                    assert chunk.embedding == "[0.1, 0.2, 0.3]"

                    # Verify security event
                    se = conn.execute(
                        sa.text(
                            "SELECT event_type, ip_address "
                            "FROM admin.security_events WHERE id = :id"
                        ),
                        {"id": se_id},
                    ).one()
                    assert se.event_type == "login_failure"
                    assert se.ip_address == "192.168.1.100"

                    # Verify user consent
                    uc = conn.execute(
                        sa.text(
                            "SELECT consent_type, version "
                            "FROM admin.user_consents WHERE id = :id"
                        ),
                        {"id": uc_id},
                    ).one()
                    assert uc.consent_type == "terms_of_service"
                    assert uc.version == "1.0"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_fk_cascade_drawing_objects(self) -> None:
        """Verify ON DELETE CASCADE on drawing_objects.design_run_id."""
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

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Cascade Test') RETURNING id"
                    ),
                    {"email": f"cascade_p6_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Cascade Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"CAS-P6-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'CAS-01', 'Cascade Room', "
                        "'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status, spec_json) "
                        "VALUES (:proj_id, 1, 'draft', '{}') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()
                std_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.standard_profiles "
                        "(name, version, rules_json) "
                        "VALUES ('Cascade Std', '1.0', '{}') RETURNING id"
                    ),
                ).scalar()

                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, status) "
                        "VALUES (:proj_id, :spec_id, :std_id, 'pending') RETURNING id"
                    ),
                    {"proj_id": proj_id, "spec_id": spec_id, "std_id": std_id},
                ).scalar()

                # Insert a drawing object under this run
                obj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.drawing_objects "
                        "(project_id, design_run_id, room_id, "
                        "geometry_type, source_table, source_id) "
                        "VALUES (:proj_id, :run_id, :room_id, "
                        "'line', 'rooms', :src_id) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id, "run_id": run_id,
                        "room_id": room_id, "src_id": room_id,
                    },
                ).scalar()

                # Delete design run — drawing_objects should cascade
                conn.execute(
                    sa.text("DELETE FROM bim.design_runs WHERE id = :id"),
                    {"id": run_id},
                )

                # Verify drawing_objects are gone
                results = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.drawing_objects "
                        "WHERE design_run_id = :run_id"
                    ),
                    {"run_id": run_id},
                ).scalar()
                assert results == 0, \
                    "CASCADE delete did not remove drawing_objects"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_fk_cascade_exports(self) -> None:
        """Verify ON DELETE CASCADE on exports.design_run_id."""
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

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Export Cascade') RETURNING id"
                    ),
                    {"email": f"export_cas_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Export Cascade') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"EXP-CAS-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'EXP-01', 'Export Room', "
                        "'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()
                spec_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.project_specs "
                        "(project_id, version, status, spec_json) "
                        "VALUES (:proj_id, 1, 'draft', '{}') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()
                std_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.standard_profiles "
                        "(name, version, rules_json) "
                        "VALUES ('Exp Cascade Std', '1.0', '{}') RETURNING id"
                    ),
                ).scalar()

                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, status) "
                        "VALUES (:proj_id, :spec_id, :std_id, 'pending') RETURNING id"
                    ),
                    {"proj_id": proj_id, "spec_id": spec_id, "std_id": std_id},
                ).scalar()

                # Insert an export under this run
                export_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.exports "
                        "(project_id, design_run_id, format, file_path) "
                        "VALUES (:proj_id, :run_id, 'pdf', '/test.pdf') RETURNING id"
                    ),
                    {"proj_id": proj_id, "run_id": run_id},
                ).scalar()

                # Delete design run — exports should cascade
                conn.execute(
                    sa.text("DELETE FROM bim.design_runs WHERE id = :id"),
                    {"id": run_id},
                )

                # Verify exports are gone
                results = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.exports "
                        "WHERE design_run_id = :run_id"
                    ),
                    {"run_id": run_id},
                ).scalar()
                assert results == 0, \
                    "CASCADE delete did not remove exports"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_fk_cascade_security_event(self) -> None:
        """Verify ON DELETE CASCADE on security_events.user_id."""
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

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Sec Cascade') RETURNING id"
                    ),
                    {"email": f"sec_cas_{suffix}@test.com"},
                ).scalar()

                # Insert a security event
                se_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.security_events "
                        "(user_id, event_type) "
                        "VALUES (:uid, 'login_failure') RETURNING id"
                    ),
                    {"uid": user_id},
                ).scalar()

                # Delete user — security_events should cascade
                conn.execute(
                    sa.text("DELETE FROM admin.users WHERE id = :id"),
                    {"id": user_id},
                )

                # Verify security_events are gone
                results = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM admin.security_events "
                        "WHERE id = :id"
                    ),
                    {"id": se_id},
                ).scalar()
                assert results == 0, \
                    "CASCADE delete did not remove security_events"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")

    def test_fk_cascade_user_consent(self) -> None:
        """Verify ON DELETE CASCADE on user_consents.user_id."""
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

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Consent Cascade') RETURNING id"
                    ),
                    {"email": f"consent_cas_{suffix}@test.com"},
                ).scalar()

                # Insert a user consent
                uc_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.user_consents "
                        "(user_id, consent_type, version) "
                        "VALUES (:uid, 'terms_of_service', '1.0') RETURNING id"
                    ),
                    {"uid": user_id},
                ).scalar()

                # Delete user — user_consents should cascade
                conn.execute(
                    sa.text("DELETE FROM admin.users WHERE id = :id"),
                    {"id": user_id},
                )

                # Verify user_consents are gone
                results = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM admin.user_consents "
                        "WHERE id = :id"
                    ),
                    {"id": uc_id},
                ).scalar()
                assert results == 0, \
                    "CASCADE delete did not remove user_consents"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "005_run_results_boq")
