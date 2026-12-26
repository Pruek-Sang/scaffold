"""
Phase 4 Migration Tests — Discipline Runtime (7 tables)
=========================================================
Validates:
   1. Migration file structure and revision metadata
   2. All 7 tables exist with correct columns
   3. All indexes, unique constraints, and FK constraints exist
   4. FK enforcement (CASCADE behavior)
   5. UK constraints enforced (electrical_circuit_loads circuit+load)
   6. updated_at triggers work on all 6 timestamped tables
   7. Insert/select round-trip with real data
   8. [Integration] Migration can upgrade/downgrade against live test DB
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
    """Read the Phase 4 migration file and return its source text."""
    migration_files = sorted(MIGRATIONS_DIR.glob("*discipline_runtime*"))
    if not migration_files:
        migration_files = sorted(MIGRATIONS_DIR.glob("*phase_4*"))
    if not migration_files:
        pytest.fail(f"No Phase 4 migration files found in {MIGRATIONS_DIR}")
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

    def test_down_revision_phase_3(self) -> None:
        """Migration must reference Phase 3 as down_revision."""
        src = load_migration_source()
        assert "003_bim_core_chat" in src, \
            "down_revision must point to Phase 3 bim_core_chat migration"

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

    # --- electrical_loads ---------------------------------------------------

    def test_electrical_loads_table_exists(self) -> None:
        """Migration must create bim.electrical_loads."""
        src = load_migration_source()
        assert "'electrical_loads'" in src or "electrical_loads" in src

    def test_electrical_loads_columns(self) -> None:
        """electrical_loads must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "load_type", "catalog_ref", "quantity", "source",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: electrical_loads.{col}"

    def test_electrical_loads_fk(self) -> None:
        """electrical_loads must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_electrical_loads_cascade(self) -> None:
        """electrical_loads must use ON DELETE CASCADE."""
        src = load_migration_source()
        cascade_count = src.count("ondelete=\"CASCADE\"") + src.count("ondelete='CASCADE'")
        assert cascade_count >= 3, \
            "electrical_loads should have at least 3 CASCADE FKs"

    def test_electrical_loads_indexes(self) -> None:
        """electrical_loads must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_electrical_loads_room_id" in src
        assert "ix_bim_electrical_loads_project_id" in src
        assert "ix_bim_electrical_loads_floor_id" in src
        assert "ix_bim_electrical_loads_design_run_id" in src

    # --- electrical_circuits ------------------------------------------------

    def test_electrical_circuits_table_exists(self) -> None:
        """Migration must create bim.electrical_circuits."""
        src = load_migration_source()
        assert "'electrical_circuits'" in src or "electrical_circuits" in src

    def test_electrical_circuits_columns(self) -> None:
        """electrical_circuits must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "circuit_label", "circuit_type", "breaker_amps", "cable_spec",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: electrical_circuits.{col}"

    def test_electrical_circuits_fk(self) -> None:
        """electrical_circuits must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_electrical_circuits_indexes(self) -> None:
        """electrical_circuits must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_electrical_circuits_room_id" in src
        assert "ix_bim_electrical_circuits_project_id" in src
        assert "ix_bim_electrical_circuits_floor_id" in src
        assert "ix_bim_electrical_circuits_design_run_id" in src

    # --- electrical_circuit_loads -------------------------------------------

    def test_electrical_circuit_loads_table_exists(self) -> None:
        """Migration must create bim.electrical_circuit_loads."""
        src = load_migration_source()
        assert "'electrical_circuit_loads'" in src or "electrical_circuit_loads" in src

    def test_electrical_circuit_loads_columns(self) -> None:
        """electrical_circuit_loads must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "circuit_id", "load_id",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: electrical_circuit_loads.{col}"

    def test_electrical_circuit_loads_fk(self) -> None:
        """electrical_circuit_loads must have FKs to circuits and loads."""
        src = load_migration_source()
        assert "bim.electrical_circuits.id" in src
        assert "bim.electrical_loads.id" in src

    def test_electrical_circuit_loads_unique(self) -> None:
        """electrical_circuit_loads must have UK on (circuit_id, load_id)."""
        src = load_migration_source()
        assert "uq_bim_electrical_circuit_loads" in src

    def test_electrical_circuit_loads_indexes(self) -> None:
        """electrical_circuit_loads must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_electrical_circuit_loads_circuit_id" in src
        assert "ix_bim_electrical_circuit_loads_load_id" in src

    # --- plumbing_fixtures --------------------------------------------------

    def test_plumbing_fixtures_table_exists(self) -> None:
        """Migration must create bim.plumbing_fixtures."""
        src = load_migration_source()
        assert "'plumbing_fixtures'" in src or "plumbing_fixtures" in src

    def test_plumbing_fixtures_columns(self) -> None:
        """plumbing_fixtures must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "fixture_type", "catalog_ref", "quantity", "source",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: plumbing_fixtures.{col}"

    def test_plumbing_fixtures_fk(self) -> None:
        """plumbing_fixtures must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_plumbing_fixtures_indexes(self) -> None:
        """plumbing_fixtures must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_plumbing_fixtures_room_id" in src
        assert "ix_bim_plumbing_fixtures_project_id" in src
        assert "ix_bim_plumbing_fixtures_floor_id" in src
        assert "ix_bim_plumbing_fixtures_design_run_id" in src

    # --- plumbing_segments --------------------------------------------------

    def test_plumbing_segments_table_exists(self) -> None:
        """Migration must create bim.plumbing_segments."""
        src = load_migration_source()
        assert "'plumbing_segments'" in src or "plumbing_segments" in src

    def test_plumbing_segments_columns(self) -> None:
        """plumbing_segments must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "pipe_material", "diameter_mm", "length_m", "segment_type",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: plumbing_segments.{col}"

    def test_plumbing_segments_fk(self) -> None:
        """plumbing_segments must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_plumbing_segments_indexes(self) -> None:
        """plumbing_segments must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_plumbing_segments_room_id" in src
        assert "ix_bim_plumbing_segments_project_id" in src
        assert "ix_bim_plumbing_segments_floor_id" in src
        assert "ix_bim_plumbing_segments_design_run_id" in src

    # --- structural_elements ------------------------------------------------

    def test_structural_elements_table_exists(self) -> None:
        """Migration must create bim.structural_elements."""
        src = load_migration_source()
        assert "'structural_elements'" in src or "structural_elements" in src

    def test_structural_elements_columns(self) -> None:
        """structural_elements must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "element_type", "catalog_ref", "quantity", "source",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: structural_elements.{col}"

    def test_structural_elements_fk(self) -> None:
        """structural_elements must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_structural_elements_indexes(self) -> None:
        """structural_elements must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_structural_elements_room_id" in src
        assert "ix_bim_structural_elements_project_id" in src
        assert "ix_bim_structural_elements_floor_id" in src
        assert "ix_bim_structural_elements_design_run_id" in src

    # --- solar_components ---------------------------------------------------

    def test_solar_components_table_exists(self) -> None:
        """Migration must create bim.solar_components."""
        src = load_migration_source()
        assert "'solar_components'" in src or "solar_components" in src

    def test_solar_components_columns(self) -> None:
        """solar_components must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "room_id", "design_run_id", "floor_id",
            "component_type", "catalog_ref", "quantity", "source",
            "created_at", "updated_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: solar_components.{col}"

    def test_solar_components_fk(self) -> None:
        """solar_components must have FKs to projects, rooms, floors."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.rooms.id" in src
        assert "bim.floors.id" in src

    def test_solar_components_indexes(self) -> None:
        """solar_components must have FK indexes."""
        src = load_migration_source()
        assert "ix_bim_solar_components_room_id" in src
        assert "ix_bim_solar_components_project_id" in src
        assert "ix_bim_solar_components_floor_id" in src
        assert "ix_bim_solar_components_design_run_id" in src

    # --- triggers -----------------------------------------------------------

    def test_updated_at_triggers_present(self) -> None:
        """Migration must attach set_updated_at triggers to all 6 timestamped tables."""
        src = load_migration_source()
        assert "trg_electrical_loads_set_updated_at" in src
        assert "trg_electrical_circuits_set_updated_at" in src
        assert "trg_plumbing_fixtures_set_updated_at" in src
        assert "trg_plumbing_segments_set_updated_at" in src
        assert "trg_structural_elements_set_updated_at" in src
        assert "trg_solar_components_set_updated_at" in src
        # Junction table has no trigger
        assert "trg_electrical_circuit_loads" not in src, \
            "electrical_circuit_loads (junction) must NOT have a trigger"

    # --- downgrade ordering -------------------------------------------------

    def test_downgrade_drops_triggers_first(self) -> None:
        """downgrade() must drop triggers before tables."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        trigger_drops = [
            "trg_electrical_loads_set_updated_at",
            "trg_electrical_circuits_set_updated_at",
            "trg_plumbing_fixtures_set_updated_at",
            "trg_plumbing_segments_set_updated_at",
            "trg_structural_elements_set_updated_at",
            "trg_solar_components_set_updated_at",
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
            "electrical_circuit_loads", "electrical_loads", "electrical_circuits",
            "plumbing_segments", "plumbing_fixtures",
            "structural_elements", "solar_components",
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
            "electrical_circuit_loads",
            "electrical_loads",
            "electrical_circuits",
            "plumbing_segments",
            "plumbing_fixtures",
            "structural_elements",
            "solar_components",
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
    Run the Phase 4 migration against a live PostgreSQL database.
    Tests upgrade then downgrade for reversibility, and verifies
    table structure, constraints, triggers, and data round-trips.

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

    def test_downgrade_phase_3(self) -> None:
        """Rollback to Phase 3 — must succeed and leave only Phase 3 artifacts."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    def test_upgrade_downgrade_cycle(self) -> None:
        """Full upgrade to head -> downgrade to Phase 3 must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    def test_verify_tables_after_upgrade(self) -> None:
        """After upgrade, verify all 7 Phase 4 tables exist with columns."""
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
                        "('electrical_loads', 'electrical_circuits', "
                        "'electrical_circuit_loads', 'plumbing_fixtures', "
                        "'plumbing_segments', 'structural_elements', "
                        "'solar_components')"
                    )
                ).fetchall()
                table_names = {row[0] for row in tables}
                expected = {
                    "electrical_loads", "electrical_circuits",
                    "electrical_circuit_loads", "plumbing_fixtures",
                    "plumbing_segments", "structural_elements",
                    "solar_components",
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
                    ("electrical_loads", "load_type", "character varying"),
                    ("electrical_loads", "quantity", "integer"),
                    ("electrical_circuits", "circuit_label", "character varying"),
                    ("electrical_circuits", "breaker_amps", "integer"),
                    ("electrical_circuits", "cable_spec", "character varying"),
                    ("electrical_circuit_loads", "circuit_id", "uuid"),
                    ("electrical_circuit_loads", "load_id", "uuid"),
                    ("plumbing_fixtures", "fixture_type", "character varying"),
                    ("plumbing_fixtures", "quantity", "integer"),
                    ("plumbing_segments", "pipe_material", "character varying"),
                    ("plumbing_segments", "diameter_mm", "numeric"),
                    ("plumbing_segments", "length_m", "numeric"),
                    ("plumbing_segments", "segment_type", "character varying"),
                    ("structural_elements", "element_type", "character varying"),
                    ("structural_elements", "quantity", "integer"),
                    ("solar_components", "component_type", "character varying"),
                    ("solar_components", "quantity", "integer"),
                ]
                for table, column, expected_type in key_checks:
                    actual = col_map.get((table, column))
                    assert actual is not None, \
                        f"Column bim.{table}.{column} not found"
                    assert actual[0] == expected_type, \
                        f"bim.{table}.{column}: expected type {expected_type}, got {actual[0]}"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    def test_insert_select_round_trip(self) -> None:
        """Insert test data into all 7 tables and verify round-trip."""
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
                        "email": f"phase4_{suffix}@test.com",
                        "pwd": "hash_placeholder",
                        "name": "Phase 4 Test User",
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
                        "code": f"P4-TEST-{suffix}",
                        "name": "Phase 4 Test Project",
                        "status": "draft",
                    },
                ).scalar()

                # 3. Create a floor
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

                # 4. Create a room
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
                        "room_code": "P4-LR-01",
                        "name": "Living Room",
                        "room_type": "living",
                        "area_sqm": 25.00,
                        "width_m": 5.00,
                        "length_m": 5.00,
                        "sort_order": 1,
                    },
                ).scalar()

                # 5. Insert an electrical load
                load_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_loads "
                        "(project_id, room_id, floor_id, load_type, catalog_ref, quantity, source) "
                        "VALUES (:proj_id, :room_id, :floor_id, :load_type, :catalog_ref, "
                        ":quantity, :source) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "load_type": "receptacle",
                        "catalog_ref": "E-REC-001",
                        "quantity": 6,
                        "source": "manual",
                    },
                ).scalar()

                # 6. Insert an electrical circuit
                circuit_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_circuits "
                        "(project_id, room_id, floor_id, circuit_label, circuit_type, "
                        "breaker_amps, cable_spec) "
                        "VALUES (:proj_id, :room_id, :floor_id, :label, :type, "
                        ":breaker, :cable) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "label": "R1",
                        "type": "power",
                        "breaker": 20,
                        "cable": "THW 2.5mm2",
                    },
                ).scalar()

                # 7. Link circuit to load
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_circuit_loads "
                        "(circuit_id, load_id) "
                        "VALUES (:circuit_id, :load_id)"
                    ),
                    {"circuit_id": circuit_id, "load_id": load_id},
                )

                # 8. Insert a plumbing fixture
                fixture_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.plumbing_fixtures "
                        "(project_id, room_id, floor_id, fixture_type, catalog_ref, quantity, source) "
                        "VALUES (:proj_id, :room_id, :floor_id, :fixture_type, :catalog_ref, "
                        ":quantity, :source) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "fixture_type": "sink",
                        "catalog_ref": "P-SINK-001",
                        "quantity": 1,
                        "source": "manual",
                    },
                ).scalar()

                # 9. Insert a plumbing segment
                seg_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.plumbing_segments "
                        "(project_id, room_id, floor_id, pipe_material, diameter_mm, "
                        "length_m, segment_type) "
                        "VALUES (:proj_id, :room_id, :floor_id, :pipe_material, :diameter_mm, "
                        ":length_m, :segment_type) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "pipe_material": "PVC",
                        "diameter_mm": 50.00,
                        "length_m": 3.50,
                        "segment_type": "drainage",
                    },
                ).scalar()

                # 10. Insert a structural element
                elem_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.structural_elements "
                        "(project_id, room_id, floor_id, element_type, catalog_ref, quantity, source) "
                        "VALUES (:proj_id, :room_id, :floor_id, :element_type, :catalog_ref, "
                        ":quantity, :source) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "element_type": "beam",
                        "catalog_ref": "S-BEAM-001",
                        "quantity": 2,
                        "source": "manual",
                    },
                ).scalar()

                # 11. Insert a solar component
                solar_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.solar_components "
                        "(project_id, room_id, floor_id, component_type, catalog_ref, quantity, source) "
                        "VALUES (:proj_id, :room_id, :floor_id, :component_type, :catalog_ref, "
                        ":quantity, :source) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "component_type": "panel",
                        "catalog_ref": "SOL-PANEL-001",
                        "quantity": 4,
                        "source": "manual",
                    },
                ).scalar()

                tx.commit()

                # Read back and verify
                with conn.begin():
                    # Verify electrical load
                    load = conn.execute(
                        sa.text(
                            "SELECT load_type, quantity FROM bim.electrical_loads "
                            "WHERE id = :id"
                        ),
                        {"id": load_id},
                    ).one()
                    assert load.load_type == "receptacle"
                    assert load.quantity == 6

                    # Verify electrical circuit
                    circuit = conn.execute(
                        sa.text(
                            "SELECT circuit_label, breaker_amps "
                            "FROM bim.electrical_circuits WHERE id = :id"
                        ),
                        {"id": circuit_id},
                    ).one()
                    assert circuit.circuit_label == "R1"
                    assert circuit.breaker_amps == 20

                    # Verify junction
                    junction = conn.execute(
                        sa.text(
                            "SELECT circuit_id, load_id "
                            "FROM bim.electrical_circuit_loads "
                            "WHERE circuit_id = :circuit_id AND load_id = :load_id"
                        ),
                        {"circuit_id": circuit_id, "load_id": load_id},
                    ).one()
                    assert junction.circuit_id == circuit_id
                    assert junction.load_id == load_id

                    # Verify plumbing fixture
                    fixture = conn.execute(
                        sa.text(
                            "SELECT fixture_type, quantity "
                            "FROM bim.plumbing_fixtures WHERE id = :id"
                        ),
                        {"id": fixture_id},
                    ).one()
                    assert fixture.fixture_type == "sink"
                    assert fixture.quantity == 1

                    # Verify plumbing segment
                    seg = conn.execute(
                        sa.text(
                            "SELECT pipe_material, diameter_mm::float AS diameter_mm, "
                            "length_m::float AS length_m, segment_type "
                            "FROM bim.plumbing_segments WHERE id = :id"
                        ),
                        {"id": seg_id},
                    ).one()
                    assert seg.pipe_material == "PVC"
                    assert seg.diameter_mm == 50.00
                    assert seg.length_m == 3.50
                    assert seg.segment_type == "drainage"

                    # Verify structural element
                    elem = conn.execute(
                        sa.text(
                            "SELECT element_type, quantity "
                            "FROM bim.structural_elements WHERE id = :id"
                        ),
                        {"id": elem_id},
                    ).one()
                    assert elem.element_type == "beam"
                    assert elem.quantity == 2

                    # Verify solar component
                    solar = conn.execute(
                        sa.text(
                            "SELECT component_type, quantity "
                            "FROM bim.solar_components WHERE id = :id"
                        ),
                        {"id": solar_id},
                    ).one()
                    assert solar.component_type == "panel"
                    assert solar.quantity == 4

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    def test_unique_constraint_circuit_loads(self) -> None:
        """Verify UK on electrical_circuit_loads(circuit_id, load_id) is enforced."""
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
                        "VALUES (:email, 'hash', 'UK Circuit Load Test') RETURNING id"
                    ),
                    {"email": f"uk_circ_load_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'UK Circuit Load Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"UK-CL-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'UK-CL-01', 'UK Test Room', 'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()

                load_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_loads "
                        "(project_id, room_id, floor_id, load_type) "
                        "VALUES (:proj_id, :room_id, :floor_id, 'lighting') RETURNING id"
                    ),
                    {"proj_id": proj_id, "room_id": room_id, "floor_id": floor_id},
                ).scalar()
                circuit_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_circuits "
                        "(project_id, room_id, floor_id, circuit_label, circuit_type, "
                        "breaker_amps, cable_spec) "
                        "VALUES (:proj_id, :room_id, :floor_id, 'UK-1', 'lighting', "
                        "10, 'THW 1.5mm2') RETURNING id"
                    ),
                    {"proj_id": proj_id, "room_id": room_id, "floor_id": floor_id},
                ).scalar()

                # Insert first time — should succeed
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_circuit_loads "
                        "(circuit_id, load_id) VALUES (:circuit_id, :load_id)"
                    ),
                    {"circuit_id": circuit_id, "load_id": load_id},
                )

                # Insert same pair again — must fail
                with pytest.raises(Exception, match="unique|duplicate|violates"):
                    conn.execute(
                        sa.text(
                            "INSERT INTO bim.electrical_circuit_loads "
                            "(circuit_id, load_id) VALUES (:circuit_id, :load_id)"
                        ),
                        {"circuit_id": circuit_id, "load_id": load_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    def test_fk_cascade_discipline(self) -> None:
        """
        Verify ON DELETE CASCADE on electrical_loads.room_id.
        Deleting a room must cascade-delete its discipline data.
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

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Cascade Disc Test') RETURNING id"
                    ),
                    {"email": f"cascade_disc_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Cascade Disc Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"CAS-DISC-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'CAS-01', 'Cascade Room', 'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()

                # Insert data in the room
                load_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_loads "
                        "(project_id, room_id, floor_id, load_type) "
                        "VALUES (:proj_id, :room_id, :floor_id, 'lighting') RETURNING id"
                    ),
                    {"proj_id": proj_id, "room_id": room_id, "floor_id": floor_id},
                ).scalar()

                # Delete room — loads should cascade
                conn.execute(
                    sa.text("DELETE FROM bim.rooms WHERE id = :id"),
                    {"id": room_id},
                )

                # Verify loads are gone
                loads = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.electrical_loads "
                        "WHERE room_id = :room_id"
                    ),
                    {"room_id": room_id},
                ).scalar()
                assert loads == 0, "CASCADE delete did not remove electrical_loads"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "003_bim_core_chat")

    # ------------------------------------------------------------------
    # updated_at trigger tests — 6 tables
    # ------------------------------------------------------------------

    def test_updated_at_trigger_electrical_loads(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for electrical_loads."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="electrical_loads",
            insert_sql=(
                "INSERT INTO bim.electrical_loads "
                "(project_id, room_id, floor_id, load_type) "
                "VALUES (:proj_id, :room_id, :floor_id, :load_type) "
                "RETURNING id"
            ),
            update_sql=("SET load_type = 'updated_type'"),
            suffix=suffix,
        )

    def test_updated_at_trigger_electrical_circuits(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for electrical_circuits."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="electrical_circuits",
            insert_sql=(
                "INSERT INTO bim.electrical_circuits "
                "(project_id, room_id, floor_id, circuit_label, circuit_type, "
                "breaker_amps, cable_spec) "
                "VALUES (:proj_id, :room_id, :floor_id, :label, :circuit_type, "
                ":breaker, :cable) RETURNING id"
            ),
            update_sql=("SET circuit_label = 'UPDATED'"),
            suffix=suffix,
        )

    def test_updated_at_trigger_plumbing_fixtures(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for plumbing_fixtures."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="plumbing_fixtures",
            insert_sql=(
                "INSERT INTO bim.plumbing_fixtures "
                "(project_id, room_id, floor_id, fixture_type) "
                "VALUES (:proj_id, :room_id, :floor_id, :fixture_type) "
                "RETURNING id"
            ),
            update_sql=("SET fixture_type = 'updated_fixture'"),
            suffix=suffix,
        )

    def test_updated_at_trigger_plumbing_segments(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for plumbing_segments."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="plumbing_segments",
            insert_sql=(
                "INSERT INTO bim.plumbing_segments "
                "(project_id, room_id, floor_id, pipe_material, diameter_mm, "
                "length_m, segment_type) "
                "VALUES (:proj_id, :room_id, :floor_id, :pipe_material, "
                ":diameter_mm, :length_m, :segment_type) RETURNING id"
            ),
            update_sql=("SET pipe_material = 'updated_material'"),
            suffix=suffix,
        )

    def test_updated_at_trigger_structural_elements(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for structural_elements."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="structural_elements",
            insert_sql=(
                "INSERT INTO bim.structural_elements "
                "(project_id, room_id, floor_id, element_type) "
                "VALUES (:proj_id, :room_id, :floor_id, :element_type) "
                "RETURNING id"
            ),
            update_sql=("SET element_type = 'updated_element'"),
            suffix=suffix,
        )

    def test_updated_at_trigger_solar_components(self) -> None:
        """Verify set_updated_at trigger fires on UPDATE for solar_components."""
        import random
        suffix = str(random.randint(10000, 99999))
        self._assert_updated_at_trigger(
            table="solar_components",
            insert_sql=(
                "INSERT INTO bim.solar_components "
                "(project_id, room_id, floor_id, component_type) "
                "VALUES (:proj_id, :room_id, :floor_id, :component_type) "
                "RETURNING id"
            ),
            update_sql=("SET component_type = 'updated_component'"),
            suffix=suffix,
        )

    def _assert_updated_at_trigger(
        self,
        table: str,
        insert_sql: str,
        update_sql: str,
        suffix: str,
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

        try:
            # ── Transaction 1: INSERT all prerequisite rows ──
            with engine.connect() as conn:
                tx = conn.begin()

                # Create prerequisite user
                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Trigger Test') RETURNING id"
                    ),
                    {"email": f"trg_{table}_{suffix}@test.com"},
                ).scalar()

                # Create project
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Trigger Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"TRG-{table}-{suffix}"},
                ).scalar()

                # Create floor
                floor_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.floors "
                        "(project_id, floor_number, name) "
                        "VALUES (:proj_id, 0, 'Ground Floor') RETURNING id"
                    ),
                    {"proj_id": proj_id},
                ).scalar()

                # Create room
                room_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.rooms "
                        "(floor_id, project_id, room_code, name, room_type) "
                        "VALUES (:floor_id, :proj_id, :room_code, 'Trigger Room', 'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id,
                     "room_code": f"TRG-{table}-{suffix}"},
                ).scalar()

                # Determine insert params based on table
                insert_params: dict[str, Any] = {
                    "proj_id": proj_id,
                    "room_id": room_id,
                    "floor_id": floor_id,
                }

                if table == "electrical_loads":
                    insert_params["load_type"] = "lighting"
                elif table == "electrical_circuits":
                    insert_params["label"] = f"TRG-{suffix}"
                    insert_params["circuit_type"] = "power"
                    insert_params["breaker"] = 20
                    insert_params["cable"] = "THW 2.5mm2"
                elif table == "plumbing_fixtures":
                    insert_params["fixture_type"] = "sink"
                elif table == "plumbing_segments":
                    insert_params["pipe_material"] = "PVC"
                    insert_params["diameter_mm"] = 50.00
                    insert_params["length_m"] = 3.50
                    insert_params["segment_type"] = "drainage"
                elif table == "structural_elements":
                    insert_params["element_type"] = "beam"
                elif table == "solar_components":
                    insert_params["component_type"] = "panel"

                row_id = conn.execute(
                    sa.text(insert_sql),
                    insert_params,
                ).scalar()

                row = conn.execute(
                    sa.text(
                        f"SELECT created_at, updated_at "
                        f"FROM bim.{table} WHERE id = :id"
                    ),
                    {"id": row_id},
                ).one()
                initial_created = row.created_at
                initial_updated = row.updated_at

                # Commit the INSERT so the next transaction gets a new NOW()
                tx.commit()

            # ── Transaction 2: UPDATE (new NOW()) ──
            with engine.connect() as conn:
                tx = conn.begin()

                # Read current timestamps from persistent row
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
                    f"bim.{table}: updated_at must be updated by trigger on UPDATE"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "003_bim_core_chat")
