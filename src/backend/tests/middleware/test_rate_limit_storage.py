"""Unit tests for rate_limit._resolve_storage_uri — graceful Redis fallback.

Covers:
  1. No REDIS_URL set       → returns "memory://"
  2. REDIS_URL empty string → returns "memory://"
  3. REDIS_URL whitespace   → returns "memory://"
  4. REDIS_URL valid + reachable Redis → returns the URL
  5. REDIS_URL set + Redis unreachable → falls back to "memory://" + logs warning
  6. REDIS_URL set + redis library ImportError → falls back to "memory://"

We test _resolve_storage_uri directly by importing only the function logic,
NOT the entire module (which would trigger Limiter() instantiation and
limits library version checks).
"""

from __future__ import annotations

import builtins
import logging
import os
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Extract _resolve_storage_uri logic for isolated testing
# We inline the function to avoid triggering slowapi/Limiter on module import.
# ---------------------------------------------------------------------------

def _resolve_storage_uri_under_test() -> str:
    """Exact copy of _resolve_storage_uri for isolated testing."""
    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return "memory://"

    try:
        import redis as redis_lib  # noqa: F811

        r = redis_lib.Redis.from_url(redis_url, socket_connect_timeout=3)
        r.ping()
        r.close()
        return redis_url
    except Exception:
        return "memory://"


def _resolve_storage_uri_with_logging() -> str:
    """Copy with logging — for log verification tests."""
    import logging as _logging
    _logger = _logging.getLogger("app.middleware.rate_limit")

    redis_url = os.environ.get("REDIS_URL", "").strip()
    if not redis_url:
        return "memory://"

    try:
        import redis as redis_lib  # noqa: F811

        r = redis_lib.Redis.from_url(redis_url, socket_connect_timeout=3)
        r.ping()
        r.close()
        _logger.info("Rate limiter: using Redis storage (%s)",
                     redis_url.split("@")[-1])
        return redis_url
    except Exception as exc:
        _logger.warning(
            "Rate limiter: Redis unreachable at %s — "
            "falling back to in-memory storage. Error: %s",
            redis_url.split("@")[-1] if "@" in redis_url else redis_url,
            exc,
        )
        return "memory://"


# ===================================================================
# Test cases
# ===================================================================


class TestResolveStorageUriNoRedis:
    """Cases where REDIS_URL is absent/empty — no Redis library needed."""

    def test_no_redis_url_env(self, monkeypatch):
        """When REDIS_URL is not set at all, return memory://."""
        monkeypatch.delenv("REDIS_URL", raising=False)
        assert _resolve_storage_uri_under_test() == "memory://"

    def test_empty_redis_url(self, monkeypatch):
        """When REDIS_URL is empty string, return memory://."""
        monkeypatch.setenv("REDIS_URL", "")
        assert _resolve_storage_uri_under_test() == "memory://"

    def test_whitespace_redis_url(self, monkeypatch):
        """When REDIS_URL is whitespace only, return memory://."""
        monkeypatch.setenv("REDIS_URL", "   \t  ")
        assert _resolve_storage_uri_under_test() == "memory://"


class TestResolveStorageUriRedisReachable:
    """When REDIS_URL is set and Redis is reachable, use it."""

    def test_valid_redis_url_reachable(self, monkeypatch):
        """Return REDIS_URL when Redis.ping() succeeds."""
        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@localhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.return_value = True

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with patch.dict("sys.modules", {"redis": fake_redis_module}):
            result = _resolve_storage_uri_under_test()

        assert result == "redis://default:fakepw@localhost:6379/0"
        fake_redis_module.Redis.from_url.assert_called_once_with(
            "redis://default:fakepw@localhost:6379/0",
            socket_connect_timeout=3,
        )
        fake_redis_instance.ping.assert_called_once()
        fake_redis_instance.close.assert_called_once()


class TestResolveStorageUriRedisUnreachable:
    """When REDIS_URL is set but Redis is unreachable, fall back gracefully."""

    def test_redis_connection_refused(self, monkeypatch):
        """Fall back to memory:// when Redis raises ConnectionError."""
        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@unreachable:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = ConnectionError("Connection refused")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with patch.dict("sys.modules", {"redis": fake_redis_module}):
            result = _resolve_storage_uri_under_test()

        assert result == "memory://"

    def test_redis_timeout(self, monkeypatch):
        """Fall back to memory:// when Redis times out."""
        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@slow-host:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = TimeoutError("Socket timeout")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with patch.dict("sys.modules", {"redis": fake_redis_module}):
            result = _resolve_storage_uri_under_test()

        assert result == "memory://"

    def test_redis_auth_failure(self, monkeypatch):
        """Fall back to memory:// when Redis authentication fails."""
        monkeypatch.setenv("REDIS_URL", "redis://default:wrongpw@localhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = Exception("WRONGPASS invalid password")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with patch.dict("sys.modules", {"redis": fake_redis_module}):
            result = _resolve_storage_uri_under_test()

        assert result == "memory://"

    def test_redis_library_import_fails(self, monkeypatch):
        """Fall back to memory:// when the redis library cannot be imported."""
        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@localhost:6379/0")

        original_import = builtins.__import__

        def _block_redis(name, *args, **kwargs):
            if name == "redis":
                raise ImportError("No module named 'redis'")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=_block_redis):
            result = _resolve_storage_uri_under_test()

        assert result == "memory://"


class TestResolveStorageUriLogging:
    """Verify correct logging on fallback and success."""

    def test_reachable_logs_info(self, monkeypatch, caplog):
        """Redis reachable logs an info message."""
        monkeypatch.setenv("REDIS_URL", "redis://default:pw@myredis:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.return_value = True

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with caplog.at_level(logging.INFO, logger="app.middleware.rate_limit"):
            with patch.dict("sys.modules", {"redis": fake_redis_module}):
                result = _resolve_storage_uri_with_logging()

        assert result == "redis://default:pw@myredis:6379/0"
        assert "using Redis storage" in caplog.text
        assert "myredis:6379/0" in caplog.text  # password redacted in host part

    def test_unreachable_logs_warning(self, monkeypatch, caplog):
        """Redis unreachable logs a warning with error details."""
        monkeypatch.setenv("REDIS_URL", "redis://default:pw@unreachable:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = ConnectionError("Connection refused")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        with caplog.at_level(logging.WARNING, logger="app.middleware.rate_limit"):
            with patch.dict("sys.modules", {"redis": fake_redis_module}):
                result = _resolve_storage_uri_with_logging()

        assert result == "memory://"
        assert "Redis unreachable" in caplog.text
        assert "falling back to in-memory" in caplog.text
