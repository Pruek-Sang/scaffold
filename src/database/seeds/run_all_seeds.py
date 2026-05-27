"""
Master seed runner — runs all seeds in order.
==============================================
Execution order:
1. seed_roles               — admin.roles
2. seed_standard_profiles   — bim.standard_profiles
3. seed_catalog_price       — bim.catalog_entries, bim.price_books, bim.price_book_items
4. seed_validation_rules    — bim.validation_rules
5. seed_design_brief_catalog — bim.catalog_entries design brief taxonomy
6. seed_e2e_test_accounts   — admin.users + admin.user_roles (live + isolation)
7. seed_engineer_user       — admin.users + admin.user_roles (engineer + contractor)

Preflight checks:
- Verifies Alembic is at HEAD (migrations applied)
- Verifies price_catalog_seed.json exists (parser must run first)

Usage:
    python src/database/seeds/run_all_seeds.py
"""

import asyncio
import os
import sys
import time
from pathlib import Path

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

# Add seeds dir to path for local imports
SEEDS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SEEDS_DIR))

from seed_catalog_price import seed_catalog_price, SEED_JSON_PATH
from seed_design_brief_catalog import seed_design_brief_catalog
from seed_e2e_test_accounts import seed_e2e_test_accounts
from seed_engineer_user import seed_engineer_user
from seed_roles import seed_roles
from seed_standard_profiles import seed_standard_profiles
from seed_validation_rules import seed_validation_rules

logger = structlog.get_logger()


async def _preflight_checks(engine) -> None:
    """Verify preconditions before seeding."""
    # Check 1: price_catalog_seed.json exists
    if not SEED_JSON_PATH.exists():
        raise FileNotFoundError(
            f"Seed JSON not found: {SEED_JSON_PATH}\n"
            f"  Run: python src/database/scripts/parse_price_catalog.py"
        )
    logger.info("preflight: seed_json_found", path=str(SEED_JSON_PATH))

    # Check 2: Alembic is at HEAD (migration 007 at minimum)
    async with AsyncSession(engine) as session:
        result = await session.execute(
            text("SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                 "WHERE table_schema='bim' AND table_name='price_book_items' "
                 "AND column_name='source_meta')")
        )
        has_source_meta = result.scalar_one()
        if not has_source_meta:
            raise RuntimeError(
                "Migration 007 not applied — bim.price_book_items missing source_meta column.\n"
                "  Run: alembic -c src/database/migrations/alembic.ini upgrade head"
            )
    logger.info("preflight: migration_007_verified")


