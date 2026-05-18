"""Check current catalog breakdown."""
import os, asyncio
from dotenv import load_dotenv
load_dotenv("D:/Linux_Work/SCAFFOLD/.env")
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

async def main():
    e = create_async_engine(os.getenv("DATABASE_URL"))
    async with e.connect() as c:
        r = await c.execute(text(
            "SELECT kind, count(*) FROM bim.catalog_entries "
            "GROUP BY kind ORDER BY count DESC"
        ))
        print("=== Catalog by kind ===")
        for row in r:
            print(f"  {row[0]}: {row[1]}")

        r2 = await c.execute(text("SELECT count(*) FROM bim.price_book_items"))
        print(f"\nTotal prices: {r2.scalar()}")

        r3 = await c.execute(text(
            "SELECT discipline, count(*) FROM bim.catalog_entries "
            "WHERE discipline IS NOT NULL GROUP BY discipline ORDER BY count DESC"
        ))
        rows3 = r3.fetchall()
        if rows3:
            print("\n=== Catalog by discipline ===")
            for row in rows3:
                print(f"  {row[0]}: {row[1]}")
        else:
            print("\nNo discipline column data")

    await e.dispose()

asyncio.run(main())
