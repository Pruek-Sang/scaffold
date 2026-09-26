"""
Alembic Environment Configuration — SCAFFOLD
=============================================
Loads the async DATABASE_URL from the application's pydantic-settings config,
converts it to a sync-style URL for Alembic's synchronous migration runner
(using psycopg2), and configures schema-aware autogeneration for admin, bim,
and audit schemas.

Usage:
    alembic upgrade head
    alembic downgrade -1
    alembic revision --autogenerate -m "describe_change"

Environments:
    DEV:  local .env → DATABASE_URL
    CI:   DATABASE_URL env var set externally
    TEST: DATABASE_URL pointing to test DB
"""
from logging.config import fileConfig
from pathlib import Path
from typing import Any

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import make_url

# ---------------------------------------------------------------------------
# Alembic Config object
# ---------------------------------------------------------------------------
config: Any = context.config

# Set up Python logging from alembic.ini
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ---------------------------------------------------------------------------
# Load DATABASE_URL from project settings
# ---------------------------------------------------------------------------
# Try loading via the backend's pydantic-settings (respects .env at project root)
# Falls back to DATABASE_URL env var as direct override.
# ---------------------------------------------------------------------------
import os
import sys

# Add the backend app root to sys.path so we can import config
_backend_app_root = str(Path(__file__).resolve().parents[3] / "src" / "backend")
if _backend_app_root not in sys.path:
    sys.path.insert(0, _backend_app_root)

try:
    from app.core.config import settings

    async_url: str = settings.DATABASE_URL
except Exception:
    async_url = os.environ.get("DATABASE_URL", "")

if not async_url:
    raise RuntimeError(
        "DATABASE_URL not found. Set DATABASE_URL env var or ensure "
        "src/backend/.env exists with DATABASE_URL=postgresql+asyncpg://..."
    )

# ---------------------------------------------------------------------------
# Convert asyncpg URL → sync psycopg2 URL for Alembic
# Alembic uses synchronous SQLAlchemy; asyncpg driver won't work.
# ---------------------------------------------------------------------------
_database_url = make_url(async_url)
if _database_url.get_backend_name() != "postgresql":
    raise RuntimeError("Alembic requires a PostgreSQL DATABASE_URL")
_sync_url: str = _database_url.set(drivername="postgresql+psycopg2").render_as_string(
    hide_password=False
)

# Override sqlalchemy.url in Alembic config
config.set_main_option("sqlalchemy.url", _sync_url)

# ---------------------------------------------------------------------------
# MetaData for autogenerate support
# ---------------------------------------------------------------------------
# Import all declarative models so Alembic can detect schema changes.
# Models register themselves on the Base.metadata.
# ---------------------------------------------------------------------------
try:
    from app.models import SQLAlchemyBase  # noqa: F401 — imported for metadata
    target_metadata = SQLAlchemyBase.metadata
except ImportError:
    # Models may not exist yet — that's OK for raw migrations
    target_metadata = None

# ---------------------------------------------------------------------------
# Schema naming convention for Alembic
# ---------------------------------------------------------------------------
# https://alembic.sqlalchemy.org/en/latest/naming.html
# ---------------------------------------------------------------------------
from sqlalchemy import MetaData  # noqa: E402

convention: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# ---------------------------------------------------------------------------
# Run migrations
# ---------------------------------------------------------------------------


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    context.configure(
        url=_sync_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode with a live database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
