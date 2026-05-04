"""Verify seed v2 results on Neon."""
import asyncio
import os
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession


async def verify():
    url = os.environ["DATABASE_URL"]
    engine = create_async_engine(url, pool_size=2, max_overflow=0)
    async with AsyncSession(engine) as s:
        # 1. Catalog count by discipline
        r = await s.execute(
            text(
                "SELECT discipline, COUNT(*) as cnt "
                "FROM bim.catalog_entries GROUP BY discipline ORDER BY cnt DESC"
            )
        )
        print("=== bim.catalog_entries by discipline ===")
        total = 0
        for row in r:
            print(f"  {row[0]}: {row[1]}")
            total += row[1]
        print(f"  TOTAL: {total}")

        # 2. Price book items by version
        r = await s.execute(
            text(
                "SELECT pb.version, COUNT(pbi.id) as cnt "
                "FROM bim.price_books pb "
                "JOIN bim.price_book_items pbi ON pbi.price_book_id = pb.id "
                "GROUP BY pb.version ORDER BY pb.version"
            )
        )
        print()
        print("=== bim.price_book_items by price book version ===")
        for row in r:
            print(f"  version {row[0]}: {row[1]} items")

        # 3. Electrical items sample
        r = await s.execute(
            text(
                "SELECT code, name, discipline, unit "
                "FROM bim.catalog_entries "
                "WHERE discipline = 'electrical' "
                "ORDER BY code LIMIT 5"
            )
        )
        print()
        print("=== Sample electrical items ===")
        for row in r:
            name_short = row[1][:60] if row[1] else ""
            print(f"  {row[0]} | {name_short} | {row[3]}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(verify())
