"""Bounded retention for production CI test data.

The command is intentionally dry-run by default. Mutations require ``--apply``
and are limited to owners in the reserved CI email domain. User project data is
never selected by project name or status.

Usage::

    python src/database/maintenance/purge_ci_test_data.py
    python src/database/maintenance/purge_ci_test_data.py --apply --retention-hours 24
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

_SRC_ROOT = str(Path(__file__).resolve().parents[2])
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from shared.utils.db_url import normalize_database_url_for_asyncpg  # noqa: E402

CI_EMAIL_SUFFIX = "@scaffold-ci.example.com"
MIN_RETENTION_HOURS = 24
CONTROL_PROJECT_CODE = "E2E-CONTROL"
CONTROL_PROJECT_NAME = "E2E Retention Control"
CONTROL_OWNER_EMAIL = "e2e-live@scaffold-ci.example.com"
CONTROL_PROJECT_NAMESPACE = uuid.UUID("f6beec09-b0f5-5f17-895d-ddcc9cc70adc")
CONTROL_PROJECT_ID = uuid.uuid5(CONTROL_PROJECT_NAMESPACE, CONTROL_PROJECT_CODE)

PROTECTED_CI_EMAILS: tuple[str, ...] = (
    "e2e-live@scaffold-ci.example.com",
    "e2e-isolation@scaffold-ci.example.com",
    "e2e-engineer@scaffold-ci.example.com",
    "e2e-contractor@scaffold-ci.example.com",
    "rag-ingest@scaffold-ci.example.com",
)

_CI_OWNER_PREDICATE = (
    "right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix"
)
_OLD_CI_PROJECT_PREDICATE = f"""
    {_CI_OWNER_PREDICATE}
    AND project.created_at < :cutoff
    AND project.code <> :control_project_code
"""

COUNT_SQL: dict[str, str] = {
    "expired_sessions": """
        SELECT count(*)
        FROM admin.auth_sessions AS session
        JOIN admin.users AS owner ON owner.id = session.user_id
        WHERE right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
          AND session.expires_at < now()
    """,
    "old_exports": """
        SELECT count(*)
        FROM bim.exports AS export
        JOIN bim.projects AS project ON project.id = export.project_id
        JOIN admin.users AS owner ON owner.id = project.owner_id
        WHERE right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
          AND export.exported_at < :cutoff
    """,
    "old_projects": f"""
        SELECT count(*)
        FROM bim.projects AS project
        JOIN admin.users AS owner ON owner.id = project.owner_id
        WHERE {_OLD_CI_PROJECT_PREDICATE}
    """,
    "detached_ai_logs": f"""
        SELECT count(*)
        FROM bim.ai_request_log AS log
        WHERE log.project_id IN (
            SELECT project.id
            FROM bim.projects AS project
            JOIN admin.users AS owner ON owner.id = project.owner_id
            WHERE {_OLD_CI_PROJECT_PREDICATE}
        )
    """,
    "old_one_off_users": """
        SELECT count(*)
        FROM admin.users AS owner
        WHERE right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
          AND owner.created_at < :cutoff
          AND lower(owner.email) <> ALL(:protected_ci_emails)
          AND NOT EXISTS (
              SELECT 1
              FROM bim.projects AS retained_project
              WHERE retained_project.owner_id = owner.id
                AND NOT (
                    retained_project.created_at < :cutoff
                    AND retained_project.code <> :control_project_code
                )
          )
          AND NOT EXISTS (
              SELECT 1
              FROM bim.project_members AS member
              JOIN bim.projects AS member_project
                ON member_project.id = member.project_id
              JOIN admin.users AS member_project_owner
                ON member_project_owner.id = member_project.owner_id
              WHERE member.user_id = owner.id
                AND NOT (
                    right(
                        lower(member_project_owner.email),
                        length(:ci_email_suffix)
                    ) = :ci_email_suffix
                    AND member_project.created_at < :cutoff
                    AND member_project.code <> :control_project_code
                )
          )
    """,
}

DELETE_EXPIRED_SESSIONS_SQL = """
    DELETE FROM admin.auth_sessions AS session
    USING admin.users AS owner
    WHERE session.user_id = owner.id
      AND right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
      AND session.expires_at < now()
    RETURNING session.id
