"""Apply migration 017_export_content_bytea on Neon."""
import asyncio
import os

import asyncpg


def database_dsn() -> str:
    dsn = os.environ.get("NEON_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        raise RuntimeError("NEON_DATABASE_URL or DATABASE_URL must be set")
    return dsn.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgresql+psycopg2://", "postgresql://"
    )


async def main() -> None:
    conn = await asyncpg.connect(database_dsn())
    try:
        # 1. Check current alembic version
        version = await conn.fetchval("SELECT version_num FROM alembic_version")
        print(f"Current alembic version: {version}")

        # 2. Check if content column already exists
        col = await conn.fetchval(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='bim' AND table_name='exports' AND column_name='content'"
        )

        if col is not None:
            print("Column bim.exports.content already exists — skipping migration")
            return

        # 3. Apply migration
        print("Applying migration 017_export_content_bytea ...")
        await conn.execute("ALTER TABLE bim.exports ADD COLUMN content BYTEA")
        await conn.execute(
            "COMMENT ON COLUMN bim.exports.content IS "
            "'Export file content stored as BYTEA. "
            "Migrated from in-memory ExportStorage in Phase 7B-lite.'"
        )
        print("  -> content BYTEA column added")

        # 4. Update alembic_version
        await conn.execute(
            "UPDATE alembic_version SET version_num = '017_export_content_bytea'"
        )
        print("  -> alembic_version updated to 017_export_content_bytea")

        # 5. Verify
        cols = await conn.fetch(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema='bim' AND table_name='exports' "
            "ORDER BY ordinal_position"
        )
        print("\nbim.exports columns after migration:")
        for c in cols:
            print(f"  {c['column_name']}: {c['data_type']}")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
