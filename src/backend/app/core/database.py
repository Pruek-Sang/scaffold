"""
Database Engine & Session Management — Neon Serverless PostgreSQL
=================================================================

Provides:
- `get_engine()` — singleton async engine with Neon-compatible SSL
- `get_db()` — async generator yielding `AsyncSession` for FastAPI Depends()
- `init_db()` — app startup hook (creates tables / runs migrations)
- `close_db()` — graceful shutdown (disposes pools)

Design:
- Engine is lazy-initialized on first access (not at import time)
- SSL required for Neon (enforced via `ssl=True` in asyncpg connect_args)
- Conservative pool settings for Neon free tier (~10 connection limit)
"""
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

logger = logging.getLogger("scaffold.database")

# ---------------------------------------------------------------------------
# Module-level state: engine is created once, then cached
# ---------------------------------------------------------------------------
_engine: Optional[AsyncEngine] = None


def _redact_url(url: str) -> str:
    """Return a log-safe version of a DATABASE_URL, credentials replaced with ***."""
    try:
        from urllib.parse import urlparse, urlunparse

        parsed = urlparse(url)
        # Replace the netloc (user:password@host:port) with user:***@host:port
        safe_netloc = f"{parsed.username}:***@{parsed.hostname}"
        if parsed.port:
            safe_netloc += f":{parsed.port}"
        return urlunparse((parsed.scheme, safe_netloc, parsed.path,
                           parsed.params, parsed.query, parsed.fragment))
    except Exception:
        return "<invalid-url>"


def _make_engine() -> AsyncEngine:
    """Build an async engine tuned for Neon Serverless PostgreSQL.

    Neon specifics:
      - SSL is mandatory → passed as connect_arg to asyncpg.
      - Connection limits are low on free tier (~10).
      - Pool overflow is disabled (max_overflow=0) so we never exceed pool_size.
      - Pool_pre_ping verifies connections before handing them out.
    """
    # Conditionally apply SSL based on config (Neon requires it; local may not)
    connect_args: dict = {}
    if settings.DATABASE_SSL:
        connect_args["ssl"] = True  # asyncpg ssl=require

    engine = create_async_engine(
        settings.DATABASE_URL,
        echo=settings.DEBUG,
        future=True,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=0,  # never exceed pool_size on serverless
        pool_pre_ping=True,
        pool_recycle=3600,  # recycle after 1 hour (Neon idle timeout)
        connect_args=connect_args,
    )
    logger.info(
        "Async engine created (pool_size=%d, ssl=%s, url=%s)",
        settings.DATABASE_POOL_SIZE,
        settings.DATABASE_SSL,
        _redact_url(settings.DATABASE_URL),
    )
    return engine


def get_engine() -> AsyncEngine:
    """Return the singleton async engine, creating it on first call."""
    global _engine
    if _engine is None:
        _engine = _make_engine()
    return _engine


def _get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return a session factory bound to the singleton engine."""
    return async_sessionmaker(
        bind=get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: yields a database session and closes it on exit.

    Usage:
        @router.get("/items")
        async def list_items(db: AsyncSession = Depends(get_db)):
            ...
    """
    factory = _get_session_factory()
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()


@asynccontextmanager
async def init_db() -> AsyncGenerator[None, None]:
    """Application startup hook — ensures engine is ready.

    Intended to be called from the FastAPI lifespan context manager.
    Currently only initialises the engine; Alembic handles migrations.
    Connectivity failures are tolerated so the app can still start
    (e.g. during Cloud Run cold-start before Neon wakes up).
    """
    logger.info("Database initialising …")
    engine = get_engine()
    # Verify connectivity with a lightweight round-trip
    from sqlalchemy import text
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database connectivity verified (SELECT 1 OK)")
    except Exception as exc:
        logger.warning(
            "Database connectivity check failed (app will retry on first query): %s",
            exc,
        )
    yield


async def close_db() -> None:
    """Gracefully dispose of the engine and its connection pool."""
    global _engine
    if _engine is not None:
        logger.info("Disposing database engine …")
        await _engine.dispose()
        _engine = None
        logger.info("Database engine disposed.")
