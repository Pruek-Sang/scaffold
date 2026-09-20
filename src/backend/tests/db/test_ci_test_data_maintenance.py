"""Static safety contract for bounded CI test-data retention."""

from __future__ import annotations

from pathlib import Path
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio

from src.database.maintenance.purge_ci_test_data import (
    CI_EMAIL_SUFFIX,
    CONTROL_PROJECT_CODE,
    CONTROL_PROJECT_ID,
    DELETE_OLD_EXPORTS_SQL,
    DELETE_OLD_ONE_OFF_USERS_SQL,
    DELETE_OLD_PROJECTS_SQL,
    DETACH_AI_LOGS_SQL,
    MIN_RETENTION_HOURS,
    PROTECTED_CI_EMAILS,
    parse_args,
    validate_retention_hours,
)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def seed_roles() -> AsyncIterator[list[dict[str, Any]]]:
    """Static tests do not need the repository's live database fixture."""

    yield []


_REPO_ROOT = Path(__file__).resolve().parents[4]
_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "ci-cd.yml"


def test_retention_window_has_24_hour_safety_floor() -> None:
    assert validate_retention_hours(MIN_RETENTION_HOURS) == 24
    with pytest.raises(ValueError, match="at least 24"):
        validate_retention_hours(23)


def test_cli_is_dry_run_unless_apply_is_explicit() -> None:
    assert parse_args([]).apply is False
    assert parse_args(["--apply"]).apply is True


def test_selection_uses_reserved_suffix_not_project_name() -> None:
    assert CI_EMAIL_SUFFIX == "@scaffold-ci.example.com"
    assert "right(lower(owner.email)" in DELETE_OLD_PROJECTS_SQL
    assert "project.name" not in DELETE_OLD_PROJECTS_SQL.lower()
    assert "project.status" not in DELETE_OLD_PROJECTS_SQL.lower()


def test_control_project_is_deterministic_and_excluded() -> None:
    assert str(CONTROL_PROJECT_ID) == "5dd93f66-abff-5c0a-9099-6914ee89b45a"
    assert CONTROL_PROJECT_CODE == "E2E-CONTROL"
    assert "project.code <> :control_project_code" in DELETE_OLD_PROJECTS_SQL


def test_export_retention_uses_real_export_timestamp() -> None:
    assert "export.exported_at < :cutoff" in DELETE_OLD_EXPORTS_SQL
    assert "export.created_at" not in DELETE_OLD_EXPORTS_SQL


def test_seed_and_ingest_accounts_are_protected() -> None:
    assert set(PROTECTED_CI_EMAILS) == {
        "e2e-live@scaffold-ci.example.com",
        "e2e-isolation@scaffold-ci.example.com",
        "e2e-engineer@scaffold-ci.example.com",
        "e2e-contractor@scaffold-ci.example.com",
        "rag-ingest@scaffold-ci.example.com",
    }
    assert "lower(owner.email) <> ALL(:protected_ci_emails)" in (
        DELETE_OLD_ONE_OFF_USERS_SQL
    )


def test_ai_request_logs_are_preserved_by_fk_detach() -> None:
    normalized = " ".join(DETACH_AI_LOGS_SQL.lower().split())
    assert normalized.startswith("update bim.ai_request_log")
    assert "set project_id = null" in normalized
    assert "delete from bim.ai_request_log" not in normalized


def test_cd_runs_retention_after_seed_and_before_live_tests() -> None:
    workflow = _WORKFLOW.read_text(encoding="utf-8")
    seed_position = workflow.index("- name: Seed E2E test accounts")
    purge_position = workflow.index("- name: Purge expired CI test data")
    live_position = workflow.index("RAG KNOWLEDGE INGESTION")
    assert seed_position < purge_position < live_position
    assert "purge_ci_test_data.py --apply --retention-hours 24" in workflow
