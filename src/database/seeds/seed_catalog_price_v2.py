"""
Seed v2 — bim.catalog_entries, bim.price_books, bim.price_book_items from v2 JSON.
===================================================================================
Reads price_catalog_seed_v2.json (output from parse_price_catalog_v2.py) and seeds:
1. bim.catalog_entries — one row per unique item (UPSERT: updates discipline/kind)
2. bim.price_books — price book "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์" version 2026-Q2-v2
3. bim.price_book_items — one row per item, linking catalog_entry + price book

Key improvements over v1:
- UPSERT on catalog_entries: updates discipline/kind if existing row differs
- Restore missing provenance without repricing an existing book or approving an item
- Version bumps to "2026-Q2-v2" to create a separate price book version

Usage:
    python src/database/seeds/seed_catalog_price_v2.py
"""

import json
import os
import uuid
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, TypedDict

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Deterministic namespaces for UUID generation (same as v1 for consistency)
# ---------------------------------------------------------------------------
NAMESPACE_CATALOG = uuid.UUID("b1c2d3e4-f5a6-4b7c-8d9e-0f1a2b3c4d5e")
NAMESPACE_PRICE_BOOK = uuid.UUID("c2d3e4f5-a6b7-4c8d-9e0f-1a2b3c4d5e6f")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SEED_JSON_PATH = Path(__file__).resolve().parent / "price_catalog_seed_v2.json"

# ---------------------------------------------------------------------------
# Price book definition (new version v2)
# ---------------------------------------------------------------------------
PRICE_BOOK_CODE = "commerce_ministry_price_book"
PRICE_BOOK_DEF: dict[str, Any] = {
    "code": PRICE_BOOK_CODE,
    "name": "ราคาวัสดุก่อสร้าง กระทรวงพาณิชย์",
    "version": "2026-Q2-v2",  # new version to avoid conflict with v1
    "effective_from": date(2026, 4, 1),
    "effective_to": None,
    "is_active": True,
}

BATCH_SIZE = 200  # larger batch for 4462 items

# Column names that exist in bim.catalog_entries for UPSERT
CATALOG_UPSERT_COLS = ["kind", "name", "unit", "discipline", "manufacturer", "updated_at"]


def _load_seed_items() -> list[dict[str, Any]]:
    """Load parsed items from the v2 seed JSON file."""
    with open(SEED_JSON_PATH, encoding="utf-8") as f:
        data = json.load(f)
    logger.info("loaded_seed_json", path=str(SEED_JSON_PATH), count=data["total_items"])
    items = data["items"]
    if not isinstance(items, list) or len(items) != data["total_items"] or not all(isinstance(i, dict) for i in items):
        raise ValueError("Invalid catalog rows or count")
    return items


async def _ensure_price_book(session: AsyncSession) -> uuid.UUID:
    """Create or retrieve the price book (v2 version). Returns its UUID."""
    book_id = uuid.uuid5(NAMESPACE_PRICE_BOOK, f"{PRICE_BOOK_CODE}_v2")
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
        return uuid.UUID(str(inserted))

    lookup = await session.execute(
        text("SELECT id FROM bim.price_books WHERE name = :name AND version = :version"),
        {"name": PRICE_BOOK_DEF["name"], "version": PRICE_BOOK_DEF["version"]},
    )
    existing = lookup.scalar_one_or_none()
    if existing is None:
        raise RuntimeError("Price book insert failed and no existing row found")
    logger.info("price_book_exists", name=PRICE_BOOK_DEF["name"], id=str(existing))
    return uuid.UUID(str(existing))


class CatalogCounts(TypedDict):
    catalog_inserted: int
    catalog_updated: int
    price_book: int
    price_items_inserted: int
    price_items_updated: int
    total_disciplines: dict[str, int]


async def _insert_reference_rows(session: AsyncSession, entries: list[dict], prices: list[dict]) -> None:
    await session.execute(text("""
        INSERT INTO bim.catalog_entries (id, kind, code, name, unit, discipline, data, is_active, created_at, updated_at)
        VALUES (:id, 'preliminary', :code, :name, :unit, :discipline, '{}'::jsonb, false, now(), now())
        ON CONFLICT (code) DO NOTHING
    """), entries)
    await session.execute(text("""
        INSERT INTO bim.price_book_items (id, price_book_id, catalog_entry_id, unit_price, currency, source_meta, created_at)
        SELECT :id, :book_id, id, :price, 'THB', CAST(:meta AS jsonb), now()
        FROM bim.catalog_entries WHERE code=:code
        ON CONFLICT (price_book_id, catalog_entry_id) DO NOTHING
    """), prices)


