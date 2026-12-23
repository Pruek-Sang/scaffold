"""Quick Neon schema check."""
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

async def main():
    c = await asyncpg.connect(database_dsn())
    # Disciplines
    d = await c.fetch("SELECT DISTINCT discipline FROM bim.default_values ORDER BY discipline")
    print("Disciplines:", [r["discipline"] for r in d])
    # GFCI key
    eo = await c.fetchval(
        "SELECT is_engineer_only FROM bim.default_values "
        "WHERE key = 'electrical.grounding.gfci_sensitivity'"
    )
    print(f"gfci engineer_only: {eo}")
    # RAG tables
    t = await c.fetch(
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_name LIKE '%rag%' OR table_name LIKE '%chunk%'"
    )
    print("RAG tables:", [(r["table_schema"], r["table_name"]) for r in t])
    await c.close()

asyncio.run(main())
