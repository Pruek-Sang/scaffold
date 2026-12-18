"""
Regression tests for seed_e2e_test_accounts.py
=================================================
Static (no-DB) unit tests for the pure helper ``normalize_database_url_for_asyncpg``
and structural assertions about the seed script's SQL/column lists and argon2
configuration.

These tests do NOT require a live database.  They import only the helper from
the seed module and inspect source text for SQL column lists.

Run:
    py -3 -m pytest src/backend/tests/db/test_seed_e2e_test_accounts.py -q
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
import pytest_asyncio

from src.database.seeds.seed_e2e_test_accounts import normalize_database_url_for_asyncpg

# ---------------------------------------------------------------------------
# Module-level fixture override: prevent root conftest's session-scoped
# ``seed_roles`` from firing (it requires a live database).
# This override is scoped to this module only — no directory-wide impact.
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="session", autouse=True)
async def seed_roles() -> AsyncIterator[list[dict[str, Any]]]:
    """No-op override — static seed tests do not seed database roles."""
    yield []


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_SEED_FILE = (
    Path(__file__).resolve().parents[4]  # back to repo root
    / "src"
    / "database"
    / "seeds"
    / "seed_e2e_test_accounts.py"
)

# ===========================================================================
# URL normalization tests
# ===========================================================================


class TestNormalizeDatabaseUrlForAsyncpg:
    """Unit tests for the pure helper function."""

    # -- Reject blank/empty --------------------------------------------------

    @pytest.mark.parametrize("bad_input", ["", "   ", "\t", "\n"])
    def test_blank_or_whitespace_raises_value_error(self, bad_input: str) -> None:
        """Blank or whitespace-only input must raise ValueError."""
        with pytest.raises(ValueError, match="must not be empty"):
            normalize_database_url_for_asyncpg(bad_input)

    # -- Plain postgresql:// scheme ------------------------------------------

    def test_plain_postgresql_without_ssl(self) -> None:
        """postgresql:// → postgresql+asyncpg://, no connect_args."""
        url = "postgresql://user:pass@localhost:5432/testdb"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert normalized.startswith("postgresql+asyncpg://")
        assert "user:pass@localhost:5432/testdb" in normalized
        assert connect_args == {}

    def test_plain_postgresql_with_sslmode_require(self) -> None:
        """postgresql:// with sslmode=require → asyncpg scheme + connect_args ssl=True."""
        url = "postgresql://user:pass@neon.tech:5432/testdb?sslmode=require"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert normalized.startswith("postgresql+asyncpg://")
        assert "sslmode" not in normalized, "sslmode must be removed from URL"
        assert connect_args == {"ssl": True}

    def test_plain_postgresql_with_sslmode_disable(self) -> None:
        """postgresql:// with sslmode=disable → sslmode removed, no connect_args."""
        url = "postgresql://user:pass@localhost:5432/testdb?sslmode=disable"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert "sslmode" not in normalized
        assert connect_args == {}

    # -- postgresql+psycopg2:// scheme ---------------------------------------

    def test_psycopg2_without_ssl(self) -> None:
        """postgresql+psycopg2:// → postgresql+asyncpg://, no connect_args."""
        url = "postgresql+psycopg2://user:pass@localhost:5432/testdb"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert normalized.startswith("postgresql+asyncpg://")
        assert connect_args == {}

    def test_psycopg2_with_sslmode_require(self) -> None:
        """psycopg2 with sslmode=require → asyncpg + connect_args ssl=True."""
        url = (
            "postgresql+psycopg2://user:pass@ep-cool-123456.us-east-2.aws.neon.tech:5432/neondb"
            "?sslmode=require"
        )
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert normalized.startswith("postgresql+asyncpg://")
        assert "sslmode" not in normalized
        assert connect_args == {"ssl": True}

    # -- Already postgresql+asyncpg:// scheme --------------------------------

    def test_already_asyncpg_without_ssl(self) -> None:
        """postgresql+asyncpg:// stays unchanged, no connect_args."""
        url = "postgresql+asyncpg://user:pass@localhost:5432/testdb"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert normalized == url
        assert connect_args == {}

    def test_already_asyncpg_with_other_params(self) -> None:
        """postgresql+asyncpg:// with non-sslmode query params preserves them."""
        url = "postgresql+asyncpg://user:pass@localhost:5432/testdb?application_name=myapp"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert "application_name=myapp" in normalized
        assert connect_args == {}

    def test_already_asyncpg_with_sslmode_require(self) -> None:
        """Already asyncpg URL with sslmode=require strips sslmode + adds ssl=True."""
        url = "postgresql+asyncpg://user:pass@neon.tech:5432/testdb?sslmode=require"
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert "sslmode" not in normalized
        assert connect_args == {"ssl": True}

    # -- Multiple query params preservation ----------------------------------

    def test_preserves_other_query_params(self) -> None:
        """Non-sslmode query parameters survive normalization."""
        url = (
            "postgresql://user:pass@localhost:5432/testdb"
            "?sslmode=require&application_name=seeder&connect_timeout=10"
        )
        normalized, connect_args = normalize_database_url_for_asyncpg(url)
        assert "sslmode" not in normalized
        assert "application_name=seeder" in normalized
        assert "connect_timeout=10" in normalized
        assert connect_args == {"ssl": True}


# ===========================================================================
# E2E_ACCOUNTS structural tests
# ===========================================================================


