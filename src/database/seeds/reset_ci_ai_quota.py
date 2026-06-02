"""Reset mutable AI quota counters for CI-owned users only.

This is used by post-deploy live tests after seeding deterministic CI accounts.
It never mutates append-only AI request logs and never touches users outside the
reserved scaffold-ci.example.com test domain.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

_SRC_ROOT = str(Path(__file__).resolve().parents[2])
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from shared.utils.db_url import normalize_database_url_for_asyncpg  # noqa: E402

CI_EMAIL_DOMAIN = "@scaffold-ci.example.com"


async def reset_ci_ai_quota() -> int:
    """Reset today's quota state for CI test users and return affected rows."""

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")

    normalized_url, connect_args = normalize_database_url_for_asyncpg(database_url)
    engine = create_async_engine(
        normalized_url,
        echo=False,
        pool_size=2,
        max_overflow=0,
        connect_args=connect_args,
    )

    try:
        async with AsyncSession(engine) as session:
            result = await session.execute(
                text(
                    """
                    UPDATE bim.edit_quota_state AS quota
                    SET used_count = 0,
                        blocked_count = 0,
                        updated_at = now()
                    FROM admin.users AS users
                    WHERE quota.user_id = users.id
                      AND quota.quota_date = CURRENT_DATE
                      AND lower(users.email) LIKE :ci_domain
                    RETURNING users.email,
                              quota.role_name,
                              quota.quota_limit
                    """
                ),
                {"ci_domain": f"%{CI_EMAIL_DOMAIN}"},
            )
            rows = result.fetchall()
            await session.commit()

        print(
            "CI AI quota reset: "
            f"{len(rows)} mutable quota row(s) reset for *{CI_EMAIL_DOMAIN}"
        )
        for email, role_name, quota_limit in rows:
            print(f"  reset {email} role={role_name} quota_limit={quota_limit}")
        return len(rows)
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(reset_ci_ai_quota())


if __name__ == "__main__":
    main()
