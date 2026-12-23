"""Import the checked sanitary products into bim.catalog_entries.

The default is a dry run. It reads the rows and lists what it would add, change or leave, and it writes nothing.
`--apply` writes the same list in one transaction. A conflict stops the import before any write. A second run of
the same file changes nothing. No price book is touched.

Usage:
    python src/database/seeds/seed_sanitary_products.py            # dry run
    python src/database/seeds/seed_sanitary_products.py --apply
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

_SRC_ROOT = Path(__file__).resolve().parents[2]
for _path in (str(_SRC_ROOT), str(_SRC_ROOT / "backend")):
    if _path not in sys.path:
        sys.path.append(_path)

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.services.sanitary_products import catalogue_rows, import_plan  # noqa: E402
from shared.utils.db_url import normalize_database_url_for_asyncpg  # noqa: E402

NAMESPACE_CATALOG = uuid.UUID("b1c2d3e4-f5a6-4b7c-8d9e-0f1a2b3c4d5e")  # Shared by the catalogue seeds.


async def read_plan(session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
    result = await session.execute(text("""
        SELECT code, kind, name, manufacturer, model, unit, discipline, is_active, data
        FROM bim.catalog_entries WHERE code = ANY(:codes)
    """), {"codes": [row["code"] for row in catalogue_rows()]})
    return import_plan([dict(row) for row in result.mappings()])


async def apply_plan(session: AsyncSession, plan: dict[str, list[dict[str, Any]]]) -> int:
    if plan["conflict"]:
        raise ValueError(f"Sanitary product import stopped: {plan['conflict']}")
    # Serialize the recheck and write in this transaction. A row may have
    # changed since the review, including a conflicting insert for a new code.
    await session.execute(text("LOCK TABLE bim.catalog_entries IN SHARE ROW EXCLUSIVE MODE"))
    if await read_plan(session) != plan:
        raise ValueError("Sanitary product import stopped because the plan changed")
    for row in (*plan["add"], *plan["change"]):
        await session.execute(text("""
            INSERT INTO bim.catalog_entries
                (id, kind, code, name, manufacturer, model, unit, discipline, data, is_active, created_at, updated_at)
            VALUES (:id, :kind, :code, :name, :manufacturer, :model, :unit, :discipline, CAST(:data AS jsonb), true, now(), now())
            ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, manufacturer = EXCLUDED.manufacturer,
                model = EXCLUDED.model, unit = EXCLUDED.unit, discipline = EXCLUDED.discipline,
                data = EXCLUDED.data, is_active = true, updated_at = now()
            WHERE bim.catalog_entries.kind = EXCLUDED.kind
        """), {"id": uuid.uuid5(NAMESPACE_CATALOG, row["code"]), "data": json.dumps(row["data"], ensure_ascii=False),
               **{k: row[k] for k in ("kind", "code", "name", "manufacturer", "model", "unit", "discipline")}})
    return len(plan["add"]) + len(plan["change"])


async def add_missing_agy_products(session: AsyncSession) -> int:
    """Only bootstrap missing rows in the isolated AGY database. The caller owns the transaction."""
    if os.environ.get("SCAFFOLD_AGY_BOOTSTRAP") != "true" or (
        await session.scalar(text("SELECT current_database()"))
    ) != "scaffold_agy_test":
        raise RuntimeError("Sanitary bootstrap requires the isolated AGY database")
    plan = await read_plan(session)
    print("AGY sanitary dry run " + " ".join(f"{key}={len(rows)}" for key, rows in plan.items()), flush=True)
    if plan["change"] or plan["conflict"]:
        raise ValueError("AGY sanitary bootstrap requires manual review of existing rows")
    written = await apply_plan(session, plan) if plan["add"] else 0
    verified = await read_plan(session)
    if written != len(plan["add"]) or len(verified["same"]) != len(catalogue_rows()):
        raise RuntimeError("AGY sanitary readback mismatch")
    return written


def report(plan: dict[str, list[dict[str, Any]]]) -> str:
    lines = [f"{name}: {len(rows)}" for name, rows in plan.items()]
    lines += [f"  add      {row['code']}" for row in plan["add"]]
    lines += [f"  change   {row['code']} · {', '.join(row['changed_fields'])}" for row in plan["change"]]
    lines += [f"  conflict {row['code']} · {row['reason']}" for row in plan["conflict"]]
    return "\n".join(lines)


async def main(apply: bool) -> None:
    url, connect_args = normalize_database_url_for_asyncpg(os.environ["DATABASE_URL"])
    engine = create_async_engine(url, connect_args=connect_args)
    try:
        async with AsyncSession(engine) as session, session.begin():
            plan = await read_plan(session)
            print(report(plan))
            print(f"written: {await apply_plan(session, plan)}" if apply else "dry run: nothing written")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write the plan. Without it nothing is written")
    asyncio.run(main(parser.parse_args().apply))
