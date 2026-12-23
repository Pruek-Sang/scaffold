"""Single-task migration and Production live-test DB prep entry point.

Database credentials remain exclusively inside the Cloud Run Job binding
(never exposed to Cloud Build logs or steps).
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


async def ensure_draft() -> None:
    from app.services.calculators.estimate_reference import (
        PRELIMINARY_BOOK_ID,
        load_preliminary_book,
    )
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from src.database.seeds.seed_catalog_price_v2 import seed_preliminary_price_book

    engine = create_async_engine(
        make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+asyncpg"),
        connect_args={"ssl": os.environ.get("PGSSLMODE", "require") != "disable"},
    )
    try:
        async with AsyncSession(engine) as session, session.begin():
            params = {"book": PRELIMINARY_BOOK_ID}
            count_sql = text("""
                select count(*) from bim.price_book_items i
                join bim.price_books b on b.id=i.price_book_id
                join bim.catalog_entries e on e.id=i.catalog_entry_id
                where b.id=:book and b.is_active=false and e.is_active=false
                  and e.kind='preliminary'
            """)
            before = await session.scalar(count_sql, params)
            if before != 45:
                # Only INSERT ... ON CONFLICT DO NOTHING, never mutate active catalog items.
                await seed_preliminary_price_book(session)
            book = await load_preliminary_book(session)
            if (
                not book
                or len(book["rates"]) != 45
                or await session.scalar(count_sql, params) != 45
            ):
                raise RuntimeError("Unexpected draft edition or active catalog item")
        print(
            f"Verified inactive PRELIMINARY {before} -> 45, unit and price readback OK",
            flush=True,
        )
    finally:
        await engine.dispose()


async def prepare_live_test_data() -> None:
    """Seed deterministic E2E accounts, purge >24h CI data, and reset CI AI quota.

    Strictly scoped to the reserved @scaffold-ci.example.com test domain.
    Order matches static safety contract: seed -> purge (>=24h) -> reset quota.
    """
    from shared.utils.db_url import normalize_database_url_for_asyncpg
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from src.database.maintenance.purge_ci_test_data import run_maintenance
    from src.database.seeds.reset_ci_ai_quota import reset_ci_ai_quota
    from src.database.seeds.seed_e2e_test_accounts import seed_e2e_test_accounts

    database_url = os.environ["DATABASE_URL"]
    normalized_url, connect_args = normalize_database_url_for_asyncpg(database_url)
    if os.environ.get("PGSSLMODE", "require") == "disable":
        connect_args = {"ssl": False}
    engine = create_async_engine(
        normalized_url,
        echo=False,
        pool_size=2,
        max_overflow=0,
        connect_args=connect_args,
    )
    try:
        async with AsyncSession(engine) as session:
            seeded = await seed_e2e_test_accounts(session)
            await session.commit()
        print(f"Seeded E2E test accounts: {seeded}", flush=True)
    finally:
        await engine.dispose()

    # Maintain PGSSLMODE=disable compatibility for isolated PG16 dry-runs.
    purge_url = database_url
    if os.environ.get("PGSSLMODE", "require") == "disable" and "sslmode=" not in purge_url:
        sep = "&" if "?" in purge_url else "?"
        purge_url = f"{purge_url}{sep}sslmode=disable"
    report = await run_maintenance(purge_url, retention_hours=24, apply=True)
    print(f"Purged expired CI test data (>24h): {report.get('applied')}", flush=True)

    if os.environ.get("PGSSLMODE", "require") == "disable":
        prev_url = os.environ["DATABASE_URL"]
        os.environ["DATABASE_URL"] = purge_url
        try:
            reset_rows = await reset_ci_ai_quota()
        finally:
            os.environ["DATABASE_URL"] = prev_url
    else:
        reset_rows = await reset_ci_ai_quota()
    print(f"Reset CI AI quota rows: {reset_rows}", flush=True)


async def seed_agy_reference_data() -> None:
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from src.database.seeds.seed_roles import seed_roles
    from src.database.seeds.seed_standard_profiles import seed_standard_profiles
    from src.database.seeds.seed_catalog_price_v2 import seed_catalog_price
    from src.database.seeds.seed_geometry_type_catalog import seed_geometry_type_catalog
    from src.database.seeds.seed_sanitary_products import add_missing_agy_products, read_plan

    engine = create_async_engine(
        make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+asyncpg"),
        connect_args={"ssl": os.environ.get("PGSSLMODE", "require") != "disable"},
    )
    try:
        async with AsyncSession(engine) as session:
            await seed_roles(session)
            await seed_standard_profiles(session)
            await seed_catalog_price(session)
            await seed_geometry_type_catalog(session)
        async with AsyncSession(engine) as session, session.begin():
            written = await add_missing_agy_products(session)
        async with AsyncSession(engine) as session:
            verified = await read_plan(session)
            if verified["add"] or verified["change"] or verified["conflict"]:
                raise RuntimeError("AGY sanitary committed rows differ from the checked catalogue")
            print(f"AGY sanitary committed added={written} verified={len(verified['same'])}", flush=True)
    finally:
        await engine.dispose()


def main() -> None:
    os.chdir(Path(__file__).resolve().parent / "src/database/migrations")
    config = Config("alembic.ini")
    scripts = ScriptDirectory.from_config(config)
    head = scripts.get_current_head()
    url = make_url(os.environ["DATABASE_URL"]).set(drivername="postgresql+psycopg2")
    agy = os.environ.get("SCAFFOLD_AGY_BOOTSTRAP") == "true"
    if agy != (url.database == "scaffold_agy_test"):
        raise RuntimeError("Database target and bootstrap flag disagree")
    engine = create_engine(url, pool_pre_ping=True)
    with engine.connect() as db:
        if not db.scalar(text("select pg_try_advisory_lock(19650, 3201)")):
            raise RuntimeError("Concurrent migration")
        before = MigrationContext.configure(db).get_current_revision()
        if agy and not before:
            if db.scalar(text("""
                select exists (
                    select from pg_namespace where nspname in ('admin','bim')
                ) or exists (
                    select from pg_tables where schemaname = 'public'
                )
            """)):
                raise RuntimeError("Refusing to initialize nonempty database")
            db.commit()
            command.upgrade(config, "head")
            before = MigrationContext.configure(db).get_current_revision()
        if not head or not before or not scripts.get_revision(before):
            raise RuntimeError("Unknown database baseline")
        print(f"Alembic baseline={before} target={head}", flush=True)
        db.commit()
        if before != head:
            command.upgrade(config, "head")
        current = MigrationContext.configure(db).get_current_revision()
        if current != head:
            raise RuntimeError("Alembic head mismatch")
        if not db.scalar(text("""
            select indisvalid and indisready from pg_index
            where indexrelid=to_regclass('bim.ix_bim_exports_run_batch_exported_at')
              and indrelid=to_regclass('bim.exports')
        """)):
            raise RuntimeError("Export index verification failed")
        db.commit()
        if agy:
            asyncio.run(seed_agy_reference_data())
        asyncio.run(ensure_draft())
        if os.environ.get("SCAFFOLD_PREPARE_LIVE_TEST", "false").lower() == "true":
            asyncio.run(prepare_live_test_data())
        print(f"Verified Alembic head={current}, index ready", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Driver errors can contain connection details. Keep them out of job logs.
        sys.exit("Migration or readback failed: " + type(exc).__name__)
