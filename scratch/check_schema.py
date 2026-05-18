"""Quick Neon schema check."""
import asyncio, asyncpg, ssl

async def main():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    c = await asyncpg.connect(
        "postgresql://neondb_owner:npg_L7rWaIox0tyc"
        "@ep-winter-pond-ao1sneyw.c-2.ap-southeast-1.aws.neon.tech/neondb?sslmode=require",
        ssl=ctx
    )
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
