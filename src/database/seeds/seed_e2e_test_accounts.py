"""
Seed E2E test accounts into admin.users + admin.user_roles.
============================================================
Creates 2 pre-built test accounts with deterministic UUIDs (uuid5).

Accounts:
  1. e2e-live@scaffold-ci.example.com / E2eLive!2026     — "E2E Live Test"
  2. e2e-isolation@scaffold-ci.example.com / E2eIsolation!2026 — "E2E Isolation Test"

Both are assigned the "Project Owner" role (looked up from admin.roles).

Idempotent: ON CONFLICT (email) DO UPDATE — repairs stale password_hash,
inactive status, or changed display_name on re-runs. This ensures the E2E
accounts are always in a known-good state regardless of prior test activity.

Usage:
    python src/database/seeds/seed_e2e_test_accounts.py
"""

import os
import uuid
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from argon2 import PasswordHasher, Type as Argon2Type
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import structlog

logger = structlog.get_logger()

# Namespace UUID for deterministic seed IDs
NAMESPACE_E2E = uuid.UUID("b1c2d3e4-f5a6-7b8c-9d0e-1f2a3b4c5d6e")

# Argon2id parameters — aligns with app.auth.password but uses direct argon2-cffi
# since this script runs standalone (not inside the FastAPI app context).
_PH = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Argon2Type.ID,
)

E2E_ACCOUNTS: list[dict[str, str]] = [
    {
        "key": "e2e-live",
        "email": "e2e-live@scaffold-ci.example.com",
        "password": "E2eLive!2026",
        "display_name": "E2E Live Test",
    },
    {
        "key": "e2e-isolation",
        "email": "e2e-isolation@scaffold-ci.example.com",
        "password": "E2eIsolation!2026",
        "display_name": "E2E Isolation Test",
    },
]

ROLE_NAME: str = "Project Owner"


async def seed_e2e_test_accounts(session: AsyncSession) -> dict[str, int]:
    """Seed E2E test accounts. Returns dict with 'users' and 'user_roles' counts."""
    users_inserted = 0
    user_roles_inserted = 0

    # Look up the "Project Owner" role once
    role_result = await session.execute(
        text("SELECT id FROM admin.roles WHERE name = :name"),
        {"name": ROLE_NAME},
    )
    role_row = role_result.one_or_none()
    if role_row is None:
        raise RuntimeError(
            f"Role '{ROLE_NAME}' not found in admin.roles. "
            "Run seed_roles.py first."
        )
    role_id: uuid.UUID = role_row[0]

    for acct in E2E_ACCOUNTS:
        acct_id = uuid.uuid5(NAMESPACE_E2E, acct["key"])
        password_hash = _PH.hash(acct["password"])

        # Upsert user — on conflict, force-reset password_hash, display_name,
        # and is_active to ensure E2E accounts are always in a known-good state.
        # This handles edge cases where a previous test or manual DB change
        # left the account with a stale hash or inactive status.
        user_result = await session.execute(
            text("""
                INSERT INTO admin.users (id, email, password_hash, display_name, is_active, is_superuser, created_at, updated_at)
                VALUES (:id, :email, :password_hash, :display_name, true, false, now(), now())
                ON CONFLICT (email) DO UPDATE SET
                    password_hash = EXCLUDED.password_hash,
                    display_name = EXCLUDED.display_name,
                    is_active = true,
                    updated_at = now()
            """),
            {
                "id": acct_id,
                "email": acct["email"],
                "password_hash": password_hash,
                "display_name": acct["display_name"],
            },
        )
        if user_result.rowcount > 0:
            users_inserted += 1
            logger.info(
                "seeded_e2e_user",
                key=acct["key"],
                email=acct["email"],
                id=str(acct_id),
            )
        else:
            logger.info("e2e_user_exists", key=acct["key"], email=acct["email"])

        # After upsert, fetch the actual user ID by email.
        # This handles the case where the email already existed with a
        # different UUID (edge case: manual DB insert before seed ran).
        actual_user_result = await session.execute(
            text("SELECT id FROM admin.users WHERE email = :email"),
            {"email": acct["email"]},
        )
        actual_user_row = actual_user_result.one_or_none()
        if actual_user_row is None:
            raise RuntimeError(
                f"E2E user {acct['email']} not found after upsert — "
                "this should never happen."
            )
        actual_user_id: uuid.UUID = actual_user_row[0]

        # Insert user_role — idempotent on (user_id, role_id) unique constraint
        ur_id = uuid.uuid5(NAMESPACE_E2E, f"{acct['key']}:role:{ROLE_NAME}")
        role_result = await session.execute(
            text("""
                INSERT INTO admin.user_roles (id, user_id, role_id, granted_at)
                VALUES (:id, :user_id, :role_id, now())
                ON CONFLICT (user_id, role_id) DO NOTHING
            """),
            {
                "id": ur_id,
                "user_id": actual_user_id,
                "role_id": role_id,
            },
        )
        if role_result.rowcount > 0:
            user_roles_inserted += 1
            logger.info(
                "seeded_e2e_user_role",
                key=acct["key"],
                role=ROLE_NAME,
            )
        else:
            logger.info(
                "e2e_user_role_exists",
                key=acct["key"],
                role=ROLE_NAME,
            )

    await session.commit()
    return {"users": users_inserted, "user_roles": user_roles_inserted}


def normalize_database_url_for_asyncpg(database_url: str) -> tuple[str, dict[str, object]]:
    """Normalize a PostgreSQL connection string for use with asyncpg.

    Returns:
        A tuple of (normalized_url, connect_args) where:
        - normalized_url uses the ``postgresql+asyncpg://`` scheme.
        - connect_args contains SSL configuration suitable for asyncpg
          (``{"ssl": True}`` if the original URL required SSL via ``sslmode``).

    Raises:
        ValueError: If *database_url* is empty or blank.
    """
    if not database_url or not database_url.strip():
        raise ValueError("database_url must not be empty")

    url = database_url.strip()

    # 1. Normalize scheme to postgresql+asyncpg://
    if url.startswith("postgresql+psycopg2://"):
        url = url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    # postgresql+asyncpg:// is already correct — leave unchanged.

    # 2. Handle sslmode → connect_args["ssl"] for asyncpg.
    #    asyncpg does NOT accept "sslmode" as a URL query parameter or connect
    #    argument.  We remove it from the query string and return
    #    connect_args={"ssl": True} instead.
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query, keep_blank_values=True)

    connect_args: dict[str, object] = {}

    if "sslmode" in query_params:
        sslmode_values = query_params.pop("sslmode")
        # Treat any non-disabled sslmode value as requiring SSL.
        if any(v not in ("disable", "allow", "prefer") for v in sslmode_values):
            connect_args["ssl"] = True
        # Remove sslmode entirely — asyncpg does not understand it.

    # Rebuild the URL without the removed sslmode parameter.
    if query_params:
        new_query = urlencode(query_params, doseq=True)
    else:
        new_query = ""
    parsed = parsed._replace(query=new_query)
    url = urlunparse(parsed)

    return url, connect_args


async def main() -> None:
    """Standalone runner."""
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )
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
            counts = await seed_e2e_test_accounts(session)
            print(
                f"\n\u2705 Seeded {counts['users']} E2E test accounts "
                f"({counts['user_roles']} role assignments)"
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
