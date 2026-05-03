"""
Shared pytest fixtures for API integration tests.

Provides:
  - test_engine: Async SQLAlchemy engine pointed at the CI/local test DB.
  - test_session: AsyncSession for direct DB operations in tests.
  - test_user: A User record in admin.users (required by projects.owner_id FK).
  - async_client: httpx.AsyncClient wrapping the FastAPI app via ASGITransport.
  - auto_apply_migrations: Module-scoped fixture that runs Alembic upgrade head
    before tests in a module, then downgrades to base after.

Pattern:
  - Each test creates its own data and cleans up after itself.
  - The conftest ensures a test user exists (needed by all project-scoped routes).
  - DATABASE_URL is read from env var, falling back to a local CI default.
"""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # tests/conftest.py → backend/ → SCAFFOLD root
MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"

# ---------------------------------------------------------------------------
# Database URL resolution
# ---------------------------------------------------------------------------
TEST_DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci",
)


def _make_sync_url(async_url: str) -> str:
    """Convert an asyncpg URL to a synchronous psycopg2 URL for Alembic."""
    return re.sub(r"\+asyncpg", "", async_url)


# ---------------------------------------------------------------------------
# Engine & session fixtures (function-scoped for test isolation)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncIterator[AsyncEngine]:
    """Session-scoped async engine.

    Created once per test session and disposed at session teardown.
    """
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        pool_size=2,
        max_overflow=0,
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def test_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Function-scoped async session.

    Each test gets a fresh session.  The caller is responsible for
    committing or rolling back — we close the session at the end.
    """
    factory = async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()


# ---------------------------------------------------------------------------
# Alembic migration fixture (module-scoped)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module")
async def auto_apply_migrations() -> AsyncIterator[None]:
    """Module-scoped fixture that runs Alembic ``upgrade head`` before
    the module's tests and ``downgrade base`` after.

    Uses the synchronous psycopg2 driver because Alembic runs synchronously.
    """
    sync_url = _make_sync_url(TEST_DATABASE_URL)

    import alembic.config
    from alembic import command

    alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
    cfg = alembic.config.Config(alembic_cfg_path)
    cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
    cfg.set_main_option("sqlalchemy.url", sync_url)

    # Upgrade to head
    command.upgrade(cfg, "head")
    yield
    # Downgrade to base after module
    command.downgrade(cfg, "base")


# ---------------------------------------------------------------------------
# Test user fixture
# ---------------------------------------------------------------------------

_TEST_USER_EMAIL = "test-integration@scaffold.dev"
_TEST_USER_PASSWORD_HASH = "$argon2id$v=19$m=65536,t=3,p=4$test"  # placeholder hash


@pytest_asyncio.fixture
async def test_user(test_session: AsyncSession) -> dict[str, Any]:
    """Create a test user in admin.users and return its id + email.

    Cleans up after itself by deleting the user on teardown.
    """
    from app.models.admin import User

    user = User(
        email=_TEST_USER_EMAIL,
        password_hash=_TEST_USER_PASSWORD_HASH,
        display_name="Test Integration User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.commit()
    await test_session.refresh(user)
    user_id: uuid.UUID = user.id

    yield {"id": user_id, "email": _TEST_USER_EMAIL}

    # Cleanup
    await test_session.delete(user)
    await test_session.commit()


# ---------------------------------------------------------------------------
# HTTP client fixture
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def async_client(
    test_engine: AsyncEngine,
) -> AsyncIterator[AsyncClient]:
    """Function-scoped httpx.AsyncClient that talks to the FastAPI app
    via ASGITransport (no server required).

    Overrides the database engine so the app uses the test engine.
    This is done by monkey-patching ``app.core.database.get_engine`` and
    ``app.core.database.get_db``.
    """
    # Late imports to avoid triggering app-level engine creation at import time
    from app.core import database as db_module
    from app.main import create_application

    # Patch the engine so the app uses our test engine
    original_engine = db_module._engine
    db_module._engine = test_engine

    # Patch get_db to use a session from the test engine
    original_get_db = db_module.get_db

    async def _patched_get_db() -> AsyncIterator[AsyncSession]:
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    db_module.get_db = _patched_get_db  # type: ignore[assignment]

    app = create_application()

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    # Restore originals
    db_module._engine = original_engine
    db_module.get_db = original_get_db
