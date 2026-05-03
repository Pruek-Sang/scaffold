#!/usr/bin/env python3
"""
Real-time Neon Serverless PostgreSQL Connection Test
====================================================

Usage (PowerShell):
    wsl bash -c "cd /mnt/d/Linux_Work/SCAFFOLD && python3 scratch/test_neon_connection.py"

Usage (Linux/WSL):
    cd /mnt/d/Linux_Work/SCAFFOLD
    python3 scratch/test_neon_connection.py

This script:
  1. Loads .env variables (python-dotenv)
  2. Creates an async engine with Neon-compatible SSL settings
  3. Connects, runs SELECT 1, reports latency
  4. Tests pool reuse (two sequential queries)
  5. Disposes the engine cleanly
Exit code: 0 on full success, 1 on any test failure.
"""
import asyncio
import os
import sys
from time import monotonic
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# Credential-safe helpers
# ---------------------------------------------------------------------------

def _redact_url(url: str) -> str:
    """Return a log-safe version of a DATABASE_URL with password replaced by ``***``."""
    try:
        parsed = urlparse(url)
        safe_netloc = f"{parsed.username}:***@{parsed.hostname}"
        if parsed.port:
            safe_netloc += f":{parsed.port}"
        from urllib.parse import urlunparse
        return urlunparse((parsed.scheme, safe_netloc, parsed.path,
                           parsed.params, parsed.query, parsed.fragment))
    except Exception:
        return "<invalid-url>"

# ---------------------------------------------------------------------------
# Load .env if available — fall back to manual DATABASE_URL
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv

    env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
    loaded = load_dotenv(env_path)
    if loaded:
        print(f"[INFO]  Loaded .env from: {os.path.abspath(env_path)}")
    else:
        print(f"[WARN]  .env not found at {os.path.abspath(env_path)}, "
              f"trying environment variables")
except ImportError:
    print("[WARN]  python-dotenv not installed; relying on environment variables")


DATABASE_URL = os.getenv("DATABASE_URL")
DATABASE_SSL = os.getenv("DATABASE_SSL", "true").lower() == "true"
DATABASE_POOL_SIZE = int(os.getenv("DATABASE_POOL_SIZE", "5"))


# ---------------------------------------------------------------------------
# Validate environment
# ---------------------------------------------------------------------------
def validate_url(url: str) -> None:
    """Basic sanity check on the connection string."""
    if not url:
        print("[FAIL]  DATABASE_URL is not set!")
        sys.exit(1)

    if "postgresql+asyncpg://" not in url:
        print(f"[WARN]  URL should use 'postgresql+asyncpg://' "
              f"scheme for asyncpg driver (found: {url.split('://')[0]}://)")

    parsed = urlparse(url)
    if parsed.hostname and "neon.tech" in parsed.hostname:
        print(f"[INFO]  Detected Neon host: {parsed.hostname}")
    else:
        print(f"[INFO]  Host: {parsed.hostname or '<unknown>'}")

    if "sslmode=require" in url or DATABASE_SSL:
        print("[INFO]  SSL mode: require (Neon-compatible)")
    else:
        print("[WARN]  SSL is not explicitly enabled — Neon requires SSL!")


# ---------------------------------------------------------------------------
# Test connection
# ---------------------------------------------------------------------------
async def test_connection() -> None:
    """Run a live connection test against Neon PostgreSQL."""
    overall_pass = True

    validate_url(DATABASE_URL)

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    # Build connect_args for asyncpg — SSL required for Neon
    connect_args: dict = {}
    if DATABASE_SSL:
        connect_args["ssl"] = True

    print()
    print("─" * 60)
    print("  Connecting to Neon Serverless PostgreSQL …")
    print("─" * 60)
    print(f"  Pool size:  {DATABASE_POOL_SIZE}")
    print(f"  SSL:        {DATABASE_SSL}")
    # Log only a redacted URL — never display credentials in output
    print(f"  Engine URL: {_redact_url(DATABASE_URL)}")
    print()

    engine = create_async_engine(
        DATABASE_URL,
        echo=False,
        pool_size=DATABASE_POOL_SIZE,
        max_overflow=0,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    # ── Test 1: Basic round-trip ────────────────────────────────────────
    try:
        start = monotonic()
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1 AS test_val"))
            row = result.fetchone()
            elapsed = (monotonic() - start) * 1000
            print(f"  [PASS]  Test 1 — SELECT 1 returned: {row[0]}")
            print(f"          Latency: {elapsed:.1f} ms")
    except Exception as exc:
        print(f"  [FAIL]  Test 1 — Connection failed: {exc}")
        print()
        print("  ─── DIAGNOSTICS ───")
        print(f"  Is SSL enabled?  {DATABASE_SSL}")
        print("  Hint: Neon requires SSL. If you see 'no pg_hba.conf entry'")
        print("  or 'SSL connection required', ensure DATABASE_SSL=true.")
        print("  Also verify the DATABASE_URL password has no special chars")
        print("  that might need URL-encoding (%XX).")
        await engine.dispose()
        overall_pass = False
        # fall through so all tests run; exit code handled at end

    # ── Test 2: Pool reuse (two sequential queries) ─────────────────────
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(
                "SELECT current_database(), version()"
            ))
            db_name, db_version = result.fetchone()

        print(f"  [PASS]  Test 2 — Pool reuse OK")
        print(f"          Database: {db_name}")
        # Truncate the version string for readability
        short_ver = db_version.split("\n")[0][:60]
        print(f"          Version:  {short_ver}…")
    except Exception as exc:
        print(f"  [FAIL]  Test 2 — Pool reuse failed: {exc}")
        overall_pass = False

    # ── Test 3: PostgreSQL server info ──────────────────────────────────
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SHOW server_version"))
            pg_version = result.fetchone()[0]
        print(f"  [PASS]  Test 3 — PostgreSQL version: {pg_version}")
        print()
    except Exception as exc:
        print(f"  [FAIL]  Test 3 — Version check failed: {exc}")
        overall_pass = False

    # ── Cleanup ─────────────────────────────────────────────────────────
    await engine.dispose()
    print("  ─── Connection pool disposed cleanly ───")

    if not overall_pass:
        print()
        print("  ─── SOME TESTS FAILED — see above ───")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    """Entry point with proper asyncio handling."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(test_connection())


if __name__ == "__main__":
    main()