async def seed_public_price_book(session: AsyncSession) -> int:
    """Import the public comparison table without changing any project book."""
    from app.services.calculators.public_price_reference import BOOK_ID, _edition, resolve_public_snapshot

    book = _edition()
    await session.execute(text("""
        INSERT INTO bim.price_books (id, name, version, effective_from, is_active, created_at, updated_at)
        VALUES (:id, :name, :version, :start, false, now(), now())
        ON CONFLICT (id) DO NOTHING
    """), {"id": BOOK_ID, "name": "REFERENCE_ONLY / บัญชีราคาเปรียบเทียบ 2570",
           "version": book["version"], "start": date.fromisoformat(book["effective_from"])})
    entries, prices = [], []
    for code, item in book["items"].items():
        rate = item["rate"]
        key = item["ref_key"]
        category = {"ALRO-16": "electrical", "DDC-9K": "hvac"}.get(key) or {
            "A": "civil", "C": "sanitary", "D": "electrical", "E": "hvac",
        }.get(key[0], "architecture")
        entries.append({
            "id": uuid.uuid5(NAMESPACE_CATALOG, code), "code": code, "name": item["name_th"],
            "unit": rate["unit"], "discipline": category,
        })
        prices.append({
            "id": uuid.uuid5(BOOK_ID, code), "book_id": BOOK_ID, "code": code,
            "price": Decimal(str(rate["unit_price_thb"])), "meta": json.dumps(item, ensure_ascii=False),
        })
    await _insert_reference_rows(session, entries, prices)
    if (await resolve_public_snapshot(session))["origin"] != "database":
        raise ValueError("Missing public price book")
    return len(prices)


async def seed_preliminary_price_book(session: AsyncSession) -> int:
    """Seed in the caller's transaction. Inactive book and catalog rows are draft-only."""
    from app.services.calculators.estimate_reference import load_preliminary_book, preliminary_price_data

    book = preliminary_price_data()
    rates = book.pop("rates")
    book_id = uuid.UUID(book["id"])
    await session.execute(text("""
        INSERT INTO bim.price_books (id, name, version, effective_from, is_active, created_at, updated_at)
        VALUES (:id, :name, :version, :start, false, now(), now())
        ON CONFLICT (id) DO NOTHING
    """), {"id": book_id, "name": "PRELIMINARY / ราคากลางอ้างอิง Q2/2569 + WP-405R2",
           "version": book["version"], "start": date(2026, 4, 1)})
    disciplines = {"STR": "civil", "ARCH": "architecture", "ELEC": "electrical",
                   "HVAC": "hvac", "SAN": "sanitary"}
    entries = []
    prices = []
    for code, rate in rates.items():
        entries.append({
            "id": uuid.uuid5(NAMESPACE_CATALOG, code), "code": code, "name": rate["source"],
            "unit": rate["unit"], "discipline": disciplines[code.split("-")[0]],
        })
        prices.append({
            "id": uuid.uuid5(book_id, code), "book_id": book_id, "code": code,
            "price": Decimal(str(rate["material_thb"])) + Decimal(str(rate["labor_thb"])),
            "meta": json.dumps({**book, "rate": rate}, ensure_ascii=False),
        })
    await _insert_reference_rows(session, entries, prices)
    if await load_preliminary_book(session) is None:
        raise ValueError("Missing preliminary price book")
    return len(prices)


