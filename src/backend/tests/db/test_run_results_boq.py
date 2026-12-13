"""
Phase 5 Migration Tests — Run/Results/BOQ (6 tables + Phase 4 FK additions)
=============================================================================
Validates:
   1. Migration file structure and revision metadata
   2. All 6 Phase 5 tables exist with correct columns
   3. All indexes and FK constraints exist
   4. Phase 4 FK additions (design_run_id → bim.design_runs.id)
   5. FK enforcement (CASCADE, RESTRICT, SET NULL behavior)
   6. Insert/select round-trip with real data
   7. [Integration] Migration can upgrade/downgrade against live test DB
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
    """Read the Phase 5 migration file and return its source text."""
    migration_files = sorted(MIGRATIONS_DIR.glob("*run_results_boq*"))
    if not migration_files:
        pytest.fail(f"No Phase 5 migration files found in {MIGRATIONS_DIR}")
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

    def test_down_revision_phase_4(self) -> None:
        """Migration must reference Phase 4 as down_revision."""
        src = load_migration_source()
        assert "004_discipline_runtime" in src, \
            "down_revision must point to Phase 4 discipline_runtime migration"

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

    # --- design_runs --------------------------------------------------------

    def test_design_runs_table_exists(self) -> None:
        """Migration must create bim.design_runs."""
        src = load_migration_source()
        assert "'design_runs'" in src or "design_runs" in src

    def test_design_runs_columns(self) -> None:
        """design_runs must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "project_id", "spec_id", "standard_profile_id", "price_book_id",
            "status", "input_snapshot", "result_summary",
            "started_at", "finished_at", "created_by", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: design_runs.{col}"

    def test_design_runs_fk(self) -> None:
        """design_runs must have FKs to projects, project_specs, standard_profiles, price_books, users."""
        src = load_migration_source()
        assert "bim.projects.id" in src
        assert "bim.project_specs.id" in src
        assert "bim.standard_profiles.id" in src
        assert "bim.price_books.id" in src
        assert "admin.users.id" in src

    def test_design_runs_on_delete(self) -> None:
        """design_runs must use correct ON DELETE for each FK."""
        src = load_migration_source()
        # project_id → CASCADE
        assert "ondelete=\"CASCADE\"" in src or "ondelete='CASCADE'" in src
        # spec_id → RESTRICT (original migration 005; changed to CASCADE by migration 022)
        assert "ondelete=\"RESTRICT\"" in src or "ondelete='RESTRICT'" in src
        # standard_profile_id → RESTRICT
        # price_book_id → SET NULL
        assert "ondelete=\"SET NULL\"" in src or "ondelete='SET NULL'" in src

    def test_design_runs_indexes(self) -> None:
        """design_runs must have index on (project_id, created_at)."""
        src = load_migration_source()
        assert "ix_bim_design_runs_project_id_created_at" in src

    # --- calc_results -------------------------------------------------------

    def test_calc_results_table_exists(self) -> None:
        """Migration must create bim.calc_results."""
        src = load_migration_source()
        assert "'calc_results'" in src or "calc_results" in src

    def test_calc_results_columns(self) -> None:
        """calc_results must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "design_run_id", "project_id", "room_id", "floor_id",
            "discipline", "calculator_name",
            "source_table", "source_id",
            "input_data", "output_data", "warnings",
            "duration_ms", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: calc_results.{col}"

    def test_calc_results_indexes(self) -> None:
        """calc_results must have compound indexes."""
        src = load_migration_source()
        assert "ix_bim_calc_results_design_run_id_discipline" in src
        assert "ix_bim_calc_results_source_table_source_id" in src

    # --- validation_results -------------------------------------------------

    def test_validation_results_table_exists(self) -> None:
        """Migration must create bim.validation_results."""
        src = load_migration_source()
        assert "'validation_results'" in src or "validation_results" in src

    def test_validation_results_columns(self) -> None:
        """validation_results must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "design_run_id", "project_id", "validation_rule_id",
            "result", "source_table", "source_id",
            "details", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: validation_results.{col}"

    def test_validation_results_fk_restrict(self) -> None:
        """validation_results must have FK to validation_rules with RESTRICT."""
        src = load_migration_source()
        assert "bim.validation_rules.id" in src
        assert "ondelete=\"RESTRICT\"" in src or "ondelete='RESTRICT'" in src

    def test_validation_results_indexes(self) -> None:
        """validation_results must have index on design_run_id."""
        src = load_migration_source()
        assert "ix_bim_validation_results_design_run_id" in src

    # --- design_artifacts ---------------------------------------------------

    def test_design_artifacts_table_exists(self) -> None:
        """Migration must create bim.design_artifacts."""
        src = load_migration_source()
        assert "'design_artifacts'" in src or "design_artifacts" in src

    def test_design_artifacts_columns(self) -> None:
        """design_artifacts must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "design_run_id", "artifact_type", "format",
            "content", "file_path", "file_size_bytes", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: design_artifacts.{col}"

    # --- boq_items ----------------------------------------------------------

    def test_boq_items_table_exists(self) -> None:
        """Migration must create bim.boq_items."""
        src = load_migration_source()
        assert "'boq_items'" in src or "boq_items" in src

    def test_boq_items_columns(self) -> None:
        """boq_items must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "design_run_id", "project_id", "catalog_entry_id", "price_book_id",
            "discipline", "section", "description",
            "quantity", "unit", "unit_price_thb", "total_price_thb",
            "source_table", "source_id", "price_snapshot", "created_at",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: boq_items.{col}"

    def test_boq_items_indexes(self) -> None:
        """boq_items must have index on design_run_id."""
        src = load_migration_source()
        assert "ix_bim_boq_items_design_run_id" in src

    # --- quantity_traces ----------------------------------------------------

    def test_quantity_traces_table_exists(self) -> None:
        """Migration must create bim.quantity_traces."""
        src = load_migration_source()
        assert "'quantity_traces'" in src or "quantity_traces" in src

    def test_quantity_traces_columns(self) -> None:
        """quantity_traces must have all required columns."""
        src = load_migration_source()
        required_cols = [
            "boq_item_id", "calc_result_id", "room_id",
            "quantity", "unit",
        ]
        for col in required_cols:
            assert col in src, f"Missing column: quantity_traces.{col}"

    # --- Phase 4 FK additions -----------------------------------------------

    def test_phase_4_fk_additions_present(self) -> None:
        """Migration must add FK constraints to Phase 4 design_run_id columns."""
        src = load_migration_source()
        assert "fk_electrical_loads_design_run_id" in src
        assert "fk_electrical_circuits_design_run_id" in src
        assert "fk_plumbing_fixtures_design_run_id" in src
        assert "fk_plumbing_segments_design_run_id" in src
        assert "fk_structural_elements_design_run_id" in src
        assert "fk_solar_components_design_run_id" in src

    def test_phase_4_fk_set_null(self) -> None:
        """Phase 4 FK additions must use ON DELETE SET NULL."""
        src = load_migration_source()
        # Count SET NULL occurrences for the 6 discipline FK additions
        set_null_count = src.count("ondelete=\"SET NULL\"")
        # There should be at least 7 (price_book_id in design_runs +
        # created_by in design_runs + 6 discipline FKs)
        assert set_null_count >= 7, \
            f"Expected at least 7 SET NULL FKs, found {set_null_count}"

    # --- downgrade ordering -------------------------------------------------

    def test_downgrade_drops_fks_first(self) -> None:
        """downgrade() must drop Phase 4 FK constraints before tables."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        fk_drops = [
            "fk_electrical_loads_design_run_id",
            "fk_electrical_circuits_design_run_id",
            "fk_plumbing_fixtures_design_run_id",
            "fk_plumbing_segments_design_run_id",
            "fk_structural_elements_design_run_id",
            "fk_solar_components_design_run_id",
        ]
        for fk_name in fk_drops:
            assert fk_name in downgrade_section, \
                f"downgrade() must drop FK constraint: {fk_name}"

        # FK drops should appear before table drops in the downgrade
        first_fk_pos = len(downgrade_section)
        first_table_pos = len(downgrade_section)
        for fk_name in fk_drops:
            pos = downgrade_section.find(fk_name)
            if pos != -1 and pos < first_fk_pos:
                first_fk_pos = pos
        for table in [
            "quantity_traces", "boq_items", "design_artifacts",
            "validation_results", "calc_results", "design_runs",
        ]:
            pos = downgrade_section.find(f"drop_table(\"{table}\"")
            if pos == -1:
                pos = downgrade_section.find(f"drop_table('{table}'")
            if pos != -1 and pos < first_table_pos:
                first_table_pos = pos
        assert first_fk_pos < first_table_pos, \
            "FK constraints must be dropped BEFORE tables in downgrade()"

    def test_downgrade_reverse_dependency_order(self) -> None:
        """downgrade() must drop tables in reverse dependency order."""
        src = load_migration_source()
        downgrade_section = src.split("def downgrade")[1] if "def downgrade" in src else ""
        assert downgrade_section, "Could not find downgrade() function"

        expected_order = [
            "quantity_traces",
            "boq_items",
            "design_artifacts",
            "validation_results",
            "calc_results",
            "design_runs",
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
    Run the Phase 5 migration against a live PostgreSQL database.
    Tests upgrade then downgrade for reversibility, and verifies
    table structure, constraints, and data round-trips.

    Requires:
      - DATABASE_URL env var set to a test database
      - alembic installed
      - psycopg2 installed (for sync Alembic)
    """

    alembic_cfg: Any
    sync_url: Any

    @pytest.fixture(scope="class", autouse=True)
    def _setup_alembic_cfg(self) -> Any:
        """Keep the downgrade checks, then restore an initially current test schema."""
        import alembic.config
        from alembic import command
        from alembic.migration import MigrationContext
        from alembic.script import ScriptDirectory
        import sqlalchemy as sa
        alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
        assert Path(alembic_cfg_path).exists(), \
            f"alembic.ini not found at {alembic_cfg_path}"
        cfg = alembic.config.Config(alembic_cfg_path)
        cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
        type(self).alembic_cfg = cfg
        # Explicitly select the synchronous driver pinned by this project.
        url = sa.engine.make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+psycopg2")
        type(self).sync_url = url
        engine = sa.create_engine(url)
        try:
            with engine.connect() as conn:
                initial = MigrationContext.configure(conn).get_current_revision()
            head = ScriptDirectory.from_config(cfg).get_current_head()
            try:
                yield
            finally:
                if initial is not None and initial == head:
                    command.upgrade(cfg, "head")
                    with engine.connect() as conn:
                        assert MigrationContext.configure(conn).get_current_revision() == initial
        finally:
            engine.dispose()

    def test_upgrade_head(self) -> None:
        """Apply all migrations up to head — must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")

    def test_downgrade_phase_4(self) -> None:
        """Rollback to Phase 4 — must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_upgrade_downgrade_cycle(self) -> None:
        """Full upgrade to head -> downgrade to Phase 4 must succeed."""
        from alembic import command
        command.upgrade(self.alembic_cfg, "head")
        command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_verify_tables_after_upgrade(self) -> None:
        """After upgrade, verify all 6 Phase 5 tables exist with columns."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                # Check Phase 5 tables exist
                tables = conn.execute(
                    sa.text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'bim' AND table_name IN "
                        "('design_runs', 'calc_results', 'validation_results', "
                        "'design_artifacts', 'boq_items', 'quantity_traces')"
                    )
                ).fetchall()
                table_names = {row[0] for row in tables}
                expected = {
                    "design_runs", "calc_results", "validation_results",
                    "design_artifacts", "boq_items", "quantity_traces",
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
                    ("design_runs", "status", "character varying"),
                    ("design_runs", "input_snapshot", "jsonb"),
                    ("calc_results", "discipline", "character varying"),
                    ("calc_results", "calculator_name", "character varying"),
                    ("calc_results", "source_table", "character varying"),
                    ("calc_results", "source_id", "uuid"),
                    ("calc_results", "warnings", "jsonb"),
                    ("calc_results", "duration_ms", "integer"),
                    ("validation_results", "result", "character varying"),
                    ("validation_results", "source_table", "character varying"),
                    ("validation_results", "source_id", "uuid"),
                    ("validation_results", "details", "jsonb"),
                    ("design_artifacts", "artifact_type", "character varying"),
                    ("design_artifacts", "format", "character varying"),
                    ("design_artifacts", "file_size_bytes", "bigint"),
                    ("boq_items", "discipline", "character varying"),
                    ("boq_items", "section", "character varying"),
                    ("boq_items", "unit_price_thb", "double precision"),
                    ("boq_items", "total_price_thb", "double precision"),
                    ("boq_items", "source_table", "character varying"),
                    ("boq_items", "source_id", "uuid"),
                    ("boq_items", "price_snapshot", "jsonb"),
                    ("quantity_traces", "boq_item_id", "uuid"),
                    ("quantity_traces", "calc_result_id", "uuid"),
                    ("quantity_traces", "room_id", "uuid"),
                    ("quantity_traces", "quantity", "double precision"),
                ]
                for table, column, expected_type in key_checks:
                    actual = col_map.get((table, column))
                    assert actual is not None, \
                        f"Column bim.{table}.{column} not found"
                    assert actual[0] == expected_type, \
                        f"bim.{table}.{column}: expected type {expected_type}, got {actual[0]}"
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_verify_phase_4_fk_additions(self) -> None:
        """Verify Phase 4 FK constraints were added after upgrade."""
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                # Check FK constraints exist
                fks = conn.execute(
                    sa.text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conname LIKE 'fk_%%_design_run_id' "
                        "AND connamespace = (SELECT oid FROM pg_namespace "
                        "WHERE nspname = 'bim')"
                    )
                ).fetchall()
                fk_names = {row[0] for row in fks}
                expected_fks = {
                    "fk_electrical_loads_design_run_id",
                    "fk_electrical_circuits_design_run_id",
                    "fk_plumbing_fixtures_design_run_id",
                    "fk_plumbing_segments_design_run_id",
                    "fk_structural_elements_design_run_id",
                    "fk_solar_components_design_run_id",
                }
                for fk_name in expected_fks:
                    assert fk_name in fk_names, \
                        f"FK constraint {fk_name} not found after upgrade"
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_insert_select_round_trip(self) -> None:
        """Insert test data into all 6 Phase 5 tables and verify round-trip."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        engine = sa.create_engine(self.sync_url)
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
                        "email": f"phase5_{suffix}@test.com",
                        "pwd": "hash_placeholder",
                        "name": "Phase 5 Test User",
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
                        "code": f"P5-TEST-{suffix}",
                        "name": "Phase 5 Test Project",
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
                        "room_code": "P5-LR-01",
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
                standard_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.standard_profiles "
                        "(name, version, rules_json) "
                        "VALUES (:name, '1.0', '{}') RETURNING id"
                    ),
                    {"name": f"P5-Standard-{suffix}"},
                ).scalar()

                # 7. Create price book
                pb_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.price_books "
                        "(name, version, effective_from) "
                        "VALUES (:name, '1.0', '2026-01-01') RETURNING id"
                    ),
                    {"name": f"P5-PriceBook-{suffix}"},
                ).scalar()

                # 8. Create catalog entry
                cat_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.catalog_entries "
                        "(kind, code, name, unit, discipline) "
                        "VALUES (:kind, :code, :name, 'ea', 'electrical') RETURNING id"
                    ),
                    {
                        "kind": "load",
                        "code": f"P5-CAT-{suffix}",
                        "name": "Test Receptacle",
                    },
                ).scalar()

                # 9. Create design run
                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, price_book_id, "
                        "status, input_snapshot, created_by) "
                        "VALUES (:proj_id, :spec_id, :std_id, :pb_id, "
                        "'pending', '{}', :created_by) RETURNING id"
                    ),
                    {
                        "proj_id": proj_id,
                        "spec_id": spec_id,
                        "std_id": standard_id,
                        "pb_id": pb_id,
                        "created_by": user_id,
                    },
                ).scalar()

                # 10. Insert a calc result
                calc_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.calc_results "
                        "(design_run_id, project_id, room_id, floor_id, "
                        "discipline, calculator_name, source_table, source_id, "
                        "input_data, output_data, warnings, duration_ms) "
                        "VALUES (:run_id, :proj_id, :room_id, :floor_id, "
                        ":disc, :calc_name, :src_table, :src_id, "
                        "'{}', '{\"result\": 42}', '[]', 150) RETURNING id"
                    ),
                    {
                        "run_id": run_id,
                        "proj_id": proj_id,
                        "room_id": room_id,
                        "floor_id": floor_id,
                        "disc": "electrical",
                        "calc_name": "load_calculator",
                        "src_table": "electrical_loads",
                        "src_id": "00000000-0000-0000-0000-000000000001",
                    },
                ).scalar()

                # 11. Insert a validation result
                # First need a validation rule
                vr_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.validation_rules "
                        "(standard_profile_id, rule_code, description, severity) "
                        "VALUES (:std_id, 'V001', 'Test rule', 'error') RETURNING id"
                    ),
                    {"std_id": standard_id},
                ).scalar()

                val_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.validation_results "
                        "(design_run_id, project_id, validation_rule_id, "
                        "result, source_table, source_id) "
                        "VALUES (:run_id, :proj_id, :vr_id, "
                        "'pass', 'calc_results', :src_id) RETURNING id"
                    ),
                    {
                        "run_id": run_id,
                        "proj_id": proj_id,
                        "vr_id": vr_id,
                        "src_id": calc_id,
                    },
                ).scalar()

                # 12. Insert a design artifact
                art_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_artifacts "
                        "(design_run_id, artifact_type, format, content) "
                        "VALUES (:run_id, 'sld', 'json', "
                        "'{\"nodes\": []}') RETURNING id"
                    ),
                    {"run_id": run_id},
                ).scalar()

                # 13. Insert a BOQ item
                boq_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.boq_items "
                        "(design_run_id, project_id, catalog_entry_id, "
                        "discipline, description, quantity, unit, "
                        "unit_price_thb, total_price_thb, "
                        "source_table, source_id) "
                        "VALUES (:run_id, :proj_id, :cat_id, "
                        "'electrical', 'Test item', 10.0, 'ea', "
                        "150.0, 1500.0, "
                        "'calc_results', :src_id) RETURNING id"
                    ),
                    {
                        "run_id": run_id,
                        "proj_id": proj_id,
                        "cat_id": cat_id,
                        "src_id": calc_id,
                    },
                ).scalar()

                # 14. Insert a quantity trace
                qt_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.quantity_traces "
                        "(boq_item_id, calc_result_id, room_id, quantity, unit) "
                        "VALUES (:boq_id, :calc_id, :room_id, 10.0, 'ea') RETURNING id"
                    ),
                    {
                        "boq_id": boq_id,
                        "calc_id": calc_id,
                        "room_id": room_id,
                    },
                ).scalar()

                tx.commit()

                # Read back and verify
                with conn.begin():
                    # Verify design_run
                    run = conn.execute(
                        sa.text(
                            "SELECT status, input_snapshot "
                            "FROM bim.design_runs WHERE id = :id"
                        ),
                        {"id": run_id},
                    ).one()
                    assert run.status == "pending"

                    # Verify calc_result
                    calc = conn.execute(
                        sa.text(
                            "SELECT discipline, calculator_name, duration_ms "
                            "FROM bim.calc_results WHERE id = :id"
                        ),
                        {"id": calc_id},
                    ).one()
                    assert calc.discipline == "electrical"
                    assert calc.calculator_name == "load_calculator"
                    assert calc.duration_ms == 150

                    # Verify validation result
                    val = conn.execute(
                        sa.text(
                            "SELECT result FROM bim.validation_results "
                            "WHERE id = :id"
                        ),
                        {"id": val_id},
                    ).one()
                    assert val.result == "pass"

                    # Verify design artifact
                    art = conn.execute(
                        sa.text(
                            "SELECT artifact_type, format "
                            "FROM bim.design_artifacts WHERE id = :id"
                        ),
                        {"id": art_id},
                    ).one()
                    assert art.artifact_type == "sld"
                    assert art.format == "json"

                    # Verify BOQ item
                    boq = conn.execute(
                        sa.text(
                            "SELECT discipline, quantity, unit_price_thb, "
                            "total_price_thb "
                            "FROM bim.boq_items WHERE id = :id"
                        ),
                        {"id": boq_id},
                    ).one()
                    assert boq.discipline == "electrical"
                    assert boq.quantity == 10.0
                    assert boq.unit_price_thb == 150.0
                    assert boq.total_price_thb == 1500.0

                    # Verify quantity trace
                    qt = conn.execute(
                        sa.text(
                            "SELECT quantity, unit "
                            "FROM bim.quantity_traces WHERE id = :id"
                        ),
                        {"id": qt_id},
                    ).one()
                    assert qt.quantity == 10.0
                    assert qt.unit == "ea"

        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_fk_cascade_design_run(self) -> None:
        """Verify ON DELETE CASCADE on calc_results.design_run_id."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Cascade Test') RETURNING id"
                    ),
                    {"email": f"cascade_p5_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Cascade Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"CAS-P5-{suffix}"},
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

                # Insert a calc_result under this run
                calc_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.calc_results "
                        "(design_run_id, project_id, room_id, floor_id, "
                        "discipline, calculator_name, source_table, source_id) "
                        "VALUES (:run_id, :proj_id, :room_id, :floor_id, "
                        "'structural', 'beam_calc', 'structural_elements', "
                        "'00000000-0000-0000-0000-000000000001') RETURNING id"
                    ),
                    {
                        "run_id": run_id, "proj_id": proj_id,
                        "room_id": room_id, "floor_id": floor_id,
                    },
                ).scalar()

                assert calc_id is not None
                # Delete design run — calc_results should cascade
                conn.execute(
                    sa.text("DELETE FROM bim.design_runs WHERE id = :id"),
                    {"id": run_id},
                )

                # Verify calc_results are gone
                results = conn.execute(
                    sa.text(
                        "SELECT COUNT(*) FROM bim.calc_results "
                        "WHERE design_run_id = :run_id"
                    ),
                    {"run_id": run_id},
                ).scalar()
                assert results == 0, \
                    "CASCADE delete did not remove calc_results"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_fk_restrict_validation_rule(self) -> None:
        """Verify ON DELETE RESTRICT on validation_results.validation_rule_id."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Restrict Test') RETURNING id"
                    ),
                    {"email": f"restrict_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Restrict Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"RST-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'RST-01', 'Restrict Room', "
                        "'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()
                assert room_id is not None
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
                        "VALUES ('Restrict Std', '1.0', '{}') RETURNING id"
                    ),
                ).scalar()
                vr_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.validation_rules "
                        "(standard_profile_id, rule_code, description, severity) "
                        "VALUES (:std_id, 'R001', 'Restrict rule', 'error') RETURNING id"
                    ),
                    {"std_id": std_id},
                ).scalar()
                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, status) "
                        "VALUES (:proj_id, :spec_id, :std_id, 'pending') RETURNING id"
                    ),
                    {"proj_id": proj_id, "spec_id": spec_id, "std_id": std_id},
                ).scalar()

                # Insert a validation result
                conn.execute(
                    sa.text(
                        "INSERT INTO bim.validation_results "
                        "(design_run_id, project_id, validation_rule_id, "
                        "result, source_table, source_id) "
                        "VALUES (:run_id, :proj_id, :vr_id, "
                        "'pass', 'calc_results', "
                        "'00000000-0000-0000-0000-000000000001')"
                    ),
                    {"run_id": run_id, "proj_id": proj_id, "vr_id": vr_id},
                )

                # Try deleting the validation rule — must fail with RESTRICT
                with pytest.raises(Exception, match="violates foreign key|update or delete on"):
                    conn.execute(
                        sa.text(
                            "DELETE FROM bim.validation_rules WHERE id = :id"
                        ),
                        {"id": vr_id},
                    )

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_fk_set_null_price_book(self) -> None:
        """Verify ON DELETE SET NULL on design_runs.price_book_id."""
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'SetNull Test') RETURNING id"
                    ),
                    {"email": f"setnull_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'SetNull Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"SN-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'SN-01', 'SetNull Room', "
                        "'living') RETURNING id"
                    ),
                    {"floor_id": floor_id, "proj_id": proj_id},
                ).scalar()
                assert room_id is not None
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
                        "VALUES ('SetNull Std', '1.0', '{}') RETURNING id"
                    ),
                ).scalar()
                pb_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.price_books "
                        "(name, version, effective_from) "
                        "VALUES ('SN Book', '1.0', '2026-01-01') RETURNING id"
                    ),
                ).scalar()

                # Create a design run WITH a price_book_id
                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, price_book_id, status) "
                        "VALUES (:proj_id, :spec_id, :std_id, :pb_id, 'pending') RETURNING id"
                    ),
                    {
                        "proj_id": proj_id, "spec_id": spec_id,
                        "std_id": std_id, "pb_id": pb_id,
                    },
                ).scalar()

                # Delete the price book — design_run.price_book_id should SET NULL
                conn.execute(
                    sa.text("DELETE FROM bim.price_books WHERE id = :id"),
                    {"id": pb_id},
                )

                # Verify price_book_id is now NULL
                pb_ref = conn.execute(
                    sa.text(
                        "SELECT price_book_id FROM bim.design_runs "
                        "WHERE id = :id"
                    ),
                    {"id": run_id},
                ).scalar()
                assert pb_ref is None, \
                    "SET NULL did not nullify price_book_id"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")

    def test_fk_set_null_discipline_design_run(self) -> None:
        """
        Verify ON DELETE SET NULL on Phase 4 discipline FKs.
        Deleting a design run must set design_run_id to NULL on discipline rows.
        """
        import random
        import sqlalchemy as sa
        from alembic import command

        command.upgrade(self.alembic_cfg, "head")

        suffix = str(random.randint(10000, 99999))

        engine = sa.create_engine(self.sync_url)
        try:
            with engine.connect() as conn:
                tx = conn.begin()

                user_id = conn.execute(
                    sa.text(
                        "INSERT INTO admin.users "
                        "(email, password_hash, display_name) "
                        "VALUES (:email, 'hash', 'Disc SetNull Test') RETURNING id"
                    ),
                    {"email": f"disc_sn_{suffix}@test.com"},
                ).scalar()
                proj_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.projects "
                        "(owner_id, code, name) "
                        "VALUES (:owner_id, :code, 'Disc SetNull Test') RETURNING id"
                    ),
                    {"owner_id": user_id, "code": f"DSN-{suffix}"},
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
                        "VALUES (:floor_id, :proj_id, 'DSN-01', 'Disc SetNull', "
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
                        "VALUES ('Disc SN Std', '1.0', '{}') RETURNING id"
                    ),
                ).scalar()

                # Create design run
                run_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.design_runs "
                        "(project_id, spec_id, standard_profile_id, status) "
                        "VALUES (:proj_id, :spec_id, :std_id, 'pending') RETURNING id"
                    ),
                    {"proj_id": proj_id, "spec_id": spec_id, "std_id": std_id},
                ).scalar()

                # Insert an electrical_load WITH design_run_id
                load_id = conn.execute(
                    sa.text(
                        "INSERT INTO bim.electrical_loads "
                        "(project_id, room_id, floor_id, design_run_id, load_type) "
                        "VALUES (:proj_id, :room_id, :floor_id, :run_id, 'lighting') RETURNING id"
                    ),
                    {
                        "proj_id": proj_id, "room_id": room_id,
                        "floor_id": floor_id, "run_id": run_id,
                    },
                ).scalar()

                # Delete design run — electrical_loads.design_run_id should SET NULL
                conn.execute(
                    sa.text("DELETE FROM bim.design_runs WHERE id = :id"),
                    {"id": run_id},
                )

                # Verify design_run_id is NULL
                dr_id = conn.execute(
                    sa.text(
                        "SELECT design_run_id FROM bim.electrical_loads "
                        "WHERE id = :id"
                    ),
                    {"id": load_id},
                ).scalar()
                assert dr_id is None, \
                    "SET NULL did not nullify design_run_id on electrical_loads"

                tx.rollback()
        finally:
            engine.dispose()
            command.downgrade(self.alembic_cfg, "004_discipline_runtime")
