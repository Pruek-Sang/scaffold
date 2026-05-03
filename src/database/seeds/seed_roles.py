"""
Seed admin.roles with default roles (owner, engineer, contractor).
==================================================================
Idempotent: uses deterministic uuid5 for each role code.
Safe to run multiple times — skips existing rows.

Usage:
    python src/database/seeds/seed_roles.py
"""

import os
import uuid
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

logger = structlog.get_logger()

NAMESPACE_ROLES = uuid.UUID("a7b8c9d0-e1f2-4a3b-8c5d-6e7f8a9b0c1d")

ROLES: list[dict[str, str]] = [
    {
        "key": "owner",
        "name": "Project Owner",
        "description": "Project owner who commissions the BIM design",
    },
    {
        "key": "engineer",
        "name": "Design Engineer",
        "description": "Licensed engineer responsible for calculations and design",
    },
    {
        "key": "contractor",
        "name": "Contractor",
        "description": "Building contractor who uses BOQ for procurement",
    },
]


async def seed_roles(session: AsyncSession) -> int:
    """Seed roles. Returns count of inserted rows."""
    inserted = 0
    for role_data in ROLES:
        role_id = uuid.uuid5(NAMESPACE_ROLES, role_data["key"])
        # Use ON CONFLICT on (name) UK for idempotency
        result = await session.execute(
            text("""
                INSERT INTO admin.roles (id, name, description, is_system, created_at, updated_at)
                VALUES (:id, :name, :description, true, now(), now())
                ON CONFLICT (name) DO NOTHING
            """),
            {
                "id": role_id,
                "name": role_data["name"],
                "description": role_data["description"],
            },
        )
        if result.rowcount > 0:
            inserted += 1
            logger.info("seeded_role", key=role_data["key"], name=role_data["name"], id=str(role_id))
        else:
            logger.info("role_exists", key=role_data["key"], name=role_data["name"])
    await session.commit()
    return inserted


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

    engine = create_async_engine(database_url, echo=False, pool_size=2, max_overflow=0)
    try:
        async with AsyncSession(engine) as session:
            count = await seed_roles(session)
            print(f"\n✅ Seeded {count} roles (skipped existing)")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
