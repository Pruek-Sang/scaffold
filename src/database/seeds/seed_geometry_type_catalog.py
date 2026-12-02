"""Seed geometry type catalog entries.

Reads geometry_type_catalog_seed_v1.json and upserts curated BIM geometry
reference rows into bim.catalog_entries. These rows are reference/type data
only; project-specific wall/opening/device positions must live in runtime
geometry tables, not in the catalog. Reviewed source benchmarks can also
seed the baseline Price Book without replacing a price already in it.

Usage:
    python src/database/seeds/seed_geometry_type_catalog.py
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


SEED_JSON_PATH = Path(__file__).resolve().parent / "geometry_type_catalog_seed_v1.json"
NAMESPACE_GEOMETRY_TYPE_CATALOG = uuid.UUID("8f5b868a-24a6-4ed5-bbaa-1d7adfb6036f")
PRELIMINARY_PRICE_BOOK = {"name": "SCAFFOLD Phase 28H Engineer Baseline", "version": "2026-08-provisional-v1"}


def _load_dotenv_if_present() -> None:
    """Load DATABASE_URL from repo .env when it is not already set."""
    if os.environ.get("DATABASE_URL"):
        return

    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key == "DATABASE_URL" and value.strip():
            os.environ[key] = value.strip().strip('"').strip("'")
            return


def _normalize_async_database_url(database_url: str) -> str:
    if database_url.startswith("postgresql+asyncpg://"):
        return database_url
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    return database_url


def _load_seed_entries() -> list[dict[str, Any]]:
    payload = json.loads(SEED_JSON_PATH.read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = []
    for value in payload.values():
        if isinstance(value, list):
            entries.extend(value)
    return entries


async def seed_geometry_type_catalog(session: AsyncSession) -> dict[str, Any]:
    entries = _load_seed_entries()
    inserted = 0
    updated = 0
    prices_inserted = 0
    kind_counts: Counter[str] = Counter()
    price_book_id = (await session.execute(text("""
        SELECT id FROM bim.price_books WHERE name = :name AND version = :version
    """), PRELIMINARY_PRICE_BOOK)).scalar_one_or_none()

    for entry in entries:
        kind_counts[str(entry["kind"])] += 1
        catalog_id = uuid.uuid5(NAMESPACE_GEOMETRY_TYPE_CATALOG, str(entry["code"]))
        result = await session.execute(
            text("""
                INSERT INTO bim.catalog_entries
                    (id, kind, code, name, description, manufacturer, model, unit,
                     discipline, data, is_active, created_at, updated_at)
                VALUES
                    (:id, :kind, :code, :name, :description, :manufacturer, :model,
                     :unit, :discipline, CAST(:data AS jsonb), true, now(), now())
                ON CONFLICT (code) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    name = EXCLUDED.name,
                    description = EXCLUDED.description,
                    manufacturer = EXCLUDED.manufacturer,
                    model = EXCLUDED.model,
                    unit = EXCLUDED.unit,
                    discipline = EXCLUDED.discipline,
                    data = EXCLUDED.data,
                    is_active = true,
                    updated_at = now()
                RETURNING id, CASE WHEN xmax = 0 THEN 'inserted' ELSE 'updated' END
            """),
            {
                "id": catalog_id,
                "kind": entry["kind"],
                "code": entry["code"],
                "name": entry["name"],
                "description": entry.get("description"),
                "manufacturer": entry.get("manufacturer"),
                "model": entry.get("model"),
                "unit": entry["unit"],
                "discipline": entry["discipline"],
                "data": json.dumps(entry.get("data", {}), ensure_ascii=False),
            },
        )
        saved_catalog_id, action = result.one()
        if action == "inserted":
            inserted += 1
        else:
            updated += 1
        rate = entry.get("preliminary_rate")
        if rate is not None and price_book_id is not None:
            if rate["unit"] != entry["unit"] or rate["status"] != "PROVISIONAL":
                raise ValueError(f"Invalid preliminary price unit or status for {entry['code']}")
            material = Decimal(str(rate["material_thb"]))
            labor = Decimal(str(rate["labor_thb"]))
            if (not material.is_finite() or not labor.is_finite()
                    or material <= 0 or labor <= 0):
                raise ValueError(f"Invalid material or labor rate for {entry['code']}")
            price_result = await session.execute(text("""
                INSERT INTO bim.price_book_items
                    (id, price_book_id, catalog_entry_id, unit_price, currency, source_meta, created_at)
                VALUES (:id, :book, :catalog, :price, 'THB', CAST(:metadata AS jsonb), now())
                ON CONFLICT (price_book_id, catalog_entry_id) DO NOTHING
                RETURNING id
            """), {
                "id": uuid.uuid5(NAMESPACE_GEOMETRY_TYPE_CATALOG, f"{price_book_id}:{saved_catalog_id}"),
                "book": price_book_id, "catalog": saved_catalog_id, "price": material + labor,
                "metadata": json.dumps(rate, ensure_ascii=False),
            })
            prices_inserted += int(price_result.scalar_one_or_none() is not None)

    await session.commit()
    return {
        "inserted": inserted,
        "updated": updated,
        "total": len(entries),
        "preliminary_prices_inserted": prices_inserted,
        "kinds": dict(sorted(kind_counts.items())),
    }


async def main() -> None:
    _load_dotenv_if_present()
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")

    engine = create_async_engine(
        _normalize_async_database_url(database_url),
        echo=False,
        pool_size=5,
        max_overflow=0,
    )
    try:
        async with AsyncSession(engine) as session:
            counts = await seed_geometry_type_catalog(session)
            print(
                "[OK] Seeded geometry type catalog: "
                f"{counts['inserted']} inserted, {counts['updated']} updated, "
                f"{counts['total']} total, {counts['preliminary_prices_inserted']} provisional rates inserted"
            )
            print("Kinds:")
            for kind, count in counts["kinds"].items():
                print(f"  {kind}: {count}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