class TestE2EAccounts:
    """Verify seed accounts include engineer and contractor with correct roles."""

    def _get_accounts(self) -> list[dict[str, str]]:
        from src.database.seeds.seed_e2e_test_accounts import E2E_ACCOUNTS
        return E2E_ACCOUNTS

    def _get_account_by_key(self, key: str) -> dict[str, str] | None:
        for acct in self._get_accounts():
            assert "password" not in acct
            if acct["key"] == key:
                return acct
        return None

    def test_has_four_accounts(self) -> None:
        accounts = self._get_accounts()
        assert len(accounts) == 4, (
            f"Expected 4 E2E accounts, got {len(accounts)}"
        )

    def test_has_live_account(self) -> None:
        acct = self._get_account_by_key("e2e-live")
        assert acct is not None
        assert acct["email"] == "e2e-live@scaffold-ci.example.com"
        assert acct["role_name"] == "Project Owner"

    def test_has_isolation_account(self) -> None:
        acct = self._get_account_by_key("e2e-isolation")
        assert acct is not None
        assert acct["email"] == "e2e-isolation@scaffold-ci.example.com"
        assert acct["role_name"] == "Project Owner"

    def test_has_engineer_account(self) -> None:
        acct = self._get_account_by_key("e2e-engineer")
        assert acct is not None, "Missing e2e-engineer account"
        assert acct["email"] == "e2e-engineer@scaffold-ci.example.com"
        assert "password" not in acct
        assert acct["role_name"] == "Design Engineer"

    def test_has_contractor_account(self) -> None:
        acct = self._get_account_by_key("e2e-contractor")
        assert acct is not None, "Missing e2e-contractor account"
        assert acct["email"] == "e2e-contractor@scaffold-ci.example.com"
        assert "password" not in acct
        assert acct["role_name"] == "Contractor"

    def test_each_account_has_role_name_key(self) -> None:
        for acct in self._get_accounts():
            assert "role_name" in acct, (
                f"Account {acct['key']} missing 'role_name' field"
            )
            assert isinstance(acct["role_name"], str) and acct["role_name"], (
                f"Account {acct['key']} has empty role_name"
            )


# ===========================================================================
# argon2 configuration tests
# ===========================================================================


class TestArgon2Type:
    """Verify the seed script uses Argon2Type.ID (not a raw int)."""

    def test_argon2_uses_type_id_enum(self) -> None:
        """The seed module's PasswordHasher uses Argon2Type.ID."""
        # Import the module's _PH instance
        from src.database.seeds.seed_e2e_test_accounts import _PH

        # The PasswordHasher stores 'type' as the internal Argon2Type enum.
        # Access via the public 'type' attribute which argon2-cffi exposes.
        ph_type = _PH.type
        from argon2 import Type as Argon2Type

        assert ph_type is Argon2Type.ID, (
            f"Expected Argon2Type.ID, got {ph_type!r}"
        )


# ===========================================================================
# SQL column list tests
# ===========================================================================


class TestSeedUserRolesColumns:
    """Verify the user_roles INSERT column list matches Wave 0 schema."""

    # Columns that exist in admin.user_roles per 001_wave_0_foundation.py:
    #   id, user_id, role_id, granted_at, granted_by
    # The seed deliberately only inserts the four required columns.
    _EXPECTED_COLUMNS = {"id", "user_id", "role_id", "granted_at"}
    _FORBIDDEN_COLUMNS = {"created_at", "updated_at"}

    def _get_user_roles_insert_sql(self) -> str:
        """Extract the user_roles INSERT statement from the seed file source."""
        source = _SEED_FILE.read_text("utf-8")
        # Look for the INSERT INTO admin.user_roles block
        # Pattern: capture from "INSERT INTO admin.user_roles" up to "ON CONFLICT"
        match = re.search(
            r"INSERT INTO admin\.user_roles\s*\(([^)]+)\)\s*\n\s*VALUES",
            source,
            re.IGNORECASE,
        )
        assert match is not None, (
            "Could not find INSERT INTO admin.user_roles (columns) VALUES in seed source"
        )
        return match.group(1)

    def test_user_roles_insert_columns_explicit(self) -> None:
        """The user_roles INSERT must have an explicit column list (not SELECT *)."""
        columns_str = self._get_user_roles_insert_sql()
        # Ensure the column list is not empty and is not "*"
        assert columns_str.strip()
        assert columns_str.strip() != "*"

    def test_user_roles_has_required_columns(self) -> None:
        """The INSERT column list includes id, user_id, role_id, granted_at."""
        columns_str = self._get_user_roles_insert_sql()
        column_set = {c.strip().lower() for c in columns_str.split(",")}
        for col in self._EXPECTED_COLUMNS:
            assert col in column_set, (
                f"Required column '{col}' missing from user_roles INSERT"
            )

    def test_user_roles_excludes_created_at(self) -> None:
        """The INSERT column list must NOT include created_at."""
        columns_str = self._get_user_roles_insert_sql()
        assert "created_at" in self._FORBIDDEN_COLUMNS
        assert "created_at" not in columns_str.lower(), (
            "created_at must NOT appear in user_roles INSERT"
        )

    def test_user_roles_excludes_updated_at(self) -> None:
        """The INSERT column list must NOT include updated_at."""
        columns_str = self._get_user_roles_insert_sql()
        assert "updated_at" in self._FORBIDDEN_COLUMNS
        assert "updated_at" not in columns_str.lower(), (
            "updated_at must NOT appear in user_roles INSERT"
        )

    def test_user_roles_column_count_matches_wave_0_seed_columns(self) -> None:
        """The INSERT has exactly the 4 columns the seed intends to populate."""
        columns_str = self._get_user_roles_insert_sql()
        column_set = {c.strip().lower() for c in columns_str.split(",")}
        assert column_set == self._EXPECTED_COLUMNS, (
            f"Expected columns {self._EXPECTED_COLUMNS}, got {column_set}"
        )