"""

DELETE_OLD_EXPORTS_SQL = """
    DELETE FROM bim.exports AS export
    USING bim.projects AS project, admin.users AS owner
    WHERE export.project_id = project.id
      AND project.owner_id = owner.id
      AND right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
      AND export.exported_at < :cutoff
    RETURNING export.id
"""

DETACH_AI_LOGS_SQL = f"""
    UPDATE bim.ai_request_log AS log
    SET project_id = NULL
    WHERE log.project_id IN (
        SELECT project.id
        FROM bim.projects AS project
        JOIN admin.users AS owner ON owner.id = project.owner_id
        WHERE {_OLD_CI_PROJECT_PREDICATE}
    )
    RETURNING log.id
"""

DELETE_OLD_PROJECTS_SQL = f"""
    DELETE FROM bim.projects AS project
    USING admin.users AS owner
    WHERE project.owner_id = owner.id
      AND {_OLD_CI_PROJECT_PREDICATE}
    RETURNING project.id
"""

DELETE_OLD_ONE_OFF_USERS_SQL = """
    DELETE FROM admin.users AS owner
    WHERE right(lower(owner.email), length(:ci_email_suffix)) = :ci_email_suffix
      AND owner.created_at < :cutoff
      AND lower(owner.email) <> ALL(:protected_ci_emails)
      AND NOT EXISTS (
          SELECT 1 FROM bim.projects AS project WHERE project.owner_id = owner.id
      )
      AND NOT EXISTS (
          SELECT 1 FROM bim.project_members AS member WHERE member.user_id = owner.id
      )
    RETURNING owner.id
