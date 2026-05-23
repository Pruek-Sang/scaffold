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
from typing import Any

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
                INSERT INTO admin.user_roles (id, user_id, role_id, granted_at, created_at, updated_at)
                VALUES (:id, :user_id, :role_id, now(), now(), now())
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

    # Normalize URL for asyncpg driver if needed.
    # The CD runner pip-installs asyncpg but the secret may be a plain
    # postgresql:// URL (sync).  Inject +asyncpg so SQLAlchemy uses the
    # correct async dialect.
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif database_url.startswith("postgresql+psycopg2://"):
        database_url = database_url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)

    # asyncpg does not accept 'sslmode' as a connect argument (it's a
    # psycopg2-ism).  Convert to ssl=require which asyncpg understands.
    # e.g.  ...?sslmode=require  →  ...?ssl=require
    database_url = database_url.replace("sslmode=require", "ssl=require")

    engine = create_async_engine(database_url, echo=False, pool_size=2, max_overflow=0)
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
