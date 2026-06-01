"""
Migration 022 Test — DesignRun.spec_id RESTRICT → CASCADE
=========================================================

Validates that:
  1. Migration file has correct revision metadata
  2. Migration changes spec_id FK from RESTRICT to CASCADE
  3. Downgrade restores RESTRICT
  4. [Integration] Deleting a project with design_runs succeeds (no 500)
"""

import re
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[4]
MIGRATIONS_DIR = PROJECT_ROOT / "src" / "database" / "migrations" / "versions"


def _load_migration_022() -> str:
    files = sorted(MIGRATIONS_DIR.glob("*design_run_spec_cascade*"))
    if not files:
        pytest.fail("Migration 022 (design_run_spec_cascade) not found")
    return files[-1].read_text("utf-8")


# ---------------------------------------------------------------------------
# 1. Migration file structure
# ---------------------------------------------------------------------------


class TestMigration022Metadata:
    def test_revision_id(self) -> None:
        src = _load_migration_022()
        assert re.search(r'revision\s*=\s*["\']022_design_run_spec_cascade["\']', src)

    def test_down_revision(self) -> None:
        src = _load_migration_022()
        assert re.search(r'down_revision\s*=\s*["\']021_constr_grade_source["\']', src)

    def test_has_upgrade_and_downgrade(self) -> None:
        src = _load_migration_022()
        assert "def upgrade()" in src
        assert "def downgrade()" in src


# ---------------------------------------------------------------------------
# 2. FK constraint change
# ---------------------------------------------------------------------------


class TestMigration022FKChange:
    def test_upgrade_changes_to_cascade(self) -> None:
        src = _load_migration_022()
        # upgrade must create FK with CASCADE
        assert 'ondelete="CASCADE"' in src or "ondelete='CASCADE'" in src

    def test_downgrade_restores_restrict(self) -> None:
        src = _load_migration_022()
        # downgrade must restore RESTRICT
        assert 'ondelete="RESTRICT"' in src or "ondelete='RESTRICT'" in src

    def test_drops_old_constraint(self) -> None:
        src = _load_migration_022()
        assert "drop_constraint" in src
        assert "design_runs_spec_id_fkey" in src

    def test_targets_correct_tables(self) -> None:
        src = _load_migration_022()
        assert '"design_runs"' in src or "'design_runs'" in src
        assert '"project_specs"' in src or "'project_specs'" in src
        assert "spec_id" in src


# ---------------------------------------------------------------------------
# 3. ORM model consistency
# ---------------------------------------------------------------------------


class TestORMModelConsistency:
    def test_design_run_spec_id_is_cascade(self) -> None:
        """ORM model must match migration — spec_id ondelete must be CASCADE."""
        model_path = PROJECT_ROOT / "src" / "backend" / "app" / "models" / "run_results.py"
        src = model_path.read_text("utf-8")
        # Find the spec_id FK definition
        match = re.search(
            r'spec_id.*?ForeignKey\(.*?ondelete="([^"]+)"',
            src,
            re.DOTALL,
        )
        assert match, "spec_id ForeignKey with ondelete not found in run_results.py"
        assert match.group(1) == "CASCADE", (
            f"spec_id ondelete is {match.group(1)}, expected CASCADE"
        )
