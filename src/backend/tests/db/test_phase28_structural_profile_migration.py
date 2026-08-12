"""Phase 28 structural profile data-migration verification."""

from __future__ import annotations

import importlib
import json
import os
import uuid
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession


pytestmark = pytest.mark.usefixtures("auto_apply_migrations")


@pytest.mark.skipif(
    not os.environ.get("DATABASE_URL") and not os.environ.get("CI"),
    reason="PostgreSQL migration proof requires the disposable CI database.",
)
@pytest.mark.asyncio
async def test_structural_profile_upgrade_downgrade_preserves_existing_rules(
    test_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise the DML migration in a rollback-only test transaction."""

    migration = importlib.import_module(
        "src.database.migrations.versions.028_structural_calculation_profile"
    )
    profile_name = "Thai Residential Building Standard 2026"
    profile_version = "2026-v1"
    original_rules: dict[str, Any] = {
        "existing_rule": {"preserve": True},
        "structural": {
            "soil_bearing_kpa_default": 95.0,
            "steel_grade": "SD40T",
        },
    }

    row = (
        await test_session.execute(
            sa.text(
                "SELECT id FROM bim.standard_profiles "
                "WHERE name = :name AND version = :version FOR UPDATE"
            ),
            {"name": profile_name, "version": profile_version},
        )
    ).first()
    if row is None:
        await test_session.execute(
            sa.text(
                "INSERT INTO bim.standard_profiles "
                "(id, name, version, rules_json, is_active) "
                "VALUES (:id, :name, :version, CAST(:rules AS jsonb), true)"
            ),
            {
                "id": str(uuid.uuid4()),
                "name": profile_name,
                "version": profile_version,
                "rules": json.dumps(original_rules),
            },
        )
    else:
        await test_session.execute(
            sa.text(
                "UPDATE bim.standard_profiles "
                "SET rules_json = CAST(:rules AS jsonb) "
                "WHERE id = :id"
            ),
            {"id": row.id, "rules": json.dumps(original_rules)},
        )
    await test_session.flush()

    def _run_upgrade(sync_session: Any) -> None:
        monkeypatch.setattr(
            migration.op,
            "get_bind",
            lambda: sync_session.connection(),
        )
        migration.upgrade()

    await test_session.run_sync(_run_upgrade)
    upgraded = (
        await test_session.execute(
            sa.text(
                "SELECT rules_json FROM bim.standard_profiles "
                "WHERE name = :name AND version = :version"
            ),
            {"name": profile_name, "version": profile_version},
        )
    ).scalar_one()

    assert upgraded["_migration_028_rules_backup"] == original_rules
    assert upgraded["existing_rule"] == {"preserve": True}
    assert upgraded["structural"]["soil_bearing_kpa_default"] == 95.0
    assert upgraded["structural"]["steel_grade"] == "SD40T"
    assert upgraded["structural"]["concrete_grade_ksc"] == 240.0
    assert upgraded["structural"]["load_combinations"][
        "strength_dead_live"
    ] == {"dead_factor": 1.2, "live_factor": 1.6}

    def _run_downgrade(sync_session: Any) -> None:
        monkeypatch.setattr(
            migration.op,
            "get_bind",
            lambda: sync_session.connection(),
        )
        migration.downgrade()

    await test_session.run_sync(_run_downgrade)
    restored = (
        await test_session.execute(
            sa.text(
                "SELECT rules_json FROM bim.standard_profiles "
                "WHERE name = :name AND version = :version"
            ),
            {"name": profile_name, "version": profile_version},
        )
    ).scalar_one()

    assert restored == original_rules
