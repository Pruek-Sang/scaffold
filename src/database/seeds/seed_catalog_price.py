"""
Seed bim.catalog_entries, bim.price_books, bim.price_book_items from JSON.
===========================================================================
Reads price_catalog_seed.json (output from parse_price_catalog.py) and seeds:
1. bim.catalog_entries — one row per unique item
2. bim.price_books — one price book: "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์"
3. bim.price_book_items — one row per item, linking catalog_entry + price_book

Idempotent: uses deterministic uuid5 namespaces.
Safe to run multiple times — skips existing rows via ON CONFLICT / pre-checks.

Usage:
    python src/database/seeds/seed_catalog_price.py
"""

import json
import os
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Deterministic namespaces for UUID generation
# ---------------------------------------------------------------------------
NAMESPACE_CATALOG = uuid.UUID("b1c2d3e4-f5a6-4b7c-8d9e-0f1a2b3c4d5e")
NAMESPACE_PRICE_BOOK = uuid.UUID("c2d3e4f5-a6b7-4c8d-9e0f-1a2b3c4d5e6f")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SEED_JSON_PATH = Path(__file__).resolve().parent / "price_catalog_seed.json"

# ---------------------------------------------------------------------------
# Price book definition
# ---------------------------------------------------------------------------
PRICE_BOOK_CODE = "commerce_ministry_price_book"
PRICE_BOOK_DEF: dict[str, Any] = {
    "code": PRICE_BOOK_CODE,
    "name": "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์",
    "version": "2026-Q2-v1",
    "effective_from": date(2026, 4, 1),
    "effective_to": None,
    "is_active": True,
}

BATCH_SIZE = 100


def _load_seed_items() -> list[dict[str, Any]]:
    """Load parsed items from the seed JSON file."""
    with open(SEED_JSON_PATH, encoding="utf-8") as f:
        data = json.load(f)
    logger.info("loaded_seed_json", path=str(SEED_JSON_PATH), count=data["total_items"])
    return data["items"]


async def _ensure_price_book(session: AsyncSession) -> uuid.UUID:
    """Create or retrieve the price book. Returns its UUID.
    Uses ON CONFLICT on (name, version) UK for idempotency.
    Returns the actual database ID (existing or newly inserted).
    """
    book_id = uuid.uuid5(NAMESPACE_PRICE_BOOK, PRICE_BOOK_CODE)
    result = await session.execute(
        text("""
            INSERT INTO bim.price_books
                (id, name, version, effective_from, effective_to, is_active, created_at, updated_at)
            VALUES
                (:id, :name, :version, :effective_from, :effective_to, :is_active, now(), now())
            ON CONFLICT (name, version) DO NOTHING
            RETURNING id
        """),
        {
            "id": book_id,
            "name": PRICE_BOOK_DEF["name"],
            "version": PRICE_BOOK_DEF["version"],
            "effective_from": PRICE_BOOK_DEF["effective_from"],
            "effective_to": PRICE_BOOK_DEF["effective_to"],
            "is_active": PRICE_BOOK_DEF["is_active"],
        },
    )
    inserted = result.scalar_one_or_none()
    if inserted is not None:
        logger.info("created_price_book", name=PRICE_BOOK_DEF["name"], id=str(inserted))
        return inserted
    # ON CONFLICT DO NOTHING didn't return the existing row — look it up
    lookup = await session.execute(
        text("SELECT id FROM bim.price_books WHERE name = :name AND version = :version"),
        {"name": PRICE_BOOK_DEF["name"], "version": PRICE_BOOK_DEF["version"]},
    )
    existing = lookup.scalar_one_or_none()
    if existing is None:
        raise RuntimeError("Price book insert failed and no existing row found")
    logger.info("price_book_exists", name=PRICE_BOOK_DEF["name"], id=str(existing))
    return existing


async def seed_catalog_price(session: AsyncSession) -> dict[str, int]:
    """
    Seed catalog entries, price book, and price book items.
    Returns dict with counts: catalog, price_book, price_items.
    """
    items = _load_seed_items()
    total = len(items)
    logger.info("seeding_start", total_items=total)

    # 1. Ensure price book exists
    price_book_id = await _ensure_price_book(session)
    price_book_count = 1

    # 2. Insert catalog entries + price book items in batches
    catalog_count = 0
    price_item_count = 0

    for batch_start in range(0, total, BATCH_SIZE):
        batch = items[batch_start : batch_start + BATCH_SIZE]

        for item in batch:
            code: str = item["code"]
            name_th: str = item["name_th"]
            unit_price: float = item["unit_price"]
            unit: str = item["unit"]
            kind: str = item["kind"]
            discipline: str = item["discipline"]
            manufacturer: str | None = item.get("manufacturer")
            source_meta: dict[str, Any] = item.get("source_meta", {})

            # Generate deterministic UUIDs
            catalog_id = uuid.uuid5(NAMESPACE_CATALOG, code)
            price_item_id = uuid.uuid5(NAMESPACE_CATALOG, f"pbi_{catalog_id}_{price_book_id}")

            # Insert catalog_entry — ON CONFLICT on (code) UK
            cat_result = await session.execute(
                text("""
                    INSERT INTO bim.catalog_entries
                        (id, kind, code, name, description, manufacturer, model, unit,
                         discipline, data, is_active, created_at, updated_at)
                    VALUES
                        (:id, :kind, :code, :name, NULL, :manufacturer, NULL, :unit,
                         :discipline, '{}'::jsonb, true, now(), now())
                    ON CONFLICT (code) DO NOTHING
                """),
                {
                    "id": catalog_id,
                    "kind": kind,
                    "code": code,
                    "name": name_th,
                    "manufacturer": manufacturer,
                    "unit": unit,
                    "discipline": discipline,
                },
            )
            if cat_result.rowcount > 0:
                catalog_count += 1

            # Insert price_book_item — ON CONFLICT on (price_book_id, catalog_entry_id) UK
            pbi_result = await session.execute(
                text("""
                    INSERT INTO bim.price_book_items
                        (id, price_book_id, catalog_entry_id, unit_price, currency,
                         source_meta, created_at)
                    VALUES
                        (:id, :price_book_id, :catalog_entry_id, :unit_price, 'THB',
                         CAST(:source_meta AS jsonb), now())
                    ON CONFLICT (price_book_id, catalog_entry_id) DO NOTHING
                """),
                {
                    "id": price_item_id,
                    "price_book_id": price_book_id,
                    "catalog_entry_id": catalog_id,
                    "unit_price": unit_price,
                    "source_meta": json.dumps(source_meta, ensure_ascii=False),
                },
            )
            if pbi_result.rowcount > 0:
                price_item_count += 1

        await session.commit()
        logger.info(
            "batch_committed",
            batch_start=batch_start,
            batch_end=min(batch_start + BATCH_SIZE, total),
            catalog_count=catalog_count,
            price_item_count=price_item_count,
        )

    logger.info(
        "seeding_complete",
        catalog=catalog_count,
        price_book=price_book_count,
        price_items=price_item_count,
    )
    return {
        "catalog": catalog_count,
        "price_book": price_book_count,
        "price_items": price_item_count,
    }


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

    engine = create_async_engine(database_url, echo=False, pool_size=5, max_overflow=0)
    try:
        async with AsyncSession(engine) as session:
            counts = await seed_catalog_price(session)
            print(
                f"\n✅ Seeded: {counts['catalog']} catalog entries, "
                f"{counts['price_book']} price book, "
                f"{counts['price_items']} price book items"
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
