"""Seed geometry type catalog entries.

Reads geometry_type_catalog_seed_v1.json and upserts curated BIM geometry
reference rows into bim.catalog_entries. These rows are reference/type data
only; project-specific wall/opening/device positions must live in runtime
geometry tables, not in the catalog.

Usage:
    python src/database/seeds/seed_geometry_type_catalog.py
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


SEED_JSON_PATH = Path(__file__).resolve().parent / "geometry_type_catalog_seed_v1.json"
NAMESPACE_GEOMETRY_TYPE_CATALOG = uuid.UUID("8f5b868a-24a6-4ed5-bbaa-1d7adfb6036f")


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
    kind_counts: Counter[str] = Counter()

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
                RETURNING CASE WHEN xmax = 0 THEN 'inserted' ELSE 'updated' END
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
        action = result.scalar_one()
        if action == "inserted":
            inserted += 1
        else:
            updated += 1

    await session.commit()
    return {
        "inserted": inserted,
        "updated": updated,
        "total": len(entries),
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
                f"{counts['total']} total"
            )
            print("Kinds:")
            for kind, count in counts["kinds"].items():
                print(f"  {kind}: {count}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
