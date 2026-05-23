"""Unit tests for rate_limit._parse_retry_after_from_detail + storage logging.

Tests the REAL production function by importing only the pure parsing
function and testing logging via direct logger mock (avoids caplog +
module re-import fragility with autouse fixtures).

Covers:
  1. _parse_retry_after_from_detail: minute, hour, second, fallback
  2. _resolve_storage_uri logging: no env, Redis reachable, Redis unreachable
  3. FailOpenLimiter: view_rate_limit state safety on swallowed errors
  4. FailOpenLimiter: real 429 still fires when limit is exceeded
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
import asyncio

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
# Test _resolve_storage_uri logging via direct mock on the module logger
# ---------------------------------------------------------------------------


def _import_resolve_fn_and_logger():
    """Import _resolve_storage_uri and its module logger.

    Uses direct import (no re-import dance) so the tests are robust
    regardless of module load order or autouse fixture pre-imports.
    """
    from app.middleware.rate_limit import _resolve_storage_uri, logger

    return _resolve_storage_uri, logger


class TestResolveStorageUriLogging:
    """Test logging messages from _resolve_storage_uri.

    Strategy: mock the logger.info / logger.warning methods directly
    instead of relying on caplog + module re-import, which is fragile
    when the module is pre-imported by autouse fixtures (e.g.
    _reset_rate_limiter in root conftest.py).
    """

    def test_no_redis_url_logs_info_dev_mode(self, monkeypatch):
        """No REDIS_URL set → INFO log about dev mode."""
        from unittest.mock import patch

        fn, mod_logger = _import_resolve_fn_and_logger()
        monkeypatch.delenv("REDIS_URL", raising=False)

        with patch.object(mod_logger, "info") as mock_info:
            result = fn()

        assert result == "memory://"
        mock_info.assert_called_once()
        logged_msg = mock_info.call_args[0][0]
        assert "REDIS_URL not set" in logged_msg
        assert "in-memory" in logged_msg

    def test_redis_reachable_logs_info_active(self, monkeypatch):
        """Redis reachable → INFO log 'Redis storage ACTIVE'."""
        import sys
        from unittest.mock import patch

        fn, mod_logger = _import_resolve_fn_and_logger()

        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@localhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.return_value = True
        fake_redis_instance.close = MagicMock()

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance
        # Provide version for limits library version check
        fake_redis_module.__version__ = "5.2.0"

        # Patch redis in sys.modules BEFORE calling the function,
        # so `import redis as redis_lib` inside _resolve_storage_uri
        # resolves to our mock.
        monkeypatch.setitem(sys.modules, "redis", fake_redis_module)

        with patch.object(mod_logger, "info") as mock_info:
            result = fn()

        assert result == "redis://default:fakepw@localhost:6379/0"
        mock_info.assert_called_once()
        logged_msg = mock_info.call_args[0][0]
        assert "Redis storage ACTIVE" in logged_msg

    def test_redis_unreachable_logs_warning_degrading(self, monkeypatch):
        """Redis unreachable → WARNING log 'DEGRADING to in-memory'."""
        import sys
        from unittest.mock import patch

        fn, mod_logger = _import_resolve_fn_and_logger()

        monkeypatch.setenv("REDIS_URL", "redis://default:fakepw@badhost:6379/0")

        fake_redis_instance = MagicMock()
        fake_redis_instance.ping.side_effect = ConnectionError("Connection refused")

        fake_redis_module = MagicMock()
        fake_redis_module.Redis.from_url.return_value = fake_redis_instance

        monkeypatch.setitem(sys.modules, "redis", fake_redis_module)

        with patch.object(mod_logger, "warning") as mock_warning:
            result = fn()

        assert result == "memory://"
        mock_warning.assert_called_once()
        logged_msg = mock_warning.call_args[0][0]
        assert "UNREACHABLE" in logged_msg
        assert "DEGRADING" in logged_msg


# ---------------------------------------------------------------------------
# FailOpenLimiter — regression tests for view_rate_limit state safety
# ---------------------------------------------------------------------------


class TestFailOpenLimiterStateGuard:
    """Regression tests proving FailOpenLimiter prevents the AttributeError
    that crashes register/login/refresh when slowapi swallows storage errors.

    RCA 2026-05-23:
        slowapi 0.1.9's _check_request_limit → __evaluate_limits sets
        request.state.view_rate_limit AFTER hit() calls succeed.
        If hit() throws (Redis/storage error), swallow_errors=True
        catches and logs without re-raising, but view_rate_limit was
        never assigned → async_wrapper reads missing attr → 500.

    Fix:
        FailOpenLimiter._check_request_limit pre-initialises
        view_rate_limit = None before calling parent, so the attribute
        always exists even when errors are swallowed.
    """

    def _make_limiter(self):
        """Create a FailOpenLimiter with in-memory storage and swallow_errors."""
        from app.middleware.rate_limit import FailOpenLimiter

        return FailOpenLimiter(
            # NOTE: parameter name MUST be "request" — slowapi inspects
            # the signature and only passes the request arg when the
            # parameter is named "request" exactly.
            key_func=lambda request: "test-ip",
            default_limits=[],
            storage_uri="memory://",
            strategy="fixed-window",
            enabled=True,
            swallow_errors=True,
        )

    def _make_request(self):
        """Create a real Starlette Request with state for testing."""
        from starlette.requests import Request

        # Build a minimal ASGI scope
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/register",
            "query_string": b"",
            "headers": [],
            "server": ("test", 80),
            "client": ("127.0.0.1", 12345),
        }

        async def receive():
            return {"type": "http.request", "body": b""}

        request = Request(scope, receive=receive)
        return request

    def test_view_rate_limit_exists_after_swallowed_error(self):
        """When _check_request_limit swallows a storage error,
        request.state.view_rate_limit must still exist (not AttributeError).

        This is the exact regression for the Cloud Run 500 on register.
        """
        limiter = self._make_limiter()
        request = self._make_request()

        # Make __evaluate_limits raise by poisoning the internal limiter
        # so hit() always throws an exception.
        with patch.object(
            limiter.limiter,
            "hit",
            side_effect=Exception(" simulated Redis connection refused "),
        ):
            # _check_request_limit should NOT raise (swallow_errors=True)
            limiter._check_request_limit(
                request, endpoint_func=None, in_middleware=False
            )

        # The critical assertion: view_rate_limit must exist
        assert hasattr(request.state, "view_rate_limit"), (
            "FailOpenLimiter must set view_rate_limit even when "
            "slowapi swallows storage errors"
        )
        # It should be None (no limit was evaluated)
        assert request.state.view_rate_limit is None

    def test_view_rate_limit_has_real_value_on_success(self):
        """When rate check succeeds (no error), view_rate_limit should
        have a real (limit, args) tuple, not None."""
        limiter = self._make_limiter()
        request = self._make_request()

        # Create a real endpoint function with a limit decorator
        @limiter.limit("5 per minute")
        async def fake_register(request):
            return {"id": "test"}

        # Simulate middleware marking the route, then call _check_request_limit
        limiter._check_request_limit(
            request, endpoint_func=fake_register, in_middleware=False
        )

        # view_rate_limit should be set to a tuple, not None
        assert hasattr(request.state, "view_rate_limit")
        assert request.state.view_rate_limit is not None
        # Should be a (RateLimitItem, args) tuple
        assert isinstance(request.state.view_rate_limit, tuple)
        assert len(request.state.view_rate_limit) == 2

    def test_real_429_still_fires_on_exceeded_limit(self):
        """When rate limit is genuinely exceeded, RateLimitExceeded
        must still be raised (not swallowed).

        This ensures FailOpenLimiter does not suppress real 429s.
        """
        from slowapi.errors import RateLimitExceeded

        limiter = self._make_limiter()

        @limiter.limit("2 per minute")
        async def fake_login(request):
            return {"token": "test"}

        # First two calls should succeed
        req1 = self._make_request()
        limiter._check_request_limit(
            req1, endpoint_func=fake_login, in_middleware=False
        )
        req2 = self._make_request()
        limiter._check_request_limit(
            req2, endpoint_func=fake_login, in_middleware=False
        )

        # Third call should raise RateLimitExceeded (not swallowed)
        req3 = self._make_request()
        with pytest.raises(RateLimitExceeded):
            limiter._check_request_limit(
                req3, endpoint_func=fake_login, in_middleware=False
            )

    def test_async_wrapper_no_attribute_error_after_swallowed_error(self):
        """End-to-end test: async_wrapper in the decorator must not
        crash with AttributeError when storage error is swallowed.

        This simulates the exact production scenario:
        1. Register endpoint decorated with @limiter.limit
        2. Redis goes down during hit()
        3. swallow_errors catches it
        4. async_wrapper reads view_rate_limit → should not crash
        """
        limiter = self._make_limiter()
        request = self._make_request()

        @limiter.limit("30/hour")
        async def fake_register(request):
            return {"id": "test-user", "email": "test@example.com"}

        # Poison the internal limiter to simulate storage error
        with patch.object(
            limiter.limiter,
            "hit",
            side_effect=Exception("Redis connection reset by peer"),
        ):
            # The decorated function's async_wrapper should run the
            # endpoint function and NOT crash on view_rate_limit
            result = asyncio.get_event_loop().run_until_complete(
                fake_register(request)
            )

        # Endpoint should have executed successfully
        assert result["email"] == "test@example.com"
        # view_rate_limit should exist (pre-initialised by FailOpenLimiter)
        assert hasattr(request.state, "view_rate_limit")
