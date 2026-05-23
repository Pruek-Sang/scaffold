"""Unit tests for shared.utils.db_url.normalize_database_url_for_asyncpg.

Covers all Neon-style URL forms that can appear in CI/CD secrets:
  1. postgresql:// → postgresql+asyncpg://
  2. postgresql+psycopg2:// → postgresql+asyncpg://
  3. postgresql+asyncpg:// → unchanged
  4. sslmode=require → removed from URL, connect_args={"ssl": True}
  5. sslmode=disable → removed from URL, connect_args={}
  6. Combined: sync URL + sslmode → async URL + ssl in connect_args
  7. Empty/blank → ValueError
  8. Real Neon URL shape (user:pass@host/database?sslmode=require)
"""

from __future__ import annotations

import pytest

from shared.utils.db_url import normalize_database_url_for_asyncpg


class TestSchemeNormalization:
    """Scheme conversion: sync drivers → asyncpg."""

    def test_plain_postgresql_to_asyncpg(self):
        """postgresql:// → postgresql+asyncpg://"""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb"
        )
        assert url.startswith("postgresql+asyncpg://")
        assert args == {}

    def test_psycopg2_to_asyncpg(self):
        """postgresql+psycopg2:// → postgresql+asyncpg://"""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql+psycopg2://user:pass@host:5432/mydb"
        )
        assert url.startswith("postgresql+asyncpg://")
        assert "psycopg2" not in url
        assert args == {}

    def test_asyncpg_unchanged(self):
        """postgresql+asyncpg:// → unchanged."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql+asyncpg://user:pass@host:5432/mydb"
        )
        assert url == "postgresql+asyncpg://user:pass@host:5432/mydb"
        assert args == {}


class TestSslModeMigration:
    """sslmode URL parameter → connect_args['ssl']."""

    def test_sslmode_require(self):
        """sslmode=require → removed from URL, connect_args has ssl=True."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb?sslmode=require"
        )
        assert "sslmode" not in url
        assert args == {"ssl": True}

    def test_sslmode_verify_full(self):
        """sslmode=verify-full → removed from URL, connect_args has ssl=True."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb?sslmode=verify-full"
        )
        assert "sslmode" not in url
        assert args == {"ssl": True}

    def test_sslmode_disable(self):
        """sslmode=disable → removed from URL, connect_args is empty."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb?sslmode=disable"
        )
        assert "sslmode" not in url
        assert args == {}

    def test_sslmode_prefer_no_ssl(self):
        """sslmode=prefer → removed, no ssl in connect_args (prefer is not enforced)."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb?sslmode=prefer"
        )
        assert "sslmode" not in url
        assert args == {}

    def test_no_sslmode(self):
        """No sslmode → URL unchanged, connect_args empty."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host:5432/mydb"
        )
        assert "?" not in url
        assert args == {}


class TestNeonUrlForms:
    """Real Neon-style URL shapes from CI secrets."""

    def test_neon_classic_sync_url(self):
        """Neon classic format: postgresql://user:pass@ep-xxx.region.aws.neon.tech/neondb?sslmode=require"""
        raw = "postgresql://neonuser:neonpass@ep-cool-name-123456.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
        url, args = normalize_database_url_for_asyncpg(raw)

        assert url.startswith("postgresql+asyncpg://")
        assert "neonuser:neonpass@ep-cool-name-123456" in url
        assert "sslmode" not in url
        assert args == {"ssl": True}

    def test_neon_psycopg2_url(self):
        """Some Neon connectors use postgresql+psycopg2://."""
        raw = "postgresql+psycopg2://neonuser:neonpass@ep-xyz.us-east-2.aws.neon.tech/neondb?sslmode=require"
        url, args = normalize_database_url_for_asyncpg(raw)

        assert url.startswith("postgresql+asyncpg://")
        assert "psycopg2" not in url
        assert "sslmode" not in url
        assert args == {"ssl": True}

    def test_neon_already_asyncpg(self):
        """Already asyncpg URL with sslmode should just strip sslmode."""
        raw = "postgresql+asyncpg://neonuser:neonpass@ep-abc.eu-west-1.aws.neon.tech/neondb?sslmode=require"
        url, args = normalize_database_url_for_asyncpg(raw)

        assert url.startswith("postgresql+asyncpg://")
        assert "sslmode" not in url
        assert "ep-abc.eu-west-1.aws.neon.tech/neondb" in url
        assert args == {"ssl": True}

    def test_neon_url_with_pooler(self):
        """Neon pooler URL (pgbouncer format)."""
        raw = "postgresql://user:pass@ep-xxx.ap-southeast-1.pooler.neon.tech/neondb?sslmode=require"
        url, args = normalize_database_url_for_asyncpg(raw)

        assert url.startswith("postgresql+asyncpg://")
        assert "pooler.neon.tech" in url
        assert "sslmode" not in url
        assert args == {"ssl": True}


class TestEdgeCases:
    """Edge cases and error handling."""

    def test_empty_string_raises(self):
        """Empty string → ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            normalize_database_url_for_asyncpg("")

    def test_whitespace_only_raises(self):
        """Whitespace-only string → ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            normalize_database_url_for_asyncpg("   \t\n  ")

    def test_url_with_leading_trailing_whitespace(self):
        """URL with surrounding whitespace is trimmed."""
        url, args = normalize_database_url_for_asyncpg(
            "  postgresql://user:pass@host/db  "
        )
        assert url == "postgresql+asyncpg://user:pass@host/db"
        assert args == {}

    def test_other_query_params_preserved(self):
        """Non-sslmode query parameters are preserved."""
        url, args = normalize_database_url_for_asyncpg(
            "postgresql://user:pass@host/db?sslmode=require&connect_timeout=10&application_name=scaffold"
        )
        assert "sslmode" not in url
        assert "connect_timeout=10" in url
        assert "application_name=scaffold" in url
        assert args == {"ssl": True}
