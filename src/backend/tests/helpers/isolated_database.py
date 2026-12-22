"""PostgreSQL targets allowed in backend tests, independent of application config."""

from __future__ import annotations

import re
from collections.abc import MutableMapping

_DEFAULT = "postgresql+asyncpg://postgres@127.0.0.1:5432/scaffold_ci"
# Accept only the local CI URL grammar. In particular, neither a second authority
# nor a query option may override the server in SQLAlchemy, asyncpg or libpq.
_LOCAL_URL = re.compile(
    r"postgresql(?:\+(?:asyncpg|psycopg2))?://"
    r"(?P<auth>[A-Za-z0-9_.~-]+(?::(?:[A-Za-z0-9_.~-]|%[0-9a-fA-F]{2})*)?@)?"
    r"(?:localhost|127\.0\.0\.1)(?::(?P<port>[0-9]{1,5}))?"
    r"/(?P<database>scaffold_ci|scaffold_test)"
)
_ROUTING = {"PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGSERVICE", "PGSERVICEFILE"}


def postgres_dsn(raw: str) -> str:
    """Validate and normalize the DSN used by asyncpg or Alembic."""
    match = _LOCAL_URL.fullmatch(raw)
    if match is None or not 1 <= int(match["port"] or "5432") <= 65535:
        raise ValueError(
            "Set TEST_DATABASE_URL to loopback PostgreSQL on scaffold_ci or scaffold_test "
            "without query options."
        )
    return (
        f"postgresql://{match['auth'] or ''}127.0.0.1:"
        f"{match['port'] or '5432'}/{match['database']}"
    )


def pin_database(env: MutableMapping[str, str]) -> str:
    """Resolve once before importing application settings or collecting DB tests."""
    raw = env.get("TEST_DATABASE_URL", env.get("DATABASE_URL", _DEFAULT))
    url = postgres_dsn(raw).replace("postgresql://", "postgresql+asyncpg://", 1)
    # Pydantic's environment lookup is case-insensitive. Remove conflicting
    # aliases and libpq service overrides before setting its canonical values.
    for key in tuple(env):
        if key.upper() in _ROUTING | {"DATABASE_URL", "TEST_DATABASE_URL", "SYNC_DB_URL", "DATABASE_SSL"}:
            del env[key]
    env.update(
        SYNC_DB_URL=postgres_dsn(url),
        DATABASE_URL=url,
        TEST_DATABASE_URL=url,
        DATABASE_SSL="false",
        PYTHON_DOTENV_DISABLED="1",
    )
    return url


def check_database_pin(env: MutableMapping[str, str], pinned: str, settings_url: str) -> None:
    """Alembic env.py reads settings or the environment, overriding sqlalchemy.url."""
    if settings_url != pinned or env.get("DATABASE_URL") != pinned or _ROUTING.intersection(env):
        raise RuntimeError("Test database settings changed after the loopback database was pinned")