async def run_all_seeds(database_url: str) -> dict[str, int | str]:
    """Run all seed scripts in dependency order. Returns summary dict."""
    engine = create_async_engine(database_url, echo=False, pool_size=5, max_overflow=0)
    summary: dict[str, int | str] = {}
    start_time = time.time()

    try:
        # Preflight checks
        await _preflight_checks(engine)

        # -----------------------------------------------------------------------
        # Step 1: Roles
        # -----------------------------------------------------------------------
        logger.info("=== STEP 1/5: Seeding roles ===")
        try:
            async with AsyncSession(engine) as session:
                role_count = await seed_roles(session)
            summary["roles"] = role_count
            logger.info("STEP 1/5 complete", roles_inserted=role_count)
        except Exception as exc:
            logger.error("STEP 1/5 FAILED", error=str(exc))
            summary["roles"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 2: Standard Profiles
        # -----------------------------------------------------------------------
        logger.info("=== STEP 2/5: Seeding standard profiles ===")
        try:
            async with AsyncSession(engine) as session:
                sp_count = await seed_standard_profiles(session)
            summary["standard_profiles"] = sp_count
            logger.info("STEP 2/5 complete", profiles_inserted=sp_count)
        except Exception as exc:
            logger.error("STEP 2/5 FAILED", error=str(exc))
            summary["standard_profiles"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 3: Catalog + Price Book + Price Items
        # -----------------------------------------------------------------------
        logger.info("=== STEP 3/5: Seeding catalog and prices ===")
        try:
            async with AsyncSession(engine) as session:
                cp_counts = await seed_catalog_price(session)
            summary["catalog_entries"] = cp_counts["catalog"]
            summary["price_books"] = cp_counts["price_book"]
            summary["price_book_items"] = cp_counts["price_items"]
            logger.info(
                "STEP 3/5 complete",
                catalog=cp_counts["catalog"],
                price_book=cp_counts["price_book"],
                price_items=cp_counts["price_items"],
            )
        except Exception as exc:
            logger.error("STEP 3/5 FAILED", error=str(exc))
            summary["catalog_entries"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 4: Validation Rules
        # -----------------------------------------------------------------------
        logger.info("=== STEP 4/5: Seeding validation rules ===")
        try:
            async with AsyncSession(engine) as session:
                vr_count = await seed_validation_rules(session)
            summary["validation_rules"] = vr_count
            logger.info("STEP 4/5 complete", rules_inserted=vr_count)
        except Exception as exc:
            logger.error("STEP 4/5 FAILED", error=str(exc))
            summary["validation_rules"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 5: Design Brief Catalog Taxonomy
        # -----------------------------------------------------------------------
        logger.info("=== STEP 5/7: Seeding design brief catalog ===")
        try:
            async with AsyncSession(engine) as session:
                dbc_counts = await seed_design_brief_catalog(session)
            summary["design_brief_catalog_entries"] = dbc_counts["total"]
            logger.info(
                "STEP 5/7 complete",
                inserted=dbc_counts["inserted"],
                updated=dbc_counts["updated"],
                total=dbc_counts["total"],
            )
        except Exception as exc:
            logger.error("STEP 5/7 FAILED", error=str(exc))
            summary["design_brief_catalog_entries"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 6: E2E Test Accounts (live + isolation)
        # -----------------------------------------------------------------------
        logger.info("=== STEP 6/7: Seeding E2E test accounts ===")
        try:
            async with AsyncSession(engine) as session:
                e2e_counts = await seed_e2e_test_accounts(session)
            summary["e2e_test_accounts"] = e2e_counts["users"]
            summary["e2e_test_roles"] = e2e_counts["user_roles"]
            logger.info(
                "STEP 6/7 complete",
                users=e2e_counts["users"],
                roles=e2e_counts["user_roles"],
            )
        except Exception as exc:
            logger.error("STEP 6/7 FAILED", error=str(exc))
            summary["e2e_test_accounts"] = f"FAILED: {exc}"
            raise

        # -----------------------------------------------------------------------
        # Step 7: Engineer + Contractor E2E accounts
        # -----------------------------------------------------------------------
        logger.info("=== STEP 7/7: Seeding engineer + contractor accounts ===")
        try:
            async with AsyncSession(engine) as session:
                eng_counts = await seed_engineer_user(session)
            summary["engineer_contractor_accounts"] = eng_counts["users"]
            summary["engineer_contractor_roles"] = eng_counts["user_roles"]
            logger.info(
                "STEP 7/7 complete",
                users=eng_counts["users"],
                roles=eng_counts["user_roles"],
            )
        except Exception as exc:
            logger.error("STEP 7/7 FAILED", error=str(exc))
            summary["engineer_contractor_accounts"] = f"FAILED: {exc}"
            raise

        elapsed = time.time() - start_time
        summary["elapsed_seconds"] = f"{elapsed:.2f}"
        logger.info("ALL SEEDS COMPLETE", elapsed=f"{elapsed:.2f}s", summary=summary)

    finally:
        await engine.dispose()

    return summary


def main() -> None:
    """Entry point."""
    structlog.configure(
        processors=[
            structlog.stdlib.add_log_level,
            structlog.dev.ConsoleRenderer(),
        ]
    )

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("❌ DATABASE_URL environment variable is required")
        sys.exit(1)

    print("=" * 60)
    print("SCAFFOLD — Master Seed Runner")
    print("=" * 60)

    summary = asyncio.run(run_all_seeds(database_url))

    print("\n" + "=" * 60)
    print("SEED SUMMARY")
    print("=" * 60)
    for key, value in summary.items():
        label = key.replace("_", " ").title()
        print(f"  {label}: {value}")
    print("=" * 60)


if __name__ == "__main__":
    main()
