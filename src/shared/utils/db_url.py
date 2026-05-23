"""Database URL normalization for asyncpg.

Provides a single canonical function for converting PostgreSQL connection
strings from various driver schemes (psycopg2, plain postgresql://) into
the asyncpg-compatible form required by SQLAlchemy's
``create_async_engine``.

This module is the SINGLE SOURCE OF TRUTH for URL normalization.
Both backend test conftest and seed scripts import from here instead of
duplicating incompatible logic.

Typical usage::

    from shared.utils.db_url import normalize_database_url_for_asyncpg

    url, connect_args = normalize_database_url_for_asyncpg(raw_url)
    engine = create_async_engine(url, connect_args=connect_args)
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


def normalize_database_url_for_asyncpg(
    database_url: str,
) -> tuple[str, dict[str, object]]:
    """Normalize a PostgreSQL connection string for use with asyncpg.

    Performs two transformations:

    1. **Scheme normalization** — converts ``postgresql://`` and
       ``postgresql+psycopg2://`` to ``postgresql+asyncpg://``.
       Already-correct ``postgresql+asyncpg://`` URLs pass through
       unchanged.

    2. **SSL parameter migration** — asyncpg does not recognise
       ``sslmode`` as a URL query parameter.  Any non-disabled
       ``sslmode`` value is removed from the query string and
       translated to ``connect_args={"ssl": True}`` for use with
       ``create_async_engine(..., connect_args=...)``.

    Args:
        database_url: Raw PostgreSQL connection string from an
            environment variable or secret store.

    Returns:
        A ``(normalized_url, connect_args)`` tuple where:
        - *normalized_url* uses the ``postgresql+asyncpg://`` scheme.
        - *connect_args* contains SSL configuration suitable for
          asyncpg (``{"ssl": True}`` if the original URL required SSL,
          or ``{}`` otherwise).

    Raises:
        ValueError: If *database_url* is empty or blank.
    """
    if not database_url or not database_url.strip():
        raise ValueError("database_url must not be empty")

    url = database_url.strip()

    # 1. Normalize scheme to postgresql+asyncpg://
    if url.startswith("postgresql+psycopg2://"):
        url = url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    # postgresql+asyncpg:// is already correct — leave unchanged.

    # 2. Handle sslmode -> connect_args["ssl"] for asyncpg.
    #    asyncpg does NOT accept "sslmode" as a URL query parameter or
    #    connect argument.  We remove it from the query string and return
    #    connect_args={"ssl": True} instead.
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query, keep_blank_values=True)

    connect_args: dict[str, object] = {}

    if "sslmode" in query_params:
        sslmode_values = query_params.pop("sslmode")
        # Treat any non-disabled sslmode value as requiring SSL.
        if any(v not in ("disable", "allow", "prefer") for v in sslmode_values):
            connect_args["ssl"] = True
        # Remove sslmode entirely — asyncpg does not understand it.

    # Rebuild the URL without the removed sslmode parameter.
    if query_params:
        new_query = urlencode(query_params, doseq=True)
    else:
        new_query = ""
    parsed = parsed._replace(query=new_query)
    url = urlunparse(parsed)

    return url, connect_args