"""


def validate_retention_hours(value: int) -> int:
    """Reject destructive retention windows shorter than the safety floor."""

    if value < MIN_RETENTION_HOURS:
        raise ValueError(
            f"retention-hours must be at least {MIN_RETENTION_HOURS}; got {value}"
        )
    return value


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply bounded CI-data deletion. Without this flag the command is read-only.",
    )
    parser.add_argument(
        "--retention-hours",
        type=int,
        default=MIN_RETENTION_HOURS,
        help=f"Retain CI data newer than this many hours (minimum {MIN_RETENTION_HOURS}).",
    )
    args = parser.parse_args(argv)
    validate_retention_hours(args.retention_hours)
    return args


def _query_params(cutoff: datetime) -> dict[str, Any]:
    return {
        "ci_email_suffix": CI_EMAIL_SUFFIX,
        "control_project_code": CONTROL_PROJECT_CODE,
        "cutoff": cutoff,
        "protected_ci_emails": list(PROTECTED_CI_EMAILS),
    }


async def _database_size_bytes(session: AsyncSession) -> int:
    result = await session.execute(
        text("SELECT pg_database_size(current_database())")
    )
    return int(result.scalar_one())


async def _control_project_state(session: AsyncSession) -> dict[str, Any]:
    result = await session.execute(
        text(
            """
            SELECT project.id, project.owner_id, project.status, lower(owner.email)
            FROM bim.projects AS project
            JOIN admin.users AS owner ON owner.id = project.owner_id
            WHERE project.code = :control_project_code
            """
        ),
        {"control_project_code": CONTROL_PROJECT_CODE},
    )
    row = result.one_or_none()
    if row is None:
        return {"exists": False}
    return {
        "exists": True,
        "id": str(row[0]),
        "owner_is_expected": row[3] == CONTROL_OWNER_EMAIL,
        "status": row[2],
    }


async def inspect_candidates(
    session: AsyncSession,
    *,
    cutoff: datetime,
) -> dict[str, Any]:
    """Return candidate counts without mutating data."""

    params = _query_params(cutoff)
    counts: dict[str, int] = {}
    for key, statement in COUNT_SQL.items():
        result = await session.execute(text(statement), params)
        counts[key] = int(result.scalar_one())
    return {
        "database_size_bytes": await _database_size_bytes(session),
        "candidates": counts,
        "control_project": await _control_project_state(session),
    }


async def _execute_stage(
    session: AsyncSession,
    statement: str,
    params: dict[str, Any],
) -> int:
    result = await session.execute(text(statement), params)
    affected = len(result.fetchall())
    await session.commit()
    return affected


async def _ensure_control_project(session: AsyncSession) -> str:
    owner_result = await session.execute(
        text("SELECT id FROM admin.users WHERE lower(email) = :email"),
        {"email": CONTROL_OWNER_EMAIL},
    )
    owner_id = owner_result.scalar_one_or_none()
    if owner_id is None:
        raise RuntimeError(
            f"Required seeded owner {CONTROL_OWNER_EMAIL} does not exist"
        )

    project_result = await session.execute(
        text(
            """
            SELECT id, owner_id
            FROM bim.projects
            WHERE code = :control_project_code
            """
        ),
        {"control_project_code": CONTROL_PROJECT_CODE},
    )
    project = project_result.one_or_none()
    if project is not None:
        if project[1] != owner_id:
            raise RuntimeError(
                "E2E-CONTROL exists but is not owned by the seeded E2E live account"
            )
        await session.execute(
            text(
                """
                UPDATE bim.projects
                SET name = :name,
                    status = 'draft',
                    updated_at = now()
                WHERE id = :project_id
                """
            ),
            {"name": CONTROL_PROJECT_NAME, "project_id": project[0]},
        )
        await session.commit()
        return "repaired"

    id_collision = await session.execute(
        text("SELECT code FROM bim.projects WHERE id = :project_id"),
        {"project_id": CONTROL_PROJECT_ID},
    )
    if id_collision.scalar_one_or_none() is not None:
        raise RuntimeError("Deterministic E2E control project ID is already in use")

    await session.execute(
        text(
            """
            INSERT INTO bim.projects (
                id, owner_id, code, name, status, created_at, updated_at
            )
            VALUES (
                :project_id, :owner_id, :code, :name, 'draft', now(), now()
            )
            """
        ),
        {
            "project_id": CONTROL_PROJECT_ID,
            "owner_id": owner_id,
            "code": CONTROL_PROJECT_CODE,
            "name": CONTROL_PROJECT_NAME,
        },
    )
    await session.commit()
    return "created"


async def run_maintenance(
    database_url: str,
    *,
    retention_hours: int,
    apply: bool,
) -> dict[str, Any]:
    retention_hours = validate_retention_hours(retention_hours)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=retention_hours)
    normalized_url, connect_args = normalize_database_url_for_asyncpg(database_url)
    engine = create_async_engine(
        normalized_url,
        echo=False,
        pool_size=1,
        max_overflow=0,
        connect_args=connect_args,
    )
    try:
        async with AsyncSession(engine) as session:
            before = await inspect_candidates(session, cutoff=cutoff)
            report: dict[str, Any] = {
                "mode": "apply" if apply else "dry-run",
                "retention_hours": retention_hours,
                "cutoff_utc": cutoff.isoformat(),
                "selection": {
                    "owner_email_suffix": CI_EMAIL_SUFFIX,
                    "protected_account_count": len(PROTECTED_CI_EMAILS),
                    "control_project_code": CONTROL_PROJECT_CODE,
                },
                "before": before,
            }
            if not apply:
                return report

            params = _query_params(cutoff)
            report["applied"] = {
                "expired_sessions_deleted": await _execute_stage(
                    session, DELETE_EXPIRED_SESSIONS_SQL, params
                ),
                "old_exports_deleted": await _execute_stage(
                    session, DELETE_OLD_EXPORTS_SQL, params
                ),
                "ai_log_project_refs_detached": await _execute_stage(
                    session, DETACH_AI_LOGS_SQL, params
                ),
                "old_projects_deleted": await _execute_stage(
                    session, DELETE_OLD_PROJECTS_SQL, params
                ),
                "old_one_off_users_deleted": await _execute_stage(
                    session, DELETE_OLD_ONE_OFF_USERS_SQL, params
                ),
                "control_project": await _ensure_control_project(session),
            }
            report["after"] = await inspect_candidates(session, cutoff=cutoff)
            return report
    finally:
        await engine.dispose()


async def _async_main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")
    report = await run_maintenance(
        database_url,
        retention_hours=args.retention_hours,
        apply=args.apply,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


def main(argv: Sequence[str] | None = None) -> None:
    asyncio.run(_async_main(argv))


if __name__ == "__main__":
    main()
