"""Unit tests for rate_limit._parse_retry_after_from_detail + storage logging.

Tests the REAL production function by importing only the pure parsing
function and testing logging via isolated module import.

Covers:
  1. _parse_retry_after_from_detail: minute, hour, second, fallback
  2. _resolve_storage_uri logging: no env, Redis reachable, Redis unreachable
"""

from __future__ import annotations

import logging
import os
from unittest.mock import MagicMock

import pytest


# ---------------------------------------------------------------------------
# Test _parse_retry_after_from_detail (pure function, importable safely)
# ---------------------------------------------------------------------------


def _get_parse_fn():
    """Import just the parsing function without triggering Limiter init.

    Strategy: parse the source file and exec only the target function.
    Path is resolved relative to this test file so it works in both
    local dev (repo root CWD) and CI (src/backend/ CWD).
    """
    import ast
    import pathlib

    # test: src/backend/tests/middleware/this_file.py
    # source: src/backend/app/middleware/rate_limit.py
    # .parent → tests/middleware/
    # .parent.parent → tests/
    # .parent.parent.parent → src/backend/  ← where app/ lives
    source_path = (
        pathlib.Path(__file__).resolve().parents[2]
        / "app" / "middleware" / "rate_limit.py"
    )
    source = source_path.read_text(encoding="utf-8")
    module = ast.parse(source, filename=str(source_path))
    target = next(
        (
            node
            for node in module.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "_parse_retry_after_from_detail"
        ),
        None,
    )
    if target is None:
        raise AssertionError("_parse_retry_after_from_detail not found")

    isolated = ast.Module(body=[target], type_ignores=[])
    ast.fix_missing_locations(isolated)
    namespace: dict = {}
    exec(compile(isolated, str(source_path), "exec"), namespace)
    return namespace["_parse_retry_after_from_detail"]


parse_retry_after = _get_parse_fn()


class TestParseRetryAfterFromDetail:
    """Test Retry-After derivation from slowapi exception detail strings."""

    def test_minute_limit(self):
        """'5 per 1 minute' → 60 seconds."""
        assert parse_retry_after("5 per 1 minute") == 60

    def test_minute_limit_10(self):
        """'10 per 1 minute' → 60 seconds."""
        assert parse_retry_after("10 per 1 minute") == 60

    def test_hour_limit(self):
        """'20 per 1 hour' → 3600 seconds."""
        assert parse_retry_after("20 per 1 hour") == 3600

    def test_second_limit(self):
        """'1 per 1 second' → 1 second."""
        assert parse_retry_after("1 per 1 second") == 1

    def test_multi_unit_hour(self):
        """'5 per 2 hours' → 7200 seconds."""
        assert parse_retry_after("5 per 2 hour") == 7200

    def test_multi_unit_minute(self):
        """'100 per 5 minute' → 300 seconds."""
        assert parse_retry_after("100 per 5 minute") == 300

    def test_unknown_format_fallback(self):
        """Unknown format → 60 seconds fallback."""
        assert parse_retry_after("some random error text") == 60

    def test_empty_string_fallback(self):
        """Empty string → 60 seconds fallback."""
        assert parse_retry_after("") == 60

    def test_full_detail_string(self):
        """Full slowapi detail string with prefix."""
        detail = "Rate limit exceeded: 5 per 1 minute"
        assert parse_retry_after(detail) == 60


# ---------------------------------------------------------------------------
# Test _resolve_storage_uri logging via isolated import
# ---------------------------------------------------------------------------


class TestResolveStorageUriLogging:
    """Test logging messages from _resolve_storage_uri."""

    def test_no_redis_url_logs_info_dev_mode(self, monkeypatch, caplog):
        """No REDIS_URL set → INFO log about dev mode."""
        import sys

        monkeypatch.delenv("REDIS_URL", raising=False)

        # Remove cached module if present
        mod_name = "app.middleware.rate_limit"
        if mod_name in sys.modules:
            del sys.modules[mod_name]

        with caplog.at_level(logging.INFO, logger="app.middleware.rate_limit"):
            import importlib

            mod = importlib.import_module(mod_name)
            result = mod._resolve_storage_uri()

        assert result == "memory://"
        assert "REDIS_URL not set" in caplog.text
        assert "in-memory" in caplog.text

    def test_redis_reachable_logs_info_active(self, monkeypatch, caplog):
        """Redis reachable → INFO log 'Redis storage ACTIVE'."""
        import sys

        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@localhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.return_value = True

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance
        # Provide version for limits library version check
        fake_redis_module.__version__ = "5.2.0"

        mod_name = "app.middleware.rate_limit"
        if mod_name in sys.modules:
            del sys.modules[mod_name]

        # Must patch sys.modules BEFORE import so limits library sees the mock
        monkeypatch.setitem(sys.modules, "redis", fake_redis_module)

        with caplog.at_level(logging.INFO, logger="app.middleware.rate_limit"):
            import importlib

            mod = importlib.import_module(mod_name)
            result = mod._resolve_storage_uri()

        assert result == "redis://default:fakepw@localhost:6379/0"
        assert "Redis storage ACTIVE" in caplog.text

    def test_redis_unreachable_logs_warning_degrading(self, monkeypatch, caplog):
        """Redis unreachable → WARNING log 'DEGRADING to in-memory'."""
        import sys

        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@badhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = ConnectionError("Connection refused")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        mod_name = "app.middleware.rate_limit"
        if mod_name in sys.modules:
            del sys.modules[mod_name]

        with caplog.at_level(logging.WARNING, logger="app.middleware.rate_limit"):
            import importlib

            with pytest.MonkeyPatch.context() as mp:
                mp.setitem(sys.modules, "redis", fake_redis_module)
                mod = importlib.import_module(mod_name)
                result = mod._resolve_storage_uri()

        assert result == "memory://"
        assert "UNREACHABLE" in caplog.text
        assert "DEGRADING" in caplog.text