async def seed_catalog_price(session: AsyncSession) -> CatalogCounts:
    """
    Seed catalog entries, price book, and price book items (v2).
    UPSERTs catalog entries to fix discipline/kind for existing codes.
    Returns dict with counts: catalog_inserted, catalog_updated, price_book, price_items.
    """
    items = _load_seed_items()
    total = len(items)
    if len({item["code"] for item in items}) != total:
        raise ValueError("Duplicate material code in the same price book")
    logger.info("seeding_start", total_items=total)

    # 1. Ensure price book exists
    price_book_id = await _ensure_price_book(session)
    price_book_count = 1

    # 2. Insert catalog entries + price book items in batches
    catalog_inserted = 0
    catalog_updated = 0
    price_item_inserted = 0
    price_item_updated = 0

    # Track discipline counters for final report
    discipline_counts: Counter = Counter()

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

            discipline_counts[discipline] += 1

            # Generate deterministic UUIDs
            catalog_id = uuid.uuid5(NAMESPACE_CATALOG, code)

            # ── UPSERT catalog_entry ────────────────────────────────────────
            # ON CONFLICT (code) DO UPDATE — if kind or discipline differs,
            # update them so existing records get corrected
            cat_result = await session.execute(
                text("""
                    INSERT INTO bim.catalog_entries
                        (id, kind, code, name, description, manufacturer, model, unit,
                         discipline, data, is_active, created_at, updated_at)
                    VALUES
                        (:id, :kind, :code, :name, NULL, :manufacturer, NULL, :unit,
                         :discipline, '{}'::jsonb, true, now(), now())
                    ON CONFLICT (code) DO UPDATE SET
                        kind = EXCLUDED.kind,
                        name = EXCLUDED.name,
                        unit = EXCLUDED.unit,
                        discipline = EXCLUDED.discipline,
                        manufacturer = COALESCE(bim.catalog_entries.manufacturer, EXCLUDED.manufacturer),
                        updated_at = now()
                    RETURNING id, CASE WHEN xmax = 0 THEN 'inserted' ELSE 'updated' END AS action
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
            catalog_id, action = cat_result.one()
            if action == "inserted":
                catalog_inserted += 1
            else:
                catalog_updated += 1

            # An older catalog may use a different UUID for the same code.
            price_item_id = uuid.uuid5(NAMESPACE_CATALOG, f"pbi_{catalog_id}_{price_book_id}")
            # Existing evidence wins. Any price drift requires a new revision.
            pbi_result = await session.execute(
                text("""
                    INSERT INTO bim.price_book_items
                        (id, price_book_id, catalog_entry_id, unit_price, currency,
                         source_meta, created_at)
                    VALUES
                        (:id, :price_book_id, :catalog_entry_id, :unit_price, 'THB',
                         CAST(:source_meta AS jsonb), now())
                    ON CONFLICT (price_book_id, catalog_entry_id) DO UPDATE SET
                        source_meta = EXCLUDED.source_meta
                            || COALESCE(bim.price_book_items.source_meta, '{}'::jsonb)
                    WHERE bim.price_book_items.unit_price = EXCLUDED.unit_price
                      AND bim.price_book_items.currency = EXCLUDED.currency
                      AND lower(COALESCE(bim.price_book_items.source_meta->>'status', 'unverified'))
                          = 'unverified'
                    RETURNING
                        CASE WHEN xmax = 0 THEN 'inserted' ELSE 'updated' END AS action
                """),
                {
                    "id": price_item_id,
                    "price_book_id": price_book_id,
                    "catalog_entry_id": catalog_id,
                    "unit_price": unit_price,
                    "source_meta": json.dumps(source_meta, ensure_ascii=False, default=str),
                },
            )
            pbi_action = pbi_result.fetchone()
            if pbi_action is None:
                raise ValueError(f"Protected price or currency conflict for {code}. Review the book revision.")
            if pbi_action[0] == "inserted":
                price_item_inserted += 1
            else:
                price_item_updated += 1
        logger.info(
            "batch_processed",
            batch_start=batch_start,
            batch_end=min(batch_start + BATCH_SIZE, total),
            catalog_inserted=catalog_inserted,
            catalog_updated=catalog_updated,
            price_item_inserted=price_item_inserted,
            price_item_updated=price_item_updated,
        )

    preliminary_count = await seed_preliminary_price_book(session)
    public_count = await seed_public_price_book(session)
    # A later conflict must never leave a partially corrected book.
    await session.commit()
    logger.info(
        "seeding_complete",
        preliminary_items=preliminary_count,
        public_items=public_count,
        catalog_inserted=catalog_inserted,
        catalog_updated=catalog_updated,
        price_book=price_book_count,
        price_item_inserted=price_item_inserted,
        price_item_updated=price_item_updated,
        discipline_counts=dict(discipline_counts),
    )
    return {
        "catalog_inserted": catalog_inserted,
        "catalog_updated": catalog_updated,
        "price_book": price_book_count,
        "price_items_inserted": price_item_inserted,
        "price_items_updated": price_item_updated,
        "total_disciplines": dict(discipline_counts),
    }


async def main() -> None:
    """Standalone runner."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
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
                f"\n[OK] Seeded: {counts['catalog_inserted']} catalog inserted, "
                f"{counts['catalog_updated']} catalog updated, "
                f"{counts['price_book']} price book, "
                f"{counts['price_items_inserted']} price items inserted, "
                f"{counts['price_items_updated']} price items updated"
            )
            print("\nDiscipline breakdown:")
            for disc, cnt in sorted(counts["total_disciplines"].items()):
                print(f"  {disc}: {cnt}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
