"""
Seed E2E test accounts into admin.users + admin.user_roles.
============================================================
Creates 4 pre-built test accounts with deterministic UUIDs (uuid5).

No shared passwords. The migration receives pre-hashed verifier values for
the two interactive smoke accounts. Remaining accounts have random credentials.

Account 1-2 are assigned the "Project Owner" role.
Account 3 is assigned the "Design Engineer" role.
Account 4 is assigned the "Contractor" role.

Idempotent: ON CONFLICT (email) DO UPDATE — repairs stale password_hash,
inactive status, or changed display_name on re-runs. This ensures the E2E
accounts are always in a known-good state regardless of prior test activity.

Usage:
    python src/database/seeds/seed_e2e_test_accounts.py
"""

import os
import base64
import secrets
import sys
import uuid
from pathlib import Path

# Ensure src/ root is on sys.path so 'shared' package is importable
# when running as: python src/database/seeds/seed_e2e_test_accounts.py
_SRC_ROOT = str(Path(__file__).resolve().parents[2])  # seeds/ → database/ → src/
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from argon2 import PasswordHasher, Type as Argon2Type  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

import structlog  # noqa: E402

from shared.utils.db_url import normalize_database_url_for_asyncpg  # noqa: E402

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
        "display_name": "E2E Live Test",
        "role_name": "Project Owner",
    },
    {
        "key": "e2e-isolation",
        "email": "e2e-isolation@scaffold-ci.example.com",
        "display_name": "E2E Isolation Test",
        "role_name": "Project Owner",
    },
    {
        "key": "e2e-engineer",
        "email": "e2e-engineer@scaffold-ci.example.com",
        "display_name": "E2E Engineer Test",
        "role_name": "Design Engineer",
    },
    {
        "key": "e2e-contractor",
        "email": "e2e-contractor@scaffold-ci.example.com",
        "display_name": "E2E Contractor Test",
        "role_name": "Contractor",
    },
]

ROLE_NAME: str = "Project Owner"


def _password_hash(account_key: str) -> str:
    """Cloud Run receives only Argon2id hashes. Never use public fixture passwords."""
    variable = {
        "e2e-live": "SCAFFOLD_LIVE_HASH_B64",
        "e2e-isolation": "SCAFFOLD_ISOLATION_HASH_B64",
    }.get(account_key)
    if variable and os.environ.get(variable):
        value = base64.b64decode(os.environ[variable], validate=True).decode("ascii")
        if not value.startswith("$argon2id$v=19$") or len(value) < 80:
            raise ValueError("Invalid smoke account verifier")
        return value
    if variable and os.environ.get("SCAFFOLD_PREPARE_LIVE_TEST") == "true" and os.getenv("PGSSLMODE") != "disable":
        raise RuntimeError("Production smoke accounts require deployment-specific verifiers")
    return _PH.hash(secrets.token_urlsafe(32))


async def seed_e2e_test_accounts(session: AsyncSession) -> dict[str, int]:
    """Seed E2E test accounts. Returns dict with 'users' and 'user_roles' counts."""
    users_inserted = 0
    user_roles_inserted = 0

    for acct in E2E_ACCOUNTS:
        role_name: str = acct["role_name"]

        # Look up the per-account role
        role_result = await session.execute(
            text("SELECT id FROM admin.roles WHERE name = :name"),
            {"name": role_name},
        )
        role_row = role_result.one_or_none()
        if role_row is None:
            raise RuntimeError(
                f"Role '{role_name}' not found in admin.roles. "
                "Run seed_roles.py first."
            )
        role_id: uuid.UUID = role_row[0]

        acct_id = uuid.uuid5(NAMESPACE_E2E, acct["key"])
        password_hash = _password_hash(acct["key"])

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
        ur_id = uuid.uuid5(NAMESPACE_E2E, f"{acct['key']}:role:{role_name}")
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
                role=role_name,
            )
        else:
            logger.info(
                "e2e_user_role_exists",
                key=acct["key"],
                role=role_name,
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
            role_summary = ", ".join(
                f"{a['key']} → {a['role_name']}" for a in E2E_ACCOUNTS
            )
            print(
                f"\n\u2705 Seeded {counts['users']} E2E test accounts "
                f"({counts['user_roles']} role assignments)"
            )
            logger.info("e2e_accounts", accounts=role_summary)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
