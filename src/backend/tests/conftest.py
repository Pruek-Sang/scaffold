"""
Shared pytest fixtures for API integration tests.

ISOLATION MODEL
===============
Each test gets its own sessions (no sharing between test code and app under
test). Connections are created fresh via NullPool (no connection reuse across
pytest-asyncio event loops). test_session auto-rollbacks on teardown.

Root causes addressed:
  1. "Event loop is closed" — NullPool avoids stale connections across
     pytest-asyncio's per-test event loops.
  2. "another operation is in progress" — separate sessions for test code
     and app under test (asyncpg doesn't support concurrent ops on one conn).
  3. Data leaking between tests — test_session auto-rollbacks.
  4. Pool exhaustion — NullPool means no pool to exhaust.

Provides:
  - test_engine: Session-scoped async engine with NullPool.
  - test_session: Function-scoped AsyncSession with auto-rollback.
  - async_client: httpx.AsyncClient with app using SEPARATE sessions.
  - auth_user: Test user in its own committed session (visible to app).
  - auth_headers_fixture: JWT headers (pure CPU, no DB).
  - auto_apply_migrations: Module-scoped Alembic upgrade head.
"""
from __future__ import annotations

import os
import re
import sys
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Callable

# Ensure src/ root is on sys.path so 'shared' package is importable
# when running tests from src/backend/ (typical pytest CWD).
# Also add repo root so `from src.ai.rag...` resolves the same way as CI
# (PYTHONPATH=github.workspace) and as uvicorn in Docker.
_SRC_ROOT = str(Path(__file__).resolve().parents[2])  # tests/ → backend/ → src/
_REPO_ROOT = str(Path(__file__).resolve().parents[3])  # tests/ → backend/ → src/ → repo root
for _p in (_REPO_ROOT, _SRC_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from shared.utils.db_url import normalize_database_url_for_asyncpg


class DeterministicUuidFactory:
    """Small deterministic UUID source for reproducible scenario tests."""

    def __init__(self) -> None:
        self._counter = 0

    def __call__(self) -> uuid.UUID:
        self._counter += 1
        return uuid.UUID(f"00000000-0000-0000-0000-{self._counter:012d}")


# ---------------------------------------------------------------------------
# Rate limiter reset (autouse — clears slowapi in-memory state between tests)
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Clear slowapi's in-memory rate limit storage between tests.

    Without this, sequential tests that hit /auth/login exhaust the 5/min
    limit and subsequent tests get 429 instead of the expected status code.
    """
    try:
        from app.middleware.rate_limit import limiter

        storage = getattr(limiter, "_storage", None)
        if storage and hasattr(storage, "storage"):
            storage.storage.clear()
        # Also try the reset() method if available
        if hasattr(limiter, "reset"):
            limiter.reset()
    except ImportError:
        pass
    yield

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS_ROOT = PROJECT_ROOT / "src" / "database" / "migrations"

# ---------------------------------------------------------------------------
# Database URL resolution
# ---------------------------------------------------------------------------

# Load .env from repo root if not already in environment.
# When pytest runs from src/backend/, the root .env is not auto-loaded.
_repo_root = str(Path(__file__).resolve().parents[3])
_env_path = Path(_repo_root) / ".env"
if _env_path.exists() and not os.environ.get("DATABASE_URL"):
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_path, override=False)
    except ImportError:
        pass

_RAW_DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/scaffold_ci",
)

# Normalize for asyncpg — handles postgresql://, postgresql+psycopg2://,
# sslmode=require, etc. coming from Neon secrets or CI env vars.
_NORMALIZED_URL, _CONNECT_ARGS = normalize_database_url_for_asyncpg(
    _RAW_DATABASE_URL
)
TEST_DATABASE_URL: str = _NORMALIZED_URL


def _make_sync_url(async_url: str) -> str:
    """Convert an asyncpg URL to a synchronous psycopg2 URL for Alembic."""
    return re.sub(r"\+asyncpg", "", async_url)


# ---------------------------------------------------------------------------
# Session factory helper
# ---------------------------------------------------------------------------
def _make_session_factory(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create a standard session factory for tests."""
    return async_sessionmaker(
        bind=bind,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


@pytest.fixture
def deterministic_clock() -> Callable[[], str]:
    """Return a stable UTC timestamp for reproducible evidence fingerprints."""

    return lambda: "2026-05-20T00:00:00Z"


@pytest.fixture
def deterministic_uuids() -> DeterministicUuidFactory:
    """Return deterministic UUIDs in a stable sequence."""

    return DeterministicUuidFactory()


@pytest.fixture
def production_safety_check() -> Callable[[str, str], None]:
    """Validate that live tests target a safe non-production test tenant."""

    def _check(live_api_url: str, test_email: str) -> None:
        if not live_api_url:
            raise AssertionError("LIVE_API_URL is required for live safety checks")
        lowered_url = live_api_url.lower()
        allow_prod = os.environ.get("SCAFFOLD_ALLOW_PROD_LIVE_TESTS") == "1"
        prod_markers = ("scaffold-gateway-rc5mtgajza-as.a.run.app", "scaffold.prueksang.com")
        if not allow_prod and any(marker in lowered_url for marker in prod_markers):
            raise AssertionError("Refusing to run live tests against production-like URL")
        allowed_domains = ("@throwaway.scaffold.dev", "@scaffold-ci.example.com")
        if not test_email.endswith(allowed_domains):
            raise AssertionError("Live test email must use a throwaway test domain")

    return _check


@pytest.fixture
def review_packet_builder(
    deterministic_clock: Callable[[], str],
    tmp_path: Path,
) -> Callable[..., Path]:
    """Build a review packet with deterministic evidence timestamps."""

    from app.services.review_packet import (
        ReviewPacketInput,
        RequirementResult,
        build_review_packet,
    )

    def _build(**overrides: Any) -> str:
        requirements = overrides.pop(
            "requirements",
            [
                RequirementResult(
                    requirement="R1",
                    level="MUST",
                    status="PASS",
                    evidence="tests and targeted pytest",
                    gap="none",
                ),
            ],
        )
        packet_input = ReviewPacketInput(
            scenario_id=overrides.pop("scenario_id", "A"),
            scenario_name=overrides.pop("scenario_name", "test hardening"),
            environment=overrides.pop("environment", "test"),
            authority_references=overrides.pop(
                "authority_references",
                (
                    "AGENTS.md",
                    "src/docs/governance/constitution.md",
                    "src/docs/governance/skill.md",
                ),
            ),
            changed_files=overrides.pop(
                "changed_files",
                ("src/backend/tests/review_packet/test_review_packet_service.py",),
            ),
            requirements=tuple(requirements),
            verification_commands=overrides.pop(
                "verification_commands",
                (("pytest src/backend/tests/review_packet -q", 0),),
            ),
            lineage=overrides.pop(
                "lineage",
                {
                    "project_id": str(uuid.UUID("00000000-0000-0000-0000-000000000001")),
                    "spec_id": str(uuid.UUID("00000000-0000-0000-0000-000000000002")),
                    "design_run_id": str(uuid.UUID("00000000-0000-0000-0000-000000000003")),
                    "export_id": str(uuid.UUID("00000000-0000-0000-0000-000000000004")),
                },
            ),
            visual_evidence=overrides.pop("visual_evidence", ("not applicable",)),
            runtime_evidence=overrides.pop("runtime_evidence", ("unit evidence only",)),
            risks=overrides.pop("risks", ("none",)),
            unverified_items=overrides.pop("unverified_items", ("none",)),
            run_at=overrides.pop("run_at", deterministic_clock()),
        )
        packet_dir = overrides.pop("packet_dir", tmp_path / "review-packet")
        return build_review_packet(packet_dir, packet_input)

    return _build


# ---------------------------------------------------------------------------
# Engine fixture (session-scoped, NullPool — no stale connections)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncIterator[AsyncEngine]:
    """Session-scoped async engine with NullPool.

    NullPool ensures every connect() creates a fresh connection and every
    close() actually closes it. This eliminates stale-connection bugs when
    pytest-asyncio creates a new event loop per test.

    Uses normalized DATABASE_URL + connect_args (SSL, etc.) from the
    shared db_url helper so Neon-style URLs work correctly.
    """
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        future=True,
        poolclass=NullPool,  # No pooling — fresh connection each time
        connect_args=_CONNECT_ARGS,  # SSL config for asyncpg/Neon
    )
    yield engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# test_session — auto-rollback, for test assertions only
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def test_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Function-scoped session for test assertions. Auto-rollbacks on teardown.

    This session is separate from the one used by async_client's app.
    Data committed by the app via async_client will be visible here (same DB).
    """
    factory = _make_session_factory(test_engine)
    async with factory() as session:
        try:
            yield session
        finally:
            await session.rollback()
            await session.close()


# ---------------------------------------------------------------------------
# Alembic migration fixture (module-scoped)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module")
async def auto_apply_migrations() -> AsyncIterator[None]:
    """Module-scoped fixture that ensures migrations are at head.

    UPGRADE ONLY — does NOT downgrade after tests.
    This fixture is a no-op when running against a database that already
    has all migrations applied (idempotent upgrade).
    """
    sync_url = _make_sync_url(TEST_DATABASE_URL)

    import alembic.config
    from alembic import command

    alembic_cfg_path = str(MIGRATIONS_ROOT / "alembic.ini")
    cfg = alembic.config.Config(alembic_cfg_path)
    cfg.set_main_option("script_location", str(MIGRATIONS_ROOT))
    cfg.set_main_option("sqlalchemy.url", sync_url)

    # Upgrade to head (idempotent — no-op if already at head)
    command.upgrade(cfg, "head")
    yield
    # NO DOWNGRADE — do not destroy the database


# ---------------------------------------------------------------------------
# Test user fixture (uses test_session — auto-rollback, no manual cleanup)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def test_user(test_session: AsyncSession) -> dict[str, Any]:
    """Create a test user in admin.users and return its id + email.

    Auto-rolled-back by test_session teardown. No manual cleanup needed.
    Uses a unique email per test invocation.
    """
    from app.models.admin import User

    unique_email = f"test-integration-{uuid.uuid4().hex[:8]}@scaffold.dev"
    user = User(
        email=unique_email,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        display_name="Test Integration User",
        is_active=True,
        is_superuser=False,
    )
    test_session.add(user)
    await test_session.flush()
    user_id: uuid.UUID = user.id

    yield {"id": user_id, "email": unique_email}
    # No cleanup — rollback handles it


# ---------------------------------------------------------------------------
# HTTP client fixture — SEPARATE sessions for app (no sharing)
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def async_client(
    test_engine: AsyncEngine,
) -> AsyncIterator[AsyncClient]:
    """Function-scoped httpx.AsyncClient that talks to the FastAPI app
    via ASGITransport (no server required).

    The app's get_db dependency creates a FRESH session per request (not
    shared with test_session). This avoids asyncpg's "another operation is
    in progress" error — asyncpg connections cannot be used concurrently.
    """
    from app.core import database as db_module
    from main import create_application

    # Patch the engine so the app uses our test engine
    original_engine = db_module._engine
    db_module._engine = test_engine

    # Patch get_db to create fresh sessions per request
    original_get_db = db_module.get_db
    factory = _make_session_factory(test_engine)

    async def _patched_get_db() -> AsyncIterator[AsyncSession]:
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


# ---------------------------------------------------------------------------
# Auth test fixtures
# ---------------------------------------------------------------------------


async def create_test_user(
    db: AsyncSession,
    email: str,
    password: str,
    role_name: str = "Project Owner",
) -> dict[str, Any]:
    """Create a user with hashed password and assigned role.

    Returns dict with 'id', 'email', 'password', 'display_name'.
    The caller is responsible for cleanup.
    """
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from sqlalchemy import select

    password_hash = hash_password(password)
    user = User(
        email=email,
        password_hash=password_hash,
        display_name=f"Test {email.split('@')[0]}",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    stmt = select(Role).where(Role.name == role_name)
    result = await db.execute(stmt)
    role = result.scalars().first()

    if role:
        user_role = UserRole(user_id=user.id, role_id=role.id)
        db.add(user_role)

    await db.commit()
    await db.refresh(user)

    return {
        "id": user.id,
        "email": user.email,
        "password": password,
        "display_name": user.display_name,
    }


async def auth_headers(db: AsyncSession, user_id: uuid.UUID) -> dict[str, str]:
    """Create a valid JWT access token for the given user.

    Returns {'Authorization': 'Bearer <token>'} dict for httpx requests.
    """
    from app.auth.jwt import create_access_token
    from app.models.admin import User, UserRole
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(joinedload(User.user_roles).joinedload(UserRole.role))
    )
    result = await db.execute(stmt)
    user = result.unique().scalars().first()

    role_names: list[str] = []
    if user:
        role_names = [ur.role.name for ur in user.user_roles if ur.role]

    token = create_access_token(
        user_id=str(user_id),
        role_names=role_names,
    )
    return {"Authorization": f"Bearer {token}"}


# ── Fixture-based auth helpers ─────────────────────────────────────────


_AUTH_USER_PASSWORD = "AuthTest123!"


@pytest_asyncio.fixture(scope="session", autouse=True)
async def seed_roles(test_engine: AsyncEngine) -> AsyncIterator[list[dict[str, Any]]]:
    """Seed essential roles into admin.roles if they don't exist.

    Session-scoped + autouse — runs ONCE per test session (not per function).
    Uses savepoints for atomic upsert: if a role already exists (concurrent
    test or prior run), catches IntegrityError and reselects instead of
    raising. Commits roles so they are visible to the app and other fixtures.

    Creates: Project Owner, Engineer, Contractor (matching Phase 7 RBAC roles).
    """
    if os.environ.get("SCAFFOLD_SKIP_DB_SEED") == "1":
        yield []
        return

    from app.models.admin import Role
    from sqlalchemy import select

    roles_to_seed = [
        {"name": "Project Owner", "description": "Project owner — full CRUD on own projects"},
        {"name": "Engineer", "description": "Licensed engineer — can fill engineer-only fields and sign off"},
        {"name": "Contractor", "description": "Contractor — read-only access to assigned projects"},
    ]

    factory = _make_session_factory(test_engine)
    created_roles: list[dict[str, Any]] = []

    async with factory() as session:
        for role_data in roles_to_seed:
            try:
                async with session.begin_nested():  # savepoint — isolates each insert
                    role = Role(**role_data)
                    session.add(role)
                    await session.flush()
                    created_roles.append({"id": role.id, "name": role.name})
            except IntegrityError:
                # Savepoint auto-rolled back — safe to reselect outside
                stmt = select(Role).where(Role.name == role_data["name"])
                result = await session.execute(stmt)
                existing = result.scalars().first()
                if existing:
                    created_roles.append({"id": existing.id, "name": existing.name})
        await session.commit()

    yield created_roles
    # No cleanup — roles are reference data, safe to leave


@pytest_asyncio.fixture
async def auth_user(test_engine: AsyncEngine, seed_roles: list[dict[str, Any]]) -> dict[str, Any]:
    """Create a fully-seeded auth test user with Project Owner role.

    Uses its OWN session (separate from test_session and async_client).
    Commits the user so it's visible to the app via async_client.
    Cleans up by deleting the user on teardown.
    """
    import uuid as _uuid
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole
    from app.models.bim_core import Project
    from sqlalchemy import delete, select

    email = f"auth-test-{_uuid.uuid4().hex[:8]}@scaffold-test.dev"
    password = _AUTH_USER_PASSWORD

    factory = _make_session_factory(test_engine)

    user_data: dict[str, Any] = {}
    user_id: Any = None

    try:
        async with factory() as session:
            # Create user with real argon2id hash
            user = User(
                email=email,
                password_hash=hash_password(password),
                display_name=f"Auth Test {email[:12]}",
                is_active=True,
                is_superuser=False,
            )
            session.add(user)
            await session.flush()

            # Look up Project Owner role
            stmt = select(Role).where(Role.name == "Project Owner")
            result = await session.execute(stmt)
            role = result.scalars().first()

            role_names: list[str] = []
            if role:
                user_role = UserRole(user_id=user.id, role_id=role.id)
                session.add(user_role)
                role_names = [role.name]

            await session.commit()
            await session.refresh(user)

            user_data = {
                "id": user.id,
                "email": email,
                "password": password,
                "display_name": user.display_name,
                "role_names": role_names,
            }
            user_id = user.id

        yield user_data
    finally:
        if user_id is not None:
            async with factory() as session:
                # Product DELETE archives projects; test teardown still needs a
                # hard purge for ephemeral rows before deleting the owning user.
                await session.execute(delete(Project).where(Project.owner_id == user_id))
                stmt = select(User).where(User.id == user_id)
                result = await session.execute(stmt)
                u = result.scalars().first()
                if u:
                    await session.delete(u)
                    await session.commit()


@pytest_asyncio.fixture
async def auth_headers_fixture(
    auth_user: dict[str, Any],
) -> dict[str, str]:
    """Return Authorization header dict for the auth_user.

    PURE CPU — no DB access. Uses role_names pre-captured by auth_user fixture.
    """
    from app.auth.jwt import create_access_token

    user_id = auth_user["id"]
    role_names: list[str] = auth_user.get("role_names", [])

    token = create_access_token(
        user_id=str(user_id),
        role_names=role_names,
    )
    return {"Authorization": f"Bearer {token}"}


# ── CRUD Factory fixtures (API-driven, auto-cleanup) ───────────────────


@pytest_asyncio.fixture
async def project_factory(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    auth_user: dict[str, Any],
    test_engine: AsyncEngine,
) -> AsyncIterator[Any]:
    """Create projects via API. Track IDs and delete on teardown.

    Usage:
        proj = await project_factory(name="My Project", code="PRJ-001")
        proj_id = proj["id"]

    The created project is archived through the public API and then hard-purged
    directly from the test DB during fixture teardown (before auth_user
    teardown, preventing FK violations). Product DELETE remains non-destructive;
    this purge path is test infrastructure only.
    """
    import uuid as _uuid

    created_ids: list[str] = []

    async def _create(**overrides: Any) -> dict:
        payload = {
            "name": overrides.pop("name", f"proj-{_uuid.uuid4().hex[:8]}"),
            "code": overrides.pop("code", f"P-{_uuid.uuid4().hex[:6]}"),
            "owner_id": overrides.pop("owner_id", str(auth_user["id"])),
            **overrides,
        }
        resp = await async_client.post(
            "/api/v1/projects",
            json=payload,
            headers=auth_headers_fixture,
        )
        assert resp.status_code in (200, 201), f"Create project failed: {resp.status_code} {resp.text[:300]}"
        body = resp.json()
        created_ids.append(body["id"])
        return body

    yield _create

    # Teardown: delete in reverse order
    factory = _make_session_factory(test_engine)
    for pid in reversed(created_ids):
        try:
            await async_client.delete(
                f"/api/v1/projects/{pid}",
                headers=auth_headers_fixture,
            )
        except Exception:
            pass  # Best-effort on ephemeral CI DB
        try:
            from sqlalchemy import delete

            from app.models.bim_core import Project

            async with factory() as session:
                await session.execute(
                    delete(Project).where(Project.id == uuid.UUID(pid))
                )
                await session.commit()
        except Exception:
            pass  # Best-effort hard purge for test-owned rows only


async def get_auth_client(
    test_engine: AsyncEngine,
    token_headers: dict[str, str] | None = None,
) -> AsyncClient:
    """Create an httpx AsyncClient with optional auth headers.

    Usage:
        client = await get_auth_client(test_engine, token_headers)
    """
    from app.core import database as db_module
    from main import create_application

    db_module._engine = test_engine

    factory = _make_session_factory(test_engine)

    async def _patched_get_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            try:
                yield session
            finally:
                await session.close()

    db_module.get_db = _patched_get_db

    app = create_application()

    headers: dict[str, str] = {}
    if token_headers:
        headers.update(token_headers)

    client = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
    )

    return client
